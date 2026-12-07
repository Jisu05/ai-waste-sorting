"""Step-by-step coil check for the ULN2003 boards with a full observation log.

Each step sets one pin pattern on flap 1 (D8-D11) or flap 2 (D4-D7) with the sorter
sketch's W<hex>/U<hex> command and shows which LEDs (A-D = IN1-IN4) must light on
driver A (pins in IN1..IN4 order) and driver B (reverse order, see PINOUT.md). The
operator clicks the LEDs that actually light, ticks whether each motor moved and saves.
Every saved step goes to a CSV in arduino/coil_check_logs/ (not in Git) and to stdout.
Opening the port resets the Uno; flap 1 is powered again right after the 10 s start.
"""

from __future__ import annotations

import argparse
import csv
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import ttk

import serial
from serial.tools import list_ports

BAUD = 9600
FLAPS = ((1, "W", (8, 9, 10, 11)), (2, "U", (4, 5, 6, 7)))
FLAP_CHOICES = {"Flap 1": (1,), "Flap 2": (2,), "beide": (1, 2)}
PAIR_MASKS = (0b0011, 0b0110, 0b1100, 0b1001, 0b0011)
HOLD_MASK = {1: 0b0011, 2: 0}  # after reset: flap 1 holds phase 0 (D8+D9), flap 2 is off
LED_NAMES = "ABCD"
LIT, DARK, SEEN = "#e8352e", "#d0d0d0", "#ff9f1a"
LOG_DIR = Path(__file__).resolve().parent / "coil_check_logs"
FIELDS = ["zeit", "schritt", "flap", "titel", "pins_high", "soll_A", "ist_A", "soll_B", "ist_B",
          "motor_A_tick", "motor_B_tick", "stimmt", "notiz"]


def leds(mask: int, reverse: bool) -> list[bool]:
    """LED A-D state for a pin mask; driver B sees the flap's pins in reverse order."""
    return [bool(mask >> (3 - i if reverse else i) & 1) for i in range(4)]


def led_text(states: list[bool]) -> str:
    lit = [LED_NAMES[i] for i, on in enumerate(states) if on]
    return "+".join(lit) if lit else "keine"


def build_steps(selected: tuple[int, ...] = (1, 2)) -> list[dict]:
    steps = []
    for flap, prefix, pins in FLAPS:
        if flap not in selected:
            continue

        def pin_text(mask: int, pins=pins) -> str:
            return "+".join(f"D{pins[i]}" for i in range(4) if mask >> i & 1) or "keine"

        hold = HOLD_MASK[flap]
        steps.append({
            "flap": flap, "prefix": prefix, "command": f"{prefix}-", "mask": hold, "pins": pin_text(hold),
            "title": f"Flap {flap} · Ausgangszustand",
            "hint": "Normaler Ruhezustand nach dem Start." + (
                " Flap 1 hält: zwei LEDs pro Platine." if hold else " Flap 2 ist bei 0° stromlos: alles dunkel."),
        })
        for i, pin in enumerate(pins):
            steps.append({
                "flap": flap, "prefix": prefix, "command": f"{prefix}{1 << i:X}", "mask": 1 << i,
                "pins": f"D{pin}", "title": f"Flap {flap} · nur Leitung D{pin}",
                "hint": "Genau eine LED pro Platine, alle anderen aus. Motor darf leicht rucken.",
            })
        for n, mask in enumerate(PAIR_MASKS, start=1):
            steps.append({
                "flap": flap, "prefix": prefix, "command": f"{prefix}{mask:X}", "mask": mask,
                "pins": pin_text(mask), "title": f"Flap {flap} · Schrittfolge {n}/{len(PAIR_MASKS)}",
                "hint": "Zwei benachbarte LEDs pro Platine. Hand auf beide Motoren: jeder sollte "
                        "bei diesem Schritt einmal ticken (Treiber A und B gegenläufig).",
            })
    return steps


class CoilCheck:
    def __init__(self, root: tk.Tk, choice: str = "beide"):
        self.root = root
        self.port: serial.Serial | None = None
        self.buffer = b""
        self.ready = False
        self.pending = 0  # commands still waiting for their DONE
        self.index = -1
        self.flap_var = tk.StringVar(value=choice)
        self.steps = build_steps(FLAP_CHOICES[choice])
        self.saved: dict[int, dict] = {}
        LOG_DIR.mkdir(exist_ok=True)
        self.log_path = LOG_DIR / f"coil_check_{datetime.now():%Y%m%d-%H%M%S}.csv"
        root.title("Spulen-Check ULN2003")
        frame = ttk.Frame(root, padding=14)
        frame.grid(sticky="nsew")

        top = ttk.Frame(frame)
        top.grid(row=0, column=0, sticky="ew")
        ports = [p.device for p in list_ports.comports() if "usbmodem" in p.device or "usbserial" in p.device]
        self.port_var = tk.StringVar(value=ports[0] if ports else "")
        ttk.Combobox(top, textvariable=self.port_var, values=ports, width=24).grid(row=0, column=0)
        self.connect_button = ttk.Button(top, text="Verbinden", command=self.connect)
        self.connect_button.grid(row=0, column=1, padx=6)
        ttk.Label(top, text="Prüfen:").grid(row=0, column=2, padx=(12, 4))
        self.flap_box = ttk.Combobox(top, textvariable=self.flap_var, values=list(FLAP_CHOICES),
                                     state="readonly", width=8)
        self.flap_box.grid(row=0, column=3)
        self.flap_box.bind("<<ComboboxSelected>>", self.choose_flaps)
        self.status = tk.StringVar(value="Port wählen und verbinden. Motor-5V an.")
        ttk.Label(frame, textvariable=self.status, wraplength=680).grid(row=1, column=0, sticky="w", pady=6)

        self.counter = tk.StringVar(value="")
        self.title = tk.StringVar(value="—")
        self.pins = tk.StringVar(value="")
        ttk.Label(frame, textvariable=self.counter).grid(row=2, column=0, sticky="w")
        ttk.Label(frame, textvariable=self.title, font=("TkDefaultFont", 20, "bold")).grid(row=3, column=0, sticky="w")
        ttk.Label(frame, textvariable=self.pins, font=("TkDefaultFont", 13)).grid(row=4, column=0, sticky="w")

        boards = ttk.Frame(frame)
        boards.grid(row=5, column=0, pady=8)
        self.expected_canvas, self.observed_canvas, self.tick_vars = [], [], []
        self.observed = [[False] * 4, [False] * 4]
        for col, label in enumerate(("Treiber A  (erster Pin → IN1)", "Treiber B  (erster Pin → IN4)")):
            box = ttk.LabelFrame(boards, text=label, padding=8)
            box.grid(row=0, column=col, padx=10)
            ttk.Label(box, text="Soll:").grid(row=0, column=0, sticky="w")
            expected = tk.Canvas(box, width=260, height=62, highlightthickness=0)
            expected.grid(row=1, column=0)
            ttk.Label(box, text="Ist – anklicken, was wirklich leuchtet:").grid(row=2, column=0, sticky="w", pady=(6, 0))
            observed = tk.Canvas(box, width=260, height=62, highlightthickness=0, cursor="hand2")
            observed.grid(row=3, column=0)
            observed.bind("<Button-1>", lambda e, b=col: self.toggle(b, e.x))
            tick = tk.BooleanVar(value=False)
            ttk.Checkbutton(box, text="Motor an diesem Treiber hat getickt", variable=tick).grid(row=4, column=0, sticky="w")
            self.expected_canvas.append(expected)
            self.observed_canvas.append(observed)
            self.tick_vars.append(tick)

        self.hint = tk.StringVar(value="")
        ttk.Label(frame, textvariable=self.hint, wraplength=680).grid(row=6, column=0, sticky="w")
        note_row = ttk.Frame(frame)
        note_row.grid(row=7, column=0, sticky="ew", pady=6)
        ttk.Label(note_row, text="Notiz:").grid(row=0, column=0)
        self.note = tk.StringVar(value="")
        ttk.Entry(note_row, textvariable=self.note, width=70).grid(row=0, column=1, padx=4)

        buttons = ttk.Frame(frame)
        buttons.grid(row=8, column=0, pady=8, sticky="w")
        self.back_button = ttk.Button(buttons, text="◀ Zurück", command=lambda: self.go(self.index - 1))
        self.next_button = ttk.Button(buttons, text="Start ▶", command=self.save_and_next)
        self.back_button.grid(row=0, column=0, padx=4)
        self.next_button.grid(row=0, column=1, padx=4)
        self.history = tk.Text(frame, width=92, height=9, font=("Menlo", 11), state="disabled")
        self.history.grid(row=9, column=0, pady=(6, 0))
        ttk.Label(frame, text=f"Log: {self.log_path}", foreground="#666").grid(row=10, column=0, sticky="w")
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.draw_all()
        self.update_buttons()
        self.root.after(40, self.poll)

    # ---- drawing -------------------------------------------------------------------
    def draw(self, canvas: tk.Canvas, states: list[bool], color: str):
        canvas.delete("all")
        for i, on in enumerate(states):
            x = 35 + i * 63
            canvas.create_oval(x - 20, 4, x + 20, 44, fill=color if on else DARK, outline="#555")
            canvas.create_text(x, 55, text=LED_NAMES[i], font=("TkDefaultFont", 12, "bold"))

    def draw_all(self):
        step = self.steps[self.index] if 0 <= self.index < len(self.steps) else None
        for board in range(2):
            expected = leds(step["mask"], board == 1) if step else [False] * 4
            self.draw(self.expected_canvas[board], expected, LIT)
            self.draw(self.observed_canvas[board], self.observed[board], SEEN)

    def toggle(self, board: int, x: int):
        if not (0 <= self.index < len(self.steps)):
            return
        led = min(3, max(0, (x - 3) // 63))
        self.observed[board][led] = not self.observed[board][led]
        self.draw_all()

    def add_history(self, text: str):
        self.history.configure(state="normal")
        self.history.insert("end", text + "\n")
        self.history.see("end")
        self.history.configure(state="disabled")

    # ---- serial --------------------------------------------------------------------
    def connect(self):
        try:
            self.port = serial.Serial(self.port_var.get(), BAUD, timeout=0)
        except serial.SerialException as exc:
            self.status.set(f"Port nicht offen: {exc}")
            return
        self.connect_button.configure(state="disabled")
        self.status.set("Uno startet neu (ca. 12 s, Ampel rot) …")
        self.root.after(11500, self.query_ready)

    def query_ready(self):
        if self.port is not None and not self.ready:
            self.port.write(b"?")
            self.root.after(1000, self.query_ready)

    def send(self, command: str):
        self.pending += 1
        self.port.write(command.encode("ascii"))
        self.update_buttons()

    def poll(self):
        if self.port is not None:
            try:
                self.buffer += self.port.read(self.port.in_waiting or 1)
            except (serial.SerialException, OSError) as exc:
                self.status.set(f"Verbindung verloren: {exc}")
                self.port = None
            while b"\n" in self.buffer:
                raw, self.buffer = self.buffer.split(b"\n", 1)
                self.handle(raw.decode("ascii", errors="replace").strip())
        self.root.after(40, self.poll)

    def handle(self, line: str):
        if line.startswith("SPEED") and not self.ready:
            self.ready = True
            self.status.set("Bereit. „Start ▶“ drücken.")
        elif line.startswith("ERROR"):
            self.status.set(f"Arduino meldet {line}. Ist der aktuelle Sketch hochgeladen?")
        elif line == "DONE" and self.pending:
            self.pending -= 1
        self.update_buttons()

    # ---- steps ---------------------------------------------------------------------
    def choose_flaps(self, _event=None):
        if self.index < 0:  # only before the first step
            self.steps = build_steps(FLAP_CHOICES[self.flap_var.get()])
            self.status.set(f"{len(self.steps)} Schritte gewählt.")

    def go(self, index: int):
        if not self.ready or self.pending or index < 0:
            return
        if index >= len(self.steps):
            self.finish()
            return
        step = self.steps[index]
        if 0 <= self.index < len(self.steps) and self.steps[self.index]["prefix"] != step["prefix"]:
            self.send(f"{self.steps[self.index]['prefix']}-")  # restore the previous flap
        self.index = index
        self.send(step["command"])
        self.counter.set(f"Schritt {index + 1} / {len(self.steps)}")
        self.title.set(step["title"])
        self.pins.set(f"HIGH: {step['pins']}   →   Soll A: {led_text(leds(step['mask'], False))}"
                      f"   Soll B: {led_text(leds(step['mask'], True))}")
        self.hint.set(step["hint"])
        previous = self.saved.get(index)
        self.observed = [list(previous["ist"][0]), list(previous["ist"][1])] if previous else [[False] * 4, [False] * 4]
        for board, tick in enumerate(self.tick_vars):
            tick.set(previous["tick"][board] if previous else False)
        self.note.set(previous["notiz"] if previous else "")
        self.next_button.configure(text="Speichern & Next ▶")
        self.draw_all()

    def save_and_next(self):
        if not self.ready or self.pending:
            return
        if self.index < 0:
            self.go(0)
            return
        step = self.steps[self.index]
        expected = [leds(step["mask"], False), leds(step["mask"], True)]
        match = self.observed == expected
        ticks = [tick.get() for tick in self.tick_vars]
        self.saved[self.index] = {"ist": [list(b) for b in self.observed], "tick": ticks, "notiz": self.note.get()}
        row = {
            "zeit": datetime.now().isoformat(timespec="seconds"), "schritt": self.index + 1,
            "flap": step["flap"], "titel": step["title"], "pins_high": step["pins"],
            "soll_A": led_text(expected[0]), "ist_A": led_text(self.observed[0]),
            "soll_B": led_text(expected[1]), "ist_B": led_text(self.observed[1]),
            "motor_A_tick": "ja" if ticks[0] else "nein", "motor_B_tick": "ja" if ticks[1] else "nein",
            "stimmt": "ja" if match else "NEIN", "notiz": self.note.get(),
        }
        new_file = not self.log_path.exists()
        with self.log_path.open("a", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            if new_file:
                writer.writeheader()
            writer.writerow(row)
        line = (f"{row['schritt']:>2} {step['title']:<32} HIGH {step['pins']:<9} "
                f"A soll {row['soll_A']:<5} ist {row['ist_A']:<5} | B soll {row['soll_B']:<5} ist {row['ist_B']:<5} "
                f"| Tick A {row['motor_A_tick']:<4} B {row['motor_B_tick']:<4} {'OK' if match else 'ABWEICHUNG'}")
        self.add_history(line)
        print(line + (f"  Notiz: {row['notiz']}" if row["notiz"] else ""), flush=True)
        self.go(self.index + 1)

    def finish(self):
        self.send("W-")
        self.send("U-")
        self.index = len(self.steps)
        self.title.set("Fertig")
        self.counter.set("")
        self.pins.set("")
        self.hint.set("Flap 1 hält wieder normal, Flap 2 ist bei 0° stromlos. Fenster schließen.")
        self.observed = [[False] * 4, [False] * 4]
        self.draw_all()
        print(f"ERGEBNIS gespeichert: {self.log_path}", flush=True)
        self.status.set(f"Fertig. Log: {self.log_path}")

    def update_buttons(self):
        active = self.ready and not self.pending and self.index < len(self.steps)
        self.next_button.configure(state="normal" if active else "disabled")
        self.back_button.configure(state="normal" if active and self.index > 0 else "disabled")
        self.flap_box.configure(state="readonly" if self.index < 0 else "disabled")

    def close(self):
        if self.port is not None:
            try:
                self.port.write(b"W-")
                time.sleep(0.2)
                self.port.write(b"U-")
                time.sleep(0.2)
                self.port.close()
            except (serial.SerialException, OSError):
                pass
        self.root.destroy()


def main():
    parser = argparse.ArgumentParser(description="ULN2003-Spulen-Check mit Beobachtungs-Log")
    parser.add_argument("--flap", choices=("1", "2", "beide"), default="beide")
    args = parser.parse_args()
    root = tk.Tk()
    CoilCheck(root, "beide" if args.flap == "beide" else f"Flap {args.flap}")
    root.mainloop()


if __name__ == "__main__":
    main()
