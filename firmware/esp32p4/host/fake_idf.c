/*
 * The MIT License (MIT)
 * Copyright (c) 2021-2026 Krux contributors
 *
 * Stands in for ESP-IDF in the PC build: a 16 MB flash chip kept in memory and
 * an ST7796 panel that decodes the SPI traffic of mod_lcd.c into an image. The
 * panel is mirrored, inverted and BGR as described by the board, so a wrong
 * command shows up as a wrong picture.
 */
#include <stdio.h>
#include <string.h>

#include "krux_fake_idf.h"
#include "py/obj.h"
#include "py/runtime.h"

#define FLASH_SIZE (16 * 1024 * 1024)
#define W KRUX_LCD_WIDTH
#define H KRUX_LCD_HEIGHT

/****************************** Flash ******************************/

static uint8_t flash[FLASH_SIZE];
static const esp_partition_t user_data = { 0xD00000, 0x300000 };

static bool in_flash(uint32_t addr, uint32_t len) {
    return (uint64_t)addr + len <= FLASH_SIZE;
}

esp_err_t esp_flash_read(void *chip, void *buf, uint32_t addr, uint32_t len) {
    if (!in_flash(addr, len)) {
        return ESP_FAIL;
    }
    memcpy(buf, flash + addr, len);
    return ESP_OK;
}

esp_err_t esp_flash_write(void *chip, const void *buf, uint32_t addr, uint32_t len) {
    if (!in_flash(addr, len)) {
        return ESP_FAIL;
    }
    // NOR flash: a write only clears bits
    for (uint32_t i = 0; i < len; i++) {
        flash[addr + i] &= ((const uint8_t *)buf)[i];
    }
    return ESP_OK;
}

esp_err_t esp_flash_erase_region(void *chip, uint32_t addr, uint32_t len) {
    if (!in_flash(addr, len) || addr % 4096 || len % 4096) {
        return ESP_FAIL;
    }
    memset(flash + addr, 0xFF, len);
    return ESP_OK;
}

const esp_partition_t *esp_partition_find_first(int type, int subtype, const char *label) {
    return strcmp(label, "vfs") == 0 ? &user_data : NULL;
}

/****************************** Panel ******************************/

static struct {
    bool data, inverted, on, awake;
    uint8_t cmd, madctl, args[4];
    size_t received;
    int x1, x2, y1, y2, x, y;
    uint16_t memory[H][W];
    unsigned writes, off_screen;
    size_t max_transfer;
} panel;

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
        panel.off_screen++;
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
    panel.writes++;
    if (!panel.data) {
        panel.cmd = bytes[0];
        panel.received = 0;
        panel.x = panel.x1;
        panel.y = panel.y1;
        switch (panel.cmd) {
            case 0x11: panel.awake = true; break;
            case 0x20: panel.inverted = false; break;
            case 0x21: panel.inverted = true; break;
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

/****************************** hostsim module ******************************/

// flash_load(path), flash_save(path)
static mp_obj_t host_flash_load(mp_obj_t path) {
    memset(flash, 0xFF, sizeof(flash));
    FILE *f = fopen(mp_obj_str_get_str(path), "rb");
    size_t n = 0;
    if (f != NULL) {
        n = fread(flash, 1, sizeof(flash), f);
        fclose(f);
    }
    return mp_obj_new_int(n);
}
static MP_DEFINE_CONST_FUN_OBJ_1(host_flash_load_obj, host_flash_load);

static mp_obj_t host_flash_save(mp_obj_t path) {
    FILE *f = fopen(mp_obj_str_get_str(path), "wb");
    if (f == NULL || fwrite(flash, 1, sizeof(flash), f) != sizeof(flash)) {
        mp_raise_OSError(5);
    }
    fclose(f);
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_1(host_flash_save_obj, host_flash_save);

static mp_obj_t host_flash_readinto(mp_obj_t addr, mp_obj_t buf) {
    mp_buffer_info_t b;
    mp_get_buffer_raise(buf, &b, MP_BUFFER_WRITE);
    return mp_obj_new_int(esp_flash_read(NULL, b.buf, mp_obj_get_int(addr), b.len));
}
static MP_DEFINE_CONST_FUN_OBJ_2(host_flash_readinto_obj, host_flash_readinto);

static mp_obj_t host_flash_write(mp_obj_t addr, mp_obj_t buf) {
    mp_buffer_info_t b;
    mp_get_buffer_raise(buf, &b, MP_BUFFER_READ);
    return mp_obj_new_int(esp_flash_write(NULL, b.buf, mp_obj_get_int(addr), b.len));
}
static MP_DEFINE_CONST_FUN_OBJ_2(host_flash_write_obj, host_flash_write);

static mp_obj_t host_flash_erase(mp_obj_t addr, mp_obj_t len) {
    return mp_obj_new_int(esp_flash_erase_region(NULL, mp_obj_get_int(addr), mp_obj_get_int(len)));
}
static MP_DEFINE_CONST_FUN_OBJ_2(host_flash_erase_obj, host_flash_erase);

// (number of SPI transfers, pixels sent outside of the screen)
static mp_obj_t host_panel_stats(void) {
    mp_obj_t items[2] = { mp_obj_new_int(panel.writes), mp_obj_new_int(panel.off_screen) };
    return mp_obj_new_tuple(2, items);
}
static MP_DEFINE_CONST_FUN_OBJ_0(host_panel_stats_obj, host_panel_stats);

// The RGB565 colour a person would see at (x, y)
static uint16_t visible(int x, int y) {
    uint16_t c = panel.memory[y][KRUX_LCD_MIRROR ? W - 1 - x : x];
    if (panel.inverted != KRUX_LCD_INVERT) {
        c = ~c;
    }
    if (((panel.madctl & 0x08) != 0) != KRUX_LCD_BGR) {
        c = c << 11 | (c & 0x07E0) | c >> 11;
    }
    return panel.on && panel.awake ? c : 0;
}

static mp_obj_t host_panel_pixel(mp_obj_t x, mp_obj_t y) {
    return mp_obj_new_int(visible(mp_obj_get_int(x), mp_obj_get_int(y)));
}
static MP_DEFINE_CONST_FUN_OBJ_2(host_panel_pixel_obj, host_panel_pixel);

// Saves what a person would see, as a PPM image
static mp_obj_t host_screenshot(mp_obj_t path) {
    FILE *f = fopen(mp_obj_str_get_str(path), "wb");
    if (f == NULL) {
        mp_raise_OSError(5);
    }
    fprintf(f, "P6 %d %d 255\n", W, H);
    for (int y = 0; y < H; y++) {
        for (int x = 0; x < W; x++) {
            const uint16_t c = visible(x, y);
            uint8_t rgb[3] = { (c >> 11) << 3, ((c >> 5) & 0x3F) << 2, (c & 0x1F) << 3 };
            fwrite(rgb, 1, 3, f);
        }
    }
    fclose(f);
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_1(host_screenshot_obj, host_screenshot);

static mp_obj_t host_exit(mp_obj_t code) {
    fflush(stdout);
    _Exit(mp_obj_get_int(code));
}
static MP_DEFINE_CONST_FUN_OBJ_1(host_exit_obj, host_exit);

extern const mp_obj_fun_builtin_fixed_t host_camera_load_obj;
extern const mp_obj_fun_builtin_fixed_t host_camera_wipe_obj;

static const mp_rom_map_elem_t hostsim_globals_table[] = {
    { MP_ROM_QSTR(MP_QSTR_camera_load), MP_ROM_PTR(&host_camera_load_obj) },
    { MP_ROM_QSTR(MP_QSTR_camera_wipe), MP_ROM_PTR(&host_camera_wipe_obj) },
    { MP_ROM_QSTR(MP_QSTR___name__), MP_ROM_QSTR(MP_QSTR_hostsim) },
    { MP_ROM_QSTR(MP_QSTR_flash_load), MP_ROM_PTR(&host_flash_load_obj) },
    { MP_ROM_QSTR(MP_QSTR_flash_save), MP_ROM_PTR(&host_flash_save_obj) },
    { MP_ROM_QSTR(MP_QSTR_flash_readinto), MP_ROM_PTR(&host_flash_readinto_obj) },
    { MP_ROM_QSTR(MP_QSTR_flash_write), MP_ROM_PTR(&host_flash_write_obj) },
    { MP_ROM_QSTR(MP_QSTR_flash_erase), MP_ROM_PTR(&host_flash_erase_obj) },
    { MP_ROM_QSTR(MP_QSTR_panel_pixel), MP_ROM_PTR(&host_panel_pixel_obj) },
    { MP_ROM_QSTR(MP_QSTR_panel_stats), MP_ROM_PTR(&host_panel_stats_obj) },
    { MP_ROM_QSTR(MP_QSTR_screenshot), MP_ROM_PTR(&host_screenshot_obj) },
    { MP_ROM_QSTR(MP_QSTR_exit), MP_ROM_PTR(&host_exit_obj) },
};
static MP_DEFINE_CONST_DICT(hostsim_globals, hostsim_globals_table);

const mp_obj_module_t hostsim_module = {
    .base = { &mp_type_module },
    .globals = (mp_obj_dict_t *)&hostsim_globals,
};
MP_REGISTER_MODULE(MP_QSTR_hostsim, hostsim_module);
