set(IDF_TARGET esp32s3)

set(SDKCONFIG_DEFAULTS
    ${MICROPY_PORT_DIR}/boards/sdkconfig.base
    ${CMAKE_SOURCE_DIR}/boards/sdkconfig.krux_s3
    ${CMAKE_SOURCE_DIR}/boards/wave_s3_2/sdkconfig.board
)

set(MICROPY_FROZEN_MANIFEST ${CMAKE_SOURCE_DIR}/manifest_lite.py)

set(MICROPY_SOURCE_BOARD
    ${CMAKE_SOURCE_DIR}/boards/krux_p4_startup.c
)

set(MICROPY_PY_BTREE OFF)
set(MICROPY_PY_TINYUSB OFF)
