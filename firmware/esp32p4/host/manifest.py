# The same files as the ESP32-P4 firmware, plus the fake hardware
include("../manifest.py")
for name in ("_system.py", "esp32.py", "host_main.py", "umachine.py"):
    module(name, base_path="py")
