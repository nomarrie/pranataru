#include <Arduino.h>
#include <Wire.h>
#include <BH1750.h>
#include <Adafruit_BME280.h>
#include <string.h>

#define SOIL_PIN A0
#define SOIL_WATER_RAW 300
#define SOIL_DRY_RAW 700
#define SOIL_SAMPLE_COUNT 10

// Ambang deteksi probe sedang menancap di tanah (scan aktif):
// - <= 5 dianggap error short ke GND (bukan scan valid)
// - <= SOIL_SCAN_MAX_RAW berarti probe mendeteksi media tanah
// - > SOIL_SCAN_MAX_RAW berarti probe di udara bebas / tidak sedang scan
#define SOIL_SCAN_MIN_RAW 6
#define SOIL_SCAN_MAX_RAW 580

// Konfigurasi Buzzer di pin D8 Arduino Uno
#define BUZZER_PIN 8
#define BUZZER_IS_PASSIVE 0     // 0 = buzzer aktif (HIGH/LOW), 1 = buzzer pasif (tone)
#define BUZZER_ACTIVE_LOW 0     // 0 = HIGH bunyi, 1 = LOW bunyi (khusus modul active-low)
#define BUZZER_TONE_HZ 2200

#define BUZZER_BOOT_MS 300
#define BUZZER_SHUTDOWN_MS 500
#define BUZZER_SCAN_ON_MS 300
#define BUZZER_SCAN_INTERVAL_MS 800

#define SAMPLE_INTERVAL_MS 1000

BH1750 lightMeter;
Adafruit_BME280 bme;
bool lightReady = false;
bool bmeReady = false;
uint8_t bmeAddress = 0;

// Status buzzer & kontrol serial dari Raspberry Pi
bool forcedScanActive = false;
bool autoScanActive = false;
bool systemShuttingDown = false;
bool scanBeepCurrentlyOn = false;
unsigned long lastScanCycleMs = 0;
unsigned long lastSampleMs = 0;

char serialCmdBuf[48];
uint8_t serialCmdLen = 0;

void buzzerOn() {
  if (BUZZER_IS_PASSIVE) {
    tone(BUZZER_PIN, BUZZER_TONE_HZ);
  } else {
    digitalWrite(BUZZER_PIN, BUZZER_ACTIVE_LOW ? LOW : HIGH);
  }
}

void buzzerOff() {
  if (BUZZER_IS_PASSIVE) {
    noTone(BUZZER_PIN);
  } else {
    digitalWrite(BUZZER_PIN, BUZZER_ACTIVE_LOW ? HIGH : LOW);
  }
}

void buzzerBeepOnce(unsigned long durationMs) {
  buzzerOn();
  delay(durationMs);
  buzzerOff();
}

void updateScanBuzzer(unsigned long nowMs) {
  if (systemShuttingDown) {
    if (scanBeepCurrentlyOn) {
      buzzerOff();
      scanBeepCurrentlyOn = false;
    }
    return;
  }

  bool scanning = forcedScanActive || autoScanActive;
  if (!scanning) {
    if (scanBeepCurrentlyOn) {
      buzzerOff();
      scanBeepCurrentlyOn = false;
    }
    return;
  }

  unsigned long elapsed = nowMs - lastScanCycleMs;
  if (elapsed >= BUZZER_SCAN_INTERVAL_MS) {
    lastScanCycleMs = nowMs;
    buzzerOn();
    scanBeepCurrentlyOn = true;
  } else if (scanBeepCurrentlyOn && elapsed >= BUZZER_SCAN_ON_MS) {
    buzzerOff();
    scanBeepCurrentlyOn = false;
  }
}

void handleSerialCommand(const char* cmd) {
  if (strcmp(cmd, "CMD:SHUTDOWN") == 0) {
    forcedScanActive = false;
    autoScanActive = false;
    scanBeepCurrentlyOn = false;
    buzzerOff();
    if (!systemShuttingDown) {
      systemShuttingDown = true;
      buzzerBeepOnce(BUZZER_SHUTDOWN_MS);
    }
    Serial.println(F("[BUZZER] ACK SHUTDOWN"));
    return;
  }

  if (strcmp(cmd, "CMD:BOOT") == 0) {
    systemShuttingDown = false;
    buzzerBeepOnce(BUZZER_BOOT_MS);
    Serial.println(F("[BUZZER] ACK BOOT"));
    return;
  }

  if (strcmp(cmd, "CMD:SCAN_START") == 0) {
    systemShuttingDown = false;
    forcedScanActive = true;
    lastScanCycleMs = millis() - BUZZER_SCAN_INTERVAL_MS;  // langsung bunyi beep pertama
    Serial.println(F("[BUZZER] ACK SCAN_START"));
    return;
  }

  if (strcmp(cmd, "CMD:SCAN_STOP") == 0) {
    forcedScanActive = false;
    if (!autoScanActive && scanBeepCurrentlyOn) {
      buzzerOff();
      scanBeepCurrentlyOn = false;
    }
    Serial.println(F("[BUZZER] ACK SCAN_STOP"));
    return;
  }
}

void pollSerialCommands() {
  while (Serial.available() > 0) {
    char c = static_cast<char>(Serial.read());
    if (c == '\r') {
      continue;
    }
    if (c == '\n') {
      serialCmdBuf[serialCmdLen] = '\0';
      if (serialCmdLen > 0) {
        handleSerialCommand(serialCmdBuf);
      }
      serialCmdLen = 0;
    } else if (serialCmdLen < sizeof(serialCmdBuf) - 1) {
      serialCmdBuf[serialCmdLen++] = c;
    }
  }
}

void pulseStatusLed() {
  digitalWrite(LED_BUILTIN, HIGH);
  delay(40);
  digitalWrite(LED_BUILTIN, LOW);
}

int readSoilAverage() {
  long total = 0;

  for (int i = 0; i < SOIL_SAMPLE_COUNT; i++) {
    total += analogRead(SOIL_PIN);
    delay(5);
  }

  return total / SOIL_SAMPLE_COUNT;
}

int soilMoisturePercent(int raw) {
  int percent = map(raw, SOIL_DRY_RAW, SOIL_WATER_RAW, 0, 100);
  return constrain(percent, 0, 100);
}

bool isSoilScanning(int raw) {
  return raw >= SOIL_SCAN_MIN_RAW && raw <= SOIL_SCAN_MAX_RAW;
}

const char* soilStatus(int raw) {
  if (raw <= 5) {
    return "ERROR_GND";
  }

  if (raw >= 1018) {
    return "ERROR_VCC";
  }

  if (raw <= SOIL_WATER_RAW + 80) {
    return "BASAH";
  }

  if (raw >= SOIL_DRY_RAW - 80) {
    return "KERING";
  }

  return "LEMBAP";
}

void printSoilStatus(const char* status) {
  if (strcmp(status, "ERROR_GND") == 0) {
    Serial.println(F("ERROR: A0 short ke GND / sensor tidak benar"));
    return;
  }

  if (strcmp(status, "ERROR_VCC") == 0) {
    Serial.println(F("ERROR: A0 short ke VCC / sensor lepas"));
    return;
  }

  if (strcmp(status, "BASAH") == 0) {
    Serial.println(F("BASAH / kemungkinan di air"));
    return;
  }

  Serial.println(status);
}

void printJsonReading(int soilRaw, int soilPercent, const char* status, bool scanning, float lux) {
  Serial.print(F("JSON:{\"sensor_source\":\"arduino-soil-light\""));
  Serial.print(F(",\"soil_raw\":"));
  Serial.print(soilRaw);
  Serial.print(F(",\"soil_moisture_percent\":"));
  Serial.print(soilPercent);
  Serial.print(F(",\"soil_status\":\""));
  Serial.print(status);
  Serial.print(F("\""));
  Serial.print(F(",\"soil_scanning\":"));
  Serial.print(scanning ? F("true") : F("false"));
  Serial.print(F(",\"light_lux\":"));
  if (lux >= 0) {
    Serial.print(lux, 2);
  } else {
    Serial.print(F("null"));
  }
  Serial.print(F(",\"light_status\":\""));
  Serial.print(lux >= 0 ? F("OK") : F("ERROR"));
  Serial.print(F("\""));
  Serial.print(F(",\"temperature_c\":"));
  if (bmeReady) {
    Serial.print(bme.readTemperature(), 2);
  } else {
    Serial.print(F("null"));
  }
  Serial.print(F(",\"humidity_percent\":"));
  if (bmeReady) {
    Serial.print(bme.readHumidity(), 2);
  } else {
    Serial.print(F("null"));
  }
  Serial.print(F(",\"pressure_hpa\":"));
  if (bmeReady) {
    Serial.print(bme.readPressure() / 100.0F, 2);
  } else {
    Serial.print(F("null"));
  }
  Serial.print(F(",\"uptime_ms\":"));
  Serial.print(millis());
  Serial.println(F("}"));
}

void scanI2C() {
  Serial.println(F("I2C devices:"));

  bool found = false;
  for (uint8_t address = 1; address < 127; address++) {
    Wire.beginTransmission(address);
    if (Wire.endTransmission() == 0) {
      Serial.print(F(" - 0x"));
      if (address < 16) {
        Serial.print(F("0"));
      }
      Serial.println(address, HEX);
      found = true;
    }
  }

  if (!found) {
    Serial.println(F(" - tidak ada device terdeteksi"));
  }
}

float readLightLux() {
  if (!lightReady) {
    return -1;
  }

  float lux = lightMeter.readLightLevel();
  if (lux < 0) {
    delay(200);
    lux = lightMeter.readLightLevel();
  }

  return lux;
}

bool beginBME280() {
  const uint8_t addresses[] = {0x76, 0x77};

  for (uint8_t i = 0; i < sizeof(addresses); i++) {
    if (bme.begin(addresses[i], &Wire)) {
      bmeAddress = addresses[i];
      return true;
    }
  }

  return false;
}

void setup() {
  pinMode(LED_BUILTIN, OUTPUT);
  digitalWrite(LED_BUILTIN, LOW);

  pinMode(BUZZER_PIN, OUTPUT);
  buzzerOff();

  Serial.begin(9600);
  delay(1000);

  // Beep 1x saat alat baru hidup
  buzzerBeepOnce(BUZZER_BOOT_MS);

  Serial.println(F("=== Sensor Test ==="));
  Serial.println(F("Buzzer aktif di pin D8 (boot: beep 1x, scan tanah: beep berkala, mati: beep 1x)"));

  Wire.begin();
  Wire.setClock(100000);
  delay(200);
  scanI2C();

  Serial.println(F("Soil sensor: analog-only, tidak punya chip ID; dicek dari nilai A0."));
  Serial.print(F("Kalibrasi soil: air="));
  Serial.print(SOIL_WATER_RAW);
  Serial.print(F(", kering="));
  Serial.print(SOIL_DRY_RAW);
  Serial.print(F(", ambang scan <= "));
  Serial.println(SOIL_SCAN_MAX_RAW);

  lightReady = lightMeter.begin(BH1750::CONTINUOUS_HIGH_RES_MODE);
  if (lightReady) {
    Serial.println(F("[OK] GY-302 / BH1750 terdeteksi"));
    delay(200);
  } else {
    Serial.println(F("[ERROR] GY-302 / BH1750 TIDAK terdeteksi"));
  }

  bmeReady = beginBME280();
  if (bmeReady) {
    Serial.print(F("[OK] BME280 terdeteksi di 0x"));
    Serial.println(bmeAddress, HEX);
  } else {
    Serial.println(F("[ERROR] BME280 TIDAK terdeteksi di 0x76/0x77"));
  }

  Serial.println();
  lastSampleMs = millis() - SAMPLE_INTERVAL_MS;
}

void loop() {
  pollSerialCommands();
  unsigned long nowMs = millis();

  if (nowMs - lastSampleMs >= SAMPLE_INTERVAL_MS) {
    lastSampleMs = nowMs;

    int soilRaw = readSoilAverage();
    int soilPercent = soilMoisturePercent(soilRaw);
    const char* soilStatusText = soilStatus(soilRaw);
    bool wasScanning = forcedScanActive || autoScanActive;
    autoScanActive = !systemShuttingDown && isSoilScanning(soilRaw);
    bool scanningNow = !systemShuttingDown && (forcedScanActive || autoScanActive);
    if (scanningNow && !wasScanning) {
      // Mulai beep pertama segera saat probe menyentuh tanah
      lastScanCycleMs = millis() - BUZZER_SCAN_INTERVAL_MS;
    }

    float lux = readLightLux();

    Serial.println(F("--------------------------------------"));

    Serial.print(F("Soil Raw    : "));
    Serial.println(soilRaw);

    Serial.print(F("Soil Moist  : "));
    Serial.print(soilPercent);
    Serial.println(F(" %"));

    Serial.print(F("Soil Status : "));
    printSoilStatus(soilStatusText);

    Serial.print(F("Soil Scan   : "));
    Serial.println(scanningNow ? F("AKTIF (beep)") : F("IDLE"));

    Serial.print(F("Cahaya      : "));
    if (lux >= 0) {
      Serial.print(lux);
    } else {
      Serial.print(F("ERROR"));
    }
    Serial.println(F(" lux"));

    Serial.print(F("Suhu        : "));
    if (bmeReady) {
      Serial.print(bme.readTemperature());
      Serial.println(F(" C"));
    } else {
      Serial.println(F("ERROR"));
    }

    Serial.print(F("Kelembapan  : "));
    if (bmeReady) {
      Serial.print(bme.readHumidity());
      Serial.println(F(" %"));
    } else {
      Serial.println(F("ERROR"));
    }

    Serial.print(F("Tekanan     : "));
    if (bmeReady) {
      Serial.print(bme.readPressure() / 100.0F);
      Serial.println(F(" hPa"));
    } else {
      Serial.println(F("ERROR"));
    }

    printJsonReading(soilRaw, soilPercent, soilStatusText, scanningNow, lux);
    pulseStatusLed();
  }

  updateScanBuzzer(millis());
  delay(10);
}
