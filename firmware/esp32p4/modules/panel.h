/*
 * The MIT License (MIT)
 * Copyright (c) 2021-2026 Krux contributors
 *
 * What the lcd module needs from a display: panel_spi.c drives the ones on an SPI bus
 * and panel_dsi.c, for boards with KRUX_LCD_DSI, the ones on MIPI DSI.
 */
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "py/runtime.h"

// The lcd module composes the pixels in one DMA capable buffer of this many, which
// the panels may use as well while nothing is being drawn
#define KRUX_STRIPE_PIXELS (12800)

// Rotations 0 and 2 are landscape, 1 and 3 portrait, as in MaixPy. Inversion, mirroring
// and the order of red and blue are relative to how the panel of the board has to be
// driven, so that Krux asks for none of them on every board that looks right.
typedef struct {
    uint8_t rotation;
    bool mirror;
    bool swap_red_blue;
} krux_orientation_t;

// Sets the panel up, still off. It may be called again.
void krux_panel_start(uint16_t *stripe, const krux_orientation_t *orientation, bool invert);
void krux_panel_orient(const krux_orientation_t *orientation);
void krux_panel_on(void);
void krux_panel_command(uint8_t cmd, const uint8_t *data, size_t len);

// Shows w x h pixels, in RGB565 with the bytes swapped, that fit the screen
void krux_panel_write(int x, int y, int w, int h, const uint16_t *pixels);

// Forgets the picture, which may show a seed. Only for before a restart: a panel without
// a memory of its own is turned off.
void krux_panel_wipe(void);

static inline void krux_panel_check(int err) {
    if (err != 0) {
        mp_raise_msg_varg(&mp_type_RuntimeError, MP_ERROR_TEXT("lcd error 0x%x"), err);
    }
}
