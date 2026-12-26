#!/usr/bin/env bash
# Plays scripts on the PC build and joins their screenshots in one image.
#
#   host/run.sh script...     results: build/host-out/<script>.png and .log
#
# Each script starts from an empty flash. "KEEP=1" keeps the previous contents,
# as after a reboot. SD=file uses an SD card image. BOARD=name plays them on another
# board, with results in build/host-out-<name>/.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
build="$(dirname "$here")/build"
board="${BOARD:-wave_35}"
program="$build/host-$board/micropython"
results="$build/host-out"
[ "$board" = wave_35 ] || results+="-$board"

play() {
    local name="$1" out="$results/$1" rc=0
    mkdir -p "$out"
    [ "${KEEP:-0}" = 1 ] || : > "$out/flash.bin"
    find "$out" -name '*.ppm' -delete
    KRUX_FLASH="$out/flash.bin" KRUX_SD="${SD:-}" KRUX_OUT="$out" \
        KRUX_SCRIPT="$here/scripts/$name.py" \
        timeout "${LIMIT:-60}" "$program" -X heapsize=16M -m host_main > "$out.log" 2>&1 || rc=$?
    if ls "$out"/*.ppm >/dev/null 2>&1; then
        python3 "$here/ppm2png.py" "$out.png" "$out"/*.ppm
    fi
    echo "$name: exit $rc, $(tail -1 "$out.log" | cut -c1-200)"
    return "$rc"
}

pids=() failed=0
for script in "$@"; do play "$script" & pids+=($!); done
for pid in "${pids[@]}"; do wait "$pid" || failed=1; done
exit "$failed"
