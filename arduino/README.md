# Manueller Arduino-Test für die Sortierklappen

Der aktive, direkt in der Arduino IDE öffnende Arduino-Sketch liegt in
`sorter_test/sorter_test.ino`. Die beiden älteren Dateien im Ordner `arduino/`
bleiben als unveränderte Versuchsstände erhalten. Die Buttons betätigen die
Klappen direkt; die optionale Kamera-Verknüpfung in `control_ui.py` muss im
Fenster gestartet werden. Die vollständige [Pinbelegung für vier Motoren, Ampel und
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
**Diese Masseverbindung ist Pflicht:** Ohne sie haben die IN-Signale keinen
Bezug, einzelne ULN2003-Kanäle schalten unzuverlässig und der Motor verliert
Phasen. Am 7. Dezember fehlte genau diese Verbindung, während Flap 1 nur in
einer Richtung sauber lief und in der anderen klemmte.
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

**Rot** und `Starting` mit animierten Punkten erscheinen zehn Sekunden
lang nach dem Start; in dieser Zeit werden keine Motorbefehle angenommen.
Anschließend zeigt **Grün** `READY`, solange beide *Schrittzähler* bei 0
sind. **Gelb** ist die Analyseanzeige (`Y`), auf dem LCD `TRASH IS` /
`BEING ANALYSED`. Das Ampelmodul besitzt keine orange LED. **Rot** zeigt
`TOO MUCH TRASH` bei mindestens zwei erkannten Objekten/Regionen (`T`),
`CHECK WASTE` bei anderen Kamerafehlern (`E`) sowie jeden Sortierablauf,
Stopp oder einen Fehler. `I` setzt die Anzeige bei Zählerstand 0/0 auf
`READY`. Beim Sortieren steht `SORTING ...` / `PLEASE WAIT` auf dem LCD.
Nach erfolgreicher Rückfahrt auf Zählerstand 0/0 wird die Anzeige grün.
Die Winkel im Stillstand sind aus Schritten berechnet, **nicht gemessen**;
ohne Referenzschalter ist die physische 0°-Stellung nach Reset oder
Schrittverlust nicht bestätigt. LCD-Schreibzugriffe finden nur vor oder
nach Motorbewegungen statt.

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
30. November 2026 nach dem erneuten LCD-Test bei abgesteckten Treibern
hochgeladen und verifiziert. Nach dem Upload USB und Motorversorgung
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
   neu starten. Erst nach ungefähr zehn Sekunden erscheinen `READY` und
   `POS`; dann die echte 0°-Startlage prüfen und
   das Kontrollkästchen bestätigen; dann werden die Bewegungsbuttons aktiv.

`Analyse (gelb)`, `Bereit (grün)`, `Zu viel Müll (rot)` und `Fehler (rot)`
schalten den angezeigten Zustand um, ohne einen Motor oder die Kamera zu
starten. Diese Buttons
erfordern laut Schrittzählern geschlossene Flaps. Ein anschließender
Sortierablauf schaltet auf Rot, bis die Rückfahrt abgeschlossen ist.

Die Drehrichtung beider Flaps ist in der Firmware umgedreht (`sense = -1` bei
`m1` und `m2`, 7. Dezember): Paper/General kippten Flap 1 zur falschen Seite,
Flap 2 öffnete falsch herum. Bei falscher Richtung dort das Vorzeichen ändern,
nicht die Verdrahtung. Folge für Flap 1: Paper und General kippen gemeinsam auf
die bisherige Recycling-Seite und Recycling auf die bisherige Paper-Seite;
ein vorher in `−` beobachtetes Stottern erscheint physisch gleich, in der UI
aber jetzt unter `+`. `Paper` stellt zuerst Flap 2 auf den konfigurierten Öffnungswinkel
(`FLAP2_ANGLE`, +50° seit der Testsession am 7. Dezember); Flap 1 startet erst, wenn Flap 2 `FLAP2_LEAD_PERCENT`
(80 %) seines Wegs gefahren ist, und kippt dann auf `FLAP1_ANGLE` (+80°;
100 % = streng nacheinander). Nach einer Sekunde fährt zuerst Flap 1 auf 0°,
erst danach schließt Flap 2. Simuliert bei V2 mit 50°: Flap 1 startet bei
ca. 1,3 s, Flap 2 steht nach ca. 1,7 s, Flap 1 nach ca. 3,8 s; Flap 1 ist bei
ca. 7,4 s zurück, gesamter Ablauf ca. 9,2 s. `General` bewegt
nur Flap 1 auf +80°, `Recycling` auf −80°, jeweils mit Rückfahrt. Ein
Sortierablauf startet nur, wenn beide Schrittzähler 0 melden. Die Einzelbuttons
fahren Flap 1 auf +80°, −80° oder 0° und Flap 2 auf seinen Öffnungswinkel oder
0°. Die Schrittbuttons ändern um 10 Vollschritte (ca. 1,8°). `Stopp` hält
eine laufende Schrittfolge an; anschließend müssen die Klappen kontrolliert
und gegebenenfalls einzeln zurückgefahren werden.

### Flap 1 isoliert prüfen

Bei asymmetrischem Lauf zuerst **ohne Kamera und ohne Sortierablauf** das
Terminalskript verwenden. Der Haupt-Sketch bleibt auf dem Uno; das Skript
sendet ausschließlich die vorhandenen `+`/`-`-Befehle für Flap 1 (jeweils
10 Vollschritte, etwa 1,8°). Flap 2 bekommt keinen Bewegungsbefehl.
Steuerfenster und Serial Monitor vorher schließen, da der Port nur einmal
geöffnet werden kann.

```bash
.venv/bin/python arduino/flap1_diagnostic.py
```

Das Skript verlangt vor dem Verbinden die Bestätigung `ZERO`, denn beim
Öffnen des Ports startet der Uno neu und nimmt die aktuelle Lage als 0° an.
Danach jeweils nur `+` oder `-` eingeben und die beiden Wellen nach **jedem**
Schritt beobachten; `?` zeigt den Schrittzähler, `q` beendet. Der angezeigte
Winkel ist keine Messung: Ein blockierter Motor kann Schritte verlieren,
während der Zähler weiterläuft. Bei Klemmen die **externe Motorversorgung
abschalten** und die physische Lage prüfen. Auch nach `q` hält der Haupt-Sketch
Flap 1 weiter bestromt, solange die Motorversorgung eingeschaltet ist.

Wenn eine Richtung klemmt: stromlos machen, die mechanische Kopplung lösen
und jede Welle frei in beide Richtungen prüfen. Danach
Treiber A und B **einzeln** testen (jeweils den anderen Treiber nur bei
ausgeschalteter USB- und 5-V-Versorgung abstecken). Laufen beide einzeln,
aber gekoppelt nicht, Kopplung/Versatz/Anschläge prüfen. Klemmt schon eine
einzelne Welle, Treiber-Eingänge, Motorstecker und 5 V direkt am Treiber
während der Bewegung prüfen. Die fünfpoligen Motorstecker bleiben auf
ihren eigenen ULN2003-Boards und werden nicht umgepolt.

### Laufruhe, Geschwindigkeit und LED-Phasentest

Der Haupt-Sketch taktet jeden Schritt über `micros()` relativ zum tatsächlich
ausgeführten vorherigen Schritt. Serielle Ausgaben verlängern damit keine
Schrittpause, und nach einer Verzögerung folgen keine schnellen
Aufholschritte. Vor jeder Bewegung hält er die aktuelle Phase 30 ms, damit
der Rotor einrastet (wichtig für das bei 0° stromlose Flap 2). Die Rampe
beschleunigt mit konstanter Beschleunigung statt linear in der Pausenzeit.

`V` wechselt die Geschwindigkeitsstufe (Vollschritte/s, nach Reset wieder V2):

| Stufe | Start → Fahrt | 0° → 90° | Zweck |
| --- | --- | --- | --- |
| V1 | 80 → 120 | ca. 4,6 s | größte Drehmomentreserve für Tests unter Last |
| V2 | 100 → 200 | ca. 2,9 s | Standard |
| V3 | 125 → 250 | ca. 2,3 s | Geschwindigkeit der vorherigen Firmware |

Die Zeiten stammen aus einer Simulation des Sketches, nicht aus einer Messung.
Ein 28BYJ-48 hat bei kleinerer Drehzahl mehr Drehmoment. Klemmt eine Klappe
auch in V1, ist eher Verdrahtung oder Mechanik die Ursache als fehlendes
Drehmoment.

`L` (Flap 1) bzw. `K` (Flap 2) fährt vier sehr langsame Schritte (3 s je
Schritt) hin und wieder zurück; die Ampel ist währenddessen rot und meldet je Schritt z. B.
`PHASE 1 +1 A=-23- B=-23-`: Diese IN-LEDs (LED A–D = IN1–IN4) müssen auf
Treiber A bzw. B leuchten. Auf jeder Platine müssen immer **zwei benachbarte**
LEDs leuchten (1+2, 2+3, 3+4, 4+1). Leuchtet 1+3 oder 2+4, bleibt eine LED
dunkel oder weicht das Muster von der Meldung ab, ist die IN-Verdrahtung
dieser Platine falsch. Die LEDs werden aus der Motor-5V versorgt; für den Test
muss sie eingeschaltet sein. Bei der langsamen Fahrt lässt sich auch an jedem
Motorgehäuse fühlen, ob er jeden Schritt sauber mitmacht. Im
`flap1_diagnostic.py` lösen `l` und `v` diese Befehle aus.

### Nullpunktsuche Flap 1 mit HW-870 (A0)

Verdrahtung und Montage: [PINOUT.md](PINOUT.md). Button **„Nullpunkt suchen“**
im Steuerfenster bzw. seriell `H`: Flap 1 fährt auf −15°, dann langsam
(80 Schritte/s) bis höchstens +15° und merkt sich, wo der Sensor an- und
wieder ausgeht (jeweils zwei gleiche Messungen hintereinander gegen
Flackern). Die **Mitte** dieses Bereichs wird 0°; das macht das Ergebnis
weitgehend unabhängig vom Poti. Danach fährt die Klappe von der Minus-Seite
auf 0°, also in derselben Richtung wie die Suche, damit das Getriebespiel
gleich wirkt. Der Uno meldet `HOME <Abweichung in Schritten>` (positiv =
Flap 1 stand auf der Plus-Seite), das Fenster zeigt sie in Grad. Fehler
`HOME_NOT_FOUND` (Klappe fährt zurück auf den alten Nullpunkt): kein Signal,
Signal dauerhaft an, Bereich breiter als 12° (Poti verstellt) oder
Abweichung größer als etwa 11°. `?` meldet zusätzlich `SENSOR1 0/1`.
`AUTO_HOME_FLAP1` im Sketch würde nach jedem Sortierablauf automatisch
suchen; das bleibt `false`, bis die Suche am echten Aufbau geprüft ist.
In einer Host-Simulation mit flackernder Kante fand die Suche Abweichungen
von 0, ±12, +40 und −45 Schritten exakt (2,3–3,3 s); am Aufbau noch nicht
getestet.

### Spulen-Check per Klick (alle vier Treiber)

```bash
.venv/bin/python arduino/coil_check_ui.py            # beide Flaps
.venv/bin/python arduino/coil_check_ui.py --flap 1   # nur Flap 1
```

Das Fenster setzt pro Klick auf **Next** genau ein Pin-Muster und zeigt groß,
welche LEDs (A–D = IN1–IN4) auf Treiber A und Treiber B leuchten müssen:
zuerst jede Arduino-Leitung einzeln (D8–D11, dann D4–D7), danach die normale
Zwei-Spulen-Schrittfolge. So lässt sich jedes Kabel einer LED zuordnen.
Für jeden Schritt klickt man in der „Ist“-Reihe die LEDs an, die
tatsächlich leuchten, hakt an, ob der Motor am jeweiligen Treiber getickt hat,
und kann eine Notiz ergänzen. „Speichern & Next“ schreibt Soll und Ist in eine
CSV unter `arduino/coil_check_logs/` (lokal, nicht in Git) und ins Terminal.
Aus den Einzelleitungs-Schritten lässt sich ablesen, auf welcher LED jedes
Kabel tatsächlich ankommt. Eine nur schwach leuchtende LED deutet auf einen
Kanal hin, der nicht voll durchschaltet (Steckkontakt am IN-Pin, Lötstelle
oder ULN2003-Kanal); das in der Notiz vermerken. Die UI nutzt die Firmware-Befehle `W<hex>`/`U<hex>` (Bit 0 = D8
bzw. D4 … Bit 3 = D11 bzw. D7) und stellt am Ende bzw. beim Schließen mit
`W-`/`U-` den Normalzustand her. Die Klappen bewegen sich dabei nur um
Bruchteile eines Grads; der Schrittzähler ändert sich nicht. Steuerfenster
und Serial Monitor vorher schließen; Motor-5V muss an sein.

### Flap 1 zwischen +75°, 0° und −75° fahren

Das beaufsichtigte Skript benutzt den unveränderten Haupt-Sketch und fährt
Flap 1 wiederholt `+75,6° → 0° → −75,6° → 0°`. Die Abweichung von 75°
kommt von den vorhandenen 10er-Schrittbefehlen (43 × 10 Schritte pro Seite).
**Vor jeder Teilfahrt und nach jeweils etwa 9°** verlangt es Enter; mit
`q` kann der nächste Abschnitt ausgelassen und der Test beendet werden.
`Ctrl-C` fordert Stopp
an; bei mechanischem Klemmen die externe Motor-5-V-Versorgung unmittelbar
abschalten. Flap 2 erhält keinen Fahrbefehl.

```bash
.venv/bin/python arduino/flap1_sweep.py --cycles 1
```

Ohne `--cycles` wiederholt das Skript die Folge bis `q`, immer mit Pause vor
jedem Abschnitt. Vor dem Start die physische 0°-Lage herstellen: Der letzte
beaufsichtigte Test endete laut Schrittzähler bei +19,3°, und ein Reset
allein fährt die Klappe nicht zurück. Die bekannten Probleme beim Fahren
in Gegenrichtung können durch den Schrittzähler **nicht** erkannt werden.
Deshalb erst die Kopplung bzw. beide Motoren einzeln prüfen und den Sweep
nur mit beobachteter, freier Mechanik ausführen. Auch nach dem Schließen
des Skripts hält der Haupt-Sketch Flap 1 bestromt, solange externe Motor-5 V
eingeschaltet sind.

## Optionaler Kamera-Testmodus

Nach `READY` und Bestätigung der echten 0°-Stellung im Steuerfenster auf
**Kamera starten** drücken. Das Kamerafenster erscheint separat. Die leere
Ablage freiräumen und dort mit **B** kalibrieren; mit **Q** wird die
Kamera beendet. Das Steuerfenster übersetzt Kamerastatus in Ampelfarben:
eine erkannte Sache/Region → Gelb, mindestens zwei erkannte Sachen oder
Vordergrundregionen → Rot mit `TOO MUCH TRASH`, leere Ablage → Grün.
Weitere blockierte Kameraentscheidungen zeigen Rot mit `CHECK WASTE`.
Die manuelle Motorbedienung ist während des Kameramodus deaktiviert;
**Stopp** bleibt für eine laufende Bewegung verfügbar.

**Automatisch sortieren (Test)** ist beim Start ausgeschaltet. Nur wenn
es aktiv angehakt ist, leitet die UI ein stabiles Kameraereignis an den
Uno weiter. Erforderlich sind genau **eine** erkannte Box, genau **eine**
Vordergrundregion, ein vollständiger stabiler Kameraentscheid, bestätigte
0°-Startstellung und freie Motorsteuerung. Gemischter Müll, mehrfache oder
unvollständige Erkennung, leere Szenen und bekannte Sonderabfälle lösen
keinen Motorbefehl aus. Nach einem Sortierbefehl bleibt die Kamera bis zur
vollständig geleerten Ablage gesperrt. Grün nach der Rückfahrt bezieht
sich derzeit nur auf die Schrittzähler.

Der verwendete lokale Checkpoint `weights/small_portions_yolo26n.pt` ist
**experimentell**. `config/small_portions_demo.json` enthält derzeit
keine freigegebenen Entsorgungsregeln (`site_verified: false`): Ein
vollständig erkanntes Einzelobjekt kann nur als `UNSURE → General`
sortiert werden. Paper/Recycling-Automatik erfordert zuerst geprüfte
Regeln und passende Modellklassen. Die Erkennung kann Gegenstände
übersehen; „eins erkannt“ beweist nicht, dass wirklich nur einer in der
Ablage liegt. Den Test daher beaufsichtigen und nur mit leichter Last
starten. Der normale Kamerabefehl ohne `--status-json` bleibt unverändert.

Die Nullpunkt-Buttons **bewegen keine Klappe**: sie setzen nur den jeweiligen
Schrittzähler auf 0. Nur benutzen, wenn die echte Stellung geprüft wurde.
Auch nach Arduino-Reset gilt die aktuelle Stellung ungeprüft als 0°.
Die angezeigten Winkel sind aus gesendeten Schritten berechnet, **nicht
gemessen**. Bei Schrittverlust, mechanischem Schlupf, Getriebespiel oder
falscher Initialstellung sind sie ungenau. Für echte Winkelrückmeldung
sind Referenzschalter oder Winkelsensoren nötig. Der Sketch hat keine
mechanischen Endschalter; die Softwaregrenzen von ±90° bzw. ±50° beziehen
sich nur auf den angenommenen Nullpunkt.

Seriell bei 9600 Baud: `P/G/R` = Sortierabläufe, `Y` = Analyseanzeige,
`T` = zu viel Müll, `E` = Fehler, `I` = Bereitanzeige,
`1/2/0` = Flap 1 direkt,
`3/4` = Flap 2 auf/zu, `+/-` und `>/<` = kleine Schritte,
`Z/X` = Zähler nullen, `!` = Stopp, `?` = Status.
`L/K` = LED-Phasentest Flap 1/Flap 2, `V` = Geschwindigkeitsstufe,
`W<hex>/U<hex>` = Pins von Flap 1/Flap 2 direkt setzen (Spulen-Check),
`W-/U-` = Normalzustand, `H` = Nullpunktsuche Flap 1 (Antwort `HOME <n>`).
Die bisherigen Befehle `A/B/C/D` bleiben erhalten. Der Sketch sendet
`POS <flap1-schritte> <flap2-schritte>` während der Bewegung und am Ende
`DONE` oder `STOPPED`. `ERROR NOT_HOME` weist einen Sortierablauf mit
nicht genullten Schrittzählern zurück.

Quellen für die elektrische Auslegung: [28BYJ-48-5V-Datenblatt](https://www.mouser.com/datasheet/2/813/step_motor_5v_28byj48_datasheet-3412809.pdf),
[ULN2003A-Datenblatt](https://www.ti.com/lit/ds/symlink/uln2003a.pdf),
[Arduino Uno Rev3](https://store.arduino.cc/products/arduino-uno-rev3).
