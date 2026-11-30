# Privater Modelltransfer für die Kamera-Testphase

Das aktuelle **experimentelle** Modell ist `weights/small_portions_yolo26n.pt`.
Sein SHA-256-Hash ist
`0a2390613b71599830902459077ee129db3496b53814164c0f1975070a8ffce8`
(5.420.549 Bytes). Er stimmt mit
[`small_portions_metrics.json`](small_portions_metrics.json) überein.

Die Gewichte bleiben außerhalb von Git und öffentlichen GitHub-Releases.
Auf dem Trainings-Mac liegt das für einen privaten Transfer vorbereitete
Archiv unter `weights/handoff/small_portions_model_2026-11-30.zip`.
Dieses Archiv per AirDrop oder einem privaten Datei-Link an die Kollegin
übertragen. **Nicht** in den öffentlichen Repository-Ordner `git add`en
oder als öffentliches Release hochladen.

Die Kollegin klont zuerst das Repository. Dann im Repository-Hauptordner:

```bash
unzip /pfad/zum/small_portions_model_2026-11-30.zip
```

Das Archiv legt `weights/small_portions_yolo26n.pt` und eine Kopie dieser
Anleitung an. Den erhaltenen Hash prüfen:

```bash
python3 - <<'PY'
import hashlib
from pathlib import Path

path = Path('weights/small_portions_yolo26n.pt')
digest = hashlib.sha256(path.read_bytes()).hexdigest()
print(digest)
assert digest == '0a2390613b71599830902459077ee129db3496b53814164c0f1975070a8ffce8'
PY
```

Danach die Python-Abhängigkeiten wie in der [Projekt-README](../README.md)
installieren und die Kamera **nur zur beaufsichtigten Sichtprüfung** starten:

```bash
.venv/bin/python -m waste_sorter --camera 0 \
  --weights weights/small_portions_yolo26n.pt \
  --config config/small_portions_demo.json
```

Dieses Modell ist nicht das Live-Standardmodell. Die dokumentierten
Validierungswerte sind Erkennungsmetriken, keine Sortiergenauigkeit; siehe
[Experimentbericht](09_small_portions_training.md). Die Konfiguration
blockiert ungeklärte Szenen und verbindet die Kamera nicht mit dem Arduino.
