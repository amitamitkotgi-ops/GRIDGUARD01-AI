# GridGuard AI — Hardware Connections

> **STATUS: HARDWARE-DEPENDENT — not yet physically tested.**  
> **CRITICAL:** ESP32 GPIOs are **3.3V ONLY** (NOT 5V tolerant). Verify all divider/level-shifter outputs with a multimeter before connecting to the ESP32.

## Bill of Materials

| Component | Purpose |
|---|---|
| ESP32 DevKit V1 (WROOM-32) | Microcontroller + Wi-Fi (`3.3V` logic) |
| 0–25V DC Voltage Sensor Module | Bus voltage measurement (`GPIO34`, ADC1_CH6) |
| ACS712ELC-30A Current Sensor + `5V→3.3V` Divider | DC current measurement (`GPIO35`, ADC1_CH7) |
| DS18B20 Waterproof Sensor + `4.7kΩ` Resistor | Temperature measurement (`GPIO4`, OneWire) |
| 16×2 I2C LCD (PCF8574) + `3.3V↔5V` Level Shifter | Local telemetry display (`GPIO21` SDA, `GPIO22` SCL) |
| 12V DC Motor | Monitored DC load |

## Proposed Pin Mapping (Provisional)

| Component | Signal | ESP32 GPIO | Electrical Conditioning / Notes |
|---|---|---|---|
| 0–25V DC Voltage Sensor | `S` (Out) | `GPIO34` | Verify divider, tolerances and transients before connection. A 5:1 module at 25 V produces unsafe 5 V. See [commissioning](HARDWARE_COMMISSIONING.md). |
| ACS712ELC-30A | `VIOUT` | `GPIO35` | **MUST pass through `5V→3.3V` divider** (e.g., `10kΩ / 15kΩ` = `0.6×`) |
| DS18B20 | `DATA` | `GPIO4` | Powered at `3.3V` with `4.7kΩ` pull-up to `3.3V` |
| 16×2 I2C LCD | `SDA` | `GPIO21` | Use `3.3V↔5V` bidirectional I2C level shifter if LCD has `5V` pull-ups |
| 16×2 I2C LCD | `SCL` | `GPIO22` | Use `3.3V↔5V` bidirectional I2C level shifter if LCD has `5V` pull-ups |
| Common Ground | `GND` | `GND` | Tie ESP32 `GND`, sensor `GND`, and DC supply `GND` together |
