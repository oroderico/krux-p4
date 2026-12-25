/*
 * The MIT License (MIT)
 * Copyright (c) 2021-2026 Krux contributors
 *
 * qrcode: makes QR codes with Nayuki's qrcodegen, with the results of the K210's
 * module (MaixPy's qrcode.c) but for two faults of it, both found and first fixed by
 * kkdao, in https://github.com/kkdao/krux/commit/a7672065725bd5f937231713d7aabebbfce02309
 *
 *  - it copied an input of any length to a buffer of 3918 bytes on the stack
 *  - it left the last byte out, which has the module of the bottom right corner
 */

#include <string.h>

#include "py/objstr.h"
#include "py/runtime.h"
#include "qrcodegen.h"

// encode(data): the modules by rows, a bit each, from the lowest bit of each byte
static mp_obj_t qrcode_encode(mp_obj_t data_in) {
    mp_buffer_info_t data;
    mp_get_buffer_raise(data_in, &data, MP_BUFFER_READ);

    uint8_t code[qrcodegen_BUFFER_LEN_MAX];
    uint8_t temp[qrcodegen_BUFFER_LEN_MAX];
    bool ok = false;
    // Only str and bytes are sure to end in a zero, which is what ends a text here
    if (mp_obj_is_str_or_bytes(data_in) && memchr(data.buf, 0, data.len) == NULL) {
        // Checks the length by itself. Digits and capitals take less than a byte each.
        ok = qrcodegen_encodeText(data.buf, temp, code, qrcodegen_Ecc_LOW,
            qrcodegen_VERSION_MIN, qrcodegen_VERSION_MAX, qrcodegen_Mask_AUTO, true);
    } else if (data.len <= sizeof(temp)) {
        memcpy(temp, data.buf, data.len);
        ok = qrcodegen_encodeBinary(temp, data.len, code, qrcodegen_Ecc_LOW,
            qrcodegen_VERSION_MIN, qrcodegen_VERSION_MAX, qrcodegen_Mask_AUTO, true);
    }
    if (!ok) {
        mp_raise_ValueError(MP_ERROR_TEXT("Failed to encode"));
    }
    const int size = qrcodegen_getSize(code);
    return mp_obj_new_bytes(code + 1, (size * size + 7) / 8); // the first byte is the size
}
static MP_DEFINE_CONST_FUN_OBJ_1(qrcode_encode_obj, qrcode_encode);

static const mp_rom_map_elem_t qrcode_globals_table[] = {
    { MP_ROM_QSTR(MP_QSTR___name__), MP_ROM_QSTR(MP_QSTR_qrcode) },
    { MP_ROM_QSTR(MP_QSTR_encode), MP_ROM_PTR(&qrcode_encode_obj) },
};
static MP_DEFINE_CONST_DICT(qrcode_globals, qrcode_globals_table);

const mp_obj_module_t krux_qrcode_module = {
    .base = { &mp_type_module },
    .globals = (mp_obj_dict_t *)&qrcode_globals,
};
MP_REGISTER_MODULE(MP_QSTR_qrcode, krux_qrcode_module);
