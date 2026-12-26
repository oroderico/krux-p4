/*
 * The MIT License (MIT)
 * Copyright (c) 2021-2026 Krux contributors
 *
 * The panel of the PC build
 */
#pragma once

#include <stdint.h>

#include "py/mpconfig.h"

#if KRUX_LCD_DSI
#define FAKE_PANEL_W KRUX_PANEL_WIDTH
#define FAKE_PANEL_H KRUX_PANEL_HEIGHT
#else
#define FAKE_PANEL_W KRUX_LCD_WIDTH
#define FAKE_PANEL_H KRUX_LCD_HEIGHT
#endif

extern unsigned fake_panel_writes, fake_panel_off_screen;

// The RGB565 colour a person would see at (x, y)
uint16_t fake_panel_visible(int x, int y);
