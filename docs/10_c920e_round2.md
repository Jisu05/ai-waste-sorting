# Training round 2 — own C920e tray data

Round 1 showed that public outdoor TACO photos are not enough (validation recall 15.8%). Round 2 trains on images taken with the **Logitech C920e** mounted in the real sorter, on the real tray, under the real lighting. Classes stay the ten round-1 recognition classes (same IDs), so TACO data can still be added to the training pool:

`plastic_bottle, glass_bottle, metal_can, cardboard, paper, film_wrapper, cup, plastic_container, cigarette, needs_review`

These are recognition labels, not disposal decisions. `needs_review` is for items that should be blocked (batteries, cartons, anything unclear).

## 0. Setup (Windows + NVIDIA GPU)

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126
.venv\Scripts\python -m pip install -r requirements.txt pyyaml requests
```

`scripts/train.py` now picks the device automatically (CUDA GPU → Apple MPS → CPU). On macOS use `.venv/bin/python` instead of `.venv\Scripts\python`.

Mount the camera at its final position and keep it there for all sessions. If the position or lighting changes in the final build, collect again under the new conditions.

## 1. Register physical items

Every physical item gets an ID; its pool (train/val/test, about 60/20/20 per class) is fixed at registration so the same item never appears in two pools.

```powershell
.venv\Scripts\python scripts/capture_dataset.py register plastic_bottle 10 --description "assorted PET bottles"
.venv\Scripts\python scripts/capture_dataset.py status
```

Write the printed ID (e.g. `plastic_bottle_003`) on a small removable note — keep notes out of the camera view while shooting.

## 2. Capture

```powershell
.venv\Scripts\python scripts/capture_dataset.py capture --camera 0
```

Type the IDs on the tray (e.g. `plastic_bottle_003, metal_can_001`), then press **SPACE** for each view, moving/rotating the items between shots; **N** for the next scene, **Q** to quit. A blank entry records an empty tray. Items from different pools cannot be combined in one scene. `--fixed-focus 0..250` disables C920e autofocus if focus hunts.

Suggested first goal: **≥10 items per class** (more for frequent classes), 5–10 views each alone, plus scenes with 2–3 separated items (same class and mixed), empty trays, hands, and items with labels/caps. Images go to `datasets/c920e/captures/<session>/` (ignored by Git).

## 3. Label

```powershell
.venv\Scripts\python scripts/label_tool.py
```

Drag one box per item; the class comes from the item ID. **ENTER** saves, **Z** undoes, **1–9** selects the item, **F** saves with fewer boxes if an item is fully out of view, **A** goes back, **Q** quits (progress is kept).

## 4. Build the dataset and train

```powershell
.venv\Scripts\python scripts/build_c920e_dataset.py --output datasets/c920e_round2_v1
# optional: add TACO small-portion images to the train pool only
#   --taco-train datasets/taco_small_portions
.venv\Scripts\python scripts/train.py --data datasets/c920e_round2_v1/dataset.yaml --check-only
.venv\Scripts\python scripts/train.py --data datasets/c920e_round2_v1/dataset.yaml --epochs 100 --imgsz 640 --batch 16 --name c920e_round2_v1 --small-portions
```

Select models on validation only; evaluate the test pool once at the end (`scripts/evaluate.py --split test`). Record results in `DEVELOPMENT_STATUS.md`. A new checkpoint does not replace the live model automatically.
