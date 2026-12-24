#!/usr/bin/env bash
# Builds the firmware as a PC program: same MicroPython version, same Python
# code, same native modules, on top of fake hardware (fake_idf.c, py/).
#
#   host/build.sh [board]     output: build/host-<board>/micropython
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
p4="$(dirname "$here")"
toolchain="${KRUX_P4_TOOLCHAIN:-$p4/../../../.toolchain}"
MICROPY_DIR="${MICROPY_DIR:-$(cd "$toolchain/micropython" && pwd)}"
MBEDTLS_DIR="${IDF_PATH:-$(cd "$toolchain/esp-idf" && pwd)}/components/mbedtls/mbedtls"
board="${1:-wave_35}"
build="$p4/build/host-$board"
k210="$p4/../MaixPy/components/micropython/port/src"
mkdir -p "$build/lib"

# Plain C libraries, the ones modules/micropython.cmake builds, plus mbedTLS
objects=()
compile() { # name flags... -- sources...
    local name="$1" flags=() pids=() src obj pid
    shift
    while [ "$1" != -- ]; do flags+=("$1"); shift; done
    shift
    for src in "$@"; do
        obj="$build/lib/$name-$(basename "$src" .c).o"
        objects+=("$obj")
        gcc -O2 -w "${flags[@]}" -c "$src" -o "$obj" &
        pids+=($!)
    done
    for pid in "${pids[@]}"; do wait "$pid"; done
}
secp="$k210/secp256k1-embedded"
compile secp -DHAVE_CONFIG_H -I"$p4/modules/secp256k1" -I"$secp/secp256k1" -I"$secp/secp256k1/src" -I"$secp/mpy/config" \
    -- "$secp/secp256k1/src/secp256k1.c" "$secp/mpy/config/ext_callbacks.c"
compile ur -I"$k210/bc-ur" -I"$k210/bc-ur/src" -- "$k210"/bc-ur/src/*.c
compile urtypes -I"$k210/bc-ur" -I"$k210/bc-ur/src" -- "$k210"/bc-ur/src/types/*.c
compile ursha -I"$k210/bc-ur" -I"$k210/bc-ur/src" -- "$k210/bc-ur/src/sha256/sha256.c"
compile crypto -O2 -- "$k210"/uhashlib/crypto/*.c "$k210/qrcode/qrcodegen/qrcodegen.c"
compile quirc -DK_QUIRC_ADAPTIVE_THRESHOLD -DK_QUIRC_BILINEAR_THRESHOLD -DK_QUIRC_INVERTED_RETRY \
    -I"$k210/k_quirc/include" -I"$k210/k_quirc/src" -- "$k210"/k_quirc/src/*.c
compile lab -I"$p4/modules/compat" -- "$k210/omv/img/lab_tab.c"
compile mbedtls -I"$here/include" -I"$MBEDTLS_DIR/include" -DMBEDTLS_CONFIG_FILE='"mbedtls_host_config.h"' \
    -- "$MBEDTLS_DIR"/library/{aes,block_cipher,cipher,cipher_wrap,constant_time,gcm,platform,platform_util,sha256}.c
ar rcs "$build/lib/libkrux.a" "${objects[@]}"

make -C "$MICROPY_DIR/mpy-cross" -j"$(nproc)" >/dev/null
make -C "$MICROPY_DIR/ports/unix" -j"$(nproc)" \
    VARIANT_DIR="$here/variant" BUILD="$build" BOARD_DIR="$p4/boards/$board" \
    CFLAGS_EXTRA="-I$p4/boards/$board" USER_C_MODULES="$p4" \
    KRUX_LIB="$build/lib/libkrux.a" MBEDTLS_DIR="$MBEDTLS_DIR"
