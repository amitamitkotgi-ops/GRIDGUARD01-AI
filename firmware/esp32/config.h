// firmware/esp32/config.h
// ===========================================================================
// GRIDGUARD AI — ESP32 Hardware & Telemetry Configuration
// STATUS: PROVISIONAL — Bench electrical verification & calibration required.
// ===========================================================================

#ifndef CONFIG_H
#define CONFIG_H

#if defined(__has_include)
  #if __has_include("secrets.h")
    #include "secrets.h"
  #endif
#endif

// ── Wi-Fi & Backend Endpoint (override in gitignored secrets.h) ─────────────
#ifndef WIFI_SSID
  #define WIFI_SSID     "YOUR_WIFI_SSID"
#endif
#ifndef WIFI_PASSWORD
  #define WIFI_PASSWORD "YOUR_WIFI_PASSWORD"
#endif
#ifndef API_URL
  #define API_URL       "http://192.168.1.100:8000/api/v1/telemetry"
#endif

// ── Device & Equipment Identity ─────────────────────────────────────────────
#define DEVICE_ID    "ESP32_001"
#define EQUIPMENT_ID "MOTOR_001"

// ── Proposed GPIO Pin Mapping (ESP32 DevKit V1) ─────────────────────────────
// GPIO34 & GPIO35 are ADC1 input-only pins (compatible with Wi-Fi).
// ESP32 GPIOs are 3.3V ONLY — NEVER apply 5V directly to any pin.
#define PIN_VOLTAGE_ADC      34   // 0-25V DC voltage sensor output (<= 3.3V)
#define PIN_CURRENT_ADC      35   // ACS712ELC-30A conditioned output (<= 3.3V)
#define PIN_ONEWIRE_DS18B20  4    // DS18B20 DATA with 4.7kOhm pull-up to 3.3V
#define PIN_I2C_SDA          21   // 16x2 I2C LCD SDA (via 3.3V<->5V shifter)
#define PIN_I2C_SCL          22   // 16x2 I2C LCD SCL (via 3.3V<->5V shifter)

// ── 16x2 I2C LCD Configuration ──────────────────────────────────────────────
#define LCD_I2C_ADDR         0x27   // PROVISIONAL (common: 0x27 or 0x3F)
#define LCD_COLS             16
#define LCD_ROWS             2
#define LCD_REFRESH_MS       1000UL

// ── ADC & Sensor Calibration (PROVISIONAL — DO NOT ASSUME FINAL VALUES) ─────
#define ADC_SAMPLES                 32
#define ADC_MAX_SAFE_MV             3000.0f

// 0-25V module (standard 30k/7.5k = 5:1 divider; safe max ~16.5V on 3.3V ADC)
#define VOLTAGE_DIVIDER_RATIO       5.0f    // PROVISIONAL: verify with multimeter
#define VOLTAGE_CALIBRATION_FACTOR  1.0f    // PROVISIONAL: tune against multimeter

// ACS712ELC-30A (5V supply, 66 mV/A nominal, 2.5V nominal 0A before divider)
// Requires 5V->3.3V divider (e.g., 10k/15k = 0.6x -> 1500mV at 0A, 3.0V at 5V)
#define ACS712_CONDITIONER_DIVIDER  0.6f    // PROVISIONAL: match installed resistors
#define ACS712_ZERO_OFFSET_MV       1500.0f // PROVISIONAL: manual 0A calibration
#define ACS712_SENSITIVITY_MV_PER_A 66.0f   // Datasheet nominal for 30A variant
#define CURRENT_DEADBAND_A          0.05f   // Suppress minor ADC noise near 0A

// ── Sampling, NTP, and Network Timing ───────────────────────────────────────
#define SAMPLE_INTERVAL_MS          5000UL
#define HTTP_TIMEOUT_MS             5000UL
#define WIFI_RETRY_INTERVAL_MS      10000UL
#define HTTP_BACKOFF_BASE_MS        5000UL
#define HTTP_BACKOFF_MAX_MS         60000UL
#define NTP_SERVER_1                "pool.ntp.org"
#define NTP_SERVER_2                "time.nist.gov"

#ifndef DEVICE_KEY
#define DEVICE_KEY ""
#endif
#ifndef ROOT_CA
#define ROOT_CA ""
#endif
#ifndef DIAGNOSTIC_ONLY
#define DIAGNOSTIC_ONLY true
#endif
#endif // CONFIG_H
