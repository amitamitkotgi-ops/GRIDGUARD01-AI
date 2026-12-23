# ESP32 diagnostic firmware
Read the [commissioning checklist](../../docs/HARDWARE_COMMISSIONING.md) before hardware work. All physical validation remains pending. The firmware uses ADC1 for conditioned voltage and ACS712 current, OneWire and DallasTemperature for DS18B20, a shifted LiquidCrystal I2C display, ArduinoJson and ESP32 WiFi, WiFiClientSecure and HTTPClient libraries.

Stage the sketch and config.h under a folder named gridguard_esp32. The default diagnostics do not post. Keep secrets.h out of source control and backup archives. Configure Wi-Fi, NTP access, a trusted PEM CA, HTTPS endpoint and the separate DEVICE_KEY. Disable DIAGNOSTIC_ONLY only after commissioning approval. The latest-frame queue drops intermediate samples when the network stalls.
