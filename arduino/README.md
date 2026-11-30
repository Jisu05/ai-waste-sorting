# Manueller Arduino-Test für die Sortierklappen

Der neue, direkt in der Arduino IDE öffnende Sketch liegt in
`sorter_test/sorter_test.ino`. Die beiden älteren Dateien im Ordner `arduino/`
bleiben als unveränderte Versuchsstände erhalten. Dieser Test hat **keine
Verbindung zur Kamera oder KI-Entscheidung**; die Buttons betätigen die Klappen
unmittelbar.

## Zwei Motoren an Flap 2

Die Beschreibung gilt für die vorhandenen **5-V-28BYJ-48-Motoren mit
ULN2003-Treiberplatinen**. Jeder Motor braucht eine eigene Platine und steckt
mit seinem unveränderten fünfpoligen Motorstecker in **seiner** Platine. Nur
die vier **IN-Eingänge** der beiden Flap-2-Platinen teilen sich Arduino-Pins:

| Arduino | Flap 2: bisherige Platine | Flap 2: neue Platine |
| --- | --- | --- |
| D4 | IN1 | IN4 |
| D5 | IN2 | IN3 |
| D6 | IN3 | IN2 |
| D7 | IN4 | IN1 |

Flap 1 bleibt IN1→D8, IN2→D9, IN3→D10, IN4→D11. Alle drei Treiberplatinen
bekommen +5 V und GND aus einem **externen, ausreichend belastbaren
5-V-Netzteil**; das Netzteil-GND wird zusätzlich mit Arduino-GND verbunden.
Das vorhandene 2-A-Netzteil ist ein sinnvoller Ausgangspunkt, sofern seine
5 V unter Last stabil bleiben. Die Motoren nicht aus Arduino-I/O-Pins oder
dem USB-Anschluss speisen. Die Ausgänge der beiden Treiberplatinen **nicht**
zusammenschalten und den fünfpoligen Motorstecker **nicht umdrehen**.

Die vertauschte IN-Reihenfolge kehrt die elektrische Schrittrichtung des
zweiten Motors um. Ob die Flap dadurch tatsächlich von beiden Seiten in
dieselbe Richtung bewegt wird, hängt von der Montage ab: **beide Wellen
zuerst ohne mechanische Kopplung mit kleinen Schritten testen**. Falls die
Richtung falsch ist, den neuen Treiber IN1→D4, IN2→D5, IN3→D6, IN4→D7
anschließen. Bei gemeinsam genutzten Pins sind die beiden Flap-2-Motoren
nicht unabhängig korrigierbar. Verspannung, ungleiche Getriebestellung oder
ein schwaches Netzteil können beide Motoren gegeneinander arbeiten lassen.
Flap leichtgängig ausrichten und unter Last beobachten; ein stärkerer,
passender Motor samt Treiber kann die bessere mechanische Lösung sein.

## Ampel und 16×2-I²C-LCD am Uno R3

Die Ampel hat laut Besitzer **gemeinsames GND und eingebaute Vorwiderstände**.
Der neue Sketch schaltet die drei Farben mit HIGH ein:

| Ampelanschluss | Uno R3 |
| --- | --- |
| GND | GND |
| Rot | D2 |
| Gelb | D3 |
| Grün | D12 |

Für das vierpolige I²C-Modul unter dem 16×2-LCD:

| LCD-Modul | Uno R3 |
| --- | --- |
| GND | GND |
| VCC | 5V, **nur wenn das Modul für 5 V ausgelegt ist** |
| SDA | A4 (auch als SDA beschriftet) |
| SCL | A5 (auch als SCL beschriftet) |

Die drei Motorplatinen behalten D4–D11 und ihre **externe** 5-V-Versorgung.
Alle GND-Leitungen müssen verbunden sein. Das LCD kann bei passender
5-V-Nennspannung aus dem Uno-5V-Pin versorgt werden; die Motoren nicht.
Externe Motor-5V nicht zusätzlich mit dem Uno-5V-Pin verbinden. D0/D1
bleiben für die USB-Seriell-Verbindung frei. Ein zweiter Arduino ist für
diese Belegung nicht erforderlich. [Uno-R3-Pinplan](https://docs.arduino.cc/static/c57a658e0f7afad334f6f73e82dfd83d/A000066-full-pinout.pdf).

**Grün** bedeutet: Arduino bereit und beide *Schrittzähler* bei 0.
**Gelb** bedeutet: Bewegung oder mindestens eine Klappe laut Zähler
außerhalb 0. **Rot** bedeutet: Stopp oder Fehler. Die erste LCD-Zeile
zeigt diesen Zustand bzw. den laufenden Sortierablauf; die zweite
zeigt im Stillstand `F1` und `F2` als berechnete Winkel; während der
Bewegung steht dort `MOTOR LAEUFT`. LCD-Schreibzugriffe finden nur
vor oder nach Bewegungen statt, damit sie die Schrittfolge nicht
verlangsamen. Nach einem Reset ist die angezeigte 0°-Stellung **nicht
physisch geprüft**. Weder Ampel noch LCD zeigen derzeit eine
Kamera-/KI-Entscheidung an.

Der Sketch verwendet die Bibliothek
[`hd44780`](https://github.com/duinoWitchery/hd44780) mit
`hd44780_I2Cexp`. Sie erkennt übliche I²C-Backpack-Adressen und
Pinbelegungen automatisch. Bibliothek vor dem Kompilieren installieren:

```bash
arduino-cli lib install 'hd44780@1.3.2'
```

In der Arduino IDE kann stattdessen im Library Manager nach
`hd44780` gesucht werden. Falls das LCD beim Start nicht erkannt wird,
sendet der Sketch `WARN LCD_NOT_FOUND` über Serial; Motoren und Ampel
bleiben verwendbar. Bei dunklen oder leeren Zeichen auch den
Kontrastregler am I²C-Modul prüfen.

### Reiner LCD-/Ampeltest ohne Motorsteuerung

`indicator_test/indicator_test.ino` verwendet **keinen** Motorpin.
Mit abgesteckten Motortreibern den Uno-Port über `arduino-cli board list`
ermitteln und den Test hochladen (Port ggf. anpassen):

```bash
arduino-cli compile --fqbn arduino:avr:uno --upload --verify \
  --port /dev/cu.usbmodem1301 arduino/indicator_test
```

Das LCD soll `LCD/AMPEL TEST` und nacheinander `ROT D2`,
`GELB D3`, `GRUEN D12` zeigen; jeweils nur die gleichnamige LED
leuchtet zwei Sekunden lang. Im Serial Monitor bei **9600 Baud**
erscheinen `LCD_OK I2C=0x..` und `PHASE ...`. Am 30. November 2026
meldete der angeschlossene Uno `LCD_OK I2C=0x27` und alle drei Phasen.
Der Besitzer bestätigte danach, dass die LCD-Zeichen und alle drei
Farben sichtbar sind. Grün und Gelb wirken deutlich dunkler als Rot.
Der Test schaltet jeden Ausgang mit `digitalWrite(HIGH)` voll ein und
verwendet kein PWM. Eine mögliche Ursache sind unterschiedliche
LED-Flussspannungen oder Widerstandswerte auf dem Modul; ohne Messung
oder Modul-Datenblatt ist die Ursache nicht gesichert. Zum Eingrenzen
bei abgeschalteter Versorgung die Signalleitungen von Rot und einer
schwachen Farbe am Arduino tauschen und den Test erneut starten:
Bleibt dieselbe **Farbe** dunkel, liegt es am Modul/LED-Zweig;
wandert die Schwäche mit dem **Pin/Kabel**, dort weiter prüfen.
Die eingebauten Vorwiderstände nicht blind überbrücken und keine
höhere Spannung an die Uno-Ausgänge legen.

Solange dieser Test-Sketch auf dem Uno läuft, funktioniert
`control_ui.py` nicht: Der Test verarbeitet keine Flap-Befehle. Vor dem
Motorbetrieb bei noch abgesteckten Treibern wieder
`sorter_test/sorter_test.ino` hochladen. Danach USB und Motorversorgung
ausschalten, die Klappen physisch auf 0° stellen und erst dann die
Treiber verbinden. Strom anschließend wieder einschalten.

## Sketch und UI starten

Die VS-Code-Erweiterung **Arduino Community Edition**
(`vscode-arduino.vscode-arduino-community`) ist für dieses Projekt
vorbereitet: `.vscode/settings.json` aktiviert Arduino CLI und die lokale
`.vscode/arduino.json` wählt den Sketch sowie **Arduino Uno R3**. Diese lokale
Datei ist wegen des später gerätespezifischen seriellen Ports von Git
ausgenommen. Auf einem neuen Rechner kann sie mit folgendem Inhalt
wiederhergestellt werden:

```json
{
  "sketch": "arduino/sorter_test/sorter_test.ino",
  "board": "arduino:avr:uno"
}
```

1. Arduino stromlos in die echte 0°-Stellung beider Klappen bringen. Flap 1
   wird beim Einschalten sofort bestromt; Flap 2 bei 0° nicht.
2. Uno R3 mit einem **USB-Datenkabel** verbinden. In VS Code dieses Repository
   öffnen, `arduino/sorter_test/sorter_test.ino` öffnen und über
   **Arduino: Select Serial Port** den neu angezeigten `/dev/cu.*`-Port
   wählen. **Arduino: Verify** kompiliert, **Arduino: Upload** lädt den
   Sketch hoch. Alternativ kann der Sketch in der Arduino IDE geöffnet
   werden. Nicht versehentlich den Bluetooth- oder Debug-Port auswählen.
3. Im Repository die UI-Abhängigkeit installieren und das Fenster starten:

   ```bash
   .venv/bin/python -m pip install -r arduino/requirements.txt
   .venv/bin/python arduino/control_ui.py
   ```

   In VS Code geht es auch ohne eigenen Terminalbefehl über
   **Terminal → Run Task… → Arduino: Steuerfenster starten**. Diese
   Projekt-Task übergibt Python und Skriptpfad getrennt und funktioniert
   deshalb auch bei Leerzeichen im Projektpfad. Falls du den Befehl selbst
   eingibst, keine zusätzlichen Anführungszeichen *innerhalb* des
   Skriptarguments setzen.

   Ein Python mit Tk-Unterstützung ist nötig (`.venv/bin/python -m tkinter`
   prüft das). Beim Homebrew-Python 3.12 kann dafür
   `brew install python-tk@3.12` erforderlich sein. Den Arduino Serial
   Monitor vor dem Verbinden schließen, da nur
   ein Programm den Port öffnen kann.
4. Im Fenster den seriellen Port wählen und verbinden. Ein Uno kann dabei
   neu starten. Nach `READY` und `POS` die echte 0°-Startlage prüfen und
   das Kontrollkästchen bestätigen; dann werden die Bewegungsbuttons aktiv.

`Paper` bewegt Flap 1 auf +90° und Flap 2 auf den konfigurierten Öffnungswinkel
(anfangs +30°), wartet eine Sekunde und fährt beide zurück. `General` bewegt
nur Flap 1 auf +90°, `Recycling` auf −90°, jeweils mit Rückfahrt. Ein
Sortierablauf startet nur, wenn beide Schrittzähler 0 melden. Die Einzelbuttons
fahren Flap 1 auf +90°, −90° oder 0° und Flap 2 auf seinen Öffnungswinkel oder
0°. Die Schrittbuttons ändern um 10 Vollschritte (ca. 1,8°). `Stopp` hält
eine laufende Schrittfolge an; anschließend müssen die Klappen kontrolliert
und gegebenenfalls einzeln zurückgefahren werden.

Die Nullpunkt-Buttons **bewegen keine Klappe**: sie setzen nur den jeweiligen
Schrittzähler auf 0. Nur benutzen, wenn die echte Stellung geprüft wurde.
Auch nach Arduino-Reset gilt die aktuelle Stellung ungeprüft als 0°.
Die angezeigten Winkel sind aus gesendeten Schritten berechnet, **nicht
gemessen**. Bei Schrittverlust, mechanischem Schlupf, Getriebespiel oder
falscher Initialstellung sind sie ungenau. Für echte Winkelrückmeldung
sind Referenzschalter oder Winkelsensoren nötig. Der Sketch hat keine
mechanischen Endschalter; die Softwaregrenzen von ±90° bzw. ±30° beziehen
sich nur auf den angenommenen Nullpunkt.

Seriell bei 9600 Baud: `P/G/R` = Sortierabläufe, `1/2/0` = Flap 1 direkt,
`3/4` = Flap 2 auf/zu, `+/-` und `>/<` = kleine Schritte,
`Z/X` = Zähler nullen, `!` = Stopp, `?` = Status.
Die bisherigen Befehle `A/B/C/D` bleiben erhalten. Der Sketch sendet
`POS <flap1-schritte> <flap2-schritte>` während der Bewegung und am Ende
`DONE` oder `STOPPED`. `ERROR NOT_HOME` weist einen Sortierablauf mit
nicht genullten Schrittzählern zurück.

Quellen für die elektrische Auslegung: [28BYJ-48-5V-Datenblatt](https://www.mouser.com/datasheet/2/813/step_motor_5v_28byj48_datasheet-3412809.pdf),
[ULN2003A-Datenblatt](https://www.ti.com/lit/ds/symlink/uln2003a.pdf),
[Arduino Uno Rev3](https://store.arduino.cc/products/arduino-uno-rev3).
