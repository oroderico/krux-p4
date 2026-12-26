// Wiring of the Waveshare ESP32-S3-Touch-LCD-2, from its schematic and from Blockstream
// Jade (MIT), which supports this board
#pragma once

// The radio is part of the ESP32-S3: there is no other chip to hold in reset. The
// firmware has no driver for it.

// ST7789 panel, 240x320, on SPI2
#define KRUX_LCD_ST7789                     (1)
#define KRUX_LCD_WIDTH                      (240)
#define KRUX_LCD_HEIGHT                     (320)
#define KRUX_LCD_FREQ_HZ                    (40 * 1000 * 1000)
#define KRUX_LCD_SPI_MODE                   (0)
#define KRUX_LCD_MOSI_GPIO                  (38)
#define KRUX_LCD_CLK_GPIO                   (39)
#define KRUX_LCD_CS_GPIO                    (45)
#define KRUX_LCD_DC_GPIO                    (42)
// Its reset is not wired to the chip: R16, to GPIO0, is not fitted
// How the panel has to be driven to show an upright, true colour image
#define KRUX_LCD_MIRROR                     (false)
// In landscape x grows from the top to the bottom of the portrait view, as on
// most Krux devices
#define KRUX_LCD_TURN_LANDSCAPE             (false)
#define KRUX_LCD_BGR                        (false)
#define KRUX_LCD_INVERT                     (true)

// On the same wires as the display, where it must stay silent
#define KRUX_SD_CS_GPIO                     (41)

// Without a power chip, off is deep sleep, until this button (BOOT) is pressed
#define KRUX_LCD_BACKLIGHT_GPIO             (1)
#define KRUX_WAKE_GPIO                      (0)

// OV5640 on the parallel port. The sensor is mounted with its lines along those of the
// display, and turns and scales the image to what Krux uses (shims/ov5640.py).
#define KRUX_CAM_WIDTH                      (480)
#define KRUX_CAM_HEIGHT                     (640)
#define KRUX_CAM_XCLK_HZ                    (20 * 1000 * 1000)
#define KRUX_CAM_XCLK_GPIO                  (8)
#define KRUX_CAM_PCLK_GPIO                  (9)
#define KRUX_CAM_VSYNC_GPIO                 (6)
#define KRUX_CAM_HREF_GPIO                  (4)
#define KRUX_CAM_DATA_GPIOS                 { 12, 13, 15, 11, 14, 10, 7, 2 }
#define KRUX_CAM_PWDN_GPIO                  (17) // high turns the sensor off

// 10x20 glyphs, bigger than on the K210 boards with a screen of this size. Bigger yet, and
// 24 words would not fit.
#define KRUX_FONT_HEADER "../boards/wave_s3_2/font_10x20.h"
