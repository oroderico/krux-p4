/*
 * The MIT License (MIT)
 * Copyright (c) 2021-2026 Krux contributors
 *
 * flash: raw access to the SPI flash by absolute address, as in the K210
 * firmware. Reads reach the whole chip. Erases are limited to the user data
 * partition: Krux knows K210 firmware addresses, and on the ESP32-P4 those hold
 * the bootloader and the running application. Elsewhere writes only go to blank
 * sectors, which is what Krux needs to fill the unused flash with entropy.
 */

#include <string.h>

#include "esp_flash.h"
#include "esp_heap_caps.h"
#include "esp_partition.h"
#include "py/mperrno.h"
#include "py/obj.h"
#include "py/runtime.h"

#define SECTOR_SIZE (4096)

static bool in_user_data(mp_int_t addr, mp_int_t size) {
    const esp_partition_t *part = esp_partition_find_first(ESP_PARTITION_TYPE_DATA, ESP_PARTITION_SUBTYPE_ANY, "vfs");
    return part != NULL && addr >= 0 && size >= 0
        && (uint32_t)addr >= part->address
        && (uint64_t)addr + size <= (uint64_t)part->address + part->size;
}

static bool is_blank(const uint8_t *sector) {
    for (size_t i = 0; i < SECTOR_SIZE; i++) {
        if (sector[i] != 0xFF) {
            return false;
        }
    }
    return true;
}

static mp_obj_t flash_read(mp_obj_t addr_in, mp_obj_t size_in) {
    mp_int_t size = mp_obj_get_int(size_in);
    if (size < 0) {
        mp_raise_ValueError(MP_ERROR_TEXT("error reading flash"));
    }
    vstr_t vstr;
    vstr_init_len(&vstr, size);
    if (esp_flash_read(NULL, vstr.buf, mp_obj_get_int(addr_in), size) != ESP_OK) {
        mp_raise_ValueError(MP_ERROR_TEXT("error reading flash"));
    }
    return mp_obj_new_bytes_from_vstr(&vstr);
}
static MP_DEFINE_CONST_FUN_OBJ_2(flash_read_obj, flash_read);

// Like the K210 driver, erases the sectors it touches and keeps their other
// contents
static mp_obj_t flash_write(mp_obj_t addr_in, mp_obj_t buf_in) {
    mp_int_t addr = mp_obj_get_int(addr_in);
    mp_buffer_info_t src;
    mp_get_buffer_raise(buf_in, &src, MP_BUFFER_READ);
    if (addr < 0) {
        mp_raise_ValueError(MP_ERROR_TEXT("error writing to flash"));
    }

    // From external RAM, where the Python heap is, ESP-IDF programs 32 bytes at a
    // time instead of whole pages
    uint8_t *sector = heap_caps_malloc(SECTOR_SIZE, MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    if (sector == NULL) {
        mp_raise_OSError(MP_ENOMEM);
    }
    const uint8_t *data = src.buf;
    size_t left = src.len;
    esp_err_t err = ESP_OK;
    while (left > 0 && err == ESP_OK) {
        uint32_t base = addr & ~(SECTOR_SIZE - 1);
        size_t offset = addr - base;
        size_t len = MIN(left, SECTOR_SIZE - offset);
        err = esp_flash_read(NULL, sector, base, SECTOR_SIZE);
        bool blank = err == ESP_OK && is_blank(sector);
        if (err == ESP_OK && !blank) {
            if (!in_user_data(base, SECTOR_SIZE)) {
                heap_caps_free(sector);
                mp_raise_ValueError(MP_ERROR_TEXT("flash region is read-only"));
            }
            err = esp_flash_erase_region(NULL, base, SECTOR_SIZE);
        }
        if (err == ESP_OK) {
            memcpy(sector + offset, data, len);
            err = esp_flash_write(NULL, sector, base, SECTOR_SIZE);
        }
        addr += len;
        data += len;
        left -= len;
    }
    heap_caps_free(sector);
    if (err != ESP_OK) {
        mp_raise_ValueError(MP_ERROR_TEXT("error writing to flash"));
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_2(flash_write_obj, flash_write);

static mp_obj_t flash_erase(mp_obj_t addr_in, mp_obj_t size_in) {
    mp_int_t addr = mp_obj_get_int(addr_in);
    mp_int_t size = mp_obj_get_int(size_in);
    if (size != 4096 && size != 65536) {
        mp_raise_ValueError(MP_ERROR_TEXT("error erasing flash"));
    }
    if (!in_user_data(addr, size)) {
        mp_raise_ValueError(MP_ERROR_TEXT("flash region is read-only"));
    }
    if (esp_flash_erase_region(NULL, addr, size) != ESP_OK) {
        mp_raise_ValueError(MP_ERROR_TEXT("error erasing flash"));
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_2(flash_erase_obj, flash_erase);

static const mp_rom_map_elem_t flash_globals_table[] = {
    { MP_ROM_QSTR(MP_QSTR___name__), MP_ROM_QSTR(MP_QSTR_flash) },
    { MP_ROM_QSTR(MP_QSTR_read), MP_ROM_PTR(&flash_read_obj) },
    { MP_ROM_QSTR(MP_QSTR_write), MP_ROM_PTR(&flash_write_obj) },
    { MP_ROM_QSTR(MP_QSTR_erase), MP_ROM_PTR(&flash_erase_obj) },
};
static MP_DEFINE_CONST_DICT(flash_globals, flash_globals_table);

const mp_obj_module_t krux_flash_module = {
    .base = { &mp_type_module },
    .globals = (mp_obj_dict_t *)&flash_globals,
};
MP_REGISTER_MODULE(MP_QSTR_flash, krux_flash_module);
