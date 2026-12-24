/*
 * The MIT License (MIT)
 * Copyright (c) 2021-2026 Krux contributors
 *
 * hashlib and hmac, same API as the K210 firmware (vendored uhashlib), over the
 * same C implementations. Only the MicroPython glue is new.
 */

#include <string.h>

#include "py/obj.h"
#include "py/runtime.h"

#include "../../MaixPy/components/micropython/port/src/uhashlib/crypto/hmac.h"
#include "../../MaixPy/components/micropython/port/src/uhashlib/crypto/memzero.h"
#include "../../MaixPy/components/micropython/port/src/uhashlib/crypto/pbkdf2.h"
#include "../../MaixPy/components/micropython/port/src/uhashlib/crypto/ripemd160.h"
#include "../../MaixPy/components/micropython/port/src/uhashlib/crypto/sha2.h"

typedef enum { HASH_SHA1, HASH_SHA256, HASH_SHA512, HASH_RIPEMD160 } hash_kind_t;

typedef struct _hash_obj_t {
    mp_obj_base_t base;
    union {
        SHA1_CTX sha1;
        SHA256_CTX sha256;
        SHA512_CTX sha512;
        RIPEMD160_CTX ripemd160;
    } ctx;
} hash_obj_t;

extern const mp_obj_type_t krux_sha1_type;
extern const mp_obj_type_t krux_sha256_type;
extern const mp_obj_type_t krux_sha512_type;
extern const mp_obj_type_t krux_ripemd160_type;

static hash_kind_t hash_kind(const mp_obj_type_t *type) {
    if (type == &krux_sha256_type) {
        return HASH_SHA256;
    }
    if (type == &krux_sha512_type) {
        return HASH_SHA512;
    }
    if (type == &krux_ripemd160_type) {
        return HASH_RIPEMD160;
    }
    return HASH_SHA1;
}

static mp_obj_t hash_update(mp_obj_t self_in, mp_obj_t arg) {
    hash_obj_t *self = MP_OBJ_TO_PTR(self_in);
    mp_buffer_info_t buf;
    mp_get_buffer_raise(arg, &buf, MP_BUFFER_READ);
    switch (hash_kind(self->base.type)) {
        case HASH_SHA1:
            sha1_Update(&self->ctx.sha1, buf.buf, buf.len);
            break;
        case HASH_SHA256:
            sha256_Update(&self->ctx.sha256, buf.buf, buf.len);
            break;
        case HASH_SHA512:
            sha512_Update(&self->ctx.sha512, buf.buf, buf.len);
            break;
        case HASH_RIPEMD160:
            ripemd160_Update(&self->ctx.ripemd160, buf.buf, buf.len);
            break;
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_2(hash_update_obj, hash_update);

static mp_obj_t hash_make_new(const mp_obj_type_t *type, size_t n_args, size_t n_kw, const mp_obj_t *args) {
    mp_arg_check_num(n_args, n_kw, 0, 1, false);
    hash_obj_t *self = mp_obj_malloc(hash_obj_t, type);
    switch (hash_kind(type)) {
        case HASH_SHA1:
            sha1_Init(&self->ctx.sha1);
            break;
        case HASH_SHA256:
            sha256_Init(&self->ctx.sha256);
            break;
        case HASH_SHA512:
            sha512_Init(&self->ctx.sha512);
            break;
        case HASH_RIPEMD160:
            ripemd160_Init(&self->ctx.ripemd160);
            break;
    }
    if (n_args == 1) {
        hash_update(MP_OBJ_FROM_PTR(self), args[0]);
    }
    return MP_OBJ_FROM_PTR(self);
}

static mp_obj_t hash_copy(mp_obj_t self_in) {
    hash_obj_t *self = MP_OBJ_TO_PTR(self_in);
    hash_obj_t *copy = mp_obj_malloc(hash_obj_t, self->base.type);
    copy->ctx = self->ctx;
    return MP_OBJ_FROM_PTR(copy);
}
static MP_DEFINE_CONST_FUN_OBJ_1(hash_copy_obj, hash_copy);

// Like the K210 module, digest() finishes the hash: use copy() to keep hashing
static mp_obj_t hash_digest(mp_obj_t self_in) {
    hash_obj_t *self = MP_OBJ_TO_PTR(self_in);
    uint8_t digest[SHA512_DIGEST_LENGTH];
    size_t len = 0;
    switch (hash_kind(self->base.type)) {
        case HASH_SHA1:
            sha1_Final(&self->ctx.sha1, digest);
            len = SHA1_DIGEST_LENGTH;
            break;
        case HASH_SHA256:
            sha256_Final(&self->ctx.sha256, digest);
            len = SHA256_DIGEST_LENGTH;
            break;
        case HASH_SHA512:
            sha512_Final(&self->ctx.sha512, digest);
            len = SHA512_DIGEST_LENGTH;
            break;
        case HASH_RIPEMD160:
            ripemd160_Final(&self->ctx.ripemd160, digest);
            len = RIPEMD160_DIGEST_LENGTH;
            break;
    }
    mp_obj_t result = mp_obj_new_bytes(digest, len);
    memzero(digest, sizeof(digest));
    return result;
}
static MP_DEFINE_CONST_FUN_OBJ_1(hash_digest_obj, hash_digest);

#define HASH_TYPE(name, digest_len, block_len) \
    static const mp_rom_map_elem_t krux_##name##_locals_dict_table[] = { \
        { MP_ROM_QSTR(MP_QSTR_update), MP_ROM_PTR(&hash_update_obj) }, \
        { MP_ROM_QSTR(MP_QSTR_digest), MP_ROM_PTR(&hash_digest_obj) }, \
        { MP_ROM_QSTR(MP_QSTR_copy), MP_ROM_PTR(&hash_copy_obj) }, \
        { MP_ROM_QSTR(MP_QSTR_digest_size), MP_ROM_INT(digest_len) }, \
        { MP_ROM_QSTR(MP_QSTR_block_size), MP_ROM_INT(block_len) }, \
    }; \
    static MP_DEFINE_CONST_DICT(krux_##name##_locals_dict, krux_##name##_locals_dict_table); \
    MP_DEFINE_CONST_OBJ_TYPE( \
        krux_##name##_type, MP_QSTR_##name, MP_TYPE_FLAG_NONE, \
        make_new, hash_make_new, \
        locals_dict, &krux_##name##_locals_dict)

HASH_TYPE(sha1, SHA1_DIGEST_LENGTH, SHA1_BLOCK_LENGTH);
HASH_TYPE(sha256, SHA256_DIGEST_LENGTH, SHA256_BLOCK_LENGTH);
HASH_TYPE(sha512, SHA512_DIGEST_LENGTH, SHA512_BLOCK_LENGTH);
HASH_TYPE(ripemd160, RIPEMD160_DIGEST_LENGTH, RIPEMD160_BLOCK_LENGTH);

static bool buf_is(const mp_buffer_info_t *buf, const char *name) {
    return buf->len == strlen(name) && memcmp(buf->buf, name, buf->len) == 0;
}

// hashlib.new(name[, data])
static mp_obj_t hashlib_new(size_t n_args, const mp_obj_t *args) {
    mp_buffer_info_t name;
    mp_get_buffer_raise(args[0], &name, MP_BUFFER_READ);
    const mp_obj_type_t *type;
    if (buf_is(&name, "ripemd160")) {
        type = &krux_ripemd160_type;
    } else if (buf_is(&name, "sha256")) {
        type = &krux_sha256_type;
    } else if (buf_is(&name, "sha512")) {
        type = &krux_sha512_type;
    } else if (buf_is(&name, "sha1")) {
        type = &krux_sha1_type;
    } else {
        mp_raise_ValueError(MP_ERROR_TEXT("Unsupported hash type"));
    }
    return hash_make_new(type, n_args - 1, 0, args + 1);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(hashlib_new_obj, 1, 2, hashlib_new);

// hashlib.pbkdf2_hmac(hash_name, password, salt, iterations[, dklen])
static mp_obj_t hashlib_pbkdf2_hmac(size_t n_args, const mp_obj_t *args) {
    mp_buffer_info_t name, pwd, salt;
    mp_get_buffer_raise(args[0], &name, MP_BUFFER_READ);
    mp_get_buffer_raise(args[1], &pwd, MP_BUFFER_READ);
    mp_get_buffer_raise(args[2], &salt, MP_BUFFER_READ);
    mp_int_t iterations = mp_obj_get_int(args[3]);

    bool is_sha512 = buf_is(&name, "sha512");
    if (!is_sha512 && !buf_is(&name, "sha256")) {
        mp_raise_ValueError(MP_ERROR_TEXT("Unsupported hash type"));
    }
    mp_int_t dklen = is_sha512 ? SHA512_DIGEST_LENGTH : SHA256_DIGEST_LENGTH;
    if (n_args > 4 && args[4] != mp_const_none) {
        dklen = mp_obj_get_int(args[4]);
    }
    if (iterations < 1 || dklen < 1) {
        mp_raise_ValueError(NULL);
    }

    vstr_t vstr;
    vstr_init_len(&vstr, dklen);
    if (is_sha512) {
        pbkdf2_hmac_sha512(pwd.buf, pwd.len, salt.buf, salt.len, iterations, (uint8_t *)vstr.buf, dklen);
    } else {
        pbkdf2_hmac_sha256(pwd.buf, pwd.len, salt.buf, salt.len, iterations, (uint8_t *)vstr.buf, dklen);
    }
    return mp_obj_new_bytes_from_vstr(&vstr);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(hashlib_pbkdf2_hmac_obj, 4, 5, hashlib_pbkdf2_hmac);

// hashlib.hmac_sha512(key, msg)
static mp_obj_t hashlib_hmac_sha512(mp_obj_t key_in, mp_obj_t msg_in) {
    mp_buffer_info_t key, msg;
    mp_get_buffer_raise(key_in, &key, MP_BUFFER_READ);
    mp_get_buffer_raise(msg_in, &msg, MP_BUFFER_READ);
    vstr_t vstr;
    vstr_init_len(&vstr, SHA512_DIGEST_LENGTH);
    hmac_sha512_oneline(key.buf, key.len, msg.buf, msg.len, (uint8_t *)vstr.buf);
    return mp_obj_new_bytes_from_vstr(&vstr);
}
static MP_DEFINE_CONST_FUN_OBJ_2(hashlib_hmac_sha512_obj, hashlib_hmac_sha512);

static const mp_rom_map_elem_t hashlib_globals_table[] = {
    { MP_ROM_QSTR(MP_QSTR___name__), MP_ROM_QSTR(MP_QSTR_hashlib) },
    { MP_ROM_QSTR(MP_QSTR_new), MP_ROM_PTR(&hashlib_new_obj) },
    { MP_ROM_QSTR(MP_QSTR_sha1), MP_ROM_PTR(&krux_sha1_type) },
    { MP_ROM_QSTR(MP_QSTR_sha256), MP_ROM_PTR(&krux_sha256_type) },
    { MP_ROM_QSTR(MP_QSTR_sha512), MP_ROM_PTR(&krux_sha512_type) },
    { MP_ROM_QSTR(MP_QSTR_ripemd160), MP_ROM_PTR(&krux_ripemd160_type) },
    { MP_ROM_QSTR(MP_QSTR_pbkdf2_hmac), MP_ROM_PTR(&hashlib_pbkdf2_hmac_obj) },
    { MP_ROM_QSTR(MP_QSTR_hmac_sha512), MP_ROM_PTR(&hashlib_hmac_sha512_obj) },
};
static MP_DEFINE_CONST_DICT(hashlib_globals, hashlib_globals_table);

const mp_obj_module_t krux_hashlib_module = {
    .base = { &mp_type_module },
    .globals = (mp_obj_dict_t *)&hashlib_globals,
};
MP_REGISTER_MODULE(MP_QSTR_hashlib, krux_hashlib_module);

/****************************** hmac ******************************/

typedef struct _hmac_obj_t {
    mp_obj_base_t base;
    bool is_sha512;
    union {
        HMAC_SHA256_CTX sha256;
        HMAC_SHA512_CTX sha512;
    } ctx;
} hmac_obj_t;

extern const mp_obj_type_t krux_hmac_type;

static mp_obj_t hmac_update(mp_obj_t self_in, mp_obj_t arg) {
    hmac_obj_t *self = MP_OBJ_TO_PTR(self_in);
    mp_buffer_info_t buf;
    mp_get_buffer_raise(arg, &buf, MP_BUFFER_READ);
    if (self->is_sha512) {
        hmac_sha512_Update(&self->ctx.sha512, buf.buf, buf.len);
    } else {
        hmac_sha256_Update(&self->ctx.sha256, buf.buf, buf.len);
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_2(hmac_update_obj, hmac_update);

static mp_obj_t hmac_copy(mp_obj_t self_in) {
    hmac_obj_t *self = MP_OBJ_TO_PTR(self_in);
    hmac_obj_t *copy = mp_obj_malloc(hmac_obj_t, self->base.type);
    copy->is_sha512 = self->is_sha512;
    copy->ctx = self->ctx;
    return MP_OBJ_FROM_PTR(copy);
}
static MP_DEFINE_CONST_FUN_OBJ_1(hmac_copy_obj, hmac_copy);

static mp_obj_t hmac_digest(mp_obj_t self_in) {
    hmac_obj_t *self = MP_OBJ_TO_PTR(self_in);
    vstr_t vstr;
    if (self->is_sha512) {
        vstr_init_len(&vstr, SHA512_DIGEST_LENGTH);
        hmac_sha512_Final(&self->ctx.sha512, (uint8_t *)vstr.buf);
    } else {
        vstr_init_len(&vstr, SHA256_DIGEST_LENGTH);
        hmac_sha256_Final(&self->ctx.sha256, (uint8_t *)vstr.buf);
    }
    return mp_obj_new_bytes_from_vstr(&vstr);
}
static MP_DEFINE_CONST_FUN_OBJ_1(hmac_digest_obj, hmac_digest);

static const mp_rom_map_elem_t hmac_locals_dict_table[] = {
    { MP_ROM_QSTR(MP_QSTR_update), MP_ROM_PTR(&hmac_update_obj) },
    { MP_ROM_QSTR(MP_QSTR_digest), MP_ROM_PTR(&hmac_digest_obj) },
    { MP_ROM_QSTR(MP_QSTR_copy), MP_ROM_PTR(&hmac_copy_obj) },
};
static MP_DEFINE_CONST_DICT(hmac_locals_dict, hmac_locals_dict_table);

MP_DEFINE_CONST_OBJ_TYPE(
    krux_hmac_type, MP_QSTR_HMAC, MP_TYPE_FLAG_NONE,
    locals_dict, &hmac_locals_dict);

// hmac.new(key, msg=None, digestmod="sha256" | "sha512")
static mp_obj_t hmac_new(size_t n_args, const mp_obj_t *pos_args, mp_map_t *kw_args) {
    enum { ARG_key, ARG_msg, ARG_digestmod };
    static const mp_arg_t allowed_args[] = {
        { MP_QSTR_key, MP_ARG_REQUIRED | MP_ARG_OBJ, {.u_rom_obj = MP_ROM_NONE} },
        { MP_QSTR_msg, MP_ARG_OBJ, {.u_rom_obj = MP_ROM_NONE} },
        { MP_QSTR_digestmod, MP_ARG_REQUIRED | MP_ARG_OBJ, {.u_rom_obj = MP_ROM_NONE} },
    };
    mp_arg_val_t args[MP_ARRAY_SIZE(allowed_args)];
    mp_arg_parse_all(n_args, pos_args, kw_args, MP_ARRAY_SIZE(allowed_args), allowed_args, args);

    mp_buffer_info_t mod, key;
    mp_get_buffer_raise(args[ARG_digestmod].u_obj, &mod, MP_BUFFER_READ);
    mp_get_buffer_raise(args[ARG_key].u_obj, &key, MP_BUFFER_READ);
    bool is_sha512 = buf_is(&mod, "sha512");
    if (!is_sha512 && !buf_is(&mod, "sha256")) {
        mp_raise_ValueError(MP_ERROR_TEXT("Unsupported hash type"));
    }

    hmac_obj_t *self = mp_obj_malloc(hmac_obj_t, &krux_hmac_type);
    self->is_sha512 = is_sha512;
    if (is_sha512) {
        hmac_sha512_Init(&self->ctx.sha512, key.buf, key.len);
    } else {
        hmac_sha256_Init(&self->ctx.sha256, key.buf, key.len);
    }
    if (args[ARG_msg].u_obj != mp_const_none) {
        hmac_update(MP_OBJ_FROM_PTR(self), args[ARG_msg].u_obj);
    }
    return MP_OBJ_FROM_PTR(self);
}
static MP_DEFINE_CONST_FUN_OBJ_KW(hmac_new_obj, 0, hmac_new);

static const mp_rom_map_elem_t hmac_globals_table[] = {
    { MP_ROM_QSTR(MP_QSTR___name__), MP_ROM_QSTR(MP_QSTR_hmac) },
    { MP_ROM_QSTR(MP_QSTR_new), MP_ROM_PTR(&hmac_new_obj) },
    { MP_ROM_QSTR(MP_QSTR_HMAC), MP_ROM_PTR(&hmac_new_obj) },
};
static MP_DEFINE_CONST_DICT(hmac_globals, hmac_globals_table);

const mp_obj_module_t krux_hmac_module = {
    .base = { &mp_type_module },
    .globals = (mp_obj_dict_t *)&hmac_globals,
};
MP_REGISTER_MODULE(MP_QSTR_hmac, krux_hmac_module);
