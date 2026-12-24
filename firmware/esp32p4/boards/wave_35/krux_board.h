// Wiring of the Waveshare ESP32-P4-WIFI6-Touch-LCD-3.5
#pragma once

// ESP32-C6 CHIP_EN, active high with an external pull-up
#define KRUX_RADIO_EN_GPIO                  (54)

// ST7796 panel, 320x480, on SPI2
#define KRUX_LCD_WIDTH                      (320)
#define KRUX_LCD_HEIGHT                     (480)
#define KRUX_LCD_FREQ_HZ                    (80 * 1000 * 1000)
#define KRUX_LCD_SPI_MODE                   (3)
#define KRUX_LCD_MOSI_GPIO                  (20)
#define KRUX_LCD_CLK_GPIO                   (21)
#define KRUX_LCD_CS_GPIO                    (23)
#define KRUX_LCD_DC_GPIO                    (26)
#define KRUX_LCD_RST_GPIO                   (27)
// How the panel has to be driven to show an upright, true colour image
#define KRUX_LCD_MIRROR                     (true)
// In landscape x grows from the top to the bottom of the portrait view, as on
// most Krux devices
#define KRUX_LCD_TURN_LANDSCAPE             (true)
#define KRUX_LCD_BGR                        (true)
#define KRUX_LCD_INVERT                     (true)

// FT6x36 touch controller
#define KRUX_TOUCH_RST_GPIO                 (29)

// 12x24 and 24x24 glyphs, the same fonts as the Maix Amigo
#define KRUX_FONT_HEADER "../../MaixPy/projects/maixpy_amigo/compile/overrides/components/micropython/port/src/omv/img/include/font_device.h"
