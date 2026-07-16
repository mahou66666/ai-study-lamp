#pragma once

// Copy this file to xg_device_config.h, then replace the values below.
// xg_device_config.h is ignored by Git so credentials are not committed.

constexpr const char* WIFI_SSID = "YOUR_WIFI_SSID";
constexpr const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";

// Use the laptop's LAN IP, not 127.0.0.1. Example:
// constexpr const char* BACKEND_URL = "http://192.168.1.100:8000";
constexpr const char* BACKEND_URL = "http://YOUR_BACKEND_IP:8000";

constexpr const char* DEVICE_ID = "xg_lamp_001";
