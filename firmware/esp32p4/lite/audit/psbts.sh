#!/usr/bin/env bash
# Attacks with transactions, on the PC build of Krux Lite (host/build.sh wave_s3_2):
#   psbts.sh              the malicious ones of make_psbts.py
#   psbts.sh SECONDS [N]  damaged copies of them, in N processes
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
port="$(cd "$here/../.." && pwd)"
python="$port/../../.venv/bin/python"
out="$port/build/audit"
mkdir -p "$out"
"$python" "$here/make_psbts.py" "$out/cases.json"
play() { # name, seed, seconds
    mkdir -p "$out/$1"
    : > "$out/$1/flash.bin"
    AUDIT_SEED="$2" AUDIT_SECONDS="$3" KRUX_FLASH="$out/$1/flash.bin" KRUX_SD="" \
        KRUX_OUT="$out/$1" KRUX_SCRIPT="$here/sign_psbts.py" \
        timeout $((60 + $3)) "$port/build/host-wave_s3_2/micropython" -X heapsize=16M \
        -m host_main > "$out/$1.log" 2>&1 || true
}
if [ $# = 0 ]; then
    play cases "" 0
    "$python" "$here/check_psbts.py" "$out/cases.json" "$out/cases.log"
else
    logs=()
    for n in $(seq "${2:-4}"); do
        play "damaged-$n" "$((RANDOM * 32768 + RANDOM))" "$1" &
        logs+=("$out/damaged-$n.log")
    done
    wait
    "$python" "$here/check_psbts.py" "$out/cases.json" "${logs[@]}"
fi
