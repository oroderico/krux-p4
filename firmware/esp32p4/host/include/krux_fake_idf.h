/* The few ESP-IDF calls the native modules make, implemented in fake_idf.c */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>

typedef int esp_err_t;
#define ESP_OK 0
#define ESP_FAIL -1

#define MALLOC_CAP_DMA 0
#define MALLOC_CAP_INTERNAL 0
#define MALLOC_CAP_SPIRAM 0
#define MALLOC_CAP_8BIT 0
#define heap_caps_malloc(size, caps) malloc(size)
#define heap_caps_aligned_alloc(align, size, caps) malloc(size)
#define heap_caps_free(p) free(p)

#define ESP_CACHE_MSYNC_FLAG_DIR_C2M 0
#define ESP_CACHE_MSYNC_FLAG_UNALIGNED 0
#define esp_cache_msync(p, size, flags) ((void)(p))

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

esp_err_t esp_flash_read(void *chip, void *buf, uint32_t addr, uint32_t len);
esp_err_t esp_flash_write(void *chip, const void *buf, uint32_t addr, uint32_t len);
esp_err_t esp_flash_erase_region(void *chip, uint32_t addr, uint32_t len);

typedef struct { uint32_t address, size; } esp_partition_t;
#define ESP_PARTITION_TYPE_DATA 1
#define ESP_PARTITION_SUBTYPE_ANY 0xff
const esp_partition_t *esp_partition_find_first(int type, int subtype, const char *label);
