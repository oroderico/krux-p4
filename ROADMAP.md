# Krux on ESP32-P4: roadmap

An **experimental, unofficial** port of [Krux](https://github.com/selfcustody/krux) to the ESP32-P4.

> **Warning:** this port is incomplete and unaudited. Use it with **testnet and throwaway mnemonics only**.
> It is not a Krux release and is not endorsed by the Krux maintainers.

## Goal

Canaan, the maker of the Kendryte K210, the chip behind every device Krux supports today, [closed the division behind it in June 2025](https://www.jonpeddie.com/news/k210-puts-risc-v-ai-on-the-edge-in-2018/). This port aims to run **the same Krux**, with the same screens, features and translations people already know, on hardware that will still be available.

The application in `src/krux` is kept, not rewritten. What changes is the layer below it: new native modules offer the API that Krux already uses from MaixPy, on top of upstream MicroPython and ESP-IDF. K210 devices keep working from the same source tree, so the work can be proposed upstream in small pieces. [What changed in Krux itself, and why](firmware/esp32p4/README.md#what-changed-in-krux-itself).

## First target

[Waveshare ESP32-P4-WIFI6-Touch-LCD-3.5](https://docs.waveshare.com/ESP32-P4-WIFI6-Touch-LCD-3.5) (`wave_35`)

| Part | Hardware |
|---|---|
| Display | 320x480, ST7796 over SPI (same resolution as the Maix Amigo) |
| Touch | FT6336 over I2C |
| Camera | OV5647 over MIPI-CSI |
| Power | AXP2101, optional battery |
| Storage | 16 MB flash, microSD |
| Radio | None in the ESP32-P4. The board carries a separate ESP32-C6, which the port holds in reset once it starts. Until then, for a moment at power-up, the board itself enables it |

Second target: Waveshare ESP32-P4-WIFI6-Touch-LCD-4.3 (`wave_43`). Confirmed on a board with chip v1.3: the picture is right and steady, touches land where they should, brightness changes, the BOOT button goes to the next item, the camera reads a mnemonic from a QR code and from pictures of Tinyseed, OneKey KeyTag and Binary Grid plates of 12 words, and files saved to the SD card open on a PC. The flash is filled with camera entropy to the end, and the tamper check flash hash is the same after a restart. An update from the SD card, signed with a test key, was installed, and after one that was defective on purpose the board went back by itself to the version before. A testnet transaction that spends from Native Segwit was read from Sparrow's animated QR code, signed, shown as QR codes and broadcast. Two more, one that spends from Native Segwit and one from Taproot, were signed from the SD card and broadcast too, and Krux warns of a path mismatch when the wallet is set to Taproot and the coins are in Native Segwit. The crypto self test passes, and after a restart nothing is left in the RAM of the images of the camera and the screen. The board runs on battery, and its POWER button turns it off and on. The battery was drained until the board went off, and its icon turned red before that. How long it lasts was not measured. Printers are not a priority on this board, and **help is welcome**: someone who has one can choose the pins of the header and test it. [What is different](firmware/esp32p4/README.md#the-43-inch-board).

## Phases

Status: ✅ done · 🚧 in progress · ⬜ not started. A phase is done only when its check passes **on the real board**.

| Phase | Scope | Done when | Status |
|---|---|---|---|
| **0. Bring-up** | MicroPython v1.29.0 on ESP-IDF v5.5.4, no Wi-Fi or Bluetooth in the build, ESP32-C6 held in reset | MicroPython starts and runs Krux on the board | ✅ |
| **1. User interface** | Display, touch, settings storage, Krux frozen into the firmware, board added to simulator and tests | Logo, login, menus and settings work, and settings survive a reboot | ✅ |
| **2. Cryptography** | secp256k1, hashes, AES including GCM, BC-UR | BIP39, BIP32 and KEF vectors pass, and a test PSBT gets the same signature as on the simulator | ✅ |
| **3. Camera and QR (testnet MVP)** | Camera, QR scanning, SD card, battery and power-off | A testnet transaction is signed end to end with Sparrow, by animated QR and by SD card | ✅ |
| **4. Feature parity** | Tiny Seed, Stackbit and OneKey KeyTag scanning, printers, flash map, tamper check flash hash, signed SD updates | Every Krux feature works or is listed here as not applicable | 🚧 |
| **5. Security and upstream** | No Python console, reproducible build, CI, secure boot study, documentation, more ESP32-P4 boards | Changes are proposed to selfcustody/krux | 🚧 |

Phases 0 to 3 are written and pass on a [PC build of the firmware](firmware/esp32p4/README.md#test-without-a-board), which runs the same Python code and native modules on fake hardware: menus, settings, reboot, crypto vectors, a PSBT signed from SD with the same signature as an independent implementation, and, with simulated camera images, a mnemonic and an animated PSBT read from QR codes.

### Confirmed on the board

Tried by hand on one board, with chip v1.3:

- [x] Krux starts, and the display, the touch screen and the buttons work
- [x] The camera shows its image and reads QR codes
- [x] A transaction is read by QR code, shown and signed
- [x] A wallet reads the signed QR code and accepts the signature
- [x] A transaction is loaded from the SD card, signed, saved back and broadcast
- [x] The board runs on battery, powers off from the menu, with and without the USB cable, and starts again with the PWR button, with no mnemonic loaded
- [x] The battery icon is green only with the USB cable connected
- [x] A mnemonic stored on the flash is loaded again after a reboot
- [x] Settings survive a reboot
- [x] The flash map shows the bootloader, the firmware and the user data in their places
- [x] A mnemonic is read from a QR code
- [x] A tamper check code is set, and the flash is filled with camera entropy
- [x] A signed firmware update is installed from the SD card, and the tamper check code stays. One that is defective on purpose restarts, and the previous firmware comes back by itself
- [x] Tinyseed, OneKey KeyTag and Binary Grid mnemonics of 12 words are scanned from [pictures of the plates](firmware/esp32p4/README.md#backup-plates)
- [x] A compressed BBQr code is read and shown
- [x] The tamper check flash hash gives the same words after a restart
- [ ] The ESP32-C6 stays in reset, measured on its enable pin
- [x] The [crypto self test](firmware/esp32p4/README.md#test-the-cryptography-on-a-board) passes, 94 checks out of 94, with libsecp256k1 0.8.0: hashes, AES, BIP39, BIP32 and KEF vectors, and PSBTs that get the expected signatures
- [x] With libsecp256k1 0.8.0, testnet transactions that spend from Native Segwit and from Taproot are signed from the SD card and broadcast
- [ ] The camera works after the update to libsecp256k1 0.8.0
- [ ] The battery icon follows the battery level as it discharges

### Phase 4 so far

Written, and passing on the PC build with simulated images:

- [x] Tiny Seed, OneKey KeyTag and Binary Grid plates scanned with the camera
- [x] Flash map, tamper check flash hash, and filling the flash with camera entropy
- [x] Krux's own test suite (Tools > Device Tests)
- [x] Thermal and CNC printers, against imitations of them. Pins in use on the board are refused, among them the one that would turn the radio chip on
- [x] Compressed BBQr codes and KEF envelopes. MicroPython's `deflate` has other defaults than the K210 firmware, so builds before this could not open them
- [x] Firmware update from the SD card, with signature check. **Off unless you build with your own key**: this project publishes none, so that nobody has to trust its author. [How to use it](firmware/esp32p4/README.md#update-from-the-sd-card)

Still to do:

- [ ] Plates made of metal, whose glare and shadows a picture does not have
- [ ] Plates of 24 words, scanned on a board. They pass on the PC build, and those of 12 words were read on both boards
- [ ] Multisig, on a board. Every transaction broadcast so far was signed with a single key
- [ ] Printers with real hardware. **Not tested on real hardware**: the author of this port has none, so someone who does has to confirm them

### Phase 5 so far

- [x] No Python console. If Krux stops with an error, it shows where, wipes the memory and restarts
- [x] Confirmed on the board: a plain restart keeps the external RAM, and after an error none of 16384 marks was left in it
- [x] The last image of the camera, which may show a seed, is wiped before a restart too
- [x] Confirmed on the board: a plain restart keeps the images of the camera, and nothing of them is left after Krux restarts, with the camera on or off
- [ ] Hold the ESP32-C6 in reset already from the bootloader, to shorten the moment at power-up when it runs
- [ ] Secure boot study, reproducible build, CI

Known issue: with Krux's default touch threshold (22), the screen of this board registers touches by itself. Setting it to 70 stopped them.

## Known differences from the K210

- **Memory:** the Python heap does not fit in the ESP32-P4's internal RAM, so secrets live in the PSRAM stacked inside the chip package.
- **Firmware update from SD:** off by default, and only takes updates signed with the key of whoever built the firmware. There is no official key.
- **Chip revisions:** v1.x and v3.x silicon need different firmware images.

## Credits

- [Krux](https://github.com/selfcustody/krux) and its contributors
- [Kern](https://github.com/odudex/Kern) by odudex (MIT), source of the board drivers adapted here
- [OpenMV](https://github.com/openmv/openmv) (MIT), whose image functions this port imitates, as MaixPy does
- [SeedSigner MicroPython builder](https://github.com/kdmukai/seedsigner-micropython-builder), whose public notes on this chip guided several decisions
