"""Supervised, small-step Flap 1 test for the already uploaded sorter sketch.

Only Flap-1 commands are sent: '+'/'-' (10 full steps), 'L' (slow LED phase check,
4 steps out and back) and 'V' (cycle the speed preset). No Flap 2 or sorting command.
Opening the serial port resets the Uno; the sketch then assumes Flap 1 is at 0°.
"""

from __future__ import annotations

import argparse
import time

import serial
from serial.tools import list_ports


BAUD = 9600
STEPS_PER_REV = 2048
READY_TIMEOUT_S = 20
COMMAND_TIMEOUT_S = 5
PHASE_CHECK_TIMEOUT_S = 15


def default_port() -> str:
    ports = [
        info.device
        for info in list_ports.comports()
        if "usbmodem" in info.device or "arduino uno" in info.description.lower()
    ]
    if len(ports) != 1:
        raise SystemExit(
            "Uno-Port nicht eindeutig gefunden. Verfügbare Ports: "
            + (", ".join(info.device for info in list_ports.comports()) or "keine")
            + ". Mit --port /dev/cu.usbmodem... auswählen."
        )
    return ports[0]


def read_line(port: serial.Serial) -> str:
    return port.readline().decode("ascii", errors="replace").strip()


def position(line: str) -> tuple[int, int] | None:
    parts = line.split()
    if len(parts) != 3 or parts[0] != "POS":
        return None
    try:
        return int(parts[1]), int(parts[2])
    except ValueError:
        return None


def wait_for_ready(port: serial.Serial, *, announce: bool = True) -> tuple[int, int]:
    if announce:
        print("Warte auf den 10-Sekunden-Start des Uno ...", flush=True)
    deadline = time.monotonic() + READY_TIMEOUT_S
    next_query = 0.0
    ready = False
    steps = None
    while time.monotonic() < deadline:
        if time.monotonic() >= next_query:
            port.write(b"?")
            next_query = time.monotonic() + 1
        line = read_line(port)
        if line == "READY":
            ready = True
        elif (parsed := position(line)) is not None:
            steps = parsed
        elif line.startswith("WARN ") or line.startswith("ERROR "):
            print(line, flush=True)
        if ready and steps is not None:
            return steps
    raise TimeoutError("Kein READY/POS vom Uno. Ist der Haupt-Sketch geladen?")


def print_position(steps: tuple[int, int]) -> None:
    angle = steps[0] * 360 / STEPS_PER_REV
    print(f"Flap 1: {steps[0]:+d} Schritte ({angle:+.1f}° geschätzt)")


def send_command(
    port: serial.Serial, command: str, timeout_s: float = COMMAND_TIMEOUT_S
) -> tuple[int, int] | None:
    port.reset_input_buffer()
    port.write(command.encode("ascii"))
    deadline = time.monotonic() + timeout_s
    steps = None
    error = None
    while time.monotonic() < deadline:
        line = read_line(port)
        if (parsed := position(line)) is not None:
            steps = parsed
        elif line.startswith(("PHASE ", "SPEED ")):
            print(line, flush=True)
        elif line.startswith("ERROR "):
            error = line
        elif line == "STOPPED":
            print("Gestoppt. Physische Stellung prüfen.")
            return steps
        elif line == "DONE":
            if error:
                print(error)
            return steps
    raise TimeoutError("Keine Abschlussmeldung; Stromversorgung und Mechanik prüfen.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Flap 1 einzeln in kleinen Schritten prüfen")
    parser.add_argument("--port", help="Serieller Uno-Port; sonst automatisch erkannt")
    args = parser.parse_args()

    print("Vor dem Verbinden: Flap 1 physisch auf 0° stellen; Hände aus dem Bewegungsweg.")
    print("Das Öffnen des Ports startet den Uno neu und bestromt Flap 1 sofort.")
    if input("Zum Verbinden ZERO eingeben: ").strip() != "ZERO":
        print("Abgebrochen; kein Motorbefehl gesendet.")
        return

    port_name = args.port or default_port()
    print(f"Verbinde {port_name}")
    with serial.Serial(port_name, BAUD, timeout=0.2, write_timeout=1) as port:
        try:
            steps = wait_for_ready(port)
            print_position(steps)
            print("+ = 10 Schritte vor, - = 10 Schritte zurück, ? = Position, q = Ende")
            print("l = LED-Phasentest (4 langsame Schritte hin und zurück), v = Geschwindigkeit wechseln")
            print("Nach JEDEM Schritt beide Motoren beobachten. Bei Klemmen externe Motor-5V abschalten.")
            while True:
                command = input("Flap 1> ").strip()
                if command == "q":
                    break
                if command == "?":
                    port.reset_input_buffer()
                    steps = wait_for_ready(port, announce=False)
                    print_position(steps)
                    continue
                if command == "v":
                    send_command(port, "V")
                    continue
                if command == "l":
                    print("Jede Platine muss zwei BENACHBARTE LEDs zeigen (1+2, 2+3, 3+4, 4+1),")
                    print("genau wie unten erwartet. A = Treiber A, B = Treiber B; LED A..D = IN1..IN4.")
                    steps = send_command(port, "L", PHASE_CHECK_TIMEOUT_S)
                    if steps is not None:
                        print_position(steps)
                    continue
                if command not in ("+", "-"):
                    print("Nur +, -, l, v, ? oder q eingeben.")
                    continue
                steps = send_command(port, command)
                if steps is not None:
                    print_position(steps)
                print("Wellen und Klappe beobachten; erst dann den nächsten Befehl eingeben.")
        except KeyboardInterrupt:
            port.write(b"!")
            print("\nStopp gesendet. Physische Stellung prüfen.")
    print("Test beendet. Flap 1 bleibt bis zum Abschalten der Motor-5V bestromt.")


if __name__ == "__main__":
    main()
