"""Supervised Flap-1 sweep: about +75°, 0°, -75°, 0°, repeat.

Uses only the existing main sketch's 10-step '+'/'-' serial commands. The
step counter cannot detect a physical stall, so each leg needs observation.
"""

from __future__ import annotations

import argparse
import time

import serial

from flap1_diagnostic import BAUD, STEPS_PER_REV, default_port, position, read_line, wait_for_ready


NUDGE_STEPS = 10
TARGET_STEPS = round(75 * STEPS_PER_REV / 360 / NUDGE_STEPS) * NUDGE_STEPS
CHECKPOINT_STEPS = 50  # about 8.8 degrees; inspect known-problematic reverse motion
COMMAND_TIMEOUT_S = 5
WAYPOINTS = (TARGET_STEPS, 0, -TARGET_STEPS, 0)


class OperatorStop(Exception):
    """The operator declined to continue a leg."""


def angle(steps: int) -> float:
    return steps * 360 / STEPS_PER_REV


def nudge(port: serial.Serial, command: str, current: tuple[int, int]) -> tuple[int, int]:
    if command not in ("+", "-"):
        raise ValueError("Nur Flap-1-Schrittbefehle sind erlaubt")
    expected = (current[0] + (NUDGE_STEPS if command == "+" else -NUDGE_STEPS), current[1])
    port.reset_input_buffer()
    port.write(command.encode("ascii"))
    deadline = time.monotonic() + COMMAND_TIMEOUT_S
    latest = None
    while time.monotonic() < deadline:
        line = read_line(port)
        if (parsed := position(line)) is not None:
            latest = parsed
        elif line.startswith("ERROR ") or line == "STOPPED":
            raise RuntimeError(f"Arduino meldet {line}; physische Stellung prüfen")
        elif line == "DONE":
            if latest != expected:
                raise RuntimeError(f"Unerwartete Schrittzähler: {latest}, erwartet {expected}")
            return latest
    raise TimeoutError("Keine Abschlussmeldung vom Uno; Bewegung abbrechen")


def move_to(
    port: serial.Serial, current: tuple[int, int], target: int, *, pause: bool = True
) -> tuple[int, int]:
    if current[1] != 0:
        raise RuntimeError("Flap 2 steht laut Zähler nicht bei 0; Test abgebrochen")
    if (target - current[0]) % NUDGE_STEPS:
        raise RuntimeError("Ziel ist mit 10er-Schritten nicht erreichbar")
    steps_since_check = 0
    while current[0] != target:
        command = "+" if target > current[0] else "-"
        current = nudge(port, command, current)
        steps_since_check += NUDGE_STEPS
        if steps_since_check >= CHECKPOINT_STEPS or current[0] == target:
            print(f"  Zähler Flap 1: {angle(current[0]):+.1f}°", flush=True)
            if pause and current[0] != target:
                answer = input("Beide Motoren frei? Enter = weiter, q = abbrechen: ").strip().lower()
                if answer != "":
                    raise OperatorStop("Fahrt vor dem nächsten Abschnitt beendet")
            steps_since_check = 0
        # The Uno finishes each 10-step command before the next one arrives.
        time.sleep(0.05)
    return current


def main() -> None:
    parser = argparse.ArgumentParser(description="Flap 1 beaufsichtigt +75° → 0° → -75° → 0° fahren")
    parser.add_argument("--port", help="Serieller Uno-Port; sonst automatisch erkannt")
    parser.add_argument(
        "--cycles", type=int, default=0,
        help="Anzahl vollständiger Zyklen; 0 = wiederholen bis q (Standard)",
    )
    args = parser.parse_args()
    if args.cycles < 0:
        parser.error("--cycles muss mindestens 0 sein")

    print(f"Ziele: {angle(TARGET_STEPS):+.1f}° → 0° → {-angle(TARGET_STEPS):+.1f}° → 0°")
    print("Die Winkel sind Schrittzähler, keine Sensorwerte. Ein klemmender Motor wird nicht erkannt.")
    print("Vorher: externe Motor-5V und USB aus, Flap 1 physisch auf 0° stellen, dann versorgen.")
    print("Hände aus dem Bewegungsweg; externe Motor-5V zum sofortigen Stoppen erreichbar halten.")
    if input("Erst nach Prüfung der echten 0°-Lage ZERO eingeben: ").strip() != "ZERO":
        print("Abgebrochen; kein Port geöffnet und kein Motorbefehl gesendet.")
        return

    port_name = args.port or default_port()
    print(f"Verbinde {port_name}")
    with serial.Serial(port_name, BAUD, timeout=0.2, write_timeout=1) as port:
        try:
            current = wait_for_ready(port)
            if current != (0, 0):
                raise RuntimeError(f"Erwartet POS 0 0 nach Reset, empfangen: {current}")
            cycle = 0
            while args.cycles == 0 or cycle < args.cycles:
                cycle += 1
                print(f"Zyklus {cycle}")
                for target in WAYPOINTS:
                    answer = input(
                        f"Nächste Fahrt von {angle(current[0]):+.1f}° "
                        f"nach {angle(target):+.1f}°: Enter = fahren, q = Ende: "
                    ).strip().lower()
                    if answer == "q":
                        print("Test auf Wunsch beendet; physische Lage und Motor-5V prüfen.")
                        return
                    if answer:
                        print("Bitte nur Enter oder q eingeben.")
                        return
                    current = move_to(port, current, target)
                    print("Ziel laut Zähler erreicht. Beide Wellen und die Klappe jetzt prüfen.")
        except OperatorStop as exc:
            print(f"{exc}. Physische Lage prüfen.")
        except KeyboardInterrupt:
            port.write(b"!")
            print("\nStopp angefordert; externe Motor-5V bei Klemmen abschalten.")
        except (RuntimeError, TimeoutError) as exc:
            port.write(b"!")
            print(f"Test abgebrochen: {exc}")
        finally:
            print("Flap 1 bleibt bis zum Abschalten der Motor-5V bestromt.")
    print("Port geschlossen.")


if __name__ == "__main__":
    main()
