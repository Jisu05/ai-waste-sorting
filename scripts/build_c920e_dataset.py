"""Assemble reviewed C920e captures into a YOLO dataset for scripts/train.py.

Validation and test always contain C920e tray images only. Public TACO small-portion
images (same 10-class IDs) can optionally be added to *train* with --taco-train.
"""
import argparse
import json
import shutil
import sys
from collections import Counter
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from c920e_common import CAPTURES, CLASSES, SPLITS, load_registry  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True, help='New directory, e.g. datasets/c920e_round2_v1')
    parser.add_argument('--taco-train', type=Path,
                        help='Optional TACO small-portion dataset root (datasets/taco_small_portions) for extra train images')
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Output already exists; choose a new directory to avoid stale data')
    rows = load_registry()
    metas = sorted(CAPTURES.rglob('*.json'))
    root = args.output.resolve()
    for s in SPLITS:
        for kind in ('images', 'labels'):
            (root / kind / s).mkdir(parents=True)
    images, boxes = Counter(), {s: Counter() for s in SPLITS}
    skipped = 0
    manifest = []
    for meta_path in metas:
        meta = json.loads(meta_path.read_text(encoding='utf-8'))
        if not meta['reviewed']:
            skipped += 1
            continue
        split = meta['split']
        for oid in meta['object_ids']:
            if rows.get(oid, {}).get('split') != split:
                sys.exit(f'{meta_path}: item {oid} is not registered in pool {split}')
        w, h = meta['width'], meta['height']
        lines = []
        for b in meta['boxes']:
            x0, y0, x1, y1 = b['xyxy']
            cls = CLASSES.index(b['class_name'])
            lines.append(f'{cls} {(x0 + x1) / 2 / w:.10f} {(y0 + y1) / 2 / h:.10f} {(x1 - x0) / w:.10f} {(y1 - y0) / h:.10f}')
            boxes[split][b['class_name']] += 1
        stem = f'{meta["session_id"]}_{meta_path.stem}'
        shutil.copy2(meta_path.with_suffix('.jpg'), root / 'images' / split / f'{stem}.jpg')
        (root / 'labels' / split / f'{stem}.txt').write_text('\n'.join(lines) + ('\n' if lines else ''))
        images[split] += 1
        manifest.append({'image': f'{split}/{stem}.jpg', 'object_ids': meta['object_ids'], 'source': 'c920e'})
    taco = 0
    if args.taco_train:
        taco_yaml = yaml.safe_load((args.taco_train / 'dataset.yaml').read_text())
        names = taco_yaml['names']
        names = [names[k] for k in sorted(names)] if isinstance(names, dict) else names
        if names != CLASSES:
            sys.exit(f'TACO class order {names} differs from {CLASSES}')
        for image in sorted((args.taco_train / 'images' / 'train').glob('*.jpg')):
            label = args.taco_train / 'labels' / 'train' / f'{image.stem}.txt'
            shutil.copy2(image, root / 'images' / 'train' / f'taco_{image.name}')
            shutil.copy2(label, root / 'labels' / 'train' / f'taco_{image.stem}.txt')
            taco += 1
    (root / 'dataset.yaml').write_text(yaml.safe_dump({
        'path': '.', 'train': 'images/train', 'val': 'images/val', 'test': 'images/test',
        'names': dict(enumerate(CLASSES))}, sort_keys=False))
    (root / 'manifest.json').write_text(json.dumps({'c920e_images': dict(images), 'taco_train_images': taco,
                                                    'boxes': boxes, 'items': manifest}, indent=2))
    for s in SPLITS:
        print(f'{s:5s}: {images[s]:4d} C920e images  {dict(boxes[s])}')
    print(f'TACO train images added: {taco}. Unreviewed captures skipped: {skipped}.')
    print(f'Next: python scripts/train.py --data {args.output / "dataset.yaml"} --check-only')


if __name__ == '__main__':
    main()
