"""Manual serial control and optional supervised-camera bridge for the Uno."""

import io
import json
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

import serial
from PIL import Image, ImageTk
from serial.tools import list_ports

try:
    from .camera_bridge import LevelController, indicator_for_scene, route_for_event
except ImportError:  # Direct execution: python arduino/control_ui.py
    from camera_bridge import LevelController, indicator_for_scene, route_for_event


BAUD = 9600
STEPS_PER_REV = 2048
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def find_c920_index():
    """Windows: DirectShow camera number whose name contains "C920", else None.

    The numbering changes when cameras are replugged or the laptop restarts, so the
    window looks the C920e up by name instead of trusting a fixed number.
    """
    if sys.platform != "win32":
        return None
    try:
        from pygrabber.dshow_graph import FilterGraph
        names = FilterGraph().get_input_devices()
    except Exception:  # pygrabber missing or COM error: fall back to a typed number
        return None
    for index, name in enumerate(names):
        if "C920" in name.upper():
            return index
    return None


class ControlWindow:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Flap-Test (Waste sorter control)")
        # Keyboard shortcuts like the old camera window: S save photo, B empty tray, L flap 1 level,
        # V start/stop recording the camera view to runs/recordings/*.mp4.
        for letter in "sblv":
            for k in (letter, letter.upper()):
                self.root.bind(f"<KeyPress-{k}>", lambda e, key=letter: self.camera_key(key))
        self.port = None
        self.buffer = b""
        self.ready = False
        self.busy = False
        self.steps = None
        self.error_pending = False
        self.last_command = None
        self.home_note = None
        self.camera_process = None
        self.camera_generation = 0
        self.camera_output = queue.Queue()
        self.last_camera_poll = None
        self.camera_last_indicator = None
        self.camera_pending_indicator = None
        self.camera_pending_route = None
        self.camera_pending_revision = None
        self.camera_wait_for_empty = False
        self.camera_last_decision = ""

        self.port_name = tk.StringVar()
        # C920e: index 2 on the Windows PC, 0 on the Mac (1 and 2 there are FaceTime/iPhone).
        # "auto" = look the C920e up by name on Windows; a typed number overrides it.
        self.camera_index = tk.StringVar(value="0" if sys.platform == "darwin" else "auto")
        self.auto_sort = tk.BooleanVar(value=False)
        # Flap 1 auto level from the camera's tray-edge measurement (nudge +/-, then Z).
        self.auto_level = tk.BooleanVar(value=True)  # checks at start and after every sort; needs a saved level (L)
        self.level = LevelController()
        self.level_state = "unknown"  # ok / tilted / unknown (after every sort until measured)
        self.tray_empty = False
        self.sort_done_at = float("-inf")
        self.level_status = tk.StringVar(value="Flap 1 level: waiting for camera (카메라 대기)")
        self.camera_status = tk.StringVar(value="Camera off (카메라 꺼짐)")
        self.zero_confirmed = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value="Not connected (연결 안 됨)")
        self.angle1 = tk.StringVar(value="—")
        self.angle2 = tk.StringVar(value="—")
        self.motion_buttons = []
        self.sort_buttons = []

        # Live camera picture (written by waste_sorter --preview-file) left, controls right.
        self.preview_file = PROJECT_ROOT / "runs/camera_preview.jpg"
        self.preview_mtime = None
        self.preview_image = None
        self.video = ttk.Label(root, text="Camera off (카메라 꺼짐)", anchor="center", width=60)
        self.video.grid(row=0, column=0, sticky="nsew", padx=(16, 0), pady=16)
        frame = ttk.Frame(root, padding=16)
        frame.grid(row=0, column=1, sticky="nsew")
        root.columnconfigure(0, weight=1)

        connection = ttk.LabelFrame(frame, text="Connection (연결)", padding=10)
        connection.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        connection.columnconfigure(0, weight=1)
        self.port_menu = ttk.Combobox(connection, textvariable=self.port_name, state="readonly", width=30)
        self.port_menu.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        ttk.Button(connection, text="Scan ports (포트 찾기)", command=self.refresh_ports).grid(row=0, column=1, padx=3)
        self.connect_button = ttk.Button(connection, text="Connect (연결)", command=self.toggle_connection)
        self.connect_button.grid(row=0, column=2, padx=(3, 0))
        ttk.Label(connection, textvariable=self.status).grid(row=1, column=0, columnspan=3, sticky="w", pady=(8, 0))

        position = ttk.LabelFrame(frame, text="Position (위치, 스텝 수로 추정)", padding=10)
        position.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        position.columnconfigure(1, weight=1)
        ttk.Label(position, text="Flap 1").grid(row=0, column=0, sticky="w", padx=(0, 15))
        ttk.Label(position, textvariable=self.angle1, font=("TkDefaultFont", 18, "bold")).grid(
            row=0, column=1, sticky="w"
        )
        ttk.Label(position, text="Flap 2").grid(row=1, column=0, sticky="w", padx=(0, 15))
        ttk.Label(position, textvariable=self.angle2, font=("TkDefaultFont", 18, "bold")).grid(
            row=1, column=1, sticky="w"
        )
        self.reference_check = ttk.Checkbutton(
            position,
            text="Checked: both flaps are really at 0° (두 플랩 모두 0° 확인함)",
            variable=self.zero_confirmed,
            command=self.update_controls,
        )
        self.reference_check.grid(row=2, column=0, columnspan=2, sticky="w", pady=(8, 0))

        sorting = ttk.LabelFrame(frame, text="Sort route (분류 동작, 두 플랩 0°일 때만)", padding=10)
        sorting.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        for col, (label, command) in enumerate(
            (("Paper (종이)", "P"), ("Recycling (재활용)", "R"), ("General (일반)", "G"))
        ):
            button = ttk.Button(sorting, text=label, command=lambda c=command: self.send(c))
            button.grid(row=0, column=col, padx=3)
            self.motion_buttons.append(button)
            self.sort_buttons.append(button)
        for col, (label, command) in enumerate(
            (("Analysing (분석중, 노랑)", "Y"), ("Ready (준비, 초록)", "I"),
             ("Too much trash (너무 많음, 빨강)", "T"), ("Error (오류, 빨강)", "E"))
        ):
            button = ttk.Button(sorting, text=label, command=lambda c=command: self.send(c))
            button.grid(row=1, column=col, padx=3, pady=(6, 0), sticky="w")
            self.motion_buttons.append(button)
            self.sort_buttons.append(button)

        manual = ttk.LabelFrame(frame, text="Single flap (플랩 하나씩)", padding=10)
        manual.grid(row=3, column=0, sticky="ew", pady=(0, 10))
        ttk.Label(manual, text="Flap 1").grid(row=0, column=0, sticky="w")
        ttk.Label(manual, text="Flap 2").grid(row=1, column=0, sticky="w")
        rows = (
            (("+80°", "1"), ("−80°", "2"), ("0°", "0"), ("+ step (조금)", "+"), ("− step (조금)", "-"),
             ("Find zero (IR 센서로 0° 찾기)", "H")),
            (("Open (열기)", "3"), ("Close / 0° (닫기)", "4"), ("+ step (조금)", ">"), ("− step (조금)", "<")),
        )
        for row, entries in enumerate(rows):
            for col, (label, command) in enumerate(entries, start=1):
                button = ttk.Button(manual, text=str(label), command=lambda c=command: self.send(c))
                button.grid(row=row, column=col, padx=3, pady=3)
                self.motion_buttons.append(button)

        reference = ttk.LabelFrame(frame, text="Set zero point (0° 기준 설정)", padding=10)
        reference.grid(row=4, column=0, sticky="ew", pady=(0, 10))
        ttk.Label(
            reference,
            text="Press only if that flap is really at the 0° position. (플랩이 실제로 0°일 때만 누르세요)",
            wraplength=560,
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))
        for col, (label, command) in enumerate((("Flap 1 = 0°", "Z"), ("Flap 2 = 0°", "X"))):
            button = ttk.Button(reference, text=label, command=lambda c=command: self.send(c))
            button.grid(row=1, column=col, padx=3)
            self.motion_buttons.append(button)

        camera = ttk.LabelFrame(frame, text="Camera (카메라, 물건은 하나씩)", padding=10)
        camera.grid(row=5, column=0, sticky="ew", pady=(0, 10))
        ttk.Label(camera, text="Camera index (카메라 번호)").grid(row=0, column=0, sticky="w")
        ttk.Entry(camera, textvariable=self.camera_index, width=4).grid(row=0, column=1, padx=5)
        self.camera_button = ttk.Button(camera, text="Start camera (카메라 켜기)", command=self.toggle_camera)
        self.camera_button.grid(row=0, column=2, padx=5)
        self.auto_check = ttk.Checkbutton(
            camera, text="Auto sort (자동 분류: 인식하면 플랩 작동)", variable=self.auto_sort
        )
        self.auto_check.grid(row=0, column=3, padx=5)
        keys = ttk.Frame(camera)
        keys.grid(row=5, column=0, columnspan=4, sticky="w", pady=(8, 0))
        for col, (label, key) in enumerate((("Tray empty (B, 빈 트레이)", "b"),
                                            ("Flap 1 is level (L, 수평 저장)", "l"),
                                            ("Save image (S, 저장)", "s"),
                                            ("Record video (V, 녹화 시작/정지)", "v"))):
            ttk.Button(keys, text=label, command=lambda k=key: self.camera_key(k)).grid(row=0, column=col, padx=3)
        ttk.Label(camera, textvariable=self.camera_status, wraplength=550).grid(
            row=1, column=0, columnspan=4, sticky="w", pady=(8, 0)
        )
        ttk.Label(
            camera,
            text="Supervise it: an unsure single item goes to General. (지켜보면서 사용, 애매하면 일반으로)",
            wraplength=560,
        ).grid(row=2, column=0, columnspan=4, sticky="w", pady=(6, 0))
        ttk.Checkbutton(
            camera, text="Auto level flap 1 (플랩1 자동 수평: 카메라로 확인 후 조금씩 보정)",
            variable=self.auto_level, command=self.level.reset,
        ).grid(row=3, column=0, columnspan=4, sticky="w", pady=(6, 0))
        ttk.Label(camera, textvariable=self.level_status, wraplength=550).grid(
            row=4, column=0, columnspan=4, sticky="w", pady=(2, 0)
        )

        self.stop_button = ttk.Button(frame, text="STOP (정지)", command=self.stop)
        self.stop_button.grid(row=6, column=0, sticky="ew")
        ttk.Label(
            frame,
            text="STOP ends the motor steps. Angles are counted steps, not sensor readings. (각도는 센서값이 아니라 계산값)",
            wraplength=560,
        ).grid(row=7, column=0, sticky="w", pady=(8, 0))

        self.refresh_ports()
        self.update_controls()
        root.after(40, self.poll_serial)
        root.after(100, self.poll_camera)
        root.after(80, self.show_preview)
        root.protocol("WM_DELETE_WINDOW", self.close)

    def refresh_ports(self):
        ports = [item.device for item in list_ports.comports()]
        ports.sort(key=lambda name: ("usbmodem" not in name and "usbserial" not in name, name))
        self.port_menu["values"] = ports
        if self.port_name.get() not in ports:
            self.port_name.set(ports[0] if ports else "")

    def toggle_camera(self):
        if self.camera_process is not None:
            self.stop_camera()
            return
        if (self.port is None or not self.ready or self.busy
                or self.steps != (0, 0) or not self.zero_confirmed.get()):
            self.camera_status.set("Connect first and confirm both flaps are at 0° (먼저 연결하고 0° 확인 체크)")
            return
        typed = self.camera_index.get().strip().lower()
        if typed == "auto":
            index = find_c920_index()
            if index is None:
                self.camera_status.set("C920 camera not found: plug it in, or type its number (카메라 번호 입력)")
                return
        else:
            try:
                index = int(typed)
            except ValueError:
                self.camera_status.set("Camera index must be a number or auto")
                return
        weights = PROJECT_ROOT / "weights/round2j_s_best.pt"
        if not weights.is_file():
            self.camera_status.set("Model missing: weights/round2j_s_best.pt")
            return
        args = [sys.executable, "-m", "waste_sorter", "--camera", str(index),
                "--weights", str(weights), "--config", "config/device_3bin.json",
                "--device", "auto", "--status-json",  # CUDA GPU if present, else Apple MPS, else CPU
                "--preview-file", str(self.preview_file)]
        self.preview_file.parent.mkdir(exist_ok=True)
        try:
            process = subprocess.Popen(
                args, cwd=PROJECT_ROOT, stdout=subprocess.PIPE, stdin=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, bufsize=1,
                # Windows would otherwise decode the child's output with the local code page (cp949).
                encoding="utf-8", errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            )
        except OSError as exc:
            self.camera_status.set(f"Camera could not start: {exc}")
            return
        self.camera_process = process
        self.camera_generation += 1
        generation = self.camera_generation
        self.camera_pending_indicator = None
        self.camera_pending_route = None
        self.camera_pending_revision = None
        self.camera_last_indicator = None
        self.camera_wait_for_empty = False
        self.camera_last_decision = ""
        self.camera_status.set("Camera starting (~20 s); then with the tray EMPTY press 'Tray empty (B)' (트레이 비우고 B)")
        threading.Thread(target=self.read_camera_output, args=(process, generation), daemon=True).start()
        self.update_controls()

    def camera_key(self, key):
        process = self.camera_process
        if process is None or process.poll() is not None:
            self.camera_status.set("Camera is not running (카메라 꺼짐)")
            return
        try:
            process.stdin.write(key + "\n")
            process.stdin.flush()
        except OSError:
            return
        if key == "l":
            self.level.reset()
            self.level_status.set("Flap 1 level: saved as reference if the tray was empty and still")

    def show_preview(self):
        try:
            mtime = self.preview_file.stat().st_mtime_ns
        except OSError:
            mtime = None
        if self.camera_process is not None and mtime is not None and mtime != self.preview_mtime:
            self.preview_mtime = mtime
            try:
                # Read the bytes first so the file is not held open: on Windows an open file
                # makes the camera's os.replace() fail.
                image = Image.open(io.BytesIO(self.preview_file.read_bytes()))
                image.load()
            except OSError:
                image = None  # caught mid-write; next frame
            if image is not None:
                width = max(480, self.video.winfo_width() - 4)
                if width != image.width:
                    image = image.resize((width, int(image.height * width / image.width)), Image.BILINEAR)
                self.preview_image = ImageTk.PhotoImage(image)
                self.video.configure(image=self.preview_image, text="")
        elif self.camera_process is None and self.preview_image is not None:
            self.preview_image = None
            self.video.configure(image="", text="Camera off (카메라 꺼짐)")
        self.root.after(40, self.show_preview)

    def read_camera_output(self, process, generation):
        for line in process.stdout:
            # Stamp the arrival time here: this thread keeps reading even while the window is busy
            # (dragged, resized), so a decision is not judged stale just because the window was slow.
            self.camera_output.put((generation, "line", line.strip(), time.monotonic()))
        self.camera_output.put((generation, "exit", process.wait(), time.monotonic()))

    def stop_camera(self):
        process = self.camera_process
        if process is None:
            return
        self.camera_process = None
        self.camera_generation += 1
        self.camera_pending_indicator = None
        self.camera_pending_route = None
        self.camera_pending_revision = None
        self.camera_wait_for_empty = False
        self.auto_sort.set(False)
        if process.poll() is None:
            process.terminate()
        self.camera_status.set("Camera stopped; reset the light with Ready if needed")
        self.update_controls()

    def poll_camera(self):
        now = time.monotonic()
        if self.last_camera_poll is not None and now - self.last_camera_poll > 1.0:
            with open(PROJECT_ROOT / "runs/camera_events.log", "a", encoding="utf-8") as log:
                log.write(f"{time.strftime('%H:%M:%S')} window was busy for {now - self.last_camera_poll:.1f}s\n")
        self.last_camera_poll = now
        for _ in range(50):
            try:
                generation, kind, payload, received_at = self.camera_output.get_nowait()
            except queue.Empty:
                break
            if generation != self.camera_generation:
                continue
            if kind == "exit":
                self.camera_process = None
                self.auto_sort.set(False)
                self.camera_pending_route = None
                self.camera_pending_revision = None
                self.camera_pending_indicator = "E"
                self.camera_status.set(f"Camera exited (code {payload}); check the tray")
                self.update_controls()
                continue
            with open(PROJECT_ROOT / "runs/camera_events.log", "a", encoding="utf-8") as log:
                log.write(f"{time.strftime('%H:%M:%S')} steps={self.steps} auto={self.auto_sort.get()} "
                          f"wait_empty={self.camera_wait_for_empty} busy={self.busy} {payload}\n")
            try:
                event = json.loads(payload)
            except (ValueError, TypeError):
                if payload:
                    self.camera_status.set(payload[:140])
                continue
            if not isinstance(event, dict):
                continue
            if event.get("type") == "scene":
                self.handle_camera_scene(event)
            elif event.get("type") == "level":
                self.handle_camera_level(event)
            elif "event_id" in event:
                self.handle_camera_route(event, received_at)
        if self.camera_output.empty():
            self.pump_camera_commands()
        self.root.after(100, self.poll_camera)

    def handle_camera_scene(self, event):
        # Auto level only works on an empty tray: waiting trash is sorted first (owner's choice).
        self.tray_empty = bool(event.get("empty"))
        if self.camera_wait_for_empty:
            if not event.get("empty"):
                return
            self.camera_wait_for_empty = False
        count = event.get("detected_count", 0)
        regions = event.get("foreground_count", 0)
        status = event.get("status", "")
        if self.camera_pending_route is not None and (
            event.get("empty") or count != 1 or regions != 1
            or str(status).startswith("ERROR_")
            or event.get("scene_revision") != self.camera_pending_revision
        ):
            self.camera_pending_route = None
            self.camera_pending_revision = None
        if count >= 2 or regions >= 2:
            self.camera_status.set("Too much trash: two or more objects/regions seen (물건이 2개 이상)")
        elif event.get("empty"):
            self.camera_last_decision = ""
            self.camera_status.set("Tray empty; ready (트레이 비었음, 준비)")
        elif status == "LATCHED":
            # Keep the last decision visible while the camera waits for an empty tray.
            self.camera_status.set(self.camera_last_decision + "Remove the item to rearm (물건을 치우면 다음 인식)")
            return
        elif count or regions:
            self.camera_status.set(f"Analysing: {count} detected, camera status {status}")
        else:
            self.camera_status.set(f"Camera status: {status}")
        indicator = indicator_for_scene(event)
        if indicator and indicator != self.camera_last_indicator:
            self.camera_pending_indicator = indicator

    def handle_camera_route(self, event, received_at=None):
        if self.camera_wait_for_empty:
            return
        # Age is measured at arrival. Later events still queued behind this one (motion, a new item)
        # cancel it in handle_camera_scene before pump_camera_commands runs on an empty queue.
        route = route_for_event(event, now=received_at)
        if route is None:
            self.camera_status.set("Camera decision blocked: not clearly one single object (물건 하나로 확실하지 않음)")
            return
        if not self.auto_sort.get():
            self.camera_last_decision = f"Suggestion: {event['command'].upper()} (auto sort off / 자동 분류 꺼짐). "
            self.camera_status.set(self.camera_last_decision)
            return
        if not self.zero_confirmed.get() or self.steps is None or self.steps[1] != 0 or (
                self.steps[0] != 0 and not self.auto_level.get()):
            self.camera_status.set("Sorting blocked: check flap zero point (플랩 0° 확인 필요)")
            return
        self.camera_pending_route = route
        self.camera_pending_revision = event.get("scene_revision")
        self.camera_pending_indicator = None
        self.camera_last_decision = (
            "UNSURE → GENERAL (애매해서 일반으로). " if event["status"] == "UNSURE"
            else f"Sorting (분류): {event['command'].upper()}. "
        )
        self.camera_status.set(self.camera_last_decision)

    def handle_camera_level(self, event):
        dy = event.get("dy_px")
        observed_at = event.get("observed_at")
        if not isinstance(dy, (int, float)) or not isinstance(observed_at, (int, float)):
            return
        self.level_state = "ok" if abs(dy) <= self.level.tolerance() else "tilted"
        state = "LEVEL OK (수평)" if self.level_state == "ok" else "TILTED (기울어짐)"
        self.level_status.set(f"Flap 1 level: {state}, tray edge {dy:+.1f}px")
        if self.level.gave_up:
            self.level_status.set(f"Flap 1 level: auto level gave up, edge {dy:+.1f}px - set it by hand "
                                  "(자동 수평 실패: 손으로 맞추고 Flap 1 = 0°)")
            return
        if (not self.auto_level.get() or self.port is None or not self.ready or self.busy
                or self.steps is None or self.steps[1] != 0 or not self.zero_confirmed.get()
                or not self.tray_empty or self.camera_pending_route is not None):
            return
        command = self.level.decide(dy, self.steps[0], observed_at)
        sent = command is not None and self.send(command, from_camera=True)
        if command is not None and not sent and command in "+-":
            self.level.nudges -= 1  # never reached the Arduino; do not count it
            self.level.pending = None
        with open(PROJECT_ROOT / "runs/level_log.txt", "a", encoding="utf-8") as log:
            log.write(f"{time.strftime('%H:%M:%S')} dy={dy:+.2f} steps={self.steps} cmd={command} sent={sent} "
                      f"sign={self.level.sign} step_px={self.level.step_px} nudges={self.level.nudges} "
                      f"gave_up={self.level.gave_up}" + "\n")
        if sent:
            self.level_status.set(
                f"Flap 1 level: edge {dy:+.1f}px -> "
                + ("set zero here (여기를 0°로)" if command == "Z" else f"nudge {command} (보정 중)")
            )

    def pump_camera_commands(self):
        if self.port is None or not self.ready or self.busy or not self.zero_confirmed.get():
            return
        if (self.camera_pending_route is not None and self.auto_level.get() and self.steps is not None
                and self.steps[1] == 0 and self.steps[0] != 0):
            # Flap 1 was moved by auto-level nudges and not finished: take where it stands (the camera's
            # best level so far) as 0, so the route can run. Routes are relative moves anyway.
            if self.send("Z", from_camera=True):
                self.level.reset()
            return
        if self.steps != (0, 0):
            return
        if self.camera_pending_route is not None:
            route = self.camera_pending_route
            self.camera_pending_route = None
            self.camera_pending_revision = None
            self.camera_pending_indicator = None
            if self.auto_sort.get():
                if self.send(route, from_camera=True):
                    self.camera_wait_for_empty = True
            return
        indicator = self.camera_pending_indicator
        self.camera_pending_indicator = None
        if indicator is not None and indicator != self.camera_last_indicator:
            if self.send(indicator, from_camera=True):
                self.camera_last_indicator = indicator

    def toggle_connection(self):
        if self.port is not None:
            self.stop_camera()
            self.disconnect()
            return
        name = self.port_name.get()
        if not name:
            self.status.set("No serial port found (포트 없음)")
            return
        try:
            self.port = serial.Serial(name, BAUD, timeout=0, write_timeout=0.5)
        except (serial.SerialException, OSError) as exc:
            messagebox.showerror("Connection failed (연결 실패)", str(exc))
            return
        self.buffer = b""
        self.ready = False
        self.busy = False
        self.steps = None
        self.last_command = None
        self.zero_confirmed.set(False)
        self.angle1.set("—")
        self.angle2.set("—")
        self.status.set("Connected; waiting for Arduino restart …")
        self.update_controls()
        self.root.after(2000, self.query_position)

    def query_position(self):
        if self.port is not None and not self.ready and not self.busy:
            self.write("?")

    def write(self, command: str):
        try:
            self.port.write(command.encode("ascii"))
            return True
        except (serial.SerialException, OSError) as exc:
            self.disconnect(f"Connection lost (연결 끊김): {exc}")
            return False

    def send(self, command: str, from_camera=False):
        if (
            self.port is None or not self.ready or self.busy
            or self.steps is None or not self.zero_confirmed.get()
            or (self.camera_process is not None and not from_camera)
        ):
            return False
        if command in "PRGYITE" and self.steps != (0, 0):
            self.status.set("Move both flaps to 0° first (두 플랩을 먼저 0°로)")
            return False
        if self.write(command):
            self.last_command = command
            self.busy = True
            self.error_pending = False
            self.status.set("Command running …")
            self.update_controls()
            return True
        return False

    def stop(self):
        if self.port is not None and self.busy and self.write("!"):
            self.status.set("Stop requested …")

    def poll_serial(self):
        if self.port is not None:
            try:
                count = self.port.in_waiting
                if count:
                    self.buffer += self.port.read(count)
                    if len(self.buffer) > 1024:
                        self.buffer = b""
                        self.status.set("Serial message too long; dropped")
                    while b"\n" in self.buffer:
                        line, self.buffer = self.buffer.split(b"\n", 1)
                        self.handle_line(line.decode("ascii", errors="replace").strip())
            except (serial.SerialException, OSError) as exc:
                self.disconnect(f"Connection lost (연결 끊김): {exc}")
        self.root.after(40, self.poll_serial)

    def handle_line(self, line: str):
        if line == "STARTING":
            self.ready = False
            self.status.set("Arduino starting: 10 seconds red (아두이노 시작중, 10초)")
        elif line == "READY":
            self.ready = True
            self.busy = False
            self.steps = None
            self.error_pending = False
            self.last_command = None
            self.zero_confirmed.set(False)
            self.angle1.set("—")
            self.angle2.set("—")
            self.status.set("Arduino ready; check both flaps are at 0° and tick the box (준비됨: 0° 확인 후 체크)")
        elif line.startswith("POS "):
            parts = line.split()
            if len(parts) != 3:
                return
            try:
                self.steps = (int(parts[1]), int(parts[2]))
            except ValueError:
                return
            self.angle1.set(f"{self.steps[0] * 360 / STEPS_PER_REV:+.1f}°")
            self.angle2.set(f"{self.steps[1] * 360 / STEPS_PER_REV:+.1f}°")
        elif line.startswith("HOME "):
            try:
                drift = int(line.split()[1])
            except (IndexError, ValueError):
                return
            self.home_note = (f"Flap 1 zero found by IR sensor (센서로 0° 찾음): drift {drift:+d} steps "
                              f"({drift * 360 / STEPS_PER_REV:+.1f}°), corrected")
        elif line == "BUSY":
            self.status.set("Moving … (움직이는 중)")
        elif line.startswith("ERROR "):
            self.error_pending = True
            self.status.set(f"Arduino error: {line[6:]}")
        elif line == "DONE":
            self.busy = False
            if self.last_command in ("+", "-", "Z", "P", "R", "G"):
                self.level.motion_done(time.monotonic())
            if self.last_command in ("P", "R", "G"):
                self.level_state = "unknown"
                self.sort_done_at = time.monotonic()
                self.level.reset()
                self.level.motion_done(time.monotonic())
            if not self.error_pending:
                labels = {"Y": "Analysing", "T": "Too much trash", "E": "Error / check trash"}
                self.status.set(self.home_note or labels.get(self.last_command, "Ready"))
                if self.camera_process is not None and self.last_command in ("P", "R", "G"):
                    self.camera_last_indicator = "I"
            self.home_note = None
            self.error_pending = False
            self.last_command = None
            self.pump_camera_commands()
        elif line == "STOPPED":
            self.busy = False
            self.last_command = None
            self.camera_pending_route = None
            self.camera_pending_revision = None
            self.auto_sort.set(False)
            self.status.set("Stopped; check flap positions (정지됨: 플랩 위치 확인)")
        self.update_controls()

    def update_controls(self):
        connected = self.port is not None
        camera_running = self.camera_process is not None
        active = (
            connected and self.ready and self.steps is not None
            and self.zero_confirmed.get() and not self.busy
        )
        for button in self.motion_buttons:
            button.configure(state="normal" if active and not camera_running else "disabled")
        for button in self.sort_buttons:
            button.configure(state="normal" if active and not camera_running and self.steps == (0, 0) else "disabled")
        self.stop_button.configure(state="normal" if connected and self.busy else "disabled")
        self.reference_check.configure(
            state="normal" if connected and self.ready and self.steps is not None and not self.busy and not camera_running
            else "disabled"
        )
        self.connect_button.configure(
            text="Disconnect (연결 끊기)" if connected else "Connect (연결)",
            state="disabled" if self.busy or camera_running else "normal",
        )
        self.camera_button.configure(
            text="Stop camera (카메라 끄기)" if camera_running else "Start camera (카메라 켜기)",
            state="normal" if camera_running or (active and self.steps == (0, 0)) else "disabled",
        )
        self.auto_check.configure(state="normal" if camera_running else "disabled")

    def disconnect(self, status="Not connected (연결 안 됨)"):
        self.stop_camera()
        if self.port is not None:
            try:
                self.port.close()
            except (serial.SerialException, OSError):
                pass
        self.port = None
        self.ready = False
        self.busy = False
        self.steps = None
        self.last_command = None
        self.zero_confirmed.set(False)
        self.buffer = b""
        self.angle1.set("—")
        self.angle2.set("—")
        self.status.set(status)
        self.update_controls()

    def close(self):
        self.stop_camera()
        if self.busy:
            self.stop()
            self.status.set("Stop requested; close again after it confirms")
            return
        self.disconnect()
        self.root.destroy()


def autostart(window, tries=60):
    """Connect, confirm 0° (the operator set both flaps to 0 before launching) and start the camera."""
    if window.port is None:
        window.toggle_connection()
    if window.ready and not window.busy and window.steps == (0, 0):
        window.zero_confirmed.set(True)
        window.update_controls()
        window.toggle_camera()
        return
    if tries:
        window.root.after(500, autostart, window, tries - 1)


if __name__ == "__main__":
    window = ControlWindow(tk.Tk())
    if "--autostart" in sys.argv:
        window.root.after(500, autostart, window)
    window.root.mainloop()
