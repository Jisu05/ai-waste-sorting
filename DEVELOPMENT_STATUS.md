# Development status and team handoff

Updated: **7 December 2026** (Europe/Rome). Start here before continuing work.
Repository: [lbgreen/ai-waste-sorting](https://github.com/lbgreen/ai-waste-sorting), **public** by the owner's latest instruction.

## Flap 1 camera level measurement analysed — 7 December (evening)

Team goal stated by the owner: make recognition as accurate as possible and
re-zero Flap 1 with the camera, because its steppers lose steps in one
direction. Analysis on the Mac with the C920 (index **0** here; 1 = FaceTime,
2 = iPhone; the control window now defaults to 0 on macOS, still 2 on Windows):

- **What the white tapes are:** they sit on the fixed side walls beside the
  Flap-1 axle hubs (left magenta, right black), so they do not move with the
  flap. They only show whether the camera moved (`level_marks` lines).
- **Camera has moved** since `level_marks` were drawn: both tapes are about
  34 px left and 10–17 px higher than the lines. Redraw the marks and save a
  new level reference before trusting any level reading.
- **No level reference exists on this Mac** (`config/flap_level_ref.json`
  missing, config default 0.0). The current reading, +11.4 px, is therefore
  camera keystone plus flap tilt; it does not say the flap is off by that
  much. The fixed box rim was too noisy on the right side (cutting mat,
  ±13 px) to separate camera pitch from flap tilt, so the reference has to
  be set with the flap verified level by hand (spirit level), then `L`.
- **Edge search fixed** (`waste_sorter/level.py`): the right window reached
  past the orange wall onto the cutting mat, and dust specks on the foam gave
  edge jumps as strong as the real edge (max 48 vs ~50 per pixel), so the
  old strongest-jump search picked wrong edges. It now runs from the foam
  outwards, takes the first half-level crossing that stays on the wall for
  6 px, and interpolates sub-pixel. Same live camera, same scene, 120 frames:
  old 116/120 valid, std 0.72 px, range 11–15 px; new 120/120 valid, std
  **0.08 px**, 5.3 ms per frame. New `tests/test_level.py` (synthetic tray
  with cutting mat, grid lines and specks): new code passes 4/4, old code
  fails 2/4. All 24 unit tests pass.
- **Expected sensitivity (estimate, not measured):** from the C920 field of
  view and the flap's image size, about 5–6 px taper per degree, i.e. about
  1 px per full step (0.176°). The existing nudge is 10 steps, so the
  auto-level tolerance becomes about 6 px ≈ 1°. Not yet measured: px per
  step in each direction and the drift per sort; both need a supervised run
  with motor power.

Next: (1) upload the current `main` firmware (Uno still has the 50° build);
(2) flap level by hand → `Z`, then `L` in the camera window and redraw
`level_marks`; (3) measured run: nudges ±10/20/30 steps and repeated
G/R cycles, camera reading after each, to get px/step per direction and the
lost steps per cycle; (4) then decide the correction (single move of the
measured step count instead of 10-step nudges).

### Supervised calibration run (same evening)

Current `main` firmware uploaded to the Uno (15 068 B, verified). Run with
`arduino/level_calibration.py` (new; CSV in `runs/`, not tracked), motor power
on, empty tray. Taper after each 10-step nudge of Flap 1 (start +11.6 px):
+10 → +9.8, +20 → +8.9, +30 → +8.6, back +20 → +10.2, +10 → +17.9,
0 → +11.3, −10 → +4.5, −20 → +3.1, −30 → +10.4, back −20 → +11.0,
−10 → +17.6, 0 → +18.1 px (std per reading ≤0.21 px). The readings are
**not monotonic** in the commanded steps: the flap does not follow 10-step
nudges reliably (owner also saw almost no movement on these small moves).
After 3× G and 3× R the firmware still reported 0 steps, but the camera
image shows Flap 1 visibly tilted (roughly 15–25°, estimate from the
trapezoid); the edges then fall outside the search windows, so 5 of 6
readings were invalid. Conclusion: the 28BYJ-48 pair loses many steps on
the ±80° routes, and also on small moves; a camera correction built on
10-step nudges cannot work until the drive follows commands. Camera
re-zeroing only needs to be approximate (owner), but the drive must first
be reliable (torque/mechanics or the planned NEMA 17).

### Integrated window and working auto level (same evening, live-tested)

`arduino/control_ui.py --autostart`: one window, live camera picture left
(`waste_sorter --preview-file`, keys B/L/S as buttons), controls right;
camera events logged to `runs/camera_events.log`. Live: a bottle detected
READY → recycling sent `R`, Flap 1 went to −80° and back (13:09).
Auto level is on by default, needs a saved reference (`L`; here an
approximate +11.5 px from the session start, file not tracked). The taper
now fits a line per band, so a strongly tilted (trapezoid) flap is still
measured; level is measured whenever the tray is still (items in the middle
do not matter). After every sort the next route waits until the camera has
seen Flap 1 level (no reading within 8 s does not block). Tolerance is
capped at 6 px because a slipping stepper made one nudge look like 42 px
and widened "level" to 25 px. Live: +29 px → +0.1 px in 6 nudges, then `Z`.
A green line shows the measured flap side edges next to the pink tape lines.

## Team handoff after merging the c920e-round2 work — 7 December

`main` (491e9fc) now merges the owner's Arduino work with a teammate's
branch `c920e-round2`. The teammate's commit message reports, **not
re-verified live here**: Flap 2 opening angle 30° → **50°**
(`FLAP2_ANGLE`, `FLAP2_LIMIT`) and uploaded to the Uno; control window in
English/Korean; camera uses `weights/round2h_s_best.pt` with
`config/device_3bin.json`; automatic empty-tray re-calibration;
`trust_detector`; `classification_threshold` 0.8 → 0.65; larger ROI; a Flap-1
level measure (`waste_sorter/level.py`) and an experimental camera
**"Auto level flap 1"** (off by default, up to 8 `+`/`-` nudges then `Z`,
log in `runs/level_log.txt`); plus round-2 dataset scripts
(`docs/10_c920e_round2.md`). The AI Hub download scripts ask for the API key
at runtime; no credentials, datasets or model binaries are tracked.

Checks after the merge (this Mac): the merged sketch compiles without
warnings (15 068 B); host simulations pass, Paper at 50° — Flap 1 starts at
1.3 s, Flap 2 set at 1.7 s, Flap 1 at 80° at 3.8 s, Flap 1 back at 7.4 s,
Flap 2 closes after it, whole `P` 9.2 s. Python: 20 tests pass with
`.venv/bin/python -m unittest discover -s tests` (`pytest` is not installed
in the venv). Portability fix: the control window passed `--device 0`
(CUDA only), which fails on this Mac; `waste_sorter` now accepts
`--device auto` (CUDA → MPS → CPU, resolves to `mps` here), the window uses
it, and `tests/test_device.py` covers it. Camera index stays editable in the
window (default 2 = the teammate's PC).

**Needed before the next combined test**

1. **Model file:** the teammate then committed `weights/round2h_s_best.pt`
   (YOLO26s fine-tune, 19.4 MB, 73affa9) with `git add -f` so teammates can
   run the camera; a pull now provides it. This departs from the project rule
   to keep model binaries out of Git, and the repository is **public**, so the
   model is publicly downloadable and stays in the history even if deleted
   later (removal would need a history rewrite and force-push — a team
   decision). If it was trained on AI Hub data, check that the dataset terms
   allow publishing derived weights. Its training data, validation metrics
   and test-split result are not yet recorded here; `docs/10_c920e_round2.md`
   asks for them. Recognition metrics are not sorting accuracy; record the
   decision that it is the live model.
2. **Uno firmware:** the last documented upload is the teammate's 50° build,
   made before the IR zero search was merged; until the current `main` is
   uploaded the "Find zero" button answers `ERROR UNKNOWN_COMMAND`.
3. **One zero-correction method:** firmware IR homing (`H`, owner's choice)
   and the camera auto-level both exist and are both off by default. Do not
   enable both; decide which one is primary.
4. **Mixed-waste blocking (project rule):** with `trust_detector` a single
   detected box is enough even when the background difference shows several
   regions, so an object the detector misses would be sorted together with
   the detected one. Two or more detected objects still block. The team
   should confirm this trade-off (transparent bottles) or restrict it.
5. `device_3bin.json` sets `site_verified: true`; note who verified the
   Korean disposal rules and against which local guidance.

## Flap 1 homing with HW-870 IR sensor — 7 December

The owner has an HW-870 module (TCRT5000 IR reflective sensor, DO/AO) and
chose it over camera-based zero correction (recommended: deterministic,
on the Uno, independent of lighting and items on the flap; the camera can
later serve as a plausibility check). Wiring: DO → **A0** (the reserved
reference input), VCC 5V, GND. Mount beside the flap at flap height,
outside the ≈135 mm sweep radius, looking horizontally at the flap's end
face at 0°.

Firmware: `H` sweeps Flap 1 −15° → +15° at 80 steps/s, debounces the
sensor (two equal readings), takes the **middle of the detected band** as
0, approaches 0 from the minus side (same direction as the sweep, for
consistent backlash) and prints `HOME <drift steps>`. Errors give
`ERROR HOME_NOT_FOUND` and return to the old zero. `?` adds `SENSOR1 0/1`.
`AUTO_HOME_FLAP1` (re-home after every route) exists but is `false` until
verified. Control UI: new Flap-1 button "Nullpunkt suchen" and a status
line with the drift in degrees.

Validation: compiled without warnings (15 062 B flash). Host simulation
with a pin-pattern-tracked physical position and a chattering sensor edge:
drifts 0, ±12, +40, −45 steps were found exactly and the flap ended at
physical 0 (2.3–3.3 s); no sensor, always-on, too-wide band and drift
beyond the window all returned `HOME_NOT_FOUND` with the counter
unchanged. UI status parsing checked headlessly. **Not uploaded; sensor
not yet mounted; no hardware test.**

## Paper route: Flap 2 leads; Flap 1 zero drift — 7 December

**Update:** Flap 1 now tilts to `FLAP1_ANGLE = 80°` (owner: 90° is not
needed) for Paper/General/Recycling, the `A/B` tests and the UI buttons
(relabelled ±80°); the nudge limit stays ±90°. In Paper, Flap 2 now holds
until Flap 1 is back at 0° and closes afterwards. Host simulation: Flap 1
455 steps; Paper return — Flap 1 at 0 by 6.99 s, Flap 2 starts closing at
7.03 s; whole `P` 8.2 s. Physical confirmation pending.

At the owner's request the Paper route now sets **Flap 2 first**:
`moveStaggered()` drives both flaps with independent ramps and starts
Flap 1 only after Flap 2 has completed `FLAP2_LEAD_PERCENT` (80 %) of its
steps; the return stays simultaneous. Host simulation at V2: Flap 2 steps
0.03–1.14 s, Flap 1 starts at 0.87 s (after 136/170 Flap-2 steps) and ends
at 3.70 s; full `P` 7.6 s; stop aborts; minimum step gap equals the cruise
period on both flaps. Compiled without warnings and uploaded.

Owner observation (not measured): **Flap 1 does not return exactly to
physical 0° and loses more steps in one direction than the other.** The step
counter cannot detect this. The team plans to correct the offset later with
the camera after each movement. A reference switch on the reserved A0 input
would be an independent, simpler homing check. The weak IN1/LED-A channel on
one Flap-1 driver remains the leading electrical suspect for the asymmetric
step loss.


**Hardware session update (same day):** the new firmware was uploaded to
the Uno (`/dev/cu.usbmodem1201`) and verified over serial (`SPEED V2 200`).
With GND fixed, the owner reports Flap 1 still **runs cleanly in `+` but
stutters in `−`**. Flap 2 did not move at all because its two driver boards
had **no supply**; the owner has fixed that. A scripted run (V1, `L`,
8×`−`/8×`+`, `K`, 8×`>`/8×`<`) completed with valid firmware output but was
too fast to observe, so the LED check was slowed to 3 s per state and a
click-through `arduino/coil_check_ui.py` was added (new `W<hex>`/`U<hex>`
pin-mask commands, `W-`/`U-` restore; host-tested). The LCD reported
`WARN LCD_NOT_FOUND -4` on the later boots (it was detected right after the
first upload), so a loose I²C/LCD wire is likely. Results of the coil check
are pending.

**Flap 1 coil check result (owner, click-through UI):** all 9 states
confirmed as expected — every pin D8–D11 alone lights exactly the planned
LED on driver A (A/B/C/D) and driver B (D/C/B/A), and the two-coil sequence
is mirrored correctly. Wiring order is therefore **not** the fault. The
owner observed that **LED A on one Flap-1 driver lights only very dimly**
(which board, and whether dim-when-on or glowing-when-off, not yet
recorded). A channel that does not switch fully gives that coil too little
current and is a plausible cause of the `−` stutter. Next: reseat/replace
the IN1 jumper of that board; if unchanged, swap IN1/IN2 wires (power off)
to see whether the weakness follows the wire or stays with the board
channel; measure IN1 ≈ 5 V when on. The owner is now testing with the
motor supply raised; advised limit ≈ 6 V at the boards (ULN2003 drops
≈ 1 V) with motor temperature checks, never 9/12 V for 5-V motors. Flap 2
coil check not yet run. The newer UI version also logs observed LEDs per
step to `arduino/coil_check_logs/` (local).

**Flap 2 direction reversed (owner request):** the opening deflection must
go the other way. `Motor` got a per-motor `sense`; Flap 2 uses `-1`, so the
same positive step count now turns both Flap-2 shafts the other way.
Commands, `FLAP2_ANGLE = +30`, POS and UI angles keep their sign. Compiled
and host-tested (a logical +1 step walks Flap 1 D8+D9→D9+D10 and Flap 2
D4+D5→D4+D7); uploaded; the owner's next report concerned only Flap 1, so the
new Flap-2 side is presumably right but not explicitly confirmed. **Flap 1 reversed as well** (owner: the Paper route tipped
Flap 1 the wrong way). Because Paper and General both use Flap 1 at +90°,
all three routes swap side together; the earlier `−` stutter is the same
physical direction but now appears under `+` in the UI. Host tests updated
(+90° now walks the Flap-1 pin pattern backwards). Uploaded to the Uno; physical
confirmation of all three routes is pending.

**Likely cause found by the owner:** the ULN2003 motor-driver/supply GND was
**not connected to Arduino GND**. Without a common reference the IN signals
switch unreliably; a 28BYJ-48 that loses a phase gets ambiguous 180°
electrical jumps, which matches "runs cleanly one way, binds the other".
The connection has been restored; a re-test in both directions is still
pending. Code review found no direction asymmetry in the firmware (same
sequence, ramp and timing in both directions); the older sketches use the
same sequence.

Firmware `sorter_test.ino` changes (serial protocol and POS units unchanged,
UI compatible): `micros()`-scheduled steps measured from the actual previous
step (no catch-up bursts, no jitter from serial output); 30 ms phase hold
before every move; constant-acceleration ramp; speed presets via `V`
(V1 80→120, **V2 100→200 default**, V3 125→250 = previous firmware, all in
full steps/s); `L`/`K` slow LED phase check for Flap 1/2 that prints the IN
LEDs expected on driver A and B (`PHASE 1 +1 A=-23- B=-23-`).
`flap1_diagnostic.py` gained `l` and `v`. Docs: `arduino/README.md`
(new section on speed and LED check), `arduino/PINOUT.md` (GND mandatory).

Validation: `arduino-cli compile --warnings all` for `arduino:avr:uno`
passed without warnings (14 090 B flash, 556 B RAM). A host-side C++
harness compiled the real sketch against mocked Arduino/Serial/LCD and
checked ±90° moves in all three presets (exact step counts, minimum step
gap ≥ cruise period, both drivers always receive valid adjacent phase
pairs in mirrored direction), `moveBoth` (512/170 steps), immediate stop,
`L` returning to 0 and `+`/`-` nudges. Simulated 0→90° durations: 4.6 s
(V1), 2.9 s (V2), 2.3 s (V3). The harness lives outside the repository.
No hardware upload or motor test of the new firmware yet.

CAD observations (parent folder STLs): `Flap1.stl` is a 270 × 270 × 10 mm
plate with Ø6 axis bores centred on its edges, so its centre of mass lies
on the axis (empty flap balanced). `Adapter_Motor.stl` has a **round** Ø5
bore only 5 mm deep in a Ø8 boss, while the 28BYJ-48 shaft has two flats:
torque transfer relies on friction/glue. A double-D bore with deeper
engagement is advisable.

Upgrade assessment (not decided): one NEMA 17 per flap (bearing on the
other side) instead of two coupled 28BYJ-48 removes the two-gearbox
synchronization problem and gives roughly ten times the torque of one
28BYJ-48, but needs a bipolar STEP/DIR driver (e.g. TMC2209 or A4988), a
12-V supply, a D-bore clamping adapter and a firmware port. Next: re-test
Flap 1 both directions with GND fixed (`L`, then `+`/`-`, then sweep in
V2, under load also V1), then decide on NEMA 17.

## Supervised Flap 1 ±75° sweep — 7 December

At the owner's request, added `arduino/flap1_sweep.py` for the existing
Uno firmware. It drives only Flap 1 through `+75.6° → 0° → −75.6° → 0°`
using 43 of the firmware's 10-full-step commands per side, then repeats
until the operator quits (or for a chosen `--cycles` count). It pauses
before **each leg** and after each approximately 8.8° segment for operator
observation; `q` exits and `Ctrl-C` sends
`!`. No new Arduino upload is required. The step count cannot detect a
physical stall or verify that either motor shaft reached the angle.
The previous live test ended at estimated `+19.3°`; the physical 0° start
must be restored and confirmed before opening the serial port again.
The known reverse-direction binding is unresolved, so do not run an
unobserved loop; cut external motor 5 V if the mechanism jams.

Validation: Python compilation, `--help`, a mocked complete
`+75.6/0/−75.6/0` cycle (172 serial nudge commands), a simulated operator
stop at the first 50-step checkpoint, and `git diff --check` passed. No
live sweep or reverse motor command was run for this change.
Next: isolate the two motors mechanically and test each direction with
one driver at a time before attempting the full sweep under load. Measure
the 5-V rail at the drivers while moving and document which configuration
first binds.

## Flap 1 directional motor diagnostic — 7 December

The owner reports that both Flap-1 motors run correctly in one direction,
but bind strongly in the other when used together. This is an operator
observation, not yet a measured torque or voltage result. Added
`arduino/flap1_diagnostic.py`, a supervised serial terminal test for the
already uploaded main sketch. It sends only Flap-1 `+`/`-` commands in
10-full-step increments (about 1.8°), never Flap-2 or sorting commands,
and pauses for observation after each increment. It requires the operator
to confirm the physical 0° start before opening the serial port, which
resets the Uno. The displayed angle remains a step estimate and cannot
detect a stall. The [Arduino README](arduino/README.md#flap-1-isoliert-prüfen)
has the exact run command and isolation sequence.

Validation: Uno R3 detected at `/dev/cu.usbmodem1301`; Python bytecode
compilation, CLI `--help`, a mocked READY/POS/+/- serial exchange, and
`git diff --check` passed. On 7 December, the operator confirmed physical
0° and a clear movement area before the script opened the port. The Uno
reported `READY` and `POS 0 0`. Eleven supervised `+` nudges advanced the
reported Flap-1 count to `+110` steps (estimated `+19.3°`); the operator
observed that **both motors ran freely in this direction**. No `-` movement
was commanded in this run because the operator had already observed
strong binding in reverse. The script was exited with `q`; this does not
de-energize Flap 1 while external motor 5 V remains on. The actual angle,
torque, supply voltage under load and cause of reverse binding were not
measured. Next: with power off, uncouple the two
Flap-1 shafts, test each motor/driver alone in both directions, then both
uncoupled, then coupled; check driver-board 5 V during movement and look
for mechanical misalignment, end stops or fighting shafts. Record which
test first binds before changing speed or wiring. Stop motor 5 V if a
shaft jams; reconfirm physical 0° before any subsequent reset.

## Arduino startup and optional camera bridge — 30 November

At the owner's request, the active Uno sketch now holds **red** for ten
seconds after LCD initialization and animates the dots after `Starting`;
then it reports `READY` and shows **green**. The owner visually confirmed
the red/green light and LCD startup sequence. `Y` shows yellow `TRASH IS /
BEING ANALYSED` (the module has no orange LED), `T` shows red `TOO MUCH
TRASH`, `E` shows red `CHECK WASTE`, and sorting stays red until both
step counters return to zero. These are **estimated** positions because
home switches are not yet installed. The owner confirmed drivers were
disconnected and flaps physically at zero before upload. Compiled and
uploaded with verification to the Uno at `/dev/cu.usbmodem1201`
(11,688 bytes flash, 542 bytes RAM). Serial readback showed `STARTING`,
then `READY` about 10.1 seconds later, and `DONE` for `Y/T/E/I` display
commands. No motor command was sent or physically tested.

Added an optional camera bridge in `arduino/control_ui.py`, with pure
command filtering in `arduino/camera_bridge.py`. `waste_sorter/__main__.py`
only emits additional JSON scene events when launched with `--status-json`;
the ordinary preview remains independent. The bridge shows yellow for
one detected item/foreground region, red for two or more, and green for
empty. Automatic sorting is **off by default**. When enabled, it accepts
only a complete, stable, fresh (at most two seconds) event for exactly
one detected box and one foreground region, with the manually confirmed
step-count home position. Mixed/unsupported/unresolved/empty scenes do
not actuate. A scene change after the event cancels a pending route, and
sorting does not re-arm until the tray is empty. The user explicitly
chose blocking at **two** detected items, stricter than the previous
three-object demo profile. `config/small_portions_demo.json` still has
no approved site rules, so a single uncertain item can only take the
clearly marked `UNSURE → general` fallback; paper/recycling require
reviewed mappings. The live model/default config have not changed.

Validation: all 11 unit tests pass, including one-object filtering and
stale-event rejection; Python syntax, Tk window construction, mocked
camera-to-serial command sequence and `git diff --check` pass. The
current camera model has low recorded recognition quality, so observed
one-item count is not proof of a physically single item. No live-camera
to-Arduino command or four-motor movement has been tested. The Python UI
was opened for operator use; camera start, empty-tray calibration and
automatic sorting still require explicit actions in that window.
Next: observe the camera status path with an empty tray, then one and
two separated objects; test motors uncoupled with small steps and stable
5 V before enabling automatic motor commands; add calibrated home
switches and reviewed Korean disposal rules before relying on green or
paper/recycling decisions.

## Indicator-only sketch reuploaded — 30 November

At the owner's request, reuploaded `arduino/indicator_test/indicator_test.ino`
to the detected Uno at `/dev/cu.usbmodem1201`. The owner confirmed both
Flap-1 motor drivers and their external supply were disconnected. The
indicator sketch configures only D2, D3, D12 and I²C A4/A5, and cannot
process the motor control UI's commands. Its startup now prints
`BOOT LCD/AMPEL TEST` before LCD initialization and sets an AVR Wire
timeout to limit I²C bus stalls. The first upload gave no Serial readback
although the owner saw cycling LCD text; the reason for that one readout
failure was not established. Compile,
upload and verification passed (7,764 bytes flash, 496 bytes RAM).
Serial after reset reported `BOOT LCD/AMPEL TEST`, `LCD_OK I2C=0x27`,
`PHASE GRUEN BEREIT`, `PHASE GELB ANALYSE`, `PHASE ROT WARTEN`. The owner
confirmed the LCD text was cycling; this turn did not separately verify
the LED colors visually. The main sorter sketch has been replaced on
the Uno by this indicator-only test. For motor tests, upload
`arduino/sorter_test/sorter_test.ino` again while drivers are disconnected,
then power down, place flaps at physical zero, connect one driver at a
time and follow [the pin/test plan](arduino/PINOUT.md).

## Private model handoff — 30 November

The owner chose a **private file transfer**, not a public GitHub upload.
Prepared `weights/handoff/small_portions_model_2026-11-30.zip` on the
training Mac (4,854,228 bytes). It contains the latest **experimental**
checkpoint at `weights/small_portions_yolo26n.pt` and `MODEL_HANDOFF.md`.
The checkpoint SHA-256 is
`0a2390613b71599830902459077ee129db3496b53814164c0f1975070a8ffce8`,
matching `docs/small_portions_metrics.json`. Archive integrity (`unzip -t`)
and the embedded model hash were checked. Git ignores the archive and
checkpoint; neither was committed, pushed, or uploaded as a public
release. The live default model and camera software are unchanged.

Transfer the archive by AirDrop or an agreed private file link. The
teammate clones the repo, unzips it at repo root, verifies the hash, and
uses the matching `config/small_portions_demo.json` only for supervised
inspection. [Exact handoff commands](docs/model_transfer.md). The model
has low recorded recognition quality and is not validated for sorting;
recognition metrics must not be presented as sorting accuracy.

## Four-driver Arduino test configuration — 30 November

The owner confirmed the target hardware: **two 5-V 28BYJ-48 motors per
flap, each with its own ULN2003 board**, for four motors and four drivers.
The active Arduino main test sketch is `arduino/sorter_test/sorter_test.ino`;
its traffic light and 16×2 I²C LCD were already integrated before this
request. The sketch emits one step sequence per flap on D8–D11 (flap 1)
and D4–D7 (flap 2). Each pair of drivers shares these input signals,
with driver B's IN1–IN4 order reversed for opposite electrical rotation.
Updated the sketch comments and manual for this four-driver configuration,
and added [complete Uno pin and power map](arduino/PINOUT.md). The map also
reserves A0 for a future flap-1 home switch and A1 for optional flap-2
home sensing; **the current sketch does not read those pins**. The
camera software remains separate and has not been changed.

Validation: `arduino-cli compile --fqbn arduino:avr:uno --upload
--verify --port /dev/cu.usbmodem1301 arduino/sorter_test` succeeded
(11,156 bytes flash, 534 bytes RAM). The owner confirmed that all four
motor drivers were disconnected before upload and that the LCD was
disconnected at that time. Serial readback after Uno reset was
`WARN LCD_NOT_FOUND -4`, `READY`, `POS 0 0`; display-only `Y` and `I`
each returned `POS 0 0` and `DONE`. The same missing-device error was
observed with the indicator-only sketch before the owner clarified
that the LCD was unplugged. The main sketch was then on the Uno; the
indicator-only test above has since replaced it. The main sketch's
LCD output with the display reconnected, physical LED state and all
four-motor motion remain untested. `git diff --check` passed; the local
ignored `.vscode/arduino.json` now selects the active sketch for VS Code.
The initial LED brightness test was accepted:
yellow remained dimmer after swapping the red/yellow signal pins, so
restore R to D2 and Y to D3 before the main test.

The LCD is now reconnected and verified by the indicator-only test above.
For the motor phase, with all power off, restore Ampel R to D2 and Y to
D3, upload the main sketch while drivers are disconnected, and check
that the LCD shows `READY`/angles without a warning; then power down and set
both flaps to physical 0°; test each motor shaft uncoupled with small
steps and verify the two shafts of each flap assist rather than fight;
measure 5 V at all four drivers during movement; only then couple the
shafts and test full sorting routes. Mount and calibrate a switch at
horizontal before treating green as a verified home indication.

## Agreed indicator states and power guidance — 30 November

The owner chose all three traffic-light colors: green = ready to sort,
yellow = analysis, red = waiting while sorting/flaps return or fault. The
manual Uno sketch and Tk UI now follow this mapping. Serial `Y` displays
yellow `ANALYSE` and `I` restores green `READY`; both require both step
counters at 0. The UI exposes both as display-only buttons. Sorting and
manual motor movement show red until step counters return to 0; stop,
limit and command errors also show red. The camera/AI path does not send
analysis commands, so yellow is currently manual only. No physical home
sensor exists: green means the counted position is zero, not a measured
closed flap.

The owner supplied a product link for the traffic-light module, not motor
driver photos. Green versus beige driver-board power remains unknown;
compare chip labels and motor markings before making a claim. For the
current four typical 5-V 28BYJ-48 motors, the existing regulated 5-V/2-A supply is a
starting point if it holds near 5 V at the drivers during movement. A
regulated 5-V/3-A supply offers margin if replacing it; higher voltage is
not appropriate for 5-V motors. An example is Mean Well GST18E05-P1J,
subject to connector and polarity check. A stable 5 V with continued
stalling points to load, binding, synchronization or motor selection.

Validation: `arduino-cli compile --fqbn arduino:avr:uno arduino/sorter_test`
passed (11,134 bytes flash, 534 bytes global RAM). Python bytecode
compilation, offscreen Tk window construction (`UI_OK 5`), mocked UI
`Y`/`I` serial-command/status handling (`UI_PROTOCOL_OK`) and
`git diff --check` passed. The revised indicator-only sketch compiled
(7,694 bytes flash, 496 bytes global RAM), was uploaded to the detected
Uno on `/dev/cu.usbmodem1301` with verification, and read back over
Serial: `LCD_OK I2C=0x27`, then `PHASE GRUEN BEREIT`,
`PHASE GELB ANALYSE`, `PHASE ROT WARTEN`. The owner has not yet visually
checked these new LCD labels. At this stage, the indicator-only sketch
was still on the Uno; the later main-sketch upload is recorded above.
No motor movement has been tested. Measure driver supply voltage under
motion and test both shafts of each flap separately before coupling.
The supplied product link is for the Youmile traffic-light module, not
the two motor driver boards. A secondary copy of its listing states
25 mA for green, versus Arduino's 20 mA per I/O pin; current is unmeasured.
Before sustained use, measure it or add series resistance to the green
signal, accepting a possible brightness reduction.

## Indicator-only hardware test — 30 November

Created `arduino/indicator_test/indicator_test.ino` to exercise only the
16×2 I²C LCD and common-GND traffic-light module; it does not configure
or write motor pins D4–D11. The owner stated only LCD and lamp were
connected. The sketch cycles red D2, yellow D3 and green D12 every two
seconds and prints the phase on LCD and Serial. Compiled for Uno
(7,682 bytes flash, 496 bytes global RAM), uploaded to the detected
Arduino UNO at `/dev/cu.usbmodem1301` using Arduino CLI with upload
verification, and read back Serial at 9600 baud. The board reported
`LCD_OK I2C=0x27` and all three expected phase messages. This verifies
the installed program and successful I²C LCD initialization. The owner
confirmed the expected LCD text and all three colors are visible. An
initial observation was that green and yellow appeared dim; the later
observation was that green and red are equally bright, with yellow dimmer.
The code uses OUTPUT/HIGH
for each LED with no PWM; differential LED forward voltage, built-in
resistor values, wiring or a weak channel remain unmeasured possibilities.
The later red/yellow pin-swap test found yellow still dimmer; the owner
accepted the difference. Restore the original pin wiring before sorting.
The main sketch has since replaced the indicator-only test on the Uno.
[Test and restore instructions](arduino/README.md).

## Arduino indicators and LCD — 30 November

The owner confirmed a 16×2 character LCD with an I²C backpack and a
three-color traffic-light module with common GND and built-in resistors.
The manual Uno R3 sketch now uses red D2, yellow D3, green D12, LCD SDA A4
and SCL A5. Motor control remains on D4–D11. The LCD is assumed to be a
5-V-rated module; check its marking before connecting VCC to Uno 5V.
Motor drivers retain their separate external 5-V supply and common GND.
[Full wiring table and power notes](arduino/README.md).

The sketch uses `hd44780_I2Cexp` from `hd44780` 1.3.2 to detect common
backpack addresses/pin mappings. The current mapping is documented above;
this section's original validation predates that change. The LCD's first line shows hardware state or
active manual sorting route; its second line shows estimated flap angles
when idle or `MOTOR LAEUFT` during motion.
LCD writes occur only outside motor stepping. The camera/AI decision path
remains disconnected from these indicators. Hardware reset or lost steps
can make the displayed zero/angles physically wrong.

Validation: `arduino-cli compile --fqbn arduino:avr:uno
arduino/sorter_test` passed with `hd44780` 1.3.2 (11,054 bytes flash,
534 bytes global RAM). `arduino-cli board list` now detects an Arduino
UNO on `/dev/cu.usbmodem1301`; this port may change after reconnecting.
At the time of this validation the main sorter sketch had not yet been
uploaded; the current upload and Serial result are recorded above.
Real motor timing, power stability with the motor supply connected and
the main sketch's physical status indications have not been verified.
The brightness difference has since been accepted and the main sketch
uploaded with drivers disconnected. Follow the current four-driver test
sequence above before moving any flap under load.

## Control UI launch fix — 24 November

The UI launch failed when the absolute script path was passed with literal
double-quote characters *inside* a single-quoted shell argument. Python
then looked for a filename beginning with `"`, which does not exist.
The file itself and both `tkinter` and `pyserial` are present. Added
`.vscode/tasks.json` with a process-type task, **Arduino: Steuerfenster
starten**, which passes the Python executable and script path as separate
arguments and sets the repository as working directory. The direct command
remains `.venv/bin/python arduino/control_ui.py`. The task JSON parsed
successfully; launching the UI with the same separate process arguments
kept the window running for a one-second smoke check, after which it was
closed. No Arduino hardware was connected during this launch fix.

## VS Code Arduino setup — 24 November

Confirmed the owner uses an **Arduino Uno R3**. The Arduino Community Edition
extension 0.7.2 and C/C++ extension are installed in VS Code on this Mac;
Arduino CLI and Arduino AVR Boards 1.8.8 are installed. The tracked
`.vscode/settings.json` enables Arduino CLI. A local ignored
`.vscode/arduino.json` points to `arduino/sorter_test/sorter_test.ino` and
`arduino:avr:uno`; its reproducible contents and upload procedure are in
`arduino/README.md`. `c_cpp_properties.json` generated by the extension is
also ignored because it can contain machine-specific paths.

The Uno is not currently available. `arduino-cli board list` showed only
Bluetooth Incoming Port and debug-console, and USB enumeration found no
Arduino. Thus the actual serial port cannot yet be selected, and no upload
or motor test has been performed. When the Uno is connected, select its
`/dev/cu.*` port in the extension, verify/upload, close the extension's
Serial Monitor, then use the separate Python UI. Check physical 0° before
enabling movement.

## Manual Arduino hardware test — 24 November

Added [wiring and operating instructions](arduino/README.md), a compilable
Uno sketch at `arduino/sorter_test/sorter_test.ino`, a separate Tkinter/pyserial
window at `arduino/control_ui.py`, and its isolated dependency file
`arduino/requirements.txt`. The two existing `.ino` files in `arduino/`
are preserved as original test snapshots. The new sketch keeps the previous
`P/G/R` sorting sequences and `A/B/C/D` commands. It adds direct single-flap
positions, step nudges, a serial stop command, home checks before sorting,
and `POS` step-count reports about every 80 ms while moving. The UI requires
confirmation of the physical 0° start before movement and shows calculated
angles for both flaps, not sensor measurements. Flap 2 may use a
second 28BYJ-48 with its own ULN2003 board on the same D4–D7 signals, with
reversed IN order if opposite shaft rotation is required. This is a
**manual bench test only**, not a camera/AI-to-actuator integration.

Validation performed: `arduino-cli compile --fqbn arduino:avr:uno
arduino/sorter_test` passed (5,198 bytes flash, 227 bytes global RAM);
`arduino/control_ui.py` passed Python compilation, an offscreen UI
construction smoke test, and protocol checks for READY/POS/BUSY/ERROR/DONE/
STOPPED. All six existing decision tests still pass. No Arduino board appeared
in `arduino-cli board list`, so no upload, motor motion, torque, real angle,
stop response or dual-motor mechanical alignment has been tested.

Next hardware steps: connect the actual board; confirm the motor/driver
voltage and stable external supply; test each Flap-2 shaft with small nudges
before coupling; verify both assist in the required direction and the flap
does not bind; then verify home positions, all three sorting sequences,
the stop command and position drift under the intended load. Do not use
the displayed angle as proof of physical position after a stall or reset.

## Current live inspection — 15 November

Restarted the preview after correcting camera selection with `--camera 0 --weights weights/small_portions_yolo26n.pt --config config/small_portions_demo.json` at the owner's request. The application opened successfully for supervised inspection. No accuracy result, new training, capture collection or default-model change is claimed. Next: inspect single objects, save useful examples with `S`, then inspect separated two-/three-item scenes. Calibrate only the empty tray with `B`; exit with `Q`.

## Round 1 closeout

The first training round is closed as of **13 November 2026**. The [lecture analysis package](docs/training_round_1/README.md) contains learning curves, per-class findings, all epoch metrics, a frozen configuration and checkpoint/data hashes. Both local checkpoint copies matched the recorded SHA-256. No additional training or deployment was performed during closeout. The selected small-portion checkpoint remains epoch 18 of 20; future experiments should be documented as round 2.

## Current state

A supervised Python webcam prototype and two experimental waste-detector training runs exist. **There is no validated automatic sorting system yet.** Hardware target: MacBook Air M3 and Logitech C920. On 15 November the initial unsorted AVFoundation list incorrectly suggested C920 index 1. The user confirmed this opened the built-in webcam. OpenCV sorts video/muxed devices by uniqueID: matching that ordering identifies C920 as index 0, FaceTime as index 1 and iPhone as index 2. The preview was restarted with index 0. Indices may change after reconnecting; capture FPS is not measured inference FPS. The new manual Arduino test is separate from the webcam decision path; no automatic serial output or servo control is implemented.

- `waste_sorter/__main__.py`: OpenCV preview, local YOLO integration, per-object boxes/name/confidence and status text, empty-tray calibration (`B`), image/metadata capture (`S`), quit (`Q`).
- `waste_sorter/decision.py`: category decision and temporal gate, extra fresh recheck, event latch until the tray clears. Commands are console demo events.
- `config/demo.json`: active default, no verified site profile or approved disposal mappings. Generic pretrained detection can be demonstrated, but it cannot establish Korean recyclability.
- `config/small_portions_demo.json`: separate experimental three-object profile; `needs_review` blocks commands. Not activated as the default.
- `scripts/prepare_taco.py`, `prepare_small_portions.py`, `train.py`, `evaluate.py`: public dataset preparation, small-scene selection, Apple MPS training and explicit evaluation.

Policy: confirmed conflicting confident destinations block sorting; otherwise usable uncertain classification produces `UNSURE` and `general`; confident shared categories produce `READY`. No waste, unresolved detection/occlusion, and recognized unsupported items produce no command. The three commands remain `paper`, `recycling`, `general`.

## Training results — completed 12 November

| Experiment | Data and setup | Result | Decision |
|---|---|---|---|
| Original TACO baseline | 687 train / 119 validation / 227 test images, 60 classes, 20 epochs, 320 px | Public test mAP@50 4.21%, mAP@50–95 2.96% | Not suitable for deployment |
| Small portions | 434 train / 68 validation / 150 previously used test images; 1–3 annotated objects, 10 recognition classes, 20 epochs, 416 px | Selected epoch 18: validation mAP@50 19.29%, mAP@50–95 15.37%, recall 15.82% at evaluator operating point | Many misses; not suitable for automatic sorting |

The tasks/label sets differ, so those metrics are **not a controlled before/after comparison**. Small-portion selection excludes 252 crowded images and 129 images with box overlap over 15% of the smaller box area. Mosaic, MixUp, CutMix and copy-paste are disabled. Counts are annotation counts, not proof that no unlabelled objects are present. Twelve training samples were visually inspected; outdoor backgrounds and very small objects remain.

The public test was already viewed in the first experiment and was not re-used as a new independent test for the second. Local C920 holdout scenes remain missing. Small-portion validation has no cup examples and very few examples for several other classes. `needs_review` retains all other source labels, including dedicated streams; it is not a fourth destination or a reliable unknown detector.

Detailed reports: [baseline](docs/08_training_results.md), [small portions](docs/09_small_portions_training.md), [machine-readable metrics](docs/small_portions_metrics.json).

## Checks and limitations

Six decision/temporal unit tests pass. Dataset preflight checks pass. All 652 small-portion images were checked for preserved source splits, 1–3 annotations, retained instances and the configured overlap limit. The separate profile was checked to reject `needs_review` without a command. Python compilation passes. These checks do not validate real-camera detection accuracy.

Known gaps: no calibrated confidence, robust instance tracking, proven occlusion/count completeness, condition/preparation inference, reviewed site mappings, or independent webcam evaluation. Background subtraction and box overlap are heuristics. No empty-tray/hand-only examples were added to training. No trained checkpoint has replaced the live default.

## Local-only artifacts and reproducibility

Git intentionally excludes `datasets/`, `weights/`, `runs/`, `captures/` and `.venv/`. **Cloning the repository does not include trained models or images.** No model release has been uploaded.

On the original training machine:

- `weights/yolo26n.pt`: generic pretrained detector.
- `weights/taco_yolo26n_baseline.pt`: first experimental model.
- `weights/small_portions_yolo26n.pt`: latest experimental model.
- `datasets/taco_small_batches/`: selected images, YOLO labels, source manifest and exclusion report.
- `runs/waste_training/small_portions/`: model checkpoints, configuration, curves and epoch CSV.
- `runs/small_portions_review/samples.jpg`: inspected contact sheet.

A teammate can obtain the experimental checkpoint from the training-machine
owner through the [private handoff archive and instructions](docs/model_transfer.md),
or reproduce training. Image-specific source rights are incomplete; excluded
images and source provenance are recorded. Do not publish the image collection.

Fresh setup, from the repository root:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
# Explicitly fetch the generic pretrained checkpoint into weights/:
mkdir -p weights
.venv/bin/python -c 'import os; from ultralytics import YOLO; os.chdir("weights"); YOLO("yolo26n.pt")'
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python scripts/prepare_taco.py
.venv/bin/python scripts/prepare_small_portions.py --output datasets/taco_small_batches
.venv/bin/python scripts/train.py --data datasets/taco_small_batches/dataset.yaml --check-only
.venv/bin/python scripts/train.py --data datasets/taco_small_batches/dataset.yaml --epochs 20 --imgsz 416 --name small_portions --small-portions
```

Preparation refuses to overwrite an existing small-portion output; select a new directory for changed settings. Training prints the actual run/checkpoint path. `requirements-lock-macos.txt` records the earlier installed dependency snapshot; the broad requirements file permits newer compatible versions. Runtime/retraining results can differ with dependencies and hardware.

For supervised visual inspection only, if the named local model is available:

```bash
.venv/bin/python -m waste_sorter --camera 0 --weights weights/small_portions_yolo26n.pt --config config/small_portions_demo.json
```

Verify the camera index. Recognition overlays start immediately; clear the tray and press `B` before attempting demo decisions. Press `Q` to stop. The next session should not start the camera without an inspection/collection task.

## Next work, in priority order

1. **Bench-test the Arduino mechanism.** Follow `arduino/README.md`; test the second Flap-2 motor uncoupled, check supply voltage under load and verify the real home positions and sorting sequences. Add a reference sensor if measured angle is required.
2. **Verify the real camera setup.** Confirm the C920 index, fix mounting/lighting and define the actual tray. Collect labelled, physically distinct 1-, 2- and 3-item scenes plus empty, hand-only, unknown and overlapping scenes. Record object/session IDs before splitting; do not label predictions as ground truth.
3. **Fix evaluation coverage.** Add local validation examples for every target class, especially paper, cans, cups and containers. Keep a fresh local object/session pool untouched for final testing. Include all mixed-category pairs and same-category multi-item portions.
4. **Improve recognition based on errors.** Inspect misses and per-class recall. Review the ten-class mapping against the actual whitelist; acquire additional suitable labelled public/local examples where coverage is weak. Keep all visible instances annotated and scene-combining augmentations disabled for small-portion experiments. Do not simply rerun the same weak experiment or repeatedly tune against the old public test.
5. **Review Korean disposal rules with the team.** Confirm campus/building, collector and preparation conditions. Keep `site_verified: false` until this is resolved; no blanket bottle/plastic/paper-to-bin shortcuts.
6. **Validate the integrated policy.** Measure complete-scene detection, false mixed-waste acceptance, unknown handling, empty-scene false detections, stable-frame behavior and latency on the C920. Only then consider a default-model change. Automatic hardware actuation remains out of scope.

## Collaboration routine

After meaningful changes, update this handoff, run appropriate checks, commit and push. Keep the repository public. These preferences are also recorded in [AGENTS.md](AGENTS.md). If a push fails, report the failure rather than claiming synchronization. Use Git history as the authoritative record of pushed revisions.

Camera enumeration helper: `scripts/list_cameras_macos.m` matches OpenCV's uniqueID sorting. Compile with `clang -Wno-deprecated-declarations -framework Foundation -framework AVFoundation scripts/list_cameras_macos.m -o /tmp/waste_camera_list`, then run `/tmp/waste_camera_list`. Verified locally against the connected devices. Source ordering: https://github.com/opencv/opencv/blob/4.x/modules/videoio/src/cap_avfoundation_mac.mm .
