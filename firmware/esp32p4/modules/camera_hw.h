/*
 * The MIT License (MIT)
 * Copyright (c) 2021-2026 Krux contributors
 *
 * What the camera module needs from the hardware. The board implements it in
 * esp/camera_csi.c and the PC build in host/fake_camera.c.
 */
#pragma once

#include <stdint.h>

// Frames are upright as seen with the board in portrait, in little endian RGB565
#define KRUX_CAM_WIDTH (800)
#define KRUX_CAM_HEIGHT (800)

// These return 0 or an ESP-IDF error code. Starting twice, or stopping what is
// not running, does nothing.
int krux_cam_start(void);
void krux_cam_stop(void);

// The next frame, not returned before, or NULL if none comes in time. It stays
// untouched until the next call.
const uint16_t *krux_cam_frame(uint32_t timeout_ms);

// Stops the camera and wipes every image it left in memory (mod_camera.c)
void krux_camera_wipe(void);
