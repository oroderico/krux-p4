/*
 * The MIT License (MIT)
 * Copyright (c) 2021-2026 Krux contributors
 *
 * Lets the native modules written for the K210's MicroPython v1.11 fork compile
 * unmodified against current MicroPython. Include it first, then the original
 * source, then krux_compat_end.h and the module registration.
 */
#pragma once

// Warnings in the K210 sources are not ours to fix here
#pragma GCC diagnostic ignored "-Wpointer-sign"
#pragma GCC diagnostic ignored "-Wunused-function"
#pragma GCC diagnostic ignored "-Wunused-variable"

#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "py/builtin.h"
#include "py/mperrno.h"
#include "py/obj.h"
#include "py/objstr.h"
#include "py/runtime.h"

// Error messages were plain strings, now they are a distinct type
static inline MP_NORETURN void krux_raise_msg(const mp_obj_type_t *type, const char *msg) {
    mp_raise_msg_varg(type, MP_ERROR_TEXT("%s"), msg);
}
#undef MP_ERROR_TEXT
#define MP_ERROR_TEXT(x) (x)
#define mp_raise_ValueError(msg) krux_raise_msg(&mp_type_ValueError, msg)
#define mp_raise_msg(type, msg) krux_raise_msg(type, msg)

// The type argument was replaced by one function per type
static inline mp_obj_t krux_obj_from_vstr(const mp_obj_type_t *type, vstr_t *vstr) {
    if (type == &mp_type_bytes) {
        return mp_obj_new_bytes_from_vstr(vstr);
    }
    return mp_obj_new_str_from_vstr(vstr);
}
#define mp_obj_new_str_from_vstr(type, vstr) krux_obj_from_vstr(type, vstr)

#define STATIC static

// The enable flag was dropped. The wrapper registers the module itself, because
// MicroPython finds registrations by scanning for this exact macro.
#pragma push_macro("MP_REGISTER_MODULE")
#undef MP_REGISTER_MODULE
#define MP_REGISTER_MODULE(...)
