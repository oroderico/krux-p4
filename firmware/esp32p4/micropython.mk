# Native modules for the PC build of the firmware (see host/build.sh). The
# ESP32-P4 build uses modules/micropython.cmake.
KRUX_P4_DIR := $(USERMOD_DIR)
KRUX_K210_SRC := $(KRUX_P4_DIR)/../MaixPy/components/micropython/port/src
SRC_USERMOD_C += $(wildcard $(KRUX_P4_DIR)/modules/*.c)
SRC_USERMOD_C += $(wildcard $(KRUX_P4_DIR)/modules/krux_libs/*.c)
SRC_USERMOD_C += $(wildcard $(KRUX_P4_DIR)/host/*.c)
CFLAGS_USERMOD += -Wno-error -Wno-unused-parameter -Wno-sign-compare -Wno-double-promotion -Wno-float-conversion
CFLAGS_USERMOD += -I$(KRUX_P4_DIR)/host/include -I$(KRUX_P4_DIR)/modules -I$(KRUX_P4_DIR)/modules/compat
CFLAGS_USERMOD += -I$(MBEDTLS_DIR)/include -DMBEDTLS_CONFIG_FILE='"mbedtls_host_config.h"'
CFLAGS_USERMOD += -I$(KRUX_K210_SRC)/secp256k1-embedded/secp256k1 -I$(KRUX_K210_SRC)/bc-ur
CFLAGS_USERMOD += -I$(KRUX_K210_SRC)/qrcode/qrcodegen -I$(KRUX_K210_SRC)/k_quirc/include
LDFLAGS_USERMOD += $(KRUX_LIB) -lm
