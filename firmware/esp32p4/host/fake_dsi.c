/*
 * The MIT License (MIT)
 * Copyright (c) 2021-2026 Krux contributors
 *
 * A MIPI DSI panel that shows the frame buffer of panel_dsi.c, but only what was
 * written back from the cache, as the DMA of the ESP32-P4 does.
 */
#include "fake_panel.h"

#if KRUX_LCD_DSI

#include <string.h>

#include "krux_fake_idf.h"

#define W FAKE_PANEL_W
#define H FAKE_PANEL_H

static uint16_t cached[H][W], ram[H][W];
static bool inverted, on, awake, out_of_reset, streaming;

unsigned fake_panel_writes, fake_panel_off_screen;

int fake_cache_msync(void *start, size_t size) {
    const size_t offset = (uint8_t *)start - (uint8_t *)cached;
    if ((uint8_t *)start >= (uint8_t *)cached && offset < sizeof(cached)) {
        if (offset + size > sizeof(cached)) {
            return ESP_FAIL;
        }
        memcpy((uint8_t *)ram + offset, start, size);
        fake_panel_writes++;
    }
    return ESP_OK;
}

esp_err_t gpio_config(const gpio_config_t *config) {
    return ESP_OK;
}

esp_err_t gpio_set_level(int pin, uint32_t level) {
    if (pin == KRUX_LCD_RST_GPIO) {
        out_of_reset = level;
        inverted = on = awake = false;
    }
    return ESP_OK;
}

esp_err_t esp_ldo_acquire_channel(const esp_ldo_channel_config_t *config, esp_ldo_channel_handle_t *out) {
    return config->chan_id == 3 && config->voltage_mv == 2500 ? ESP_OK : ESP_FAIL;
}

esp_err_t esp_lcd_new_dsi_bus(const esp_lcd_dsi_bus_config_t *config, esp_lcd_dsi_bus_handle_t *out) {
    *out = &cached;
    return ESP_OK;
}

esp_err_t esp_lcd_new_panel_io_dbi(void *bus, const esp_lcd_dbi_io_config_t *config, esp_lcd_panel_io_handle_t *out) {
    *out = &cached;
    return ESP_OK;
}

esp_err_t esp_lcd_new_panel_dpi(void *bus, const esp_lcd_dpi_panel_config_t *config, esp_lcd_panel_handle_t *out) {
    *out = &cached;
    return config->video_timing.h_size == W && config->video_timing.v_size == H ? ESP_OK : ESP_FAIL;
}

esp_err_t esp_lcd_panel_init(esp_lcd_panel_handle_t panel) {
    streaming = true;
    return ESP_OK;
}

esp_err_t esp_lcd_dpi_panel_get_frame_buffer(esp_lcd_panel_handle_t panel, uint32_t count, void **out, ...) {
    *out = cached;
    return ESP_OK;
}

esp_err_t esp_lcd_panel_io_tx_param(esp_lcd_panel_io_handle_t io, int cmd, const void *data, size_t len) {
    if (!out_of_reset) {
        return ESP_FAIL;
    }
    switch (cmd) {
        case 0x11: awake = true; break;
        case 0x20: inverted = false; break;
        case 0x21: inverted = true; break;
        case 0x28: on = false; break;
        case 0x29: on = true; break;
    }
    return ESP_OK;
}

uint16_t fake_panel_visible(int x, int y) {
    const uint16_t c = inverted ? ~ram[y][x] : ram[y][x];
    return streaming && on && awake ? c : 0;
}

#endif
