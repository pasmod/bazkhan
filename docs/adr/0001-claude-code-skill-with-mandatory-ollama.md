# 0001 — Bazkhan is a Claude Code skill with a mandatory Ollama endpoint

## Status
Accepted (2026-07-22)

## Context
The product vision is "run a skill in Claude, give it a Farsi PDF, get a restored HTML book."
A skill can execute in two worlds: claude.ai's sandbox (PDF upload works, but no Ollama, no
GPU — Claude would have to do all OCR itself, burning heavy quota per book) or Claude Code on
the user's machine (local models do the bulk for near-zero marginal cost, but the user must
run Ollama with ~40 GB of models).

## Decision
Bazkhan targets **Claude Code only**. The user must configure an **Ollama endpoint**
(`OLLAMA_HOST`, default `http://localhost:11434`) hosting the required models. If the
endpoint or models are missing, the skill fails immediately with the exact fix commands —
there is **no** degraded Claude-only fallback mode.

## Consequences
- The validated local pipeline remains the engine; Claude quota is spent only on escalation.
- claude.ai web users are explicitly out of scope; the README says so up front.
- Setup documentation (Ollama install, model pulls, endpoint config) is a first-class
  deliverable, since it is the only gate between a new user and a working system.
