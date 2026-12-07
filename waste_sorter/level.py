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


def _first_rise(profile, run=6, inner=30, contrast=60):
    """Sub-pixel index where a profile starting on dark foam first rises to the orange wall.

    The profile runs from inside the tray outwards. The edge is the first crossing of the level
    halfway between foam and wall that stays above it for `run` pixels, so a light speck on the
    foam or a second bright edge further out (cutting mat, tape) cannot be taken for it.
    """
    foam = float(np.median(profile[:inner]))
    wall = float(np.percentile(profile, 90))
    if wall - foam < contrast:
        return None
    mid = (foam + wall) / 2
    above = profile > mid
    sustained = np.lib.stride_tricks.sliding_window_view(above, run).all(axis=1)
    starts = np.nonzero(sustained[1:] & ~above[:len(sustained) - 1])[0] + 1
    if not len(starts):
        return None
    i = int(starts[0])
    a, b = profile[i - 1], profile[i]
    return i - 1 + (mid - a) / (b - a)


def _edges(red, row, left, right):
    """Foam left/right edge x (sub-pixel) in one row: orange (high red) -> dark foam -> orange.

    Each window must start (left: end) on the foam; the search runs from there outwards.
    """
    xl = _first_rise(red[row, left[0]:left[1]][::-1])
    xr = _first_rise(red[row, right[0]:right[1]])
    if xl is None or xr is None:
        return None
    return left[1] - 1 - xl, right[0] + xr


def tray_taper(frame_bgr, cfg, outline=None):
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
        ys, ws = [], []
        for y in np.linspace(h * band[0], h * band[1], 12).astype(int):
            e = _edges(red, min(y, red.shape[0] - 1), left, right)
            if e is not None:
                ys.append(y)
                ws.append(e[1] - e[0])
                if outline is not None:
                    outline.append((int(y), e[0], e[1]))
        if len(ws) < 8:
            return None
        # A strongly tilted tray is a trapezoid: the width changes linearly down the band.
        # Fit that line; a hand or object over an edge leaves large residuals.
        ys, ws = np.array(ys, np.float32), np.array(ws, np.float32)
        slope, offset = np.polyfit(ys, ws, 1)
        if float(np.median(np.abs(ws - (slope * ys + offset)))) > 3:
            return None
        widths.append(float(slope * h * (band[0] + band[1]) / 2 + offset))
    return (widths[0] - widths[1]) * 720 / h
