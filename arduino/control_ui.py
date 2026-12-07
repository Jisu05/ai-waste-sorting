"""Manual serial control and optional supervised-camera bridge for the Uno."""

import json
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

import serial
from serial.tools import list_ports

try:
    from .camera_bridge import indicator_for_scene, route_for_event
except ImportError:  # Direct execution: python arduino/control_ui.py
    from camera_bridge import indicator_for_scene, route_for_event


BAUD = 9600
STEPS_PER_REV = 2048
PROJECT_ROOT = Path(__file__).resolve().parent.parent


class ControlWindow:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Flap-Test")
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
        self.camera_last_indicator = None
        self.camera_pending_indicator = None
        self.camera_pending_route = None
        self.camera_pending_revision = None
        self.camera_wait_for_empty = False

        self.port_name = tk.StringVar()
        self.camera_index = tk.StringVar(value="0")
        self.auto_sort = tk.BooleanVar(value=False)
        self.camera_status = tk.StringVar(value="Kamera aus")
        self.zero_confirmed = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value="Nicht verbunden")
        self.angle1 = tk.StringVar(value="—")
        self.angle2 = tk.StringVar(value="—")
        self.motion_buttons = []
        self.sort_buttons = []

        frame = ttk.Frame(root, padding=16)
        frame.grid(sticky="nsew")
        root.columnconfigure(0, weight=1)

        connection = ttk.LabelFrame(frame, text="Verbindung", padding=10)
        connection.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        connection.columnconfigure(0, weight=1)
        self.port_menu = ttk.Combobox(connection, textvariable=self.port_name, state="readonly", width=30)
        self.port_menu.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        ttk.Button(connection, text="Ports suchen", command=self.refresh_ports).grid(row=0, column=1, padx=3)
        self.connect_button = ttk.Button(connection, text="Verbinden", command=self.toggle_connection)
        self.connect_button.grid(row=0, column=2, padx=(3, 0))
        ttk.Label(connection, textvariable=self.status).grid(row=1, column=0, columnspan=3, sticky="w", pady=(8, 0))

        position = ttk.LabelFrame(frame, text="Position (aus Schritten geschätzt)", padding=10)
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
            text="Startlage beider Flaps bei 0° geprüft",
            variable=self.zero_confirmed,
            command=self.update_controls,
        )
        self.reference_check.grid(row=2, column=0, columnspan=2, sticky="w", pady=(8, 0))

        sorting = ttk.LabelFrame(frame, text="Sortierablauf (startet nur bei 0° / 0°)", padding=10)
        sorting.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        for col, (label, command) in enumerate(
            (("Paper", "P"), ("Recycling", "R"), ("General", "G"))
        ):
            button = ttk.Button(sorting, text=label, command=lambda c=command: self.send(c))
            button.grid(row=0, column=col, padx=3)
            self.motion_buttons.append(button)
            self.sort_buttons.append(button)
        for col, (label, command) in enumerate(
            (("Analyse (gelb)", "Y"), ("Bereit (grün)", "I"),
             ("Zu viel Müll (rot)", "T"), ("Fehler (rot)", "E"))
        ):
            button = ttk.Button(sorting, text=label, command=lambda c=command: self.send(c))
            button.grid(row=1, column=col, padx=3, pady=(6, 0), sticky="w")
            self.motion_buttons.append(button)
            self.sort_buttons.append(button)

        manual = ttk.LabelFrame(frame, text="Flaps einzeln", padding=10)
        manual.grid(row=3, column=0, sticky="ew", pady=(0, 10))
        ttk.Label(manual, text="Flap 1").grid(row=0, column=0, sticky="w")
        ttk.Label(manual, text="Flap 2").grid(row=1, column=0, sticky="w")
        rows = (
            (("+80°", "1"), ("−80°", "2"), ("0°", "0"), ("+ Schritt", "+"), ("− Schritt", "-"),
             ("Nullpunkt suchen", "H")),
            (("Offen", "3"), ("Zu / 0°", "4"), ("+ Schritt", ">"), ("− Schritt", "<")),
        )
        for row, entries in enumerate(rows):
            for col, (label, command) in enumerate(entries, start=1):
                button = ttk.Button(manual, text=str(label), command=lambda c=command: self.send(c))
                button.grid(row=row, column=col, padx=3, pady=3)
                self.motion_buttons.append(button)

        reference = ttk.LabelFrame(frame, text="Nullpunkt setzen", padding=10)
        reference.grid(row=4, column=0, sticky="ew", pady=(0, 10))
        ttk.Label(
            reference,
            text="Nur drücken, wenn die betreffende Klappe tatsächlich in der 0°-Stellung steht.",
            wraplength=560,
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))
        for col, (label, command) in enumerate((("Flap 1 = 0°", "Z"), ("Flap 2 = 0°", "X"))):
            button = ttk.Button(reference, text=label, command=lambda c=command: self.send(c))
            button.grid(row=1, column=col, padx=3)
            self.motion_buttons.append(button)

        camera = ttk.LabelFrame(frame, text="Kamera (experimenteller Einzelobjekt-Test)", padding=10)
        camera.grid(row=5, column=0, sticky="ew", pady=(0, 10))
        ttk.Label(camera, text="Kamera-Index").grid(row=0, column=0, sticky="w")
        ttk.Entry(camera, textvariable=self.camera_index, width=4).grid(row=0, column=1, padx=5)
        self.camera_button = ttk.Button(camera, text="Kamera starten", command=self.toggle_camera)
        self.camera_button.grid(row=0, column=2, padx=5)
        self.auto_check = ttk.Checkbutton(
            camera, text="Automatisch sortieren (Test)", variable=self.auto_sort
        )
        self.auto_check.grid(row=0, column=3, padx=5)
        ttk.Label(camera, textvariable=self.camera_status, wraplength=550).grid(
            row=1, column=0, columnspan=4, sticky="w", pady=(8, 0)
        )
        ttk.Label(
            camera,
            text="Nur beaufsichtigt: Das aktuelle Modell ist experimentell; ohne freigegebene Regeln geht ein unklarer Einzelgegenstand nach General.",
            wraplength=560,
        ).grid(row=2, column=0, columnspan=4, sticky="w", pady=(6, 0))

        self.stop_button = ttk.Button(frame, text="Stopp", command=self.stop)
        self.stop_button.grid(row=6, column=0, sticky="ew")
        ttk.Label(
            frame,
            text="Stopp beendet die Schrittfolge. Die Winkel sind keine Sensormesswerte.",
            wraplength=560,
        ).grid(row=7, column=0, sticky="w", pady=(8, 0))

        self.refresh_ports()
        self.update_controls()
        root.after(40, self.poll_serial)
        root.after(100, self.poll_camera)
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
            self.camera_status.set("Erst verbinden und beide echten 0°-Positionen bestätigen")
            return
        try:
            index = int(self.camera_index.get())
        except ValueError:
            self.camera_status.set("Kamera-Index muss eine Zahl sein")
            return
        weights = PROJECT_ROOT / "weights/small_portions_yolo26n.pt"
        if not weights.is_file():
            self.camera_status.set("Experimentelles Modell fehlt unter weights/small_portions_yolo26n.pt")
            return
        args = [sys.executable, "-m", "waste_sorter", "--camera", str(index),
                "--weights", str(weights), "--config", "config/small_portions_demo.json",
                "--status-json"]
        try:
            process = subprocess.Popen(
                args, cwd=PROJECT_ROOT, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, bufsize=1,
            )
        except OSError as exc:
            self.camera_status.set(f"Kamera konnte nicht starten: {exc}")
            return
        self.camera_process = process
        self.camera_generation += 1
        generation = self.camera_generation
        self.camera_pending_indicator = None
        self.camera_pending_route = None
        self.camera_pending_revision = None
        self.camera_last_indicator = None
        self.camera_wait_for_empty = False
        self.camera_status.set("Kamera startet; leere Ablage im Kamerafenster mit B kalibrieren")
        threading.Thread(target=self.read_camera_output, args=(process, generation), daemon=True).start()
        self.update_controls()

    def read_camera_output(self, process, generation):
        for line in process.stdout:
            self.camera_output.put((generation, "line", line.strip()))
        self.camera_output.put((generation, "exit", process.wait()))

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
        self.camera_status.set("Kamera gestoppt; Anzeige bei Bedarf mit Bereit zurücksetzen")
        self.update_controls()

    def poll_camera(self):
        for _ in range(50):
            try:
                generation, kind, payload = self.camera_output.get_nowait()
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
                self.camera_status.set(f"Kamera beendet (Code {payload}); Ablage prüfen")
                self.update_controls()
                continue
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
            elif "event_id" in event:
                self.handle_camera_route(event)
        if self.camera_output.empty():
            self.pump_camera_commands()
        self.root.after(100, self.poll_camera)

    def handle_camera_scene(self, event):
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
            self.camera_status.set("Too much trash: mindestens zwei Objekte/Regionen erkannt")
        elif event.get("empty"):
            self.camera_status.set("Ablage leer; bereit")
        elif status == "LATCHED":
            self.camera_status.set("Kamera wartet auf vollständig leere Ablage")
            return
        elif count or regions:
            self.camera_status.set(f"Analyse: {count} erkannt, Kamera-Status {status}")
        else:
            self.camera_status.set(f"Kamera-Status: {status}")
        indicator = indicator_for_scene(event)
        if indicator and indicator != self.camera_last_indicator:
            self.camera_pending_indicator = indicator

    def handle_camera_route(self, event):
        if self.camera_wait_for_empty:
            return
        route = route_for_event(event)
        if route is None:
            self.camera_status.set("Kameraentscheidung blockiert: Szene nicht eindeutig einzeln")
            return
        if not self.auto_sort.get():
            self.camera_status.set(f"Vorschlag {event['command']}; Automatik ist aus")
            return
        if self.steps != (0, 0) or not self.zero_confirmed.get():
            self.camera_status.set("Sortierung blockiert: Klappen-Nullpunkt prüfen")
            return
        self.camera_pending_route = route
        self.camera_pending_revision = event.get("scene_revision")
        self.camera_pending_indicator = None
        self.camera_status.set(
            "UNSURE → General (Test)" if event["status"] == "UNSURE"
            else f"Sortiere {event['command']}"
        )

    def pump_camera_commands(self):
        if (self.port is None or not self.ready
                or self.busy or self.steps != (0, 0) or not self.zero_confirmed.get()):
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
            self.status.set("Kein serieller Port gefunden")
            return
        try:
            self.port = serial.Serial(name, BAUD, timeout=0, write_timeout=0.5)
        except (serial.SerialException, OSError) as exc:
            messagebox.showerror("Verbindung fehlgeschlagen", str(exc))
            return
        self.buffer = b""
        self.ready = False
        self.busy = False
        self.steps = None
        self.last_command = None
        self.zero_confirmed.set(False)
        self.angle1.set("—")
        self.angle2.set("—")
        self.status.set("Verbunden; warte auf Arduino-Neustart …")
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
            self.disconnect(f"Verbindung verloren: {exc}")
            return False

    def send(self, command: str, from_camera=False):
        if (
            self.port is None or not self.ready or self.busy
            or self.steps is None or not self.zero_confirmed.get()
            or (self.camera_process is not None and not from_camera)
        ):
            return False
        if command in "PRGYITE" and self.steps != (0, 0):
            self.status.set("Beide Flaps zuerst auf 0° fahren")
            return False
        if self.write(command):
            self.last_command = command
            self.busy = True
            self.error_pending = False
            self.status.set("Befehl läuft …")
            self.update_controls()
            return True
        return False

    def stop(self):
        if self.port is not None and self.busy and self.write("!"):
            self.status.set("Stopp angefordert …")

    def poll_serial(self):
        if self.port is not None:
            try:
                count = self.port.in_waiting
                if count:
                    self.buffer += self.port.read(count)
                    if len(self.buffer) > 1024:
                        self.buffer = b""
                        self.status.set("Serielle Meldung zu lang; verworfen")
                    while b"\n" in self.buffer:
                        line, self.buffer = self.buffer.split(b"\n", 1)
                        self.handle_line(line.decode("ascii", errors="replace").strip())
            except (serial.SerialException, OSError) as exc:
                self.disconnect(f"Verbindung verloren: {exc}")
        self.root.after(40, self.poll_serial)

    def handle_line(self, line: str):
        if line == "STARTING":
            self.ready = False
            self.status.set("Arduino startet: 10 Sekunden Rot")
        elif line == "READY":
            self.ready = True
            self.busy = False
            self.steps = None
            self.error_pending = False
            self.last_command = None
            self.zero_confirmed.set(False)
            self.angle1.set("—")
            self.angle2.set("—")
            self.status.set("Arduino bereit; Startlage 0° prüfen und bestätigen")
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
            self.home_note = (f"Flap 1 Nullpunkt per Sensor gefunden: Abweichung {drift:+d} Schritte "
                              f"({drift * 360 / STEPS_PER_REV:+.1f}°), korrigiert")
        elif line == "BUSY":
            self.status.set("Bewegung läuft …")
        elif line.startswith("ERROR "):
            self.error_pending = True
            self.status.set(f"Arduino-Fehler: {line[6:]}")
        elif line == "DONE":
            self.busy = False
            if not self.error_pending:
                labels = {"Y": "Analyse", "T": "Zu viel Müll", "E": "Fehler / Müll prüfen"}
                self.status.set(self.home_note or labels.get(self.last_command, "Bereit"))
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
            self.status.set("Gestoppt; Position der Flaps prüfen")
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
            text="Trennen" if connected else "Verbinden",
            state="disabled" if self.busy or camera_running else "normal",
        )
        self.camera_button.configure(
            text="Kamera stoppen" if camera_running else "Kamera starten",
            state="normal" if camera_running or (active and self.steps == (0, 0)) else "disabled",
        )
        self.auto_check.configure(state="normal" if camera_running else "disabled")

    def disconnect(self, status="Nicht verbunden"):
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
            self.status.set("Stopp angefordert; nach Bestätigung erneut schließen")
            return
        self.disconnect()
        self.root.destroy()


if __name__ == "__main__":
    ControlWindow(tk.Tk()).root.mainloop()
