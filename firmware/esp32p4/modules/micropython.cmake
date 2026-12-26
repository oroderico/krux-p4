# Native modules. Libraries shared with the K210 firmware are compiled from
# firmware/MaixPy, without copying or changing them.

set(KRUX_MODULES_DIR ${CMAKE_CURRENT_LIST_DIR})
set(KRUX_K210_SRC ${CMAKE_CURRENT_LIST_DIR}/../../MaixPy/components/micropython/port/src)

# Plain C libraries, apart so that their generic header names stay private
set(KRUX_SECP256K1 ${KRUX_K210_SRC}/secp256k1/secp256k1)
add_library(krux_secp256k1 STATIC
    ${KRUX_SECP256K1}/src/secp256k1.c
    ${KRUX_SECP256K1}/src/precomputed_ecmult.c
    ${KRUX_SECP256K1}/src/precomputed_ecmult_gen.c
)
target_include_directories(krux_secp256k1 PRIVATE ${KRUX_SECP256K1})
# The options of the K210 build. host/build.sh has them too.
target_compile_definitions(krux_secp256k1 PRIVATE
    ENABLE_MODULE_RECOVERY=1 ENABLE_MODULE_EXTRAKEYS=1 ENABLE_MODULE_SCHNORRSIG=1
    ECMULT_WINDOW_SIZE=4 COMB_BLOCKS=2 COMB_TEETH=5 USE_EXTERNAL_DEFAULT_CALLBACKS)
target_compile_options(krux_secp256k1 PRIVATE -O2 -w)

file(GLOB KRUX_UR_SOURCES
    ${KRUX_K210_SRC}/bc-ur/src/*.c
    ${KRUX_K210_SRC}/bc-ur/src/types/*.c
    ${KRUX_K210_SRC}/bc-ur/src/sha256/sha256.c
)
add_library(krux_ur STATIC ${KRUX_UR_SOURCES})
target_include_directories(krux_ur PRIVATE ${KRUX_K210_SRC}/bc-ur ${KRUX_K210_SRC}/bc-ur/src)
target_compile_options(krux_ur PRIVATE -O2 -w)
target_link_libraries(krux_ur PRIVATE idf::heap)

file(GLOB KRUX_CRYPTO_SOURCES ${KRUX_K210_SRC}/uhashlib/crypto/*.c)
add_library(krux_crypto STATIC
    ${KRUX_CRYPTO_SOURCES}
    ${KRUX_K210_SRC}/qrcode/qrcodegen/qrcodegen.c
)
target_compile_options(krux_crypto PRIVATE -O2 -w)

# What depends on the chip
if(IDF_TARGET STREQUAL "esp32p4")
    set(KRUX_QUIRC_PIE k_quirc_pie.S)
    set(KRUX_CAMERA camera_csi.c)
    set(KRUX_CAMERA_LIBS idf::esp_driver_cam idf::esp_driver_isp)
else()
    set(KRUX_QUIRC_PIE k_quirc_pie_s3.S)
    set(KRUX_CAMERA camera_dvp.c)
    set(KRUX_CAMERA_LIBS idf::esp_driver_cam)
    # ESP-IDF lists a folder that does not exist for the ESP32-S3, and MicroPython hands
    # it over to a check that fails because of it
    get_target_property(KRUX_DIRS __idf_esp_hw_support INTERFACE_INCLUDE_DIRECTORIES)
    list(FILTER KRUX_DIRS EXCLUDE REGEX "mspi_timing_tuning/port/esp32s3/include$")
    set_target_properties(__idf_esp_hw_support PROPERTIES
        INTERFACE_INCLUDE_DIRECTORIES "${KRUX_DIRS}")
endif()

# QR code decoder, built as its own CMakeLists.txt does for these chips
set(KRUX_QUIRC ${KRUX_K210_SRC}/k_quirc)
add_library(krux_quirc STATIC
    ${KRUX_QUIRC}/src/k_quirc.c
    ${KRUX_QUIRC}/src/k_quirc_decode.c
    ${KRUX_QUIRC}/src/k_quirc_identify.c
    ${KRUX_QUIRC}/src/${KRUX_QUIRC_PIE}
    ${KRUX_QUIRC}/src/k_quirc_version.c
)
target_include_directories(krux_quirc PUBLIC ${KRUX_QUIRC}/include PRIVATE ${KRUX_QUIRC}/src)
target_compile_definitions(krux_quirc PRIVATE
    K_QUIRC_PIE K_QUIRC_ADAPTIVE_THRESHOLD K_QUIRC_BILINEAR_THRESHOLD K_QUIRC_INVERTED_RETRY)
target_compile_options(krux_quirc PRIVATE $<$<COMPILE_LANGUAGE:C>:-O2>)
target_link_libraries(krux_quirc PRIVATE idf::heap idf::log idf::freertos)

# RGB565 to LAB table
add_library(krux_lab STATIC ${KRUX_K210_SRC}/omv/img/lab_tab.c)
target_include_directories(krux_lab PRIVATE ${KRUX_MODULES_DIR}/compat)

add_library(usermod_krux INTERFACE)
target_sources(usermod_krux INTERFACE
    ${KRUX_MODULES_DIR}/krux_libs/mod_base32.c
    ${KRUX_MODULES_DIR}/krux_libs/mod_base43.c
    ${KRUX_MODULES_DIR}/krux_libs/mod_qrcode.c
    ${KRUX_MODULES_DIR}/krux_libs/mod_secp256k1.c
    ${KRUX_MODULES_DIR}/krux_libs/mod_shannon.c
    ${KRUX_MODULES_DIR}/krux_libs/mod_uur.c
    ${KRUX_MODULES_DIR}/esp/${KRUX_CAMERA}
    ${KRUX_MODULES_DIR}/esp/mod_system.c
    ${KRUX_MODULES_DIR}/krux_font.c
    ${KRUX_MODULES_DIR}/mod_camera.c
    ${KRUX_MODULES_DIR}/mod_flash.c
    ${KRUX_MODULES_DIR}/mod_hashlib.c
    ${KRUX_MODULES_DIR}/mod_image.c
    ${KRUX_MODULES_DIR}/mod_lcd.c
    ${KRUX_MODULES_DIR}/mod_ucryptolib.c
    ${KRUX_MODULES_DIR}/mod_uhashlib_hw.c
    ${KRUX_MODULES_DIR}/panel_dsi.c
    ${KRUX_MODULES_DIR}/panel_spi.c
)
target_include_directories(usermod_krux INTERFACE
    ${KRUX_MODULES_DIR}
    ${KRUX_MODULES_DIR}/compat
    ${KRUX_SECP256K1}
    ${KRUX_K210_SRC}/bc-ur
    ${KRUX_K210_SRC}/qrcode/qrcodegen
)
target_link_libraries(usermod_krux INTERFACE krux_secp256k1 krux_ur krux_crypto krux_quirc krux_lab
    ${KRUX_CAMERA_LIBS} idf::esp_lcd idf::esp_mm)

target_link_libraries(usermod INTERFACE usermod_krux)
