set(IDF_TARGET esp32p4)

set(SDKCONFIG_DEFAULTS
    ${MICROPY_PORT_DIR}/boards/sdkconfig.base
    ${CMAKE_SOURCE_DIR}/boards/sdkconfig.krux_p4
    ${CMAKE_SOURCE_DIR}/boards/wave_35/sdkconfig.board
)

set(MICROPY_FROZEN_MANIFEST ${CMAKE_SOURCE_DIR}/manifest.py)

set(MICROPY_SOURCE_BOARD
    ${CMAKE_SOURCE_DIR}/boards/krux_p4_startup.c
)

set(MICROPY_PY_BTREE OFF)
set(MICROPY_PY_TINYUSB OFF)
