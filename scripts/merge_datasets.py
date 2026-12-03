"""Merge YOLO datasets that share the same class list into one train/val/test layout.

Example: real TACO small portions + synthetic black-tray images
  python scripts/merge_datasets.py --output datasets/round2_public \
      taco=datasets/taco_small_portions synth=datasets/taco_black_tray
Files are hard-linked when possible (no extra disk space) and prefixed with the source name.
"""
import argparse
import json
import os
import shutil
from collections import Counter
from pathlib import Path

import yaml


def names_of(root):
    names = yaml.safe_load((root / 'dataset.yaml').read_text())['names']
    return [names[k] for k in sorted(names)] if isinstance(names, dict) else list(names)


def link(src, dst):
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--splits', default='train,val,test', help='Splits to take from every source')
    parser.add_argument('sources', nargs='+', help='name=path pairs')
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Output already exists; choose a new directory')
    sources = [s.split('=', 1) for s in args.sources]
    names = names_of(Path(sources[0][1]))
    for name, path in sources:
        if names_of(Path(path)) != names:
            parser.error(f'{name}: class list differs from {sources[0][0]}')
    root = args.output.resolve()
    counts = {}
    for split in ('train', 'val', 'test'):
        (root / 'images' / split).mkdir(parents=True)
        (root / 'labels' / split).mkdir(parents=True)
        if split not in args.splits.split(','):
            continue
        for name, path in sources:
            n = 0
            for image in sorted((Path(path) / 'images' / split).glob('*')):
                if image.suffix.lower() not in ('.jpg', '.jpeg', '.png'):
                    continue
                label = Path(path) / 'labels' / split / f'{image.stem}.txt'
                link(image, root / 'images' / split / f'{name}_{image.name}')
                link(label, root / 'labels' / split / f'{name}_{image.stem}.txt')
                n += 1
            counts.setdefault(split, Counter())[name] = n
    (root / 'dataset.yaml').write_text(yaml.safe_dump({'path': '.', 'train': 'images/train', 'val': 'images/val',
                                                       'test': 'images/test', 'names': dict(enumerate(names))},
                                                      sort_keys=False))
    (root / 'sources.json').write_text(json.dumps({'sources': dict(sources), 'images': counts}, indent=2))
    print(json.dumps(counts, indent=2))


if __name__ == '__main__':
    main()
