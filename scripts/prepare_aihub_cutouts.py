"""Cut polygon-annotated objects out of AI Hub "재활용품 분류 및 선별 데이터" (dataset 232).

Each AI Hub archive annotates ONLY its own material (e.g. the PET archive marks PET bottles
but not the cans lying next to them), so full frames cannot be used as multi-class detector
training images: unlabelled objects would be learned as background. Instead every
POLYGON-annotated object is cut out (RGBA PNG) for synth_black_tray.py --extra-cutouts.

Images and labels are read straight from the zips (no extraction). Frames come from videos,
so all frames of one recording session (material code + date + P/T ids) go to the same split.

  python scripts/prepare_aihub_cutouts.py --source C:/data/aihub_recycle --output datasets/aihub_cutouts
"""
import argparse
import hashlib
import json
import re
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np

MAPPING = {'금속캔': 'metal_can', '종이': 'paper', '페트병': 'plastic_bottle', '플라스틱': 'plastic_container',
           '비닐': 'film_wrapper', '유리병': 'glass_bottle', '스티로폼': 'plastic_container',  # team: foam -> recycling bin
           '건전지': 'needs_review', '형광등': 'needs_review'}
# SHAPE refines CLASS where our classes are finer than AI Hub's materials, matching the TACO
# grouping (Other/Meal carton -> cardboard, Paper cup -> paper_cup, Drink carton -> needs_review).
# Checked visually: 종이/박스형 = folded paper boxes, 종이/종이컵형 = paper cups and cup-noodle
# cups. PS/음료용기형 are yoghurt-drink bottles, not cups, so they stay plastic_container.
SHAPE_MAPPING = {('종이', '박스형'): 'cardboard', ('종이', '종이컵형'): 'paper_cup',
                 ('종이', '종이팩형'): 'needs_review'}


def load_json(raw):
    for encoding in ('utf-8-sig', 'cp949'):  # AI Hub mixes encodings between files
        try:
            return json.loads(raw.decode(encoding))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
    return None


def session_of(name, block=300):
    # 1010653@0_01001_220906_P1_T3__0163.jpg -> 01001_220906_P1_T3#0 (recording + 300-frame block).
    # Recordings per class are few and very unequal, so whole recordings cannot be balanced
    # across splits; contiguous frame blocks keep near-duplicate neighbours together instead.
    match = re.search(r'@\d+_(\d+_\d+_P\d+_T\d+)__(\d+)', name)
    if match:
        return f'{match.group(1)}#{int(match.group(2)) // block}'
    # VS_2 직접촬영 photos (100031@3_06001_220808_P1_T1.jpg) have no frame number; the same
    # items are photographed many times per shooting day, so the whole day is one session.
    match = re.search(r'@\d+_(\d+_\d+_P\d+_T\d+)', name)
    return match.group(1) if match else name


def split_of(session, val_fraction, test_fraction):
    h = int(hashlib.sha256(session.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    return 'test' if h < test_fraction else 'val' if h < test_fraction + val_fraction else 'train'


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--source', type=Path, required=True, help='Folder containing the downloaded AI Hub zips')
    parser.add_argument('--output', type=Path, default=Path('datasets/aihub_cutouts'))
    parser.add_argument('--image-prefix', default='VS_1', help='Image archives to use (label prefix derived: VS_->VL_)')
    parser.add_argument('--max-side', type=int, default=480, help='Downscale cut-outs to this longest side')
    parser.add_argument('--min-side', type=int, default=40, help='Skip objects smaller than this (px, original)')
    parser.add_argument('--every-nth-frame', type=int, default=1, help='Use every n-th frame per session (near-duplicates)')
    parser.add_argument('--val-fraction', type=float, default=0.15)
    parser.add_argument('--test-fraction', type=float, default=0.15)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Output already exists; choose a new directory')
    image_zips = sorted(args.source.rglob(f'{args.image_prefix}*.zip'))
    if not image_zips:
        parser.error(f'No {args.image_prefix}*.zip under {args.source}')
    kept, skipped, sessions = Counter(), Counter(), defaultdict(set)
    for image_zip in image_zips:
        label_name = 'VL_' + image_zip.name[3:] if image_zip.name.startswith('VS_') else 'TL_' + image_zip.name[3:]
        label_zip = next(args.source.rglob(label_name), None)
        if label_zip is None:
            print('missing labels for', image_zip.name)
            continue
        images, labels = zipfile.ZipFile(image_zip), zipfile.ZipFile(label_zip)
        image_names = {Path(n).stem: n for n in images.namelist() if n.lower().endswith(('.jpg', '.png'))}
        frame_counter = Counter()
        for label_entry in sorted(labels.namelist()):
            if not label_entry.endswith('.json'):
                continue
            stem = Path(label_entry).stem
            session = session_of(stem)
            frame_counter[session] += 1
            if (frame_counter[session] - 1) % args.every_nth_frame:
                continue
            data = load_json(labels.read(label_entry))
            if data is None or stem not in image_names:
                skipped['unreadable_or_missing_image'] += 1
                continue
            polygons = [a for a in data.get('ANNOTATION_INFO', []) if a.get('SHAPE_TYPE') == 'POLYGON']
            if not polygons:
                skipped['no_polygon'] += 1
                continue
            image = cv2.imdecode(np.frombuffer(images.read(image_names[stem]), np.uint8), cv2.IMREAD_COLOR)
            if image is None:
                skipped['bad_image'] += 1
                continue
            split = split_of(session, args.val_fraction, args.test_fraction)
            sessions[split].add(session)
            h, w = image.shape[:2]
            for k, a in enumerate(polygons):
                cls = SHAPE_MAPPING.get((a.get('CLASS'), a.get('SHAPE')), MAPPING.get(a.get('CLASS')))
                if cls is None:
                    skipped[f'unmapped:{a.get("CLASS")}'] += 1
                    continue
                pts = np.array(a.get('POINTS', []), np.float32).reshape(-1, 2)
                if len(pts) < 3:
                    skipped['degenerate_polygon'] += 1
                    continue
                mask = np.zeros((h, w), np.uint8)
                cv2.fillPoly(mask, [np.round(pts).astype(np.int32)], 255)
                x, y, bw, bh = cv2.boundingRect(mask)
                if min(bw, bh) < args.min_side:
                    skipped['too_small'] += 1
                    continue
                if x <= 1 or y <= 1 or x + bw >= w - 1 or y + bh >= h - 1:
                    skipped['cut_by_frame_edge'] += 1  # partially visible object
                    continue
                mask = cv2.erode(mask, np.ones((3, 3), np.uint8))
                crop = np.dstack([image[y:y + bh, x:x + bw], mask[y:y + bh, x:x + bw]])
                scale = min(1.0, args.max_side / max(bw, bh))
                if scale < 1:
                    crop = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                target = args.output / split / cls
                target.mkdir(parents=True, exist_ok=True)
                ok, buffer = cv2.imencode('.png', crop)
                (target / f'{stem}_{k}.png').write_bytes(buffer.tobytes())
                kept[f'{split}:{cls}'] += 1
        print(f'{image_zip.name}: {sum(frame_counter.values())} labelled frames', flush=True)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'provenance.json').write_text(json.dumps({
        'source': 'AI Hub 재활용품 분류 및 선별 데이터 (dataset 232), polygon objects only',
        'mapping': MAPPING, 'shape_mapping': {'/'.join(k): v for k, v in SHAPE_MAPPING.items()}, 'settings': {k: str(v) for k, v in vars(args).items()},
        'kept': dict(sorted(kept.items())), 'skipped': dict(skipped),
        'sessions_per_split': {s: len(v) for s, v in sessions.items()},
        'note': 'Archives annotate only their own material; full frames are not used. '
                'AI Hub terms apply: do not redistribute images or cut-outs.'}, ensure_ascii=False, indent=2),
        encoding='utf-8')
    print('kept', dict(sorted(kept.items())))
    print('skipped', dict(skipped))
    print('sessions per split', {s: len(v) for s, v in sessions.items()})


if __name__ == '__main__':
    main()
