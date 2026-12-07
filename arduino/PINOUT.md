# Pinbelegung: Uno R3, vier Stepper, Ampel und 16×2-LCD

Aktiver Arduino-Sketch: [`sorter_test/sorter_test.ino`](sorter_test/sorter_test.ino).
Die [`control_ui.py`](control_ui.py) erlaubt manuelle Steuerung und einen
separat aktivierbaren, beaufsichtigten Kamera-Testmodus. Die Kamera
öffnet den seriellen Port selbst nicht.

## Motoren: je zwei Treiber pro Klappe

Alle vier Motoren sind **5-V-28BYJ-48** mit jeweils **eigener
ULN2003-Treiberplatine**. Der fünfpolige Stecker eines Motors bleibt
unverändert an seiner eigenen Platine. Jeweils nur die vier **IN-Eingänge**
zweier Treiber werden auf dieselben Arduino-Signale geführt:

| Uno-Pin | Flap 1 Treiber A | Flap 1 Treiber B |
| --- | --- | --- |
| D8 | IN1 | IN4 |
| D9 | IN2 | IN3 |
| D10 | IN3 | IN2 |
| D11 | IN4 | IN1 |

| Uno-Pin | Flap 2 Treiber A | Flap 2 Treiber B |
| --- | --- | --- |
| D4 | IN1 | IN4 |
| D5 | IN2 | IN3 |
| D6 | IN3 | IN2 |
| D7 | IN4 | IN1 |

Die umgekehrte IN-Reihenfolge von Treiber B kehrt dessen elektrische
Drehrichtung um. **Vor mechanischer Kopplung** die beiden Wellen jeder
Klappe mit kleinen Schritten getrennt prüfen: Sie müssen die Klappe in
dieselbe gewünschte Richtung bewegen. Falls nicht, Treiber B wie Treiber A
anschließen. Die Motor-Ausgänge oder die fünfpoligen Motorstecker niemals
miteinander verbinden oder umdrehen. Mit gemeinsamen Steuersignalen lassen
sich die beiden Motoren einer Klappe nicht einzeln korrigieren.

## Ampel und Display

Nach dem Helligkeitstest die vorübergehend getauschten Leitungen wieder
auf diese Belegung zurückstecken:

| Modulanschluss | Uno R3 | Funktion im Haupt-Sketch |
| --- | --- | --- |
| Ampel GND | GND | Gemeinsame Masse |
| Ampel R | D2 | Rot: 10 Sekunden Start, zu viel Müll, Bewegung, Stopp oder Fehler |
| Ampel Y | D3 | Gelb: Analyse (orange gibt es an diesem Modul nicht) |
| Ampel G | D12 | Grün: bereit, beide Schrittzähler bei 0 |
| LCD GND | GND | Masse |
| LCD VCC | 5V | Nur bei einem 5-V-I²C-Backpack |
| LCD SDA | A4 / SDA | I²C-Daten |
| LCD SCL | A5 / SCL | I²C-Takt |

Das LCD hat 16 Zeichen × 2 Zeilen. Beim bisherigen Hardwaretest wurde
die I²C-Adresse `0x27` erkannt; der Haupt-Sketch verwendet eine Bibliothek
mit Adresserkennung. Die rote, gelbe und grüne LED werden mit `HIGH`
eingeschaltet. Gelb ist sichtbar dunkler als Rot/Grün; das wurde beim
Tausch von D2/D3 erneut beobachtet und vorläufig akzeptiert. Die
[Stromprüfung für den grünen LED-Zweig](README.md)
steht noch aus.

## Versorgung und freie Pins

- **Uno:** per USB. **Vier ULN2003-Boards:** parallel an ein geregeltes,
  externes **5-V-Netzteil**, als neue Netzteilwahl mit 3 A Reserve.
  Netzteil-GND zusätzlich mit Uno-GND verbinden (**Pflicht**: ohne gemeinsame
  Masse schalten die ULN2003-Eingänge undefiniert; Symptom am 7. Dezember:
  Flap 1 lief nur in einer Richtung sauber). Externe Motor-5 V bei
  USB-Betrieb nicht mit dem Uno-5V-Pin verbinden. Spannung an den Boards
  beim Fahren prüfen; keine 9/12 V für 5-V-Motoren.
- **D0/D1** bleiben für USB-Serial frei; **D13, A1, A2, A3** sind derzeit frei.
- **A0: Nullpunktsensor Flap 1** – HW-870-Modul (TCRT5000-IR-Reflexsensor):
  `VCC` → 5V, `GND` → GND, `DO` → **A0**, `AO` frei. Pin-Reihenfolge je nach
  Modulversion unterschiedlich: Platinenaufdruck beachten. Montage seitlich
  auf Klappenhöhe, **außerhalb** des Schwenkkreises (Klappenenden ca. 135 mm
  von der Achse), waagerecht wenige Millimeter vor der Stirnkante der Klappe
  in 0°-Stellung; dunkle Kante mit weißem Klebeband markieren. Poti so
  einstellen, dass die Modul-LED nur nahe 0° leuchtet. Der Haupt-Sketch
  sucht damit auf `H` den Nullpunkt (siehe README). Ohne Nullpunktsuche
  beruhen Grün und die Winkel weiter nur auf Schritten.
- **A1** bleibt optional für einen zweiten Sensor an Flap 2 reserviert.

Der Haupt-Sketch wurde bei **abgesteckten Motortreibern** auf den Uno
hochgeladen und verifiziert. Er zeigt erst zehn Sekunden lang rot
`Starting` mit animierten Punkten, danach grün `READY`. Für den
Motorbetrieb danach:

1. USB und externe 5 V ausschalten; beide Klappen auf die echte
   0°-Position stellen. Flap 1 wird beim Start des Haupt-Sketches sofort
   bestromt, Flap 2 bei 0° nicht.
2. Mit eingeschalteter Motor-5V per `L`/`K` den LED-Phasentest fahren:
   Jede Platine muss die gemeldeten, benachbarten LEDs zeigen
   ([Details](README.md#laufruhe-geschwindigkeit-und-led-phasentest)).
   Pro Klappe Treiber A und B **einzeln**, jeweils nach stromlosem
   Umstecken, mit den kleinen Schrittbuttons testen. Die Wellen müssen
   mechanisch passend zueinander drehen. Vor dem Koppeln wieder auf
   die echte 0°-Position stellen.
3. Beide Treiber der ersten Klappe anschließen und die Klappe bei kleinen
   Bewegungen auf Verkanten prüfen; dann die zweite Klappe ebenso testen.
   Spannung an den Treiberboards bei Bewegung messen.
4. Erst danach die vollständigen `Paper`-, `Recycling`- und `General`-
   Abläufe mit geringer Last prüfen. Bei Stopp, Schrittverlust oder
   falscher Stellung die physische Position kontrollieren und den
   Nullpunkt nur in der echten 0°-Stellung neu setzen.

Die [Startbefehle und UI-Bedienung](README.md#sketch-und-ui-starten) stehen
in der Arduino-Anleitung.
