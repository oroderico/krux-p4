// Waveshare ESP32-S3-Touch-LCD-2
#define MICROPY_HW_MCU_NAME                 "ESP32-S3"

// The SD card shares its wires with the display, and Krux Lite does not use it
#define MICROPY_PY_MACHINE_SDCARD           (0)

#include "../mpconfigboard_krux_p4.h"

#define MICROPY_HW_BOARD_NAME               "Krux Lite wave_s3_2"

#include "krux_board.h"
