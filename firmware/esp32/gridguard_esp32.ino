// firmware/esp32/gridguard_esp32.ino
// ===========================================================================
// GRIDGUARD AI — ESP32 DC Telemetry Firmware
// ===========================================================================
// HARDWARE:
//   - ESP32 DevKit V1 (3.3V GPIO logic)
//   - 0-25V DC Voltage Sensor Module  -> GPIO34 (ADC1_CH6)
//   - ACS712ELC-30A (with 5V->3.3V divider) -> GPIO35 (ADC1_CH7)
//   - DS18B20 Temperature Sensor       -> GPIO4  (OneWire, 4.7k pull-up 3.3V)
//   - 16x2 I2C LCD (with 3.3V<->5V level shifter) -> GPIO21 (SDA), GPIO22 (SCL)
//
// STATUS: Software-verified structure; NOT yet compiled or physically tested
//         on hardware. Perform bench electrical & calibration checks first.
// ===========================================================================

#include <WiFi.h>
#include <HTTPClient.h>
#include <WiFiClientSecure.h>
#include <Wire.h>
#include <ArduinoJson.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include <LiquidCrystal_I2C.h>
#include <time.h>
#include "config.h"

// ---------------------------------------------------------------------------
// Hardware & State Objects
// ---------------------------------------------------------------------------
OneWire oneWire(PIN_ONEWIRE_DS18B20);
DallasTemperature tempSensor(&oneWire);
LiquidCrystal_I2C lcd(LCD_I2C_ADDR, LCD_COLS, LCD_ROWS);

bool lcdReady = false;
bool ds18b20Detected = false;
bool ntpConfigured = false;

unsigned long lastSampleMs = 0;
unsigned long lastEnergyMs = 0;
unsigned long lastLcdMs = 0;
unsigned long lastWifiAttemptMs = 0;
unsigned long nextHttpAllowedMs = 0;
unsigned long currentBackoffMs = HTTP_BACKOFF_BASE_MS;

float cumulativeEnergyWh = 0.0f;

// ---------------------------------------------------------------------------
// Helper: Multi-sample ADC reading in millivolts
// ---------------------------------------------------------------------------
float readAdcMilliVoltsAvg(int pin, int samples) {
  uint32_t sumMv = 0;
  for (int i = 0; i < samples; i++) {
    sumMv += analogReadMilliVolts(pin);
  }
  return static_cast<float>(sumMv) / static_cast<float>(samples);
}

// ---------------------------------------------------------------------------
// Sensor Acquisition
// ---------------------------------------------------------------------------
float readVoltageV(bool &valid) {
  float mv = readAdcMilliVoltsAvg(PIN_VOLTAGE_ADC, ADC_SAMPLES);
  if (mv < 0.0f || mv > ADC_MAX_SAFE_MV) {
    valid = false;
    return 0.0f;
  }
  float voltage = (mv / 1000.0f) * VOLTAGE_DIVIDER_RATIO * VOLTAGE_CALIBRATION_FACTOR;
  if (voltage < 0.0f || voltage > 30.0f) {
    valid = false;
    return 0.0f;
  }
  valid = true;
  return voltage;
}

float readCurrentA(bool &valid) {
  float mv = readAdcMilliVoltsAvg(PIN_CURRENT_ADC, ADC_SAMPLES);
  if (mv < 0.0f || mv > ADC_MAX_SAFE_MV) {
    valid = false;
    return 0.0f;
  }
  float effectiveSensitivityMvPerA = ACS712_SENSITIVITY_MV_PER_A * ACS712_CONDITIONER_DIVIDER;
  if (effectiveSensitivityMvPerA <= 0.0f) {
    valid = false;
    return 0.0f;
  }

  float current = (mv - ACS712_ZERO_OFFSET_MV) / effectiveSensitivityMvPerA;

  // Suppress small ADC zero-drift without masking real load
  if (current > -CURRENT_DEADBAND_A && current < CURRENT_DEADBAND_A) {
    current = 0.0f;
  }

  // Flag large negative values (e.g., reversed wiring or disconnected sensor)
  if (current < -0.5f || current > 20.0f) {
    valid = false;
    return 0.0f;
  }
  if (current < 0.0f) {
    current = 0.0f;
  }
  valid = true;
  return current;
}

float readTemperatureC(bool &valid) {
  if (!ds18b20Detected && tempSensor.getDeviceCount() == 0) {
    valid = false;
    return 0.0f;
  }
  ds18b20Detected = true;
  float tempC = tempSensor.getTempCByIndex(0);

  // Reject DallasTemperature disconnect (-127C) and power-on reset (85C)
  if (!isfinite(tempC) || tempC == DEVICE_DISCONNECTED_C || tempC <= -100.0f || tempC == 85.0f || tempC < -20.0f || tempC > 125.0f) {
    valid = false;
    return 0.0f;
  }
  valid = true;
  return tempC;
}

// ---------------------------------------------------------------------------
// Time & Connectivity (Non-Blocking)
// ---------------------------------------------------------------------------
void ensureWifiNonBlocking() {
  if (WiFi.status() == WL_CONNECTED) {
    if (!ntpConfigured) {
      configTime(0, 0, NTP_SERVER_1, NTP_SERVER_2);
      ntpConfigured = true;
    }
    return;
  }
  unsigned long now = millis();
  if (now - lastWifiAttemptMs >= WIFI_RETRY_INTERVAL_MS || lastWifiAttemptMs == 0) {
    lastWifiAttemptMs = now;
    WiFi.mode(WIFI_STA);
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    Serial.println("Wi-Fi connecting (non-blocking)...");
  }
}

bool getUtcTimestampIso(String &outIso) {
  struct tm timeInfo;
  if (!getLocalTime(&timeInfo, 50)) {
    return false;
  }
  char buf[25];
  strftime(buf, sizeof(buf), "%Y-%m-%dT%H:%M:%SZ", &timeInfo);
  outIso = String(buf);
  return true;
}

// ---------------------------------------------------------------------------
// LCD Display (Rate-Limited)
// ---------------------------------------------------------------------------
void updateLcd(float v, bool vOk, float a, bool aOk, float p, float t, bool tOk) {
  if (!lcdReady) return;
  unsigned long now = millis();
  if (now - lastLcdMs < LCD_REFRESH_MS) return;
  lastLcdMs = now;

  lcd.setCursor(0, 0);
  if (vOk && aOk) {
    char line1[17];
    snprintf(line1, sizeof(line1), "%4.1fV %4.2fA %3.0fW", v, a, p);
    lcd.print(line1);
    for (int i = strlen(line1); i < LCD_COLS; i++) lcd.print(' ');
  } else {
    lcd.print("SENS ERR: V/I   ");
  }

  lcd.setCursor(0, 1);
  char line2[17];
  if (tOk) {
    snprintf(line2, sizeof(line2), "T:%5.1fC %s", t, (WiFi.status() == WL_CONNECTED) ? "NET:OK" : "NET:--");
  } else {
    snprintf(line2, sizeof(line2), "T:NULL   %s", (WiFi.status() == WL_CONNECTED) ? "NET:OK" : "NET:--");
  }
  lcd.print(line2);
  for (int i = strlen(line2); i < LCD_COLS; i++) lcd.print(' ');
}

// ---------------------------------------------------------------------------
// Payload Serialization & HTTP Transmission
// ---------------------------------------------------------------------------
String buildTelemetryJson(
  const String &timestampIso,
  float voltageV,
  float currentA,
  float powerW,
  float tempC,
  bool tempOk,
  float energyWh,
  const char *statusStr
) {
  JsonDocument doc;
  doc["timestamp"]    = timestampIso;
  doc["device_id"]    = DEVICE_ID;
  doc["equipment_id"] = EQUIPMENT_ID;
  doc["source"]       = "hardware";
  doc["voltage_v"]    = roundf(voltageV * 1000.0f) / 1000.0f;
  doc["current_a"]    = roundf(currentA * 1000.0f) / 1000.0f;
  doc["power_w"]      = roundf(powerW * 10000.0f) / 10000.0f;
  if (tempOk) {
    doc["temperature_c"] = roundf(tempC * 100.0f) / 100.0f;
  } else {
    doc["temperature_c"] = nullptr;
  }
  doc["energy_wh"]    = roundf(energyWh * 1000000.0f) / 1000000.0f;
  doc["status"]       = statusStr;

  String out;
  serializeJson(doc, out);
  return out;
}

void postTelemetryWithBackoff(const String &payload) {
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("HTTP skipped: Wi-Fi disconnected.");
    return;
  }
  unsigned long now = millis();
  if (nextHttpAllowedMs && (int32_t)(now - nextHttpAllowedMs) < 0) {
    return;
  }

  if (!String(API_URL).startsWith("https://") || strlen(ROOT_CA) == 0 || strlen(DEVICE_KEY) < 32) {
    Serial.println("Missing HTTPS configuration");
    return;
  }
  WiFiClientSecure tls;
  tls.setCACert(ROOT_CA);
  tls.setHandshakeTimeout(5);
  HTTPClient http;
  http.setConnectTimeout(HTTP_TIMEOUT_MS);
  http.setTimeout(HTTP_TIMEOUT_MS);
  if (!http.begin(tls, API_URL)) {
    Serial.println("ERROR: HTTPClient.begin() failed.");
    return;
  }
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-API-Key", DEVICE_KEY);
  int httpCode = http.POST(payload);

  if (httpCode == 201 || httpCode == 200) {
    Serial.printf("POST OK (%d)\n", httpCode);
    currentBackoffMs = HTTP_BACKOFF_BASE_MS;
    nextHttpAllowedMs = 0;
  } else {
    Serial.printf("POST failed (%d): %s\n", httpCode, http.errorToString(httpCode).c_str());
    nextHttpAllowedMs = now + currentBackoffMs;
    currentBackoffMs = min(currentBackoffMs * 2UL, HTTP_BACKOFF_MAX_MS);
  }
  http.end();
}

// ---------------------------------------------------------------------------
// Arduino Setup & Main Loop (Single Definitions)
// ---------------------------------------------------------------------------
struct Frame { char json[768]; };
QueueHandle_t outbox = nullptr;

void transmit(void *) {
  Frame frame;
  for (;;) {
    if (xQueueReceive(outbox, &frame, portMAX_DELAY) == pdTRUE)
      postTelemetryWithBackoff(String(frame.json));
  }
}

void setup() {
  if (!DIAGNOSTIC_ONLY) {
    outbox = xQueueCreate(1, sizeof(Frame));
    if (outbox && xTaskCreate(transmit, "upload", 12288, nullptr, 1, nullptr) != pdPASS) {
      vQueueDelete(outbox);
      outbox = nullptr;
    }
  }
  Serial.begin(115200);
  Serial.println("\nGridGuard AI — ESP32 DC Monitor Starting...");

  analogReadResolution(12);
  analogSetPinAttenuation(PIN_VOLTAGE_ADC, ADC_11db);
  analogSetPinAttenuation(PIN_CURRENT_ADC, ADC_11db);

  Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);
  Wire.beginTransmission(LCD_I2C_ADDR);
  if (Wire.endTransmission() == 0) {
    lcd.init();
    lcd.backlight();
    lcd.setCursor(0, 0);
    lcd.print("GRIDGUARD AI DC ");
    lcd.setCursor(0, 1);
    lcd.print("Initializing... ");
    lcdReady = true;
  } else {
    Serial.printf("WARNING: I2C LCD not detected at 0x%02X\n", LCD_I2C_ADDR);
  }

  tempSensor.begin();
  tempSensor.setWaitForConversion(false);
  ds18b20Detected = (tempSensor.getDeviceCount() > 0);
  Serial.printf("DS18B20 sensors found: %d\n", tempSensor.getDeviceCount());

  ensureWifiNonBlocking();
  lastSampleMs = millis();
  lastEnergyMs = millis();
}

void loop() {
  delay(1);
  ensureWifiNonBlocking();

  unsigned long now = millis();
  static bool converting = false;
  static unsigned long conversionStart;
  if (!converting && now - lastSampleMs >= SAMPLE_INTERVAL_MS - 800UL) {
    if (!ds18b20Detected) {
      tempSensor.begin();
      tempSensor.setWaitForConversion(false);
      ds18b20Detected = tempSensor.getDeviceCount() > 0;
    }
    tempSensor.requestTemperatures();
    conversionStart = millis();
    converting = true;
    return;
  }
  if (!converting || now - conversionStart < 800UL || now - lastSampleMs < SAMPLE_INTERVAL_MS) {
    return;
  }
  converting = false;
  lastSampleMs = now;

  bool vOk = false, aOk = false, tOk = false;
  float voltageV = readVoltageV(vOk);
  float currentA = readCurrentA(aOk);
  float tempC    = readTemperatureC(tOk);
  if (!tOk) ds18b20Detected = false;
  if (DIAGNOSTIC_ONLY) {
    Serial.printf("GPIO34=%u mV GPIO35=%u mV V=%f I=%f T=%f valid=%d/%d/%d\n",
      analogReadMilliVolts(PIN_VOLTAGE_ADC), analogReadMilliVolts(PIN_CURRENT_ADC),
      voltageV, currentA, tOk ? tempC : NAN, vOk, aOk, tOk);
  }

  if (!vOk || !aOk) {
    lastEnergyMs = now;
    Serial.println("ERROR: Invalid voltage or current reading; skipping upload.");
    updateLcd(voltageV, vOk, currentA, aOk, 0.0f, tempC, tOk);
    return;
  }

  float powerW = voltageV * currentA;
  float elapsedSec = (now - lastEnergyMs) / 1000.0f;
  lastEnergyMs = now;
  cumulativeEnergyWh += powerW * (elapsedSec / 3600.0f);

  updateLcd(voltageV, vOk, currentA, aOk, powerW, tempC, tOk);

  String timestampIso;
  if (!getUtcTimestampIso(timestampIso)) {
    Serial.println("WARNING: NTP UTC time not yet synced; skipping upload.");
    return;
  }

  const char *statusStr = "normal";
  if ((tOk && tempC >= 80.0f) || currentA >= 5.0f || voltageV <= 9.0f || powerW >= 55.0f) {
    statusStr = "critical";
  } else if ((tOk && tempC >= 65.0f) || currentA >= 3.5f || voltageV <= 10.5f || powerW >= 40.0f) {
    statusStr = "warning";
  }

  String payload = buildTelemetryJson(
    timestampIso, voltageV, currentA, powerW, tempC, tOk, cumulativeEnergyWh, statusStr
  );
  Serial.println(payload);
  Serial.printf("heap=%u wifi=%d\n", ESP.getFreeHeap(), WiFi.status());
  Frame frame = {};
  if (outbox && payload.length() < sizeof(frame.json)) {
    payload.toCharArray(frame.json, sizeof(frame.json));
    xQueueOverwrite(outbox, &frame);
  } else if (!DIAGNOSTIC_ONLY) Serial.println("Upload queue or frame error");
}
