/*
 * The MIT License (MIT)
 * Copyright (c) 2021-2026 Krux contributors
 *
 * An ST7796 or an ST7789 on an SPI bus, which keep the picture in their own memory.
 *
 * Panel wiring and set-up adapted from Kern (MIT), components/wave_35. The
 * ST7796 register values are the defaults of Espressif's esp_lcd_st7796
 * component (Apache-2.0).
 */

#include "py/mpconfig.h"

#if !KRUX_LCD_DSI

#include <string.h>

#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "panel.h"
#include "py/mphal.h"

#define CMD_SWRESET (0x01)
#define CMD_SLPIN (0x10)
#define CMD_SLPOUT (0x11)
#define CMD_INVOFF (0x20)
#define CMD_INVON (0x21)
#define CMD_DISPOFF (0x28)
#define CMD_DISPON (0x29)
#define CMD_CASET (0x2A)
#define CMD_RASET (0x2B)
#define CMD_RAMWR (0x2C)
#define CMD_MADCTL (0x36)
#define CMD_COLMOD (0x3A)

#define MADCTL_MY (0x80)
#define MADCTL_MX (0x40)
#define MADCTL_MV (0x20)
#define MADCTL_BGR (0x08)

// One stripe goes out per transaction. The peripheral cannot send more than 32 KB at
// once, and its DMA cannot read PSRAM.
_Static_assert(KRUX_STRIPE_PIXELS * 2 <= 32767, "too much for one transaction");

#if !KRUX_LCD_ST7789
typedef struct {
    uint8_t cmd;
    uint8_t len;
    uint8_t data[14];
} panel_cmd_t;

// Command set 2 is unlocked by the first two and locked by the last two
static const panel_cmd_t st7796_init[] = {
    { 0xF0, 1, { 0xC3 } },
    { 0xF0, 1, { 0x96 } },
    { 0xB4, 1, { 0x01 } },
    { 0xB7, 1, { 0xC6 } },
    { 0xE8, 8, { 0x40, 0x8A, 0x00, 0x00, 0x29, 0x19, 0xA5, 0x33 } },
    { 0xC1, 1, { 0x06 } },
    { 0xC2, 1, { 0xA7 } },
    { 0xC5, 1, { 0x18 } },
    { 0xE0, 14, { 0xF0, 0x09, 0x0B, 0x06, 0x04, 0x15, 0x2F, 0x54, 0x42, 0x3C, 0x17, 0x14, 0x18, 0x1B } },
    { 0xE1, 14, { 0xF0, 0x09, 0x0B, 0x06, 0x04, 0x03, 0x2D, 0x43, 0x42, 0x3B, 0x16, 0x14, 0x17, 0x1B } },
    { 0xF0, 1, { 0x3C } },
    { 0xF0, 1, { 0x69 } },
};
#endif

static spi_device_handle_t spi;
static uint8_t *dma_buffer;

static void spi_send(const void *data, size_t len, bool is_command) {
    if (len == 0) {
        return;
    }
    spi_transaction_t t = { .length = len * 8 };
    if (len <= sizeof(t.tx_data)) {
        t.flags = SPI_TRANS_USE_TXDATA;
        memcpy(t.tx_data, data, len);
    } else {
        t.tx_buffer = data;
    }
    gpio_set_level(KRUX_LCD_DC_GPIO, is_command ? 0 : 1);
    krux_panel_check(spi_device_polling_transmit(spi, &t));
}

void krux_panel_command(uint8_t cmd, const uint8_t *data, size_t len) {
    spi_send(&cmd, 1, true);
    if (len > 4) {
        // The stripe is DMA capable, flash and stack may not be
        memcpy(dma_buffer, data, len);
        data = dma_buffer;
    }
    spi_send(data, len, false);
}

void krux_panel_orient(const krux_orientation_t *look) {
    // MaixPy's DIR_* values for each rotation, and the ones it uses for
    // mirrored panels. The panel of this board is wired mirrored.
    static const uint8_t normal[4] = {
        MADCTL_MV | MADCTL_MY, 0, MADCTL_MV | MADCTL_MX, MADCTL_MX | MADCTL_MY
    };
    static const uint8_t mirrored[4] = {
        MADCTL_MV, MADCTL_MX, MADCTL_MV | MADCTL_MX | MADCTL_MY, MADCTL_MY
    };
    const bool is_landscape = (look->rotation & 1) == 0;
    const bool mirror = look->mirror != KRUX_LCD_MIRROR;
    const bool bgr = look->swap_red_blue != KRUX_LCD_BGR;
    const int rotation = look->rotation ^ (KRUX_LCD_TURN_LANDSCAPE && is_landscape ? 2 : 0);
    const uint8_t value = (mirror ? mirrored : normal)[rotation] | (bgr ? MADCTL_BGR : 0);
    krux_panel_command(CMD_MADCTL, &value, 1);
}

void krux_panel_write(int x, int y, int w, int h, const uint16_t *pixels) {
    // The commands use no more than 4 bytes, so they leave the stripe as it is
    const int x2 = x + w - 1, y2 = y + h - 1;
    const uint8_t cols[4] = { x >> 8, x, x2 >> 8, x2 };
    const uint8_t rows[4] = { y >> 8, y, y2 >> 8, y2 };
    krux_panel_command(CMD_CASET, cols, 4);
    krux_panel_command(CMD_RASET, rows, 4);
    krux_panel_command(CMD_RAMWR, NULL, 0);
    spi_send(pixels, w * h * 2, false);
}

void krux_panel_start(uint16_t *stripe, const krux_orientation_t *look, bool invert) {
    dma_buffer = (uint8_t *)stripe;
    if (spi == NULL) {
        const gpio_config_t io = {
            .pin_bit_mask = 1ULL << KRUX_LCD_DC_GPIO
                #ifdef KRUX_LCD_RST_GPIO
                | 1ULL << KRUX_LCD_RST_GPIO
                #endif
            ,
            .mode = GPIO_MODE_OUTPUT,
        };
        krux_panel_check(gpio_config(&io));
        const spi_bus_config_t bus = {
            .sclk_io_num = KRUX_LCD_CLK_GPIO,
            .mosi_io_num = KRUX_LCD_MOSI_GPIO,
            .miso_io_num = GPIO_NUM_NC,
            .quadwp_io_num = GPIO_NUM_NC,
            .quadhd_io_num = GPIO_NUM_NC,
            .max_transfer_sz = KRUX_STRIPE_PIXELS * 2,
        };
        krux_panel_check(spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_CH_AUTO));
        const spi_device_interface_config_t dev = {
            .clock_speed_hz = KRUX_LCD_FREQ_HZ,
            .mode = KRUX_LCD_SPI_MODE,
            .spics_io_num = KRUX_LCD_CS_GPIO,
            .queue_size = 1,
            .flags = SPI_DEVICE_HALFDUPLEX | SPI_DEVICE_NO_DUMMY,
        };
        krux_panel_check(spi_bus_add_device(SPI2_HOST, &dev, &spi));
    }

    #ifdef KRUX_LCD_RST_GPIO
    gpio_set_level(KRUX_LCD_RST_GPIO, 0);
    mp_hal_delay_ms(10);
    gpio_set_level(KRUX_LCD_RST_GPIO, 1);
    #else
    krux_panel_command(CMD_SWRESET, NULL, 0);
    #endif
    mp_hal_delay_ms(120);

    krux_panel_command(CMD_SLPOUT, NULL, 0);
    mp_hal_delay_ms(120);
    krux_panel_orient(look);
    krux_panel_command(CMD_COLMOD, (const uint8_t[]) { 0x55 }, 1); // 16 bits per pixel
    #if !KRUX_LCD_ST7789 // which starts with good values
    for (size_t i = 0; i < MP_ARRAY_SIZE(st7796_init); i++) {
        krux_panel_command(st7796_init[i].cmd, st7796_init[i].data, st7796_init[i].len);
    }
    #endif
    krux_panel_command(invert != KRUX_LCD_INVERT ? CMD_INVON : CMD_INVOFF, NULL, 0);
}

void krux_panel_on(void) {
    krux_panel_command(CMD_DISPON, NULL, 0);
}

void krux_panel_wipe(void) {
    // Nothing of it is in the memory of the chip, but a panel without a reset would show
    // it until Krux starts again
    #ifndef KRUX_LCD_RST_GPIO
    if (spi != NULL) {
        krux_panel_command(CMD_DISPOFF, NULL, 0);
        krux_panel_command(CMD_SLPIN, NULL, 0);
    }
    #endif
}

#endif
