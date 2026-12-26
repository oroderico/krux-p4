/*
 * The MIT License (MIT)
 * Copyright (c) 2021-2026 Krux contributors
 *
 * An ST7796 or ST7789 panel that decodes the SPI traffic of panel_spi.c into an image. It is
 * mirrored, inverted and BGR as described by the board, so a wrong command shows up as
 * a wrong picture.
 */
#include "fake_panel.h"

#if !KRUX_LCD_DSI

#include "krux_fake_idf.h"

#define W KRUX_LCD_WIDTH
#define H KRUX_LCD_HEIGHT

static struct {
    bool data, inverted, on, awake;
    uint8_t cmd, madctl, args[4];
    size_t received;
    int x1, x2, y1, y2, x, y;
    uint16_t memory[H][W];
    size_t max_transfer;
} panel;

unsigned fake_panel_writes, fake_panel_off_screen;

esp_err_t gpio_config(const gpio_config_t *config) {
    return ESP_OK;
}

esp_err_t gpio_set_level(int pin, uint32_t level) {
    if (pin == KRUX_LCD_DC_GPIO) {
        panel.data = level;
    }
    return ESP_OK;
}

esp_err_t spi_bus_initialize(int host, const spi_bus_config_t *config, int dma) {
    panel.max_transfer = config->max_transfer_sz;
    return ESP_OK;
}

esp_err_t spi_bus_add_device(int host, const spi_device_interface_config_t *config, spi_device_handle_t *out) {
    *out = &panel;
    return ESP_OK;
}

static void panel_pixel(uint16_t color) {
    const bool swap = panel.madctl & 0x20;
    int col = swap ? panel.y : panel.x;
    int row = swap ? panel.x : panel.y;
    if (panel.y <= panel.y2 && col < W && row < H) {
        col = panel.madctl & 0x40 ? W - 1 - col : col;
        row = panel.madctl & 0x80 ? H - 1 - row : row;
        panel.memory[row][col] = color;
    } else {
        fake_panel_off_screen++;
    }
    if (++panel.x > panel.x2) {
        panel.x = panel.x1;
        panel.y++;
    }
}

esp_err_t spi_device_polling_transmit(spi_device_handle_t dev, spi_transaction_t *t) {
    const uint8_t *bytes = t->flags & SPI_TRANS_USE_TXDATA ? t->tx_data : t->tx_buffer;
    const size_t len = t->length / 8;
    if (len > panel.max_transfer || len > 32767) {
        return ESP_FAIL;
    }
    fake_panel_writes++;
    if (!panel.data) {
        panel.cmd = bytes[0];
        panel.received = 0;
        panel.x = panel.x1;
        panel.y = panel.y1;
        switch (panel.cmd) {
            case 0x01: panel.on = panel.awake = panel.inverted = false; panel.madctl = 0; break;
            case 0x10: panel.awake = false; break;
            case 0x11: panel.awake = true; break;
            case 0x20: panel.inverted = false; break;
            case 0x21: panel.inverted = true; break;
            case 0x28: panel.on = false; break;
            case 0x29: panel.on = true; break;
        }
        return ESP_OK;
    }
    if (panel.cmd == 0x2C) {
        for (size_t i = 0; i + 1 < len; i += 2) {
            panel_pixel(bytes[i] << 8 | bytes[i + 1]);
        }
        return ESP_OK;
    }
    for (size_t i = 0; i < len && panel.received < 4; i++) {
        panel.args[panel.received++] = bytes[i];
    }
    if (panel.cmd == 0x36) {
        panel.madctl = panel.args[0];
    } else if (panel.cmd == 0x2A && panel.received == 4) {
        panel.x1 = panel.args[0] << 8 | panel.args[1];
        panel.x2 = panel.args[2] << 8 | panel.args[3];
    } else if (panel.cmd == 0x2B && panel.received == 4) {
        panel.y1 = panel.args[0] << 8 | panel.args[1];
        panel.y2 = panel.args[2] << 8 | panel.args[3];
    }
    return ESP_OK;
}

uint16_t fake_panel_visible(int x, int y) {
    uint16_t c = panel.memory[y][KRUX_LCD_MIRROR ? W - 1 - x : x];
    if (panel.inverted != KRUX_LCD_INVERT) {
        c = ~c;
    }
    if (((panel.madctl & 0x08) != 0) != KRUX_LCD_BGR) {
        c = c << 11 | (c & 0x07E0) | c >> 11;
    }
    return panel.on && panel.awake ? c : 0;
}

#endif
