# Krux Lite — security audit

> **How this was done.** This audit was done by the author of this port, with the help of an
> AI assistant that drove the tools and wrote the test harnesses and verifiers. Part of it
> was run against the **physical board**, not only an emulator. **It has not been reviewed by
> an independent person,** it does not replace a professional external audit, and it carries
> the shared-assumption risk any single-author review has: the verifiers and the judgement
> about Krux came from the same process, so a misread specification could be wrong in both and
> still appear to "match". Treat it as a structured, reproducible self-review, not as a seal of
> approval.
>
> **What was audited.** Branch `lite-s3`, the `wave_s3_2` board, at commit `4c5dee92` plus
> the then-uncommitted change that re-adds the encrypted-QR seed backup (the commit that
> introduces this file). Date: 2026-12-30.
>
> **What was NOT covered.** Side-channel analysis (timing, power, EM); fault injection /
> glitching; the ESP32-S3 ROM, Espressif's libraries and MicroPython itself (used as given);
> the embit and libsecp256k1 sources beyond checking that their *outputs* are correct; and a
> coverage-guided or on-target (32-bit Xtensa) memory-safety fuzzing campaign.

## Verdict

- **No defect was found in the code paths that matter for a signer:** key derivation,
  signing, the transaction checks, the encrypted-QR format, and the C code that parses what
  the camera sees. These were tested against independent re-implementations and held up.
- **The serious risks are inherent to the hardware and to the absence of Secure Boot and
  Flash Encryption,** which are turned on only by burning one-way eFuses. They are not code
  bugs and cannot be closed in software. They match what the README already warns about.
- **Conclusion:** consistent with the project's own notice — a proof of concept, **not for
  real funds** on a device without Secure Boot. Testnet and throwaway seeds only.

Every test below is reproducible from the scripts in [`audit/`](audit/).

## Method and tools

The firmware builds **byte-for-byte identically** on two separate builds (same `sha256`),
so a published binary can be reproduced from source.

Correctness was checked by **differential testing**: the same inputs were run through Krux
Lite (its real Python, in the PC build that freezes the same modules as the board) and
through an independent verifier written from the specifications, and the outputs were
required to match. The verifiers avoid Krux's own libraries: ECDSA/Schnorr are
re-implemented from scratch over secp256k1, PSBT sighashes are re-derived from BIP143 and
BIP341, and KEF is opened with a stock AES library (`pycryptodome`), not with `kef.py`.

Memory safety of the C code was checked with AddressSanitizer and UndefinedBehaviorSanitizer.

## Findings — software correctness (all passed)

| Area | How it was tested | Result |
|---|---|---|
| **ECDSA & Schnorr signatures** | ~2,000 of each, random keys/messages, compared byte-for-byte with an independent RFC 6979 / BIP 340 implementation | Identical every time. Because both schemes are deterministic, any repeated or biased nonce, or any wrong signature, would appear as a mismatch. None did. |
| **New seeds (coins / D6)** | ~9,000 seeds of 12 and 24 words; entropy mapping re-derived and compared with the Origo rule; bit balance measured | Every seed matched; 50.00% of bits set (no first-order bias). |
| **Encrypted QR (KEF)** | Round-trip on Lite, then re-opened by an external AES implementation; ~10,000 copies with a flipped bit or the wrong key | The round-trip and cross-tool decrypt always agreed; **no** tampered or wrong-key copy ever decrypted to the right secret. |
| **Malicious transactions** | 38 hand-built hostile PSBTs (fake change, lied input amount, dangerous sighash, disguised multisig, OP_RETURN, path/network mismatch, 60-output hiding, …) plus ~540,000 randomly damaged copies | **Nothing was ever signed that did not match what the screen showed.** Every signed output's address and amount were re-derived independently and matched the review screen; non-standard sighashes and non-single-sig policies were refused. |
| **Camera-facing C parsers** | QR (quirc + generator), UR/BBQr fountain decoder, and CBOR readers, under ASan/UBSan, millions of structured-but-hostile inputs | **Zero** memory errors, zero crashes, no over-long payloads. A few animated codes in every hundred thousand, with damaged parts among the good ones, were joined into a message that differs from the original. The one looked into had a changed letter in its header, which made it a message of unknown type. |
| **Reproducible build** | Two clean builds | Byte-identical. |

## Findings — hardware and platform

Confirmed on the physical board (serial `30:ED:A0:2A:21:54`, ESP32-S3 rev v0.2, 8 MB PSRAM,
16 MB flash).

| Finding | Severity | Status | Remaining risk |
|---|---|---|---|
| **Anyone with the USB cable reaches the ROM bootloader** (no button, no privilege needed) and can read the whole flash and write **unsigned** firmware. Secure Boot is off. | High | Confirmed empirically (`esptool` connected and read the chip) | Full physical/supply-chain compromise: a tampered firmware cannot be told from a genuine one by the device. |
| **The USB-Serial-JTAG debug port is enabled.** A debugger over the cable attaches, halts the CPU and reads memory. | High | Access confirmed empirically: `openocd` attached, halted the CPU and dumped 8 MB. The board was in download (boot) mode, not running Krux, and the dump held data mapped from flash, not the PSRAM heap. | A seed loaded in RAM should be treated as readable by anyone who has the powered device and a cable. Being "air-gapped" does **not** protect against the cable itself. |
| **Seed extraction from live RAM** | High | **Inferred, not demonstrated.** The debug port is open and the mnemonic lives in RAM while loaded, so extraction is expected to work; the RAM of a running Krux was not read, and no seed was loaded or carved out. | Same as above. |
| **The Wi-Fi/Bluetooth radio exists in the silicon**, with no driver in the firmware. | Low | Confirmed (chip features report WiFi/BLE) | On the ESP32-S3 the radio cannot be held in reset by an external pin as the P4 boards hold their ESP32-C6, so the guarantee is "no driver is compiled in", not "the radio is physically disabled". |
| **No secure element, no tamper detection.** | Medium | By design | Keys live in general-purpose RAM; physical attacks (glitching, probing) were not in scope and are not defended. |

### Positive hardware findings

| Finding | How it was checked | Result |
|---|---|---|
| **Amnesia** — no seed is written to flash | The data partition of this **already heavily-used** board (seeds loaded and testnet transactions signed over the preceding days) was read out and searched | It contains **only** `settings.json` (theme, version) and a disclaimer flag. No mnemonic, no 12/24-word string, no `xprv`/`xpub`/`tprv`, no KEF envelope, no derivation path. Confirmed empirically. |
| **On-target crypto** | The firmware's crypto self-test (`build.sh --selftest`) runs known BIP39/BIP32/AES/KEF/PSBT vectors through the real C code on the chip | Passed on the board (94/94) on 2026-12-26, with an **earlier build** than the one audited here: evidence that the C crypto is correct on the 32-bit Xtensa target, not only on the 64-bit PC build. The audited code passed its self-test (89/89) on the PC build only; it has not been repeated on the board. |
| **Serial output** | Code review of every `print` and of the crash handler | Normal operation prints only hardware-init strings; on an error the handler prints the error *type* and location but **not** its message, specifically to avoid leaking user data. |

## Limitations (read these before trusting the verdict)

1. **Shared-assumption risk.** The verifiers and the judgement about Krux came from the same
   AI-assisted process, so a misread BIP would be wrong in both and would still "match". An
   independent person is needed to close this.
2. **The PSBT verifier was tuned until it reported zero mismatches.** The 14 initial
   "mismatches" were artefacts of the verifier (echoed input fields, public-key parity, the
   deliberate duplicate-input case), not of Krux — but tuning an oracle until it passes is a
   risk, and those cases deserve a second pair of eyes.
3. **Memory-safety fuzzing ran on the 64-bit PC, not on the 32-bit target,** and used
   hand-written generators, not coverage-guided fuzzing. A bug that only manifests at 32-bit
   (e.g. `size_t` truncation) or on a rarely-reached path could have been missed. The
   on-target crypto self-test (of an earlier build) and the fixed-size, explicitly-capped
   parser buffers reduce, but do not eliminate, this gap. (A 32-bit sanitizer build was
   attempted and blocked by a missing `gcc-multilib`.)
4. **Live seed extraction was not demonstrated** (see the table). It is an inference from the
   open debug port: the port was exercised with the board in download mode, and the RAM of a
   running Krux was never read.
5. **The serial-leak finding rests on code review,** not on a live capture with a seed
   loaded (the serial port and the flashing tool contend for the same device, and the one
   boot capture attempted was taken while the board was in download mode and so was empty).

## Changed after the audit

On 2026-12-31, after the tests above, some pages of Krux Lite were changed. Nothing in key
derivation, signing or the encryption itself was touched:

- The strength shown for the key of an encrypted QR code. Krux's own rule counts the kinds of
  characters and called `Password1!` strong. Krux Lite now goes by length and number of
  words. It still only warns.
- After an encrypted QR code is shown, it offers to read the copy back and compares the seed.
- SeedQR and Compact SeedQR warn that they are not encrypted.
- Testnet is the default network.
- A question no longer covers part of the list of word numbers when a seed is loaded. The
  About page shows the build and leads to this repository.
- Code that Krux Lite never ran is no longer in its firmware: the update from an SD card, the
  camera and touch drivers of other boards, and BIP85.

Run again on the changed code, on the PC: the 38 malicious transactions (15 signed, none
wrong), 1,200 signatures of each kind and about 5,400 new seeds (no mismatch), about 6,100
tampered encrypted codes (none gave the right secret), the walkthroughs of Krux Lite and the
test suite of Krux. After the unused code was taken out: the 38 transactions, 800 signatures
of each kind, about 3,000 new seeds and the walkthroughs, with the same results; 15 seconds of
the C fuzzing, without a crash; and 288,000 sets of strange parts of animated QR codes, the
slowest taking 2.4 ms. **Not run again:** the randomly damaged transactions and everything on
the board.

## Residual risk and recommendations

The code is sound; the exposure is the platform. For a device meant to hold value, the two
High findings must be closed, and both require **burning one-way eFuses** (irreversible):

- **Secure Boot v2** — so the device refuses firmware it cannot verify.
- **Flash Encryption** — so the flash cannot be read off the chip in the clear.
- **`DIS_USB_JTAG`** — so the debug port can no longer halt the CPU and read RAM over the
  cable.

None of these was burned, at the owner's choice, and none can be substituted in software:
a runtime "disable JTAG" without the eFuse does not survive a reset an attacker controls.
Until they are burned, **this build should be used only with testnet coins or throwaway
seeds**, exactly as the README states.

## Reproducing this audit

From `firmware/esp32p4`, after `host/build.sh wave_s3_2`:

```bash
lite/audit/psbts.sh            # the 38 malicious transactions
lite/audit/psbts.sh 45 6       # ~45 s of randomly damaged copies, 6 processes
lite/audit/crypto.sh 14 5      # signatures, new seeds, encrypted codes
lite/audit/fuzz.sh 25          # QR / UR / CBOR parsers under ASan + UBSan
                               # and the code that joins animated QR codes
BOARD=wave_s3_2 host/run.sh lite_encrypted   # encrypted-QR round trip
```

The board findings were produced with `esptool` (bootloader reach, flash read) and `openocd`
with `board/esp32s3-builtin.cfg` (JTAG attach, halt, memory read) over the USB cable. The
step-by-step commands for reading a seed out of a live device are deliberately **not**
reproduced here.
