/*
 * The MIT License (MIT)
 * Copyright (c) 2021-2026 Krux contributors
 *
 * _camera: turns camera frames into the 320x240 images Krux works with. The
 * sensor module (shims/sensor.py) is built on it.
 */

#include <string.h>

#include "camera_hw.h"
#include "esp_cache.h"
#include "esp_heap_caps.h"
#include "mbedtls/platform_util.h"
#include "mod_image.h"
#include "py/mperrno.h"
#include "py/runtime.h"

// With the board in portrait the image is shown 240 wide and 320 high
#define VIEW_W (KRUX_IMAGE_HEIGHT)
#define VIEW_H (KRUX_IMAGE_WIDTH)
#define FRAME_TIMEOUT_MS (2000)

// As on the K210 there is a single image, which each snapshot overwrites
static krux_image_t image = { .base = { &krux_image_type }, .w = KRUX_IMAGE_WIDTH, .h = KRUX_IMAGE_HEIGHT };

// The channels of an RGB565 pixel spread apart, so that four can be added
#define SPREAD(p) (((p) | (uint32_t)(p) << 16) & 0x07E0F81F)
#define UNSPREAD(s) ((uint16_t)(((s) & 0x07E0F81F) | ((s) & 0x07E0F81F) >> 16))

static inline uint8_t luma(uint16_t p) {
    // Weights 0.299, 0.587 and 0.114 over the 5, 6 and 5 bit channels
    return ((p >> 11) * 630 + ((p >> 5) & 0x3F) * 608 + (p & 0x1F) * 240) >> 8;
}

// Krux draws images with the display in landscape, so they are stored lying on
// their side: x grows from the top to the bottom of the view, and y from its right to its left.
static void convert(const uint16_t *frame, int scale, bool gray) {
    const int w = VIEW_W * scale, h = VIEW_H * scale;
    const uint16_t *crop = frame + (KRUX_CAM_HEIGHT - h) / 2 * KRUX_CAM_WIDTH + (KRUX_CAM_WIDTH - w) / 2;

    image.luma_w = w;
    image.luma_h = h;
    for (int y = 0; y < h; y++) {
        const uint16_t *in = crop + y * KRUX_CAM_WIDTH;
        uint8_t *out = image.luma + y * w;
        for (int x = 0; x < w; x++) {
            out[x] = luma(in[x]);
        }
    }
    image.gray = gray;
    if (gray) {
        for (int y = 0; y < VIEW_H; y++) {
            const uint8_t *in = image.luma + y * scale * w;
            uint8_t *out = (uint8_t *)image.pixels + (VIEW_W - 1) * KRUX_IMAGE_WIDTH + y;
            for (int x = 0; x < VIEW_W; x++, out -= KRUX_IMAGE_WIDTH) {
                const uint8_t *a = in + scale * x;
                *out = scale == 2 ? (a[0] + a[1] + a[w] + a[w + 1]) >> 2 : a[0];
            }
        }
        return;
    }
    for (int y = 0; y < VIEW_H; y++) {
        const uint16_t *in = crop + y * scale * KRUX_CAM_WIDTH;
        uint16_t *out = (uint16_t *)image.pixels + (VIEW_W - 1) * KRUX_IMAGE_WIDTH + y;
        for (int x = 0; x < VIEW_W; x++, out -= KRUX_IMAGE_WIDTH) {
            uint16_t p = in[x];
            if (scale == 2) {
                const uint16_t *a = in + 2 * x, *b = a + KRUX_CAM_WIDTH;
                const uint32_t sum = SPREAD(a[0]) + SPREAD(a[1]) + SPREAD(b[0]) + SPREAD(b[1]);
                p = UNSPREAD(sum >> 2);
            }
            *out = __builtin_bswap16(p);
        }
    }
}

static mp_obj_t camera_start(void) {
    if (image.pixels == NULL) {
        image.pixels = heap_caps_malloc(KRUX_IMAGE_WIDTH * KRUX_IMAGE_HEIGHT * 2, MALLOC_CAP_SPIRAM);
    }
    if (image.luma == NULL) {
        image.luma = heap_caps_malloc(VIEW_W * 2 * VIEW_H * 2, MALLOC_CAP_SPIRAM);
    }
    if (image.pixels == NULL || image.luma == NULL) {
        mp_raise_OSError(MP_ENOMEM);
    }
    const int err = krux_cam_start();
    if (err != 0) {
        mp_raise_msg_varg(&mp_type_RuntimeError, MP_ERROR_TEXT("camera error 0x%x"), err);
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_0(camera_start_obj, camera_start);

#ifdef KRUX_CAM_PWDN_GPIO
static mp_obj_t camera_power(mp_obj_t enable) {
    const int err = krux_cam_power(mp_obj_is_true(enable));
    if (err != 0) {
        mp_raise_msg_varg(&mp_type_RuntimeError, MP_ERROR_TEXT("camera error 0x%x"), err);
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_1(camera_power_obj, camera_power);
#endif

static void wipe(void *buf, size_t size) {
    if (buf != NULL) {
        mbedtls_platform_zeroize(buf, size);
        // Out of the cache and into the RAM
        esp_cache_msync(buf, size, ESP_CACHE_MSYNC_FLAG_DIR_C2M | ESP_CACHE_MSYNC_FLAG_UNALIGNED);
    }
}

// Before a restart. The camera is stopped first, or it would go on writing frames.
void krux_camera_wipe(void) {
    krux_cam_stop();
    krux_image_release_decoder();
    wipe(image.luma, VIEW_W * 2 * VIEW_H * 2);
    wipe(image.pixels, KRUX_IMAGE_WIDTH * KRUX_IMAGE_HEIGHT * 2);
}

// The last image stays, Krux hashes it after stopping the camera
static mp_obj_t camera_stop(void) {
    krux_cam_stop();
    krux_image_release_decoder();
    if (image.luma != NULL) {
        memset(image.luma, 0, VIEW_W * 2 * VIEW_H * 2);
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_0(camera_stop_obj, camera_stop);

static const uint16_t *next_frame(void) {
    const uint16_t *frame = krux_cam_frame(FRAME_TIMEOUT_MS);
    if (frame == NULL) {
        mp_raise_msg(&mp_type_RuntimeError, MP_ERROR_TEXT("no image from the camera"));
    }
    return frame;
}

static mp_obj_t camera_skip(void) {
    next_frame();
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_0(camera_skip_obj, camera_skip);

// snapshot(zoom, gray): zoomed in, an image pixel is a camera pixel, and not 2x2
static mp_obj_t camera_snapshot(mp_obj_t zoom, mp_obj_t gray) {
    convert(next_frame(), mp_obj_is_true(zoom) ? 1 : 2, mp_obj_is_true(gray));
    return MP_OBJ_FROM_PTR(&image);
}
static MP_DEFINE_CONST_FUN_OBJ_2(camera_snapshot_obj, camera_snapshot);

static const mp_rom_map_elem_t camera_globals_table[] = {
    { MP_ROM_QSTR(MP_QSTR___name__), MP_ROM_QSTR(MP_QSTR__camera) },
    #ifdef KRUX_CAM_PWDN_GPIO
    { MP_ROM_QSTR(MP_QSTR_power), MP_ROM_PTR(&camera_power_obj) },
    #endif
    { MP_ROM_QSTR(MP_QSTR_start), MP_ROM_PTR(&camera_start_obj) },
    { MP_ROM_QSTR(MP_QSTR_stop), MP_ROM_PTR(&camera_stop_obj) },
    { MP_ROM_QSTR(MP_QSTR_skip), MP_ROM_PTR(&camera_skip_obj) },
    { MP_ROM_QSTR(MP_QSTR_snapshot), MP_ROM_PTR(&camera_snapshot_obj) },
};
static MP_DEFINE_CONST_DICT(camera_globals, camera_globals_table);

const mp_obj_module_t krux_camera_module = {
    .base = { &mp_type_module },
    .globals = (mp_obj_dict_t *)&camera_globals,
};
MP_REGISTER_MODULE(MP_QSTR__camera, krux_camera_module);
