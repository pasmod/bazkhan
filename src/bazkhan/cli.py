"""bazkhan CLI — `bazkhan run INPUT [--out DIR] [--pages A-B] ...`

Runs the local chain (render -> segment -> layout -> zoom -> correct -> gate -> detect ->
titlefix -> build) over a scanned Persian book PDF (or a directory of page images) and
writes a self-contained side-by-side HTML viewer. All stages cache/resume: re-running
skips work already on disk; `--stage build` rebuilds the viewer alone.

The default is the one validated, quality-first configuration (ADR-0004). `--engine surya`
and `--model` exist for experimenters and are unsupported. Claude escalation (`bazkhan
escalate`) is run by the Claude Code skill, not by this command."""
import argparse
import json
import os
import re

# The full production chain, all quality stages on (ADR-0004). `table`, `calligraphy`
# (net-negative on the demo book), `digitgate` and `dedup` remain available via --stage.
DEFAULT_STAGES = 'render,segment,layout,zoom,correct,gate,detect,titlefix,build'
ALL_STAGES = 'render,segment,layout,table,calligraphy,zoom,correct,gate,digitgate,detect,dedup,titlefix,build'


def run(a):
    from . import correct as correct_mod
    from . import dedup as dedup_mod
    from . import detect as detect_mod
    from . import gate as gate_mod
    from . import ocr, pdf, segment, table, titlefix, zoom
    from .viewer import build_viewer

    rtl = not a.ltr
    m = re.match(r'(\d+)-(\d+)', a.pages)
    pr = (int(m.group(1)), int(m.group(2))) if m else (1, 99999)
    os.makedirs(a.out, exist_ok=True)
    stages = a.stage.split(',')
    shard = None
    if a.shard:
        i, n = a.shard.split('/')
        shard = (int(i) - 1, int(n))

    if 'render' in stages:
        print("[render]")
        if a.input.lower().endswith('.pdf'):
            page_files = pdf.render_pdf(a.input, f'{a.out}/pages', a.long_edge, pr)
        else:
            page_files = pdf.gather_images(a.input, pr)
        json.dump(page_files, open(f'{a.out}/_pagefiles.json', 'w'))
        print(f"  {len(page_files)} pages")
    page_files = json.load(open(f'{a.out}/_pagefiles.json'))

    if 'segment' in stages:
        print("[segment]")
        manifest = segment.segment(page_files, a.out, rtl, not a.no_split, a.long_edge, 2200)
    manifest = json.load(open(f'{a.out}/manifest.json'))
    if shard:
        # per-page stages only: process every n-th page. Whole-book stages (dedup,
        # titlefix, build) must run unsharded — guard against silent partial output.
        bad = [st for st in stages if st in ('render', 'segment', 'dedup', 'titlefix', 'build')]
        if bad:
            raise SystemExit(f'--shard only makes sense for per-page stages, not {bad}')
        manifest = [m for k, m in enumerate(manifest) if k % shard[1] == shard[0]]
        print(f'  shard {shard[0]+1}/{shard[1]}: {len(manifest)} pages')

    if 'layout' in stages:
        print(f"[layout:{a.engine}]")
        if a.engine == 'surya':
            ocr.surya_layout_stage(manifest, a.out)
        else:
            ocr.layout_stage(manifest, a.out, a.model, a.lang, rtl, a.jobs)
    if 'table' in stages:
        print("[table]")
        table.table_stage(manifest, a.out, a.model)
    if 'calligraphy' in stages:
        from . import calligraphy
        cvlm = [x.strip() for x in a.calligraphy_vlm_models.split(',') if x.strip()]
        print("[calligraphy]")
        calligraphy.calligraphy_stage(manifest, a.out, a.model, a.calligraphy_correct_model, os.path.basename(a.input), cvlm)
    if 'zoom' in stages:
        print("[zoom]")
        zoom.zoom_stage(manifest, a.out, a.model, a.jobs)
    if 'correct' in stages:
        print("[correct]")
        correct_mod.correct_stage(manifest, a.out, a.correct_model, a.jobs)
    if 'gate' in stages:
        print("[gate]")
        gate_mod.gate_stage(manifest, a.out, a.model, a.jobs)
    if 'digitgate' in stages:
        print("[digitgate]")
        gate_mod.digit_gate_stage(manifest, a.out)
    if 'detect' in stages:
        print("[detect]")
        detect_mod.detect_stage(manifest, a.out, a.detect_model, a.jobs)
    if 'dedup' in stages:
        print("[dedup]")
        manifest = dedup_mod.dedup_stage(manifest, a.out, a.dedup_thresh)
    if 'titlefix' in stages:
        print("[titlefix]")
        titlefix.recover_title(manifest, a.out, a.input)
    if 'build' in stages:
        print("[build]")
        build_viewer(manifest, a.out, rtl, os.path.basename(a.input))
    print(f"done -> {a.out}/viewer.html")


def add_run_args(p):
    p.add_argument('input', help='PDF file or directory of page images')
    p.add_argument('--out', default='book_out')
    p.add_argument('--pages', default='1-99999', help='page range A-B (1-based)')
    p.add_argument('--model', default='qwen3-vl:32b-instruct')
    p.add_argument('--engine', default='qwen', choices=['qwen', 'surya'],
                   help='layout+OCR engine: qwen=qwen3-vl VLM (default); surya=surya-ocr-2 (better on degraded tables/index, needs surya_ocr+llama.cpp)')
    p.add_argument('--correct-model', default='gemma3:27b', help='local LLM for the correct stage')
    p.add_argument('--detect-model', default='gemma4:e4b', help='local LLM for the detect stage (detect = locate, not author; a small model is fine and fast)')
    p.add_argument('--calligraphy-correct-model', default='gemma3:27b',
                   help='local LLM for the optional calligraphy stage; sparse, constrained, and auditable')
    p.add_argument('--calligraphy-vlm-models', default='qwen3-vl:32b-instruct,gemma3:27b,qwen2.5vl:7b',
                   help='comma list of local vision models to vote on stylized title/heading crops')
    p.add_argument('--dedup-thresh', type=float, default=0.72, help='OCR-text similarity for the optional dedup stage')
    p.add_argument('--lang', default='Persian')
    p.add_argument('--ltr', action='store_true', help='left-to-right book (default RTL)')
    p.add_argument('--no-split', action='store_true', help='do not split 2-up spreads')
    p.add_argument('--long-edge', type=int, default=4096, help='OCR unit long edge px')
    p.add_argument('--shard', default=None,
                   help="i/n — process only every n-th book page (page-parallel across multiple servers; per-page stages only). Vision models don't support server-side parallel slots, so true concurrency needs one model instance per shard on its own OLLAMA_HOST.")
    p.add_argument('--jobs', type=int, default=1,
                   help='concurrent pages for the model-call stages (needs OLLAMA_NUM_PARALLEL >= jobs on the server; ~1.5-2x aggregate on Apple Silicon at 2-3)')
    p.add_argument('--stage', default=DEFAULT_STAGES, help=f'comma list of: {ALL_STAGES}')


def main(argv=None):
    ap = argparse.ArgumentParser(prog='bazkhan',
                                 description='restore a scanned Persian book into a faithful side-by-side HTML viewer')
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('run', help='run the local restoration chain over a book')
    add_run_args(p)
    p.set_defaults(fn=run)
    from .escalate import add_escalate_parsers
    add_escalate_parsers(sub)
    a = ap.parse_args(argv)
    a.fn(a)


if __name__ == '__main__':
    main()
