// Sorting-bin controller. Camera commands arrive only through the separate Python UI.
// Four 5 V 28BYJ-48 motors: each has its own ULN2003 driver and motor plug.
// Flap 1, driver A: IN1..IN4 -> D8,D9,D10,D11.
// Flap 1, driver B: IN1..IN4 -> D11,D10,D9,D8 (opposite shaft rotation).
// Flap 2, driver A: IN1..IN4 -> D4,D5,D6,D7.
// Flap 2, driver B: IN1..IN4 -> D7,D6,D5,D4 (opposite shaft rotation).
// Each flap's two drivers share only Arduino input signals, never outputs.
// All four drivers use an external 5 V supply; share its GND with Arduino.
// Test both shafts of each flap uncoupled before connecting them mechanically.
// At every reset the current shaft positions are ASSUMED to be 0 degrees.
// Traffic light (common GND, built-in resistors): red D2, yellow D3, green D12.
// 16x2 I2C LCD: SDA A4, SCL A5, GND GND, VCC 5V if the module is 5V-rated.

#include <Wire.h>
#include <hd44780.h>
#include <hd44780ioClass/hd44780_I2Cexp.h>

const long STEPS_PER_REV = 2048;  // nominal 28BYJ-48 full-step output revolution
const int HOLD_MS = 1000;
const int FLAP2_ANGLE = 30;        // change sign if opening direction is reversed
const int NUDGE_STEPS = 10;
const int FLAP1_LIMIT = 90;
const int FLAP2_LIMIT = 30;
const unsigned long POSITION_INTERVAL_MS = 80;
const unsigned long STARTUP_MS = 10000;
const unsigned long DOT_INTERVAL_MS = 400;
const byte LED_RED = 2;
const byte LED_YELLOW = 3;
const byte LED_GREEN = 12;
const byte LCD_COLS = 16;
const byte LCD_ROWS = 2;

// Larger delay means lower speed; tune only after an unloaded direction test.
const long START_DELAY_US = 8000;
const long RUN_DELAY_US = 4000;
const long RAMP_STEPS = 80;

const byte SEQ[4][4] = {
  {1, 1, 0, 0},
  {0, 1, 1, 0},
  {0, 0, 1, 1},
  {1, 0, 0, 1}
};

struct Motor {
  byte pins[4];
  byte phase;
  long currentStep;
};

Motor m1 = {{8, 9, 10, 11}, 0, 0};
Motor m2 = {{4, 5, 6, 7}, 0, 0};
hd44780_I2Cexp lcd;  // detects common I2C backpack address and pin mapping
bool lcdReady = false;
bool stopRequested = false;
unsigned long lastPositionMs = 0;
unsigned long startupMs = 0;
unsigned long lastDotFrame = ~0UL;
bool starting = true;

enum IndicatorState { IDLE, ANALYSIS, MOVING, OPEN, TOO_MUCH, FAULT };

void showStartingFrame(byte dots) {
  digitalWrite(LED_RED, HIGH);
  digitalWrite(LED_YELLOW, LOW);
  digitalWrite(LED_GREEN, LOW);
  if (!lcdReady) return;
  lcd.setCursor(0, 0);
  lcd.print(F("Starting"));
  for (byte i = 0; i < 3; i++) lcd.print(i < dots ? '.' : ' ');
  lcd.print(F("    "));
  lcd.setCursor(0, 1);
  lcd.print(F("Please wait     "));
}

void showState(IndicatorState state, const __FlashStringHelper *label) {
  digitalWrite(LED_RED, (state == MOVING || state == OPEN || state == TOO_MUCH || state == FAULT) ? HIGH : LOW);
  digitalWrite(LED_YELLOW, state == ANALYSIS ? HIGH : LOW);
  digitalWrite(LED_GREEN, state == IDLE ? HIGH : LOW);
  if (!lcdReady) return;

  // LCD writes occur only between movements, so I2C does not slow motor steps.
  for (byte row = 0; row < LCD_ROWS; row++) {
    lcd.setCursor(0, row);
    for (byte col = 0; col < LCD_COLS; col++) lcd.write(' ');
  }
  lcd.setCursor(0, 0);
  lcd.print(label);
  lcd.setCursor(0, 1);
  if (state == MOVING) {
    lcd.print(F("PLEASE WAIT"));
    return;
  }
  if (state == ANALYSIS) {
    lcd.print(F("BEING ANALYSED"));
    return;
  }
  if (state == TOO_MUCH) {
    lcd.print(F("ONE ITEM ONLY"));
    return;
  }
  lcd.print(F("F1:"));
  long angle1 = m1.currentStep * 360L / STEPS_PER_REV;
  long angle2 = m2.currentStep * 360L / STEPS_PER_REV;
  if (angle1 >= 0) lcd.print('+');
  lcd.print(angle1);
  lcd.print(F(" F2:"));
  if (angle2 >= 0) lcd.print('+');
  lcd.print(angle2);
}

long angleToSteps(int angle) {
  return (long)angle * STEPS_PER_REV / 360;
}

void applyPhase(Motor &m) {
  for (byte i = 0; i < 4; i++) digitalWrite(m.pins[i], SEQ[m.phase][i]);
}

void releaseMotor(Motor &m) {
  for (byte i = 0; i < 4; i++) digitalWrite(m.pins[i], LOW);
}

void publishPosition(bool force = false) {
  unsigned long now = millis();
  if (!force && now - lastPositionMs < POSITION_INTERVAL_MS) return;
  Serial.print(F("POS "));
  Serial.print(m1.currentStep);
  Serial.print(' ');
  Serial.println(m2.currentStep);
  lastPositionMs = now;
}

// During a move, only ! is accepted. Other queued commands are discarded.
void pollStop() {
  while (Serial.available() > 0) {
    if (Serial.read() == '!') stopRequested = true;
  }
}

void stepOnce(Motor &m, int dir) {
  m.phase = (m.phase + dir + 4) % 4;
  applyPhase(m);
  m.currentStep += dir;
}

long stepDelay(long index, long total) {
  long fromEdge = min(index, total - 1 - index);
  if (fromEdge >= RAMP_STEPS) return RUN_DELAY_US;
  return START_DELAY_US - (START_DELAY_US - RUN_DELAY_US) * fromEdge / RAMP_STEPS;
}

bool moveSteps(Motor &m, long delta) {
  if (delta == 0) return true;
  applyPhase(m);
  int dir = delta > 0 ? 1 : -1;
  long total = abs(delta);
  for (long i = 0; i < total; i++) {
    pollStop();
    if (stopRequested) return false;
    stepOnce(m, dir);
    publishPosition();
    delayMicroseconds(stepDelay(i, total));
  }
  return true;
}

bool moveToAngle(Motor &m, int angle) {
  return moveSteps(m, angleToSteps(angle) - m.currentStep);
}

bool manualMove(Motor &m, int angle) {
  showState(MOVING, F("MANUAL MOVE"));
  return moveToAngle(m, angle);
}

bool manualNudge(Motor &m, long delta) {
  showState(MOVING, F("MANUAL STEP"));
  return moveSteps(m, delta);
}

// Interleave steps so both flaps start and finish together.
bool moveBoth(int angle1, int angle2) {
  long d1 = angleToSteps(angle1) - m1.currentStep;
  long d2 = angleToSteps(angle2) - m2.currentStep;
  long n1 = abs(d1), n2 = abs(d2);
  long total = max(n1, n2);
  if (total == 0) return true;
  if (n1 > 0) applyPhase(m1);
  if (n2 > 0) applyPhase(m2);
  long done1 = 0, done2 = 0;
  for (long i = 0; i < total; i++) {
    pollStop();
    if (stopRequested) return false;
    if (done1 < (i + 1) * n1 / total) {
      stepOnce(m1, d1 > 0 ? 1 : -1);
      done1++;
    }
    if (done2 < (i + 1) * n2 / total) {
      stepOnce(m2, d2 > 0 ? 1 : -1);
      done2++;
    }
    publishPosition();
    delayMicroseconds(stepDelay(i, total));
  }
  return true;
}

bool holdOpen() {
  unsigned long start = millis();
  while (millis() - start < HOLD_MS) {
    pollStop();
    if (stopRequested) return false;
    delay(5);
  }
  return true;
}

void finishCommand(bool completed) {
  if (m2.currentStep == 0) releaseMotor(m2);
  if (!completed) showState(FAULT, F("STOPPED"));
  else if (atHome()) showState(IDLE, F("READY"));
  else showState(OPEN, F("FLAP OPEN"));
  publishPosition(true);
  Serial.println(completed ? F("DONE") : F("STOPPED"));
}

bool atHome() {
  return m1.currentStep == 0 && m2.currentStep == 0;
}

void reject(const __FlashStringHelper *reason) {
  showState(FAULT, reason);
  Serial.print(F("ERROR "));
  Serial.println(reason);
  publishPosition(true);
  Serial.println(F("DONE"));
}

void setup() {
  for (byte i = 0; i < 4; i++) {
    pinMode(m1.pins[i], OUTPUT);
    pinMode(m2.pins[i], OUTPUT);
  }
  pinMode(LED_RED, OUTPUT);
  pinMode(LED_YELLOW, OUTPUT);
  pinMode(LED_GREEN, OUTPUT);
  digitalWrite(LED_RED, HIGH);
  applyPhase(m1);    // flap 1 keeps holding at its assumed zero
  releaseMotor(m2);  // flap 2 has no holding torque at zero
  Serial.begin(9600);
  Wire.setWireTimeout(25000, true);
  int lcdStatus = lcd.begin(LCD_COLS, LCD_ROWS);
  lcdReady = (lcdStatus == 0);
  if (!lcdReady) {
    Serial.print(F("WARN LCD_NOT_FOUND "));
    Serial.println(lcdStatus);
  }
  startupMs = millis();
  showStartingFrame(0);
  Serial.println(F("STARTING"));
  publishPosition(true);
}

void loop() {
  if (starting) {
    unsigned long elapsed = millis() - startupMs;
    if (elapsed >= STARTUP_MS) {
      starting = false;
      showState(IDLE, F("READY"));
      Serial.println(F("READY"));
      publishPosition(true);
    } else {
      unsigned long frame = elapsed / DOT_INTERVAL_MS;
      if (frame != lastDotFrame) {
        showStartingFrame(frame % 4);
        lastDotFrame = frame;
      }
      while (Serial.available() > 0) {
        if (Serial.read() == '?') Serial.println(F("STARTING"));
      }
      return;
    }
  }
  if (Serial.available() == 0) return;
  char c = Serial.read();
  if (c == '\n' || c == '\r') return;
  if (c == '?') {
    Serial.println(F("READY"));
    publishPosition(true);
    return;
  }
  if (c == '!') {
    showState(FAULT, F("STOPPED"));
    publishPosition(true);
    Serial.println(F("STOPPED"));
    return;
  }

  stopRequested = false;
  bool completed = true;
  switch (c) {
    case 'Y': case 'y':
    case 'I': case 'i':
    case 'T': case 't':
    case 'E': case 'e':
      if (!atHome()) { reject(F("NOT_HOME")); return; }
      if (c == 'Y' || c == 'y') showState(ANALYSIS, F("TRASH IS"));
      else if (c == 'T' || c == 't') showState(TOO_MUCH, F("TOO MUCH TRASH"));
      else if (c == 'E' || c == 'e') showState(FAULT, F("CHECK WASTE"));
      else showState(IDLE, F("READY"));
      publishPosition(true);
      Serial.println(F("DONE"));
      return;
    case 'P': case 'p':
    case 'G': case 'g':
    case 'R': case 'r':
      if (!atHome()) { reject(F("NOT_HOME")); return; }
      Serial.println(F("BUSY"));
      if (c == 'P' || c == 'p') {
        showState(MOVING, F("SORTING PAPER"));
        completed = moveBoth(90, FLAP2_ANGLE) && holdOpen() && moveBoth(0, 0);
      } else {
        int angle = (c == 'G' || c == 'g') ? 90 : -90;
        showState(MOVING, (c == 'G' || c == 'g') ? F("SORTING GENERAL") : F("SORTING RECYCLE"));
        completed = moveToAngle(m1, angle) && holdOpen() && moveToAngle(m1, 0);
      }
      break;
    case '1': completed = manualMove(m1, 90); break;
    case '2': completed = manualMove(m1, -90); break;
    case '0': completed = manualMove(m1, 0); break;
    case '3': case 'C': case 'c': completed = manualMove(m2, FLAP2_ANGLE); break;
    case '4': case 'D': case 'd': completed = manualMove(m2, 0); break;
    case 'A': case 'a':
    case 'B': case 'b': {
      int angle = (c == 'A' || c == 'a') ? 90 : -90;
      showState(MOVING, F("MANUAL TEST"));
      completed = moveToAngle(m1, angle) && holdOpen() && moveToAngle(m1, 0);
      break;
    }
    case '+': case '-': {
      long target = m1.currentStep + (c == '+' ? NUDGE_STEPS : -NUDGE_STEPS);
      if (abs(target) > angleToSteps(FLAP1_LIMIT)) { reject(F("FLAP1_LIMIT")); return; }
      completed = manualNudge(m1, target - m1.currentStep);
      break;
    }
    case '>': case '<': {
      long target = m2.currentStep + (c == '>' ? NUDGE_STEPS : -NUDGE_STEPS);
      if (abs(target) > angleToSteps(FLAP2_LIMIT)) { reject(F("FLAP2_LIMIT")); return; }
      completed = manualNudge(m2, target - m2.currentStep);
      break;
    }
    case 'Z': case 'z': m1.currentStep = 0; break;
    case 'X': case 'x': m2.currentStep = 0; break;
    default: reject(F("UNKNOWN_COMMAND")); return;
  }
  finishCommand(completed);
}
