"""Stage — dedup (optional): mark near-duplicate book pages by OCR-text similarity
(scanned books often shoot pages twice). Marks dup_of/dup_sim in the manifest; nothing
is deleted — the viewer gets a hide-dups toggle."""
import difflib
import json
import os

from .textnorm import norm


def page_text(out, mid):
    lp = f'{out}/layout/{mid}.json'
    if not os.path.exists(lp):
        return ''
    return norm(' '.join(b.get('text', '') for b in json.load(open(lp))))


def dedup_stage(manifest, out, thresh=0.72):
    txt = {m['id']: page_text(out, m['id']) for m in manifest}
    seen = []   # (id, side, normtext)
    for m in manifest:
        i, side = m['id'], m['side']
        m['dup_of'] = None
        m['dup_sim'] = None
        if len(txt[i]) < 40:
            seen.append((i, side, txt[i]))
            continue
        best, bsim = None, 0.0
        for (j, sj, tj) in seen:
            if sj != side or len(tj) < 40:
                continue
            sim = difflib.SequenceMatcher(None, txt[i], tj).ratio()
            if sim > bsim:
                bsim, best = sim, j
        if best is not None and bsim >= thresh:
            m['dup_of'] = best
            m['dup_sim'] = round(bsim, 3)
        else:
            seen.append((i, side, txt[i]))
    n = sum(1 for m in manifest if m.get('dup_of'))
    json.dump(manifest, open(f'{out}/manifest.json', 'w'), ensure_ascii=False, indent=1)
    print(f"  dedup: {n}/{len(manifest)} marked as near-duplicates (thresh={thresh})")
    return manifest
