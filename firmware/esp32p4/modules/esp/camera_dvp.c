/*
 * The MIT License (MIT)
 * Copyright (c) 2021-2026 Krux contributors
 *
 * Captures the RGB565 images of a sensor on the parallel port of the ESP32-S3, which
 * already have the size and the orientation that Krux uses. The sensor itself is set up
 * over I2C by shims/sensor.py.
 *
 * The driver of ESP-IDF v5.5.4 only gives the clock and the pins here. Its DMA writes
 * straight to the PSRAM, which has two problems: it does so in chunks that are not whole
 * bursts, and the chip restarts; and the sensor does not wait when the display or the
 * processor are using the PSRAM, so bytes of the image get lost. Here the DMA goes around
 * a ring in the internal memory, and an interrupt copies each part of it to the PSRAM.
 */

#include <string.h>

#include "camera_hw.h"

#include "driver/gpio.h"
#include "esp_attr.h"
#include "esp_cache.h"
#include "esp_heap_caps.h"
#include "esp_private/esp_cam_dvp.h"
#include "esp_private/gdma.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "hal/cam_hal.h"
#include "hal/dma_types.h"
#include "mbedtls/platform_util.h"

// One being written, one ready and one being read
#define FRAMES (3)
#define FRAME_BYTES (KRUX_CAM_WIDTH * KRUX_CAM_HEIGHT * 2)
#define FRAME_ALIGN (64)
_Static_assert(FRAME_BYTES % FRAME_ALIGN == 0, "frames must fill whole cache lines");

// Four lines in each part of the ring. All of it is the time that the interrupt can be
// late: 2 ms at 15 frames per second.
#define PART_BYTES (KRUX_CAM_WIDTH * 2 * 4)
#define PARTS (8)
_Static_assert(PART_BYTES <= DMA_DESCRIPTOR_BUFFER_MAX_SIZE_4B_ALIGNED, "too much for a descriptor");
_Static_assert(FRAME_BYTES % PART_BYTES == 0, "a frame must be made of whole parts");

// From the datasheet of the OV5640: 5 ms after the power, and 20 ms until it answers
#define POWER_UP_MS (25)

static DMA_ATTR uint8_t ring[PARTS][PART_BYTES];
static DMA_ATTR dma_descriptor_t parts[PARTS];
static int part; // the next one to be copied

static uint8_t *frames[FRAMES];
static size_t written; // bytes of the frame being written
static volatile int writing, ready, reading; // indexes in frames, or -1
static portMUX_TYPE lock = portMUX_INITIALIZER_UNLOCKED;
static SemaphoreHandle_t frame_done;

static cam_hal_context_t cam;
static gdma_channel_handle_t dma;
static bool powered, clocked, started;

// Gets the DMA ready for the first byte of a frame
static esp_err_t start_dma(void) {
    for (int i = 0; i < PARTS; i++) {
        parts[i].dw0.size = PART_BYTES;
        parts[i].dw0.length = 0;
        parts[i].dw0.err_eof = 0;
        parts[i].dw0.suc_eof = 0;
        parts[i].dw0.owner = DMA_DESCRIPTOR_BUFFER_OWNER_DMA;
        parts[i].buffer = ring[i];
        parts[i].next = &parts[(i + 1) % PARTS];
    }
    part = 0;
    written = 0;
    return gdma_start(dma, (intptr_t)&parts[0]);
}

static bool on_part(gdma_channel_handle_t channel, gdma_event_data_t *event, void *user) {
    volatile dma_descriptor_t *desc = &parts[part];
    while (desc->dw0.owner == DMA_DESCRIPTOR_BUFFER_OWNER_CPU && desc->dw0.length == PART_BYTES) {
        if (written < FRAME_BYTES) {
            memcpy(frames[writing] + written, ring[part], PART_BYTES);
        }
        written += PART_BYTES; // too many are noticed at the end
        desc->dw0.length = 0;
        desc->dw0.owner = DMA_DESCRIPTOR_BUFFER_OWNER_DMA;
        part = (part + 1) % PARTS;
        desc = &parts[part];
    }
    return false;
}

// The vertical sync has come. Frames with a part missing, such as one whose beginning was
// not seen, are left out: the next one is written over them.
static bool on_frame(gdma_channel_handle_t channel, gdma_event_data_t *event, void *user) {
    BaseType_t woken = pdFALSE;
    on_part(channel, event, user);
    if (written == FRAME_BYTES) {
        portENTER_CRITICAL_ISR(&lock);
        ready = writing;
        writing = 0;
        while (writing == ready || writing == reading) {
            writing++;
        }
        portEXIT_CRITICAL_ISR(&lock);
        xSemaphoreGiveFromISR(frame_done, &woken);
    }
    gdma_stop(dma);
    gdma_reset(dma);
    start_dma();
    return woken == pdTRUE;
}

#define TRY(call) do { esp_err_t err = (call); if (err != ESP_OK) { return err; } } while (0)

// The clock is also for the sensor, which does not answer without it
static esp_err_t start_clock(void) {
    if (clocked) {
        return ESP_OK;
    }
    const esp_cam_ctlr_dvp_pin_config_t pins = {
        .data_width = CAM_CTLR_DATA_WIDTH_8,
        .data_io = KRUX_CAM_DATA_GPIOS,
        .vsync_io = KRUX_CAM_VSYNC_GPIO,
        .de_io = KRUX_CAM_HREF_GPIO,
        .pclk_io = KRUX_CAM_PCLK_GPIO,
        .xclk_io = KRUX_CAM_XCLK_GPIO,
    };
    TRY(esp_cam_ctlr_dvp_init(0, CAM_CLK_SRC_DEFAULT, &pins));
    clocked = true;
    return esp_cam_ctlr_dvp_output_clock(0, CAM_CLK_SRC_DEFAULT, KRUX_CAM_XCLK_HZ);
}

static void stop_clock(void) {
    if (clocked) {
        esp_cam_ctlr_dvp_deinit(0);
        clocked = false;
    }
}

int krux_cam_power(bool enable) {
    if (enable && powered) {
        return ESP_OK;
    }
    gpio_set_level(KRUX_CAM_PWDN_GPIO, 1);
    gpio_set_direction(KRUX_CAM_PWDN_GPIO, GPIO_MODE_OUTPUT);
    powered = false;
    if (!enable) {
        if (!started) {
            stop_clock();
        }
        return ESP_OK;
    }
    TRY(start_clock());
    gpio_set_level(KRUX_CAM_PWDN_GPIO, 0);
    vTaskDelay(pdMS_TO_TICKS(POWER_UP_MS) + 1);
    powered = true;
    return ESP_OK;
}

static esp_err_t create_dma(void) {
    const gdma_channel_alloc_config_t channel = { .direction = GDMA_CHANNEL_DIRECTION_RX };
    TRY(gdma_new_ahb_channel(&channel, &dma));
    TRY(gdma_connect(dma, GDMA_MAKE_TRIGGER(GDMA_TRIG_PERIPH_CAM, 0)));
    // If the interrupt is so late that the ring is full, the DMA stops, and the frame is
    // left out for being short
    const gdma_strategy_config_t strategy = { .owner_check = true };
    TRY(gdma_apply_strategy(dma, &strategy));
    const gdma_transfer_config_t transfer = { .max_data_burst_size = 32 };
    TRY(gdma_config_transfer(dma, &transfer));
    gdma_rx_event_callbacks_t callbacks = { .on_recv_done = on_part, .on_recv_eof = on_frame };
    return gdma_register_rx_event_callbacks(dma, &callbacks, NULL);
}

static esp_err_t start(void) {
    if (frame_done == NULL) {
        frame_done = xSemaphoreCreateBinary();
        if (frame_done == NULL) {
            return ESP_ERR_NO_MEM;
        }
    }
    for (int i = 0; i < FRAMES; i++) {
        if (frames[i] == NULL) {
            // Kept from then on, so that memory does not fragment
            frames[i] = heap_caps_aligned_calloc(FRAME_ALIGN, 1, FRAME_BYTES, MALLOC_CAP_SPIRAM);
            if (frames[i] == NULL) {
                return ESP_ERR_NO_MEM;
            }
        }
    }
    writing = 0;
    ready = reading = -1;
    xSemaphoreTake(frame_done, 0);

    TRY(start_clock());
    started = true;
    TRY(create_dma());
    const cam_hal_config_t config = { .port = 0, .cam_data_width = 8 };
    cam_hal_init(&cam, &config);
    TRY(start_dma());
    cam_hal_start_streaming(&cam);
    return ESP_OK;
}

int krux_cam_start(void) {
    if (started) {
        return ESP_OK;
    }
    const esp_err_t err = start();
    if (err != ESP_OK) {
        krux_cam_stop();
    }
    return err;
}

// Also undoes a start that failed half way
void krux_cam_stop(void) {
    if (cam.hw != NULL) {
        cam_hal_stop_streaming(&cam);
    }
    if (dma != NULL) {
        gdma_stop(dma);
        vTaskDelay(pdMS_TO_TICKS(2) + 1); // for the last burst and interrupt
        gdma_disconnect(dma);
        gdma_del_channel(dma);
        dma = NULL;
    }
    if (cam.hw != NULL) {
        cam_hal_deinit(&cam);
        cam.hw = NULL;
    }
    started = false;
    krux_cam_power(false);
    // Frames may show a seed
    mbedtls_platform_zeroize(ring, sizeof(ring));
    for (int i = 0; i < FRAMES; i++) {
        if (frames[i] != NULL) {
            mbedtls_platform_zeroize(frames[i], FRAME_BYTES);
            esp_cache_msync(frames[i], FRAME_BYTES, ESP_CACHE_MSYNC_FLAG_DIR_C2M);
        }
    }
}

const uint16_t *krux_cam_frame(uint32_t timeout_ms) {
    if (!started) {
        return NULL;
    }
    const TickType_t begin = xTaskGetTickCount();
    const TickType_t timeout = pdMS_TO_TICKS(timeout_ms);
    for (;;) {
        portENTER_CRITICAL(&lock);
        const int got = ready;
        ready = -1;
        reading = got;
        portEXIT_CRITICAL(&lock);
        if (got >= 0) {
            return (const uint16_t *)frames[got];
        }
        const TickType_t elapsed = xTaskGetTickCount() - begin;
        if (elapsed >= timeout || xSemaphoreTake(frame_done, timeout - elapsed) != pdTRUE) {
            return NULL;
        }
    }
}
