/*
 * The MIT License (MIT)
 * Copyright (c) 2021-2026 Krux contributors
 *
 * What the camera module needs from the hardware. The boards implement it in
 * esp/camera_csi.c or esp/camera_dvp.c and the PC build in host/fake_camera.c.
 */
#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "py/mpconfig.h" // for krux_board.h

// Frames are upright as seen with the board in portrait, in little endian RGB565
#ifndef KRUX_CAM_WIDTH
#define KRUX_CAM_WIDTH (800)
#define KRUX_CAM_HEIGHT (800)
#endif

// These return 0 or an ESP-IDF error code. Starting twice, or stopping what is
// not running, does nothing.
int krux_cam_start(void);
void krux_cam_stop(void);

#ifdef KRUX_CAM_PWDN_GPIO
// Power and clock of the sensor, which its registers cannot be used without. It keeps
// them when it is off. Stopping also turns it off.
int krux_cam_power(bool enable);
#endif

// The next frame, not returned before, or NULL if none comes in time. It stays
// untouched until the next call.
const uint16_t *krux_cam_frame(uint32_t timeout_ms);

// Stops the camera and wipes every image it left in memory (mod_camera.c)
void krux_camera_wipe(void);
