/*
 * The MIT License (MIT)
 * Copyright (c) 2021-2026 Krux contributors
 *
 * Board start-up for Krux on ESP32-P4, called from app_main() before the
 * MicroPython task exists. Replaces MicroPython's boardctrl_startup(), which
 * initialises NVS and registers a file system partition: neither is wanted
 * here.
 */

#include "driver/gpio.h"
#include "esp_system.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "py/mpconfig.h"
#include "sdkconfig.h"

#if CONFIG_ESP32P4_REV_MIN_FULL >= 300
#include "soc/hp_system_reg.h"
#include "soc/soc.h"
#endif

#ifdef KRUX_RADIO_EN_GPIO
// Holds the Wi-Fi/Bluetooth co-processor in reset, for as long as the device
// is powered. The pad is latched, so later GPIO calls cannot release it.
static void radio_disable(void) {
    const gpio_num_t pin = KRUX_RADIO_EN_GPIO;
    gpio_reset_pin(pin);
    gpio_set_level(pin, 0);
    const gpio_config_t cfg = {
        .pin_bit_mask = 1ULL << pin,
        .mode = GPIO_MODE_OUTPUT,
        .pull_down_en = GPIO_PULLDOWN_ENABLE,
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    if (gpio_config(&cfg) != ESP_OK || gpio_set_level(pin, 0) != ESP_OK) {
        // Never run with the radio in an unknown state
        esp_restart();
    }
    gpio_hold_en(pin);
}
#endif

// v3.x silicon can hold a PSRAM access for longer than the bus timeout, which
// then turns an access that would complete into a fault.
// From Kern (MIT), components/bus_timeout.
static void bus_timeout_disable(void) {
    #if CONFIG_ESP32P4_REV_MIN_FULL >= 300
    REG_CLR_BIT(HP_SYSTEM_CORE_DBUS_TIMEOUT_REG, HP_SYSTEM_CORE_DBUS_TIMEOUT_EN);
    REG_CLR_BIT(HP_SYSTEM_CORE_IBUS_TIMEOUT_REG, HP_SYSTEM_CORE_IBUS_TIMEOUT_EN);
    #endif
}

#ifdef KRUX_SD_CS_GPIO
// Tells the card to ignore what goes to the display through the same wires
static void sd_deselect(void) {
    const gpio_config_t cfg = {
        .pin_bit_mask = 1ULL << KRUX_SD_CS_GPIO,
        .mode = GPIO_MODE_OUTPUT,
    };
    gpio_set_level(KRUX_SD_CS_GPIO, 1);
    gpio_config(&cfg);
}
#endif

#ifdef KRUX_TOUCH_RST_GPIO
// Krux's touch drivers for this panel expect a controller out of reset
static void touch_reset(void) {
    const gpio_config_t cfg = {
        .pin_bit_mask = 1ULL << KRUX_TOUCH_RST_GPIO,
        .mode = GPIO_MODE_OUTPUT,
    };
    gpio_config(&cfg);
    gpio_set_level(KRUX_TOUCH_RST_GPIO, 0);
    vTaskDelay(pdMS_TO_TICKS(20));
    gpio_set_level(KRUX_TOUCH_RST_GPIO, 1);
    // The FT6x36 answers on I2C up to 300 ms after its reset
    vTaskDelay(pdMS_TO_TICKS(300));
}
#endif

#ifdef KRUX_WAKE_GPIO
// Turning off left the backlight and the camera held off (modules/esp/mod_system.c)
static void hold_release(void) {
    gpio_hold_dis(KRUX_LCD_BACKLIGHT_GPIO);
    #ifdef KRUX_CAM_PWDN_GPIO
    gpio_hold_dis(KRUX_CAM_PWDN_GPIO);
    #endif
}
#endif

void krux_p4_startup(void) {
    #ifdef KRUX_RADIO_EN_GPIO
    radio_disable();
    #endif
    #ifdef KRUX_WAKE_GPIO
    hold_release();
    #endif
    #ifdef KRUX_SD_CS_GPIO
    sd_deselect();
    #endif
    #ifdef KRUX_TOUCH_RST_GPIO
    touch_reset();
    #endif
    bus_timeout_disable();
}

#if CONFIG_ESP_SYSTEM_PANIC_SILENT_REBOOT
// ESP-IDF leaves this out, and MicroPython's panic handler still wants it
void panic_print_str(const char *str) {
    (void)str;
}
#endif
