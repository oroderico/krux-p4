// Wiring of the Waveshare ESP32-P4-WIFI6-Touch-LCD-4.3
#pragma once

// ESP32-C6 CHIP_EN, active high with an external pull-up
#define KRUX_RADIO_EN_GPIO                  (54)

// ST7701 panel, 480x800, on two MIPI DSI lanes
#define KRUX_LCD_DSI                        (1)
#define KRUX_PANEL_WIDTH                    (480)
#define KRUX_PANEL_HEIGHT                   (800)
#define KRUX_LCD_LANE_MBPS                  (500)
#define KRUX_LCD_CLOCK_MHZ                  (30)
#define KRUX_LCD_RST_GPIO                   (27)
// The screen Krux draws on, shown 1.5 times larger (see panel_dsi.c)
#define KRUX_LCD_WIDTH                      (320)
#define KRUX_LCD_HEIGHT                     (533)

// The GT911 touch controller has neither its reset nor its interrupt connected

// 12x24 and 24x24 glyphs, the same fonts as the Maix Amigo
#define KRUX_FONT_HEADER "../../MaixPy/projects/maixpy_amigo/compile/overrides/components/micropython/port/src/omv/img/include/font_device.h"
