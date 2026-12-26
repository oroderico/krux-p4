/*
 * The MIT License (MIT)
 * Copyright (c) 2021-2026 Krux contributors
 *
 * Captures the 800x800 RAW8 stream of an OV5647 over two MIPI CSI lanes. The
 * ISP turns it into RGB565 on the way to PSRAM. The sensor itself is set up
 * over I2C by shims/sensor.py. Based on ESP-IDF's mipi_isp_dsi example.
 */

#include "camera_hw.h"

#include "driver/isp.h"
#include "esp_attr.h"
#include "esp_cache.h"
#include "esp_cam_ctlr.h"
#include "esp_cam_ctlr_csi.h"
#include "esp_heap_caps.h"
#include "esp_ldo_regulator.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "mbedtls/platform_util.h"

#if CONFIG_DW_GDMA_ISR_IRAM_SAFE && !CONFIG_CAM_CTLR_MIPI_CSI_ISR_CACHE_SAFE
#error "The camera would fail to start with error 0x102, see boards/wave_43/sdkconfig.board"
#endif

// The MIPI PHY is powered by the internal regulator number 3
#define PHY_LDO_CHANNEL (3)
#define PHY_LDO_MV (2500)
#define LANE_MBPS (400)

// One being written, one ready and one being read
#define FRAMES (3)
#define FRAME_BYTES (KRUX_CAM_WIDTH * KRUX_CAM_HEIGHT * 2)
#define FRAME_ALIGN (128)
_Static_assert(FRAME_BYTES % FRAME_ALIGN == 0, "frames must fill whole cache lines");

static uint8_t *frames[FRAMES];
static volatile int writing, ready, reading; // indexes in frames, or -1
static portMUX_TYPE lock = portMUX_INITIALIZER_UNLOCKED;
static SemaphoreHandle_t frame_done;

static esp_ldo_channel_handle_t ldo;
static esp_cam_ctlr_handle_t csi;
static isp_proc_handle_t isp;
static bool csi_enabled, csi_started, isp_enabled;

// The driver asks for the next buffer first, and only then reports the frame
// that has just ended. That one and the one being read are not available.
static bool IRAM_ATTR on_get_new_trans(esp_cam_ctlr_handle_t handle, esp_cam_ctlr_trans_t *trans, void *user) {
    portENTER_CRITICAL_SAFE(&lock);
    int next = 0;
    while (next == writing || next == reading) {
        next++;
    }
    writing = next;
    if (ready == next) {
        ready = -1;
    }
    portEXIT_CRITICAL_SAFE(&lock);
    trans->buffer = frames[next];
    trans->buflen = FRAME_BYTES;
    return false;
}

static bool IRAM_ATTR on_trans_finished(esp_cam_ctlr_handle_t handle, esp_cam_ctlr_trans_t *trans, void *user) {
    BaseType_t woken = pdFALSE;
    portENTER_CRITICAL_SAFE(&lock);
    for (int i = 0; i < FRAMES; i++) {
        if (frames[i] == trans->buffer) {
            ready = i;
        }
    }
    portEXIT_CRITICAL_SAFE(&lock);
    xSemaphoreGiveFromISR(frame_done, &woken);
    return woken == pdTRUE;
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
            esp_cache_msync(frames[i], FRAME_BYTES, ESP_CACHE_MSYNC_FLAG_DIR_C2M);
        }
    }
    writing = ready = reading = -1;
    xSemaphoreTake(frame_done, 0);

    #define TRY(call) do { esp_err_t err = (call); if (err != ESP_OK) { return err; } } while (0)
    const esp_ldo_channel_config_t ldo_config = { .chan_id = PHY_LDO_CHANNEL, .voltage_mv = PHY_LDO_MV };
    TRY(esp_ldo_acquire_channel(&ldo_config, &ldo));

    const esp_cam_ctlr_csi_config_t csi_config = {
        .ctlr_id = 0,
        .h_res = KRUX_CAM_WIDTH,
        .v_res = KRUX_CAM_HEIGHT,
        .data_lane_num = 2,
        .lane_bit_rate_mbps = LANE_MBPS,
        .input_data_color_type = CAM_CTLR_COLOR_RAW8,
        .output_data_color_type = CAM_CTLR_COLOR_RGB565,
        .queue_items = 1,
        .bk_buffer_dis = true, // on_get_new_trans always has a buffer to give
    };
    TRY(esp_cam_new_csi_ctlr(&csi_config, &csi));
    const esp_cam_ctlr_evt_cbs_t callbacks = {
        .on_get_new_trans = on_get_new_trans,
        .on_trans_finished = on_trans_finished,
    };
    TRY(esp_cam_ctlr_register_event_callbacks(csi, &callbacks, NULL));
    TRY(esp_cam_ctlr_enable(csi));
    csi_enabled = true;

    const esp_isp_processor_cfg_t isp_config = {
        .clk_hz = 80 * 1000 * 1000,
        .input_data_source = ISP_INPUT_DATA_SOURCE_CSI,
        .input_data_color_type = ISP_COLOR_RAW8,
        .output_data_color_type = ISP_COLOR_RGB565,
        .h_res = KRUX_CAM_WIDTH,
        .v_res = KRUX_CAM_HEIGHT,
        .bayer_order = COLOR_RAW_ELEMENT_ORDER_GBRG,
    };
    TRY(esp_isp_new_processor(&isp_config, &isp));
    TRY(esp_isp_enable(isp));
    isp_enabled = true;

    TRY(esp_cam_ctlr_start(csi));
    csi_started = true;
    #undef TRY
    return ESP_OK;
}

int krux_cam_start(void) {
    if (csi_started) {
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
    if (csi_started) {
        esp_cam_ctlr_stop(csi);
        csi_started = false;
        vTaskDelay(pdMS_TO_TICKS(2) + 1); // for the last burst to land
    }
    if (csi_enabled) {
        esp_cam_ctlr_disable(csi);
        csi_enabled = false;
    }
    if (csi != NULL) {
        esp_cam_ctlr_del(csi);
        csi = NULL;
    }
    if (isp_enabled) {
        esp_isp_disable(isp);
        isp_enabled = false;
    }
    if (isp != NULL) {
        esp_isp_del_processor(isp);
        isp = NULL;
    }
    if (ldo != NULL) {
        esp_ldo_release_channel(ldo);
        ldo = NULL;
    }
    // Frames may show a seed
    for (int i = 0; i < FRAMES; i++) {
        if (frames[i] != NULL) {
            mbedtls_platform_zeroize(frames[i], FRAME_BYTES);
            esp_cache_msync(frames[i], FRAME_BYTES, ESP_CACHE_MSYNC_FLAG_DIR_C2M);
        }
    }
}

const uint16_t *krux_cam_frame(uint32_t timeout_ms) {
    if (!csi_started) {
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
            esp_cache_msync(frames[got], FRAME_BYTES, ESP_CACHE_MSYNC_FLAG_DIR_M2C);
            return (const uint16_t *)frames[got];
        }
        const TickType_t elapsed = xTaskGetTickCount() - begin;
        if (elapsed >= timeout || xSemaphoreTake(frame_done, timeout - elapsed) != pdTRUE) {
            return NULL;
        }
    }
}
