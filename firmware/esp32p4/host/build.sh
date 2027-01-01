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
. "$p4/frozen_stamp.sh"
frozen_stamp "$p4" "$build"
build_stamp "$p4"
manifest="$here/manifest.py"
[ "$board" != wave_s3_2 ] || manifest="$here/manifest_lite.py"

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
secp="$k210/secp256k1/secp256k1"
compile secp -DENABLE_MODULE_RECOVERY=1 -DENABLE_MODULE_EXTRAKEYS=1 -DENABLE_MODULE_SCHNORRSIG=1 \
    -DECMULT_WINDOW_SIZE=4 -DCOMB_BLOCKS=2 -DCOMB_TEETH=5 -DUSE_EXTERNAL_DEFAULT_CALLBACKS -I"$secp" \
    -- "$secp"/src/{secp256k1,precomputed_ecmult,precomputed_ecmult_gen}.c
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
    VARIANT_DIR="$here/variant" FROZEN_MANIFEST="$manifest" BUILD="$build" BOARD_DIR="$p4/boards/$board" \
    CFLAGS_EXTRA="-I$p4/boards/$board" USER_C_MODULES="$p4" \
    KRUX_LIB="$build/lib/libkrux.a" MBEDTLS_DIR="$MBEDTLS_DIR"
