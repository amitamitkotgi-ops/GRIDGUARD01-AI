# GRIDGUARD AI — Phase 3: Sensor Calibration Procedure

> **Important:** All calibration constants in `firmware/esp32/config.h` are **PROVISIONAL**. Do not assume they match your physical modules without multimeter verification.

---

## 1. Pre-Power Electrical Safety Checks (Before Connecting ESP32)
1. **Voltage Sensor (`GPIO34`):** Apply a known `12.0V` DC bench supply to the voltage sensor input (disconnected from ESP32) and measure the output pin with a multimeter. Confirm `V_out <= 3.3V` across your entire expected supply range (`0–16.5V` max for a `5:1` divider).
2. **ACS712ELC-30A (`GPIO35`):** Power ACS712 at `5.0V` with **zero load** (`0A`), connect `VIOUT` to your `5V→3.3V` resistor divider (e.g. `10kΩ` / `15kΩ` = `0.6×`), and measure the divider output with a multimeter before connecting to `GPIO35`. Confirm `V_div` is `~1.50V` at `0A` and never exceeds `3.30V` at max load.
3. **I2C LCD (`GPIO21`/`GPIO22`):** Measure idle voltage on LCD `SDA`/`SCL` with `5V` powered. If `> 3.6V`, use a `3.3V↔5V` bidirectional I2C level shifter.

## 2. Manual Calibration Steps
1. **Voltage Calibration Factor:**
   - Read multimeter voltage `V_ref` and firmware serial `voltageV`.
   - Set `VOLTAGE_CALIBRATION_FACTOR = V_ref / voltageV_uncalibrated` in `config.h`.
2. **ACS712 Zero-Current Offset (`ACS712_ZERO_OFFSET_MV`):**
   - With motor/load **completely disconnected (`0.00 A`)**, read the averaged `analogReadMilliVolts(PIN_CURRENT_ADC)` value on Serial.
   - Set `ACS712_ZERO_OFFSET_MV` to that exact measured millivolt reading (do **not** auto-zero while a load may be running).
3. **ACS712 Sensitivity & Divider Verification:**
   - Apply a known DC test load measured with a series ammeter (`I_ref`), and verify `ACS712_CONDITIONER_DIVIDER` matches the resistor ratio.
4. **I2C LCD Address:**
   - Run an I2C scanner sketch if `LCD not detected at 0x27` appears on Serial; update `LCD_I2C_ADDR` (commonly `0x27` or `0x3F`).
