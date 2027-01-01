#!/usr/bin/env bash
# fuzz.sh [SECONDS]   the C code behind the camera, with sanitizers, two processes of each,
# and the Python code that joins the parts of animated QR codes
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
port="$(cd "$here/../.." && pwd)"
k210="$port/../MaixPy/components/micropython/port/src"
out="$port/build/audit"
mkdir -p "$out"
gcc -g -O1 -w -fsanitize=address,undefined -fno-sanitize-recover=undefined \
    -DK_QUIRC_ADAPTIVE_THRESHOLD -DK_QUIRC_BILINEAR_THRESHOLD -DK_QUIRC_INVERTED_RETRY \
    -I"$k210/qrcode/qrcodegen" -I"$k210/k_quirc/include" -I"$k210/k_quirc/src" \
    -I"$k210/bc-ur" -I"$k210/bc-ur/src" "$here/fuzz.c" "$k210"/k_quirc/src/*.c \
    "$k210"/bc-ur/src/*.c "$k210"/bc-ur/src/types/*.c "$k210/bc-ur/src/sha256/sha256.c" \
    -lm -o "$out/fuzz"
mkdir -p "$out/parts"
: > "$out/parts/flash.bin"
failed=0 pids=()
AUDIT_SEED="$((RANDOM * 32768 + RANDOM))" AUDIT_SECONDS="${1:-40}" \
    KRUX_FLASH="$out/parts/flash.bin" KRUX_SD="" KRUX_OUT="$out/parts" \
    KRUX_SCRIPT="$here/qr_parts.py" timeout $((60 + ${1:-40})) \
    "$port/build/host-wave_s3_2/micropython" -X heapsize=16M -m host_main \
    > "$out/parts.log" 2>&1 &
pids+=($!)
for n in 1 2; do
    for what in qr ur cbor; do
        "$out/fuzz" "$what" "${1:-40}" > "$out/fuzz-$what-$n.log" 2>&1 &
        pids+=($!)
    done
done
for pid in "${pids[@]}"; do wait "$pid" || failed=1; done
for log in "$out"/fuzz-*-[12].log; do echo "$(basename "$log"): $(tail -1 "$log" | cut -c1-400)"; done
grep "^PART" "$out/parts.log" || failed=1
exit "$failed"
