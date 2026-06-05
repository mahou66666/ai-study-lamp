/**
 * 心光伴学 — ESP32 Hardware Firmware
 *
 * Controls WS2812B RGB LED ring and reads BH1750 ambient light sensor.
 * Communicates with backend via HTTP REST API over WiFi.
 *
 * Pin connections:
 *   WS2812B DIN → GPIO18 (via 330Ω resistor)
 *   BH1750 SDA  → GPIO21
 *   BH1750 SCL  → GPIO22
 */

#include <Arduino.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <FastLED.h>
#include <BH1750.h>
#include <Wire.h>

// ==================== Configuration ====================
const char* WIFI_SSID     = "YOUR_WIFI_SSID";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
const char* BACKEND_URL   = "http://192.168.1.100:8000";  // Change to your backend IP

// ==================== Pin Definitions ====================
#define LED_PIN     18
#define NUM_LEDS    24
#define BRIGHTNESS  180

// ==================== Globals ====================
CRGB leds[NUM_LEDS];
BH1750 lightSensor;

// Light state
String currentMode   = "focus";
int    currentBrightness = 180;
String currentColor  = "white";
String currentEffect = "stable";

// Sensor data
float  ambientLux  = 0;
unsigned long lastSensorRead = 0;
unsigned long lastDataUpload = 0;

// Buffered data for offline sync
struct SensorSnapshot {
  float lux;
  unsigned long timestamp;
};
SensorSnapshot offlineBuffer[180];  // ~30 min at 10s intervals
int offlineBufferIndex = 0;
bool wifiConnected = false;

// ==================== Setup ====================
void setup() {
  Serial.begin(115200);

  // Init LED strip
  FastLED.addLeds<WS2812B, LED_PIN, GRB>(leds, NUM_LEDS);
  FastLED.setBrightness(BRIGHTNESS);
  fill_solid(leds, NUM_LEDS, CRGB::Black);
  FastLED.show();

  // Init I2C for BH1750
  Wire.begin(21, 22);
  lightSensor.begin(BH1750::CONTINUOUS_HIGH_RES_MODE);
  Serial.println("BH1750 initialized");

  // Connect WiFi
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("Connecting to WiFi");
  int attempts = 0;
  while (WiFi.status() != WL_CONNECTED && attempts < 40) {
    delay(500);
    Serial.print(".");
    attempts++;
  }

  if (WiFi.status() == WL_CONNECTED) {
    wifiConnected = true;
    Serial.println("\nWiFi connected");
    Serial.print("IP: ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println("\nWiFi failed — running in offline mode");
  }

  // Initial LED state
  setLightMode("focus", 180, "white", "stable");
}

// ==================== Main Loop ====================
void loop() {
  unsigned long now = millis();

  // Check WiFi reconnection
  if (!wifiConnected && WiFi.status() == WL_CONNECTED) {
    wifiConnected = true;
    Serial.println("WiFi reconnected");
    syncOfflineData();
  } else if (wifiConnected && WiFi.status() != WL_CONNECTED) {
    wifiConnected = false;
    Serial.println("WiFi disconnected — buffering data locally");
  }

  // Read sensor every 2 seconds
  if (now - lastSensorRead > 2000) {
    lastSensorRead = now;
    readSensors();
  }

  // Upload data every 10 seconds
  if (now - lastDataUpload > 10000) {
    lastDataUpload = now;
    uploadSensorData();
  }

  // Update LED effects
  updateEffects();

  // Poll for light commands from backend
  if (wifiConnected) {
    pollCommands();
  }

  delay(100);
}

// ==================== Sensor Reading ====================
void readSensors() {
  ambientLux = lightSensor.readLightLevel();
  if (ambientLux < 0) ambientLux = 0;

  Serial.printf("Light: %.1f lux\n", ambientLux);

  // Buffer for offline sync
  if (offlineBufferIndex < 180) {
    offlineBuffer[offlineBufferIndex++] = {ambientLux, millis()};
  }
}

// ==================== Data Upload ====================
void uploadSensorData() {
  if (!wifiConnected) return;

  HTTPClient http;
  String url = String(BACKEND_URL) + "/api/sensor/light";
  http.begin(url);
  http.addHeader("Content-Type", "application/json");

  String payload = "{";
  payload += "\"deviceId\":\"xg_lamp_001\",";
  payload += "\"ambientLight\":" + String((int)ambientLux) + ",";
  payload += "\"timestamp\":\"" + getTimestamp() + "\"";
  payload += "}";

  int code = http.POST(payload);
  if (code > 0) {
    Serial.printf("Upload OK: %d\n", code);
  } else {
    Serial.printf("Upload failed: %s\n", http.errorToString(code).c_str());
  }
  http.end();
}

// ==================== Command Polling ====================
void pollCommands() {
  HTTPClient http;
  String url = String(BACKEND_URL) + "/api/light/status";
  http.begin(url);
  int code = http.GET();

  if (code == 200) {
    // Parse response for light commands
    // In production, use ArduinoJson or a WebSocket approach
    String response = http.getString();
    Serial.println("Status: " + response);
  }
  http.end();
}

// ==================== Light Control ====================
void setLightMode(String mode, int brightness, String color, String effect) {
  currentMode = mode;
  currentBrightness = brightness;
  currentColor = color;
  currentEffect = effect;

  FastLED.setBrightness(brightness);

  if (mode == "focus") {
    fill_solid(leds, NUM_LEDS, CRGB::White);
  } else if (mode == "night") {
    fill_solid(leds, NUM_LEDS, CRGB(255, 200, 100));  // Warm white
  } else if (mode == "supplement") {
    fill_solid(leds, NUM_LEDS, CRGB::White);
  } else if (mode == "relax") {
    fill_solid(leds, NUM_LEDS, CRGB(255, 150, 50));  // Warm amber
  } else if (mode == "eco") {
    fill_solid(leds, NUM_LEDS, CRGB::Black);
  }

  FastLED.show();
  Serial.printf("Light: %s, %d, %s\n", mode.c_str(), brightness, color.c_str());
}

// ==================== LED Effects ====================
void updateEffects() {
  static unsigned long lastEffect = 0;
  static uint8_t breathePhase = 0;

  if (currentEffect == "warm_breathing") {
    if (millis() - lastEffect > 30) {
      lastEffect = millis();
      breathePhase++;
      uint8_t val = sin8(breathePhase);
      uint8_t r = map(val, 0, 255, 100, 255);
      uint8_t g = map(val, 0, 255, 30, 150);
      uint8_t b = map(val, 0, 255, 10, 50);
      fill_solid(leds, NUM_LEDS, CRGB(r, g, b));
      FastLED.show();
    }
  }

  if (currentEffect == "blink") {
    if (millis() - lastEffect > 500) {
      lastEffect = millis();
      static bool on = false;
      on = !on;
      fill_solid(leds, NUM_LEDS, on ? CRGB::White : CRGB::Black);
      FastLED.show();
    }
  }
}

// ==================== Offline Sync ====================
void syncOfflineData() {
  if (offlineBufferIndex == 0) return;

  Serial.printf("Syncing %d offline records...\n", offlineBufferIndex);

  HTTPClient http;
  String url = String(BACKEND_URL) + "/api/sensor/light";
  http.begin(url);
  http.addHeader("Content-Type", "application/json");

  int synced = 0;
  for (int i = 0; i < offlineBufferIndex; i++) {
    String payload = "{";
    payload += "\"deviceId\":\"xg_lamp_001\",";
    payload += "\"ambientLight\":" + String((int)offlineBuffer[i].lux) + ",";
    payload += "\"timestamp\":\"" + String(offlineBuffer[i].timestamp) + "\"";
    payload += "}";
    int code = http.POST(payload);
    if (code > 0) synced++;
  }
  http.end();

  offlineBufferIndex = 0;
  Serial.printf("Synced %d records\n", synced);
}

// ==================== Helpers ====================
String getTimestamp() {
  // Simplified timestamp; in production, use NTP
  return String(millis());
}
