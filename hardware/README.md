# ESP32 firmware

## Configure

Copy `src/xg_device_config.example.h` to `src/xg_device_config.h`, then edit:

- `WIFI_SSID`
- `WIFI_PASSWORD`
- `BACKEND_URL`

`BACKEND_URL` must use the laptop's LAN IP, for example:

```cpp
constexpr const char* BACKEND_URL = "http://192.168.1.100:8000";
```

Do not use `127.0.0.1`; on the ESP32 that address points to the ESP32 itself.

## Wiring

- WS2812B DIN: GPIO23 through a 330 ohm resistor
- BH1750 SDA/SCL: GPIO21/GPIO22, address `0x23`
- OLED SDA/SCL: GPIO21/GPIO22, address `0x3C`
- Active-high buzzer signal: GPIO19
- ESP32 and the WS2812B 5V supply must share GND

## Build

```powershell
C:\Users\HP\.platformio\penv\Scripts\platformio.exe run
```

## Upload and monitor

```powershell
C:\Users\HP\.platformio\penv\Scripts\platformio.exe run --target upload
C:\Users\HP\.platformio\penv\Scripts\platformio.exe device monitor --baud 115200
```
