#!/usr/bin/env bash
# Builds the firmware of the ESP32 boards.
#
#   ./build.sh [--base | --selftest] [--pre-rev3] [board]
#
#   --base      bare MicroPython, without Krux (board bring-up). The only image
#               with a Python console
#   --selftest  image that only runs the crypto self test (needs a Python with
#               embit and pycryptodome: PYTHON=..., default the .venv)
#   --pre-rev3  image for v0.x/v1.x silicon (default: v3.x)
#   board       directory under boards/ (default: wave_35)
#
# Needs MICROPY_DIR and an ESP-IDF environment. When they are not set, it looks
# for both in KRUX_P4_TOOLCHAIN (default: ../../../.toolchain).
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
toolchain="${KRUX_P4_TOOLCHAIN:-$here/../../../.toolchain}"

board=wave_35 image="" variant=""
for arg in "$@"; do
    case "$arg" in
        --base | --selftest) image="${arg#--}" ;;
        --pre-rev3) variant=PRE_REV3 ;;
        -*) echo "unknown option: $arg" >&2; exit 2 ;;
        *) board="$arg" ;;
    esac
done

export MICROPY_DIR="${MICROPY_DIR:-$(cd "$toolchain/micropython" && pwd)}"
if ! command -v idf.py >/dev/null; then
    export IDF_TOOLS_PATH="${IDF_TOOLS_PATH:-$(cd "$toolchain/espressif" && pwd)}"
    set +u
    # shellcheck disable=SC1091
    . "${IDF_PATH:-$toolchain/esp-idf}/export.sh" >/dev/null
    set -u
fi
# Everything is in the tree or in ESP-IDF, nothing is downloaded at build time
export IDF_COMPONENT_MANAGER=0

make -C "$MICROPY_DIR/mpy-cross" -j"$(nproc)" >/dev/null

name="$board"
args=(-D MICROPY_BOARD="$board" -D USER_C_MODULES="$here/modules/micropython.cmake")
if [ -n "$variant" ]; then
    name+="-pre_rev3"
    args+=(-D MICROPY_BOARD_VARIANT="$variant")
fi
if [ -n "$image" ]; then
    name+="-$image"
    args+=(-D MICROPY_FROZEN_MANIFEST="$here/manifest_$image.py")
fi
if [ "$image" = base ]; then
    args+=(-D KRUX_CONSOLE=1)
fi
if [ "$image" = selftest ]; then
    mkdir -p "$here/build/selftest"
    env -u PYTHONPATH -u VIRTUAL_ENV "${PYTHON:-$here/../../.venv/bin/python}" \
        "$here/selftest/make_vectors.py" "$here/build/selftest"
fi

build="$here/build/$name"
# Derived from boards/sdkconfig.*, whose changes ESP-IDF ignores when it exists
rm -f "$build/sdkconfig"
. "$here/frozen_stamp.sh"
frozen_stamp "$here" "$build"
build_stamp "$here"
idf.py -C "$here" -B "$build" "${args[@]}" build

# One image with everything, to be written at 0x0
chip="$(sed -n 's/^set(IDF_TARGET \(.*\))$/\1/p' "$here/boards/$board/mpconfigboard.cmake")"
(cd "$build" && python -m esptool --chip "$chip" merge_bin -o "krux-$name.bin" @flash_args)
sha256sum "$build/krux-$name.bin"
