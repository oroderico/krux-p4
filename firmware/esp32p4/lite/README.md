# Krux Lite

The poor man's Krux: only the essential features, on a small and cheap board.

> **Unofficial. A proof of concept, not recommended for use.** Testnet coins
> and throwaway seeds only: do not load a seed that holds real bitcoin, now or later. For a
> working device, use the [official Krux project](https://github.com/selfcustody/krux).
>
> **Use at your own risk.** This is an experiment, not a product. It has not been
> independently audited (there is a self-review, done with the help of AI and tested on the
> board, in [SECURITY-AUDIT.md](SECURITY-AUDIT.md)), it comes with no warranty, and its authors
> are not responsible for lost funds.
>
> It is not a release of the Krux project, nor affiliated with it or endorsed by it. Please
> report problems with it here, not to them.

## Why

It began as a dare: does Krux fit on a 2 inch board that costs little, and how much can be
taken out before it is no longer useful? What is left is one path, from a seed to a signed
transaction, and nothing to remember it by: turned off, it is as empty as before.

- **Little to buy.** One board that already has the screen, the touch and the camera.
- **Little to learn.** Load a seed, check an address, review, sign, turn off.
- **Nothing to keep.** No seed is ever written, so there is none to find in the flash.

It is meant for trying things out and for learning. To keep real money, use a device that
[Krux](https://github.com/selfcustody/krux) supports.

## Why not to use it

- Nobody but its author has reviewed it, and it has run on a single board.
- The Wi-Fi and Bluetooth radio is inside the ESP32-S3. The firmware has no driver for it,
  but nothing in the hardware holds it off.
- The images are not signed, and secure boot and flash encryption are not on: whoever has
  the board in hand for a minute can put another firmware in it, and nothing would tell.
- There is no secure element, and no tamper check.

A self-review of these and other points, with the attacks that were tried and the risks that
remain, is in [SECURITY-AUDIT.md](SECURITY-AUDIT.md). It was done with the help of AI and
partly on the physical board, and has not been reviewed by an independent person, so it does
not replace an external audit.

## What it has

A board asks for it with `"lite": True` in the `krux` part of its `board.py`, and by using
`manifest_lite.py`.

| Board | Hardware |
|---|---|
| `wave_s3_2` | Waveshare ESP32-S3-Touch-LCD-2 (ESP32-S3R8, 2" 240x320, touch, OV5640) |

It is amnesic: the seed is never stored, encrypted or not. Only the settings are kept in
the flash.

- **Has:** seed loaded from a QR code or typed, as words or word numbers, new seed from
  coin flips, D6 rolls or chosen words, passphrase, testnet (the default) and mainnet,
  Native Segwit and Taproot single-sig, extended public key, address check, PSBT signing over QR codes with
  all the warnings of Krux, backup as words, word numbers, SeedQR, Compact SeedQR or
  encrypted QR code, themes, brightness, screensaver and automatic shutdown.
- **Leaves out:** SD card, printers, metal plates and other seed formats, plaintext QR
  backup (it can still be loaded), encrypted seeds stored on the device, multisig and
  miniscript (whose transactions it refuses), wallet descriptors, BIP85, Mnemonic XOR,
  message signing, tools, tamper check, new seeds from the camera, D20 and the other
  languages.

The files here take the place of Krux's own ones of the same name, except for the two of
`new_mnemonic/` and `encrypted_backup.py`, which only Krux Lite has. The menus are filtered
by `kboard.is_lite`.

The About page shows the commit of the build, with a `+` when it had changes that were not
committed.

## The encrypted QR code

It is the only backup here that a photo does not give away, and only as good as its key:
whoever has the code can try keys without limit, away from the device. So Krux Lite is
stricter than Krux about what it calls a strong key, and asks for 6 random words. It warns,
but does not refuse a weak one.

After showing the code, it offers to read the copy that was made of it, with the key typed
again, and says whether it opens the same seed. Keep the words somewhere else too: without
the key, the code is lost.

## New seeds that can be checked by hand

The coins and the D6 follow the rules of [Origo](https://github.com/oroderico/origo): each
word comes straight from what was flipped or rolled, with no hash in between, and is shown
before going on. The same flips and rolls give the same seed on both.

The length is not asked first. After the word 11, it asks whether to calculate the word 12
or to go on to 24, and who goes on by mistake can still finish with 12.

Seeds from chosen words end the same way: 7 flips make the word 12, or 3 flips the word 24.
The device picks nothing by itself.

| Method | One word | 12 words | 24 words |
|---|---|---|---|
| Coin flips | 11 flips: heads 1, tails 0 | 128 flips | 256 flips |
| D6 | 6 rolls from 1 to 4; **5 and 6 are rolled again** | 66 rolls + 7 flips | 138 rolls + 3 flips |

The flips of the last word can be compared with the paper, but not the word itself, because
part of it is the BIP39 checksum. The [worksheet of
Origo](https://github.com/oroderico/origo/blob/main/docs/worksheet.pdf) has the table of all
the words.

- **The D6 is not the one of Krux.** Krux takes the SHA256 of the rolls, so the same rolls
  give another seed there.
- **Word numbers are decimal and count from 1 to 2048**, as in Krux and Origo. SeedQR counts
  from 0 to 2047: mixing the two gives other words.

## Memory: the hard part

The ESP32-S3 has only 512 KB of memory inside. **That is not enough for Krux: the board
must have PSRAM.** This one has 8 MB of it, outside the processor core and slower. An
ESP32-S3 board without PSRAM cannot run this firmware, which stops at start without it.

| Where | What | Size |
|---|---|---|
| Internal | ring that receives the camera image | 30 KB |
| Internal | stripe that goes to the display | 25 KB |
| PSRAM | three camera frames of 480x640 | 1.8 MB |
| PSRAM | the memory of Python, where the transactions are | grows as needed |

Two things that went wrong because of it, for whoever ports this to another board:

- **The camera cannot write straight to the PSRAM.** It does not wait, and bytes got lost
  whenever the display or the QR decoder used the PSRAM: 25 of 25 frames were damaged.
  Through the ring in the internal memory, none of 75 was.
- **`CONFIG_SPIRAM_USE_MALLOC` is needed.** With `CONFIG_SPIRAM_USE_CAPS_ALLOC`, Python was
  left with about 200 KB.

How large a transaction can be, with Native Segwit inputs that carry their previous
transactions:

| Inputs | Size of the PSBT | On the board | On the PC build |
|---|---|---|---|
| 1 | under 1 KB | signed, signature checked | signed, signature checked |
| 100 | 36 KB | signed, signatures not checked | 100 valid signatures. Enough with 2 MB for Python, not with 1 MB |
| 250 | 90 KB | not tried | signed, with 4 MB for Python |

The PC build is a 64 bit program, so its figures are only a guide. **Not measured on the
board:** how much memory is left at the worst moment, and how long signing takes. The
watchdog restarts the device after 30 seconds without an answer, so time may be the limit
before memory is.

## State on `wave_s3_2`

Screen, touch, turning off and reading a QR code with the camera work on the board, and
the crypto self test passes there (`./build.sh --selftest wave_s3_2`). A single-sig Native
Segwit test transaction was signed on it over QR codes, with the same signature as embit
makes on a PC, and a transaction with testnet coins that it signed was broadcast. One
with 100 inputs, read from an animated QR code, was signed too.

The new seeds and the word numbers are tested too. The PC build, which runs the same Python
code, makes seeds of 12 and 24 words from coins, from a D6 and from chosen words, all the
same as the verifier of Origo, and loads and shows word numbers (`BOARD=wave_s3_2
host/test.sh`). On the board, seeds of 12 words from a D6 and from chosen words came out the
same as well. The battery has not been tried.

The font is Terminus Bold 10x20 (OFL), written by `boards/wave_s3_2/make_font.py`: the
8x16 of the other boards with a screen of this size is too small to read at 2 inches.

Turning off is deep sleep, after the memory is wiped. BOOT wakes the board up.

Building needs the Xtensa compiler of ESP-IDF (`install.sh esp32s3`).

## Credits

**All credit for Krux goes to its creators and contributors:**
[Krux](https://github.com/selfcustody/krux) is nearly all of it. The wiring and the way to
turn off come from the schematic of Waveshare and from
[Blockstream Jade](https://github.com/Blockstream/Jade) (MIT), and part of the camera
settings from the OpenMV driver in MaixPy (MIT). The rules of the new seeds come from
[Origo](https://github.com/oroderico/origo).
