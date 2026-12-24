/*
 * The MIT License (MIT)
 * Copyright (c) 2021-2026 Krux contributors
 *
 * lcd: the part of the MaixPy lcd module that Krux uses, for SPI panels on the
 * ESP32-P4. Drawing follows the K210 module: immediate, no frame buffer, same
 * coordinates and same colours.
 *
 * Colours are RGB565 with the bytes swapped (red is 0x00F8), so storing them
 * as little endian integers yields the byte order the panel expects.
 *
 * Panel wiring and set-up adapted from Kern (MIT), components/wave_35. The
 * ST7796 register values are the defaults of Espressif's esp_lcd_st7796
 * component (Apache-2.0).
 */

#include <math.h>
#include <string.h>

#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "esp_heap_caps.h"
#include "krux_font.h"
#include "mod_image.h"
#include "py/mperrno.h"
#include "py/mphal.h"
#include "py/obj.h"
#include "py/objstr.h"
#include "py/runtime.h"
#include "py/unicode.h"

#define CMD_SLPOUT (0x11)
#define CMD_INVOFF (0x20)
#define CMD_INVON (0x21)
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

// One stripe goes out per SPI transaction. The peripheral cannot send more than
// 32 KB at once, and its DMA cannot read PSRAM. 12800 pixels hold a full width
// line of text in either orientation.
#define STRIPE_PIXELS (12800)

#define COLOR_BLACK (0x0000)
#define COLOR_WHITE (0xFFFF)
#define COLOR_RED (0x00F8)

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

static struct {
    spi_device_handle_t spi;
    uint16_t *stripe;
    bool ready;
    uint8_t rotation;
    // Relative to how this board's panel has to be driven, so that Krux asks
    // for "not inverted, not mirrored, RGB" on every board that looks right
    bool mirror;
    bool invert;
    bool swap_red_blue;
} lcd;

/****************************** SPI ******************************/

static void check(esp_err_t err) {
    if (err != ESP_OK) {
        mp_raise_msg_varg(&mp_type_RuntimeError, MP_ERROR_TEXT("lcd error 0x%x"), err);
    }
}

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
    check(spi_device_polling_transmit(lcd.spi, &t));
}

static void send_cmd(uint8_t cmd, const uint8_t *data, size_t len) {
    spi_send(&cmd, 1, true);
    if (len > 4) {
        // The stripe is DMA capable, flash and stack may not be
        memcpy(lcd.stripe, data, len);
        data = (const uint8_t *)lcd.stripe;
    }
    spi_send(data, len, false);
}

/****************************** Geometry ******************************/

// Rotations 0 and 2 are landscape, 1 and 3 portrait, as in MaixPy
static bool is_landscape(void) {
    return (lcd.rotation & 1) == 0;
}

static int lcd_w(void) {
    return is_landscape() ? KRUX_LCD_HEIGHT : KRUX_LCD_WIDTH;
}

static int lcd_h(void) {
    return is_landscape() ? KRUX_LCD_WIDTH : KRUX_LCD_HEIGHT;
}

static void apply_madctl(void) {
    // MaixPy's DIR_* values for each rotation, and the ones it uses for
    // mirrored panels. The panel of this board is wired mirrored.
    static const uint8_t normal[4] = {
        MADCTL_MV | MADCTL_MY, 0, MADCTL_MV | MADCTL_MX, MADCTL_MX | MADCTL_MY
    };
    static const uint8_t mirrored[4] = {
        MADCTL_MV, MADCTL_MX, MADCTL_MV | MADCTL_MX | MADCTL_MY, MADCTL_MY
    };
    bool mirror = lcd.mirror != KRUX_LCD_MIRROR;
    bool bgr = lcd.swap_red_blue != KRUX_LCD_BGR;
    const int rotation = lcd.rotation ^ (KRUX_LCD_TURN_LANDSCAPE && is_landscape() ? 2 : 0);
    uint8_t value = (mirror ? mirrored : normal)[rotation] | (bgr ? MADCTL_BGR : 0);
    send_cmd(CMD_MADCTL, &value, 1);
}

static void set_window(int x, int y, int w, int h) {
    const int x2 = x + w - 1, y2 = y + h - 1;
    const uint8_t cols[4] = { x >> 8, x, x2 >> 8, x2 };
    const uint8_t rows[4] = { y >> 8, y, y2 >> 8, y2 };
    send_cmd(CMD_CASET, cols, 4);
    send_cmd(CMD_RASET, rows, 4);
    const uint8_t cmd = CMD_RAMWR;
    spi_send(&cmd, 1, true);
}

/****************************** Drawing ******************************/

static void check_ready(void) {
    if (!lcd.ready) {
        mp_raise_ValueError(MP_ERROR_TEXT("not init"));
    }
}

static int clip(int value, int max) {
    return value < 0 ? 0 : value > max ? max : value;
}

// Fills [x1, x2) x [y1, y2), clipped to the screen
static void fill(int x1, int y1, int x2, int y2, uint16_t color) {
    x1 = clip(x1, lcd_w());
    x2 = clip(x2, lcd_w());
    y1 = clip(y1, lcd_h());
    y2 = clip(y2, lcd_h());
    const int w = x2 - x1;
    if (w <= 0 || y2 <= y1) {
        return;
    }
    const int max_rows = STRIPE_PIXELS / w;
    const int first_rows = MIN(max_rows, y2 - y1);
    // The commands in between reuse no more than 4 bytes, through tx_data, so
    // the stripe is filled only once
    for (int i = 0; i < first_rows * w; i++) {
        lcd.stripe[i] = color;
    }
    for (int y = y1; y < y2; y += max_rows) {
        const int rows = MIN(max_rows, y2 - y);
        set_window(x1, y, w, rows);
        spi_send(lcd.stripe, rows * w * 2, false);
    }
}

// Sends the stripe, holding a w x h image, to (x, y) clipping what falls off
// the right and the bottom
static void draw_stripe(int x, int y, int w, int h) {
    const int visible_w = MIN(w, lcd_w() - x);
    const int visible_h = MIN(h, lcd_h() - y);
    if (x < 0 || y < 0 || visible_w <= 0 || visible_h <= 0) {
        return;
    }
    if (visible_w < w) {
        for (int row = 1; row < visible_h; row++) {
            memmove(lcd.stripe + row * visible_w, lcd.stripe + row * w, visible_w * 2);
        }
    }
    set_window(x, y, visible_w, visible_h);
    spi_send(lcd.stripe, visible_w * visible_h * 2, false);
}

// Quadrants: 0 all, 1 top right, 2 top left, 3 bottom left, 4 bottom right
static void fill_circle(int x0, int y0, int radius, int quadrant, uint16_t color) {
    #define HLINE(x1, x2, y) fill(x1, y, x2, (y) + 1, color)
    int x = radius, y = 0, err = 0;
    while (x >= y) {
        if (quadrant == 0 || quadrant == 1) {
            HLINE(x0, x0 + x, y0 - y);
            HLINE(x0, x0 + y, y0 - x);
        }
        if (quadrant == 0 || quadrant == 2) {
            HLINE(x0 - x, x0, y0 - y);
            HLINE(x0 - y, x0, y0 - x);
        }
        if (quadrant == 0 || quadrant == 3) {
            HLINE(x0 - x, x0, y0 + y);
            HLINE(x0 - y, x0, y0 + x);
        }
        if (quadrant == 0 || quadrant == 4) {
            HLINE(x0, x0 + x, y0 + y);
            HLINE(x0, x0 + y, y0 + x);
        }
        y += 1;
        err += 1 + 2 * y;
        if (2 * (err - x) + 1 > 0) {
            x -= 1;
            err += 1 - 2 * x;
        }
    }
    #undef HLINE
}

// Horizontal and vertical lines only. The end pixel is not drawn.
static void line(int x1, int y1, int x2, int y2, uint16_t color) {
    if (y1 == y2) {
        fill(x1, y1, x2, y1 + 1, color);
    } else if (x1 == x2) {
        fill(x1, y1, x1 + 1, y2, color);
    }
}

// An integer in the panel's format or an (r, g, b) tuple
static uint16_t get_color(mp_obj_t arg) {
    if (mp_obj_is_int(arg)) {
        return mp_obj_get_int(arg);
    }
    mp_obj_t *rgb;
    mp_obj_get_array_fixed_n(arg, 3, &rgb);
    const int r = clip(mp_obj_get_int(rgb[0]), 255);
    const int g = clip(mp_obj_get_int(rgb[1]), 255);
    const int b = clip(mp_obj_get_int(rgb[2]), 255);
    return __builtin_bswap16(((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3));
}

/****************************** Module functions ******************************/

// init(invert=False, ...). The other MaixPy arguments describe K210 wiring and
// are ignored: here it comes from the board definition.
static mp_obj_t py_lcd_init(size_t n_args, const mp_obj_t *pos_args, mp_map_t *kw_args) {
    mp_map_elem_t *invert = mp_map_lookup(kw_args, MP_OBJ_NEW_QSTR(MP_QSTR_invert), MP_MAP_LOOKUP);

    if (lcd.stripe == NULL) {
        lcd.stripe = heap_caps_aligned_alloc(64, STRIPE_PIXELS * 2, MALLOC_CAP_DMA | MALLOC_CAP_INTERNAL);
        if (lcd.stripe == NULL) {
            mp_raise_OSError(MP_ENOMEM);
        }
    }
    if (lcd.spi == NULL) {
        const gpio_config_t io = {
            .pin_bit_mask = (1ULL << KRUX_LCD_DC_GPIO) | (1ULL << KRUX_LCD_RST_GPIO),
            .mode = GPIO_MODE_OUTPUT,
        };
        check(gpio_config(&io));
        const spi_bus_config_t bus = {
            .sclk_io_num = KRUX_LCD_CLK_GPIO,
            .mosi_io_num = KRUX_LCD_MOSI_GPIO,
            .miso_io_num = GPIO_NUM_NC,
            .quadwp_io_num = GPIO_NUM_NC,
            .quadhd_io_num = GPIO_NUM_NC,
            .max_transfer_sz = STRIPE_PIXELS * 2,
        };
        check(spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_CH_AUTO));
        const spi_device_interface_config_t dev = {
            .clock_speed_hz = KRUX_LCD_FREQ_HZ,
            .mode = KRUX_LCD_SPI_MODE,
            .spics_io_num = KRUX_LCD_CS_GPIO,
            .queue_size = 1,
            .flags = SPI_DEVICE_HALFDUPLEX | SPI_DEVICE_NO_DUMMY,
        };
        check(spi_bus_add_device(SPI2_HOST, &dev, &lcd.spi));
    }

    lcd.rotation = 0;
    lcd.mirror = false;
    lcd.swap_red_blue = false;
    lcd.invert = invert != NULL && mp_obj_is_true(invert->value);

    gpio_set_level(KRUX_LCD_RST_GPIO, 0);
    mp_hal_delay_ms(10);
    gpio_set_level(KRUX_LCD_RST_GPIO, 1);
    mp_hal_delay_ms(120);

    send_cmd(CMD_SLPOUT, NULL, 0);
    mp_hal_delay_ms(120);
    apply_madctl();
    send_cmd(CMD_COLMOD, (const uint8_t[]) { 0x55 }, 1); // 16 bits per pixel
    for (size_t i = 0; i < MP_ARRAY_SIZE(st7796_init); i++) {
        send_cmd(st7796_init[i].cmd, st7796_init[i].data, st7796_init[i].len);
    }
    send_cmd(lcd.invert != KRUX_LCD_INVERT ? CMD_INVON : CMD_INVOFF, NULL, 0);
    lcd.ready = true;
    // Clear before turning the display on, its memory holds noise at power up
    fill(0, 0, lcd_w(), lcd_h(), COLOR_BLACK);
    send_cmd(CMD_DISPON, NULL, 0);
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_KW(py_lcd_init_obj, 0, py_lcd_init);

static mp_obj_t py_lcd_width(void) {
    return MP_OBJ_NEW_SMALL_INT(lcd_w());
}
static MP_DEFINE_CONST_FUN_OBJ_0(py_lcd_width_obj, py_lcd_width);

static mp_obj_t py_lcd_height(void) {
    return MP_OBJ_NEW_SMALL_INT(lcd_h());
}
static MP_DEFINE_CONST_FUN_OBJ_0(py_lcd_height_obj, py_lcd_height);

static mp_obj_t py_lcd_rotation(size_t n_args, const mp_obj_t *args) {
    if (n_args > 0) {
        check_ready();
        mp_int_t rotation = mp_obj_get_int(args[0]);
        if (rotation < 0 || rotation > 3) {
            mp_raise_ValueError(MP_ERROR_TEXT("value:[0,3]"));
        }
        lcd.rotation = rotation;
        apply_madctl();
    }
    return MP_OBJ_NEW_SMALL_INT(lcd.rotation);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(py_lcd_rotation_obj, 0, 1, py_lcd_rotation);

static mp_obj_t py_lcd_mirror(size_t n_args, const mp_obj_t *args) {
    if (n_args > 0) {
        check_ready();
        lcd.mirror = mp_obj_is_true(args[0]);
        apply_madctl();
    }
    return mp_obj_new_bool(lcd.mirror);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(py_lcd_mirror_obj, 0, 1, py_lcd_mirror);

static mp_obj_t py_lcd_bgr_to_rgb(size_t n_args, const mp_obj_t *args) {
    if (n_args > 0) {
        check_ready();
        lcd.swap_red_blue = mp_obj_is_true(args[0]);
        apply_madctl();
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(py_lcd_bgr_to_rgb_obj, 0, 1, py_lcd_bgr_to_rgb);

// register(address, value or list of values)
static mp_obj_t py_lcd_register(mp_obj_t reg_in, mp_obj_t data_in) {
    check_ready();
    uint8_t data[32];
    size_t len = 1;
    if (mp_obj_is_int(data_in)) {
        data[0] = mp_obj_get_int(data_in);
    } else {
        mp_obj_t *items;
        mp_obj_get_array(data_in, &len, &items);
        if (len > sizeof(data)) {
            mp_raise_ValueError(NULL);
        }
        for (size_t i = 0; i < len; i++) {
            data[i] = mp_obj_get_int(items[i]);
        }
    }
    send_cmd(mp_obj_get_int(reg_in), data, len);
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_2(py_lcd_register_obj, py_lcd_register);

static mp_obj_t py_lcd_clear(size_t n_args, const mp_obj_t *args) {
    check_ready();
    fill(0, 0, lcd_w(), lcd_h(), n_args > 0 ? get_color(args[0]) : COLOR_BLACK);
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(py_lcd_clear_obj, 0, 1, py_lcd_clear);

// fill_rectangle(x, y, w, h, color[, radius])
static mp_obj_t py_lcd_fill_rectangle(size_t n_args, const mp_obj_t *args) {
    check_ready();
    const int x0 = mp_obj_get_int(args[0]);
    const int y0 = mp_obj_get_int(args[1]);
    const int w = mp_obj_get_int(args[2]);
    const int h = mp_obj_get_int(args[3]);
    const uint16_t color = get_color(args[4]);
    const int x1 = x0 + w, y1 = y0 + h;
    int radius = n_args > 5 ? mp_obj_get_int(args[5]) : 0;
    radius = MIN(radius, MIN(w, h) / 2 - 1);
    if (radius <= 0) {
        fill(x0, y0, x1, y1, color);
        return mp_const_none;
    }
    fill_circle(x1 - radius - 1, y0 + radius, radius, 1, color);
    fill_circle(x0 + radius, y0 + radius, radius, 2, color);
    fill_circle(x0 + radius, y1 - radius - 1, radius, 3, color);
    fill_circle(x1 - radius - 1, y1 - radius - 1, radius, 4, color);
    fill(x0 + radius, y0, x1 - radius, y1, color);
    fill(x0, y0 + radius + 1, x0 + radius, y1 - radius - 1, color);
    fill(x1 - radius, y0 + radius + 1, x1, y1 - radius - 1, color);
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(py_lcd_fill_rectangle_obj, 5, 6, py_lcd_fill_rectangle);

// draw_line(x1, y1, x2, y2, color)
static mp_obj_t py_lcd_draw_line(size_t n_args, const mp_obj_t *args) {
    check_ready();
    line(mp_obj_get_int(args[0]), mp_obj_get_int(args[1]),
        mp_obj_get_int(args[2]), mp_obj_get_int(args[3]), get_color(args[4]));
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(py_lcd_draw_line_obj, 5, 5, py_lcd_draw_line);

// draw_outline(x, y, w, h, color)
static mp_obj_t py_lcd_draw_outline(size_t n_args, const mp_obj_t *args) {
    check_ready();
    const int x0 = mp_obj_get_int(args[0]);
    const int y0 = mp_obj_get_int(args[1]);
    const int x1 = x0 + mp_obj_get_int(args[2]);
    const int y1 = y0 + mp_obj_get_int(args[3]);
    const uint16_t color = get_color(args[4]);
    line(x0, y0, x1, y0, color);
    line(x0, y1, x1, y1, color);
    line(x0, y0, x0, y1, color);
    line(x1, y0, x1, y1, color);
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(py_lcd_draw_outline_obj, 5, 5, py_lcd_draw_outline);

// draw_circle(x, y, radius, quadrant, color)
static mp_obj_t py_lcd_draw_circle(size_t n_args, const mp_obj_t *args) {
    check_ready();
    fill_circle(mp_obj_get_int(args[0]), mp_obj_get_int(args[1]),
        mp_obj_get_int(args[2]), mp_obj_get_int(args[3]), get_color(args[4]));
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(py_lcd_draw_circle_obj, 5, 5, py_lcd_draw_circle);

static mp_obj_t py_lcd_string_width_px(mp_obj_t str) {
    size_t len;
    const byte *s = (const byte *)mp_obj_str_get_data(str, &len);
    int width = 0;
    for (const byte *p = s; p < s + len; p = utf8_next_char(p)) {
        width += krux_font_glyph(utf8_get_char(p)).width;
    }
    return MP_OBJ_NEW_SMALL_INT(width);
}
static MP_DEFINE_CONST_FUN_OBJ_1(py_lcd_string_width_px_obj, py_lcd_string_width_px);

static mp_obj_t py_lcd_string_has_wide_glyph(mp_obj_t str) {
    size_t len;
    const byte *s = (const byte *)mp_obj_str_get_data(str, &len);
    for (const byte *p = s; p < s + len; p = utf8_next_char(p)) {
        if (krux_font_is_wide(utf8_get_char(p))) {
            return MP_OBJ_NEW_SMALL_INT(1);
        }
    }
    return MP_OBJ_NEW_SMALL_INT(0);
}
static MP_DEFINE_CONST_FUN_OBJ_1(py_lcd_string_has_wide_glyph_obj, py_lcd_string_has_wide_glyph);

// draw_string(x, y, text[, color[, background]])
static mp_obj_t py_lcd_draw_string(size_t n_args, const mp_obj_t *args) {
    check_ready();
    int x = mp_obj_get_int(args[0]);
    const int y = mp_obj_get_int(args[1]);
    size_t len;
    const byte *s = (const byte *)mp_obj_str_get_data(args[2], &len);
    const byte *end = s + len;
    const uint16_t color = n_args > 3 ? get_color(args[3]) : COLOR_RED;
    const uint16_t background = n_args > 4 ? get_color(args[4]) : COLOR_BLACK;
    const int height = krux_font_height();
    const int max_width = STRIPE_PIXELS / height;

    // The text goes out in runs that fit the stripe
    while (s < end && x < lcd_w()) {
        const byte *run_end = s;
        int width = 0;
        while (run_end < end) {
            krux_glyph_t glyph = krux_font_glyph(utf8_get_char(run_end));
            if (width + glyph.width > max_width) {
                break;
            }
            width += glyph.width;
            run_end = utf8_next_char(run_end);
        }
        int glyph_x = 0;
        for (; s < run_end; s = utf8_next_char(s)) {
            krux_glyph_t glyph = krux_font_glyph(utf8_get_char(s));
            for (int row = 0; row < height; row++) {
                uint16_t *out = lcd.stripe + row * width + glyph_x;
                for (int col = 0; col < glyph.width; col++) {
                    const bool on = glyph.bitmap != NULL && row < glyph.height && krux_glyph_pixel(&glyph, col, row);
                    out[col] = on ? color : background;
                }
            }
            glyph_x += glyph.width;
        }
        draw_stripe(x, y, width, height);
        x += width;
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(py_lcd_draw_string_obj, 3, 5, py_lcd_draw_string);

// draw_qr_code_binary(x, y, modules, width[, dark[, light[, background]]])
// modules is a bitmap of size * size bits, least significant bit first
static mp_obj_t py_lcd_draw_qr_code_binary(size_t n_args, const mp_obj_t *args) {
    check_ready();
    const int x0 = mp_obj_get_int(args[0]);
    const int y0 = mp_obj_get_int(args[1]);
    mp_buffer_info_t code;
    mp_get_buffer_raise(args[2], &code, MP_BUFFER_READ);
    const uint8_t *bits = code.buf;
    const int max_width = mp_obj_get_int(args[3]);
    const uint16_t dark = n_args > 4 ? get_color(args[4]) : COLOR_BLACK;
    const uint16_t light = n_args > 5 ? get_color(args[5]) : COLOR_WHITE;
    const uint16_t background = n_args > 6 ? get_color(args[6]) : COLOR_BLACK;

    const int size = (int)sqrtf(code.len * 8);
    const int scale = max_width / (size + 2); // one module of border on each side
    if (size == 0 || scale == 0 || max_width > STRIPE_PIXELS) {
        return mp_const_none;
    }
    const int border = (max_width - size * scale) / 2;
    const int max_rows = STRIPE_PIXELS / max_width;
    for (int y = 0; y < max_width; y += max_rows) {
        const int rows = MIN(max_rows, max_width - y);
        uint16_t *out = lcd.stripe;
        for (int row = y; row < y + rows; row++) {
            const int qr_y = row >= border ? (row - border) / scale : size;
            for (int col = 0; col < max_width; col++) {
                const int qr_x = col >= border ? (col - border) / scale : size;
                if (qr_x >= size || qr_y >= size) {
                    *out++ = background;
                } else {
                    const int index = qr_y * size + qr_x;
                    *out++ = bits[index >> 3] & (1 << (index % 8)) ? dark : light;
                }
            }
        }
        draw_stripe(x0, y0 + y, max_width, rows);
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(py_lcd_draw_qr_code_binary_obj, 4, 7, py_lcd_draw_qr_code_binary);

// display(image, oft=(x, y), roi=(x, y, w, h)): roi is the part of the image to
// show, and oft where its corner goes
static mp_obj_t py_lcd_display(size_t n_args, const mp_obj_t *pos_args, mp_map_t *kw_args) {
    enum { ARG_image, ARG_roi, ARG_oft };
    static const mp_arg_t allowed_args[] = {
        { MP_QSTR_image, MP_ARG_REQUIRED | MP_ARG_OBJ, { .u_obj = MP_OBJ_NULL } },
        { MP_QSTR_roi, MP_ARG_KW_ONLY | MP_ARG_OBJ, { .u_rom_obj = MP_ROM_NONE } },
        { MP_QSTR_oft, MP_ARG_KW_ONLY | MP_ARG_OBJ, { .u_rom_obj = MP_ROM_NONE } },
    };
    mp_arg_val_t args[MP_ARRAY_SIZE(allowed_args)];
    mp_arg_parse_all(n_args, pos_args, kw_args, MP_ARRAY_SIZE(allowed_args), allowed_args, args);
    check_ready();
    if (!mp_obj_is_type(args[ARG_image].u_obj, &krux_image_type)) {
        mp_raise_TypeError(MP_ERROR_TEXT("not an image"));
    }
    const krux_image_t *image = MP_OBJ_TO_PTR(args[ARG_image].u_obj);
    int left = 0, top = 0, w = image->w, h = image->h, x0 = 0, y0 = 0;
    mp_obj_t *items;
    if (args[ARG_roi].u_obj != mp_const_none) {
        mp_obj_get_array_fixed_n(args[ARG_roi].u_obj, 4, &items);
        left = clip(mp_obj_get_int(items[0]), image->w);
        top = clip(mp_obj_get_int(items[1]), image->h);
        w = clip(mp_obj_get_int(items[2]), image->w - left);
        h = clip(mp_obj_get_int(items[3]), image->h - top);
    }
    if (args[ARG_oft].u_obj != mp_const_none) {
        mp_obj_get_array_fixed_n(args[ARG_oft].u_obj, 2, &items);
        x0 = mp_obj_get_int(items[0]);
        y0 = mp_obj_get_int(items[1]);
    }
    if (w == 0 || h == 0) {
        return mp_const_none;
    }
    const int max_rows = STRIPE_PIXELS / w;
    for (int y = 0; y < h; y += max_rows) {
        const int rows = MIN(max_rows, h - y);
        for (int row = 0; row < rows; row++) {
            const int first = (top + y + row) * image->w + left;
            uint16_t *out = lcd.stripe + row * w;
            if (image->gray) {
                const uint8_t *in = (const uint8_t *)image->pixels + first;
                for (int x = 0; x < w; x++) {
                    out[x] = krux_gray_to_rgb565(in[x]);
                }
            } else {
                memcpy(out, (const uint16_t *)image->pixels + first, w * 2);
            }
        }
        draw_stripe(x0, y0 + y, w, rows);
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_KW(py_lcd_display_obj, 1, py_lcd_display);

static const mp_rom_map_elem_t lcd_globals_table[] = {
    { MP_ROM_QSTR(MP_QSTR___name__), MP_ROM_QSTR(MP_QSTR_lcd) },
    { MP_ROM_QSTR(MP_QSTR_init), MP_ROM_PTR(&py_lcd_init_obj) },
    { MP_ROM_QSTR(MP_QSTR_width), MP_ROM_PTR(&py_lcd_width_obj) },
    { MP_ROM_QSTR(MP_QSTR_height), MP_ROM_PTR(&py_lcd_height_obj) },
    { MP_ROM_QSTR(MP_QSTR_rotation), MP_ROM_PTR(&py_lcd_rotation_obj) },
    { MP_ROM_QSTR(MP_QSTR_mirror), MP_ROM_PTR(&py_lcd_mirror_obj) },
    { MP_ROM_QSTR(MP_QSTR_bgr_to_rgb), MP_ROM_PTR(&py_lcd_bgr_to_rgb_obj) },
    { MP_ROM_QSTR(MP_QSTR_register), MP_ROM_PTR(&py_lcd_register_obj) },
    { MP_ROM_QSTR(MP_QSTR_clear), MP_ROM_PTR(&py_lcd_clear_obj) },
    { MP_ROM_QSTR(MP_QSTR_fill_rectangle), MP_ROM_PTR(&py_lcd_fill_rectangle_obj) },
    { MP_ROM_QSTR(MP_QSTR_draw_line), MP_ROM_PTR(&py_lcd_draw_line_obj) },
    { MP_ROM_QSTR(MP_QSTR_draw_outline), MP_ROM_PTR(&py_lcd_draw_outline_obj) },
    { MP_ROM_QSTR(MP_QSTR_draw_circle), MP_ROM_PTR(&py_lcd_draw_circle_obj) },
    { MP_ROM_QSTR(MP_QSTR_draw_string), MP_ROM_PTR(&py_lcd_draw_string_obj) },
    { MP_ROM_QSTR(MP_QSTR_string_width_px), MP_ROM_PTR(&py_lcd_string_width_px_obj) },
    { MP_ROM_QSTR(MP_QSTR_string_has_wide_glyph), MP_ROM_PTR(&py_lcd_string_has_wide_glyph_obj) },
    { MP_ROM_QSTR(MP_QSTR_display), MP_ROM_PTR(&py_lcd_display_obj) },
    { MP_ROM_QSTR(MP_QSTR_draw_qr_code_binary), MP_ROM_PTR(&py_lcd_draw_qr_code_binary_obj) },
    { MP_ROM_QSTR(MP_QSTR_BLACK), MP_ROM_INT(COLOR_BLACK) },
    { MP_ROM_QSTR(MP_QSTR_WHITE), MP_ROM_INT(COLOR_WHITE) },
    { MP_ROM_QSTR(MP_QSTR_RED), MP_ROM_INT(COLOR_RED) },
    { MP_ROM_QSTR(MP_QSTR_GREEN), MP_ROM_INT(0xE007) },
    { MP_ROM_QSTR(MP_QSTR_BLUE), MP_ROM_INT(0x1F00) },
    { MP_ROM_QSTR(MP_QSTR_YELLOW), MP_ROM_INT(0xE0FF) },
    { MP_ROM_QSTR(MP_QSTR_MAGENTA), MP_ROM_INT(0x1FF8) },
    { MP_ROM_QSTR(MP_QSTR_CYAN), MP_ROM_INT(0xFF07) },
    { MP_ROM_QSTR(MP_QSTR_ORANGE), MP_ROM_INT(0x20FD) },
};
static MP_DEFINE_CONST_DICT(lcd_globals, lcd_globals_table);

const mp_obj_module_t krux_lcd_module = {
    .base = { &mp_type_module },
    .globals = (mp_obj_dict_t *)&lcd_globals,
};
MP_REGISTER_MODULE(MP_QSTR_lcd, krux_lcd_module);
