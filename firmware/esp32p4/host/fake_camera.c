/*
 * The MIT License (MIT)
 * Copyright (c) 2021-2026 Krux contributors
 *
 * The camera of the PC build: shows the frames of a file over and over.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "camera_hw.h"
#include "krux_fake_idf.h"
#include "py/obj.h"
#include "py/runtime.h"

#define FRAME_BYTES (KRUX_CAM_WIDTH * KRUX_CAM_HEIGHT * 2)

static uint8_t *frames;
static size_t count, position;
static bool running;

#ifdef KRUX_CAM_PWDN_GPIO
static bool powered;

int krux_cam_power(bool enable) {
    powered = enable;
    return ESP_OK;
}

// camera_powered(): whether the registers of the sensor can be used
static mp_obj_t host_camera_powered(void) {
    return mp_obj_new_bool(powered);
}
MP_DEFINE_CONST_FUN_OBJ_0(host_camera_powered_obj, host_camera_powered);
#endif

int krux_cam_start(void) {
    running = true;
    return ESP_OK;
}

void krux_cam_stop(void) {
    running = false;
    #ifdef KRUX_CAM_PWDN_GPIO
    powered = false;
    #endif
}

const uint16_t *krux_cam_frame(uint32_t timeout_ms) {
    if (!running || count == 0) {
        return NULL;
    }
    return (const uint16_t *)(frames + FRAME_BYTES * (position++ % count));
}

// camera_load(path): returns the number of frames
static mp_obj_t host_camera_load(mp_obj_t path) {
    FILE *f = fopen(mp_obj_str_get_str(path), "rb");
    if (f == NULL) {
        mp_raise_OSError(2);
    }
    fseek(f, 0, SEEK_END);
    count = ftell(f) / FRAME_BYTES;
    rewind(f);
    frames = realloc(frames, count * FRAME_BYTES);
    count = fread(frames, FRAME_BYTES, count, f);
    fclose(f);
    position = 0;
    return mp_obj_new_int(count);
}
MP_DEFINE_CONST_FUN_OBJ_1(host_camera_load_obj, host_camera_load);

// camera_wipe(): what the board does to the images before it restarts
static mp_obj_t host_camera_wipe(void) {
    krux_camera_wipe();
    return mp_const_none;
}
MP_DEFINE_CONST_FUN_OBJ_0(host_camera_wipe_obj, host_camera_wipe);
