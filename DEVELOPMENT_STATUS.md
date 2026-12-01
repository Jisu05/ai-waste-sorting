# Development status and team handoff

Updated: **30 November 2026** (Europe/Rome). Start here before continuing work.
Repository: [lbgreen/ai-waste-sorting](https://github.com/lbgreen/ai-waste-sorting), **public** by the owner's latest instruction.

## Sorting rules draft and labeling tool — 1 December

Branch `sorting-rules-draft` (Jisu05 fork). Proposal, **not active**:
[docs/11_sorting_rules_draft.md](docs/11_sorting_rules_draft.md) and
`config/site_rules_draft.json` (`site_verified: false`, so the app ignores the
rules). Proposed: `metal_can`, `plastic_container`, `film_wrapper` →
recycling; `cardboard`, `paper` → paper; `cigarette` → general;
`plastic_bottle`, `glass_bottle`, `needs_review` → blocked; the mixed `cup`
class → no rule (UNSURE → general). Team answers recorded on 1 December: three
compartments emptied separately by people, the recycling compartment is
re-sorted downstream, bottles stay blocked, a "empty and rinse" sign is the
preparation check, and cups are to be split into `paper_cup` → paper and
`plastic_cup` → recycling once a model with those classes exists (paper cups
need data first: 13 train / 0 val). Still open before activation: bin
location, calibrated threshold from C920e scenes, cigarette source.
`tests/test_rules_draft.py` checks the mapping and batch outcomes (READY,
mixed, unsupported, fallback); 21 tests pass.

`scripts/label_tool.py`: minimal OpenCV box labeler for captures (YOLO
format), optional detector suggestions that must be checked, writes a label
only on explicit accept. Only its save/load functions were tested; the
interactive window has not been used on real captures yet. `requirements.txt`
now lists `pyyaml` (needed by the tool and the training scripts).

## Round 3 experiment: AI Hub disposable cups added — 1 December

Branch `aihub-cups-round3` (stacked on `aihub-cans-round2`). Details in
[docs/10_aihub_round2.md](docs/10_aihub_round2.md#round-3-ai-hub-disposable-cups-added-1-december).

Fixed a mapping bug in `prepare_aihub.py`: AI Hub label `CLASS` names differ
from folder names (`페트병류`, `유리병류`, `비닐류`), so cups had first landed in
`needs_review`; unmapped pairs are now listed in `selection.json`. Added
AI Hub clear plastic disposable cups (150 train objects × 2 views, 60 val,
60 test) to TACO + beer cans. Interrupted once by a session end and resumed
from `last.pt`; early-stopped after epoch 17, best epoch 7.

Val results (test untouched): TACO mAP@50 0.221 (round 2) → 0.262, recall
0.153 → 0.325, precision 0.748 → 0.416; AI Hub cans + cups mAP@50 0.539 →
0.960, cup recall 0.115 → 0.963 (round 2 had confused clear cups with cans).
In-domain AI Hub results do not show C920e performance. Checkpoint
(SHA-256 `f6956b3b…02731`) is local and experimental; the live default model
is unchanged. Paper cups remain scarce (13 train / 0 val).

## Round 2 experiment: AI Hub beer cans added — 1 December

Branch `aihub-cans-round2` (Jisu05 fork, Windows laptop, CPU training).
Details and reproduction: [docs/10_aihub_round2.md](docs/10_aihub_round2.md).

New scripts: `scripts/prepare_aihub.py` reads AI Hub "생활 폐기물 이미지"
download tars directly, keeps 1–3-object images, maps `(CLASS, DETAILS)` to
the ten recognition classes (cartons and ceramic cups explicitly to
`needs_review`) and splits by AI Hub object folder;
`scripts/combine_datasets.py` hard-links prepared datasets without
re-splitting. `requirements.txt` now lists `pyyaml` (no longer pulled in by
Ultralytics 8.4.222; `prepare_taco.py` failed without it).

Data: TACO small portions reproduced exactly (434/68/150) plus AI Hub
Training beer cans (300 train images from 150 objects, 60 val, 60 test).
Only cans had both images and labels; other downloads were Validation images
without their labels, or ceramic cups. AI Hub data must not be redistributed;
all data and runs are local in `C:\Users\lucys\waste_data`, outside Git and
OneDrive.

Results (val only, test untouched; same evaluation for both models):
TACO val mAP@50 0.197 → 0.221, recall 0.160 → 0.153 (68 images; within
noise); AI Hub cans val precision 0.31 → 0.98, mAP@50 0.67 → 0.97
(in-domain, not C920e). `needs_review` recall fell 0.153 → 0.087. The round-2
checkpoint (SHA-256 `48995ceb…66f66`) is experimental and local; the live
default model is unchanged.

Next: add AI Hub disposable cups (`페트병/일회용음료수잔`), coffee cans, paper,
PET bottles and containers; retrain as round 3; collect C920e holdout scenes.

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

## C920e focus / exposure / white-balance lock — 30 November

Branch `camera-focus-exposure-lock` (on the Jisu05 fork; stacked on the
Windows DirectShow change in PR #1). New optional flags, default off so
behaviour is unchanged without them:

```powershell
.venv\Scripts\python.exe -m waste_sorter --camera 2 --focus 30 --exposure -6 --white-balance 4000
```

`--focus` disables autofocus, `--exposure` disables auto exposure
(DirectShow scale: log2 seconds, e.g. -6) and `--white-balance` disables
auto white balance (Kelvin). Settings are applied after five warm-up frames,
the driver readback is printed, a warning is printed if the driver rejects
a write, and the requested/accepted/readback values are stored in each `S`
capture JSON under `camera`. Without any flag the app prints a reminder
that auto controls can break the empty-tray background.

Measured on the C920e (Windows 11, DirectShow, indoor ceiling lights),
headless:

- Manual focus works: Laplacian sharpness 153 / 184 / 79 / 61 at focus
  0 / 30 / 120 / 250 in one fixed scene. DirectShow reads `AUTOFOCUS` as
  **2.0 in manual mode** (1.0 = auto); the earlier "AF=2.0, unverified" note
  is therefore resolved.
- Manual exposure works: mean grey 52 at -9, 193 at -6, 214 at -4.
  `AUTO_EXPOSURE` reads back -1 (not readable on DirectShow); gain stayed 0.
- Auto white balance drifted 5384→5759→5538 K while exposure changed; with
  `--white-balance 4000` it stayed at 4000 K.
- With all three locked, mean grey over 5 s (151 frames): 190.6–193.6,
  std 0.96.
- **Settings do not persist**: after closing and reopening, the camera was
  back to auto focus/exposure/white balance, so the app must apply them at
  every start (it does).
- Through the app's `apply_camera_settings`: all writes accepted, exposure
  -9 vs -4 gave mean grey 99 vs 172. The camera view changed between runs,
  so that run is not a clean focus comparison.
- Full app runs (20–25 s, camera-only) with and without the flags opened
  without read failure. Six decision tests pass.

The values above (focus 30, exposure -6, 4000 K) are only a starting point
for a desk scene; choose them after mounting the camera at the bin, then
verify that `B` calibration stays stable while hands and objects enter and
leave. The probes restored the camera to auto at the end. Scales on macOS
AVFoundation or MSMF are untested; the app warns if a write is rejected.

## Windows 11 + Logitech C920e camera check — 30 November

A second machine (Windows 11 laptop, Python 3.12.10) now runs the prototype
with a **Logitech C920e**. Windows lists it as `HD Pro Webcam C920`. Fresh
`.venv` installed from `requirements.txt` (OpenCV 4.14.0, Ultralytics
8.4.222); all six decision tests pass. No model weights exist on this machine
yet (`weights/` absent), so only camera-only mode was run.

Headless probes (30–60 frames, 1280×720 requested) on this laptop:

| Index | Device (identified from sample frames/controls) | Notes |
|---|---|---|
| 0 | Built-in LG laptop camera | ~30 FPS |
| 1 | Virtual/placeholder camera (shows an "unavailable" image) | do not use |
| 2 | **C920e** | MSMF/`CAP_ANY`: opened after **~91 s**, then ~30 FPS. DSHOW: ~5 s open but YUY2 at 10 FPS (5 FPS at 1080p). DSHOW with MJPG passed **as open parameters**: ~1.6 s open, MJPG, measured 30 FPS |

Setting `CAP_PROP_FOURCC` after opening did not take effect (stayed YUY2).
`waste_sorter/__main__.py` now tries DirectShow + MJPG open parameters on
Windows only, falls back to the previous backend if that fails, and prints the
backend name. macOS behaviour is unchanged. Verified by running
`.venv\Scripts\python.exe -m waste_sorter --camera 2` for 20 s: opened via
DSHOW at 1280×720 with no read failure (DSHOW reports FPS as 0.0; measured
30 FPS in the probe). Indices can change after reconnecting.

Not yet done on the C920e: autofocus/exposure locking (DSHOW accepted
`AUTOFOCUS=0`/`FOCUS=20` writes, but read back AF=2.0, so the lock is
unverified), mounting/tray/lighting, empty-tray `B` calibration stability,
recognition with a model, or any accuracy measurement. Windows commands use
`.venv\Scripts\python.exe` instead of `.venv/bin/python`.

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
