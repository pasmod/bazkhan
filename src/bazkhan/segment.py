"""Stage 2 — segment: auto-detect 2-up spreads by the gutter, split into book pages,
write OCR/view-resolution copies and the manifest."""
import json
import os
import re

import numpy as np
from PIL import Image, ImageDraw

Image.MAX_IMAGE_PIXELS = None


def detect_spread(gray):
    """Return cut-ratio x in (0,1) if the image is a 2-up spread, else None.
    Heuristic (book-agnostic): a 2-up spread is LANDSCAPE (a single book page is portrait), so a
    landscape scan is split at its central gutter (lowest-ink column near the centre). The only
    landscape pages we keep whole are full-bleed images (ink everywhere, no gutter dip)."""
    h, w = gray.shape
    if w / h < 1.2:                      # portrait -> a single book page
        return None
    ink = (gray < 160).mean(axis=0)      # per-column ink fraction
    k = max(3, w // 200)
    ink_s = np.convolve(ink, np.ones(k) / k, mode='same')
    lo, hi = int(w * 0.40), int(w * 0.60)
    dist = np.abs(np.arange(w) - w / 2.0) / w
    gx = lo + int(np.argmin((ink_s + 0.20 * dist)[lo:hi]))   # gutter = whitest column, centre-biased
    mean_side = (np.median(ink_s[int(w*0.10):int(w*0.42)]) + np.median(ink_s[int(w*0.58):int(w*0.90)])) / 2
    if mean_side > 0.15 and ink_s[gx] > 0.85 * mean_side:    # full-bleed image, no gutter -> keep whole
        return None
    return gx / w


def resize_long(im, long_edge, upscale=False):
    w, h = im.size
    s = long_edge / max(w, h)
    if s < 1 or (upscale and s > 1):
        im = im.resize((round(w*s), round(h*s)), Image.LANCZOS)
    return im.convert('RGB') if im.mode not in ('RGB', 'L') else im


def segment(page_files, out, rtl, do_split, ocr_long, view_long):
    units_dir, view_dir, dbg_dir = f'{out}/units', f'{out}/view', f'{out}/_debug'
    for d in (units_dir, view_dir, dbg_dir):
        os.makedirs(d, exist_ok=True)
    manifest = []
    for src in page_files:
        pn = int(re.search(r'(\d+)', os.path.basename(src)).group(1))
        im = Image.open(src)
        small = np.asarray(im.convert('L').resize((1400, max(1, round(im.height * 1400 / im.width))), Image.BILINEAR))
        ratio = detect_spread(small) if do_split else None
        dbg = resize_long(im.convert('RGB'), 1400)
        dd = ImageDraw.Draw(dbg)
        if ratio is None:
            parts = [(f'{pn:04d}', 'single', im)]
            dd.rectangle([(2, 2), (dbg.width-3, dbg.height-3)], outline=(40, 120, 220), width=4)
        else:
            gx = int(ratio * im.width)
            right, left = im.crop((gx, 0, im.width, im.height)), im.crop((0, 0, gx, im.height))
            parts = [(f'{pn:04d}r', 'right', right), (f'{pn:04d}l', 'left', left)]
            if not rtl:
                parts = [parts[1], parts[0]]   # LTR: left page first
            dd.line([(int(ratio*dbg.width), 0), (int(ratio*dbg.width), dbg.height)], fill=(220, 40, 40), width=4)
        dbg.save(f'{dbg_dir}/p{pn:04d}.png')
        for pid, side, img in parts:
            resize_long(img, ocr_long, upscale=True).save(f'{units_dir}/{pid}.png', optimize=True)
            resize_long(img, view_long).save(f'{view_dir}/{pid}.png', optimize=True)
            manifest.append({'id': pid, 'page': pn, 'side': side,
                             'unit': f'units/{pid}.png', 'view': f'view/{pid}.png'})
    json.dump(manifest, open(f'{out}/manifest.json', 'w'), ensure_ascii=False, indent=1)
    print(f"  segment: {len(page_files)} pages -> {len(manifest)} book pages "
          f"({sum(1 for m in manifest if m['side']!='single')} from spreads)")
    return manifest
