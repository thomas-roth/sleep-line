# SleepLine firmware, Step 4 bring-up and test guide

Bring-up firmware for the Seeed Studio XIAO MG24 Sense using its built-in LSM6DS3TR-C IMU, before the external mask IMU (Adafruit 4503) and chest device carrier PCB arrive.

- **Sketch.** [`sleep-line_test.ino`](sleep-line_test.ino)
- **External IMU stub.** `#define ENABLE_EXTERNAL_IMU 0` (reserved for Step 8 on `Wire`, pins `D4` and `D5`)

## Tests at a glance

1. **Blink and Serial.** Power the XIAO and open Serial Monitor at `115200 baud`. The LED blinks `500 ms` on and off, the startup banner prints, and TSV lines stream at `10 Hz`.
2. **IMU sanity.** Hold the board flat, then tilt ±90° (or use Serial Plotter with `SERIAL_PLOTTER_MODE 1`). Check for `WHO_AM_I=0x6A`, `Z_g ≈ +1 g` flat, and clean `Pitch_deg`, `Roll_deg`, and `Posture` changes.
3. **BLE feedback.** In nRF Connect, connect to `SleepLine-Step4` and enable Notify on `0715343e-5825-4d30-bb94-2b73ab06af49`. The LED switches to a `100 ms` pulse every `1.5 s`, and UTF-8 posture messages update on tilt.

## Prerequisites and flashing (Arduino IDE 2)

1. In Boards Manager, install Silicon Labs core `5.0.0`.
2. In Library Manager, install:
   - Seeed Arduino LSM6DS3 (`2.0.7` or newer)
   - ArduinoBLE (`2.1.0` or newer)
3. Under Tools > Board, select `Seeed Studio XIAO MG24 (Sense)`.
4. Under Tools > Port, select the XIAO USB serial port (for example `/dev/ttyACM0` on Linux or `COMx` on Windows).
5. Under Tools > Protocol Stack, select `BLE (Arduino)`. Without this setting, compilation or BLE init fails.
6. Open [`sleep-line_test.ino`](sleep-line_test.ino) and click Upload.

## Step-by-step tests

### Test 1. Blink and USB serial

1. After uploading, leave the XIAO plugged in via USB and watch the built-in LED (`LED_BUILTIN`, active-low, so `LOW` turns it on).
   - While advertising, the LED blinks at `1 Hz` (`500 ms` on, `500 ms` off).
   - A rapid `5 Hz` flash (`100 ms` on, `100 ms` off) means IMU or BLE init failed. Open Serial Monitor to read the error.
2. Open Tools > Serial Monitor and set the baud rate to `115200`. If you open it after the `1.5 s` startup wait, press the Reset button once.
3. Confirm the startup banner appears:
   ```text
   === SleepLine Step 4 Firmware ===
   Built-in IMU OK (WHO_AM_I=0x6A)
   BLE advertising as "SleepLine-Step4" (addr XX:XX:XX:XX:XX:XX)
   Service UUID: 0715343c-5825-4d30-bb94-2b73ab06af49
   Accel UUID:   0715343d-5825-4d30-bb94-2b73ab06af49
   Status UUID:  0715343e-5825-4d30-bb94-2b73ab06af49
   ```
4. Confirm tab-separated sample lines stream at `10 Hz` (every `100 ms`):
   ```text
   X_g:0.012	Y_g:-0.018	Z_g:1.002	Pitch_deg:-0.7	Roll_deg:-1.0	Gx_dps:0.1	Gy_dps:-0.2	Gz_dps:0.0	Posture:Supine
   ```

### Test 2. Built-in IMU readings

1. Confirm Serial Monitor printed `Built-in IMU OK (WHO_AM_I=0x6A)`. That confirms the built-in LSM6DS3TR-C answered on internal `Wire1`.
2. Lay the XIAO flat on a desk with components facing up and wait a second. Expect `|Z_g| ≈ 1.00 g` (typically `+1.00 g`; small uncalibrated offsets like `+1.05 g` are normal), `X_g ≈ 0.00 g`, `Y_g ≈ 0.00 g`, steady gyro readings (`Gx/Gy/Gz_dps`, typically within a few `deg/s` of `0` before bias calibration), and `Posture:Supine`.
3. Slowly rotate the board ~90° onto each edge and upside down. Confirm `Pitch_deg`, `Roll_deg`, and `Posture` transition cleanly across:
   - `Supine`, flat with components up (`Z_g ≥ +0.80 g`, within ~37° of flat)
   - `Prone`, flat and upside down (`Z_g ≤ -0.80 g`, within ~37° of upside down)
   - `Right`, tilted onto right edge (`Y_g ≥ +0.80 g`, within ~37° of edge)
   - `Left`, tilted onto left edge (`Y_g ≤ -0.80 g`, within ~37° of edge)
   - `Upright`, standing vertically (`|X_g| ≥ 0.80 g`, within ~37° of vertical)
   - Halfway angles (~37°–53° between any two cardinal faces, where no axis reaches `0.80 g`) report `Tilted`.
4. Optional Serial Plotter check:
   1. Close Serial Monitor.
   2. Change `#define SERIAL_PLOTTER_MODE 0` to `#define SERIAL_PLOTTER_MODE 1` in `sleep-line_test.ino` and re-upload.
   3. Open Tools > Serial Plotter at `115200 baud`. It plots TSV lines containing `X_g`, `Y_g`, `Z_g`, `Pitch_deg`, and `Roll_deg` (banner, gyro, and posture text are suppressed).
   4. Tilt the board through ±90° and verify smooth curves crossing `±1 g` and `±90°`.
   5. Set `SERIAL_PLOTTER_MODE` back to `0` and re-upload when you want full Serial Monitor logs back.

### Test 3. LED and BLE feedback

#### nRF Connect for Mobile (Android or iOS)

1. Open nRF Connect and tap Scan. Look for `SleepLine-Step4`.
2. Tap Connect.
   - The XIAO LED switches from the `500 ms` blink to a `100 ms` pulse every `1.5 s`.
   - If Serial Monitor is open with `SERIAL_PLOTTER_MODE 0`, it logs `BLE connected: <address>`.
3. Expand service `0715343c-5825-4d30-bb94-2b73ab06af49`.
4. Find characteristic `0715343e-5825-4d30-bb94-2b73ab06af49` and tap Notify (three down-arrows icon).
5. Confirm UTF-8 status messages arrive every `500 ms` (`2 Hz`) and immediately on each posture change, for example:
   ```text
   Supine P:+2.1 R:-1.4 g:(0.02,-0.02,1.00)
   ```
   > **MTU note.** With the default 23-byte ATT MTU, notifications truncate to 20 bytes (cutting off `g:(...)`, e.g. `Supine P:+2.1 R:-1.4`). Tap **Read** (single down arrow) or request a larger MTU in nRF Connect (`⋮` > **Request MTU**) to see the full string.
6. Tilt the XIAO through `Supine`, `Left`, `Right`, `Prone`, and `Upright`. Confirm the posture text, pitch/roll, and `g` tuple update live on the phone.
7. Disconnect in nRF Connect. The LED returns to the `500 ms` on/off advertising blink, and Serial logs `BLE disconnected; advertising resumed.`.
