# SleepLine firmware

Arduino sketches for the Seeed Studio XIAO MG24 Sense inside the SleepLine chest device.

- [`sleep-line_test/`](sleep-line_test/): Bring-up and test sketch for the built-in IMU, Serial output, LED heartbeat, and BLE (see [`sleep-line_test/README.md`](sleep-line_test/README.md) for flashing and test instructions).
- The full dual-IMU firmware (adding the external Adafruit 4503 mask IMU on `Wire`, pins `D4`/`D5`) will live in its own sketch folder here once the hardware is assembled.
