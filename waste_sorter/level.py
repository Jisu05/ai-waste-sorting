"""Flap 1 level check from the camera: position of the tray's far (top) edge in the image.

Flap 1 tilts about a left-right axis, so tilting moves the tray's top edge up or down in the
image by a few pixels. The edge is where the bright orange wall (high red) meets the dark foam.
"""
import numpy as np


def tray_top_edge(frame_bgr, x_range, y_range, step=4):
    """Return the sub-pixel y of the wall-to-foam edge (frame pixels), or None if unreliable.

    x_range, y_range: (start, end) as fractions of the frame width/height.
    """
    h, w = frame_bgr.shape[:2]
    x0, x1 = int(w * x_range[0]), int(w * x_range[1])
    y0, y1 = int(h * y_range[0]), int(h * y_range[1])
    red = frame_bgr[y0:y1, x0:x1:step, 2].astype(np.float32)
    # light vertical smoothing; each column is measured on its own
    red = (red[:-2] + 2 * red[1:-1] + red[2:]) / 4
    d = np.diff(red, axis=0)  # strongest drop = orange wall -> dark foam
    i = np.argmin(d, axis=0)
    depth = -d[i, np.arange(d.shape[1])]
    ys = i.astype(np.float32)
    # parabolic sub-pixel refinement around the minimum
    ok = (i > 0) & (i < d.shape[0] - 1)
    cols = np.arange(d.shape[1])[ok]
    a, b, c = d[i[ok] - 1, cols], d[i[ok], cols], d[i[ok] + 1, cols]
    den = a - 2 * b + c
    ys[ok] += np.where(np.abs(den) > 1e-6, 0.5 * (a - c) / np.where(den == 0, 1, den), 0)
    strong = depth > 20  # a hand or object over the edge removes the clean step
    if strong.mean() < 0.7:
        return None
    ys = ys[strong]
    med = float(np.median(ys))
    if float(np.median(np.abs(ys - med))) > 2.5:
        return None
    return y0 + 1 + med + 0.5


def _edges(red, row, left, right):
    """Foam left/right edge x in one row: orange (high red) -> dark foam -> orange."""
    dl = np.diff(red[row, left[0]:left[1]])
    dr = np.diff(red[row, right[0]:right[1]])
    i, j = int(np.argmin(dl)), int(np.argmax(dr))
    if -dl[i] < 20 or dr[j] < 20:
        return None
    return left[0] + i, right[0] + j


def tray_taper(frame_bgr, cfg):
    """Top width minus bottom width of the foam tray (pixels at 720p), or None if unreliable.

    Flap 1 tilts about a left-right axis. The half tilted toward the camera looks wider, the
    other half narrower, so a level tray seen from above is a rectangle (taper ~0) and the sign
    tells the direction. Left/right edges are never hidden by the walls, unlike the top edge.
    """
    h, w = frame_bgr.shape[:2]
    red = frame_bgr[..., 2].astype(np.float32)
    red = (red[:-2] + 2 * red[1:-1] + red[2:]) / 4
    left = (int(w * cfg['left_x'][0]), int(w * cfg['left_x'][1]))
    right = (int(w * cfg['right_x'][0]), int(w * cfg['right_x'][1]))
    widths = []
    for band in (cfg['top_rows'], cfg['bottom_rows']):
        ws = []
        for y in np.linspace(h * band[0], h * band[1], 12).astype(int):
            e = _edges(red, min(y, red.shape[0] - 1), left, right)
            if e is not None:
                ws.append(e[1] - e[0])
        if len(ws) < 8:
            return None
        ws = np.array(ws, np.float32)
        med = float(np.median(ws))
        if float(np.median(np.abs(ws - med))) > 3:  # hand or object over an edge
            return None
        widths.append(med)
    return (widths[0] - widths[1]) * 720 / h
