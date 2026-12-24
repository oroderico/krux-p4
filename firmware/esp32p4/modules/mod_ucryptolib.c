/*
 * The MIT License (MIT)
 * Copyright (c) 2021-2026 Krux contributors
 *
 * ucryptolib: AES ECB, CBC, CTR and GCM over mbedTLS, with the API of the K210
 * firmware. As there, each encrypt()/decrypt() call starts again from the IV:
 * the object keeps no stream state between calls.
 */

#include <string.h>

#include "mbedtls/aes.h"
#include "mbedtls/gcm.h"
#include "mbedtls/platform_util.h"
#include "py/obj.h"
#include "py/runtime.h"

// Same values as the K210 module
enum { MODE_GCM = 1, MODE_CBC, MODE_ECB, MODE_CTR };

// KEF uses a 4 byte tag, it is the only length the K210 module accepts
#define GCM_TAG_LEN (4)

typedef struct _aes_obj_t {
    mp_obj_base_t base;
    uint8_t mode;
    uint8_t key_len;
    uint8_t key[32];
    uint8_t iv[16];
    uint8_t tag[GCM_TAG_LEN];
} aes_obj_t;

static mp_obj_t aes_make_new(const mp_obj_type_t *type, size_t n_args, size_t n_kw, const mp_obj_t *all_args) {
    enum { ARG_key, ARG_mode, ARG_iv, ARG_nonce, ARG_initial_value, ARG_mac_len };
    static const mp_arg_t allowed_args[] = {
        { MP_QSTR_key, MP_ARG_REQUIRED | MP_ARG_OBJ, {.u_rom_obj = MP_ROM_NONE} },
        { MP_QSTR_mode, MP_ARG_REQUIRED | MP_ARG_INT, {.u_int = 0} },
        { MP_QSTR_iv, MP_ARG_OBJ, {.u_rom_obj = MP_ROM_NONE} },
        { MP_QSTR_nonce, MP_ARG_KW_ONLY | MP_ARG_OBJ, {.u_rom_obj = MP_ROM_NONE} },
        { MP_QSTR_initial_value, MP_ARG_KW_ONLY | MP_ARG_INT, {.u_int = 0} },
        { MP_QSTR_mac_len, MP_ARG_KW_ONLY | MP_ARG_INT, {.u_int = GCM_TAG_LEN} },
    };
    mp_arg_val_t args[MP_ARRAY_SIZE(allowed_args)];
    mp_arg_parse_all_kw_array(n_args, n_kw, all_args, MP_ARRAY_SIZE(allowed_args), allowed_args, args);

    mp_buffer_info_t key;
    mp_get_buffer_raise(args[ARG_key].u_obj, &key, MP_BUFFER_READ);
    if (key.len != 16 && key.len != 24 && key.len != 32) {
        mp_raise_ValueError(MP_ERROR_TEXT("key must be 16/24/32 bytes"));
    }
    mp_int_t mode = args[ARG_mode].u_int;
    if (mode < MODE_GCM || mode > MODE_CTR) {
        mp_raise_ValueError(MP_ERROR_TEXT("invalid mode"));
    }
    if (args[ARG_mac_len].u_int != GCM_TAG_LEN) {
        mp_raise_ValueError(MP_ERROR_TEXT("only mac_len=4 is supported"));
    }

    aes_obj_t *self = mp_obj_malloc(aes_obj_t, type);
    self->mode = mode;
    self->key_len = key.len;
    memcpy(self->key, key.buf, key.len);
    memset(self->iv, 0, sizeof(self->iv));
    memset(self->tag, 0, sizeof(self->tag));

    mp_buffer_info_t iv;
    if (mode == MODE_CTR && args[ARG_nonce].u_obj != mp_const_none) {
        // 12 byte nonce followed by a 32 bit big endian counter
        mp_get_buffer_raise(args[ARG_nonce].u_obj, &iv, MP_BUFFER_READ);
        if (iv.len != 12) {
            mp_raise_ValueError(MP_ERROR_TEXT("nonce must be 12 bytes"));
        }
        memcpy(self->iv, iv.buf, 12);
        uint32_t counter = args[ARG_initial_value].u_int;
        self->iv[12] = counter >> 24;
        self->iv[13] = counter >> 16;
        self->iv[14] = counter >> 8;
        self->iv[15] = counter;
    } else if (args[ARG_iv].u_obj != mp_const_none) {
        mp_get_buffer_raise(args[ARG_iv].u_obj, &iv, MP_BUFFER_READ);
        size_t expected = mode == MODE_GCM ? 12 : mode == MODE_ECB ? 0 : 16;
        if (iv.len != expected) {
            mp_raise_ValueError(MP_ERROR_TEXT("wrong IV length for mode"));
        }
        memcpy(self->iv, iv.buf, iv.len);
    } else if (mode == MODE_CTR) {
        mp_raise_ValueError(MP_ERROR_TEXT("CTR requires nonce or IV"));
    }
    return MP_OBJ_FROM_PTR(self);
}

// CTR with a 32 bit counter that wraps without carrying into the nonce, which
// is what the K210 module does (mbedTLS increments all 128 bits)
static int aes_ctr32(mbedtls_aes_context *ctx, const uint8_t *iv, const uint8_t *in, uint8_t *out, size_t len) {
    uint8_t block[16], stream[16];
    memcpy(block, iv, 16);
    uint32_t counter = ((uint32_t)iv[12] << 24) | ((uint32_t)iv[13] << 16) | ((uint32_t)iv[14] << 8) | iv[15];
    int ret = 0;
    for (size_t pos = 0; pos < len && ret == 0; pos += 16, counter++) {
        block[12] = counter >> 24;
        block[13] = counter >> 16;
        block[14] = counter >> 8;
        block[15] = counter;
        ret = mbedtls_aes_crypt_ecb(ctx, MBEDTLS_AES_ENCRYPT, block, stream);
        for (size_t i = 0; i < 16 && pos + i < len; i++) {
            out[pos + i] = in[pos + i] ^ stream[i];
        }
    }
    mbedtls_platform_zeroize(stream, sizeof(stream));
    return ret;
}

static int aes_run_gcm(aes_obj_t *self, bool encrypt, const uint8_t *in, uint8_t *out, size_t len) {
    mbedtls_gcm_context ctx;
    mbedtls_gcm_init(&ctx);
    int ret = mbedtls_gcm_setkey(&ctx, MBEDTLS_CIPHER_ID_AES, self->key, self->key_len * 8);
    if (ret == 0) {
        // The tag is computed here and checked by the caller through verify()
        ret = mbedtls_gcm_crypt_and_tag(&ctx, encrypt ? MBEDTLS_GCM_ENCRYPT : MBEDTLS_GCM_DECRYPT,
            len, self->iv, 12, NULL, 0, in, out, sizeof(self->tag), self->tag);
    }
    mbedtls_gcm_free(&ctx);
    return ret;
}

static int aes_run_block(aes_obj_t *self, bool encrypt, const uint8_t *in, uint8_t *out, size_t len) {
    mbedtls_aes_context ctx;
    mbedtls_aes_init(&ctx);
    int ret;
    if (encrypt || self->mode == MODE_CTR) {
        ret = mbedtls_aes_setkey_enc(&ctx, self->key, self->key_len * 8);
    } else {
        ret = mbedtls_aes_setkey_dec(&ctx, self->key, self->key_len * 8);
    }
    const int direction = encrypt ? MBEDTLS_AES_ENCRYPT : MBEDTLS_AES_DECRYPT;
    if (ret == 0) {
        if (self->mode == MODE_CTR) {
            ret = aes_ctr32(&ctx, self->iv, in, out, len);
        } else if (self->mode == MODE_CBC) {
            uint8_t iv[16];
            memcpy(iv, self->iv, sizeof(iv));
            ret = len ? mbedtls_aes_crypt_cbc(&ctx, direction, len, iv, in, out) : 0;
        } else {
            for (size_t pos = 0; pos < len && ret == 0; pos += 16) {
                ret = mbedtls_aes_crypt_ecb(&ctx, direction, in + pos, out + pos);
            }
        }
    }
    mbedtls_aes_free(&ctx);
    return ret;
}

static mp_obj_t aes_run(size_t n_args, const mp_obj_t *args, bool encrypt) {
    aes_obj_t *self = MP_OBJ_TO_PTR(args[0]);
    mp_buffer_info_t in;
    mp_get_buffer_raise(args[1], &in, MP_BUFFER_READ);
    if ((self->mode == MODE_CBC || self->mode == MODE_ECB) && in.len % 16 != 0) {
        mp_raise_ValueError(MP_ERROR_TEXT("input length must be multiple of 16"));
    }

    vstr_t vstr;
    uint8_t *out;
    if (n_args > 2) {
        mp_buffer_info_t out_info;
        mp_get_buffer_raise(args[2], &out_info, MP_BUFFER_WRITE);
        if (out_info.len < in.len) {
            mp_raise_ValueError(MP_ERROR_TEXT("output too small"));
        }
        out = out_info.buf;
    } else {
        vstr_init_len(&vstr, in.len);
        out = (uint8_t *)vstr.buf;
    }

    int ret = self->mode == MODE_GCM
        ? aes_run_gcm(self, encrypt, in.buf, out, in.len)
        : aes_run_block(self, encrypt, in.buf, out, in.len);
    if (ret != 0) {
        mp_raise_msg_varg(&mp_type_RuntimeError, MP_ERROR_TEXT("aes error %d"), ret);
    }
    return n_args > 2 ? args[2] : mp_obj_new_bytes_from_vstr(&vstr);
}

static mp_obj_t aes_encrypt(size_t n_args, const mp_obj_t *args) {
    return aes_run(n_args, args, true);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(aes_encrypt_obj, 2, 3, aes_encrypt);

static mp_obj_t aes_decrypt(size_t n_args, const mp_obj_t *args) {
    return aes_run(n_args, args, false);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(aes_decrypt_obj, 2, 3, aes_decrypt);

static void check_gcm(const aes_obj_t *self) {
    if (self->mode != MODE_GCM) {
        mp_raise_ValueError(MP_ERROR_TEXT("tag is only available in GCM mode"));
    }
}

static mp_obj_t aes_digest(mp_obj_t self_in) {
    aes_obj_t *self = MP_OBJ_TO_PTR(self_in);
    check_gcm(self);
    return mp_obj_new_bytes(self->tag, sizeof(self->tag));
}
static MP_DEFINE_CONST_FUN_OBJ_1(aes_digest_obj, aes_digest);

static mp_obj_t aes_verify(mp_obj_t self_in, mp_obj_t tag_in) {
    aes_obj_t *self = MP_OBJ_TO_PTR(self_in);
    check_gcm(self);
    mp_buffer_info_t tag;
    mp_get_buffer_raise(tag_in, &tag, MP_BUFFER_READ);
    if (tag.len != sizeof(self->tag)) {
        mp_raise_ValueError(MP_ERROR_TEXT("wrong tag length"));
    }
    uint8_t diff = 0;
    for (size_t i = 0; i < sizeof(self->tag); i++) {
        diff |= self->tag[i] ^ ((const uint8_t *)tag.buf)[i];
    }
    if (diff != 0) {
        mp_raise_ValueError(MP_ERROR_TEXT("tag verification failed"));
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_2(aes_verify_obj, aes_verify);

static const mp_rom_map_elem_t aes_locals_dict_table[] = {
    { MP_ROM_QSTR(MP_QSTR_encrypt), MP_ROM_PTR(&aes_encrypt_obj) },
    { MP_ROM_QSTR(MP_QSTR_decrypt), MP_ROM_PTR(&aes_decrypt_obj) },
    { MP_ROM_QSTR(MP_QSTR_digest), MP_ROM_PTR(&aes_digest_obj) },
    { MP_ROM_QSTR(MP_QSTR_verify), MP_ROM_PTR(&aes_verify_obj) },
};
static MP_DEFINE_CONST_DICT(aes_locals_dict, aes_locals_dict_table);

static MP_DEFINE_CONST_OBJ_TYPE(
    aes_type, MP_QSTR_aes, MP_TYPE_FLAG_NONE,
    make_new, aes_make_new,
    locals_dict, &aes_locals_dict);

static const mp_rom_map_elem_t ucryptolib_globals_table[] = {
    { MP_ROM_QSTR(MP_QSTR___name__), MP_ROM_QSTR(MP_QSTR_ucryptolib) },
    { MP_ROM_QSTR(MP_QSTR_aes), MP_ROM_PTR(&aes_type) },
    { MP_ROM_QSTR(MP_QSTR_MODE_GCM), MP_ROM_INT(MODE_GCM) },
    { MP_ROM_QSTR(MP_QSTR_MODE_CBC), MP_ROM_INT(MODE_CBC) },
    { MP_ROM_QSTR(MP_QSTR_MODE_ECB), MP_ROM_INT(MODE_ECB) },
    { MP_ROM_QSTR(MP_QSTR_MODE_CTR), MP_ROM_INT(MODE_CTR) },
};
static MP_DEFINE_CONST_DICT(ucryptolib_globals, ucryptolib_globals_table);

const mp_obj_module_t krux_ucryptolib_module = {
    .base = { &mp_type_module },
    .globals = (mp_obj_dict_t *)&ucryptolib_globals,
};
MP_REGISTER_MODULE(MP_QSTR_ucryptolib, krux_ucryptolib_module);
