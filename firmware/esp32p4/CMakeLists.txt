# ESP-IDF project that builds MicroPython + Krux for ESP32-P4 boards.
#
# This is MicroPython's ports/esp32/CMakeLists.txt adapted for an out-of-tree
# project. Being out of tree matters: MicroPython's own project pulls the
# ESP-Hosted Wi-Fi/Bluetooth stack in through the component manager. This one
# declares no managed component, so no radio driver is part of the build.

cmake_minimum_required(VERSION 3.16)

if(NOT DEFINED ENV{MICROPY_DIR})
    message(FATAL_ERROR "MICROPY_DIR is not set, use build.sh")
endif()
set(MICROPY_DIR $ENV{MICROPY_DIR})
set(MICROPY_PORT_DIR ${MICROPY_DIR}/ports/esp32)

if(NOT MICROPY_BOARD)
    set(MICROPY_BOARD wave_35)
endif()
set(MICROPY_BOARD_DIR ${CMAKE_CURRENT_LIST_DIR}/boards/${MICROPY_BOARD})
if(NOT EXISTS ${MICROPY_BOARD_DIR}/mpconfigboard.cmake)
    message(FATAL_ERROR "Invalid MICROPY_BOARD specified: ${MICROPY_BOARD}")
endif()

set(SDKCONFIG ${CMAKE_BINARY_DIR}/sdkconfig)
set(MICROPY_USER_FROZEN_MANIFEST ${MICROPY_FROZEN_MANIFEST})

include(${MICROPY_BOARD_DIR}/mpconfigboard.cmake)
if(MICROPY_BOARD_VARIANT)
    include(${CMAKE_CURRENT_LIST_DIR}/boards/mpconfigvariant_${MICROPY_BOARD_VARIANT}.cmake)
endif()

if(KRUX_CONSOLE)
    list(APPEND MICROPY_DEF_BOARD KRUX_CONSOLE=1)
endif()

if(MICROPY_USER_FROZEN_MANIFEST)
    set(MICROPY_FROZEN_MANIFEST ${MICROPY_USER_FROZEN_MANIFEST})
endif()

file(WRITE ${CMAKE_BINARY_DIR}/sdkconfig.combined.in "")
foreach(SDKCONFIG_DEFAULT ${SDKCONFIG_DEFAULTS})
    file(READ ${SDKCONFIG_DEFAULT} CONTENTS)
    file(APPEND ${CMAKE_BINARY_DIR}/sdkconfig.combined.in "${CONTENTS}\n")
endforeach()
configure_file(${CMAKE_BINARY_DIR}/sdkconfig.combined.in ${CMAKE_BINARY_DIR}/sdkconfig.combined COPYONLY)
set(SDKCONFIG_DEFAULTS ${CMAKE_BINARY_DIR}/sdkconfig.combined)

set(MICROPY_USER_LDFRAGMENTS ${CMAKE_CURRENT_LIST_DIR}/modules/esp/linker.lf)

include($ENV{IDF_PATH}/tools/cmake/project.cmake)

# "<board> <Krux version>-p4.<release of this port>", which updates from the SD
# card are checked by (shims/ota_update.py)
file(READ ${CMAKE_CURRENT_LIST_DIR}/../../src/krux/metadata.py KRUX_METADATA)
string(REGEX MATCH "VERSION = \"([^\"]+)\"" _ "${KRUX_METADATA}")
set(KRUX_VERSION ${CMAKE_MATCH_1})
file(STRINGS ${CMAKE_CURRENT_LIST_DIR}/version.txt KRUX_P4_RELEASE LIMIT_COUNT 1)
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
    ${CMAKE_CURRENT_LIST_DIR}/version.txt
    ${CMAKE_CURRENT_LIST_DIR}/../../src/krux/metadata.py)
set(PROJECT_VER "${MICROPY_BOARD} ${KRUX_VERSION}-p4.${KRUX_P4_RELEASE}")
project(krux)
