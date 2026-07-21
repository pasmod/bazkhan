"""Stage — zoom: block-zoom second-opinion OCR for PARAGRAPH blocks -> "text_zoom".
The corrector then cross-votes it against the whole-page reading. Paragraphs only
(block-zoom hallucinates on short stylized headings/titles); guards drop a candidate
that injects foreign script or wildly mismatches length."""
import base64
import json
import os
import time
import urllib.request

from PIL import Image

from .ollama import OLLAMA, run_pages
from .textnorm import FOREIGN, declean, norm

Image.MAX_IMAGE_PIXELS = None

ZOOM_PROMPT = ("این تصویر بخشی از یک صفحهٔ کتابِ چاپیِ فارسی (راست‌به‌چپ) است. فقط متنِ دقیقِ آن را کلمه‌به‌کلمه "
"همان‌طور که چاپ شده بنویس. چیزی اضافه/کم/ترجمه نکن. اعدادِ فارسی و نیم‌فاصله را عیناً نگه دار. اعراب نگذار. خروجی فقط خودِ متن.")


def _ollama_img(model, b64, ntok=1100):
    body = json.dumps({'model': model, 'images': [b64], 'stream': False, 'think': False, 'prompt': ZOOM_PROMPT,
                       'options': {'temperature': 0, 'num_ctx': 8192, 'num_predict': ntok}}).encode()
    for k in range(2):
        try:
            r = urllib.request.Request(OLLAMA, data=body, headers={'Content-Type': 'application/json'})
            return json.loads(urllib.request.urlopen(r, timeout=600).read()).get('response', '').strip()
        except Exception:
            if k == 1:
                return ''
            time.sleep(2)


def zoom_stage(manifest, out, model, jobs=1):
    import io

    def _page(m):
        lp = f'{out}/layout/{m["id"]}.json'
        if not os.path.exists(lp):
            return
        blocks = json.load(open(lp))
        paras = [k for k, b in enumerate(blocks) if b['type'] == 'paragraph' and b.get('text', '').strip()]
        if not paras or all('text_zoom' in blocks[k] for k in paras):
            return
        im = Image.open(f'{out}/{m["unit"]}')
        W, H = im.size
        t = time.time()
        n = drop = 0
        for k in paras:
            if 'text_zoom' in blocks[k]:
                continue
            b = blocks[k]
            x1, y1, x2, y2 = b['bbox']
            up = max((bb['bbox'][3] for bb in blocks if bb is not b and bb['bbox'][3] <= y1), default=0)
            dn = min((bb['bbox'][1] for bb in blocks if bb is not b and bb['bbox'][1] >= y2), default=1000)
            pad = (y2 - y1) * 0.10
            ty1 = max(y1 - min(pad, (y1 - up) * 0.5), 0)
            ty2 = min(y2 + min(pad, (dn - y2) * 0.5), 1000)
            px = (x2 - x1) * 0.015
            box = (max(0, int((x1 - px) / 1000 * W)), int(ty1 / 1000 * H), min(W, int((x2 + px) / 1000 * W)), int(ty2 / 1000 * H))
            crop = im.crop(box)
            sc = min(3.0, max(1.0, 1800 / max(1, max(crop.size))))
            if sc > 1.01:
                crop = crop.resize((int(crop.width * sc), int(crop.height * sc)), Image.LANCZOS)
            buf = io.BytesIO()
            crop.save(buf, format='PNG')
            z = declean(_ollama_img(model, base64.b64encode(buf.getvalue()).decode()))
            ln = len(norm(z))
            lp_ = max(1, len(norm(b['text'])))
            if not z or FOREIGN.search(z) or ln < 0.5 * lp_ or ln > 1.7 * lp_:
                z = ''
                drop += 1
            blocks[k]['text_zoom'] = z
            n += 1
        json.dump(blocks, open(lp, 'w'), ensure_ascii=False)
        print(f"  zoom {m['id']}: {n} paragraphs ({drop} dropped) {time.time()-t:.0f}s")

    run_pages(manifest, _page, jobs)
