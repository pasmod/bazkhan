"""Claude-escalation stage (subscription workflow, no API key) — ADR-0002.

Local models read everything; the blocks they are UNSURE about are escalated to a Claude
model (Sonnet-tier for the bulk, the best available model for the residue) via Claude-Code
subagents run by the orchestrating skill session. Validated on a 24-block A/B (2026-07-21):
Sonnet ≈0.75 word-level agreement with the best reference reading on hard blocks (local
ctext: 0.18); Haiku unusable (0.08).

Two subcommands:

  bazkhan escalate prep BOOKDIR [--out DIR] [--batch 12] [--types title,caption] [--max N]
      Select escalation-worthy blocks, crop them from BOOKDIR/units/<id>.png, and write
      OUT/crops/*.png + OUT/manifest.json + OUT/batches/batch_NN.md (ready-to-use subagent
      prompts). Selection signals (any of):
        - correction happened (ctext != text) and the pixel-gate did NOT confirm it
          (viewer's amber/red classes)
        - detect stage flagged suspect words (_suspect non-empty)
        - block type in --types (default title,caption — stylized print where local OCR
          reliably fails and Sonnet matched the best model in the A/B)
      Skips figures, _suppress blocks, and blocks with no text.

  bazkhan escalate merge BOOKDIR RESULTS.json [RESULTS2.json ...] [--model claude-sonnet]
      Write transcriptions back into BOOKDIR/layout/<id>.json as "ftext" (+ _ftext_model
      provenance). Raw "text"/"ctext" are never touched — same auditability contract as the
      rest of the pipeline. Empty readings are reported but NOT applied. The viewer (build
      stage) displays ftext with top priority; re-run `--stage build`.

Orchestration (done by the skill session, not this module): for each OUT/batches/batch_NN.md,
spawn one subagent (model: sonnet) whose prompt is the file content; collect each agent's
JSON answer into a file; run `merge`. Then the session model itself (the best available
reader) runs the VERIFY pass: re-read every stylized crop, spot-check ~8 random others,
widen to gate-red+suspect crops if >1 of 8 is materially wrong, and merge its corrections
under its own --model name (a later merge overrides earlier ftext). Validated the hard way
(2026-07-21, second book): the spot-check caught a Sonnet batch that shuffled
filename<->reading assignments across two pages and normalized فرغامسی into فرغانه‌ای —
failure classes invisible to text-level review. A wrong earlier ftext whose crop is
unreadable is retracted by deleting the block's ftext/_ftext_model keys."""
import glob
import json
import os
import re

AR2FA = str.maketrans({'ي': 'ی', 'ك': 'ک', 'ى': 'ی', '٠': '۰', '١': '۱', '٢': '۲', '٣': '۳',
                       '٤': '۴', '٥': '۵', '٦': '۶', '٧': '۷', '٨': '۸', '٩': '۹'})


def _norm(s):
    """Escalation comparison key — unlike textnorm.norm it KEEPS Latin letters and digits
    (footnotes/names are often Latin; the gate verdict must see them)."""
    s = (s or '').translate(AR2FA)
    s = re.sub(r'[ً-ٰٟ]', '', s)
    return re.sub(r'[^\w؀-ۿ]+', '', s)


def gate_verdict(b):
    """Mirror the viewer's gate colouring for a whole block: 'green' (confirmed/spacing),
    'red' (pixels back the raw), 'amber' (gate ran, confirms neither), 'none' (no gate)."""
    raw, corr, gate = b.get('text', ''), b.get('ctext'), b.get('gate')
    if corr is None or _norm(corr) == _norm(raw):
        return 'none'
    if not isinstance(gate, str) or not gate:
        return 'none'
    if gate == 'spacing' or (_norm(corr) and _norm(corr) in _norm(gate)):
        return 'green'
    if _norm(raw) and _norm(raw) in _norm(gate):
        return 'red'
    return 'amber'


def _bbox_iou(a, b):
    ix0, iy0 = max(a[0], b[0]), max(a[1], b[1])
    ix1, iy1 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, ix1 - ix0) * max(0, iy1 - iy0)
    ar = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ar if ar > 0 else 0.0


def compute_dups(bookdir, thresh=0.72):
    """Near-duplicate scan pages by OCR-text similarity — same logic as the dedup stage,
    but WITHOUT touching manifest.json (safe while the local chain is running). Returns
    {dup_pid: canonical_pid}. Escalation reads only the canonical of each pair; merge
    mirrors the reading onto the twin."""
    import difflib
    man = json.load(open(f'{bookdir}/manifest.json'))
    from .dedup import page_text
    txt = {m['id']: page_text(bookdir, m['id']) for m in man}
    seen, dups = [], {}
    for m in man:
        i, side = m['id'], m.get('side')
        if len(txt[i]) < 40:
            seen.append((i, side, txt[i]))
            continue
        best, bsim = None, 0.0
        for (j, sj, tj) in seen:
            if sj != side or len(tj) < 40:
                continue
            sm = difflib.SequenceMatcher(None, txt[i], tj)
            if sm.real_quick_ratio() < thresh or sm.quick_ratio() < thresh:
                continue
            sim = sm.ratio()
            if sim > bsim:
                bsim, best = sim, j
        if best is not None and bsim >= thresh:
            dups[i] = best
        else:
            seen.append((i, side, txt[i]))
    return dups


PROMPT_HEADER = """You are transcribing scanned blocks from a degraded old Persian (Farsi) book print. Process the files ONE AT A TIME in the order listed: Read a file with the Read tool, transcribe it immediately while the image is in front of you, and note the transcription against its EXACT filename before moving to the next file. Transcribe the printed Persian text EXACTLY as printed, word by word. Rules: right-to-left Persian; keep Persian/Arabic-Indic digits (۰-۹) exactly as printed; keep ZWNJ (نیم‌فاصله) where visually present; do NOT add diacritics/tashkil beyond what is printed; do NOT translate; do NOT normalize or "fix" archaic spellings or proper names into more familiar words — transcribe what is printed; if a word is genuinely illegible give your best character-level guess rather than substituting a fluent different word; if the crop truly contains no legible text, use an empty string. Latin text (footnotes/names) stays Latin. For table-like content with dotted leaders, use the form: title | page-number, one row per line. Before composing your final answer, re-verify that every filename is paired with the text transcribed from THAT image — a filename↔text mismatch is the worst possible failure (it silently puts correct text on the wrong block).

Files (read each with the Read tool):
"""
PROMPT_FOOTER = """
Your final message must be ONLY a valid JSON object mapping each filename (e.g. "0001r__b3.png") to its transcription string. No markdown fences, no commentary."""


def select_blocks(bookdir, types=('title', 'caption')):
    """Escalation-worthy blocks: (pid, block-index, block, reasons)."""
    types = set(types)
    sel = []
    for lp in sorted(glob.glob(f'{bookdir}/layout/*.json')):
        pid = os.path.basename(lp)[:-5]
        unit = f'{bookdir}/units/{pid}.png'
        if not os.path.exists(unit):
            continue
        for i, b in enumerate(json.load(open(lp))):
            if b.get('type') == 'figure' or b.get('_suppress'):
                continue
            if not (b.get('ctext') or b.get('text', '')).strip():
                continue
            v = gate_verdict(b)
            reasons = []
            if v in ('amber', 'red'):
                reasons.append(f'gate-{v}')
            if b.get('_suspect'):
                reasons.append('suspect')
            if b.get('type') in types or b.get('style') == 'calligraphy':
                reasons.append('stylized')
            if reasons:
                sel.append((pid, i, b, reasons))
    return sel


def cmd_prep(a):
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    types = set(t.strip() for t in a.types.split(',') if t.strip())
    out = a.out or os.path.join(a.bookdir, 'escalate')
    os.makedirs(f'{out}/crops', exist_ok=True)
    os.makedirs(f'{out}/batches', exist_ok=True)

    sel = select_blocks(a.bookdir, types)
    if a.max:
        sel = sel[:a.max]
    dups = {}
    if a.dedup:
        dups = compute_dups(a.bookdir)
        json.dump(dups, open(f'{out}/dups.json', 'w'), ensure_ascii=False, indent=0)
        ndup = sum(1 for pid, *_ in sel if pid in dups)
        sel = [t for t in sel if t[0] not in dups]
        print(f'dedup: {len(dups)} duplicate scan pages; {ndup} crops skipped (readings will be mirrored at merge)')
    already = set()
    if a.skip_read:
        for rp in sorted(glob.glob(f'{out}/results_*.json')):
            already |= set(json.load(open(rp)))

    manifest = []
    for pid, i, b, reasons in sel:
        img = Image.open(f'{a.bookdir}/units/{pid}.png')
        W, H = img.size
        x0, y0, x1, y1 = b['bbox']
        mx, my = int(W * 0.012), int(H * 0.008)
        px0 = max(0, int(x0 / 1000 * W) - mx)
        py0 = max(0, int(y0 / 1000 * H) - my)
        px1 = min(W, int(x1 / 1000 * W) + mx)
        py1 = min(H, int(y1 / 1000 * H) + my)
        if px1 - px0 < 8 or py1 - py0 < 8:
            continue
        crop = img.crop((px0, py0, px1, py1))
        if crop.width < 1400:
            f = 1400 / crop.width
            crop = crop.resize((int(crop.width * f), int(crop.height * f)), Image.LANCZOS)
        name = f'{pid}__b{i}.png'
        crop.convert('L').save(f'{out}/crops/{name}')
        manifest.append({'crop': name, 'page': pid, 'block': i, 'type': b['type'],
                         'reasons': reasons, 'text': b.get('text'), 'ctext': b.get('ctext')})

    json.dump(manifest, open(f'{out}/manifest.json', 'w'), ensure_ascii=False, indent=1)

    unread = [m for m in manifest if m['crop'] not in already]
    if already:
        print(f'skip-read: {len(manifest) - len(unread)} crops already have readings; batching only the {len(unread)} unread')
    for old in glob.glob(f'{out}/batches/*.md'):
        os.remove(old)
    crops_abs = os.path.abspath(f'{out}/crops')
    for n in range(0, len(unread), a.batch):
        chunk = unread[n:n + a.batch]
        body = PROMPT_HEADER + '\n'.join(f'{crops_abs}/{m["crop"]}' for m in chunk) + PROMPT_FOOTER
        open(f'{out}/batches/batch_{n // a.batch:02d}.md', 'w').write(body)

    import collections
    why = collections.Counter(r for *_, rs in sel for r in rs)
    print(f'selected {len(manifest)} blocks -> {out}/crops ({len(glob.glob(f"{out}/batches/*.md"))} batches of <= {a.batch})')
    print('reasons:', dict(why))


def cmd_merge(a):
    results = {}
    for rp in a.results:
        for k, v in json.load(open(rp)).items():
            results[k] = v

    by_page = {}
    empty, unknown = [], []
    for crop, txt in results.items():
        m = re.fullmatch(r'(.+)__b(\d+)\.png', crop)
        if not m:
            unknown.append(crop)
            continue
        if not (txt or '').strip():
            empty.append(crop)
            continue
        by_page.setdefault(m.group(1), []).append((int(m.group(2)), txt))

    applied = 0
    for pid, items in sorted(by_page.items()):
        lp = f'{a.bookdir}/layout/{pid}.json'
        if not os.path.exists(lp):
            unknown += [f'{pid}__b{i}.png' for i, _ in items]
            continue
        blocks = json.load(open(lp))
        dirty = False
        for i, txt in items:
            if i >= len(blocks):
                unknown.append(f'{pid}__b{i}.png')
                continue
            if blocks[i].get('ftext') == txt and blocks[i].get('_ftext_model') == a.model:
                continue
            blocks[i]['ftext'] = txt
            blocks[i]['_ftext_model'] = a.model
            applied += 1
            dirty = True
        if dirty:
            json.dump(blocks, open(lp, 'w'), ensure_ascii=False)
    dp = f'{a.bookdir}/escalate/dups.json'
    if os.path.exists(dp):
        copied = 0
        for dup, canon in json.load(open(dp)).items():
            cl, dl = f'{a.bookdir}/layout/{canon}.json', f'{a.bookdir}/layout/{dup}.json'
            if not (os.path.exists(cl) and os.path.exists(dl)):
                continue
            cbs, dbs = json.load(open(cl)), json.load(open(dl))
            dirty = False
            for cb in cbs:
                if not cb.get('ftext'):
                    continue
                best, biou = None, 0.0
                for db in dbs:
                    if db.get('type') != cb.get('type') or db.get('ftext'):
                        continue
                    iou = _bbox_iou(cb['bbox'], db['bbox'])
                    if iou > biou:
                        biou, best = iou, db
                if best is not None and biou >= 0.5:
                    best['ftext'] = cb['ftext']
                    best['_ftext_model'] = cb.get('_ftext_model', a.model)
                    best['_ftext_dupcopy'] = canon
                    copied += 1
                    dirty = True
            if dirty:
                json.dump(dbs, open(dl, 'w'), ensure_ascii=False)
        if copied:
            print(f'dup-copy: {copied} readings mirrored onto duplicate scans (auditable via _ftext_dupcopy)')
    print(f'applied {applied} ftext readings into {a.bookdir}/layout/')
    if empty:
        print(f'empty readings (NOT applied, review manually): {len(empty)}: {", ".join(empty[:10])}')
    if unknown:
        print(f'unmatched crop names (check!): {unknown[:10]}')
    print('now re-run the viewer build: bazkhan run INPUT --out', a.bookdir, '--stage build')


def add_escalate_parsers(sub):
    p = sub.add_parser('escalate', help='Claude-escalation prep/merge (run by the skill session)')
    esub = p.add_subparsers(dest='esccmd', required=True)
    pp = esub.add_parser('prep', help='select + crop escalation blocks, emit subagent batches')
    pp.add_argument('bookdir')
    pp.add_argument('--out')
    pp.add_argument('--batch', type=int, default=12)
    pp.add_argument('--types', default='title,caption')
    pp.add_argument('--max', type=int, default=0)
    pp.add_argument('--dedup', action='store_true',
                    help='skip crops on near-duplicate scan pages (readings are mirrored onto the twin at merge) — halves cost on double-scanned books')
    pp.add_argument('--skip-read', action='store_true',
                    help='exclude crops already present in results_*.json from the emitted batches')
    pp.set_defaults(fn=cmd_prep)
    pm = esub.add_parser('merge', help='write model readings back as ftext')
    pm.add_argument('bookdir')
    pm.add_argument('results', nargs='+')
    pm.add_argument('--model', default='claude-sonnet')
    pm.set_defaults(fn=cmd_merge)
