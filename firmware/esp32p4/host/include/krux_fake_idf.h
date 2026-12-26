/* The few ESP-IDF calls the native modules make, implemented in fake_idf.c */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>

#include "py/mpconfig.h"

typedef int esp_err_t;
#define ESP_OK 0
#define ESP_FAIL -1

#define MALLOC_CAP_DMA 0
#define MALLOC_CAP_INTERNAL 0
#define MALLOC_CAP_SPIRAM 0
#define MALLOC_CAP_8BIT 0
#define heap_caps_malloc(size, caps) malloc(size)
#define heap_caps_calloc(n, size, caps) calloc(n, size)
#define heap_caps_aligned_alloc(align, size, caps) malloc(size)
#define heap_caps_free(p) free(p)

#define ESP_CACHE_MSYNC_FLAG_DIR_C2M 0
#define ESP_CACHE_MSYNC_FLAG_UNALIGNED 0
#if KRUX_LCD_DSI
int fake_cache_msync(void *start, size_t size);
#define esp_cache_msync(p, size, flags) fake_cache_msync(p, size)
#else
#define esp_cache_msync(p, size, flags) ((void)(p))
#endif

typedef struct { uint64_t pin_bit_mask; int mode; } gpio_config_t;
#define GPIO_MODE_OUTPUT 1
#define GPIO_NUM_NC -1
esp_err_t gpio_config(const gpio_config_t *config);
esp_err_t gpio_set_level(int pin, uint32_t level);

typedef void *spi_device_handle_t;
typedef struct {
    int sclk_io_num, mosi_io_num, miso_io_num, quadwp_io_num, quadhd_io_num, max_transfer_sz;
} spi_bus_config_t;
typedef struct {
    int clock_speed_hz, mode, spics_io_num, queue_size;
    uint32_t flags;
} spi_device_interface_config_t;
typedef struct {
    uint32_t flags;
    size_t length;
    const void *tx_buffer;
    uint8_t tx_data[4];
} spi_transaction_t;
#define SPI2_HOST 1
#define SPI_DMA_CH_AUTO 3
#define SPI_DEVICE_HALFDUPLEX 1
#define SPI_DEVICE_NO_DUMMY 2
#define SPI_TRANS_USE_TXDATA 4
esp_err_t spi_bus_initialize(int host, const spi_bus_config_t *config, int dma);
esp_err_t spi_bus_add_device(int host, const spi_device_interface_config_t *config, spi_device_handle_t *out);
esp_err_t spi_device_polling_transmit(spi_device_handle_t dev, spi_transaction_t *t);

typedef void *esp_ldo_channel_handle_t;
typedef struct { int chan_id, voltage_mv; } esp_ldo_channel_config_t;
esp_err_t esp_ldo_acquire_channel(const esp_ldo_channel_config_t *config, esp_ldo_channel_handle_t *out);

typedef void *esp_lcd_dsi_bus_handle_t;
typedef void *esp_lcd_panel_io_handle_t;
typedef void *esp_lcd_panel_handle_t;
typedef struct { int bus_id, num_data_lanes, lane_bit_rate_mbps; } esp_lcd_dsi_bus_config_t;
typedef struct { int virtual_channel, lcd_cmd_bits, lcd_param_bits; } esp_lcd_dbi_io_config_t;
typedef struct {
    int virtual_channel, dpi_clk_src, dpi_clock_freq_mhz, in_color_format, out_color_format, num_fbs;
    struct {
        int h_size, v_size, hsync_back_porch, hsync_pulse_width, hsync_front_porch;
        int vsync_back_porch, vsync_pulse_width, vsync_front_porch;
    } video_timing;
} esp_lcd_dpi_panel_config_t;
#define MIPI_DSI_DPI_CLK_SRC_DEFAULT 0
#define LCD_COLOR_FMT_RGB565 1
esp_err_t esp_lcd_new_dsi_bus(const esp_lcd_dsi_bus_config_t *config, esp_lcd_dsi_bus_handle_t *out);
esp_err_t esp_lcd_new_panel_io_dbi(void *bus, const esp_lcd_dbi_io_config_t *config, esp_lcd_panel_io_handle_t *out);
esp_err_t esp_lcd_new_panel_dpi(void *bus, const esp_lcd_dpi_panel_config_t *config, esp_lcd_panel_handle_t *out);
esp_err_t esp_lcd_dpi_panel_get_frame_buffer(esp_lcd_panel_handle_t panel, uint32_t count, void **out, ...);
esp_err_t esp_lcd_panel_init(esp_lcd_panel_handle_t panel);
esp_err_t esp_lcd_panel_io_tx_param(esp_lcd_panel_io_handle_t io, int cmd, const void *data, size_t len);

esp_err_t esp_flash_read(void *chip, void *buf, uint32_t addr, uint32_t len);
esp_err_t esp_flash_write(void *chip, const void *buf, uint32_t addr, uint32_t len);
esp_err_t esp_flash_erase_region(void *chip, uint32_t addr, uint32_t len);

typedef struct { uint32_t address, size; } esp_partition_t;
#define ESP_PARTITION_TYPE_DATA 1
#define ESP_PARTITION_SUBTYPE_ANY 0xff
const esp_partition_t *esp_partition_find_first(int type, int subtype, const char *label);
