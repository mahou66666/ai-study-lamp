/**
 * Xin Guang Study Lamp - ESP32 firmware.
 *
 * Hardware:
 *   WS2812B DIN -> GPIO23 (through a 330 ohm resistor)
 *   BH1750 SDA  -> GPIO21
 *   BH1750 SCL  -> GPIO22
 *   OLED SDA    -> GPIO21
 *   OLED SCL    -> GPIO22
 *   Buzzer IN   -> GPIO19 (active high)
 *
 * The firmware uploads ambient light data and polls the backend for the
 * frozen light status contract:
 *   {mode, brightness, color, effect}
 */
#include <Arduino.h>
#include <ArduinoJson.h>
#include <FastLED.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <BH1750.h>
#include <HTTPClient.h>
#include <WiFi.h>
#include <Wire.h>
#include <time.h>

// Adafruit_GFX defines generic BLACK/WHITE macros. FastLED is included first
// and this firmware uses SSD1306_WHITE explicitly, so remove the macros before
// they can leak into the remaining translation unit.
#ifdef BLACK
#undef BLACK
#endif
#ifdef WHITE
#undef WHITE
#endif

#if __has_include("xg_device_config.h")
#include "xg_device_config.h"
#else
#include "xg_device_config.example.h"
#endif

// ==================== Hardware ====================
constexpr uint8_t LED_PIN = 23;
constexpr uint16_t NUM_LEDS = 24;
constexpr uint8_t I2C_SDA_PIN = 21;
constexpr uint8_t I2C_SCL_PIN = 22;
constexpr uint8_t BUZZER_PIN = 19;
constexpr uint8_t OLED_ADDRESS = 0x3C;
constexpr uint8_t BH1750_LOW_ADDRESS = 0x23;
constexpr uint8_t BH1750_HIGH_ADDRESS = 0x5C;
constexpr int8_t OLED_RESET_PIN = -1;
constexpr uint16_t OLED_WIDTH = 128;
constexpr uint16_t OLED_HEIGHT = 64;

// ==================== Timing ====================
constexpr unsigned long SENSOR_READ_INTERVAL_MS = 2000;
constexpr unsigned long SENSOR_UPLOAD_INTERVAL_MS = 10000;
constexpr unsigned long LIGHT_POLL_INTERVAL_MS = 2000;
constexpr unsigned long WIFI_RETRY_INTERVAL_MS = 10000;
constexpr unsigned long OFFLINE_SYNC_RETRY_INTERVAL_MS = 10000;
constexpr unsigned long BH1750_RETRY_INTERVAL_MS = 5000;
constexpr unsigned long OLED_REFRESH_INTERVAL_MS = 500;
constexpr unsigned long ALERT_BEEP_DURATION_MS = 180;
constexpr uint16_t HTTP_TIMEOUT_MS = 1500;
constexpr uint8_t BH1750_MAX_READ_FAILURES = 3;
constexpr size_t LUX_FILTER_SIZE = 5;
constexpr size_t LUX_FILTER_MIN_SAMPLES = 3;

// Failed uploads occur every 10 seconds, so 180 entries preserve 30 minutes.
constexpr size_t OFFLINE_BUFFER_CAPACITY = 180;

// ==================== Forward declarations ====================
void connectWifi();
void updateWifiState(unsigned long now);
void initializeClock();
void scanI2cBus();
bool i2cAddressPresent(uint8_t address);
bool initializeLightSensor();
void addLuxSample(float reading);
float filteredLux();
void readSensors();
void updateOled(unsigned long now, bool force = false);
void drawOledStatus();
bool uploadSensorData();
void pollLightStatus();
bool setLightMode(
    const String& mode,
    int brightness,
    const String& color,
    const String& effect
);
void updateEffects();
void renderStableLight();
void startAlertBeep();
void updateBuzzer(unsigned long now);
void addOfflineSnapshot(float lux);
void syncOfflineData();
bool isValidMode(const String& mode);
bool isValidEffect(const String& effect);
bool parseHexColor(const String& hex, CRGB& color);
CRGB defaultColorForMode(const String& mode);
bool postJson(const String& path, const String& payload);
bool isSuccessfulApiResponse(int httpCode, const String& response);
bool formatTimestamp(time_t timestamp, char* output, size_t outputSize);
bool clockReady();
bool runtimeConfigReady();

// ==================== Globals ====================
CRGB leds[NUM_LEDS];
BH1750 lightSensor;
Adafruit_SSD1306 display(OLED_WIDTH, OLED_HEIGHT, &Wire, OLED_RESET_PIN);
bool lightSensorReady = false;
bool lightReadingValid = false;
bool oledReady = false;
bool wifiConnected = false;
uint8_t activeBh1750Address = 0;
uint8_t consecutiveBh1750Failures = 0;

String currentMode = "focus_white";
int currentBrightness = 180;
String currentColor = "#ffffff";
String currentEffect = "stable";
CRGB currentBaseColor = CRGB::White;

float ambientLux = 0.0F;
float lastValidAmbientLux = 0.0F;
float luxSamples[LUX_FILTER_SIZE] = {};
size_t luxSampleCount = 0;
size_t luxSampleIndex = 0;
unsigned long lastSensorRead = 0;
unsigned long lastDataUpload = 0;
unsigned long lastLightPoll = 0;
unsigned long lastWifiRetry = 0;
unsigned long lastOfflineSyncAttempt = 0;
unsigned long lastBh1750InitAttempt = 0;
unsigned long lastEffectUpdate = 0;
unsigned long lastOledRefresh = 0;
unsigned long buzzerStopAt = 0;
uint8_t breathingPhase = 0;
bool blinkOn = true;
bool buzzerActive = false;

struct SensorSnapshot {
  uint16_t lux;
  time_t capturedAt;
};

SensorSnapshot offlineBuffer[OFFLINE_BUFFER_CAPACITY];
size_t offlineBufferStart = 0;
size_t offlineBufferCount = 0;

// ==================== Setup ====================
void setup() {
  Serial.begin(115200);
  // The verified three-device build allowed the shared I2C devices to finish
  // powering up before the first address probe.
  delay(1000);

  Serial.println("AI Study Lamp hardware initialization");

  Wire.begin(I2C_SDA_PIN, I2C_SCL_PIN);
  Wire.setClock(100000);

  FastLED.addLeds<WS2812B, LED_PIN, GRB>(leds, NUM_LEDS);
  FastLED.setBrightness(currentBrightness);
  fill_solid(leds, NUM_LEDS, CRGB::Black);
  FastLED.show();

  scanI2cBus();

  oledReady = display.begin(SSD1306_SWITCHCAPVCC, OLED_ADDRESS);
  Serial.println(oledReady ? "OLED initialized at 0x3C" : "OLED initialization failed");
  if (oledReady) {
    display.clearDisplay();
    display.setTextColor(SSD1306_WHITE);
    display.setTextSize(1);
    display.setCursor(0, 0);
    display.println("AI Study Lamp");
    display.println("Starting...");
    display.display();
  }

  // Match the previously verified startup sequence: initialize the OLED first,
  // then give the shared bus and BH1750 another short settling interval.
  delay(300);
  lightSensorReady = initializeLightSensor();

  pinMode(BUZZER_PIN, OUTPUT);
  digitalWrite(BUZZER_PIN, LOW);

  setLightMode("focus_white", 180, "#ffffff", "stable");

  if (runtimeConfigReady()) {
    connectWifi();
  } else {
    Serial.println(
        "Network configuration missing. Copy xg_device_config.example.h to "
        "xg_device_config.h "
        "and set Wi-Fi plus backend LAN address."
    );
  }
}

// ==================== Main loop ====================
void loop() {
  const unsigned long now = millis();
  updateWifiState(now);

  if (now - lastSensorRead >= SENSOR_READ_INTERVAL_MS) {
    lastSensorRead = now;
    readSensors();
  }

  if (now - lastDataUpload >= SENSOR_UPLOAD_INTERVAL_MS) {
    lastDataUpload = now;
    uploadSensorData();
  }

  if (wifiConnected && now - lastLightPoll >= LIGHT_POLL_INTERVAL_MS) {
    lastLightPoll = now;
    pollLightStatus();
  }

  if (
      wifiConnected
      && offlineBufferCount > 0
      && now - lastOfflineSyncAttempt >= OFFLINE_SYNC_RETRY_INTERVAL_MS
  ) {
    lastOfflineSyncAttempt = now;
    syncOfflineData();
  }

  updateEffects();
  updateBuzzer(now);
  updateOled(now);
  delay(10);
}

// ==================== Wi-Fi ====================
bool runtimeConfigReady() {
  return strlen(WIFI_SSID) > 0
      && strcmp(WIFI_SSID, "YOUR_WIFI_SSID") != 0
      && strlen(BACKEND_URL) > 0
      && String(BACKEND_URL).indexOf("YOUR_BACKEND") < 0;
}

void connectWifi() {
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  lastWifiRetry = millis();
  Serial.printf("Connecting to Wi-Fi: %s\n", WIFI_SSID);
}

void updateWifiState(unsigned long now) {
  const bool connectedNow = WiFi.status() == WL_CONNECTED;

  if (connectedNow && !wifiConnected) {
    wifiConnected = true;
    Serial.printf("Wi-Fi connected, IP: %s\n", WiFi.localIP().toString().c_str());
    initializeClock();
    lastOfflineSyncAttempt = now;
    syncOfflineData();
    return;
  }

  if (!connectedNow && wifiConnected) {
    wifiConnected = false;
    Serial.println("Wi-Fi disconnected; failed uploads will be buffered");
  }

  if (
      !connectedNow
      && runtimeConfigReady()
      && now - lastWifiRetry >= WIFI_RETRY_INTERVAL_MS
  ) {
    lastWifiRetry = now;
    Serial.println("Retrying Wi-Fi connection");
    WiFi.disconnect();
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  }
}

void initializeClock() {
  // Backend interprets timestamp strings as Beijing local time.
  configTime(8 * 3600, 0, "ntp.aliyun.com", "pool.ntp.org");
}

bool clockReady() {
  return time(nullptr) > 1700000000;
}

// ==================== Ambient light ====================
void scanI2cBus() {
  uint8_t deviceCount = 0;
  Serial.println("Scanning I2C bus...");

  for (uint8_t address = 1; address < 127; ++address) {
    Wire.beginTransmission(address);
    const uint8_t result = Wire.endTransmission();
    if (result == 0) {
      Serial.printf("I2C device found at 0x%02X\n", address);
      ++deviceCount;
    }
  }

  if (deviceCount == 0) {
    Serial.println("No I2C devices found");
  } else {
    Serial.printf("I2C scan complete: %u device(s)\n", deviceCount);
  }
}

bool i2cAddressPresent(uint8_t address) {
  Wire.beginTransmission(address);
  return Wire.endTransmission() == 0;
}

bool initializeLightSensor() {
  lastBh1750InitAttempt = millis();
  const uint8_t candidateAddresses[] = {
      BH1750_LOW_ADDRESS,
      BH1750_HIGH_ADDRESS,
  };

  for (const uint8_t address : candidateAddresses) {
    if (!i2cAddressPresent(address)) {
      continue;
    }

    if (
        lightSensor.begin(
            BH1750::CONTINUOUS_HIGH_RES_MODE,
            address
        )
    ) {
      activeBh1750Address = address;
      consecutiveBh1750Failures = 0;
      Serial.printf("BH1750 initialized at 0x%02X\n", address);
      return true;
    }

    Serial.printf("BH1750 responded at 0x%02X but initialization failed\n", address);
  }

  activeBh1750Address = 0;
  Serial.println("BH1750 not detected at 0x23 or 0x5C; retrying every 5 seconds");
  return false;
}

void addLuxSample(float reading) {
  luxSamples[luxSampleIndex] = reading;
  luxSampleIndex = (luxSampleIndex + 1) % LUX_FILTER_SIZE;
  if (luxSampleCount < LUX_FILTER_SIZE) {
    ++luxSampleCount;
  }
}

float filteredLux() {
  float sorted[LUX_FILTER_SIZE];
  for (size_t i = 0; i < luxSampleCount; ++i) {
    sorted[i] = luxSamples[i];
  }

  for (size_t i = 1; i < luxSampleCount; ++i) {
    const float value = sorted[i];
    size_t position = i;
    while (position > 0 && sorted[position - 1] > value) {
      sorted[position] = sorted[position - 1];
      --position;
    }
    sorted[position] = value;
  }

  const size_t middle = luxSampleCount / 2;
  if (luxSampleCount % 2 == 0) {
    return (sorted[middle - 1] + sorted[middle]) / 2.0F;
  }
  return sorted[middle];
}

void readSensors() {
  if (!lightSensorReady) {
    if (millis() - lastBh1750InitAttempt >= BH1750_RETRY_INTERVAL_MS) {
      lightSensorReady = initializeLightSensor();
    }
    return;
  }

  const float reading = lightSensor.readLightLevel();
  if (!isfinite(reading) || reading < 0) {
    ++consecutiveBh1750Failures;
    Serial.printf(
        "BH1750 invalid reading: %.2f; retaining %.1f lux\n",
        reading,
        lastValidAmbientLux
    );
    if (consecutiveBh1750Failures >= BH1750_MAX_READ_FAILURES) {
      Serial.println("BH1750 read failed repeatedly; switching to reconnect mode");
      lightSensorReady = false;
      activeBh1750Address = 0;
      lastBh1750InitAttempt = millis();
    }
    return;
  }

  consecutiveBh1750Failures = 0;
  addLuxSample(reading);
  ambientLux = filteredLux();
  lastValidAmbientLux = ambientLux;
  lightReadingValid = true;
  Serial.printf(
      "Ambient light: %.1f lux (raw %.1f, samples %u)\n",
      ambientLux,
      reading,
      static_cast<unsigned int>(luxSampleCount)
  );
}

bool uploadSensorData() {
  if (!lightReadingValid || luxSampleCount < LUX_FILTER_MIN_SAMPLES) {
    Serial.println("Ambient light upload skipped: filter not ready");
    return false;
  }

  JsonDocument document;
  document["deviceId"] = DEVICE_ID;
  document["ambientLight"] = static_cast<int>(lastValidAmbientLux);

  String payload;
  serializeJson(document, payload);

  if (!wifiConnected || !postJson("/api/sensor/light", payload)) {
    addOfflineSnapshot(lastValidAmbientLux);
    return false;
  }

  Serial.println("Ambient light upload succeeded");
  return true;
}

// ==================== OLED ====================
void updateOled(unsigned long now, bool force) {
  if (!oledReady) {
    return;
  }
  if (!force && now - lastOledRefresh < OLED_REFRESH_INTERVAL_MS) {
    return;
  }

  lastOledRefresh = now;
  drawOledStatus();
}

void drawOledStatus() {
  display.clearDisplay();
  display.setTextColor(SSD1306_WHITE);
  display.setTextSize(1);

  display.setCursor(0, 0);
  display.print("WiFi: ");
  display.println(wifiConnected ? "Online" : "Offline");

  display.setCursor(0, 14);
  display.print("Lux: ");
  if (lightReadingValid) {
    display.println(lastValidAmbientLux, 1);
  } else {
    display.println("Sensor Error");
  }

  display.setCursor(0, 28);
  display.print("Mode: ");
  display.println(currentMode);

  display.setCursor(0, 42);
  display.print("Buffer: ");
  display.print(static_cast<unsigned int>(offlineBufferCount));
  display.print("/");
  display.println(static_cast<unsigned int>(OFFLINE_BUFFER_CAPACITY));

  display.setCursor(0, 55);
  if (!lightSensorReady || activeBh1750Address == 0) {
    display.print("BH: Missing");
  } else if (wifiConnected) {
    display.print("IP: ");
    display.print(WiFi.localIP().toString());
  } else {
    display.printf("BH: 0x%02X", activeBh1750Address);
  }
  display.display();
}

// ==================== Backend light status ====================
void pollLightStatus() {
  HTTPClient http;
  http.setConnectTimeout(HTTP_TIMEOUT_MS);
  http.setTimeout(HTTP_TIMEOUT_MS);

  const String url = String(BACKEND_URL) + "/api/light/status";
  if (!http.begin(url)) {
    Serial.println("Light status request initialization failed");
    return;
  }

  const int httpCode = http.GET();
  const String response = httpCode > 0 ? http.getString() : "";
  http.end();

  if (httpCode != HTTP_CODE_OK) {
    Serial.printf("Light status request failed: HTTP %d\n", httpCode);
    return;
  }

  JsonDocument document;
  const DeserializationError error = deserializeJson(document, response);
  if (error) {
    Serial.printf("Light status JSON error: %s\n", error.c_str());
    return;
  }

  const int businessCode = document["code"] | -1;
  JsonObjectConst data = document["data"].as<JsonObjectConst>();
  if (businessCode != 0 || data.isNull()) {
    Serial.printf("Light status business error: %d\n", businessCode);
    return;
  }

  const String mode = data["mode"] | "";
  const int brightness = data["brightness"] | -1;
  const String color = data["color"] | "";
  const String effect = data["effect"] | "";

  if (
      mode == currentMode
      && brightness == currentBrightness
      && color == currentColor
      && effect == currentEffect
  ) {
    return;
  }

  setLightMode(mode, brightness, color, effect);
}

// ==================== LED control ====================
bool isValidMode(const String& mode) {
  return mode == "focus_white"
      || mode == "night_warm"
      || mode == "eye_care"
      || mode == "relax_breath"
      || mode == "alert_blink"
      || mode == "eco_dim";
}

bool isValidEffect(const String& effect) {
  return effect == "stable" || effect == "breathing" || effect == "blink";
}

bool parseHexColor(const String& hex, CRGB& color) {
  if (hex.length() != 7 || hex.charAt(0) != '#') {
    return false;
  }

  const String digits = hex.substring(1);
  char* end = nullptr;
  const long value = strtol(digits.c_str(), &end, 16);
  if (end == nullptr || *end != '\0') {
    return false;
  }

  color = CRGB(
      static_cast<uint8_t>((value >> 16) & 0xFF),
      static_cast<uint8_t>((value >> 8) & 0xFF),
      static_cast<uint8_t>(value & 0xFF)
  );
  return true;
}

CRGB defaultColorForMode(const String& mode) {
  if (mode == "night_warm") {
    return CRGB(255, 153, 51);
  }
  if (mode == "eye_care") {
    return CRGB(184, 216, 255);
  }
  if (mode == "relax_breath") {
    return CRGB(68, 136, 255);
  }
  if (mode == "alert_blink") {
    return CRGB(255, 68, 68);
  }
  return CRGB::White;
}

bool setLightMode(
    const String& mode,
    int brightness,
    const String& color,
    const String& effect
) {
  if (!isValidMode(mode)) {
    Serial.printf("Rejected unknown light mode: %s\n", mode.c_str());
    return false;
  }
  if (!isValidEffect(effect)) {
    Serial.printf("Rejected unknown light effect: %s\n", effect.c_str());
    return false;
  }
  if (brightness < 0 || brightness > 255) {
    Serial.printf("Rejected invalid brightness: %d\n", brightness);
    return false;
  }

  CRGB parsedColor;
  if (!parseHexColor(color, parsedColor)) {
    parsedColor = defaultColorForMode(mode);
    Serial.printf("Invalid color %s; using mode fallback\n", color.c_str());
  }

  const bool enteringAlert =
      mode == "alert_blink" && currentMode != "alert_blink";

  currentMode = mode;
  currentBrightness = brightness;
  currentColor = color;
  currentEffect = effect;
  currentBaseColor = parsedColor;
  breathingPhase = 0;
  blinkOn = true;
  lastEffectUpdate = 0;

  if (currentEffect == "stable") {
    renderStableLight();
  } else {
    FastLED.setBrightness(currentBrightness);
    fill_solid(leds, NUM_LEDS, currentBaseColor);
    FastLED.show();
  }

  Serial.printf(
      "Applied light: mode=%s brightness=%d color=%s effect=%s\n",
      currentMode.c_str(),
      currentBrightness,
      currentColor.c_str(),
      currentEffect.c_str()
  );
  if (enteringAlert) {
    startAlertBeep();
  }
  updateOled(millis(), true);
  return true;
}

void renderStableLight() {
  FastLED.setBrightness(currentBrightness);
  fill_solid(leds, NUM_LEDS, currentBaseColor);
  FastLED.show();
}

void updateEffects() {
  const unsigned long now = millis();

  if (currentEffect == "breathing" && now - lastEffectUpdate >= 30) {
    lastEffectUpdate = now;
    breathingPhase++;
    const uint8_t scale = map(sin8(breathingPhase), 0, 255, 35, 255);
    CRGB frameColor = currentBaseColor;
    frameColor.nscale8_video(scale);
    FastLED.setBrightness(currentBrightness);
    fill_solid(leds, NUM_LEDS, frameColor);
    FastLED.show();
    return;
  }

  if (currentEffect == "blink" && now - lastEffectUpdate >= 500) {
    lastEffectUpdate = now;
    blinkOn = !blinkOn;
    FastLED.setBrightness(currentBrightness);
    fill_solid(leds, NUM_LEDS, blinkOn ? currentBaseColor : CRGB::Black);
    FastLED.show();
  }
}

// ==================== Buzzer ====================
void startAlertBeep() {
  digitalWrite(BUZZER_PIN, HIGH);
  buzzerActive = true;
  buzzerStopAt = millis() + ALERT_BEEP_DURATION_MS;
  Serial.println("Buzzer alert started");
}

void updateBuzzer(unsigned long now) {
  if (
      buzzerActive
      && static_cast<long>(now - buzzerStopAt) >= 0
  ) {
    digitalWrite(BUZZER_PIN, LOW);
    buzzerActive = false;
    Serial.println("Buzzer alert stopped");
  }
}

// ==================== Offline buffering ====================
void addOfflineSnapshot(float lux) {
  const size_t writeIndex =
      (offlineBufferStart + offlineBufferCount) % OFFLINE_BUFFER_CAPACITY;
  const SensorSnapshot snapshot = {
      static_cast<uint16_t>(constrain(static_cast<int>(lux), 0, 65535)),
      clockReady() ? time(nullptr) : 0,
  };

  if (offlineBufferCount < OFFLINE_BUFFER_CAPACITY) {
    offlineBuffer[writeIndex] = snapshot;
    offlineBufferCount++;
  } else {
    offlineBuffer[offlineBufferStart] = snapshot;
    offlineBufferStart = (offlineBufferStart + 1) % OFFLINE_BUFFER_CAPACITY;
  }

  Serial.printf(
      "Buffered failed light upload (%u/%u)\n",
      static_cast<unsigned int>(offlineBufferCount),
      static_cast<unsigned int>(OFFLINE_BUFFER_CAPACITY)
  );
}

bool formatTimestamp(time_t timestamp, char* output, size_t outputSize) {
  if (timestamp <= 0) {
    return false;
  }

  struct tm timeInfo;
  localtime_r(&timestamp, &timeInfo);
  return strftime(output, outputSize, "%Y-%m-%d %H:%M:%S", &timeInfo) > 0;
}

void syncOfflineData() {
  if (!wifiConnected || offlineBufferCount == 0) {
    return;
  }
  if (!clockReady()) {
    Serial.println("Offline sync waiting for NTP time");
    return;
  }

  JsonDocument document;
  document["deviceId"] = DEVICE_ID;
  JsonArray records = document["records"].to<JsonArray>();

  for (size_t i = 0; i < offlineBufferCount; i++) {
    const size_t index = (offlineBufferStart + i) % OFFLINE_BUFFER_CAPACITY;
    SensorSnapshot& snapshot = offlineBuffer[index];
    if (snapshot.capturedAt <= 0) {
      snapshot.capturedAt = time(nullptr);
    }

    char timestamp[20];
    if (!formatTimestamp(snapshot.capturedAt, timestamp, sizeof(timestamp))) {
      continue;
    }

    JsonObject record = records.add<JsonObject>();
    record["ambientLight"] = snapshot.lux;
    record["timestamp"] = timestamp;
  }

  if (records.size() == 0) {
    return;
  }

  String payload;
  payload.reserve(records.size() * 72 + 64);
  serializeJson(document, payload);

  if (!postJson("/api/sensor/sync", payload)) {
    Serial.println("Offline sync failed; records retained");
    return;
  }

  Serial.printf(
      "Offline sync succeeded: %u records\n",
      static_cast<unsigned int>(records.size())
  );
  offlineBufferStart = 0;
  offlineBufferCount = 0;
}

// ==================== HTTP helpers ====================
bool isSuccessfulApiResponse(int httpCode, const String& response) {
  if (httpCode < 200 || httpCode >= 300) {
    return false;
  }

  JsonDocument document;
  const DeserializationError error = deserializeJson(document, response);
  if (error) {
    return false;
  }
  return (document["code"] | -1) == 0;
}

bool postJson(const String& path, const String& payload) {
  if (!wifiConnected) {
    return false;
  }

  HTTPClient http;
  http.setConnectTimeout(HTTP_TIMEOUT_MS);
  http.setTimeout(HTTP_TIMEOUT_MS);

  const String url = String(BACKEND_URL) + path;
  if (!http.begin(url)) {
    return false;
  }
  http.addHeader("Content-Type", "application/json");

  const int httpCode = http.POST(payload);
  const String response = httpCode > 0 ? http.getString() : "";
  http.end();

  if (!isSuccessfulApiResponse(httpCode, response)) {
    Serial.printf("POST %s failed: HTTP %d\n", path.c_str(), httpCode);
    return false;
  }
  return true;
}
