"""Paste TACO object cut-outs onto dark backgrounds that imitate the sorter's black tray.

TACO provides polygon masks, so each annotated object can be cut out and placed
(1-3 per image, little overlap) on a near-black, unevenly lit, noisy background.
Cut-outs come only from the matching TACO split, so synthetic validation images never
reuse training objects. Output: YOLO dataset with the ten round-1 recognition classes.

Synthetic images narrow the background domain gap; they do not replace real C920e data.
"""
import argparse
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np
import yaml

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from c920e_common import imread, imwrite  # noqa: E402  (non-ASCII-safe image IO)

GROUPS = {  # identical to scripts/prepare_small_portions.py
    'plastic_bottle': [4, 5], 'glass_bottle': [6], 'metal_can': [10, 12],
    'cardboard': [13, 14, 15, 17, 18, 19], 'paper': [30, 32, 33, 34],
    'film_wrapper': list(range(36, 43)), 'paper_cup': [20],
    'plastic_container': [21, 22, 24, 57] + list(range(43, 48)), 'cigarette': [59], 'needs_review': [],
}
NAMES = list(GROUPS)
TO_GROUP = {c: i for i, g in enumerate(GROUPS.values()) for c in g}
FALLBACK = NAMES.index('needs_review')
# 'Unlabeled litter' (58) and 'Other plastic' (29) are mostly unidentifiable crumpled fragments that
# look like film or paper. As needs_review cut-outs they taught the model that crumpled film is
# needs_review (33% of film_wrapper objects in round2d val), so they are not pasted at all.
SKIP_TACO = {58, 29}


def load_cutouts(taco_root, annotations, min_pixels):
    """Return {split: [(class_id, rgba_crop)]} cut from the prepared 640 px TACO images."""
    data = json.loads(annotations.read_text())
    manifest = json.loads((taco_root / 'manifest.json').read_text())
    split_of = {r['source_image_id']: r['split'] for r in manifest}
    infos = {i['id']: i for i in data['images']}
    by_image = defaultdict(list)
    for a in data['annotations']:
        by_image[a['image_id']].append(a)
    cutouts = defaultdict(list)
    skipped = Counter()
    for image_id, split in split_of.items():
        image = imread(taco_root / 'images' / split / f'{image_id}.jpg')
        if image is None:
            skipped['unreadable'] += 1
            continue
        info = infos[image_id]
        h, w = image.shape[:2]
        sx, sy = w / info['width'], h / info['height']
        if abs(sx - sy) > 0.02 * max(sx, sy):
            skipped['orientation_mismatch'] += 1  # stored pixels do not follow annotation geometry
            continue
        for a in by_image[image_id]:
            if a['category_id'] in SKIP_TACO:
                skipped['ambiguous_category'] += 1
                continue
            mask = np.zeros((h, w), np.uint8)
            polygons = a['segmentation'] if isinstance(a['segmentation'], list) else []
            for poly in polygons:
                pts = np.array(poly, np.float32).reshape(-1, 2) * (sx, sy)
                if len(pts) >= 3:
                    cv2.fillPoly(mask, [np.round(pts).astype(np.int32)], 255)
            if cv2.countNonZero(mask) < min_pixels:
                skipped['too_small_or_no_mask'] += 1
                continue
            x, y, bw, bh = cv2.boundingRect(mask)
            mask = cv2.erode(mask, np.ones((3, 3), np.uint8))  # drop the source-background halo
            crop = np.dstack([image[y:y + bh, x:x + bw], mask[y:y + bh, x:x + bw]])
            cutouts[split].append((TO_GROUP.get(a['category_id'], FALLBACK), crop))
    return cutouts, skipped


def dark_background(h, w, rng):
    level = rng.uniform(0, 45)
    tint = np.array([rng.uniform(0.85, 1.15) for _ in range(3)])
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    angle = rng.uniform(0, 2 * np.pi)
    gradient = (np.cos(angle) * xx / w + np.sin(angle) * yy / h)
    gradient = (gradient - gradient.min()) / (np.ptp(gradient) + 1e-6)
    light = level * (0.6 + 0.8 * gradient)
    bg = light[..., None] * tint
    bg += rng.normal(0, rng.uniform(1, 6), (h, w, 1))  # sensor noise / tray texture
    return bg


def photo_background(h, w, rng, backgrounds):
    """Random crop of a real empty-tray photo (camera ROI), flipped and re-lit."""
    bg = backgrounds[rng.integers(len(backgrounds))]
    bh, bw = bg.shape[:2]
    scale = rng.uniform(0.8, 1.0)
    ch, cw = int(bh * scale), int(bw * scale)
    y, x = int(rng.integers(0, bh - ch + 1)), int(rng.integers(0, bw - cw + 1))
    crop = cv2.resize(bg[y:y + ch, x:x + cw], (w, h), interpolation=cv2.INTER_AREA).astype(np.float32)
    if rng.random() < 0.5:
        crop = crop[:, ::-1]
    if rng.random() < 0.5:
        crop = crop[::-1]
    return crop * rng.uniform(0.8, 1.2) + rng.normal(0, 2, (h, w, 1))


def transform_crop(crop, scale, rng):
    crop = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR)
    if rng.random() < 0.5:
        crop = crop[:, ::-1]
    angle = rng.uniform(0, 360)
    h, w = crop.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    cos, sin = abs(m[0, 0]), abs(m[0, 1])
    nw, nh = int(h * sin + w * cos) + 2, int(h * cos + w * sin) + 2
    m[0, 2] += nw / 2 - w / 2
    m[1, 2] += nh / 2 - h / 2
    crop = cv2.warpAffine(np.ascontiguousarray(crop), m, (nw, nh), flags=cv2.INTER_LINEAR, borderValue=0)
    ys, xs = np.nonzero(crop[..., 3] > 127)
    if len(xs) < 16:
        return None
    return crop[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def compose(pool, size, rng, max_items, max_overlap, backgrounds=None):
    w, h = size
    canvas = photo_background(h, w, rng, backgrounds) if backgrounds else dark_background(h, w, rng)
    gain = rng.uniform(0.75, 1.25)  # overall lamp brightness
    labels, placed = [], []
    for _ in range(rng.integers(1, max_items + 1)):
        cls, crop = pool[rng.integers(len(pool))]
        if isinstance(crop, Path):
            crop = cv2.imdecode(np.fromfile(str(crop), np.uint8), cv2.IMREAD_UNCHANGED)
            if crop is None or crop.ndim != 3 or crop.shape[2] != 4:
                continue
        longest = max(crop.shape[:2])
        target = rng.uniform(0.12, 0.45) * min(w, h)  # object size range on the tray
        piece = transform_crop(crop, target / longest, rng)
        if piece is None:
            continue
        ph, pw = piece.shape[:2]
        if pw >= w or ph >= h:
            continue
        for _attempt in range(20):
            x, y = int(rng.integers(0, w - pw)), int(rng.integers(0, h - ph))
            box = (x, y, x + pw, y + ph)
            if all(overlap(box, b) <= max_overlap for b in placed):
                break
        else:
            continue
        alpha = cv2.GaussianBlur(piece[..., 3].astype(np.float32) / 255, (3, 3), 0)[..., None]
        rgb = piece[..., :3].astype(np.float32) * gain * rng.uniform(0.85, 1.15)
        # Soft contact shadow, offset away from an imaginary lamp.
        dx, dy = int(rng.integers(-8, 9)), int(rng.integers(2, 12))
        shadow = cv2.GaussianBlur(alpha[..., 0], (0, 0), 6)
        sx0, sy0 = max(0, x + dx), max(0, y + dy)
        sx1, sy1 = min(w, x + dx + pw), min(h, y + dy + ph)
        if sx1 > sx0 and sy1 > sy0:
            s = shadow[sy0 - (y + dy):sy1 - (y + dy), sx0 - (x + dx):sx1 - (x + dx)]
            canvas[sy0:sy1, sx0:sx1] *= (1 - 0.6 * s)[..., None]
        region = canvas[y:y + ph, x:x + pw]
        canvas[y:y + ph, x:x + pw] = region * (1 - alpha) + rgb * alpha
        placed.append(box)
        labels.append(f'{cls} {(x + pw / 2) / w:.10f} {(y + ph / 2) / h:.10f} {pw / w:.10f} {ph / h:.10f}')
    image = np.clip(canvas, 0, 255).astype(np.uint8)
    quality = int(rng.integers(70, 96))
    image = cv2.imdecode(cv2.imencode('.jpg', image, [cv2.IMWRITE_JPEG_QUALITY, quality])[1], cv2.IMREAD_COLOR)
    return image, labels


def overlap(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    smaller = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    return ix * iy / smaller


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--taco', type=Path, default=Path('datasets/taco_yolo'))
    parser.add_argument('--annotations', type=Path, default=Path('datasets/taco_source/annotations.json'))
    parser.add_argument('--output', type=Path, default=Path('datasets/taco_black_tray'))
    parser.add_argument('--train', type=int, default=6000, help='Synthetic train images')
    parser.add_argument('--val', type=int, default=600, help='Synthetic val images (diagnostic only)')
    parser.add_argument('--width', type=int, default=640)
    parser.add_argument('--height', type=int, default=480)
    parser.add_argument('--max-items', type=int, default=3)
    parser.add_argument('--max-overlap', type=float, default=0.15)
    parser.add_argument('--min-pixels', type=int, default=150, help='Skip tiny masks (cut-out too blurry)')
    parser.add_argument('--empty-fraction', type=float, default=0.05, help='Share of empty-tray negatives')
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--extra-cutouts', type=Path, action='append', default=[],
                        help='Folder of RGBA PNG cut-outs as <split>/<class>/*.png (repeatable), '
                             'e.g. datasets/aihub_cutouts or datasets/trashnet_cutouts')
    parser.add_argument('--backgrounds', type=Path,
                        help='Folder of real empty-tray photos cropped to the camera ROI; replaces the synthetic dark tray')
    parser.add_argument('--no-taco', action='store_true', help='Use only --extra-cutouts')
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Output already exists; choose a new directory')
    rng = np.random.default_rng(args.seed)
    random.seed(args.seed)
    if args.no_taco:
        cutouts, skipped = defaultdict(list), Counter()
    else:
        cutouts, skipped = load_cutouts(args.taco, args.annotations, args.min_pixels)
    for folder in args.extra_cutouts:
        for png in sorted(folder.glob('*/*/*.png')):
            split, cls = png.parent.parent.name, png.parent.name
            if cls in NAMES and split in ('train', 'val', 'test'):
                cutouts[split].append((NAMES.index(cls), png))  # loaded lazily to save RAM
    backgrounds = []
    if args.backgrounds:
        backgrounds = [imread(p) for p in sorted(args.backgrounds.glob('*.jpg'))]
        if not backgrounds:
            parser.error('No .jpg backgrounds found')
    print('Cut-outs per split:', {s: len(v) for s, v in cutouts.items()}, 'skipped:', dict(skipped))
    root = args.output.resolve()
    stats = {}
    for split, count in (('train', args.train), ('val', args.val), ('test', args.val)):
        (root / 'images' / split).mkdir(parents=True)
        (root / 'labels' / split).mkdir(parents=True)
        pool = cutouts[split]
        per_class = Counter(NAMES[c] for c, _ in pool)
        # Rare classes are drawn more often so they are not drowned out by film/needs_review.
        weights = np.array([1 / per_class[NAMES[c]] ** 0.5 for c, _ in pool])
        weights /= weights.sum()
        boxes = Counter()
        for n in range(count):
            if rng.random() < args.empty_fraction:
                bg = (photo_background(args.height, args.width, rng, backgrounds) if backgrounds
                      else dark_background(args.height, args.width, rng))
                image = np.clip(bg, 0, 255).astype(np.uint8)
                labels = []
            else:
                picks = [pool[i] for i in rng.choice(len(pool), size=args.max_items, p=weights)]
                image, labels = compose(picks, (args.width, args.height), rng, args.max_items, args.max_overlap,
                                        backgrounds)
            name = f'synth_{split}_{n:06d}'
            imwrite(root / 'images' / split / f'{name}.jpg', image)
            (root / 'labels' / split / f'{name}.txt').write_text('\n'.join(labels) + ('\n' if labels else ''))
            boxes.update(NAMES[int(l.split()[0])] for l in labels)
        stats[split] = {'images': count, 'source_cutouts': dict(per_class), 'boxes': dict(boxes)}
        print(split, stats[split])
    (root / 'dataset.yaml').write_text(yaml.safe_dump({'path': '.', 'train': 'images/train', 'val': 'images/val',
                                                       'test': 'images/test', 'names': dict(enumerate(NAMES))},
                                                      sort_keys=False))
    (root / 'provenance.json').write_text(json.dumps({'source': 'Polygon cut-outs (TACO and --extra-cutouts) on synthetic dark tray',
                                                      'settings': {k: str(v) for k, v in vars(args).items()},
                                                      'skipped': dict(skipped), 'stats': stats}, indent=2))
    print('Prepared', root)


if __name__ == '__main__':
    main()
