"""Convert AI Hub "생활 폐기물 이미지" downloads into a small-portion YOLO dataset.

Reads the AI Hub download tars directly (each tar holds byte-range parts of one
zip); nothing is extracted except the selected, resized images. Uses the same
ten recognition classes as prepare_small_portions.py.

AI Hub terms forbid redistribution: keep the output local, never commit it.
Image-level folder labels are not disposal decisions; see docs/10_aihub_round2.md.
"""
import argparse
import hashlib
import io
import json
import re
import sys
import tarfile
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare_small_portions import GROUPS, overlap_fraction  # noqa: E402

NAMES = list(GROUPS)
# (CLASS, DETAILS) from each AI Hub box -> recognition class. CLASS inside the JSON
# can differ from the folder name (folder 페트병 -> CLASS 페트병류, 유리병 -> 유리병류,
# 비닐 -> 비닐류); selection.json lists every unmapped pair so mismatches are visible. Anything not listed
# stays annotated as needs_review rather than being dropped or guessed.
AIHUB_GROUPS = {
    ('캔류', '맥주캔'): 'metal_can',
    ('캔류', '음료수캔'): 'metal_can',
    ('캔류', '커피캔'): 'metal_can',
    ('페트병류', '페트병'): 'plastic_bottle',
    # Disposable drink cups are filed under 페트병 by AI Hub; material varies.
    ('페트병류', '일회용음료수잔'): 'cup',
    ('플라스틱류', '밀폐용기'): 'plastic_container',
    ('종이류', '종이봉투'): 'paper',
    ('종이류', '노트'): 'paper',
    ('종이류', '신문지'): 'paper',
    ('종이류', '책자'): 'paper',
    ('종이류', '상자류'): 'cardboard',
    ('종이류', '포장상자'): 'cardboard',
    ('종이류', '신발상자'): 'cardboard',
    ('유리병류', '음료수병'): 'glass_bottle',
    ('유리병류', '맥주병'): 'glass_bottle',
    ('유리병류', '소주병'): 'glass_bottle',
    ('유리병류', '박카스병'): 'glass_bottle',
    ('비닐류', '봉투'): 'film_wrapper',
    ('비닐류', '과자봉지'): 'film_wrapper',
    ('비닐류', '포장제'): 'film_wrapper',
    # Explicitly NOT cup/paper: beverage cartons are a separate stream and
    # ceramic cups are not disposable cups.
    ('종이류', '음료수곽'): 'needs_review',
    ('도기류', '컵'): 'needs_review',
}


class _RangeFile(io.RawIOBase):
    """Read-only seekable view over byte ranges of one file."""

    def __init__(self, path, ranges):
        self._f = open(path, 'rb')
        self._ranges = ranges
        self._size = sum(n for _, n in ranges)
        self._pos = 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self._pos

    def seek(self, offset, whence=0):
        self._pos = {0: offset, 1: self._pos + offset, 2: self._size + offset}[whence]
        return self._pos

    def readinto(self, buffer):
        got, start = 0, 0
        for offset, length in self._ranges:
            if got == len(buffer):
                break
            if self._pos < start + length:
                n = min(length - (self._pos - start), len(buffer) - got)
                self._f.seek(offset + self._pos - start)
                chunk = self._f.read(n)
                buffer[got:got + len(chunk)] = chunk
                got += len(chunk)
                self._pos += len(chunk)
            start += length
        return got

    def close(self):
        self._f.close()
        super().close()


def open_tar_zip(path):
    """AI Hub tars contain '<name>.zip.part<byte offset>' members of one zip."""
    with tarfile.open(path, encoding='utf-8', errors='surrogateescape') as archive:
        parts = []
        for member in archive.getmembers():
            match = re.search(r'\.zip\.part(\d+)$', member.name)
            if not match:
                raise ValueError(f'{path}: unexpected member {member.name!r}')
            parts.append((int(match.group(1)), member))
    parts.sort()
    expected = 0
    for offset, member in parts:
        if offset != expected:
            raise ValueError(f'{path}: missing zip part at byte {expected}')
        expected += member.size
    return zipfile.ZipFile(_RangeFile(path, [(m.offset_data, m.size) for _, m in parts]))


def member_name(info):
    # Korean Windows zips store CP949 names without the UTF-8 flag.
    if info.flag_bits & 0x800:
        return info.filename
    try:
        return info.filename.encode('cp437').decode('cp949')
    except (UnicodeEncodeError, UnicodeDecodeError):
        return info.filename


def box_xyxy(box):
    if box.get('Drawing') == 'BOX':
        return tuple(float(box[k]) for k in ('x1', 'y1', 'x2', 'y2'))
    points = [tuple(map(float, next(iter(p.values())).split(','))) for p in box.get('PolygonPoint', [])]
    if len(points) < 3:
        raise ValueError('polygon without points')
    xs, ys = zip(*points)
    return min(xs), min(ys), max(xs), max(ys)


def rank(text):
    return hashlib.sha256(('aihub42' + text).encode()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--labels-tar', type=Path, required=True, help='AI Hub 라벨링데이터 tar for the same split')
    parser.add_argument('--images-tar', type=Path, action='append', required=True, help='AI Hub 원천데이터 tar (repeatable)')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--train-objects', type=int, default=150, help='Max physical objects per subclass in train')
    parser.add_argument('--train-views', type=int, default=2, help='Views per object in train (val/test use 1)')
    parser.add_argument('--eval-objects', type=int, default=60, help='Max objects per subclass in val and in test')
    parser.add_argument('--max-items', type=int, default=3)
    parser.add_argument('--max-overlap', type=float, default=.15)
    parser.add_argument('--max-side', type=int, default=640, help='Resize longest side; boxes are normalized')
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Output already exists; choose a new directory to avoid stale data')
    from PIL import Image
    import yaml

    labels_zip = open_tar_zip(args.labels_tar)
    label_index = {}
    for info in labels_zip.infolist():
        name = member_name(info)
        if name.lower().endswith('.json'):
            label_index[Path(name).stem] = info
    print(f'Indexed {len(label_index)} label files', flush=True)

    # Group candidate images by physical object (AI Hub folder = one object, ~5 views).
    candidates = defaultdict(list)
    for tar_path in args.images_tar:
        images_zip = open_tar_zip(tar_path)
        for info in images_zip.infolist():
            name = member_name(info)
            if not name.lower().endswith('.jpg'):
                continue
            stem = Path(name).stem
            obj = Path(name).parent.name
            candidates[obj].append((stem, images_zip, info, tar_path.name))
    print(f'Found {sum(map(len, candidates.values()))} images of {len(candidates)} objects', flush=True)

    root = args.output.resolve()
    for split in ('train', 'val', 'test'):
        for kind in ('images', 'labels'):
            (root / kind / split).mkdir(parents=True, exist_ok=True)
    taken = Counter()
    unmapped = Counter()
    manifest, rejected = [], Counter()
    boxes = {s: Counter() for s in ('train', 'val', 'test')}
    for obj in sorted(candidates, key=rank):
        r = int(rank('split' + obj)[:8], 16) % 10
        split = 'test' if r == 0 else 'val' if r == 1 else 'train'
        views = sorted(candidates[obj], key=lambda v: rank(v[0]))
        if split != 'train':
            views = views[:1]
        else:
            views = views[:args.train_views]
        for stem, images_zip, info, source_tar in views:
            if stem not in label_index:
                rejected['no_label'] += 1
                continue
            meta = json.loads(labels_zip.read(label_index[stem]).decode('utf-8'))
            raw_boxes = meta.get('Bounding', [])
            subclass = (raw_boxes[0]['CLASS'], raw_boxes[0]['DETAILS']) if raw_boxes else ('', '')
            limit = args.train_objects if split == 'train' else args.eval_objects
            if taken[(split, subclass, obj)] == 0 and len({k[2] for k in taken if k[:2] == (split, subclass)}) >= limit:
                rejected['subclass_cap'] += 1
                continue
            if not 1 <= len(raw_boxes) <= args.max_items:
                rejected['object_count'] += 1
                continue
            data = images_zip.read(info)
            with Image.open(io.BytesIO(data)) as image:
                image.load()
                width, height = image.size
                yolo = []
                try:
                    for box in raw_boxes:
                        x1, y1, x2, y2 = box_xyxy(box)
                        x1, y1 = max(0.0, x1), max(0.0, y1)
                        x2, y2 = min(float(width), x2), min(float(height), y2)
                        if x2 <= x1 or y2 <= y1:
                            raise ValueError('empty box')
                        pair = (box['CLASS'], box['DETAILS'])
                        if pair not in AIHUB_GROUPS:
                            unmapped['/'.join(pair)] += 1
                        target = NAMES.index(AIHUB_GROUPS.get(pair, 'needs_review'))
                        yolo.append((target, (x1 + x2) / 2 / width, (y1 + y2) / 2 / height,
                                     (x2 - x1) / width, (y2 - y1) / height))
                except (KeyError, ValueError):
                    rejected['invalid_box'] += 1
                    continue
                if any(overlap_fraction(a, b) > args.max_overlap for i, a in enumerate(yolo) for b in yolo[i + 1:]):
                    rejected['overlap'] += 1
                    continue
                scale = min(1.0, args.max_side / max(width, height))
                small = image.convert('RGB').resize((round(width * scale), round(height * scale)), Image.LANCZOS)
                target_path = root / 'images' / split / f'aihub_{stem}.jpg'
                small.save(target_path, quality=90)
            (root / 'labels' / split / f'aihub_{stem}.txt').write_text(
                ''.join(f'{c} {x:.10f} {y:.10f} {w:.10f} {h:.10f}\n' for c, x, y, w, h in yolo))
            taken[(split, subclass, obj)] += 1
            for c, *_ in yolo:
                boxes[split][NAMES[c]] += 1
            manifest.append(dict(image=target_path.name, split=split, object_id=obj, source_tar=source_tar,
                                 source_member=member_name(info), aihub_class=subclass[0], aihub_details=subclass[1],
                                 damage=raw_boxes[0].get('DAMAGE'), transparency=raw_boxes[0].get('TRANSPARENCY'),
                                 original_size=[width, height], boxes=yolo,
                                 sha256=hashlib.sha256(target_path.read_bytes()).hexdigest()))
    seen = {}
    for row in manifest:
        if row['sha256'] in seen and seen[row['sha256']] != row['split']:
            raise SystemExit(f'Exact duplicate image across splits: {row["image"]}')
        seen[row['sha256']] = row['split']
    objects = {s: Counter() for s in ('train', 'val', 'test')}
    for split, subclass, _ in taken:
        objects[split]['/'.join(subclass)] += 1
    summary = dict(settings=vars(args) | {k: str(v) for k, v in vars(args).items() if isinstance(v, Path)}
                   | {'images_tar': [str(p) for p in args.images_tar]},
                   images=dict(Counter(r['split'] for r in manifest)), boxes={s: dict(c) for s, c in boxes.items()},
                   objects_per_subclass={s: dict(c) for s, c in objects.items()}, rejected=dict(rejected),
                   unmapped_to_needs_review=dict(unmapped),
                   class_map={'/'.join(k): v for k, v in AIHUB_GROUPS.items()},
                   note='Split by AI Hub object folder (all views of one object stay in one split). '
                        'Folder/box labels are recognition classes, not Korean disposal decisions. '
                        'AI Hub data: local research use only, no redistribution.')
    (root / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding='utf-8')
    (root / 'selection.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    (root / 'dataset.yaml').write_text(yaml.safe_dump(dict(path=str(root), train='images/train', val='images/val',
                                                           test='images/test', names=dict(enumerate(NAMES)))))
    print(json.dumps({k: summary[k] for k in ('images', 'boxes', 'objects_per_subclass', 'rejected', 'unmapped_to_needs_review')},
                     ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
