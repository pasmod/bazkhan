# 0002 — Hybrid architecture: local chain for bulk, Claude escalation for hard blocks

## Status
Accepted (2026-07-22)

## Context
The project began fully local ("no commercial models in the pipeline"). Experiments showed
the ceiling of local models on degraded Persian print: word-level agreement with the best
reference reading was ~0.18 on hard blocks. A 24-block A/B (2026-07-21) showed Claude
Sonnet-tier reaches ~0.75 agreement with the best model (Fable) on those same blocks — and
reads stylized calligraphy no local model can — while Haiku-tier is unusable (~0.08).
Reading every block with Claude would be slow and quota-hungry; the local chain already
knows which blocks it is unsure about (gate verdicts, suspect words, stylized types).

## Decision
The production flow is **hybrid and tiered**: the local chain reads everything and flags
uncertainty; flagged blocks are **escalated by default** to Claude inside the skill session
(Sonnet-tier for the bulk, the best available model for the residue it can't settle).
Escalated readings are stored as a separate field (`ftext`) with top display priority; raw
OCR is never overwritten. Sample Mode is the cost-control valve — there is no separate
"disable escalation" question in the flow.

## Consequences
- Output quality is defined by the combination, not by either engine alone.
- Escalation consumes the user's Claude subscription; the skill states this honestly when
  the user chooses Whole Book.
- The original "fully local" claim is retired; the honest claim is "local-first, Claude-polished."
- All escalated text is auditable: raw, corrected, and escalated readings coexist per block.
