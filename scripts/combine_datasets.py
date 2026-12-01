"""Combine prepared YOLO datasets that share class names, keeping every source split.

Images are hard-linked when possible (no extra disk space). Each source keeps
its own train/val/test assignment; nothing is re-split. Evaluate each source's
val split separately as well, because a combined score hides per-source gaps.
"""
import argparse
import json
import os
import shutil
from collections import Counter
from pathlib import Path

import yaml


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sources', type=Path, nargs='+', help='Dataset directories with dataset.yaml')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Output already exists; choose a new directory to avoid stale data')
    names = None
    for source in args.sources:
        config = yaml.safe_load((source / 'dataset.yaml').read_text())
        if names is None:
            names = config['names']
        elif config['names'] != names:
            parser.error(f'Class names differ in {source}')
    root = args.output.resolve()
    counts = {}
    for source in args.sources:
        prefix = source.resolve().name
        counts[prefix] = Counter()
        for split in ('train', 'val', 'test'):
            for kind in ('images', 'labels'):
                (root / kind / split).mkdir(parents=True, exist_ok=True)
            for image in sorted((source / 'images' / split).iterdir()):
                label = source / 'labels' / split / (image.stem + '.txt')
                if not label.is_file():
                    parser.error(f'Missing label for {image}')
                target = root / 'images' / split / f'{prefix}__{image.name}'
                try:
                    os.link(image, target)
                except OSError:
                    shutil.copy2(image, target)
                shutil.copy2(label, root / 'labels' / split / f'{prefix}__{label.name}')
                counts[prefix][split] += 1
    (root / 'dataset.yaml').write_text(yaml.safe_dump(dict(path=str(root), train='images/train', val='images/val',
                                                           test='images/test', names=names)))
    summary = dict(sources=[str(s.resolve()) for s in args.sources], images={k: dict(v) for k, v in counts.items()})
    (root / 'sources.json').write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
