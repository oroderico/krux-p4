# Early silicon (v0.x / v1.x). ESP-IDF supports either v0.x/v1.x or v3.x chips
# per image, never both.
list(APPEND SDKCONFIG_DEFAULTS
    ${MICROPY_PORT_DIR}/boards/sdkconfig.p4_pre_rev3
)
