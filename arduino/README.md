# Manueller Arduino-Test für die Sortierklappen

Der aktive, direkt in der Arduino IDE öffnende Arduino-Sketch liegt in
`sorter_test/sorter_test.ino`. Die beiden älteren Dateien im Ordner `arduino/`
bleiben als unveränderte Versuchsstände erhalten. Dieser Test hat **keine
Verbindung zur Kamera oder KI-Entscheidung**; die Buttons betätigen die Klappen
unmittelbar. Die vollständige [Pinbelegung für vier Motoren, Ampel und
LCD](PINOUT.md) ist als eigene Übersicht dokumentiert.

## Je zwei Motoren an beiden Flaps

Die Beschreibung gilt für die vorhandenen **5-V-28BYJ-48-Motoren mit
ULN2003-Treiberplatinen**. Jeder Motor braucht eine eigene Platine und steckt
mit seinem unveränderten fünfpoligen Motorstecker in **seiner** Platine. Nur
die vier **IN-Eingänge** der beiden Platinen einer Klappe teilen sich
Arduino-Pins. Flap 1 verwendet D8–D11, Flap 2 D4–D7. Bei der gegenüberliegenden
Platine ist die Reihenfolge jeweils umgekehrt; die genaue Zuordnung steht
in [PINOUT.md](PINOUT.md).

Alle vier Treiberplatinen bekommen +5 V und GND aus einem **externen,
ausreichend belastbaren
5-V-Netzteil**; das Netzteil-GND wird zusätzlich mit Arduino-GND verbunden.
Das vorhandene 2-A-Netzteil ist ein sinnvoller Ausgangspunkt, sofern seine
5 V unter Last stabil bleiben. Die Motoren nicht aus Arduino-I/O-Pins oder
dem USB-Anschluss speisen. Die Ausgänge der Treiberplatinen **nicht**
zusammenschalten und den fünfpoligen Motorstecker **nicht umdrehen**.

Die Farbe der ULN2003-Platine sagt nichts über die Motorleistung aus. Für
einen Vergleich der grünen und beigen Platine sind die Chip-Aufschriften und
die Beschriftung der Motoren nötig. Das vorhandene geregelte
**5-V-/2-A-Netzteil** kann für vier typische 5-V-28BYJ-48 ausreichen,
sofern die Spannung bei gleichzeitiger Bewegung stabil bleibt; falls ein neues
Netzteil gekauft wird, bietet ein geregeltes **5-V-/3-A-Netzteil** Reserve,
zum Beispiel ein [Mean Well GST18E05-P1J](https://www.meanwell.com/Upload/PDF/GST18E/GST18E-SPEC.PDF)
mit passender Buchse/Adapter und
korrekter Polarität. **Nicht 9 V oder 12 V an die 5-V-Motoren legen.** Die
Spannung an den Treiberplatinen während einer Bewegung messen. Bleibt sie
nahe 5 V, bringt mehr Stromreserve allein keine zusätzliche Motorkraft;
dann Leichtgängigkeit, Ausrichtung und tatsächliche Motordaten prüfen.

Die vertauschte IN-Reihenfolge kehrt die elektrische Schrittrichtung des
zweiten Motors **jeder** Klappe um. Ob die Flap dadurch tatsächlich von beiden
Seiten in dieselbe Richtung bewegt wird, hängt von der Montage ab: **beide
Wellen jeder Klappe zuerst ohne mechanische Kopplung mit kleinen Schritten
testen**. Falls die Richtung falsch ist, die Eingänge von Treiber B wie
Treiber A anschließen. Bei gemeinsam genutzten Pins sind die beiden Motoren
einer Klappe nicht unabhängig korrigierbar. Verspannung, ungleiche
Getriebestellung oder ein schwaches Netzteil können beide Motoren
gegeneinander arbeiten lassen.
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

Die vier Motorplatinen behalten D4–D11 und ihre **externe** 5-V-Versorgung.
Alle GND-Leitungen müssen verbunden sein. Das LCD kann bei passender
5-V-Nennspannung aus dem Uno-5V-Pin versorgt werden; die Motoren nicht.
Externe Motor-5V nicht zusätzlich mit dem Uno-5V-Pin verbinden. D0/D1
bleiben für die USB-Seriell-Verbindung frei. Ein zweiter Arduino ist für
diese Belegung nicht erforderlich. [Uno-R3-Pinplan](https://docs.arduino.cc/static/c57a658e0f7afad334f6f73e82dfd83d/A000066-full-pinout.pdf).

**Grün** bedeutet: Arduino bereit und beide *Schrittzähler* bei 0.
**Gelb** bedeutet: Analyseanzeige, manuell mit dem UI-Button oder dem
seriellen Befehl `Y` aktiviert. `I` setzt die Anzeige wieder auf bereit;
beide Befehle erfordern Schrittzähler 0/0. **Rot** bedeutet: Klappe bewegt
sich oder steht laut Schrittzähler außerhalb der Grundstellung, Stopp oder
Fehler. Nach erfolgreicher Rückfahrt auf 0/0 wird die Anzeige wieder grün.
Die erste LCD-Zeile
zeigt diesen Zustand bzw. den laufenden Sortierablauf; die zweite
zeigt im Stillstand `F1` und `F2` als berechnete Winkel; während der
Bewegung steht dort `MOTOR LAEUFT`. LCD-Schreibzugriffe finden nur
vor oder nach Bewegungen statt, damit sie die Schrittfolge nicht
verlangsamen. Nach einem Reset ist die angezeigte 0°-Stellung **nicht
physisch geprüft**. Die gelbe Analyseanzeige startet keine Kamera/KI und
reagiert derzeit nicht automatisch auf deren Ergebnisse.

Der Sketch verwendet die Bibliothek
[`hd44780`](https://github.com/duinoWitchery/hd44780) mit
`hd44780_I2Cexp`. Sie erkennt übliche I²C-Backpack-Adressen und
Pinbelegungen automatisch. Bibliothek vor dem Kompilieren installieren:

```bash
arduino-cli lib install 'hd44780@1.3.2'
```

In der Arduino IDE kann stattdessen im Library Manager nach
`hd44780` gesucht werden. Falls das LCD beim Start nicht erkannt wird,
sendet der Sketch `WARN LCD_NOT_FOUND <Fehlercode>` über Serial; Motoren
und Ampel bleiben verwendbar. `-4` bedeutet, dass kein I²C-Gerät
gefunden wurde. Beim Haupt-Sketch-Upload am 30. November war das LCD
laut Besitzer abgesteckt; diese Meldung ist deshalb erwartet. LCD nur
bei ausgeschalteter Versorgung wieder anschließen und den Uno neu
starten. Bei dunklen oder leeren Zeichen auch den
Kontrastregler am I²C-Modul prüfen.

### Reiner LCD-/Ampeltest ohne Motorsteuerung

`indicator_test/indicator_test.ino` verwendet **keinen** Motorpin.
Mit abgesteckten Motortreibern den Uno-Port über `arduino-cli board list`
ermitteln und den Test hochladen (Port ggf. anpassen):

```bash
arduino-cli compile --fqbn arduino:avr:uno --upload --verify \
  --port /dev/cu.usbmodem1201 arduino/indicator_test
```

Das LCD soll `LCD/AMPEL TEST` und nacheinander `GRUEN BEREIT`,
`GELB ANALYSE`, `ROT WARTEN` zeigen; jeweils nur die gleichnamige LED
leuchtet zwei Sekunden lang. Im Serial Monitor bei **9600 Baud**
erscheinen `BOOT LCD/AMPEL TEST`, `LCD_OK I2C=0x..` und `PHASE ...`.
Ein I²C-Timeout begrenzt Wartezeiten bei einem gestörten Bus. Am 30. November 2026
meldete der angeschlossene Uno nach verifiziertem Upload
`LCD_OK I2C=0x27` und `PHASE GRUEN BEREIT`, `PHASE GELB ANALYSE`,
`PHASE ROT WARTEN`. Beim erneuten Test bestätigte der Besitzer, dass der
LCD-Text wechselt. Aus dem vorherigen Farbtest sind alle drei LEDs als
funktionsfähig bekannt; Grün und Rot wirkten gleich hell, Gelb dunkler.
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
Eine [Kopie der Produktbeschreibung](https://www.netzshopping.de/p/B09MSYQ43G?channel=microsoft-css)
des vom Besitzer verlinkten Youmile-Moduls nennt für Grün **25 mA**;
dieser Wert ist hier nicht gemessen. [Arduino](https://store.arduino.cc/products/arduino-uno-rev3)
gibt für den Uno R3 **20 mA pro I/O-Pin** an. Vor
Dauerbetrieb den tatsächlichen Strom des grünen Zweigs prüfen oder
einen zusätzlichen Vorwiderstand (z. B. 100 Ω in der grünen Signalleitung)
einsetzen. Das kann Grün etwas dunkler machen; falls Helligkeit wichtig ist,
den LED-Zweig über einen geeigneten Transistor statt direkt über D12 treiben.

Wenn dieser reine Test-Sketch auf dem Uno läuft, funktioniert
`control_ui.py` nicht: Der Test verarbeitet keine Flap-Befehle. Vor dem
Motorbetrieb bei noch abgesteckten Treibern wieder
`sorter_test/sorter_test.ino` hochladen. Der Haupt-Sketch wurde am
30. November 2026 einmal bei abgesteckten Treibern hochgeladen und
verifiziert, danach aber für den erneuten LCD-Test ersetzt. Nach dem
erneuten Upload USB und Motorversorgung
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

`Analyse (gelb, nur Anzeige)` und `Bereit (grün)` schalten den angezeigten
Zustand um, ohne einen Motor oder die Kamera zu starten. Beide Buttons
erfordern laut Schrittzählern geschlossene Flaps. Ein anschließender
Sortierablauf schaltet auf Rot, bis die Rückfahrt abgeschlossen ist.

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

Seriell bei 9600 Baud: `P/G/R` = Sortierabläufe, `Y` = Analyseanzeige,
`I` = Bereitanzeige, `1/2/0` = Flap 1 direkt,
`3/4` = Flap 2 auf/zu, `+/-` und `>/<` = kleine Schritte,
`Z/X` = Zähler nullen, `!` = Stopp, `?` = Status.
Die bisherigen Befehle `A/B/C/D` bleiben erhalten. Der Sketch sendet
`POS <flap1-schritte> <flap2-schritte>` während der Bewegung und am Ende
`DONE` oder `STOPPED`. `ERROR NOT_HOME` weist einen Sortierablauf mit
nicht genullten Schrittzählern zurück.

Quellen für die elektrische Auslegung: [28BYJ-48-5V-Datenblatt](https://www.mouser.com/datasheet/2/813/step_motor_5v_28byj48_datasheet-3412809.pdf),
[ULN2003A-Datenblatt](https://www.ti.com/lit/ds/symlink/uln2003a.pdf),
[Arduino Uno Rev3](https://store.arduino.cc/products/arduino-uno-rev3).
