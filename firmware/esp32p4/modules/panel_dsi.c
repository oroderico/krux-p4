/*
 * The MIT License (MIT)
 * Copyright (c) 2021-2026 Krux contributors
 *
 * An ST7701 of 480x800 on MIPI DSI. It has no memory: the ESP32-P4 sends it the frame
 * buffer, which is in PSRAM, over and over.
 *
 * Krux draws on a screen of 320x533, as large as the ones it knows, that shows 1.5
 * times larger. The idea is from kkdao's port of Krux to the ESP32-P4. Every 2x2
 * pixels of the drawing become 3x3 of the panel, where the ones in the middle are the
 * average of their neighbours. The drawing is kept as well, because what is drawn may
 * start in the middle of such a block.
 *
 * Timing and set-up adapted from Kern (MIT), components/wave_43. The register values
 * are the ones of Waveshare's esp32_p4_wifi6_touch_lcd_4_3 component (Apache-2.0).
 */

#include "py/mpconfig.h"

#if KRUX_LCD_DSI

#include <string.h>

#include "driver/gpio.h"
#include "esp_cache.h"
#include "esp_heap_caps.h"
#include "esp_lcd_mipi_dsi.h"
#include "esp_lcd_panel_io.h"
#include "esp_lcd_panel_ops.h"
#include "esp_ldo_regulator.h"
#include "esp_rom_sys.h"
#include "panel.h"
#include "py/mperrno.h"
#include "py/mphal.h"

#define W KRUX_LCD_WIDTH
#define H KRUX_LCD_HEIGHT
#define PANEL_W KRUX_PANEL_WIDTH
#define PANEL_H KRUX_PANEL_HEIGHT
_Static_assert(W % 2 == 0 && W * 3 / 2 == PANEL_W && (H * 3 + 1) / 2 == PANEL_H, "the scale is 1.5");

#define FRAME_US (20000) // a bit more than what a frame takes

#define DRAWING_BYTES (W * H * 2)
#define FRAME_BYTES (PANEL_W * PANEL_H * 2)

// The MIPI PHY is powered by the internal regulator number 3, as the camera's is
#define PHY_LDO_CHANNEL (3)
#define PHY_LDO_MV (2500)

#define CMD_SLPOUT (0x11)
#define CMD_INVOFF (0x20)
#define CMD_INVON (0x21)
#define CMD_DISPOFF (0x28)
#define CMD_DISPON (0x29)
#define CMD_MADCTL (0x36)
#define CMD_COLMOD (0x3A)
#define CMD_BANK (0xFF)

typedef struct {
    uint8_t cmd;
    uint8_t len;
    uint8_t data[16];
} panel_cmd_t;

static const panel_cmd_t st7701_init[] = {
    { CMD_BANK, 5, { 0x77, 0x01, 0x00, 0x00, 0x00 } },
    { CMD_MADCTL, 1, { 0x00 } },
    { CMD_COLMOD, 1, { 0x55 } }, // 16 bits per pixel
    { CMD_BANK, 5, { 0x77, 0x01, 0x00, 0x00, 0x13 } },
    { 0xEF, 1, { 0x08 } },
    { CMD_BANK, 5, { 0x77, 0x01, 0x00, 0x00, 0x10 } },
    { 0xC0, 2, { 0x63, 0x00 } },
    { 0xC1, 2, { 0x0D, 0x02 } },
    { 0xC2, 2, { 0x17, 0x08 } },
    { 0xCC, 1, { 0x10 } },
    { 0xB0, 16, { 0x40, 0xC9, 0x94, 0x0E, 0x10, 0x05, 0x0B, 0x09, 0x08, 0x26, 0x04, 0x52, 0x10, 0x69, 0x6B, 0x69 } },
    { 0xB1, 16, { 0x40, 0xD2, 0x98, 0x0C, 0x92, 0x07, 0x09, 0x08, 0x07, 0x25, 0x02, 0x0E, 0x0C, 0x6E, 0x78, 0x55 } },
    { CMD_BANK, 5, { 0x77, 0x01, 0x00, 0x00, 0x11 } },
    { 0xB0, 1, { 0x5D } },
    { 0xB1, 1, { 0x4E } },
    { 0xB2, 1, { 0x87 } },
    { 0xB3, 1, { 0x80 } },
    { 0xB5, 1, { 0x4E } },
    { 0xB7, 1, { 0x85 } },
    { 0xB8, 1, { 0x21 } },
    { 0xB9, 2, { 0x10, 0x1F } },
    { 0xBB, 1, { 0x03 } },
    { 0xBC, 1, { 0x00 } },
    { 0xC1, 1, { 0x78 } },
    { 0xC2, 1, { 0x78 } },
    { 0xD0, 1, { 0x88 } },
    { 0xE0, 3, { 0x00, 0x3A, 0x02 } },
    { 0xE1, 11, { 0x04, 0xA0, 0x00, 0xA0, 0x05, 0xA0, 0x00, 0xA0, 0x00, 0x40, 0x40 } },
    { 0xE2, 13, { 0x30, 0x00, 0x40, 0x40, 0x32, 0xA0, 0x00, 0xA0, 0x00, 0xA0, 0x00, 0xA0, 0x00 } },
    { 0xE3, 4, { 0x00, 0x00, 0x33, 0x33 } },
    { 0xE4, 2, { 0x44, 0x44 } },
    { 0xE5, 16, { 0x09, 0x2E, 0xA0, 0xA0, 0x0B, 0x30, 0xA0, 0xA0, 0x05, 0x2A, 0xA0, 0xA0, 0x07, 0x2C, 0xA0, 0xA0 } },
    { 0xE6, 4, { 0x00, 0x00, 0x33, 0x33 } },
    { 0xE7, 2, { 0x44, 0x44 } },
    { 0xE8, 16, { 0x08, 0x2D, 0xA0, 0xA0, 0x0A, 0x2F, 0xA0, 0xA0, 0x04, 0x29, 0xA0, 0xA0, 0x06, 0x2B, 0xA0, 0xA0 } },
    { 0xEB, 7, { 0x00, 0x00, 0x4E, 0x4E, 0x00, 0x00, 0x00 } },
    { 0xEC, 2, { 0x08, 0x01 } },
    { 0xED, 16, { 0xB0, 0x2B, 0x98, 0xA4, 0x56, 0x7F, 0xFF, 0xFF, 0xFF, 0xFF, 0xF7, 0x65, 0x4A, 0x89, 0xB2, 0x0B } },
    { 0xEF, 6, { 0x08, 0x08, 0x08, 0x45, 0x3F, 0x54 } },
    { CMD_BANK, 5, { 0x77, 0x01, 0x00, 0x00, 0x00 } },
};

// Both hold plain RGB565, upright as seen with the board in portrait
static uint16_t *drawing; // W x H
static uint16_t *frame; // PANEL_W x PANEL_H
static esp_lcd_panel_io_handle_t io;
static krux_orientation_t look;

void krux_panel_command(uint8_t cmd, const uint8_t *data, size_t len) {
    krux_panel_check(esp_lcd_panel_io_tx_param(io, cmd, data, len));
}

void krux_panel_orient(const krux_orientation_t *orientation) {
    look = *orientation;
}

static void start_bus(esp_lcd_panel_handle_t *panel) {
    esp_ldo_channel_handle_t ldo;
    const esp_ldo_channel_config_t ldo_config = { .chan_id = PHY_LDO_CHANNEL, .voltage_mv = PHY_LDO_MV };
    krux_panel_check(esp_ldo_acquire_channel(&ldo_config, &ldo));

    esp_lcd_dsi_bus_handle_t bus;
    const esp_lcd_dsi_bus_config_t bus_config = {
        .bus_id = 0,
        .num_data_lanes = 2,
        .lane_bit_rate_mbps = KRUX_LCD_LANE_MBPS,
    };
    krux_panel_check(esp_lcd_new_dsi_bus(&bus_config, &bus));
    mp_hal_delay_ms(50);

    const esp_lcd_dbi_io_config_t io_config = { .virtual_channel = 0, .lcd_cmd_bits = 8, .lcd_param_bits = 8 };
    krux_panel_check(esp_lcd_new_panel_io_dbi(bus, &io_config, &io));

    const esp_lcd_dpi_panel_config_t config = {
        .virtual_channel = 0,
        .dpi_clk_src = MIPI_DSI_DPI_CLK_SRC_DEFAULT,
        .dpi_clock_freq_mhz = KRUX_LCD_CLOCK_MHZ,
        .in_color_format = LCD_COLOR_FMT_RGB565,
        .out_color_format = LCD_COLOR_FMT_RGB565,
        .num_fbs = 1,
        .video_timing = {
            .h_size = PANEL_W,
            .v_size = PANEL_H,
            .hsync_back_porch = 42,
            .hsync_pulse_width = 12,
            .hsync_front_porch = 42,
            .vsync_back_porch = 2,
            .vsync_pulse_width = 8,
            .vsync_front_porch = 60,
        },
    };
    krux_panel_check(esp_lcd_new_panel_dpi(bus, &config, panel));
}

void krux_panel_start(uint16_t *stripe, const krux_orientation_t *orientation, bool invert) {
    (void)stripe;
    krux_panel_orient(orientation);
    if (frame == NULL) {
        drawing = heap_caps_calloc(1, DRAWING_BYTES, MALLOC_CAP_SPIRAM);
        if (drawing == NULL) {
            mp_raise_OSError(MP_ENOMEM);
        }
        esp_lcd_panel_handle_t panel;
        start_bus(&panel);

        const gpio_config_t reset = { .pin_bit_mask = 1ULL << KRUX_LCD_RST_GPIO, .mode = GPIO_MODE_OUTPUT };
        krux_panel_check(gpio_config(&reset));
        gpio_set_level(KRUX_LCD_RST_GPIO, 0);
        mp_hal_delay_ms(10);
        gpio_set_level(KRUX_LCD_RST_GPIO, 1);
        mp_hal_delay_ms(120);
        for (size_t i = 0; i < MP_ARRAY_SIZE(st7701_init); i++) {
            krux_panel_command(st7701_init[i].cmd, st7701_init[i].data, st7701_init[i].len);
        }
        krux_panel_command(CMD_SLPOUT, NULL, 0);
        mp_hal_delay_ms(120);
        // From here on the frame buffer, which the driver cleared, is being sent
        krux_panel_check(esp_lcd_panel_init(panel));
        krux_panel_check(esp_lcd_dpi_panel_get_frame_buffer(panel, 1, (void **)&frame));
    }
    krux_panel_command(invert ? CMD_INVON : CMD_INVOFF, NULL, 0);
}

void krux_panel_on(void) {
    krux_panel_command(CMD_DISPON, NULL, 0);
}

static inline uint16_t average(uint16_t a, uint16_t b) {
    return (a & b) + (((a ^ b) & 0xF7DE) >> 1);
}

// Writes the frame buffer from the drawing, from (x1, y1) to (x2, y2), both included
static void enlarge(int x1, int y1, int x2, int y2) {
    x1 &= ~1;
    y1 &= ~1;
    for (int y = y1; y <= y2; y += 2) {
        const uint16_t *upper = drawing + y * W;
        const uint16_t *lower = y + 1 < H ? upper + W : upper;
        uint16_t *out = frame + y / 2 * 3 * PANEL_W + x1 / 2 * 3;
        const bool third = y / 2 * 3 + 2 < PANEL_H;
        for (int x = x1; x <= x2; x += 2, out += 3) {
            const uint16_t a = upper[x], b = upper[x + 1], c = lower[x], d = lower[x + 1];
            const uint16_t ab = average(a, b), cd = average(c, d);
            out[0] = a;
            out[1] = ab;
            out[2] = b;
            out[PANEL_W] = average(a, c);
            out[PANEL_W + 1] = average(ab, cd);
            out[PANEL_W + 2] = average(b, d);
            if (third) {
                out[PANEL_W * 2] = c;
                out[PANEL_W * 2 + 1] = cd;
                out[PANEL_W * 2 + 2] = d;
            }
        }
    }
    const int first = y1 / 2 * 3;
    const int end = MIN(y2 / 2 * 3 + 3, PANEL_H);
    // Out of the cache, for the DMA to see it
    esp_cache_msync(frame + first * PANEL_W, (end - first) * PANEL_W * 2,
        ESP_CACHE_MSYNC_FLAG_DIR_C2M | ESP_CACHE_MSYNC_FLAG_UNALIGNED);
}

void krux_panel_write(int x, int y, int w, int h, const uint16_t *pixels) {
    // Where the first pixel goes, and how far the next ones to the right and below are.
    // In landscape x grows from the top to the bottom of the portrait view with
    // rotation 2, the one Krux uses, as on most of its devices.
    int first, right, down;
    if (look.mirror) {
        x = (look.rotation & 1 ? W : H) - 1 - x;
    }
    switch (look.rotation) {
        case 0:
            first = (H - 1 - x) * W + y;
            right = -W;
            down = 1;
            break;
        case 1:
            first = y * W + x;
            right = 1;
            down = W;
            break;
        case 2:
            first = x * W + W - 1 - y;
            right = W;
            down = -1;
            break;
        default:
            first = (H - 1 - y) * W + W - 1 - x;
            right = -1;
            down = -W;
            break;
    }
    if (look.mirror) {
        right = -right;
    }
    for (int row = 0; row < h; row++) {
        uint16_t *out = drawing + first + row * down;
        for (int col = 0; col < w; col++, out += right) {
            uint16_t color = __builtin_bswap16(*pixels++);
            if (look.swap_red_blue) {
                color = color << 11 | (color & 0x07E0) | color >> 11;
            }
            *out = color;
        }
    }
    const int last = first + (w - 1) * right + (h - 1) * down;
    enlarge(MIN(first % W, last % W), MIN(first / W, last / W), MAX(first % W, last % W), MAX(first / W, last / W));
}

void krux_panel_wipe(void) {
    if (frame == NULL) {
        return;
    }
    // The panel turns blue when pixels stop coming, as in a restart. Off, it stays black.
    // Errors are ignored, what matters is the wipe, and the wait keeps Python stopped.
    esp_lcd_panel_io_tx_param(io, CMD_DISPOFF, NULL, 0);
    esp_rom_delay_us(FRAME_US);
    memset(drawing, 0, DRAWING_BYTES);
    esp_cache_msync(drawing, DRAWING_BYTES, ESP_CACHE_MSYNC_FLAG_DIR_C2M | ESP_CACHE_MSYNC_FLAG_UNALIGNED);
    memset(frame, 0, FRAME_BYTES);
    esp_cache_msync(frame, FRAME_BYTES, ESP_CACHE_MSYNC_FLAG_DIR_C2M | ESP_CACHE_MSYNC_FLAG_UNALIGNED);
}

#endif
