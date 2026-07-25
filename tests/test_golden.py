"""Golden replay test: run the full chain over the fixture PDF with every model call
answered from the recorded cassette (no Ollama), and compare the deterministic outputs
(layout JSONs, manifest, viewer.html) against the recorded golden hashes.

Auto-skips unless the fixture assets exist (tests/goldens/: fixture_book.pdf,
cassette.json, GOLDEN_SHA256). Image files (units/view/figures PNGs) are hashed only in
strict mode (BAZKHAN_GOLDEN_STRICT=1): PNG bytes can differ across Pillow builds even
when the pixels are identical, and the model-visible pixels are already covered by the
cassette hash-match (a request-body mismatch would be a cassette miss, which fails)."""
import base64
import hashlib
import sys
import json
import os
import urllib.request

import pytest

GOLDENS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'goldens')
PDF = os.path.join(GOLDENS, 'fixture_book.pdf')
CASSETTE = os.path.join(GOLDENS, 'cassette.json')
SUMS = os.path.join(GOLDENS, 'GOLDEN_SHA256')
STAGES = 'render,segment,layout,zoom,correct,gate,detect,titlefix,build'


class _Replay:
    def __init__(self, path):
        self.data = json.load(open(path))
        self.cursor = {}
        self.misses = 0

    def install(self, monkeypatch):
        cas = self

        class _Resp:
            def __init__(self, raw):
                self.raw = raw

            def read(self):
                return self.raw

        def patched(req, timeout=None):
            body = getattr(req, 'data', None)
            assert body is not None, 'unexpected non-POST urlopen during replay'
            k = hashlib.sha256(body).hexdigest()
            ent = cas.data.get(k)
            if ent is None:
                cas.misses += 1
                j = json.loads(body)
                raise KeyError(f"cassette miss: model={j.get('model')} prompt={str(j.get('prompt', ''))[:80]!r}")
            i = cas.cursor.get(k, 0)
            cas.cursor[k] = i + 1
            reps = ent['responses_b64']
            return _Resp(base64.b64decode(reps[min(i, len(reps) - 1)]))

        monkeypatch.setattr(urllib.request, 'urlopen', patched)


@pytest.mark.skipif(not (os.path.exists(PDF) and os.path.exists(CASSETTE) and os.path.exists(SUMS)),
                    reason='golden fixture assets not present')
@pytest.mark.skipif(sys.platform != 'darwin',
                    reason='byte-exact replay is bound to the recording platform: the cassette keys '
                           'hash the rendered page images, and PIL/PyMuPDF pixel output differs '
                           'across OS/architecture (see issue #1)')
def test_full_chain_replay_matches_goldens(tmp_path, monkeypatch):
    _Replay(CASSETTE).install(monkeypatch)
    from bazkhan import cli
    out = str(tmp_path / 'book')
    cli.main(['run', PDF, '--out', out, '--stage', STAGES])

    strict = os.environ.get('BAZKHAN_GOLDEN_STRICT') == '1'
    want = {}
    for line in open(SUMS):
        h, rel = line.rstrip('\n').split('  ', 1)
        want[rel] = h
    checked = failed = 0
    for rel, h in want.items():
        if rel == '_pagefiles.json':          # embeds the --out path itself
            continue
        if not strict and not (rel.endswith('.json') or rel.endswith('.html')):
            continue
        p = os.path.join(out, rel)
        checked += 1
        if not os.path.exists(p):
            print(f'MISSING {rel}')
            failed += 1
            continue
        got = hashlib.sha256(open(p, 'rb').read()).hexdigest()
        if got != h:
            print(f'DIFF    {rel}')
            failed += 1
    assert checked > 10, 'golden manifest unexpectedly small'
    assert failed == 0, f'{failed}/{checked} golden files differ'
