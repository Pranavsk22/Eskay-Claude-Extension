# Eskay v3 ML Workspace (`ml/`)

> **Owner:** Sandosh (MacBook M5 Pro — Apple Silicon MPS) — Tickets `ESK-003` through `ESK-010`.
> **Dev-Only Policy (`FR-EVL-4`):** Nothing in `ml/` may be bundled into the distributed `eskay.zip` browser extension.

---

## Directory Plan
- `scripts/` — Reproducible corpus collection, split generation, local Qwen3 distillation (plus the historical ESK-004 Claude path), quality filtering, training, and ONNX/INT8 export scripts.
- `prompts/` — Versioned teacher distillation prompt templates (`teacher_distill_v1.txt`).
- `src/` — Constrained decoding implementation (`constrained_decoder.py`).
- `data/` — Processed `train.jsonl`, `dev.jsonl`, and strictly disjoint `test_frozen.jsonl` (raw intermediate dumps stay gitignored under `ml/data/raw/`).
- `reports/` — Pilot audit, backbone latency benchmark, gate dev metrics, constrained ablation, and quantization benchmark reports.
- `tests/` — Offline pytest suites (`pytest ml/tests`).

## Environment Rules
1. Use Apple Silicon MPS when available (`torch.backends.mps.is_available()`), falling back cleanly to CUDA/CPU.
2. ESK-004's Anthropic key stays only in `.env`; ESK-005's local Qwen3.5 flow must not load or use it.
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
.venv/bin/python -m ml.scripts.filter_distilled \
  --input ml/data/raw/teacher_checkpoint.jsonl \
  --output ml/data/raw/teacher_filtered.jsonl \
  --quarantine ml/data/raw/filter_rejected.jsonl
.venv/bin/python -m pytest ml/tests/test_distill_filter.py
```

The filter exits non-zero if its pass rate is below 95%. Review its accepted
and rejected JSONL outputs before writing the manual pilot audit.
The historical ESK-004 distiller disables thinking, caches the fixed system
prompt, and budgets against conservative per-request token bounds.

## ESK-005 Full Corpus Preparation

The source splits contain 7,390 training and 760 development records. The
frozen test split is excluded from distillation and training; both the
distiller and training-preparation script check for ID leakage, while the
preparation script also checks for >=80% trigram-similarity leaks.

ESK-005 uses only a local Apache-2.0 Qwen model. The local backend
uses Ollama's localhost OpenAI-compatible endpoint, requests JSON mode, appends
Qwen3's `/no_think` switch to each user turn, and keeps the fixed system prompt
as the first message for prefix reuse. Per-record JSONL writes are fsynced for
safe pause/resume. The endpoint must be loopback; the code never sends prompts
to a remote host or loads the Anthropic key.

The Qwen3-8B pilot is retained in its own checkpoint and is not mixed with the
selected Qwen3.5-4B corpus. The default `qwen3.5:9b` artifact is NVFP4 and caused system memory to fall to
7% free during a short run; its two valid smoke records remain isolated. The
separate `qwen3.5:9b-q4_K_M` variant loaded at 5.0 GB and left 32% free, but
its one-record check took 358 seconds and produced no accepted record. Neither
9B variant has passed the required fresh pilot. For the pilot, use the
installed `qwen3.5:4b` NVFP4 model in its own checkpoint; its smoke record
passed filtering in 77.18 seconds and left 43% system memory free while loaded.
The first three checkpoint records all pass filtering; their initial model
responses used `#` rather than canonical `##` section headings, so retries
corrected them. The local distiller now canonicalizes only exact configured
section labels written as H1 before applying the unchanged strict validator.
Do not scale to 6,000 until the 300-row sample is reviewed.
Use single-request inference on the 16-GiB M5 Pro; a two-request
benchmark caused memory pressure and did not improve throughput.

On the 16-GiB M5 Pro, the initial Qwen3-14B probe loaded at
9.6 GB, left only 12% system-wide memory free, and Ollama truncated the fixed
5,079-token prompt at its default 4,096-token context. The 8B model is 5.2 GB,
leaving room for a larger context. Start Ollama with
`OLLAMA_CONTEXT_LENGTH=12288` so the full prompt plus generated JSON fits.
Verify the model license and exact digest locally; model IDs and quantizations
can change. The selected pilot model is [Apache-2.0 Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B),
available through [Ollama](https://ollama.com/library/qwen3.5:4b).
Apache-2.0 applies to the model artifact and does not automatically license
generated outputs; preserve the source license and record provenance.

Start Ollama with the required context before running the distiller:

```sh
OLLAMA_CONTEXT_LENGTH=12288 \
  "$HOME/Applications/Ollama.app/Contents/Resources/ollama" serve
```

Run offline tests before installing the model or making any inference request:

```sh
.venv/bin/python -m pytest ml/tests
```

The balanced 300-record Qwen3.5-4B NVFP4 train+dev pilot uses paths separate
from both 9B smoke checkpoints and the historical Qwen3-8B checkpoint:

```sh
.venv/bin/python -m ml.scripts.distill_teacher \
  --provider local_openai \
  --input ml/data/train.jsonl \
  --dev-input ml/data/dev.jsonl \
  --model qwen3.5:4b \
  --quantization nvfp4 \
  --limit 300 \
  --output ml/data/distilled_qwen35_4b_nvfp4.jsonl \
  --quarantine ml/data/raw/qwen35_4b_nvfp4_quarantine.jsonl \
  --usage-ledger ml/data/raw/qwen35_4b_nvfp4_usage.jsonl
.venv/bin/python -m ml.scripts.filter_distilled \
  --input ml/data/distilled_qwen35_4b_nvfp4.jsonl \
  --output ml/data/distilled_qwen35_4b_nvfp4_filtered.jsonl \
  --quarantine ml/data/raw/qwen35_4b_nvfp4_filter_rejected.jsonl \
  --expected-count 300 \
  --min-pass-rate 0.95
```

Invalid teacher responses are separately quarantined in
`ml/data/raw/qwen35_4b_nvfp4_quarantine.jsonl`. Filtering must reach >=95%. Report
measured seconds per record and show a 15-record spot-check to Sandosh.
**Do not scale to 6,000 records until this new-model sample is reviewed.**

After explicit approval of the Qwen3.5-4B pilot sample, resume its checkpoint
with the balanced 6,000-row target:

```sh
.venv/bin/python -m ml.scripts.distill_teacher \
  --provider local_openai \
  --input ml/data/train.jsonl \
  --dev-input ml/data/dev.jsonl \
  --model qwen3.5:4b \
  --quantization nvfp4 \
  --limit 6000 \
  --output ml/data/distilled_qwen35_4b_nvfp4.jsonl \
  --quarantine ml/data/raw/qwen35_4b_nvfp4_quarantine.jsonl \
  --usage-ledger ml/data/raw/qwen35_4b_nvfp4_usage.jsonl
.venv/bin/python -m ml.scripts.filter_distilled \
  --input ml/data/distilled_qwen35_4b_nvfp4.jsonl \
  --output ml/data/distilled_qwen35_4b_nvfp4_filtered.jsonl \
  --quarantine ml/data/raw/qwen35_4b_nvfp4_filter_rejected.jsonl \
  --expected-count 6000
.venv/bin/python -m ml.scripts.prepare_training_splits \
  --teacher-input ml/data/distilled_qwen35_4b_nvfp4_filtered.jsonl \
  --raw-teacher-input ml/data/distilled_qwen35_4b_nvfp4.jsonl \
  --filter-rejections ml/data/raw/qwen35_4b_nvfp4_filter_rejected.jsonl
```

The training-split script defaults to Qwen3-8B accepted and raw files; pass
explicit Qwen3.5-4B paths as above. It
rejects records without consistent local Qwen-family/Apache-2.0/zero-cost
provenance, including legacy Claude rows. The blinded dev ambiguity review template can be prepared
without any model calls:

```sh
.venv/bin/python -m ml.scripts.prepare_training_splits --review-template-only
```

`prepare_training_splits.py` enforces at least 6,000 accepted examples after
domain balancing, validates every teacher label and expansion against
`schemas.v1.json`, emits `train_tasks.jsonl` and `dev_tasks.jsonl` under the
ignored `ml/data/interim/` directory, and writes summary counts/checksums to
`ml/reports/esk005_dataset_summary.json`. It also prepares a 5% quality
spot-check template and a blinded, 150-example dev ambiguity-review template.
For the quality review, fill each `human_review` check, add reviewer names, set
`review_status` to `verified`, and pass the completed file with
`--spot-check-review`. For the ambiguity review, fill `human_is_ambiguous` and
`human_missing_high_impact_slots`, add a reviewer, set `review_status` to
`verified`, and save the complete set as `ml/data/dev_ambiguity_human.jsonl`.
The templates remain pending until reviewers complete them; the script will
not misrepresent pending labels as human-verified.

The full run and manual-review deliverables are not complete until at least
6,000 validated Qwen3 records are available and the resulting audit templates
have been reviewed.
