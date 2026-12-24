/*
 * The MIT License (MIT)
 * Copyright (c) 2021-2026 Krux contributors
 */
#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "py/obj.h"

#define KRUX_IMAGE_WIDTH (320)
#define KRUX_IMAGE_HEIGHT (240)

typedef struct {
    mp_obj_base_t base;
    int w, h;
    bool gray;
    // RGB565 in the byte order of the panel, as in MaixPy, or one byte per pixel
    // in grayscale images
    void *pixels;
    // The same scene for the QR code decoder, in grayscale, with all the detail
    // the camera has and not rotated. Only in images from the camera.
    uint8_t *luma;
    int luma_w, luma_h;
} krux_image_t;

extern const mp_obj_type_t krux_image_type;

// A gray level as a pixel for the panel
static inline uint16_t krux_gray_to_rgb565(uint8_t gray) {
    return __builtin_bswap16((gray >> 3) << 11 | (gray >> 2) << 5 | gray >> 3);
}

// Frees and wipes the memory of the QR code decoder
void krux_image_release_decoder(void);
