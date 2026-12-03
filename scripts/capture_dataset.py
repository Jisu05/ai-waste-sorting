"""Collect C920e tray images for round-2 training.

Workflow:
  1. register   - give every physical item an ID; its train/val/test pool is fixed once.
  2. capture    - type the IDs on the tray, then press SPACE for each view.
  3. scripts/label_tool.py draws the boxes; scripts/build_c920e_dataset.py assembles YOLO data.

An item never changes pool, and a scene may only combine items from one pool, so the
validation/test images contain physical objects the model never saw during training.
"""
import argparse
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from c920e_common import CAPTURES, CLASSES, SPLITS, imwrite, load_registry, open_camera, save_registry  # noqa: E402

TARGET = {'train': 0.6, 'val': 0.2, 'test': 0.2}


def choose_split(rows, class_name):
    """Assign the pool whose share for this class is furthest below its 60/20/20 target."""
    counts = Counter(r['split'] for r in rows.values() if r['class_name'] == class_name)
    total = sum(counts.values()) + 1
    deficits = {s: TARGET[s] * total - counts[s] for s in SPLITS}
    best = max(deficits.values())
    return random.choice([s for s in SPLITS if deficits[s] == best])


def register(args):
    if args.class_name not in CLASSES:
        sys.exit(f'Unknown class {args.class_name!r}. Choose from: {", ".join(CLASSES)}')
    rows = load_registry()
    existing = [r['object_id'] for r in rows.values() if r['class_name'] == args.class_name]
    start = max((int(i.rsplit('_', 1)[1]) for i in existing), default=0) + 1
    for n in range(start, start + args.count):
        object_id = f'{args.class_name}_{n:03d}'
        rows[object_id] = {'object_id': object_id, 'class_name': args.class_name,
                           'split': choose_split(rows, args.class_name),
                           'description': args.description or ''}
        print(f'{object_id:28s} -> {rows[object_id]["split"]}')
    save_registry(rows)
    print('Write each ID on a sticky note attached to the physical item.')


def status(_args):
    rows = load_registry()
    table = {c: Counter() for c in CLASSES}
    for r in rows.values():
        table[r['class_name']][r['split']] += 1
    shots = Counter()
    for meta in CAPTURES.rglob('*.json'):
        data = json.loads(meta.read_text(encoding='utf-8'))
        for object_id in data['object_ids']:
            shots[rows.get(object_id, {}).get('class_name', '?')] += 1
        if not data['object_ids']:
            shots['(empty)'] += 1
    print(f'{"class":20s} {"train":>6s} {"val":>6s} {"test":>6s} {"views":>7s}')
    for c in CLASSES:
        print(f'{c:20s} {table[c]["train"]:6d} {table[c]["val"]:6d} {table[c]["test"]:6d} {shots[c]:7d}')
    print(f'{"(empty scenes)":20s} {"":20s} {shots["(empty)"]:7d}')


def ask_scene(rows):
    """Return (object_ids, split) or None to quit. Blank input = empty-tray scene."""
    while True:
        text = input('\nItem IDs on the tray (comma separated, blank = empty tray, q = quit): ').strip()
        if text.lower() == 'q':
            return None
        ids = [t.strip() for t in text.split(',') if t.strip()]
        unknown = [i for i in ids if i not in rows]
        if unknown:
            print('Not registered:', ', '.join(unknown))
            continue
        if len(set(ids)) != len(ids):
            print('Each ID only once.')
            continue
        splits = {rows[i]['split'] for i in ids}
        if len(splits) > 1:
            print('Mixed pools', {i: rows[i]['split'] for i in ids}, '- only combine items from one pool.')
            continue
        if not ids:
            split = input('Empty tray goes to which pool? [train/val/test]: ').strip()
            if split not in SPLITS:
                continue
            return ids, split
        return ids, splits.pop()


def capture(args):
    import cv2
    rows = load_registry()
    if not rows:
        sys.exit('Register items first: python scripts/capture_dataset.py register <class> <count>')
    session = args.session or time.strftime('%Y%m%d_%H%M%S')
    folder = CAPTURES / session
    cap = open_camera(args.camera)
    if not cap.isOpened():
        sys.exit(f'Camera {args.camera} did not open; try --camera 1 and close other camera apps.')
    if args.fixed_focus is not None:
        cap.set(cv2.CAP_PROP_AUTOFOCUS, 0)
        cap.set(cv2.CAP_PROP_FOCUS, args.fixed_focus)
    print(f'Session {session}. Frames are {int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))}x'
          f'{int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))}.')
    saved = 0
    try:
        while True:
            scene = ask_scene(rows)
            if scene is None:
                break
            ids, split = scene
            label = ', '.join(ids) or 'EMPTY TRAY'
            print(f'[{split}] {label}: SPACE = save view, N = next scene, Q = quit. '
                  'Move/rotate the items between views.')
            count = 0
            while True:
                ok, frame = cap.read()
                if not ok:
                    print('Camera frame failed.')
                    break
                view = frame.copy()
                cv2.putText(view, f'[{split}] {label}  views:{count}', (10, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
                cv2.putText(view, 'SPACE save  N next scene  Q quit', (10, view.shape[0] - 15),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
                cv2.imshow('C920e capture', view)
                key = cv2.waitKey(1) & 255
                if key == ord(' '):
                    folder.mkdir(parents=True, exist_ok=True)
                    name = str(time.time_ns())
                    imwrite(folder / f'{name}.jpg', frame)
                    (folder / f'{name}.json').write_text(json.dumps({
                        'session_id': session, 'split': split, 'object_ids': ids,
                        'classes': [rows[i]['class_name'] for i in ids],
                        'camera': 'Logitech C920e', 'width': frame.shape[1], 'height': frame.shape[0],
                        'reviewed': False, 'boxes': []}, indent=2), encoding='utf-8')
                    count += 1
                    saved += 1
                elif key in (ord('n'), ord('q')):
                    break
            cv2.destroyWindow('C920e capture')
            if key == ord('q'):
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()
    print(f'Saved {saved} images to {folder}. Next: python scripts/label_tool.py')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('register', help='Register physical items and fix their pool')
    p.add_argument('class_name', help=' | '.join(CLASSES))
    p.add_argument('count', type=int)
    p.add_argument('--description', help='e.g. "500ml clear PET, label removed"')
    p.set_defaults(func=register)
    p = sub.add_parser('capture', help='Open the camera and save tray images')
    p.add_argument('--camera', type=int, default=0)
    p.add_argument('--session', help='Session name (default: timestamp)')
    p.add_argument('--fixed-focus', type=int, help='Disable autofocus and set focus (C920e: 0-250, step 5)')
    p.set_defaults(func=capture)
    p = sub.add_parser('status', help='Show registered items and captured views per class')
    p.set_defaults(func=status)
    args = parser.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()
