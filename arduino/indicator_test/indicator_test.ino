// Bench test for the 16x2 I2C LCD and common-GND traffic-light module.
// Motor pins D4-D11 are deliberately untouched. Disconnect motor drivers.
// LCD: SDA A4, SCL A5, VCC 5V if rated for 5V, GND GND.
// Traffic light: red D2, yellow D3, green D12, common GND to GND.

#include <Wire.h>
#include <hd44780.h>
#include <hd44780ioClass/hd44780_I2Cexp.h>

const byte LED_RED = 2;
const byte LED_YELLOW = 3;
const byte LED_GREEN = 12;
const unsigned long PHASE_MS = 2000;

hd44780_I2Cexp lcd;
bool lcdReady = false;

void setPhase(byte phase) {
  digitalWrite(LED_RED, phase == 2 ? HIGH : LOW);
  digitalWrite(LED_YELLOW, phase == 1 ? HIGH : LOW);
  digitalWrite(LED_GREEN, phase == 0 ? HIGH : LOW);

  const __FlashStringHelper *name;
  if (phase == 0) name = F("GRUEN BEREIT");
  else if (phase == 1) name = F("GELB ANALYSE");
  else name = F("ROT WARTEN");

  Serial.print(F("PHASE "));
  Serial.println(name);
  if (lcdReady) {
    lcd.setCursor(0, 0);
    lcd.print(F("LCD/AMPEL TEST  "));
    lcd.setCursor(0, 1);
    lcd.print(F("                "));
    lcd.setCursor(0, 1);
    lcd.print(name);
  }
}

void setup() {
  pinMode(LED_RED, OUTPUT);
  pinMode(LED_YELLOW, OUTPUT);
  pinMode(LED_GREEN, OUTPUT);
  digitalWrite(LED_RED, LOW);
  digitalWrite(LED_YELLOW, LOW);
  digitalWrite(LED_GREEN, LOW);

  Serial.begin(9600);
  Serial.println(F("BOOT LCD/AMPEL TEST"));
  // Keep a miswired or disconnected I2C bus from blocking the test forever.
  Wire.setWireTimeout(25000, true);
  int status = lcd.begin(16, 2);
  lcdReady = (status == 0);
  if (lcdReady) {
    Serial.print(F("LCD_OK I2C=0x"));
    Serial.println(lcd.getProp(hd44780_I2Cexp::Prop_addr), HEX);
  } else {
    Serial.print(F("LCD_ERROR "));
    Serial.println(status);
  }
}

void loop() {
  static byte phase = 0;
  setPhase(phase);
  delay(PHASE_MS);
  phase = (phase + 1) % 3;
}
