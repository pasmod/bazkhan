#!/usr/bin/env python3
"""
Run a small local Hugging Face OCR/VLM bakeoff on selected book pages.

This is intentionally separate from bookpipe.py: it is for model trials only, not the production
pipeline. Outputs land in eval/hf_ocr/<model-slug>/<page-id>.txt plus metadata.

Examples:
  PY=python3   # your Python with torch/mlx installed
  $PY scripts/hf_ocr_trial.py datalab-to/surya-ocr-2 --ids 0001r,0005l,0016r --out eval/hf_ocr
  $PY scripts/hf_ocr_trial.py jwindle47/chandra-ocr-2-8bit-mlx --engine mlx --ids 0001r
"""
import argparse, json, os, re, shutil, time
from pathlib import Path

from PIL import Image
Image.MAX_IMAGE_PIXELS = None

DEFAULT_IDS = "0001r,0005l,0016r,0032r,0050l"
DEFAULT_PROMPT = (
    "Parse this scanned page from an old Persian/Farsi book. Preserve the natural reading order, "
    "Persian text, Persian digits, headings, tables, captions, and page numbers. Do not translate. "
    "Return clean Markdown only."
)
PATCH_VERSION = "processor-patch-v2"

def slug(s):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s).strip("_")

def patchable_token_name(tok, i):
    name = re.sub(r"[^A-Za-z0-9_]+", "_", str(tok).strip("<>|"))
    name = re.sub(r"_+", "_", name).strip("_").lower()
    return name or f"extra_token_{i}"

def patched_snapshot(model_id, root):
    """Copy a HF snapshot as symlinks and patch small processor metadata incompatibilities
    in our eval cache. The model weights remain untouched."""
    from huggingface_hub import snapshot_download
    src = Path(snapshot_download(model_id))
    dst = Path(root) / "_patched" / slug(model_id)
    marker = dst / ".patched_from"
    patch_id = f"{src}\n{PATCH_VERSION}"
    if marker.exists() and marker.read_text() == patch_id:
        return str(dst)
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    for path in src.rglob("*"):
        rel = path.relative_to(src)
        target = dst / rel
        if path.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(path.resolve(), target)
    tok_cfg = dst / "tokenizer_config.json"
    if tok_cfg.exists():
        data = json.loads(tok_cfg.read_text(encoding="utf-8"))
        extra = data.get("extra_special_tokens")
        if isinstance(extra, list):
            data["extra_special_tokens"] = {
                patchable_token_name(tok, i): tok for i, tok in enumerate(extra)
            }
            tok_cfg.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    pre_cfg = dst / "preprocessor_config.json"
    if pre_cfg.exists():
        data = json.loads(pre_cfg.read_text(encoding="utf-8"))
        typ = data.get("image_processor_type")
        if isinstance(typ, str) and typ.endswith("Fast"):
            data["image_processor_type"] = typ.removesuffix("Fast")
            pre_cfg.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    marker.write_text(patch_id, encoding="utf-8")
    return str(dst)

def choose_device(name):
    import torch
    if name != "auto":
        return name
    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"

def choose_dtype(device, name):
    import torch
    if name == "float32":
        return torch.float32
    if name == "float16":
        return torch.float16
    if name == "bfloat16":
        return torch.bfloat16
    if device == "cuda":
        return torch.bfloat16
    if device == "mps":
        return torch.float16
    return torch.float32

def move_inputs(inputs, device):
    if hasattr(inputs, "to"):
        return inputs.to(device)
    return {k: (v.to(device) if hasattr(v, "to") else v) for k, v in inputs.items()}

def build_messages(image, prompt):
    return [{
        "role": "user",
        "content": [
            {"type": "image", "image": image},
            {"type": "text", "text": prompt},
        ],
    }]

def prepare_inputs(processor, image, prompt, device):
    messages = build_messages(image, prompt)
    text = processor.apply_chat_template(
        messages,
        add_generation_prompt=True,
        tokenize=False,
    )
    try:
        inputs = processor(text=[text], images=[image], return_tensors="pt", padding=True)
    except TypeError:
        inputs = processor(text=[text], images=image, return_tensors="pt", padding=True)
    return move_inputs(inputs, device)

def load_generic(model_id, device, dtype, out_root, patch_tokenizer):
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor
    model_path = patched_snapshot(model_id, out_root) if patch_tokenizer else model_id
    processor = AutoProcessor.from_pretrained(model_path, trust_remote_code=True)
    try:
        model = AutoModelForImageTextToText.from_pretrained(
            model_path,
            torch_dtype=dtype,
            trust_remote_code=True,
            low_cpu_mem_usage=True,
        )
    except TypeError:
        model = AutoModelForImageTextToText.from_pretrained(
            model_path,
            dtype=dtype,
            trust_remote_code=True,
            low_cpu_mem_usage=True,
        )
    model.eval()
    model.to(device)
    return processor, model

def decode_output(processor, inputs, outputs):
    in_len = inputs["input_ids"].shape[-1] if "input_ids" in inputs else 0
    gen = outputs[0][in_len:] if in_len else outputs[0]
    try:
        return processor.decode(gen, skip_special_tokens=True, clean_up_tokenization_spaces=False).strip()
    except TypeError:
        return processor.decode(gen, skip_special_tokens=True).strip()

def run_generic(model_id, images, prompt, device, dtype, max_new_tokens, out_root, patch_tokenizer):
    import torch
    processor, model = load_generic(model_id, device, dtype, out_root, patch_tokenizer)
    results = []
    for pid, path in images:
        image = Image.open(path).convert("RGB")
        inputs = prepare_inputs(processor, image, prompt, device)
        t = time.time()
        with torch.inference_mode():
            outputs = model.generate(
                **inputs,
                max_new_tokens=max_new_tokens,
                do_sample=False,
            )
        text = decode_output(processor, inputs, outputs)
        results.append((pid, text, time.time() - t))
    return results

def mlx_text(result):
    text = getattr(result, "text", None)
    return (text if text is not None else str(result)).strip()

def run_mlx(model_id, images, prompt, max_new_tokens, out_root, patch_configs):
    from mlx_vlm import load, generate
    from mlx_vlm.prompt_utils import apply_chat_template
    from mlx_vlm.utils import load_config
    from transformers import AutoImageProcessor

    model_path = patched_snapshot(model_id, out_root) if patch_configs else model_id
    model, processor = load(model_path)
    config = load_config(model_path)
    try:
        processor.image_processor = AutoImageProcessor.from_pretrained(model_path, use_fast=False)
    except Exception as exc:
        print(f"warning: could not replace MLX image processor with slow processor: {exc}")
    results = []
    for pid, path in images:
        formatted = apply_chat_template(processor, config, prompt, num_images=1)
        t = time.time()
        result = generate(
            model,
            processor,
            formatted,
            [str(path)],
            max_tokens=max_new_tokens,
            verbose=False,
        )
        results.append((pid, mlx_text(result), time.time() - t))
    return results

def page_images(base, ids):
    imgs = []
    for pid in ids:
        path = Path(base) / "units" / f"{pid}.png"
        if not path.exists():
            raise FileNotFoundError(path)
        imgs.append((pid, path))
    return imgs

def final_prompt(prompt, no_think):
    if no_think and not prompt.lstrip().startswith("/no_think"):
        return "/no_think\n" + prompt
    return prompt

def main():
    ap = argparse.ArgumentParser(description="Trial a HF OCR/VLM model on selected Persian book pages")
    ap.add_argument("model", help="Hugging Face model id")
    ap.add_argument("--book-out", default="book_full", help="bookpipe output directory with units/*.png")
    ap.add_argument("--ids", default=DEFAULT_IDS, help="comma-separated page ids")
    ap.add_argument("--out", default="eval/hf_ocr")
    ap.add_argument("--prompt", default=DEFAULT_PROMPT)
    ap.add_argument("--device", default="auto", help="auto|mps|cuda|cpu")
    ap.add_argument("--dtype", default="auto", help="auto|float32|float16|bfloat16")
    ap.add_argument("--engine", default="auto", choices=["auto", "generic", "mlx"],
                    help="generic=Transformers AutoModel; mlx=mlx-vlm; auto chooses mlx for *mlx* model ids")
    ap.add_argument("--max-new-tokens", type=int, default=3500)
    ap.add_argument("--no-think", action="store_true",
                    help="prefix the prompt with /no_think for Qwen-style thinking models")
    ap.add_argument("--no-patch-tokenizer", action="store_true",
                    help="disable the local tokenizer_config compatibility patch")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args()

    args.prompt = final_prompt(args.prompt, args.no_think)
    ids = [x.strip() for x in args.ids.split(",") if x.strip()]
    out_dir = Path(args.out) / slug(args.model)
    out_dir.mkdir(parents=True, exist_ok=True)
    todo = []
    for item in page_images(args.book_out, ids):
        pid, _ = item
        if args.overwrite or not (out_dir / f"{pid}.txt").exists():
            todo.append(item)
    if not todo:
        print(f"all outputs already exist in {out_dir}")
        return

    engine = args.engine
    if engine == "auto":
        engine = "mlx" if "mlx" in args.model.lower() else "generic"
    device = choose_device(args.device) if engine == "generic" else "metal"
    dtype = choose_dtype(device, args.dtype) if engine == "generic" else "mlx"
    print(f"model={args.model} engine={engine} device={device} dtype={dtype} pages={','.join(pid for pid,_ in todo)}")
    t0 = time.time()
    if engine == "mlx":
        results = run_mlx(
            args.model, todo, args.prompt, args.max_new_tokens,
            args.out, not args.no_patch_tokenizer,
        )
    else:
        results = run_generic(
            args.model, todo, args.prompt, device, dtype, args.max_new_tokens,
            args.out, not args.no_patch_tokenizer,
        )
    for pid, text, sec in results:
        (out_dir / f"{pid}.txt").write_text(text, encoding="utf-8")
        meta = {
            "model": args.model,
            "id": pid,
            "seconds": round(sec, 2),
            "prompt": args.prompt,
            "engine": engine,
            "device": device,
            "dtype": str(dtype),
            "chars": len(text),
        }
        (out_dir / f"{pid}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  {pid}: {sec:.1f}s {len(text)} chars -> {out_dir / (pid + '.txt')}")
    print(f"done in {time.time() - t0:.1f}s -> {out_dir}")

if __name__ == "__main__":
    main()
