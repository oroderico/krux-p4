#!/usr/bin/env bash
# Everything the PC build checks, on BOARD (default: wave_35). Needs a Python with embit, pycryptodome and OpenCV
# (PYTHON=..., default: the repository's .venv) and a build from host/build.sh.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
export BOARD="${BOARD:-wave_35}"
build="$(dirname "$here")/build"
out="$build/host-out"
[ "$BOARD" = wave_35 ] || out+="-$BOARD"
python="${PYTHON:-$here/../../../.venv/bin/python}"
mkdir -p "$out/reboot"
"$python" "$here/../selftest/make_vectors.py" "$out"
OUT="$out" "$python" "$here/make_psbt.py"

if [ "$BOARD" = wave_s3_2 ]; then # Krux Lite: no SD card, no seed stored
    OUT="$out" "$python" "$here/make_frames.py" "$build/host-$BOARD/micropython"
    "$here/run.sh" vectors lite_menus lite_sign lite_camera lite_layout held crash
    "$here/run.sh" lite_new_seed lite_new_seed_d6 lite_new_seed_24 lite_numbers lite_new_words lite_new_words_24 lite_encrypted
    tail -1 "$out/lite_sign.log" | grep -q "POWER OFF"
    exit 0
fi

truncate -s 0 "$out/sd.img"
truncate -s 8M "$out/sd.img"
OUT="$out" "$python" "$here/make_frames.py" "$build/host-$BOARD/micropython"
export SD="$out/sd.img"
"$here/run.sh" vectors first_boot sign_sd camera crash storage held
"$here/run.sh" scan entropy plates tools fill_flash printers
# The same flash and card after a power cycle
mkdir -p "$out/filled"
cp "$out/first_boot/flash.bin" "$out/reboot/flash.bin"
cp "$out/fill_flash/flash.bin" "$out/filled/flash.bin"
KEEP=1 "$here/run.sh" reboot filled

# Updates from the SD card: the card and the flash go from each script to the next
OUT="$out" "$python" "$here/make_update.py"
export SD="$out/update.img" KRUX_PUBKEY="$(cat "$out/update_files/pubkey.txt")"
truncate -s 0 "$SD"
truncate -s 40M "$SD"
mkdir -p "$out"/update_{refused,install,installed}
cp "$out/update_files/flash.bin" "$out/update_refused/"
KEEP=1 "$here/run.sh" update_refused
cp "$out/update_files/flash.bin" "$out/update_install/"
KEEP=1 "$here/run.sh" update_install
# Without a power chip, turning off is a restart
ending="POWER OFF"
[ "$BOARD" != wave_43 ] || ending="RESET"
tail -1 "$out/update_install.log" | grep -q "$ending"
cp "$out/update_install/flash.bin" "$out/update_installed/"
KEEP=1 "$here/run.sh" update_installed
# The same, but the new firmware is reset before it is ready for the user
mkdir -p "$out"/update_{trial,undone}
cp "$out/update_install/flash.bin" "$out/update_trial/"
KEEP=1 "$here/run.sh" update_trial
cp "$out/update_trial/flash.bin" "$out/update_undone/"
KEEP=1 "$here/run.sh" update_undone
