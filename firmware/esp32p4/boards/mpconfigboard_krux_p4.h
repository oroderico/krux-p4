// MicroPython configuration shared by every Krux board with an ESP32-P4 or ESP32-S3.
#pragma once

#ifndef MICROPY_HW_MCU_NAME
#define MICROPY_HW_MCU_NAME                 "ESP32-P4"
#endif

// Airgapped device: nothing that can talk to a network is compiled in.
// SSL, WebSocket and WebREPL follow MICROPY_PY_NETWORK.
#define MICROPY_PY_NETWORK                  (0)
#define MICROPY_PY_NETWORK_WLAN             (0)
#define MICROPY_PY_NETWORK_LAN              (0)
#define MICROPY_PY_NETWORK_PPP_LWIP         (0)
#define MICROPY_PY_SOCKET                   (0)
#define MICROPY_PY_BLUETOOTH                (0)
#define MICROPY_PY_ESPNOW                   (0)

// Krux ships its own hashlib and ucryptolib
#define MICROPY_PY_HASHLIB                  (0)
#define MICROPY_PY_CRYPTOLIB                (0)

// KEF and BBQr compress as well as decompress
#define MICROPY_PY_DEFLATE_COMPRESS         (1)

// No Python console, and no way to run code that is not in the firmware: there is
// no compiler. Only the bare image to bring boards up has them, see build.sh.
#ifndef KRUX_CONSOLE
#define MICROPY_ENABLE_COMPILER             (0)
#define MICROPY_HELPER_REPL                 (0)
#endif

// Messages go to UART0 and the USB Serial/JTAG peripheral.
// The USB OTG (TinyUSB) device stack is not built.
#define MICROPY_HW_ENABLE_USBDEV            (0)
#define MICROPY_HW_ENABLE_UART_REPL         (1)
#define MICROPY_HW_ESP_USB_SERIAL_JTAG      (1)
#ifndef USB_SERIAL_JTAG_PACKET_SZ_BYTES
#define USB_SERIAL_JTAG_PACKET_SZ_BYTES     (64)
#endif

// SD slot, powered by the on-chip LDO channel 4
#ifndef MICROPY_PY_MACHINE_SDCARD
#define MICROPY_PY_MACHINE_SDCARD           (1)
#define MICROPY_HW_SDMMC_LDO_CHAN_ID        (4)
#endif

#define MICROPY_PY_MACHINE_I2S              (0)

// secp256k1 and nested Krux pages need more than MicroPython's 16 KB
#define MICROPY_TASK_STACK_SIZE             (64 * 1024)

// Holds the Wi-Fi co-processor in reset before anything else runs
#define MICROPY_BOARD_STARTUP               krux_p4_startup
void krux_p4_startup(void);
