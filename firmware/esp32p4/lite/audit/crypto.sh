#!/usr/bin/env bash
# crypto.sh [SECONDS] [N] [SIGNATURES]   signatures of each kind, new seeds and encrypted
# codes, in N processes
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
port="$(cd "$here/../.." && pwd)"
python="$port/../../.venv/bin/python"
out="$port/build/audit"
mkdir -p "$out"
PYTHONPATH="$port/../../vendor/embit/src" "$python" -c \
    'from embit.wordlists.bip39 import WORDLIST; print("\n".join(WORDLIST))' > "$out/words.txt"
logs=() pids=()
for n in $(seq "${2:-4}"); do
    mkdir -p "$out/crypto-$n"
    : > "$out/crypto-$n/flash.bin"
    AUDIT_SEED="$((RANDOM * 32768 + RANDOM))" AUDIT_SECONDS="${1:-30}" \
        AUDIT_SIGNATURES="${3:-400}" \
        KRUX_FLASH="$out/crypto-$n/flash.bin" KRUX_SD="" KRUX_OUT="$out/crypto-$n" \
        KRUX_SCRIPT="$here/crypto.py" timeout $((60 + ${1:-30})) \
        "$port/build/host-wave_s3_2/micropython" -X heapsize=16M -m host_main \
        > "$out/crypto-$n.log" 2>&1 &
    pids+=($!)
    logs+=("$out/crypto-$n.log")
done
for pid in "${pids[@]}"; do wait "$pid" || echo "one of them ended badly"; done
"$python" "$here/check_crypto.py" "$out/words.txt" "${logs[@]}"
