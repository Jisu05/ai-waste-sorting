"""Shared paths and helpers for the C920e round-2 data collection tools."""
import csv
import sys
from pathlib import Path

# Same order as round 1 (scripts/prepare_small_portions.py GROUPS) so class IDs match.
CLASSES = ['plastic_bottle', 'glass_bottle', 'metal_can', 'cardboard', 'paper',
           'film_wrapper', 'paper_cup', 'plastic_container', 'cigarette', 'needs_review']
SPLITS = ('train', 'val', 'test')
ROOT = Path('datasets/c920e')
REGISTRY = ROOT / 'objects.csv'
CAPTURES = ROOT / 'captures'
FIELDS = ['object_id', 'class_name', 'split', 'description']


def load_registry():
    if not REGISTRY.is_file():
        return {}
    with REGISTRY.open(newline='', encoding='utf-8') as f:
        return {row['object_id']: row for row in csv.DictReader(f)}


def save_registry(rows):
    REGISTRY.parent.mkdir(parents=True, exist_ok=True)
    tmp = REGISTRY.with_suffix('.tmp')
    with tmp.open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        for row in sorted(rows.values(), key=lambda r: r['object_id']):
            writer.writerow({k: row.get(k, '') for k in FIELDS})
    tmp.replace(REGISTRY)


def open_camera(index, width=1280, height=720):
    import cv2
    if sys.platform == 'win32':
        backend = cv2.CAP_DSHOW  # Opens the C920e quickly and honours resolution on Windows.
    elif sys.platform == 'darwin':
        backend = cv2.CAP_AVFOUNDATION
    else:
        backend = cv2.CAP_ANY
    cap = cv2.VideoCapture(index, backend)
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    return cap


def imread(path):
    """cv2.imread that also works for non-ASCII (e.g. Korean) Windows paths."""
    import cv2
    import numpy as np
    data = np.fromfile(str(path), np.uint8)
    return cv2.imdecode(data, cv2.IMREAD_COLOR) if data.size else None


def imwrite(path, image, quality=95):
    """cv2.imwrite that also works for non-ASCII paths; raises instead of failing silently."""
    import cv2
    ok, buffer = cv2.imencode(Path(path).suffix or '.jpg', image, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise OSError(f'Could not encode {path}')
    Path(path).write_bytes(buffer.tobytes())
