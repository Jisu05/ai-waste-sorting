"""Supervised Flap 1 calibration run: camera tray taper after known stepper moves.

Measures (1) how many pixels of tray taper one nudge (10 full steps) gives in each
direction and (2) how far Flap 1 drifts after each G (+80°) and R (-80°) route, which
shows the steps lost per direction. Needs: Uno with sorter_test firmware, motor power
on, both flaps at 0 (opening the port resets the Uno, which then calls this 0), empty
tray, no hands in view. Results: printed table and CSV in runs/.

    .venv/bin/python arduino/level_calibration.py --port /dev/cu.usbmodem1201 --camera 0
"""
import argparse
import csv
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import serial

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
from waste_sorter.level import tray_taper  # noqa: E402


class Uno:
    def __init__(self, port):
        self.port = serial.Serial(port, 9600, timeout=0.2)
        self.steps = None
        self.wait_for("READY", 25)

    def lines(self, timeout):
        end = time.monotonic() + timeout
        buffer = b""
        while time.monotonic() < end:
            buffer += self.port.read(64)
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                line = line.decode(errors="replace").strip()
                if line.startswith("POS "):
                    self.steps = tuple(int(v) for v in line.split()[1:3])
                yield line

    def wait_for(self, word, timeout):
        for line in self.lines(timeout):
            if line == word:
                return
        raise TimeoutError(f"no {word} from the Uno")

    def run(self, command, timeout=30):
        self.port.write(command.encode())
        for line in self.lines(timeout):
            if line == "DONE":
                return
            if line.startswith(("ERROR", "STOPPED")):
                raise RuntimeError(f"{command}: {line}")
        raise TimeoutError(f"{command}: no DONE")


class Camera:
    def __init__(self, index, cfg):
        backend = cv2.CAP_AVFOUNDATION if sys.platform == "darwin" else cv2.CAP_ANY
        self.cap = cv2.VideoCapture(index, backend)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        if not self.cap.isOpened():
            raise SystemExit("camera unavailable")
        self.cfg = cfg

    def taper(self, settle=1.5, frames=20):
        end = time.monotonic() + settle  # let the flap stop swinging; drop buffered frames
        while time.monotonic() < end:
            self.cap.read()
        values = []
        for _ in range(frames):
            ok, frame = self.cap.read()
            value = tray_taper(frame, self.cfg) if ok else None
            if value is not None:
                values.append(value)
        if len(values) < frames // 2:
            return float("nan"), float("nan"), len(values)
        return float(np.median(values)), float(np.std(values)), len(values)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", default="/dev/cu.usbmodem1201")
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--config", default="config/device_3bin.json")
    parser.add_argument("--nudges", type=int, default=3, help="nudges each way (10 steps each)")
    parser.add_argument("--cycles", type=int, default=3, help="G and R routes each")
    args = parser.parse_args()
    cfg = json.loads((PROJECT_ROOT / args.config).read_text())["level_check"]
    camera = Camera(args.camera, cfg)
    print("Opening the port resets the Uno; waiting for READY ...", flush=True)
    uno = Uno(args.port)
    rows = []

    def record(label):
        value, spread, valid = camera.taper()
        rows.append({"label": label, "firmware_steps": uno.steps[0] if uno.steps else "",
                     "taper_px": round(value, 2), "std_px": round(spread, 2), "valid_frames": valid})
        print(f"{label:<14} steps={rows[-1]['firmware_steps']!s:>5}  taper {value:+7.2f} px "
              f"(std {spread:.2f}, {valid} frames)", flush=True)
        return value

    start = record("start")
    plan = (["+"] * args.nudges + ["-"] * args.nudges
            + ["-"] * args.nudges + ["+"] * args.nudges)
    for n, command in enumerate(plan, 1):
        uno.run(command)
        value = record(f"nudge {n} {command}")
        if n == args.nudges and not abs(value - start) >= 1.0:
            uno.run("-" * args.nudges)  # back to the start before giving up
            raise SystemExit("Taper did not change after the nudges: motor power off or camera not "
                             "on the tray?")
    for route in "G" * args.cycles + "R" * args.cycles:
        uno.run(route, timeout=60)
        record(f"after {route}")
    out = PROJECT_ROOT / "runs" / f"level_calibration_{time.strftime('%Y%m%d-%H%M%S')}.csv"
    out.parent.mkdir(exist_ok=True)
    with out.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print("CSV:", out)


if __name__ == "__main__":
    main()
