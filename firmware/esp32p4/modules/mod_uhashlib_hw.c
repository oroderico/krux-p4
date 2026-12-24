/*
 * The MIT License (MIT)
 * Copyright (c) 2021-2026 Krux contributors
 *
 * uhashlib_hw: SHA-256 through ESP-IDF's mbedTLS, which uses the SHA
 * peripheral. The name and API come from the K210 firmware.
 *
 * pbkdf2_hmac_sha256 runs in software on purpose: every iteration hashes two
 * single blocks, and handing those to the peripheral one by one costs more than
 * computing them on a 400 MHz core.
 */

#include <string.h>

#include "mbedtls/sha256.h"
#include "py/obj.h"
#include "py/runtime.h"

#include "../../MaixPy/components/micropython/port/src/uhashlib/crypto/pbkdf2.h"

typedef struct _sha256_hw_obj_t {
    mp_obj_base_t base;
    mbedtls_sha256_context ctx;
} sha256_hw_obj_t;

static void check(int ret) {
    if (ret != 0) {
        mp_raise_msg_varg(&mp_type_RuntimeError, MP_ERROR_TEXT("sha256 error %d"), ret);
    }
}

static mp_obj_t sha256_hw_update(mp_obj_t self_in, mp_obj_t arg) {
    sha256_hw_obj_t *self = MP_OBJ_TO_PTR(self_in);
    mp_buffer_info_t buf;
    mp_get_buffer_raise(arg, &buf, MP_BUFFER_READ);
    check(mbedtls_sha256_update(&self->ctx, buf.buf, buf.len));
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_2(sha256_hw_update_obj, sha256_hw_update);

static mp_obj_t sha256_hw_make_new(const mp_obj_type_t *type, size_t n_args, size_t n_kw, const mp_obj_t *args) {
    mp_arg_check_num(n_args, n_kw, 0, 1, false);
    sha256_hw_obj_t *self = mp_obj_malloc(sha256_hw_obj_t, type);
    mbedtls_sha256_init(&self->ctx);
    check(mbedtls_sha256_starts(&self->ctx, 0));
    if (n_args == 1) {
        sha256_hw_update(MP_OBJ_FROM_PTR(self), args[0]);
    }
    return MP_OBJ_FROM_PTR(self);
}

static mp_obj_t sha256_hw_digest(mp_obj_t self_in) {
    sha256_hw_obj_t *self = MP_OBJ_TO_PTR(self_in);
    vstr_t vstr;
    vstr_init_len(&vstr, 32);
    check(mbedtls_sha256_finish(&self->ctx, (uint8_t *)vstr.buf));
    return mp_obj_new_bytes_from_vstr(&vstr);
}
static MP_DEFINE_CONST_FUN_OBJ_1(sha256_hw_digest_obj, sha256_hw_digest);

static const mp_rom_map_elem_t sha256_hw_locals_dict_table[] = {
    { MP_ROM_QSTR(MP_QSTR_update), MP_ROM_PTR(&sha256_hw_update_obj) },
    { MP_ROM_QSTR(MP_QSTR_digest), MP_ROM_PTR(&sha256_hw_digest_obj) },
};
static MP_DEFINE_CONST_DICT(sha256_hw_locals_dict, sha256_hw_locals_dict_table);

static MP_DEFINE_CONST_OBJ_TYPE(
    sha256_hw_type, MP_QSTR_sha256, MP_TYPE_FLAG_NONE,
    make_new, sha256_hw_make_new,
    locals_dict, &sha256_hw_locals_dict);

// pbkdf2_hmac_sha256(password, salt, iterations, dklen=32)
static mp_obj_t pbkdf2_hw(size_t n_args, const mp_obj_t *pos_args, mp_map_t *kw_args) {
    enum { ARG_password, ARG_salt, ARG_iterations, ARG_dklen };
    static const mp_arg_t allowed_args[] = {
        { MP_QSTR_password, MP_ARG_OBJ | MP_ARG_REQUIRED, {.u_rom_obj = MP_ROM_NONE} },
        { MP_QSTR_salt, MP_ARG_OBJ | MP_ARG_REQUIRED, {.u_rom_obj = MP_ROM_NONE} },
        { MP_QSTR_iterations, MP_ARG_INT | MP_ARG_REQUIRED, {.u_int = 0} },
        { MP_QSTR_dklen, MP_ARG_INT, {.u_int = 32} },
    };
    mp_arg_val_t args[MP_ARRAY_SIZE(allowed_args)];
    mp_arg_parse_all(n_args, pos_args, kw_args, MP_ARRAY_SIZE(allowed_args), allowed_args, args);

    mp_buffer_info_t pwd, salt;
    mp_get_buffer_raise(args[ARG_password].u_obj, &pwd, MP_BUFFER_READ);
    mp_get_buffer_raise(args[ARG_salt].u_obj, &salt, MP_BUFFER_READ);
    mp_int_t iterations = args[ARG_iterations].u_int;
    mp_int_t dklen = args[ARG_dklen].u_int;
    // Same limits as the K210 module
    if (iterations < 1 || iterations > 2000000) {
        mp_raise_ValueError(MP_ERROR_TEXT("iterations must be 1 to 2000000"));
    }
    if (dklen < 1 || dklen > 1024) {
        mp_raise_ValueError(MP_ERROR_TEXT("dklen must be 1 to 1024"));
    }
    if (salt.len > 1024) {
        mp_raise_ValueError(MP_ERROR_TEXT("salt too large (max 1024 bytes)"));
    }

    vstr_t vstr;
    vstr_init_len(&vstr, dklen);
    pbkdf2_hmac_sha256(pwd.buf, pwd.len, salt.buf, salt.len, iterations, (uint8_t *)vstr.buf, dklen);
    return mp_obj_new_bytes_from_vstr(&vstr);
}
static MP_DEFINE_CONST_FUN_OBJ_KW(pbkdf2_hw_obj, 3, pbkdf2_hw);

static const mp_rom_map_elem_t uhashlib_hw_globals_table[] = {
    { MP_ROM_QSTR(MP_QSTR___name__), MP_ROM_QSTR(MP_QSTR_uhashlib_hw) },
    { MP_ROM_QSTR(MP_QSTR_sha256), MP_ROM_PTR(&sha256_hw_type) },
    { MP_ROM_QSTR(MP_QSTR_pbkdf2_hmac_sha256), MP_ROM_PTR(&pbkdf2_hw_obj) },
};
static MP_DEFINE_CONST_DICT(uhashlib_hw_globals, uhashlib_hw_globals_table);

const mp_obj_module_t uhashlib_hw_module = {
    .base = { &mp_type_module },
    .globals = (mp_obj_dict_t *)&uhashlib_hw_globals,
};
MP_REGISTER_MODULE(MP_QSTR_uhashlib_hw, uhashlib_hw_module);
