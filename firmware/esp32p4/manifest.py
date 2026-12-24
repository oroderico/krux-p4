# What gets frozen into the firmware: Krux, embit, the MaixPy shims and the
# board files. Manifests run as Python, so the file list is computed here.
import os

options.defaults(selftest=False)

# MicroPython changes to the folder of the manifest while it runs
KRUX_ROOT = os.path.abspath("../..")

module("_boot.py", base_path=KRUX_ROOT + "/firmware/esp32p4/shims")
for shim in (
    "Maix.py",
    "fpioa_manager.py",
    "crash.py",
    "k210_deflate.py",
    "ota_update.py",
    "machine.py",
    "sensor.py",
):
    module(shim, base_path=KRUX_ROOT + "/firmware/esp32p4/shims")

module("signer.py", base_path=KRUX_ROOT + "/firmware/esp32p4")
module("board.py", base_path="$(BOARD_DIR)/py")
module("pmu.py", base_path="$(BOARD_DIR)/py")

# Same parts of embit that the K210 build removes (see the Dockerfile)
EMBIT_EXCLUDED = (
    "embit/liquid/",
    "embit/psbtview.py",
    "embit/slip39.py",
    "embit/wordlists/slip39.py",
    "embit/util/prebuilt/",
    "embit/util/ctypes_secp256k1.py",
    "embit/util/py_secp256k1.py",
    "embit/util/py_ripemd160.py",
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


freeze_tree("vendor/embit/src", "embit", EMBIT_EXCLUDED)
freeze_tree("src", "krux")
if options.selftest:
    for name in ("boot.py", "selftest.py"):
        module(name, base_path=KRUX_ROOT + "/firmware/esp32p4/selftest")
    module(
        "selftest_vectors.py", base_path=KRUX_ROOT + "/firmware/esp32p4/build/selftest"
    )
else:
    module("boot.py", base_path=KRUX_ROOT + "/src")
