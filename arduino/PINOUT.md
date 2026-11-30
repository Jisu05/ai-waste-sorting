# Pinbelegung: Uno R3, vier Stepper, Ampel und 16×2-LCD

Aktiver Arduino-Sketch: [`sorter_test/sorter_test.ino`](sorter_test/sorter_test.ino).
Die Steuerung arbeitet **manuell** über [`control_ui.py`](control_ui.py);
die Kamera-Software sendet derzeit keine Arduino-Befehle.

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
| Ampel R | D2 | Rot: Bewegung, Klappe laut Zähler offen, Stopp oder Fehler |
| Ampel Y | D3 | Gelb: manuell gesetzte Analyseanzeige |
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
  Netzteil-GND zusätzlich mit Uno-GND verbinden. Externe Motor-5 V bei
  USB-Betrieb nicht mit dem Uno-5V-Pin verbinden. Spannung an den Boards
  beim Fahren prüfen; keine 9/12 V für 5-V-Motoren.
- **D0/D1** bleiben für USB-Serial frei; **D13, A2, A3** sind derzeit frei.
- **A0** ist für einen noch nicht integrierten Referenzschalter an der
  horizontalen Stellung von Flap 1 reserviert, **A1** optional für Flap 2.
  Vorgesehene Verdrahtung je Schalter: `NO` an A0 bzw. A1, `COM` an GND;
  mit `INPUT_PULLUP` ist `LOW` die betätigte Stellung. Der aktuelle
  Haupt-Sketch liest diese Schalter **noch nicht**. Grün und die Winkel
  beruhen nur auf Schritten; nach Reset oder Schrittverlust ist 0° nicht
  physisch bestätigt.

Der Haupt-Sketch wurde für die Testphase bei **abgesteckten
Motortreibern** auf den Uno hochgeladen und verifiziert. Das LCD war dabei
ebenfalls abgesteckt; `WARN LCD_NOT_FOUND -4` ist in diesem Zustand
erwartet. Vor dem Motorbetrieb das LCD bei ausgeschalteter Versorgung
anschließen und den Uno neu starten, damit es erkannt wird. Dann:

1. USB und externe 5 V ausschalten; beide Klappen auf die echte
   0°-Position stellen. Flap 1 wird beim Start des Haupt-Sketches sofort
   bestromt, Flap 2 bei 0° nicht.
2. Pro Klappe Treiber A und B **einzeln**, jeweils nach stromlosem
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
