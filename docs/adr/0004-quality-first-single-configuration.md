# 0004 — One configuration: the best one. No small-model accommodation

## Status
Accepted (2026-07-22)

## Context
The validated chain needs `qwen3-vl:32b-instruct` + `gemma3:27b` (~40 GB of weights,
realistically a 48 GB+ Apple Silicon machine or equivalent GPU). Most open-source tools
chase low-end hardware with smaller-model fallbacks; every such fallback here would ship an
**unvalidated** quality level on a task (degraded Persian print) where small models were
measured to fail badly, and would multiply setup paths, docs, and failure modes.

## Decision
v1 supports **exactly one configuration** — the best validated chain, all quality stages on,
Claude escalation on. Hardware requirements are stated bluntly in the README ("this will
not work on smaller machines") rather than negotiated. `--engine surya` remains in the code
as a documented advanced option; `--model` remains for experimenters, explicitly
unsupported. No Docker (compute lives in host Ollama; Metal has no container path);
environment is `pyproject.toml` + `uv`.

## Consequences
- Users below the hardware floor are turned away at the README, not after a 2-hour failure.
- Support surface stays small: one chain, one set of numbers, one truth about quality.
- A future validated small-model chain would be a new benchmark round + its own decision,
  not a silent flag.
