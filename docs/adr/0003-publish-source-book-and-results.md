# 0003 — Publish the source book and its restored result

## Status
Accepted (2026-07-22)

## Context
The development book — راهنمای تاریخ شاهنشاهی ایران (Guide to the Imperial History of Iran,
310 pp, 1346 š / 1967) — is the only real-world validation corpus the project has, and a
live demo is the strongest possible README. Its copyright status is gray: Iranian law is
life+50 and Iran is not party to the Berne Convention, so enforcement against foreign
distribution is unlikely but the work is not cleanly public domain. The alternative (a
pre-1946 public-domain lithograph as demo corpus) was considered and rejected by the owner.

## Decision
The public repo **includes the source PDF (~7 MB) and the restored results**: a small
sample viewer in-repo, the full built viewer as a GitHub Release asset, and a live GitHub
Pages demo. Intermediate artifacts (high-res masters, per-run layout JSONs, benchmark
outputs) stay in the private archive. The repo carries a short "historical document, no
license claimed on the book content" notice.

## Consequences
- Visitors can try the skill and browse the finished book with zero setup — the project's
  best marketing asset.
- A takedown request, however unlikely, would remove the demo but not the code; the risk is
  accepted by the project owner.
- Test fixtures may reference the book freely, since the content ships anyway.
