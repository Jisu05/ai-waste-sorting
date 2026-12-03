"""Draw one bounding box per physical item for images saved by capture_dataset.py.

The capture metadata already lists which registered items are on the tray, so the
class of each box comes from the item ID; the reviewer only draws boxes.

Mouse drag : box for the highlighted item (then the next item is highlighted)
1-9        : highlight item n          Z : remove last box
ENTER / N  : mark reviewed, next image (needs one box per item)
F          : force-save with fewer boxes (item fully out of view)
A          : previous image            S : skip            Q : quit
"""
import argparse
import json
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent))
from c920e_common import CAPTURES, imread  # noqa: E402

COLORS = [(0, 200, 255), (0, 255, 0), (255, 120, 0), (255, 0, 255), (0, 0, 255)]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--all', action='store_true', help='Also show already reviewed images')
    parser.add_argument('--session', help='Only this capture session')
    args = parser.parse_args()
    base = CAPTURES / args.session if args.session else CAPTURES
    metas = sorted(base.rglob('*.json'))
    if not args.all:
        metas = [m for m in metas if not json.loads(m.read_text(encoding='utf-8'))['reviewed']]
    if not metas:
        print('Nothing to label.')
        return
    print(f'{len(metas)} images to review.')
    state = {'drag': None, 'cur': None}

    def on_mouse(event, x, y, _flags, _param):
        if event == cv2.EVENT_LBUTTONDOWN:
            state['drag'] = (x, y)
            state['cur'] = (x, y)
        elif event == cv2.EVENT_MOUSEMOVE and state['drag']:
            state['cur'] = (x, y)
        elif event == cv2.EVENT_LBUTTONUP and state['drag']:
            state['done'] = (state['drag'], (x, y))
            state['drag'] = None

    cv2.namedWindow('label', cv2.WINDOW_NORMAL)
    cv2.setMouseCallback('label', on_mouse)
    i = 0
    while 0 <= i < len(metas):
        meta_path = metas[i]
        meta = json.loads(meta_path.read_text(encoding='utf-8'))
        image = imread(meta_path.with_suffix('.jpg'))
        h, w = image.shape[:2]
        ids = meta['object_ids']
        boxes = [dict(b) for b in meta.get('boxes', [])]
        active = len(boxes) if len(boxes) < len(ids) else 0
        step = None
        while step is None:
            done = state.pop('done', None)
            if done and ids:
                (x0, y0), (x1, y1) = done
                x0, x1 = sorted((max(0, min(w - 1, x0)), max(0, min(w - 1, x1))))
                y0, y1 = sorted((max(0, min(h - 1, y0)), max(0, min(h - 1, y1))))
                if x1 - x0 >= 4 and y1 - y0 >= 4:
                    oid = ids[active]
                    boxes = [b for b in boxes if b['object_id'] != oid]
                    boxes.append({'object_id': oid, 'class_name': meta['classes'][active],
                                  'xyxy': [x0, y0, x1, y1]})
                    active = (active + 1) % len(ids)
            view = image.copy()
            for b in boxes:
                k = ids.index(b['object_id'])
                x0, y0, x1, y1 = b['xyxy']
                cv2.rectangle(view, (x0, y0), (x1, y1), COLORS[k % len(COLORS)], 2)
                cv2.putText(view, b['object_id'], (x0, max(20, y0 - 6)), cv2.FONT_HERSHEY_SIMPLEX,
                            0.6, COLORS[k % len(COLORS)], 2)
            if state['drag']:
                cv2.rectangle(view, state['drag'], state['cur'], (255, 255, 255), 1)
            lines = [f'{i + 1}/{len(metas)} [{meta["split"]}] {meta_path.parent.name}/{meta_path.stem}']
            if not ids:
                lines.append('EMPTY TRAY - press ENTER if nothing is visible, otherwise re-capture')
            for k, oid in enumerate(ids):
                mark = '>' if k == active else ' '
                has = 'ok' if any(b['object_id'] == oid for b in boxes) else '--'
                lines.append(f'{mark}{k + 1} {oid} [{has}]')
            for n, line in enumerate(lines):
                cv2.putText(view, line, (10, 25 + 24 * n), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 4)
                cv2.putText(view, line, (10, 25 + 24 * n), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
            cv2.imshow('label', view)
            key = cv2.waitKey(20) & 255
            if ord('1') <= key <= ord('9') and key - ord('1') < len(ids):
                active = key - ord('1')
            elif key == ord('z') and boxes:
                active = ids.index(boxes.pop()['object_id'])
            elif key in (13, ord('n'), ord('f')):
                if len(boxes) < len(ids) and key != ord('f'):
                    print('Missing boxes; draw them or press F if an item is truly not visible.')
                    continue
                meta['boxes'] = boxes
                meta['reviewed'] = True
                meta_path.write_text(json.dumps(meta, indent=2), encoding='utf-8')
                step = 1
            elif key == ord('a'):
                step = -1
            elif key == ord('s'):
                step = 1
            elif key == ord('q') or cv2.getWindowProperty('label', cv2.WND_PROP_VISIBLE) < 1:
                step = 0
        if step == 0:
            break
        i = max(0, i + step) if step < 0 else i + step
    cv2.destroyAllWindows()
    remaining = sum(not json.loads(m.read_text(encoding='utf-8'))['reviewed'] for m in CAPTURES.rglob('*.json'))
    print(f'Unreviewed images left: {remaining}')


if __name__ == '__main__':
    main()
