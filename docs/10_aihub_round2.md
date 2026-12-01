# Round 2: AI Hub data added to the small-portion detector

Started **1 December 2026** on the Windows 11 laptop (Intel Core Ultra 5 225H,
15 GB RAM, no CUDA GPU; CPU training). Experimental only: the result does
**not** replace `weights/small_portions_yolo26n.pt` or the live default.

## Data

### AI Hub "생활 폐기물 이미지" (local only)

Source: [AI Hub dataset 140](https://www.aihub.or.kr/aihubdata/data/view.do?dataSetSn=140),
downloaded by a Korean team member through their own approved account.
Archive folder name `085.생활_폐기물_이미지`. AI Hub terms forbid
redistribution: the downloads, converted images and labels stay outside Git
and must not be shared publicly. Photos are smartphone images (1920×1080 to
3264×1836) of one object on outdoor/indoor ground, five views per object
folder. Each label JSON has one box or polygon with `CLASS`/`DETAILS`
(e.g. `캔류`/`맥주캔`) plus damage/transparency attributes.

Downloads available so far (all under `01.데이터/`):

| Download | Content | Used in round 2 |
|---|---|---|
| `1.Training/라벨링데이터` (all 128 subclasses, 609,927 JSON, 654 MB) | labels | yes |
| `1.Training/원천데이터/캔류/맥주캔` (6,910 images, 1,382 objects, 3.5 GB) | images | **yes** → `metal_can` |
| `1.Training/원천데이터/도기류/컵` (ceramic mugs, 2.6 GB) | images | no (not disposable cups) |
| `2.Validation/원천데이터/` 유리병/음료수병, 종이류/상자류, 비닐/봉투·일회용덮개·포장제, 도기류/컵·병 | images | no: matching `2.Validation/라벨링데이터` not downloaded yet |

Validation-split images cannot use Training labels (different files), so only
beer cans had both images and labels.

`scripts/prepare_aihub.py` reads the AI Hub tars directly (each tar holds the
byte-range parts of one zip; names are CP949), keeps images with 1–3 boxes and
box overlap ≤ 15 % of the smaller box (same rules as the TACO small-portion
selection), converts polygons to their bounding box, resizes the longest side
to 640 px and maps `(CLASS, DETAILS)` to the ten recognition classes. Unlisted
subclasses become `needs_review`; `종이류/음료수곽` (cartons) and `도기류/컵`
(ceramic cups) are deliberately mapped to `needs_review`, not `paper`/`cup`.
The split is by AI Hub **object folder** (hash-based, ~80/10/10), so all views
of one physical object stay in one split. Caps limit imbalance: up to 150
train objects × 2 views, and 60 objects × 1 view each for val and test.

Checks: all 6,910 beer-can images matched a label; no EXIF rotation; boxes
drawn on raw and converted images aligned with the cans; all 300 sampled
labels had exactly one box (10 % are polygons). Limitation: AI Hub labels only
the target object, so unrelated background objects (e.g. a box at the frame
edge) are sometimes visible but unlabelled.

Result `aihub_cans_v1`: train 300 images (150 objects), val 60, test 60, all
`metal_can`.

### TACO small portions (reproduced)

`scripts/prepare_taco.py` + `scripts/prepare_small_portions.py` reproduced the
round-1 data exactly on this machine: 434 / 68 / 150 images with identical
per-class box counts (466 original-only images excluded, 1 exact duplicate).

### Combined

`scripts/combine_datasets.py` hard-links both into `round2_taco_cans` without
re-splitting: train 734 images / 949 boxes, val 128 / 163, test 210 / 308.
`scripts/train.py --check-only` passed.

Data were built outside OneDrive (`C:\Users\lucys\waste_data`) because the
repository folder syncs to OneDrive and the disk had only ~9 GB free.

## Reproduce

```powershell
cd C:\Users\lucys\waste_data   # any folder outside the synced repo
$R = "<repo path>"
& "$R\.venv\Scripts\python.exe" "$R\scripts\prepare_taco.py"
& "$R\.venv\Scripts\python.exe" "$R\scripts\prepare_small_portions.py" --output datasets/taco_small_portions
& "$R\.venv\Scripts\python.exe" "$R\scripts\prepare_aihub.py" --labels-tar "<1.Training 라벨링데이터 tar>" --images-tar "<맥주캔 원천데이터 tar>" --output datasets/aihub_cans_v1
& "$R\.venv\Scripts\python.exe" "$R\scripts\combine_datasets.py" datasets/taco_small_portions datasets/aihub_cans_v1 --output datasets/round2_taco_cans
& "$R\.venv\Scripts\python.exe" "$R\scripts\train.py" --data datasets/round2_taco_cans/dataset.yaml --weights "$R\weights\small_portions_yolo26n.pt" --device cpu --epochs 20 --imgsz 416 --batch 4 --small-portions --name round2_taco_cans
```

## Training and results

Fine-tuned from `weights/small_portions_yolo26n.pt` (round-1 epoch 18,
SHA-256 `0a2390…ffce8`), 20 epochs, 416 px, batch 4, seed 42, CPU, mosaic/
MixUp/CutMix/copy-paste off (`--small-portions`). 20 epochs took 0.41 h.
The best checkpoint (epoch 19, by Ultralytics fitness on the **combined**
val split) is local only:
`C:\Users\lucys\waste_data\runs\waste_training\round2_taco_cans\weights\best.pt`,
SHA-256 `48995cebfffedec71eb76b3afef1ec96b586728178939b5c0e34b924c1fc6f66`.

Both models evaluated with `scripts/evaluate.py --split val --device cpu
--imgsz 416` on each source's val split separately. Test splits were not used.

| Val set | Model | Precision | Recall | mAP@50 | mAP@50–95 |
|---|---|---|---|---|---|
| TACO small portions (68 images, 103 boxes) | round 1 (baseline, re-measured on this PC) | 0.680 | 0.160 | 0.197 | 0.155 |
| | **round 2** | 0.748 | 0.153 | 0.221 | 0.163 |
| AI Hub beer cans (60 images, 60 objects) | round 1 | 0.309 | 0.833 | 0.668 | 0.532 |
| | **round 2** | 0.983 | 0.983 | 0.974 | 0.910 |

Round-1 baseline on TACO val re-measured here (0.197 / 0.155) is close to,
not identical with, the recorded Apple MPS result (0.193 / 0.154).

Per-class mAP@50 on TACO val, round 1 → round 2: plastic_bottle 0.050 →
0.194, film_wrapper 0.337 → 0.397, cardboard 0.191 → 0.196, paper 0.046 →
0.067, metal_can 1.0 → 1.0 (one box), needs_review 0.144 → 0.139 (recall
0.153 → 0.087), glass_bottle, plastic_container and cigarette ~0 in both.

Interpretation, honestly:

- On AI Hub cans the false-positive problem largely disappeared (precision
  0.31 → 0.98). This is **in-domain**: val cans are different physical
  objects but the same AI Hub photo style. It does not show C920e or
  in-bin performance.
- On TACO the aggregate moved slightly up while recall moved slightly down;
  with 68 images and several classes having 1–5 boxes, these differences are
  within noise. Round 2 did not fix the missing classes; it mainly added cans.
- `needs_review` recall dropped (0.153 → 0.087). Watch for unknown items
  being missed rather than flagged.
- The epoch was selected on the combined val split that these numbers come
  from, so they are slightly optimistic. Test splits remain untouched.
- **Not deployed.** `weights/small_portions_yolo26n.pt` remains the live
  default; round 2 is experimental.

## Next

1. Add AI Hub `페트병/일회용음료수잔` (cup), `캔류/커피캔`, `종이류/종이봉투·노트·신문지`
   (Training images; labels already present) and Validation `페트병/페트병`,
   `플라스틱류/밀폐용기` plus `2.Validation/라벨링데이터`.
2. Re-run `prepare_aihub.py` with all image tars into a new output, combine
   with TACO and retrain (round 3); keep per-source val reporting.
3. Collect C920e scenes at the bin for a real holdout before any default-model
   change.
