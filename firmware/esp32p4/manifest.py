# What gets frozen into the firmware: Krux, embit, the MaixPy shims and the
# board files. Manifests run as Python, so the file list is computed here.
import os

options.defaults(selftest=False, lite=False)

# MicroPython changes to the folder of the manifest while it runs
KRUX_ROOT = os.path.abspath("../..")

module("_boot.py", base_path=KRUX_ROOT + "/firmware/esp32p4/shims")
for shim in (
    "Maix.py",
    "fpioa_manager.py",
    "crash.py",
    "k210_deflate.py",
    "machine.py",
    "ov5640.py",
    "sensor.py",
):
    module(shim, base_path=KRUX_ROOT + "/firmware/esp32p4/shims")

if not options.lite:
    # Updates from the SD card, and the camera of the ESP32-P4 boards
    for shim in ("ota_update.py", "ov5647.py"):
        module(shim, base_path=KRUX_ROOT + "/firmware/esp32p4/shims")
    module("signer.py", base_path=KRUX_ROOT + "/firmware/esp32p4")
include("$(BOARD_DIR)/manifest.py")

# Same parts of embit that the K210 build removes (see the Dockerfile)
EMBIT_EXCLUDED = (
    "embit/liquid/",
    "embit/psbtview.py",
    "embit/slip39.py",
    "embit/wordlists/slip39.py",
    "embit/util/prebuilt/",
    "embit/util/ctypes_secp256k1.py",
    "embit/util/py_ripemd160.py",
)


# What Krux Lite leaves out. Its menus do not lead there (see kboard.unless_lite). The
# files of lite/ take the place of the first two.
LITE_EXCLUDED = (
    "krux/translations/",
    "krux/encryption.py",
    "krux/firmware.py",
    "krux/printers/",
    "krux/rotary.py",
    "krux/pages/datum_tool.py",
    "krux/pages/device_tests.py",
    "krux/pages/file_manager.py",
    "krux/pages/file_operations.py",
    "krux/pages/fill_flash.py",
    "krux/pages/flash_tools.py",
    "krux/pages/home_pages/bip85.py",
    "krux/pages/home_pages/miniscript_indenter.py",
    "krux/pages/home_pages/mnemonic_xor.py",
    "krux/pages/home_pages/sign_message_ui.py",
    "krux/pages/home_pages/wallet_descriptor.py",
    "krux/pages/new_mnemonic/dice_rolls.py",
    "krux/pages/print_page.py",
    "krux/pages/stack_1248.py",
    "krux/pages/tc_code_verification.py",
    "krux/pages/tiny_seed.py",
    "krux/pages/tools.py",
    # Its board has another touch controller, the CST816
    "krux/touchscreens/ft6x36.py",
    "krux/touchscreens/gt911",
    "embit/bip85.py",
)


def freeze_tree(base, package_name, excluded=()):
    for folder, dirs, files in os.walk(os.path.join(KRUX_ROOT, base, package_name)):
        dirs.sort()
        for name in sorted(files):
            path = os.path.relpath(
                os.path.join(folder, name), os.path.join(KRUX_ROOT, base)
            )
            if name.endswith(".py") and not path.startswith(excluded):
                module(path, base_path=KRUX_ROOT + "/" + base)


lite_excluded = LITE_EXCLUDED if options.lite else ()
freeze_tree("vendor/embit/src", "embit", EMBIT_EXCLUDED + lite_excluded)
freeze_tree("src", "krux", lite_excluded)
if options.lite:
    freeze_tree("firmware/esp32p4/lite", "krux")
    # Written by build_stamp of frozen_stamp.sh
    module("lite_build.py", base_path=KRUX_ROOT + "/firmware/esp32p4/build/lite")
if options.selftest:
    for name in ("boot.py", "selftest.py"):
        module(name, base_path=KRUX_ROOT + "/firmware/esp32p4/selftest")
    module(
        "selftest_vectors.py", base_path=KRUX_ROOT + "/firmware/esp32p4/build/selftest"
    )
else:
    module("boot.py", base_path=KRUX_ROOT + "/src")
