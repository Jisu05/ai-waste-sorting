"""Cut single objects out of TrashNet photos (one item on a white posterboard).

TrashNet (github.com/garythung/trashnet, MIT) has class labels but no boxes. Its plain
background lets us segment the item automatically: colour distance from the border
background -> Otsu threshold -> largest component -> GrabCut refinement. Images where the
item touches the frame edge (close-ups) or the mask is implausible are discarded.

Output: RGBA PNG cut-outs in <output>/<split>/<class>/ for synth_black_tray.py --extra-cutouts.
Ambiguous TrashNet classes (plastic = bottles+containers, trash = mixed) are not used.
"""
import argparse
import json
import random
import sys
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from c920e_common import imread, imwrite  # noqa: E402

MAPPING = {'glass': 'glass_bottle', 'metal': 'metal_can', 'paper': 'paper', 'cardboard': 'cardboard'}


def segment(image, border=8):
    h, w = image.shape[:2]
    lab = cv2.cvtColor(cv2.GaussianBlur(image, (5, 5), 0), cv2.COLOR_BGR2LAB).astype(np.float32)
    edge = np.concatenate([lab[:border].reshape(-1, 3), lab[-border:].reshape(-1, 3),
                           lab[:, :border].reshape(-1, 3), lab[:, -border:].reshape(-1, 3)])
    # Background varies with shading: model it as a smooth surface via heavy blur of a border-filled image.
    distance = np.linalg.norm((lab - np.median(edge, axis=0)) * (0.5, 1.0, 1.0), axis=2)
    distance = cv2.normalize(distance, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    _, mask = cv2.threshold(distance, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8), iterations=2)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    if count < 2:
        return None, 'no_object'
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    mask = np.where(labels == largest, 255, 0).astype(np.uint8)
    # GrabCut refinement: initial mask = probable fg/bg, outer border = sure background.
    gc = np.where(mask > 0, cv2.GC_PR_FGD, cv2.GC_PR_BGD).astype(np.uint8)
    gc[:border], gc[-border:], gc[:, :border], gc[:, -border:] = cv2.GC_BGD, cv2.GC_BGD, cv2.GC_BGD, cv2.GC_BGD
    gc[cv2.erode(mask, np.ones((15, 15), np.uint8)) > 0] = cv2.GC_FGD
    try:
        cv2.grabCut(image, gc, None, np.zeros((1, 65)), np.zeros((1, 65)), 4, cv2.GC_INIT_WITH_MASK)
    except cv2.error:
        return None, 'grabcut_failed'
    mask = np.where((gc == cv2.GC_FGD) | (gc == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    if count < 2:
        return None, 'no_object'
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    mask = np.where(labels == largest, 255, 0).astype(np.uint8)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    mask = cv2.drawContours(np.zeros_like(mask), contours, -1, 255, cv2.FILLED)  # fill holes
    x, y, bw, bh = cv2.boundingRect(mask)
    area = cv2.countNonZero(mask) / (h * w)
    if x <= border + 2 or y <= border + 2 or x + bw >= w - border - 2 or y + bh >= h - border - 2:
        return None, 'touches_edge'
    if not 0.03 <= area <= 0.6:
        return None, 'implausible_area'
    if cv2.countNonZero(mask) / (bw * bh) < 0.25:
        return None, 'fragmented'
    return (x, y, bw, bh, mask), None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--source', type=Path, default=Path('datasets/trashnet_source/dataset-resized'))
    parser.add_argument('--output', type=Path, default=Path('datasets/trashnet_cutouts'))
    parser.add_argument('--seed', type=int, default=42)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Output already exists; choose a new directory')
    rng = random.Random(args.seed)
    kept, rejected = Counter(), Counter()
    for folder, cls in MAPPING.items():
        files = sorted((args.source / folder).glob('*.jpg'))
        rng.shuffle(files)
        n = len(files)
        for i, path in enumerate(files):
            split = 'test' if i < 0.15 * n else 'val' if i < 0.3 * n else 'train'
            image = imread(path)
            result, reason = segment(image)
            if result is None:
                rejected[f'{cls}:{reason}'] += 1
                continue
            x, y, bw, bh, mask = result
            mask = cv2.erode(mask, np.ones((3, 3), np.uint8))
            crop = np.dstack([image[y:y + bh, x:x + bw], mask[y:y + bh, x:x + bw]])
            target = args.output / split / cls
            target.mkdir(parents=True, exist_ok=True)
            ok, buffer = cv2.imencode('.png', crop)
            (target / f'{path.stem}.png').write_bytes(buffer.tobytes())
            kept[f'{split}:{cls}'] += 1
    (args.output / 'provenance.json').write_text(json.dumps({
        'source': 'https://huggingface.co/datasets/garythung/trashnet (dataset-resized.zip, MIT)',
        'mapping': MAPPING, 'kept': dict(kept), 'rejected': dict(rejected),
        'note': 'Automatic segmentation; review the contact sheet. Random per-image split; '
                'the same physical item may appear in several photos.'}, indent=2))
    print('kept', dict(sorted(kept.items())))
    print('rejected', dict(sorted(rejected.items())))


if __name__ == '__main__':
    main()
