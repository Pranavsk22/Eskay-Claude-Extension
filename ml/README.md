# Eskay v3 ML Workspace (`ml/`)

> **Owner:** Sandosh (MacBook M5 Pro — Apple Silicon MPS) — Tickets `ESK-003` through `ESK-010`.
> **Dev-Only Policy (`FR-EVL-4`):** Nothing in `ml/` may be bundled into the distributed `eskay.zip` browser extension.

---

## Directory Plan
- `scripts/` — Reproducible corpus collection, split generation, Claude teacher distillation, quality filtering, training, and ONNX/INT8 export scripts.
- `prompts/` — Versioned teacher distillation prompt templates (`teacher_distill_v1.txt`).
- `src/` — Constrained decoding implementation (`constrained_decoder.py`).
- `data/` — Processed `train.jsonl`, `dev.jsonl`, and strictly disjoint `test_frozen.jsonl` (raw intermediate dumps stay gitignored under `ml/data/raw/`).
- `reports/` — Pilot audit, backbone latency benchmark, gate dev metrics, constrained ablation, and quantization benchmark reports.
- `tests/` — Offline pytest suites (`pytest ml/tests`).

## Environment Rules
1. Use Apple Silicon MPS when available (`torch.backends.mps.is_available()`), falling back cleanly to CUDA/CPU.
2. Store `ANTHROPIC_API_KEY` only in `.env` (never committed).
3. Never use `ml/data/test_frozen.jsonl` for training, threshold calibration, or hyperparameter selection.
4. Keep schemas aligned with `../schemas/schemas.v1.json` and tensor/formatting specs aligned with `../Docs/INFERENCE_CONTRACT.md`.
