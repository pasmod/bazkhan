import numpy as np

from bazkhan.segment import detect_spread


def _page(w, h, ink_cols=(), fill=255):
    img = np.full((h, w), fill, dtype=np.uint8)
    for lo, hi in ink_cols:
        img[:, int(lo * w):int(hi * w)] = 40
    return img


def test_portrait_is_single():
    assert detect_spread(_page(700, 1000, [(0.1, 0.9)])) is None


def test_landscape_spread_splits_near_centre():
    # two ink halves, white gutter in the middle
    gray = _page(1400, 700, [(0.08, 0.46), (0.54, 0.92)])
    r = detect_spread(gray)
    assert r is not None
    assert 0.45 < r < 0.55


def test_full_bleed_landscape_kept_whole():
    # ink everywhere -> no gutter dip -> keep whole
    gray = _page(1400, 700, [(0.02, 0.98)])
    assert detect_spread(gray) is None
