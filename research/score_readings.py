#!/usr/bin/env python3
"""Word-level agreement scorer for OCR/transcription readings of Persian text.

Compares one or more readings files against a reference reading, per crop/block, using
word-level SequenceMatcher ratio after Persian normalization (Arabic->Persian glyphs,
diacritics stripped, punctuation stripped, ZWNJ-aware tokenization).

This is the tool behind the escalation-tier A/B (2026-07-21): on 24 escalation-flagged
blocks, Sonnet-tier scored ~0.75 mean agreement with the best-model reference on the hard
subset, the local chain's ctext ~0.18, Haiku-tier ~0.08.

Usage:
  score_readings.py MANIFEST.json READINGS.json [READINGS2.json ...] [--ref-field ftext]

MANIFEST.json: a list of {"crop": <key>, "type": ..., "text": ..., "ctext": ...,
  "<ref-field>": <reference transcription>} — the escalation prep manifest plus a
  reference field added by the best available reader.
READINGS.json: {"<crop>": "<transcription>", ...} — e.g. a model's answers.
The local baseline (ctext falling back to raw text) is always scored alongside.
"""
import argparse
import difflib
import json
import re

AR2FA = str.maketrans({'ي': 'ی', 'ك': 'ک', 'ى': 'ی', '٠': '۰', '١': '۱', '٢': '۲', '٣': '۳',
                       '٤': '۴', '٥': '۵', '٦': '۶', '٧': '۷', '٨': '۸', '٩': '۹'})


def norm_words(s):
    s = (s or '').translate(AR2FA)
    s = re.sub(r'[ً-ٰٟ]', '', s)
    s = re.sub(r'[^\w؀-ۿ‌]+', ' ', s)      # strip punctuation incl Persian, keep ZWNJ
    return [w.strip('‌') for w in s.split() if w.strip('‌')]


def sim(a, b):
    na, nb = norm_words(a), norm_words(b)
    if not na and not nb:
        return 1.0
    return difflib.SequenceMatcher(None, na, nb).ratio()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('manifest')
    ap.add_argument('readings', nargs='+', help='JSON files mapping crop name -> transcription')
    ap.add_argument('--ref-field', default='ftext', help='manifest field holding the reference reading')
    ap.add_argument('--hard-below', type=float, default=0.95,
                    help='a block is "hard" if local-vs-reference agreement is below this')
    a = ap.parse_args()

    manifest = [m for m in json.load(open(a.manifest)) if (m.get(a.ref_field) or '').strip()]
    if not manifest:
        raise SystemExit(f'no manifest entries with a non-empty "{a.ref_field}" reference')
    models = {p.rsplit('/', 1)[-1].removesuffix('.json'): json.load(open(p)) for p in a.readings}
    models['local(ctext)'] = {m['crop']: (m.get('ctext') or m.get('text') or '') for m in manifest}

    print(f"{'crop':<16}{'type':<10}" + ''.join(f'{n:<16}' for n in models))
    totals = {n: [] for n in models}
    hard_totals = {n: [] for n in models}
    local = models['local(ctext)']
    for m in manifest:
        ref = m[a.ref_field]
        is_hard = sim(local.get(m['crop'], ''), ref) < a.hard_below
        row = f"{m['crop']:<16}{m.get('type', ''):<10}"
        for n, d in models.items():
            s = sim(d.get(m['crop'], ''), ref)
            totals[n].append(s)
            if is_hard:
                hard_totals[n].append(s)
            row += f'{s:<16.2f}'
        print(row)

    print(f'\n=== mean word-level agreement with the reference ({a.ref_field}) ===')
    for n in models:
        all_m = sum(totals[n]) / len(totals[n])
        hard = hard_totals[n]
        hard_m = sum(hard) / len(hard) if hard else float('nan')
        print(f'{n:<16} all-{len(totals[n])}: {all_m:.3f}   hard-{len(hard)}: {hard_m:.3f}')

    print('\n=== biggest disagreements vs the reference (per model, top 5) ===')
    for n, d in models.items():
        if n.startswith('local'):
            continue
        scored = sorted(((sim(d.get(m['crop'], ''), m[a.ref_field]), m) for m in manifest), key=lambda x: x[0])
        print(f'\n--- {n} ---')
        for s, m in scored[:5]:
            print(f"[{m['crop']} {s:.2f}]")
            print(f"  ref : {m[a.ref_field][:110]}")
            print(f"  {n[:6]:<6}: {d.get(m['crop'], '')[:110]}")


if __name__ == '__main__':
    main()
