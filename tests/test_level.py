import unittest

import numpy as np

from waste_sorter.level import tray_taper

CFG = {"left_x": [0.195, 0.35], "right_x": [0.7, 0.86],
       "top_rows": [0.125, 0.36], "bottom_rows": [0.72, 0.97]}
WALL, FOAM = 250.0, 70.0


def tray_frame(top_edges, bottom_edges, distractors=True, seed=0):
    """Synthetic 720p view: orange wall, dark foam with sub-pixel edges, cutting mat beyond the wall."""
    h, w = 720, 1280
    red = np.full((h, w), WALL, np.float32)
    x = np.arange(w, dtype=np.float32)
    for y in range(h):
        left, right = top_edges if y < h // 2 else bottom_edges
        # foam covers [left, right); pixel value is the covered fraction of foam
        cover = np.clip(np.minimum(x + 1, right) - np.maximum(x, left), 0, 1)
        red[y] = WALL + (FOAM - WALL) * cover
    if distractors:
        red[:, 1068:] = 40  # teal cutting mat beyond the right wall ...
        red[:, 1080::30] = 235  # ... with white grid lines
        rng = np.random.default_rng(seed)
        for _ in range(400):  # light dust specks on the foam
            sy, sx = rng.integers(0, h), rng.integers(320, 960)
            red[sy, sx:sx + 2] = 200
    frame = np.zeros((h, w, 3), np.uint8)
    frame[..., 2] = np.clip(red, 0, 255).astype(np.uint8)
    frame[..., 1] = 120
    return frame


class TrayTaperTests(unittest.TestCase):
    def test_level_tray_reads_zero(self):
        frame = tray_frame((300.4, 978.4), (300.4, 978.4))
        self.assertAlmostEqual(tray_taper(frame, CFG), 0.0, delta=0.3)

    def test_sub_pixel_taper_despite_cutting_mat_and_specks(self):
        # top 680.4 px wide, bottom 670.0 px wide -> taper +10.4 px
        frame = tray_frame((300.3, 980.7), (305.1, 975.1))
        self.assertAlmostEqual(tray_taper(frame, CFG), 10.4, delta=0.5)

    def test_sign_follows_the_wider_half(self):
        frame = tray_frame((305.1, 975.1), (300.3, 980.7))
        self.assertAlmostEqual(tray_taper(frame, CFG), -10.4, delta=0.5)

    def test_no_wall_contrast_gives_no_reading(self):
        frame = np.full((720, 1280, 3), 90, np.uint8)
        self.assertIsNone(tray_taper(frame, CFG))


if __name__ == "__main__":
    unittest.main()
