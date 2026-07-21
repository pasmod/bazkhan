"""Ollama endpoint + shared text-model call and LLM-response parse helpers.

The endpoint comes from OLLAMA_HOST (default http://localhost:11434, ADR-0001). Image-call
helpers stay in their stage modules: each stage builds its request body verbatim (body
key order is part of the golden-test contract)."""
import json
import os
import re
import urllib.request


def _endpoint():
    host = os.environ.get('OLLAMA_HOST', 'http://localhost:11434')
    if not host.startswith('http'):
        host = 'http://' + host
    return host.rstrip('/') + '/api/generate'


OLLAMA = _endpoint()


def _ollama_text(model, prompt):
    """Text-only generation. Thinking models emit an EMPTY response unless thinking is
    disabled — hence /no_think for qwen3:* and think:false for qwen3*/gemma4* (GOTCHA)."""
    p = ('/no_think\n' + prompt) if model.startswith('qwen3') else prompt
    body = {'model': model, 'prompt': p, 'stream': False, 'options': {'temperature': 0, 'num_ctx': 12000, 'num_predict': 5000}}
    if model.startswith('qwen3') or model.startswith('gemma4'):
        body['think'] = False
    data = json.dumps(body).encode()
    req = urllib.request.Request(OLLAMA, data=data, headers={'Content-Type': 'application/json'})
    return json.loads(urllib.request.urlopen(req, timeout=2400).read()).get('response', '')


def _parse_arr(r):
    """First [...] JSON array in a model response (tolerates ``` fences), else None."""
    r = re.sub(r'^```\w*', '', r.strip())
    r = re.sub(r'```$', '', r.strip())
    s, e = r.find('['), r.rfind(']')
    if s < 0 or e < 0:
        return None
    try:
        return json.loads(r[s:e + 1])
    except Exception:
        return None


def _parse_obj(r):
    """First {...} JSON object in a model response (tolerates ``` fences), else None."""
    r = re.sub(r'^```\w*', '', str(r).strip())
    r = re.sub(r'```$', '', r.strip())
    s, e = r.find('{'), r.rfind('}')
    if s < 0 or e < 0:
        return None
    try:
        return json.loads(r[s:e + 1])
    except Exception:
        return None


def run_pages(manifest, fn, jobs=1):
    """Run a per-page stage body over the manifest. jobs=1 keeps the exact sequential
    behavior; jobs>1 processes pages concurrently (each page's Ollama call is independent
    and each page writes only its own layout JSON). Needs the server started with
    OLLAMA_NUM_PARALLEL >= jobs to actually overlap."""
    if jobs and jobs > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=jobs) as ex:
            return list(ex.map(fn, manifest))
    return [fn(m) for m in manifest]
