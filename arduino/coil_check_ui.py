"""Step-by-step coil check for the four ULN2003 boards (supervised, no flap travel).

Each "Next" sets exactly one pin pattern on flap 1 (D8-D11) or flap 2 (D4-D7) with the
sorter sketch's W<hex>/U<hex> command and shows which LEDs (A-D = IN1-IN4) must light on
driver A (pins in IN1..IN4 order) and driver B (reverse order, see PINOUT.md).
First every Arduino pin alone, then the normal two-coil step sequence. Opening the port
resets the Uno; flap 1 is powered again right after the 10 s start.
"""

from __future__ import annotations

import argparse
import time
import tkinter as tk
from tkinter import ttk

import serial
from serial.tools import list_ports

BAUD = 9600
FLAPS = ((1, "W", (8, 9, 10, 11)), (2, "U", (4, 5, 6, 7)))
FLAP_CHOICES = {"Flap 1": (1,), "Flap 2": (2,), "beide": (1, 2)}
PAIR_MASKS = (0b0011, 0b0110, 0b1100, 0b1001, 0b0011)
LED_NAMES = "ABCD"
LIT, DARK = "#e8352e", "#d0d0d0"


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
        for i, pin in enumerate(pins):
            steps.append({
                "flap": flap, "prefix": prefix, "mask": 1 << i,
                "title": f"Flap {flap} · nur Leitung D{pin}",
                "hint": "Genau eine LED pro Platine, alle anderen aus. Motor darf leicht rucken.",
            })
        for n, mask in enumerate(PAIR_MASKS, start=1):
            high = "+".join(f"D{pins[i]}" for i in range(4) if mask >> i & 1)
            steps.append({
                "flap": flap, "prefix": prefix, "mask": mask,
                "title": f"Flap {flap} · Schrittfolge {n}/{len(PAIR_MASKS)} ({high})",
                "hint": "Zwei benachbarte LEDs pro Platine. Beide Motoren ticken bei jedem Next "
                        "einen Schritt (Treiber A und B gegenläufig).",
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
        self.results: dict[int, str] = {}
        root.title("Spulen-Check ULN2003")
        frame = ttk.Frame(root, padding=14)
        frame.grid(sticky="nsew")

        top = ttk.Frame(frame)
        top.grid(row=0, column=0, sticky="ew")
        ports = [p.device for p in list_ports.comports() if "usbmodem" in p.device or "usbserial" in p.device]
        self.port_var = tk.StringVar(value=ports[0] if ports else "")
        ttk.Combobox(top, textvariable=self.port_var, values=ports, width=26).grid(row=0, column=0)
        self.connect_button = ttk.Button(top, text="Verbinden", command=self.connect)
        self.connect_button.grid(row=0, column=1, padx=6)
        ttk.Label(top, text="Prüfen:").grid(row=0, column=2, padx=(12, 4))
        self.flap_box = ttk.Combobox(top, textvariable=self.flap_var, values=list(FLAP_CHOICES),
                                     state="readonly", width=8)
        self.flap_box.grid(row=0, column=3)
        self.flap_box.bind("<<ComboboxSelected>>", self.choose_flaps)
        self.status = tk.StringVar(value="Port wählen und verbinden. Motor-5V an, Klappen frei.")
        ttk.Label(frame, textvariable=self.status, wraplength=620).grid(row=1, column=0, sticky="w", pady=6)

        self.title = tk.StringVar(value="—")
        self.counter = tk.StringVar(value="")
        ttk.Label(frame, textvariable=self.counter).grid(row=2, column=0, sticky="w")
        ttk.Label(frame, textvariable=self.title, font=("TkDefaultFont", 20, "bold")).grid(row=3, column=0, sticky="w")

        boards = ttk.Frame(frame)
        boards.grid(row=4, column=0, pady=10)
        self.canvases = []
        self.board_text = []
        for col, label in enumerate(("Treiber A  (erster Pin → IN1)", "Treiber B  (erster Pin → IN4)")):
            box = ttk.LabelFrame(boards, text=label, padding=8)
            box.grid(row=0, column=col, padx=10)
            canvas = tk.Canvas(box, width=260, height=80, highlightthickness=0)
            canvas.grid(row=0, column=0)
            text = tk.StringVar(value="")
            ttk.Label(box, textvariable=text, font=("TkDefaultFont", 16, "bold")).grid(row=1, column=0)
            self.canvases.append(canvas)
            self.board_text.append(text)
            self.draw(canvas, [False] * 4)

        self.hint = tk.StringVar(value="")
        ttk.Label(frame, textvariable=self.hint, wraplength=620).grid(row=5, column=0, sticky="w")

        buttons = ttk.Frame(frame)
        buttons.grid(row=6, column=0, pady=12, sticky="ew")
        self.back_button = ttk.Button(buttons, text="◀ Zurück", command=lambda: self.go(self.index - 1))
        self.bad_button = ttk.Button(buttons, text="✗ Stimmt nicht", command=lambda: self.record("FALSCH"))
        self.next_button = ttk.Button(buttons, text="Stimmt ✓  Next ▶", command=lambda: self.record("OK"))
        self.back_button.grid(row=0, column=0, padx=4)
        self.bad_button.grid(row=0, column=1, padx=4)
        self.next_button.grid(row=0, column=2, padx=4)
        self.summary = tk.StringVar(value="")
        ttk.Label(frame, textvariable=self.summary, wraplength=620, foreground="#a00").grid(row=7, column=0, sticky="w")
        root.bind("<Return>", lambda _e: self.record("OK"))
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.update_buttons()
        self.root.after(40, self.poll)

    def choose_flaps(self, _event=None):
        if self.index < 0:  # only before the first step
            self.steps = build_steps(FLAP_CHOICES[self.flap_var.get()])
            self.status.set(f"{len(self.steps)} Schritte gewählt.")

    def draw(self, canvas: tk.Canvas, states: list[bool]):
        canvas.delete("all")
        for i, on in enumerate(states):
            x = 35 + i * 63
            canvas.create_oval(x - 22, 8, x + 22, 52, fill=LIT if on else DARK, outline="#555")
            canvas.create_text(x, 68, text=LED_NAMES[i], font=("TkDefaultFont", 13, "bold"))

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
        self.send(f"{step['prefix']}{step['mask']:X}")
        self.counter.set(f"Schritt {index + 1} / {len(self.steps)}")
        self.title.set(step["title"])
        self.hint.set(step["hint"])
        for canvas, text, reverse in zip(self.canvases, self.board_text, (False, True)):
            states = leds(step["mask"], reverse)
            self.draw(canvas, states)
            text.set(f"muss leuchten: {led_text(states)}")

    def record(self, verdict: str):
        if not self.ready or self.pending:
            return
        if self.index < 0:
            self.go(0)
            return
        step = self.steps[self.index]
        self.results[self.index] = verdict
        a, b = (led_text(leds(step["mask"], r)) for r in (False, True))
        print(f"{verdict:6s} {step['title']}: A={a} B={b}", flush=True)
        self.show_summary()
        self.go(self.index + 1)

    def show_summary(self):
        bad = [self.steps[i]["title"] for i, v in sorted(self.results.items()) if v == "FALSCH"]
        self.summary.set("Abweichungen: " + "; ".join(bad) if bad else "")

    def finish(self):
        self.send("W-")
        self.send("U-")
        self.index = len(self.steps)
        self.title.set("Fertig")
        self.counter.set("")
        self.hint.set("Flap 1 hält wieder normal, Flap 2 ist bei 0° stromlos. Fenster schließen.")
        for canvas, text in zip(self.canvases, self.board_text):
            self.draw(canvas, [False] * 4)
            text.set("")
        bad = sum(1 for v in self.results.values() if v == "FALSCH")
        print(f"ERGEBNIS: {len(self.results)} geprüft, {bad} falsch", flush=True)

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
            self.status.set("Bereit. Auf „Stimmt ✓ Next“ (oder Enter) drücken, um zu beginnen.")
        elif line.startswith("ERROR"):
            self.status.set(f"Arduino meldet {line}. Ist der aktuelle Sketch hochgeladen?")
        elif line == "DONE" and self.pending:
            self.pending -= 1
        self.update_buttons()

    def update_buttons(self):
        active = self.ready and not self.pending and self.index < len(self.steps)
        for button in (self.next_button, self.bad_button):
            button.configure(state="normal" if active else "disabled")
        self.back_button.configure(state="normal" if active and self.index > 0 else "disabled")
        if self.ready and self.index < 0:
            self.bad_button.configure(state="disabled")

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
    parser = argparse.ArgumentParser(description="ULN2003-Spulen-Check per Klick")
    parser.add_argument("--flap", choices=("1", "2", "beide"), default="beide")
    args = parser.parse_args()
    root = tk.Tk()
    CoilCheck(root, "beide" if args.flap == "beide" else f"Flap {args.flap}")
    root.mainloop()


if __name__ == "__main__":
    main()
