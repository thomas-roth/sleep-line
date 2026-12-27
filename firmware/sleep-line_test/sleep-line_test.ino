/*
 * File: sleep-line_test.ino
 * Project: SleepLine (Ubiquitous Computing WS26/27, KIT)
 * Target: Seeed Studio XIAO MG24 Sense (Silicon Labs core 5.0.0)
 *
 * Step 4 bring-up firmware using the built-in LSM6DS3TR-C IMU:
 *   - Non-blocking active-low LED heartbeat (advertising / connected / error)
 *   - Built-in 6-axis IMU readout (accel g, gyro deg/s) via internal Wire1
 *   - Trunk pitch/roll estimation and coarse chest posture classification
 *   - USB Serial output at 115200 baud (Serial Plotter-compatible TSV)
 *   - BLE notifications compatible with both:
 *       1) The course "XIAO BLE" Android app (service 0715343c-..., 6-byte accel 0715343d-...)
 *       2) nRF Connect (human-readable UTF-8 status text on 0715343e-...)
 *
 * Arduino IDE 2 settings:
 *   - Board:          Seeed Studio XIAO MG24 (Sense)
 *   - Protocol Stack: BLE (Arduino)
 *   - Libraries:      Seeed Arduino LSM6DS3 (2.0.7+), ArduinoBLE (2.1.0+)
 *
 * Note on Seeed_Arduino_LSM6DS3:
 *   When ARDUINO_XIAO_MG24 is defined, LSM6DS3.cpp internally does
 *   `#define Wire Wire1` and binds to the built-in IMU on PB2/PB3 (0x6A),
 *   powered by PD5. External mask IMU support (Adafruit 4503 on D4/D5 `Wire`)
 *   is stubbed behind ENABLE_EXTERNAL_IMU until parts arrive.
 */

#include <Arduino.h>
#include <Wire.h>
#include <LSM6DS3.h>
#include <ArduinoBLE.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

// =============================================================================
// Configuration & tunable constants
// =============================================================================

#define ENABLE_EXTERNAL_IMU 0  // Set to 1 in Step 8 once Adafruit 4503 + PCB arrive.
#define SERIAL_PLOTTER_MODE 0  // 0: banner + BLE logs + TSV; 1: clean TSV only for Plotter.

constexpr char BLE_DEVICE_NAME[] = "SleepLine-Step4";

// Reuse the course XIAO BLE service & accel characteristic UUIDs so the
// course Android app works out of the box (its ScanFilter matches SERVICE_UUID
// only, not local name). Add a sibling UTF-8 characteristic for nRF Connect.
constexpr char SERVICE_UUID[]     = "0715343c-5825-4d30-bb94-2b73ab06af49";
constexpr char ACCEL_CHAR_UUID[]  = "0715343d-5825-4d30-bb94-2b73ab06af49";
constexpr char STATUS_CHAR_UUID[] = "0715343e-5825-4d30-bb94-2b73ab06af49";

constexpr size_t ACCEL_PACKET_SIZE = 6;   // 3 x int16 little-endian milli-g (X, Y, Z)
constexpr size_t STATUS_MAX_LEN    = 64;  // UTF-8 status/telemetry text buffer

// Non-blocking timing intervals (milliseconds)
constexpr unsigned long SAMPLE_INTERVAL_MS        = 100;   // 10 Hz IMU read + Serial print
constexpr unsigned long BLE_NOTIFY_INTERVAL_MS    = 100;   // 10 Hz binary accel notify (course app)
constexpr unsigned long STATUS_NOTIFY_INTERVAL_MS = 500;   // 2 Hz UTF-8 status notify (nRF Connect)
constexpr unsigned long ERROR_LOG_INTERVAL_MS     = 2000;  // Periodic Serial error message on init fail

// LED heartbeat timing (LED_BUILTIN is active-low on XIAO MG24)
constexpr uint8_t LED_ON  = LOW;
constexpr uint8_t LED_OFF = HIGH;
constexpr unsigned long BLINK_ADV_MS         = 500;   // Advertising: 1 Hz steady blink (500 on / 500 off)
constexpr unsigned long BLINK_CONN_MS        = 1500;  // Connected: brief pulse every 1.5 s
constexpr unsigned long BLINK_CONN_PULSE_MS  = 100;   // On-time for the connected heartbeat pulse
constexpr unsigned long BLINK_ERROR_MS       = 100;   // Init error: rapid 5 Hz flash

// Sensor settings (LSM6DS3TR-C)
constexpr uint8_t  BUILT_IN_IMU_ADDR = 0x6A;
constexpr uint16_t IMU_ACCEL_RANGE_G = 4;    // Supported: 2, 4, 8, 16
constexpr uint16_t IMU_ACCEL_ODR_HZ  = 52;   // Supported: 13, 26, 52, 104, ...
constexpr uint16_t IMU_ACCEL_BW_HZ   = 50;   // Supported: 50, 100, 200, 400
constexpr uint16_t IMU_GYRO_RANGE_DPS = 500; // Supported: 125, 245, 500, 1000, 2000
constexpr uint16_t IMU_GYRO_ODR_HZ   = 52;   // Supported: 13, 26, 52, 104, ...

// Coarse chest posture thresholds (g)
// 0.80 g (~36.9 deg from each axis) leaves a real ~16 deg "Tilted" band
// (36.9–53.1 deg) on every single-axis rotation. The earlier 0.70 / 0.55 values
// overlapped on single-axis sweeps and covered only ~0.4% of all orientations.
constexpr float UPRIGHT_AX_THRESHOLD_G    = 0.80f;
constexpr float AXIS_DOMINANT_THRESHOLD_G = 0.80f;

// Axis sign multipliers for matching the physical sternum enclosure mounting.
// Adjust (+/-1.0f) after verifying orientation on the real chest device.
constexpr float AXIS_SIGN_X = 1.0f;
constexpr float AXIS_SIGN_Y = 1.0f;
constexpr float AXIS_SIGN_Z = 1.0f;

// Future chest device carrier PCB pin map (from pcb/tools/gen_sch.py). Reserved,
// NOT configured while running on the bare XIAO MG24 Sense.
constexpr uint8_t PIN_CHG_EN    = D0;
constexpr uint8_t PIN_USB_SENSE = D1;
constexpr uint8_t PIN_VSENSE    = D2;
constexpr uint8_t PIN_LED_GPIO  = D3;
constexpr uint8_t PIN_EXT_SDA   = D4;
constexpr uint8_t PIN_EXT_SCL   = D5;
constexpr uint32_t EXT_I2C_HZ   = 100000UL;  // 100 kHz for Qwiic cable + Adafruit 4503 pull-ups

constexpr float RAD_TO_DEG_F = 57.2957795f;

// =============================================================================
// Coordinate-frame & posture classification notes
// =============================================================================
/*
 * Assumed sternum mounting frame (verify against physical enclosure!):
 *   - Bare XIAO flat on a desk, components facing up: gravity reads ~(0, 0, +1 g)
 *     -> classified as "Supine" (user lying on back, chest facing ceiling).
 *   - +X points along the torso axis (standing upright puts ~+/-1 g on X, so
 *     fabsf(ax) >= UPRIGHT_AX_THRESHOLD_G detects "Upright" regardless of whether
 *     the USB-C port faces up or down).
 *   - +Y points toward the left shoulder (lying on left side: ay ~= -1 g -> "Left",
 *     lying on right side: ay ~= +1 g -> "Right").
 *   - +Z points outward from the sternum (Supine: az ~= +1 g, Prone: az ~= -1 g).
 *
 * Flip AXIS_SIGN_X / AXIS_SIGN_Y / AXIS_SIGN_Z if your enclosure mounts the
 * XIAO rotated or upside down.
 *
 * Pitch/roll formulas (right-handed, degrees):
 *   pitch = atan2(-ax, sqrt(ay^2 + az^2))  (forward/backward trunk inclination)
 *   roll  = atan2(ay, az)                  (left/right roll around torso axis)
 */

enum class DeviceState : uint8_t {
  ERROR,
  ADVERTISING,
  CONNECTED
};

struct ImuSample {
  float ax;        // g
  float ay;        // g
  float az;        // g
  float gx;        // deg/s
  float gy;        // deg/s
  float gz;        // deg/s
  float pitchDeg;  // deg
  float rollDeg;   // deg
  const char *posture;
};

// =============================================================================
// Globals
// =============================================================================

LSM6DS3 imu(I2C_MODE, BUILT_IN_IMU_ADDR);

BLEService sleepLineService(SERVICE_UUID);
BLECharacteristic accelChar(ACCEL_CHAR_UUID, BLERead | BLENotify, ACCEL_PACKET_SIZE, true);
BLECharacteristic statusChar(STATUS_CHAR_UUID, BLERead | BLENotify, STATUS_MAX_LEN, false);

DeviceState deviceState = DeviceState::ERROR;
const char *initErrorMsg = "";
bool imuReady = false;
bool bleReady = false;
bool wasConnected = false;
uint8_t imuWhoAmI = 0;

unsigned long lastSampleMs       = 0;
unsigned long lastAccelNotifyMs  = 0;
unsigned long lastStatusNotifyMs = 0;
unsigned long lastLedToggleMs    = 0;
unsigned long lastErrorLogMs     = 0;
bool ledIsOn = false;

ImuSample latestSample = {0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, "Unknown"};
const char *lastPublishedPosture = "";

// =============================================================================
// External IMU stub (Adafruit 4503 on D4/D5 `Wire`)
// =============================================================================
#if ENABLE_EXTERNAL_IMU
/*
 * IMPORTANT: Do NOT instantiate Seeed's `LSM6DS3` class for the external
 * Adafruit 4503 (LSM6DS3TR-C breakout) on the XIAO MG24!
 * `Seeed_Arduino_LSM6DS3/LSM6DS3.cpp` unconditionally defines:
 *   #if defined(ARDUINO_XIAO_MG24)
 *   #define Wire Wire1
 *   #endif
 * which routes every I2C call onto the internal Wire1 bus (PB2/PB3).
 *
 * For Step 8 (chest device + sleep mask):
 *   1. Call `Wire.begin(); Wire.setClock(EXT_I2C_HZ);` (uses D4=SDA, D5=SCL;
 *      no extra pull-ups on the carrier PCB because the Adafruit 4503 has 10k).
 *   2. Implement a small direct `Wire` register driver for the external sensor
 *      at address 0x6A (or 0x6B if AD0 pulled high): verify WHO_AM_I (0x0F),
 *      configure CTRL1_XL (0x10) and CTRL2_G (0x11), and burst-read 12 bytes
 *      from OUTX_L_G (0x22) through OUTZ_H_XL (0x2D).
 *   3. Keep the built-in IMU (`LSM6DS3` on Wire1) for the chest reference and
 *      compare relative head-to-spine pitch/roll.
 */
#error "ENABLE_EXTERNAL_IMU is a Step 8 placeholder; implement a direct Wire driver for Adafruit 4503."
#endif

// =============================================================================
// Helpers
// =============================================================================

void setLed(bool on) {
  ledIsOn = on;
  digitalWrite(LED_BUILTIN, on ? LED_ON : LED_OFF);
}

void updateLed(unsigned long now) {
  switch (deviceState) {
    case DeviceState::ERROR:
      if (now - lastLedToggleMs >= BLINK_ERROR_MS) {
        lastLedToggleMs = now;
        setLed(!ledIsOn);
      }
      break;

    case DeviceState::ADVERTISING:
      if (now - lastLedToggleMs >= BLINK_ADV_MS) {
        lastLedToggleMs = now;
        setLed(!ledIsOn);
      }
      break;

    case DeviceState::CONNECTED: {
      const unsigned long elapsed = now - lastLedToggleMs;
      if (elapsed >= BLINK_CONN_MS) {
        lastLedToggleMs = now;
        setLed(true);
      } else if (ledIsOn && elapsed >= BLINK_CONN_PULSE_MS) {
        setLed(false);
      }
      break;
    }
  }
}

const char *classifyPosture(float ax, float ay, float az) {
  if (fabsf(ax) >= UPRIGHT_AX_THRESHOLD_G) {
    return "Upright";
  }
  const float absY = fabsf(ay);
  const float absZ = fabsf(az);
  if (absZ >= AXIS_DOMINANT_THRESHOLD_G && absZ >= absY) {
    return (az >= 0.0f) ? "Supine" : "Prone";
  }
  if (absY >= AXIS_DOMINANT_THRESHOLD_G && absY > absZ) {
    return (ay >= 0.0f) ? "Right" : "Left";
  }
  return "Tilted";
}

// Encode one acceleration axis as signed little-endian int16 milli-g.
// Matches the course ble_accelerometer.ino / XIAO BLE Android app format.
void encodeAxisMilliG(float accelG, uint8_t *outBytes) {
  long milliG = lroundf(accelG * 1000.0f);
  if (milliG > 32767L) milliG = 32767L;
  if (milliG < -32768L) milliG = -32768L;
  const uint16_t bits = static_cast<uint16_t>(static_cast<int16_t>(milliG));
  outBytes[0] = static_cast<uint8_t>(bits & 0xFFu);
  outBytes[1] = static_cast<uint8_t>((bits >> 8) & 0xFFu);
}

bool initBuiltInImu() {
  // Power on the built-in LSM6DS3TR-C before starting I2C (Wire1).
  pinMode(PD5, OUTPUT);
  digitalWrite(PD5, HIGH);
  delay(100);

  imu.settings.accelEnabled    = 1;
  imu.settings.accelODROff     = 1;
  imu.settings.accelRange      = IMU_ACCEL_RANGE_G;
  imu.settings.accelSampleRate = IMU_ACCEL_ODR_HZ;
  imu.settings.accelBandWidth  = IMU_ACCEL_BW_HZ;

  imu.settings.gyroEnabled    = 1;
  imu.settings.gyroRange      = IMU_GYRO_RANGE_DPS;
  imu.settings.gyroSampleRate = IMU_GYRO_ODR_HZ;

  if (imu.begin() != IMU_SUCCESS) {
    return false;
  }

  // Seeed_Arduino_LSM6DS3 2.0.7 already checks WHO_AM_I in beginCore() and returns IMU_HW_ERROR
  // when no chip is present; read it explicitly here to capture and log the chip ID (e.g. 0x6A).
  if (imu.readRegister(&imuWhoAmI, LSM6DS3_ACC_GYRO_WHO_AM_I_REG) != IMU_SUCCESS) {
    return false;
  }
  return (imuWhoAmI == LSM6DS3_C_ACC_GYRO_WHO_AM_I || imuWhoAmI == LSM6DS3_ACC_GYRO_WHO_AM_I);
}

ImuSample readImuSample() {
  ImuSample s;
  s.ax = AXIS_SIGN_X * imu.readFloatAccelX();
  s.ay = AXIS_SIGN_Y * imu.readFloatAccelY();
  s.az = AXIS_SIGN_Z * imu.readFloatAccelZ();

  s.gx = AXIS_SIGN_X * imu.readFloatGyroX();
  s.gy = AXIS_SIGN_Y * imu.readFloatGyroY();
  s.gz = AXIS_SIGN_Z * imu.readFloatGyroZ();

  s.pitchDeg = atan2f(-s.ax, sqrtf(s.ay * s.ay + s.az * s.az)) * RAD_TO_DEG_F;
  s.rollDeg  = atan2f(s.ay, s.az) * RAD_TO_DEG_F;
  s.posture  = classifyPosture(s.ax, s.ay, s.az);
  return s;
}

void publishAccelBle(const ImuSample &s) {
  uint8_t packet[ACCEL_PACKET_SIZE];
  encodeAxisMilliG(s.ax, &packet[0]);
  encodeAxisMilliG(s.ay, &packet[2]);
  encodeAxisMilliG(s.az, &packet[4]);
  accelChar.writeValue(packet, sizeof(packet));
}

void publishStatusBle(const ImuSample &s) {
  char statusBuf[STATUS_MAX_LEN];
  const int written = snprintf(
      statusBuf, sizeof(statusBuf),
      "%s P:%+.1f R:%+.1f g:(%.2f,%.2f,%.2f)",
      s.posture, s.pitchDeg, s.rollDeg, s.ax, s.ay, s.az);
  if (written > 0) {
    const size_t len = (static_cast<size_t>(written) < sizeof(statusBuf))
                           ? static_cast<size_t>(written)
                           : (sizeof(statusBuf) - 1);
    statusChar.writeValue(reinterpret_cast<const uint8_t *>(statusBuf), len);
  }
  lastPublishedPosture = s.posture;
}

void printSerialSample(const ImuSample &s) {
  if (!Serial) {
    return;
  }
  Serial.print("X_g:");
  Serial.print(s.ax, 3);
  Serial.print("\tY_g:");
  Serial.print(s.ay, 3);
  Serial.print("\tZ_g:");
  Serial.print(s.az, 3);
  Serial.print("\tPitch_deg:");
  Serial.print(s.pitchDeg, 1);
  Serial.print("\tRoll_deg:");
  Serial.print(s.rollDeg, 1);
#if !SERIAL_PLOTTER_MODE
  Serial.print("\tGx_dps:");
  Serial.print(s.gx, 1);
  Serial.print("\tGy_dps:");
  Serial.print(s.gy, 1);
  Serial.print("\tGz_dps:");
  Serial.print(s.gz, 1);
  Serial.print("\tPosture:");
  Serial.println(s.posture);
#else
  Serial.println();
#endif
}

bool initBle() {
  if (!BLE.begin()) {
    return false;
  }

  BLE.setDeviceName(BLE_DEVICE_NAME);
  BLE.setLocalName(BLE_DEVICE_NAME);
  BLE.setAdvertisedService(sleepLineService);

  sleepLineService.addCharacteristic(accelChar);
  sleepLineService.addCharacteristic(statusChar);
  BLE.addService(sleepLineService);

  // Seed initial characteristic values before starting advertising.
  latestSample = readImuSample();
  publishAccelBle(latestSample);
  publishStatusBle(latestSample);

  return BLE.advertise();
}

// =============================================================================
// Arduino entry points
// =============================================================================

void setup() {
  pinMode(LED_BUILTIN, OUTPUT);
  setLed(false);

  Serial.begin(115200);
#if !SERIAL_PLOTTER_MODE
  // Briefly wait for USB Serial Monitor, without blocking standalone battery use.
  const unsigned long serialWaitStart = millis();
  while (!Serial && (millis() - serialWaitStart < 1500)) {
    delay(10);
  }
  Serial.println("=== SleepLine Step 4 Firmware ===");
#endif

  imuReady = initBuiltInImu();
  if (!imuReady) {
    initErrorMsg = "ERROR: Built-in IMU init failed (check PD5 power and LSM6DS3 library).";
    deviceState = DeviceState::ERROR;
#if !SERIAL_PLOTTER_MODE
    Serial.println(initErrorMsg);
#endif
    return;
  }

#if !SERIAL_PLOTTER_MODE
  Serial.print("Built-in IMU OK (WHO_AM_I=0x");
  Serial.print(imuWhoAmI, HEX);
  Serial.println(")");
#endif

  bleReady = initBle();
  if (!bleReady) {
    initErrorMsg = "ERROR: BLE init/advertise failed (select Protocol Stack: BLE (Arduino)).";
    deviceState = DeviceState::ERROR;
#if !SERIAL_PLOTTER_MODE
    Serial.println(initErrorMsg);
#endif
    return;
  }

  deviceState = DeviceState::ADVERTISING;
  lastLedToggleMs = millis();

#if !SERIAL_PLOTTER_MODE
  Serial.print("BLE advertising as \"");
  Serial.print(BLE_DEVICE_NAME);
  Serial.print("\" (addr ");
  Serial.print(BLE.address());
  Serial.println(")");
  Serial.print("Service UUID: ");
  Serial.println(SERVICE_UUID);
  Serial.print("Accel UUID:   ");
  Serial.println(ACCEL_CHAR_UUID);
  Serial.print("Status UUID:  ");
  Serial.println(STATUS_CHAR_UUID);
#endif
}

void loop() {
  const unsigned long now = millis();
  updateLed(now);

  if (deviceState == DeviceState::ERROR) {
    if (Serial && (now - lastErrorLogMs >= ERROR_LOG_INTERVAL_MS)) {
      lastErrorLogMs = now;
      Serial.println(initErrorMsg);
    }
    return;
  }

  // Keep BLE stack responsive on every iteration.
  BLE.poll();

  const bool isConnected = BLE.connected();
  if (isConnected != wasConnected) {
    wasConnected = isConnected;
    deviceState = isConnected ? DeviceState::CONNECTED : DeviceState::ADVERTISING;
    lastLedToggleMs = now;
    setLed(isConnected);

#if !SERIAL_PLOTTER_MODE
    if (Serial) {
      if (isConnected) {
        Serial.print("BLE connected: ");
        Serial.println(BLE.central().address());
      } else {
        Serial.println("BLE disconnected; advertising resumed.");
      }
    }
#endif
  }

  if (now - lastSampleMs >= SAMPLE_INTERVAL_MS) {
    lastSampleMs = now;
    latestSample = readImuSample();
    printSerialSample(latestSample);
  }

  if (now - lastAccelNotifyMs >= BLE_NOTIFY_INTERVAL_MS) {
    lastAccelNotifyMs = now;
    publishAccelBle(latestSample);
  }

  const bool postureChanged = (strcmp(latestSample.posture, lastPublishedPosture) != 0);
  if (postureChanged || (now - lastStatusNotifyMs >= STATUS_NOTIFY_INTERVAL_MS)) {
    lastStatusNotifyMs = now;
    publishStatusBle(latestSample);
  }
}
