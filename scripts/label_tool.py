"""Minimal box labeling tool for captures (YOLO format).

Optionally pre-fills boxes from a detector as SUGGESTIONS; every box must be
checked by a person before the label file is written. Labels are written only
when you press SPACE/ENTER (accept) for an image.

Controls (image window):
  drag with left mouse   draw a new box with the current class
  right click on a box   delete that box
  0-9 / Tab              choose current class (shown top-left); click a box
                         with the middle button to set it to the current class
  SPACE or ENTER         save label file for this image and go to the next
  n                      skip this image without saving
  b                      go back one image
  e                      mark image as reviewed EMPTY (writes an empty label)
  q / Esc                quit
"""
import argparse
from pathlib import Path

import cv2
import yaml


def load_yolo(path, w, h):
    boxes = []
    if path.is_file():
        for line in path.read_text().splitlines():
            if line.strip():
                c, x, y, bw, bh = map(float, line.split())
                boxes.append([int(c), (x - bw / 2) * w, (y - bh / 2) * h, (x + bw / 2) * w, (y + bh / 2) * h])
    return boxes


def save_yolo(path, boxes, w, h):
    lines = []
    for c, x1, y1, x2, y2 in boxes:
        x1, x2 = sorted((max(0, min(w, x1)), max(0, min(w, x2))))
        y1, y2 = sorted((max(0, min(h, y1)), max(0, min(h, y2))))
        if x2 - x1 < 2 or y2 - y1 < 2:
            continue
        lines.append(f'{c} {(x1 + x2) / 2 / w:.6f} {(y1 + y2) / 2 / h:.6f} {(x2 - x1) / w:.6f} {(y2 - y1) / h:.6f}')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join(line + '\n' for line in lines))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('images', type=Path, help='Folder with .jpg/.png images (e.g. captures/<session>)')
    parser.add_argument('--labels', type=Path, help='Output label folder (default: <images>/labels)')
    parser.add_argument('--names', type=Path, required=True, help='dataset.yaml (or any YAML with names:)')
    parser.add_argument('--weights', type=Path, help='Optional detector for box suggestions')
    parser.add_argument('--conf', type=float, default=0.25)
    args = parser.parse_args()
    names = yaml.safe_load(args.names.read_text(encoding='utf-8'))['names']
    names = [names[i] for i in sorted(names)] if isinstance(names, dict) else list(names)
    labels_dir = args.labels or args.images / 'labels'
    images = sorted(p for p in args.images.iterdir() if p.suffix.lower() in ('.jpg', '.jpeg', '.png'))
    if not images:
        parser.error('No images found')
    model = None
    if args.weights:
        from ultralytics import YOLO
        model = YOLO(str(args.weights))
        if list(model.names.values()) != names:
            print('WARNING: model classes differ from --names; suggestions use model class ids.')

    state = {'boxes': [], 'drag': None, 'current': 0}

    def on_mouse(event, x, y, flags, _):
        if event == cv2.EVENT_LBUTTONDOWN:
            state['drag'] = (x, y, x, y)
        elif event == cv2.EVENT_MOUSEMOVE and state['drag']:
            state['drag'] = state['drag'][:2] + (x, y)
        elif event == cv2.EVENT_LBUTTONUP and state['drag']:
            x1, y1 = state['drag'][:2]
            state['boxes'].append([state['current'], x1 / scale, y1 / scale, x / scale, y / scale])
            state['drag'] = None
        elif event in (cv2.EVENT_RBUTTONDOWN, cv2.EVENT_MBUTTONDOWN):
            hits = [i for i, (_, a, b, c, d) in enumerate(state['boxes'])
                    if min(a, c) <= x / scale <= max(a, c) and min(b, d) <= y / scale <= max(b, d)]
            if hits:
                i = hits[-1]
                if event == cv2.EVENT_RBUTTONDOWN:
                    state['boxes'].pop(i)
                else:
                    state['boxes'][i][0] = state['current']

    window = 'label_tool'
    cv2.namedWindow(window, cv2.WINDOW_AUTOSIZE)
    cv2.setMouseCallback(window, on_mouse)
    index = 0
    while 0 <= index < len(images):
        path = images[index]
        image = cv2.imread(str(path))
        h, w = image.shape[:2]
        scale = min(1.0, 1200 / max(w, h))
        label_path = labels_dir / (path.stem + '.txt')
        state['boxes'] = load_yolo(label_path, w, h)
        suggested = False
        if not label_path.is_file() and model is not None:
            result = model.predict(image, conf=args.conf, verbose=False)[0]
            state['boxes'] = [[int(b.cls.item()), *b.xyxy[0].tolist()] for b in result.boxes]
            suggested = True
        while True:
            view = cv2.resize(image, (int(w * scale), int(h * scale)))
            for c, x1, y1, x2, y2 in state['boxes']:
                color = (0, 200, 255) if suggested else (0, 220, 0)
                cv2.rectangle(view, (int(x1 * scale), int(y1 * scale)), (int(x2 * scale), int(y2 * scale)), color, 2)
                cv2.putText(view, names[c] if c < len(names) else str(c), (int(x1 * scale) + 3, int(y1 * scale) + 16),
                            cv2.FONT_HERSHEY_SIMPLEX, .55, color, 2)
            if state['drag']:
                a, b, c, d = state['drag']
                cv2.rectangle(view, (a, b), (c, d), (255, 255, 0), 1)
            status = (f'[{index + 1}/{len(images)}] {path.name} | class {state["current"]}: {names[state["current"]]}'
                      f' | {"SUGGESTED - check every box" if suggested else ("saved" if label_path.is_file() else "new")}')
            cv2.rectangle(view, (0, 0), (view.shape[1], 26), (20, 20, 20), -1)
            cv2.putText(view, status, (6, 18), cv2.FONT_HERSHEY_SIMPLEX, .5, (255, 255, 255), 1)
            cv2.imshow(window, view)
            key = cv2.waitKey(20) & 0xFF
            if key in (ord('q'), 27):
                cv2.destroyAllWindows()
                return
            if ord('0') <= key <= ord('9') and key - ord('0') < len(names):
                state['current'] = key - ord('0')
            elif key == 9:
                state['current'] = (state['current'] + 1) % len(names)
            elif key in (32, 13):
                save_yolo(label_path, state['boxes'], w, h)
                print('saved', label_path, len(state['boxes']), 'boxes')
                index += 1
                break
            elif key == ord('e'):
                save_yolo(label_path, [], w, h)
                print('saved EMPTY', label_path)
                index += 1
                break
            elif key == ord('n'):
                index += 1
                break
            elif key == ord('b'):
                index = max(0, index - 1)
                break
    cv2.destroyAllWindows()
    print('Done.')


if __name__ == '__main__':
    main()
