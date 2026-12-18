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

## ESK-003 Corpus Setup

Create the isolated environment and install the pinned-compatible toolchain:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r ml/requirements.txt
.venv/bin/python -m ml.scripts.check_env --require-mps
```

The collector accepts JSONL inputs with `raw_input`, `domain_id`, `source_id`,
and `license` fields. `--generate-per-domain` produces original synthetic
examples under CC0-1.0; it does not fetch or silently mix in third-party text.
Use documented, license-verified JSONL sources with `--input` when available.
The committed starter corpus is synthetic because no external corpus license
has yet been reviewed. To recreate it and its stratified splits:

```sh
.venv/bin/python -m ml.scripts.collect_corpus --generate-per-domain 1800
.venv/bin/python -m ml.scripts.split_dataset
.venv/bin/python -m pytest ml/tests/test_corpus_pipeline.py
```

`test_frozen.jsonl` is generated only by the split step; do not use it for model
training, threshold calibration, or hyperparameter selection. The generated
corpus is balanced across every enabled schema domain and the synthetic
ambiguity labels are balanced within each domain.

## ESK-004 Teacher Pilot

Add `ANTHROPIC_API_KEY` to the ignored repository-root `.env` file locally;
never commit or paste the key into chat. Before a paid run, verify the current
model pricing and use an explicit budget cap. The default input is
`ml/data/train.jsonl`; the distiller refuses an input named `test_frozen`.
The checkpoint and per-request usage ledger make successful and quarantined
requests resumable and keep their billed costs in the budget total.

Run a balanced 300-record pilot, then validate the checkpoint:

```sh
.venv/bin/python -m ml.scripts.distill_teacher \
  --model claude-haiku-5-5 --limit 300 --max-cost-usd 2.00
.venv/bin/python -m ml.scripts.filter_distilled
.venv/bin/python -m pytest ml/tests/test_distill_filter.py
```

The filter exits non-zero if its pass rate is below 95%. Review its accepted
and rejected JSONL outputs before writing the manual pilot audit.
The distiller disables thinking, caches the fixed system prompt, and budgets
against conservative per-request token bounds. For the larger ESK-005 corpus,
`--use-batch` enables the resumable asynchronous Message Batches API.
