# Krux on ESP32-P4

The same Krux application (`src/krux`), built on current MicroPython instead of
MaixPy. This folder holds what goes underneath it: native modules and Python
shims with the interface of their MaixPy counterparts, and board definitions.

> **Experimental. Use it only with testnet and throwaway seeds.** The firmware is
> neither signed nor reviewed. See the [roadmap](../../ROADMAP.md).

| Board | Name | Status |
|---|---|---|
| Waveshare ESP32-P4-WIFI6-Touch-LCD-3.5 | `wave_35` | starts on hardware (chip v1.3): display, touch, buttons, camera and signing by QR code run; see the [roadmap](../../ROADMAP.md#confirmed-on-the-board) |
| Waveshare ESP32-P4-WIFI6-Touch-LCD-4.3 | `wave_43` | starts on hardware (chip v1.3): display, touch, brightness, reading QR codes and pictures of backup plates, the SD card and the battery icon work, see [below](#the-43-inch-board) |

## Layout

| Path | Contents |
|---|---|
| `boards/` | shared configuration, and one folder per board |
| `modules/` | native modules: `lcd`, `image`, `_camera` (under `sensor`), `flash`, `ucryptolib`, `hashlib`, and wrappers that compile the K210 libraries unmodified |
| `shims/` | Python side of the MaixPy interface, and the start-up code |
| `host/` | the firmware as a PC program, on fake hardware |
| `selftest/` | crypto self test, as a separate image |
| `signer.py`, `version.txt` | who can sign updates from the SD card, and the release of this port |
| `manifest.py` | list of the Python files frozen in the firmware |

## Build

```bash
git clone --recurse-submodules https://github.com/oroderico/krux-p4
cd krux-p4/firmware/esp32p4
```

Needs MicroPython v1.29.0 (with `lib/micropython-lib`) and ESP-IDF v5.5.4 with
the `esp32p4` tools. Point `MICROPY_DIR` to the first and run the `export.sh` of
the second, or put both in the folder named by `KRUX_P4_TOOLCHAIN`, as
`micropython/`, `esp-idf/` and `espressif/` (the IDF tools).

```bash
./build.sh              # silicon v3.x
./build.sh --pre-rev3   # silicon v0.x and v1.x
./build.sh wave_43      # another board, also with --pre-rev3 if needed
```

Each chip revision only runs its own image. `esptool.py chip_id` shows which one
the board has. The result is `build/<name>/krux-<name>.bin`, a single image to be
written at address 0.

## Flash

Erasing first removes whatever the previous firmware left in the storage area.

```bash
esptool.py --chip esp32p4 erase_flash
esptool.py --chip esp32p4 write_flash 0x0 build/wave_35/krux-wave_35.bin
```

If the board is not found, hold BOOT while connecting the cable.

## Test without a board

```bash
# Once, and after each update: the scripts use the Python of the repository's .venv
(cd ../.. && uv sync && uv run poe secp256k1-build)
host/build.sh && host/test.sh
host/build.sh wave_43 && BOARD=wave_43 host/test.sh
```

This runs the real MicroPython version, Python code and native modules on a PC,
with a fake panel, touch controller, power chip, camera, flash and SD card. It checks the
native cryptography against CPython, and then plays a user who sets the device
up, loads a mnemonic and signs a PSBT, from the SD card and from QR codes. The
signature has to be the one that embit computes. It also installs an update from the
SD card, and tries many that have to be refused. Screenshots are saved to `build/host-out/`,
and to `build/host-out-<board>/` for other boards.

It says nothing about timing, memory limits or wiring: those need the board.

## Buttons

On `wave_35`, from top to bottom: BOOT goes back an item, RESET restarts the
board, PWR goes forward. Items are selected with the touch screen. Holding PWR
for several seconds turns the board off.

On `wave_43`, BOOT goes forward, and it is the only button that Krux reads. It is the
one in the middle, between POWER, which Krux does not see, and RESET.

## Touch

If the screen registers touches by itself, raise **Settings > Hardware >
Touchscreen > Touch Threshold** from 22 to 70. This setting does nothing on `wave_43`.

## The 4.3 inch board

Its panel has 480x800 pixels. Krux draws on a screen of 320x533 and `modules/panel_dsi.c`
shows it 1.5 times larger, so pages look as on the 3.5 inch board, with more room at the
bottom. What is different:

- The ESP32-P4 keeps the picture in its external memory. It is wiped before a restart.
- The touch controller has no interrupt, so Krux asks it for touches as it waits.
- There is no power chip. Krux only knows the voltage of the battery: the icon shows a
  rough charge, is never green, and can look full while the battery still charges.
- Krux cannot turn the board off. **Shutdown** restarts it, with no mnemonic loaded.
  On battery, holding the POWER button for 2 seconds turns it off, and a short press turns
  it on.
- With a battery, the board restarts when the USB cable is removed, and the mnemonic has to
  be loaded again. In its schematic, USB power keeps the converter of the battery off, so
  there is no power for a moment until that one starts.
- Printers are refused until someone who has one checks the pins of its header. Help is
  welcome.
- The flash has 32 MB and Krux uses the first 16. The other half is not covered by the
  flash map, nor by the tamper check flash hash.

## Camera

The OV5647 streams 800x800 pixels. The 480x640 in the middle, as seen in
portrait, are what Krux shows, at half size, and QR codes are searched in them at
full size. Zoomed mode, which also reads backup plates, uses the 240x320 in the
middle, and only the 400x400 there count for the exposure. The frames are wiped when
the camera stops, except for the last small image, which Krux may still need. That
one stays until the camera is used again or the board restarts.

If it does not work, the console tells why at start-up, after `Camera not found`.

## Printers

**Never tested with real hardware**, only against imitations in the PC build: the
author of this port has no printer. If you have one, please report how it goes.

On `wave_35` the default pins are on the rear header, side by side: GPIO 32 is TX
and goes to the RX of the printer, GPIO 33 is RX and goes to its TX. Grounds must
be joined too. The pins take 3.3 V and no more. Settings accept other pins of the
header, but not those that drive something on the board.

## Backup plates

To try the scanning without a metal plate, show Krux's own pictures of plates on a
screen, in [`docs/img/tinyseed_binarygrid`](../../docs/img/tinyseed_binarygrid). To
print them, `host/plate_sheets.py <folder>`, run with the repository's `.venv`, makes
A4 sheets (PDF and PNG). Each one lists the words it holds, from public test mnemonics.

Krux expects the plate to be straight: in the PC build, 1 degree of tilt is read and
2 are not. It draws a square on each hole it recognises, so turn the board until
every hole has one. Holes must be painted over more than half of their cell, and light
makes them look smaller. Pictures say nothing about glare and shadows on real metal.

## Update from the SD card

**Off by default.** This project publishes no signing key, on purpose: with one,
every user would have to trust whoever holds it. To update from the card, build the
firmware with a key of your own, and sign your own updates. Without one, update by
USB, as in [Flash](#flash), leaving out `erase_flash` to keep settings and mnemonics.

To set it up, once:

1. In a folder **outside of this repository**, run `<repository>/krux
   generate-keypair`. It makes `privkey.pem` and `pubkey.pem`.
2. Keep `privkey.pem` secret, with a backup. Whoever has it can sign firmware that
   your device accepts. If you lose it, updates go by USB again.
3. Run `<repository>/krux pem-to-pubkey pubkey.pem`, and put the result in
   `SIGNER_PUBKEY`, in `signer.py`.
4. Build, and flash by USB this first time.

For each update:

1. Raise the number in `version.txt`, unless Krux itself has a new version, and
   build with the same key in `signer.py`.
2. Copy `build/<name>/krux.bin`, **not** `krux-<name>.bin`, as `firmware.bin`.
3. Sign it: `<repository>/krux sign firmware.bin privkey.pem`.
4. Put `firmware.bin` and `firmware.bin.sig` on a FAT32 card and turn the device on.

Krux checks the signature, the board, the chip revision and that the version is
newer, shows the version and the SHA256, and asks. The new firmware goes to the slot
that is not in use, and is checked again there before the device switches to it. If
it stops before Krux has waited for the user for two seconds, the next start goes back to the
previous one. Settings and mnemonics stay. The tamper check flash hash changes, as
the flash did.

The signature protects the SD card only. **Anyone with the board and a USB cable can
write any firmware to it**, since secure boot is not used.

## Test the cryptography on a board

`build.sh --selftest` (with `--pre-rev3` for older chips) makes an image that only
runs known answers through the crypto code and shows how many passed: hashes,
AES, the official BIP39 and BIP32 vectors, KEF, and PSBTs whose signatures must be
the same bytes that embit's Python code gives on the PC. Flash it like the
firmware, at 0x0, and flash the firmware again afterwards. Settings and stored
mnemonics stay.

## What changed in Krux itself

Only what a new board needs. Every change depends on the board, so the K210
devices behave as before, and `firmware/MaixPy` is untouched.
These commands show them all:

```bash
git remote add upstream https://github.com/selfcustody/krux
git fetch upstream
git diff upstream/develop...HEAD -- src
```

| File in `src/` | Change | Why |
|---|---|---|
| `boot.py` | calls another updater (`shims/ota_update.py`) on boards with ESP32 firmware slots | the one of Krux writes to K210 boot addresses, where the ESP32-P4 has its bootloader |
| `krux/kboard.py` | `is_wave_35`, `is_wave_43`, `is_esp32p4`, `has_large_display` and `has_ota_slots` | describe the board to the rest of the code |
| `krux/camera.py` | exposure and zoom of the OV5647 and OV5640 | Krux did not know these sensors |
| `krux/input.py` | the lower button can be the one of the power chip, a touch controller may have no interrupt pin, and a finger on the screen at start does not turn the touch off | that is how these boards are wired, with no button to select |
| `krux/touch.py`, `krux/touchscreens/gt911_polled.py` | a driver for a GT911 without an interrupt pin | the 4.3 inch board has it that way |
| `krux/display.py`, `krux/pages/qr_capture.py`, `capture_entropy.py`, `fill_flash.py`, `tiny_seed.py` | the layout of the Maix Amigo also applies to these boards | same 320x480 screen, or taller |
| `krux/pages/mnemonic_loader.py` | a SeedQR is also read when `latin-1` is unknown | current MicroPython refuses it, the one of the K210 ignores the name |
| `krux/pages/settings_page.py` | brightness applies to these boards | they have a backlight pin |

Outside of `src/`, the simulator and the tests know the 3.5 inch board, and the tests also the 4.3 inch one.

Everything else is below Krux, in this folder. Where MicroPython and the K210
firmware disagree, it follows the K210:

- `deflate` has no header, a 1 KB window and a 100 KB limit by default. With
  MicroPython's own defaults, compressed BBQr codes and backups do not open.
- `flash` takes absolute addresses, with the limits described below.
- `machine` and `fpioa_manager` offer MaixPy's classes. The serial port of the
  printers refuses pins that the board uses.
- There is no `nvs` partition: MicroPython would write to it at boot, changing
  the tamper check flash hash.

## Differences from the K210 devices

- `image` only has the functions that Krux uses.
- Printers (thermal and CNC) have never been tested with real hardware. See below.
- No radio: Wi-Fi, Bluetooth and the network stack are not compiled in, and the
  firmware holds the ESP32-C6 of the board in reset as soon as it starts. Before
  that, for a moment at each power-up, the chip runs: the board has a resistor
  (R25) that enables it until the firmware takes over. The same goes for the
  download mode, entered with the BOOT button.
- Updates from the SD card need a build with your own key. See [above](#update-from-the-sd-card).
- `flash.erase()` only reaches the user data partition. Outside of it,
  `flash.write()` only accepts blank sectors, which lets Krux fill the unused
  flash and never touches the bootloader or the firmware.
- The storage of settings and mnemonics is only formatted when there is none, as on
  the first boot. If it is there but cannot be read, the screen says so for 10 seconds
  and Krux starts without it. Restart to try again, or start over with
  *Tools > Flash Tools > Erase User's Data*.
- There is no Python prompt (REPL), and no compiler to run code that is not in the
  firmware. If Krux stops with an error, the screen shows the kind of error and
  where it was, for 10 seconds. The Python memory and the images of the camera are
  then wiped and the board restarts. Please include what it says when reporting a
  problem.
- Messages still go out on the USB serial port. An error is shown there without its
  text, which could have data of the user. A crash of the native code restarts the
  board with no message, and without wiping the memory.
- Without secure boot, the loader in the chip's ROM still obeys whoever has the
  board and a cable. It can read the flash, where encrypted mnemonics are, and
  write another firmware.

## Credits

Pin assignments, panel set-up and power management follow
[Kern](https://github.com/odudex/Kern) (MIT) by odudex. The ST7796 register
values come from Espressif's `esp_lcd_st7796`, and those of the OV5647 from its
`esp_cam_sensor` (both Apache-2.0). The ST7701 register values come from Waveshare's
`esp32_p4_wifi6_touch_lcd_4_3` (Apache-2.0). The functions of `image` behave as those of
[OpenMV](https://github.com/openmv/openmv)'s imlib (MIT), which MaixPy uses.

[kkdao](https://github.com/kkdao/krux/tree/p4/port), who has another port of Krux to
this chip, found and first fixed two faults of the K210's `qrcode` module, which
`modules/krux_libs/mod_qrcode.c` avoids. That port had the 4.3 inch board before this
one, and the ideas of drawing on a smaller screen shown 1.5 times larger, and of
dropping the touch that caused a restart, are from there. So are those of keeping a
storage that cannot be read, and the touch when a finger is on the screen at start.

The notices of the MIT projects are in [licenses/MIT.txt](licenses/MIT.txt), and the
Apache-2.0 text is in [licenses/Apache-2.0.txt](licenses/Apache-2.0.txt).
