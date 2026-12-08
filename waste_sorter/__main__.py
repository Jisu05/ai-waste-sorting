import argparse
import json
import os
import queue
import threading
import sys
import time
from pathlib import Path

from .decision import Item, Decision, Gate, Voter, assess, merge_same_bin, VALID
from .level import tray_taper


def resolve_device(name):
    """'auto' picks the first CUDA GPU, then Apple MPS, else the CPU; other values pass through."""
    if name != 'auto':
        return name
    import torch
    if torch.cuda.is_available():
        return '0'
    if torch.backends.mps.is_available():
        return 'mps'
    return 'cpu'


def main():
    parser = argparse.ArgumentParser(description='Supervised webcam sorting demo; no Arduino')
    parser.add_argument('--camera', type=int, default=0)
    parser.add_argument('--weights', type=Path, help='Existing local YOLO detection checkpoint; no automatic download')
    parser.add_argument('--config', type=Path, default=Path('config/demo.json'))
    parser.add_argument('--device', default='cpu',
                        help='cpu, mps, 0 for the first CUDA GPU, or auto (CUDA, then MPS, then CPU)')
    parser.add_argument('--status-json', action='store_true',
                        help='Emit scene state changes as JSON for the optional Arduino UI')
    parser.add_argument('--preview-file', type=Path,
                        help='Embedded mode: write the annotated view to this JPEG instead of opening a window; '
                             'keys (b, l, s, q) arrive as lines on stdin')
    args = parser.parse_args()
    args.device = resolve_device(args.device)
    cfg = json.loads(args.config.read_text())
    if not 0 <= cfg['candidate_threshold'] <= cfg['classification_threshold'] <= 1:
        parser.error('Require 0 <= candidate_threshold <= classification_threshold <= 1')
    for key in ('stable_frames', 'stable_seconds', 'max_gap_seconds', 'empty_reset_seconds', 'max_objects'):
        if cfg[key] <= 0:
            parser.error(key + ' must be positive')
    if any(v not in VALID for v in cfg['rules'].values()):
        parser.error('Rule destinations must be paper, recycling or general')
    import cv2
    import numpy as np
    model = None
    if args.weights:
        if not args.weights.is_file():
            parser.error('Weights do not exist. No automatic downloads are performed.')
        from ultralytics import YOLO
        model = YOLO(str(args.weights))
        if model.task != 'detect':
            parser.error('Use a detection checkpoint, not a whole-image classifier')
    # DirectShow opens the C920e quickly on Windows and honours MJPG 1280x720.
    backend = {'darwin': cv2.CAP_AVFOUNDATION, 'win32': cv2.CAP_DSHOW}.get(sys.platform, cv2.CAP_ANY)
    cap = cv2.VideoCapture(args.camera, backend)
    if sys.platform == 'win32':
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    if not cap.isOpened():
        raise SystemExit('Camera unavailable. Try --camera 1 or 2 and allow camera access in macOS settings.')
    print('Camera opened:', int(cap.get(3)), 'x', int(cap.get(4)), 'FPS:', cap.get(5), flush=True)
    print('B: calibrate EMPTY tray; S: save image; Q: quit. '
          + ('Arduino UI status stream active.' if args.status_json else 'Commands are demo events only.'),
          flush=True)
    gate = Gate(cfg)
    voter = Voter(cfg.get('vote_frames', 10))
    locked = False
    background = previous = None
    scene_revision = 0
    last_command = '-'
    last_status_event = None
    sequence = 0
    raised = False
    still = 0  # consecutive still frames, for automatic empty-tray calibration
    auto_calibrations = 0
    # Flap 1 level check: tray taper (top width - bottom width) vs. its value when level
    # (about 0 for a camera straight above; key L saves the current value as level).
    level_cfg = cfg.get('level_check')
    level_ref_file = Path('config/flap_level_ref.json')
    saved_ref = json.loads(level_ref_file.read_text()) if level_ref_file.is_file() else {}
    # Without a saved level (key L) there is no reference: a level guess would steer flap 1 wrongly.
    level_ref = saved_ref.get('taper_px')
    keys = queue.Queue()
    if args.preview_file:
        def read_keys():
            for line in sys.stdin:
                keys.put(line.strip()[:1].lower())
        threading.Thread(target=read_keys, daemon=True).start()
    last_preview = 0.0
    level_taper = None
    last_level_print = 0.0
    last_level_calc = 0.0
    recorder = None  # V key: record the shown camera view
    record_started, record_written, record_path = 0.0, 0, None
    outline = []
    session = time.strftime('%Y%m%d-%H%M%S')
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                gate.fault()
                raise RuntimeError('Camera read failed; disarmed. Restart and clear tray.')
            started = time.monotonic()
            h, w = frame.shape[:2]
            # Fixed tray region (fractions of the frame, config 'roi'); objects must be entirely inside it.
            rx0, ry0, rx1, ry1 = cfg.get('roi', (.15, .12, .85, .88))
            x0, y0, x1, y1 = int(w*rx0), int(h*ry0), int(w*rx1), int(h*ry1)
            crop = frame[y0:y1, x0:x1]
            gray = cv2.GaussianBlur(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY), (9,9), 0)
            motion = previous is not None and np.mean(cv2.absdiff(gray, previous)) / 255 > cfg['motion_threshold']
            previous = gray.copy()
            if motion:
                scene_revision += 1
            still = 0 if motion else still + 1
            regions = []
            if background is not None:
                mask = (cv2.absdiff(gray, background) > cfg['foreground_pixel_threshold']).astype('uint8')*255
                mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((7,7), np.uint8))
                contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                regions = [cv2.boundingRect(c) for c in contours
                           if cv2.contourArea(c) > gray.size*cfg['min_region_fraction']]
            items, boxes = [], []
            seen = 0
            if model is not None:
                merge = cfg.get('bin_merge', False)
                result = model.predict(crop, conf=0.1 if merge else cfg['candidate_threshold'],
                                       device=args.device, imgsz=640,
                                       max_det=4*(cfg['max_objects']+1), verbose=False)[0]
                seen = sum(float(c) >= cfg.get('auto_empty_max_conf', 0.2) for c in result.boxes.conf)
                raw = [(tuple(map(int, box.xyxy[0].tolist())), result.names[int(box.cls.item())],
                        float(box.conf.item())) for box in result.boxes]
                if merge:
                    # One object, several class boxes: same-bin scores combine (noisy-OR).
                    raw = merge_same_bin(raw, lambda l: cfg['rules'].get(l) if cfg['site_verified'] else None)
                raw = [d for d in raw if d[2] >= cfg['candidate_threshold']][:cfg['max_objects']+1]
                # Labels flicker between frames; vote over still frames and hold until motion.
                voted, locked = voter.update(raw, motion)
                for coords, label, score in voted:
                    destination = cfg['rules'].get(label) if cfg['site_verified'] else None
                    items.append(Item(label, score, destination, label in cfg['unsupported_labels']))
                    boxes.append(coords)
            # Automatic empty-tray recalibration (B is pressed once at start, then not needed): if the
            # model sees nothing at all for a still second while the empty reference differs (flap returned
            # slightly tilted, shadow changed), the current image becomes the new empty reference. An object
            # the model cannot see at all would also be absorbed, so the screen counts these.
            if (model is not None and background is not None and regions and seen == 0
                    and cfg.get('auto_empty_frames', 0) and still >= cfg['auto_empty_frames']):
                background = gray.copy()
                regions = []
                auto_calibrations += 1
            # Edges only: an item in the middle does not matter, one over an edge is rejected by the fit.
            # Measured 4x a second (it costs ~15 ms; the result is sent every 0.5 s).
            if not (level_cfg and still >= level_cfg.get('settle_frames', 10)):
                level_taper, outline = None, []
            elif time.monotonic() - last_level_calc >= 0.25:
                last_level_calc = time.monotonic()
                outline = []
                level_taper = tray_taper(frame, level_cfg, outline)
            if (args.status_json and level_taper is not None and level_ref is not None
                    and time.monotonic() - last_level_print >= 0.5):
                last_level_print = time.monotonic()
                print(json.dumps({'type': 'level', 'dy_px': round(level_taper - level_ref, 2),
                                  'observed_at': last_level_print}), flush=True)
            # Conservative one foreground region per detection. This is a heuristic,
            # not proof that hidden or transparent objects are absent.
            complete = background is not None and not motion and len(regions) <= cfg['max_objects']
            matches = []
            for rx, ry, rw, rh in regions:
                hits = [i for i,(a,b,c,d) in enumerate(boxes)
                        if a <= rx+rw/2 <= c and b <= ry+rh/2 <= d]
                matches.append(hits)
            if model is not None:
                complete &= (len(regions) == len(boxes) and
                             all(len(m) == 1 for m in matches) and
                             len({m[0] for m in matches if m}) == len(boxes))
            for i,(a,b,c,d) in enumerate(boxes):
                if min(a,b) < 5 or c >= crop.shape[1]-5 or d >= crop.shape[0]-5:
                    complete = False
                if items[i].label in cfg['non_waste_labels']:
                    complete = False
                for aa,bb,cc,dd in boxes[i+1:]:
                    if min(c,cc)>max(a,aa) and min(d,dd)>max(b,bb):
                        complete = False
            # Device mode (config trust_detector): one detected object on a still, calibrated tray is
            # enough. Transparent bottles and shadows split the background-difference regions, which
            # otherwise blocked every decision; the region count is then reported as the box count.
            region_count = len(regions)
            if model is not None and cfg.get('trust_detector') and background is not None and not motion and boxes:
                complete = len(boxes) == 1 and items[0].label not in cfg['non_waste_labels']
                region_count = len(boxes)
            # Camera-only mode: localized separated foreground is explicitly unknown.
            if model is None:
                boxes = [(x,y,x+ww,y+hh) for x,y,ww,hh in regions]
                items = [Item('Unknown object (no model)', 0.0) for _ in boxes]
                complete = False  # Preview/collection only; cannot establish individual objects.
            empty = background is not None and not regions and not boxes and not motion
            if empty:
                complete = True
            decision = assess(items, complete, empty, cfg['classification_threshold'])
            signature = (scene_revision, tuple(sorted((i.label if i.confidence >= cfg['classification_threshold'] else 'uncertain',
                         i.destination, tuple(v//24 for v in box)) for i,box in zip(items,boxes))))
            if time.monotonic()-started > cfg['max_gap_seconds']:
                decision = Decision('WARNING_DETECTION', reason='Inference too slow; stale observation')
            shown, command = gate.update(decision, signature, time.monotonic())
            status_event = (shown.status, shown.category, len(items), region_count,
                            complete, empty, background is not None, scene_revision)
            if args.status_json and status_event != last_status_event:
                print(json.dumps({'type': 'scene', 'status': shown.status,
                                  'category': shown.category, 'detected_count': len(items),
                                  'foreground_count': region_count, 'complete': bool(complete),
                                  'empty': bool(empty), 'calibrated': background is not None,
                                  'scene_revision': scene_revision}),
                      flush=True)
                last_status_event = status_event
            if command:
                sequence += 1
                last_command = command
                print(json.dumps({'event_id': f'{session}-{sequence}', 'status': shown.status,
                                  'command': command, 'reason': shown.reason, 'demo_only': True,
                                  'detected_count': len(items), 'foreground_count': region_count,
                                  'complete': bool(complete), 'empty': bool(empty),
                                  'scene_revision': scene_revision,
                                  'observed_at': time.monotonic()}), flush=True)
            view = frame.copy()
            cv2.rectangle(view,(x0,y0),(x1,y1),(255,200,0),2)
            # Reference lines over the white level-check tapes (frame fractions); tape off the line = camera moved.
            for mx0,my0,mx1,my1 in cfg.get('level_marks', []):
                cv2.line(view,(int(w*mx0),int(h*my0)),(int(w*mx1),int(h*my1)),(255,0,255),1)
            for index,(item,(a,b,c,d)) in enumerate(zip(items,boxes),1):
                unsure = item.destination is None or item.confidence < cfg['classification_threshold']
                color = (0,190,255) if unsure else (0,210,0)
                cv2.rectangle(view,(a+x0,b+y0),(c+x0,d+y0),color,2)
                disposition = ('UNSUPPORTED' if item.unsupported else
                               'UNSURE -> general (fallback)' if unsure else item.destination)
                if cfg.get('display_bins_only', False):
                    # Team view: only the bin matters; the 10-class label stays in logs/captures.
                    labels = [f'{index}: {(item.destination or "general").upper()} {item.confidence:.0%}',
                              'UNSURE -> GENERAL' if unsure else 'OK']
                else:
                    labels = [f'{index}: {item.label} | confidence {item.confidence:.0%}', disposition]
                label_width = max(cv2.getTextSize(t,cv2.FONT_HERSHEY_SIMPLEX,.55,1)[0][0] for t in labels)+16
                left = max(0,min(a+x0,w-label_width))
                top = max(65,b+y0-54)
                cv2.rectangle(view,(left,top),(left+label_width,top+50),(20,20,20),-1)
                for row,text in enumerate(labels):
                    cv2.putText(view,text,(left+8,top+19+row*23),cv2.FONT_HERSHEY_SIMPLEX,.55,color,1,cv2.LINE_AA)
            cv2.rectangle(view,(0,0),(w,59),(20,20,20),-1)
            cv2.putText(view,('LOCKED' if locked else 'VOTING')+f' | {shown.status} | sorting category: {shown.category or "-"}',
                        (12,24),cv2.FONT_HERSHEY_SIMPLEX,.65,(255,255,255),1,cv2.LINE_AA)
            # Flap 1 outline found by the level check (green): compare with the pink tape lines.
            for side in (1, 2):
                pts = np.array([(p[side], p[0]) for p in outline], np.int32)
                if len(pts) >= 2:
                    cv2.line(view, tuple(map(int, pts[0])), tuple(map(int, pts[-1])), (0, 255, 0), 2)
            if level_cfg and level_ref is None:
                cv2.putText(view, 'Flap1 level: no reference - set flap 1 level by hand, empty tray, press L',
                            (12, 85), cv2.FONT_HERSHEY_SIMPLEX, .55, (255, 0, 255), 1, cv2.LINE_AA)
            if level_cfg and level_ref is not None:
                text = ('Flap1 level: measuring needs an empty, still tray' if level_taper is None else
                        f'Flap1 level: taper {level_taper - level_ref:+.1f}px (0 = level; L: save as level)')
                cv2.putText(view, text, (12, 85), cv2.FONT_HERSHEY_SIMPLEX, .55, (255, 0, 255), 1, cv2.LINE_AA)
            hint = shown.reason if background is not None else 'Recognition live. Clear tray and press B to enable sorting decisions.'
            cv2.putText(view,hint[:125],(12,47),cv2.FONT_HERSHEY_SIMPLEX,.45,(0,190,255),1,cv2.LINE_AA)
            panel = np.zeros((165,w,3),np.uint8)
            lines = [f'DEMO | {shown.status} | category: {shown.category or "-"} | last event: {last_command}',
                     shown.reason[:130],
                     'Uncertain classification defaults to GENERAL.' if shown.status=='UNSURE' else
                     'Optional Arduino UI bridge; foreground count is heuristic.' if args.status_json else
                     'No hardware connected. Foreground completeness is heuristic.',
                     f'Auto empty-tray calibrations: {auto_calibrations} | B: EMPTY tray calibration | S: save | Q: quit | '+('YOLO loaded' if model else 'CAMERA ONLY - no recognition model')]
            if background is None:
                lines[1] = 'Clear the marked tray, remove hands, then press B.'
            for n,line in enumerate(lines):
                cv2.putText(panel,line,(10,28+n*35),cv2.FONT_HERSHEY_SIMPLEX,.55,(240,240,240),1)
            shown_frame = np.vstack([view, panel])
            if recorder is not None:
                # Constant 15 fps in real time: repeat frames when the loop runs slower.
                due = int((time.monotonic() - record_started) * 15) + 1
                while record_written < due:
                    recorder.write(shown_frame)
                    record_written += 1
                cv2.circle(shown_frame, (w - 30, 30), 10, (0, 0, 255), -1)  # REC dot on screen only
                cv2.putText(shown_frame, 'REC', (w - 80, 37), cv2.FONT_HERSHEY_SIMPLEX, .6, (0, 0, 255), 2)
            if args.preview_file:
                key = 255
                try:
                    key = ord(keys.get_nowait() or ' ')
                except queue.Empty:
                    pass
                if time.monotonic() - last_preview >= 0.05:
                    last_preview = time.monotonic()
                    tmp = args.preview_file.with_suffix('.tmp.jpg')
                    cv2.imwrite(str(tmp), shown_frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
                    try:
                        os.replace(tmp, args.preview_file)
                    except PermissionError:
                        pass  # Windows: the control window is reading the old frame; skip this one
            else:
                cv2.imshow('Waste sorter - supervised prototype',shown_frame)
            if not args.preview_file and not raised:
                # Open in front of other windows once (it otherwise hides behind the editor).
                cv2.setWindowProperty('Waste sorter - supervised prototype', cv2.WND_PROP_TOPMOST, 1)
                cv2.waitKey(1)
                cv2.setWindowProperty('Waste sorter - supervised prototype', cv2.WND_PROP_TOPMOST, 0)
                raised = True
            if not args.preview_file:
                key = cv2.waitKey(1) & 255
            if key == ord('q'):
                break
            if key == ord('l') and level_cfg:
                # Save the current tray taper as 'flap 1 is level'. Only with an empty, still tray.
                edge = tray_taper(frame, level_cfg)
                if edge is not None and seen == 0 and not motion:
                    level_ref = edge
                    level_ref_file.write_text(json.dumps({'taper_px': level_ref, 'saved': time.strftime('%Y-%m-%d %H:%M:%S')}))
            if key == ord('v'):
                if recorder is None:
                    Path('runs/recordings').mkdir(parents=True, exist_ok=True)
                    record_path = Path('runs/recordings') / (time.strftime('%Y%m%d-%H%M%S') + '.mp4')
                    hh, ww = shown_frame.shape[:2]
                    # H.264 plays in PowerPoint; fall back to MPEG-4 if this OpenCV build lacks it
                    recorder = cv2.VideoWriter(str(record_path), cv2.VideoWriter_fourcc(*'avc1'), 15, (ww, hh))
                    if not recorder.isOpened():
                        recorder = cv2.VideoWriter(str(record_path), cv2.VideoWriter_fourcc(*'mp4v'), 15, (ww, hh))
                    record_started, record_written = time.monotonic(), 0
                    print('Recording', record_path, flush=True)
                else:
                    recorder.release()
                    recorder = None
                    print('Saved video', record_path.resolve(), flush=True)
            if key == ord('b'):
                # Recalibration disarms until empty is observed, never directly re-arms.
                background = gray.copy()
                gate.fault()
            if key == ord('s'):
                folder = Path('captures') / session
                folder.mkdir(parents=True,exist_ok=True)
                name = str(time.time_ns())
                cv2.imwrite(str(folder/(name+'.jpg')),frame)
                (folder/(name+'.json')).write_text(json.dumps({'session_id':session,'status':shown.status,
                    'items':[vars(i) for i in items], 'boxes_roi':boxes, 'roi':[x0,y0,x1,y1],
                    'ground_truth':None},indent=2))
                print('Saved', folder/name, flush=True)
    finally:
        if recorder is not None:
            recorder.release()
        cap.release()
        cv2.destroyAllWindows()

if __name__ == '__main__':
    main()
