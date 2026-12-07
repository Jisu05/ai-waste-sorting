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
// Motor diagnosis: L / K = slow LED phase check of flap 1 / flap 2 (4 steps out and back),
// V = cycle the speed preset (V1 slow, V2 default, V3 previous firmware speed).
// W<hex> / U<hex> = set flap 1 / flap 2 pins directly for the coil check UI; W- / U- restore.
// H = search the flap 1 zero with the HW-870 sensor on A0 (prints HOME <drift steps>).

#include <Wire.h>
#include <hd44780.h>
#include <hd44780ioClass/hd44780_I2Cexp.h>

const long STEPS_PER_REV = 2048;  // nominal 28BYJ-48 full-step output revolution
const int HOLD_MS = 1000;
const int FLAP2_ANGLE = 50;        // opening target; rotation sense is set per motor below
const long FLAP2_LEAD_PERCENT = 80;  // Paper: flap 1 starts once flap 2 has done this share
// Flap 1 reference: HW-870 (TCRT5000) looking at the flap's end face at 0 degrees.
const byte HOME1_PIN = A0;             // module DO; VCC 5V, GND GND
const byte HOME_ACTIVE = LOW;          // module output while the end face is in front
const int HOME_SEARCH_DEG = 15;        // search window around the assumed zero
const int HOME_MAX_BAND_DEG = 12;      // a wider "seen" band means the sensor is misadjusted
const long HOME_APPROACH_STEPS = 30;   // final approach to 0 always from the minus side
const unsigned long HOME_STEP_US = 12500;  // 80 steps/s, constant while searching
const bool AUTO_HOME_FLAP1 = false;    // re-home after every sorting route once verified
enum HomeResult { HOME_OK, HOME_STOPPED, HOME_NOT_FOUND };  // here: before generated prototypes
const int NUDGE_STEPS = 10;
const int FLAP1_ANGLE = 80;        // tilt for Paper/General/Recycling and the +/- buttons
const int FLAP1_LIMIT = 90;        // software limit for small manual steps
const int FLAP2_LIMIT = 50;
const unsigned long POSITION_INTERVAL_MS = 80;
const unsigned long STARTUP_MS = 10000;
const unsigned long DOT_INTERVAL_MS = 400;
const byte LED_RED = 2;
const byte LED_YELLOW = 3;
const byte LED_GREEN = 12;
const byte LCD_COLS = 16;
const byte LCD_ROWS = 2;

// Speeds are full steps per second (2048 per output revolution). A 28BYJ-48 has more
// torque at lower speed, so the default cruise speed is below the previous 250 steps/s.
struct SpeedPreset {
  unsigned int startSps;  // first and last step of every move
  unsigned int runSps;    // cruise speed after the ramp
};
const SpeedPreset SPEEDS[] = {
  {80, 120},   // V1: slow, largest torque reserve for tests under load
  {100, 200},  // V2: default, 90 degrees in about 2.8 s
  {125, 250},  // V3: previous firmware (8000 -> 4000 us per step)
};
const byte SPEED_COUNT = sizeof(SPEEDS) / sizeof(SPEEDS[0]);
const byte DEFAULT_SPEED = 1;
const long RAMP_STEPS = 80;
const unsigned long SETTLE_US = 30000;  // hold the phase before the first step of a move
const long PHASE_CHECK_STEPS = 4;
const unsigned long PHASE_CHECK_US = 3000000;  // 3 s per state: time to compare both boards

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
  int8_t sense;  // -1 turns the shafts the other way for the same step count
};

Motor m1 = {{8, 9, 10, 11}, 0, 0, -1};  // reversed on 7 Dec: Paper/General tipped the wrong way
Motor m2 = {{4, 5, 6, 7}, 0, 0, -1};  // reversed on 7 Dec: flap 2 must open the other way
hd44780_I2Cexp lcd;  // detects common I2C backpack address and pin mapping
bool lcdReady = false;
bool stopRequested = false;
byte speedIndex = DEFAULT_SPEED;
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
  m.phase = (m.phase + dir * m.sense + 4) % 4;
  applyPhase(m);
  m.currentStep += dir;
}

// Busy-wait for a micros() deadline while still accepting the stop command.
bool waitUntil(unsigned long deadline) {
  while ((long)(deadline - micros()) > 0) {
    pollStop();
    if (stopRequested) return false;
  }
  return true;
}

// Lock the rotors onto their current phase before stepping. A released motor may have
// drifted; stepping right after power-up can lose or reverse the first step.
bool settle() {
  return waitUntil(micros() + SETTLE_US);
}

// Constant acceleration: speed grows with the square root of the distance from the
// nearer end of the move, so start and stop are equally gentle.
unsigned long stepPeriodUs(long index, long total) {
  const SpeedPreset &s = SPEEDS[speedIndex];
  long fromEdge = min(index, total - 1 - index);
  if (fromEdge >= RAMP_STEPS) return 1000000UL / s.runSps;
  float v0 = s.startSps;
  float v1 = s.runSps;
  float v = sqrt(v0 * v0 + (v1 * v1 - v0 * v0) * fromEdge / RAMP_STEPS);
  return (unsigned long)(1000000.0 / v);
}

// Each step period is measured from the actual previous step, so serial output or a
// late wake-up can never produce a burst of fast catch-up steps.
bool moveSteps(Motor &m, long delta) {
  if (delta == 0) return true;
  applyPhase(m);
  if (!settle()) return false;
  int dir = delta > 0 ? 1 : -1;
  long total = abs(delta);
  unsigned long nextStep = micros();
  for (long i = 0; i < total; i++) {
    if (!waitUntil(nextStep)) return false;
    nextStep = micros();
    stepOnce(m, dir);
    nextStep += stepPeriodUs(i, total);
    publishPosition();
  }
  return waitUntil(nextStep);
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
  if (!settle()) return false;
  long done1 = 0, done2 = 0;
  unsigned long nextStep = micros();
  for (long i = 0; i < total; i++) {
    if (!waitUntil(nextStep)) return false;
    nextStep = micros();
    if (done1 < (i + 1) * n1 / total) {
      stepOnce(m1, d1 > 0 ? 1 : -1);
      done1++;
    }
    if (done2 < (i + 1) * n2 / total) {
      stepOnce(m2, d2 > 0 ? 1 : -1);
      done2++;
    }
    nextStep += stepPeriodUs(i, total);
    publishPosition();
  }
  return waitUntil(nextStep);
}

// Moves two flaps with independent ramps. `follow` starts only after `lead` has completed
// leadPercent of its steps (100 = one after the other), so flap 2 is set before flap 1 tips.
bool moveStaggered(Motor &lead, int leadAngle, Motor &follow, int followAngle, long leadPercent) {
  long dl = angleToSteps(leadAngle) - lead.currentStep;
  long df = angleToSteps(followAngle) - follow.currentStep;
  long nl = abs(dl), nf = abs(df);
  if (nl == 0 && nf == 0) return true;
  if (nl > 0) applyPhase(lead);
  if (nf > 0) applyPhase(follow);
  if (!settle()) return false;
  long followAfter = nl * leadPercent / 100;
  long il = 0, iff = 0;
  bool followStarted = followAfter == 0;
  unsigned long nextL = micros(), nextF = nextL;
  while (il < nl || iff < nf) {
    pollStop();
    if (stopRequested) return false;
    if (il < nl && (long)(micros() - nextL) >= 0) {
      nextL = micros();
      stepOnce(lead, dl > 0 ? 1 : -1);
      nextL += stepPeriodUs(il, nl);
      il++;
      publishPosition();
    }
    if (!followStarted && il >= followAfter) {
      followStarted = true;
      nextF = micros();
    }
    if (followStarted && iff < nf && (long)(micros() - nextF) >= 0) {
      nextF = micros();
      stepOnce(follow, df > 0 ? 1 : -1);
      nextF += stepPeriodUs(iff, nf);
      iff++;
      publishPosition();
    }
  }
  return waitUntil(nextL) && waitUntil(nextF);
}

bool homeSensorActive() {
  return digitalRead(HOME1_PIN) == HOME_ACTIVE;
}

// Sweeps flap 1 from -window to +window at constant slow speed, finds where the sensor
// turns on and off (two equal readings in a row) and makes the middle of that band 0.
// Sweep and final approach both run in the plus direction, so gear backlash is the same.
HomeResult homeFlap1() {
  long window = angleToSteps(HOME_SEARCH_DEG);
  if (!moveSteps(m1, -window - m1.currentStep)) return HOME_STOPPED;
  bool startedInBand = homeSensorActive();  // band cut off at the window edge: ignore it
  bool inBand = false;
  byte run = 0;
  long entry = 0, exit = 0;
  bool found = false;
  while (m1.currentStep < window && !found) {
    unsigned long next = micros() + HOME_STEP_US;
    stepOnce(m1, 1);
    publishPosition();
    if (!waitUntil(next)) return HOME_STOPPED;
    bool active = homeSensorActive();
    if (startedInBand) {
      if (!active) startedInBand = false;
      continue;
    }
    run = (active != inBand) ? run + 1 : 0;
    if (run >= 2) {  // state changed for two steps: it changed at the first of them
      run = 0;
      inBand = active;
      if (inBand) entry = m1.currentStep - 1;
      else { exit = m1.currentStep - 1; found = true; }
    }
  }
  if (!found || exit - entry > angleToSteps(HOME_MAX_BAND_DEG)) {
    moveToAngle(m1, 0);
    return stopRequested ? HOME_STOPPED : HOME_NOT_FOUND;
  }
  long center = (entry + exit - 1) / 2;  // last "seen" step is exit - 1
  m1.currentStep -= center;
  Serial.print(F("HOME "));
  Serial.println(-center);  // drift in steps; + = flap 1 stood on the plus side of the true zero
  if (!moveSteps(m1, -HOME_APPROACH_STEPS - m1.currentStep)) return HOME_STOPPED;
  return moveSteps(m1, -m1.currentStep) ? HOME_OK : HOME_STOPPED;
}

// Driver A gets the flap's pins as IN1..IN4, driver B in reverse order (PINOUT.md).
// Prints which IN LEDs must be lit on each board, e.g. "PHASE 1 +1 A=-23- B=-23-".
void reportPhase(char flap, const Motor &m) {
  Serial.print(F("PHASE "));
  Serial.print(flap);
  Serial.print(' ');
  if (m.currentStep >= 0) Serial.print('+');
  Serial.print(m.currentStep);
  Serial.print(F(" A="));
  for (byte i = 0; i < 4; i++) Serial.print(SEQ[m.phase][i] ? (char)('1' + i) : '-');
  Serial.print(F(" B="));
  for (byte i = 0; i < 4; i++) Serial.print(SEQ[m.phase][3 - i] ? (char)('1' + i) : '-');
  Serial.println();
}

// Very slow out-and-back move so the ULN2003 LEDs and each motor's single steps can be
// observed. Every board must always show two NEIGHBOURING LEDs (1+2, 2+3, 3+4, 4+1).
bool phaseCheck(Motor &m, char flap) {
  showState(MOVING, F("LED CHECK"));
  applyPhase(m);
  if (!settle()) return false;
  reportPhase(flap, m);
  for (long i = 0; i < 2 * PHASE_CHECK_STEPS; i++) {
    if (!waitUntil(micros() + PHASE_CHECK_US)) return false;
    stepOnce(m, i < PHASE_CHECK_STEPS ? 1 : -1);
    reportPhase(flap, m);
    publishPosition(true);
  }
  return waitUntil(micros() + PHASE_CHECK_US);
}

void reportSpeed() {
  Serial.print(F("SPEED V"));
  Serial.print(speedIndex + 1);
  Serial.print(' ');
  Serial.println(SPEEDS[speedIndex].runSps);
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

int readArgument() {
  unsigned long start = millis();
  while (millis() - start < 1000) {
    int c = Serial.read();
    if (c >= 0) return c;
  }
  return -1;
}

// Coil check: W<hex> / U<hex> drives the four pins of flap 1 / flap 2 directly
// (bit 0 = D8 / D4 ... bit 3 = D11 / D7) so every wire can be traced to its ULN2003 LED.
// W- / U- restores normal holding. The step counter is not changed; the next move
// re-applies the stored phase, so the rotor may settle by up to two steps.
void coilCheck(Motor &m) {
  int arg = readArgument();
  int mask = -1;
  if (arg >= '0' && arg <= '9') mask = arg - '0';
  else if (arg >= 'A' && arg <= 'F') mask = arg - 'A' + 10;
  else if (arg >= 'a' && arg <= 'f') mask = arg - 'a' + 10;
  if (arg == '-') {
    if (&m == &m2 && m2.currentStep == 0) releaseMotor(m2);
    else applyPhase(m);
    if (atHome()) showState(IDLE, F("READY"));
    else showState(OPEN, F("FLAP OPEN"));
    Serial.println(F("COILS RESTORED"));
  } else if (mask >= 0) {
    for (byte i = 0; i < 4; i++) digitalWrite(m.pins[i], (mask >> i) & 1);
    showState(MOVING, F("COIL CHECK"));
    Serial.print(F("COILS "));
    Serial.println(mask);
  } else {
    reject(F("BAD_COIL_MASK"));
    return;
  }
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
  pinMode(HOME1_PIN, INPUT_PULLUP);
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
      reportSpeed();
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
    reportSpeed();
    Serial.print(F("SENSOR1 "));
    Serial.println(homeSensorActive() ? 1 : 0);
    return;
  }
  if (c == 'V' || c == 'v') {
    speedIndex = (speedIndex + 1) % SPEED_COUNT;
    reportSpeed();
    publishPosition(true);
    Serial.println(F("DONE"));
    return;
  }
  if (c == '!') {
    showState(FAULT, F("STOPPED"));
    publishPosition(true);
    Serial.println(F("STOPPED"));
    return;
  }
  if (c == 'W' || c == 'w' || c == 'U' || c == 'u') {
    coilCheck((c == 'W' || c == 'w') ? m1 : m2);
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
        // Flap 2 is set first and closes only after flap 1 is back at 0.
        completed = moveStaggered(m2, FLAP2_ANGLE, m1, FLAP1_ANGLE, FLAP2_LEAD_PERCENT) && holdOpen()
                    && moveToAngle(m1, 0) && moveToAngle(m2, 0);
      } else {
        int angle = (c == 'G' || c == 'g') ? FLAP1_ANGLE : -FLAP1_ANGLE;
        showState(MOVING, (c == 'G' || c == 'g') ? F("SORTING GENERAL") : F("SORTING RECYCLE"));
        completed = moveToAngle(m1, angle) && holdOpen() && moveToAngle(m1, 0);
      }
      if (completed && AUTO_HOME_FLAP1) {
        HomeResult r = homeFlap1();
        if (r == HOME_NOT_FOUND) Serial.println(F("WARN HOME_NOT_FOUND"));
        completed = (r != HOME_STOPPED);
      }
      break;
    case 'H': case 'h': {
      showState(MOVING, F("HOMING FLAP 1"));
      HomeResult r = homeFlap1();
      if (r == HOME_NOT_FOUND) { reject(F("HOME_NOT_FOUND")); return; }
      completed = (r == HOME_OK);
      break;
    }
    case '1': completed = manualMove(m1, FLAP1_ANGLE); break;
    case '2': completed = manualMove(m1, -FLAP1_ANGLE); break;
    case '0': completed = manualMove(m1, 0); break;
    case '3': case 'C': case 'c': completed = manualMove(m2, FLAP2_ANGLE); break;
    case '4': case 'D': case 'd': completed = manualMove(m2, 0); break;
    case 'A': case 'a':
    case 'B': case 'b': {
      int angle = (c == 'A' || c == 'a') ? FLAP1_ANGLE : -FLAP1_ANGLE;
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
    case 'L': case 'l':
      if (abs(m1.currentStep) + PHASE_CHECK_STEPS > angleToSteps(FLAP1_LIMIT)) { reject(F("FLAP1_LIMIT")); return; }
      completed = phaseCheck(m1, '1');
      break;
    case 'K': case 'k':
      if (abs(m2.currentStep) + PHASE_CHECK_STEPS > angleToSteps(FLAP2_LIMIT)) { reject(F("FLAP2_LIMIT")); return; }
      completed = phaseCheck(m2, '2');
      break;
    case 'Z': case 'z': m1.currentStep = 0; break;
    case 'X': case 'x': m2.currentStep = 0; break;
    default: reject(F("UNKNOWN_COMMAND")); return;
  }
  finishCommand(completed);
}
