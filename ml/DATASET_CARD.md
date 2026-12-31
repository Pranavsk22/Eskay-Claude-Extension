# Eskay v3 Qwen3 Distillation Dataset Card

**Status:** Generation and automated validation are complete for the **6,000-row
staged v2.0 Qwen3.5-4B NVFP4** corpus (`6,000 / 6,000` accepted, `0` rejected,
`100.0%` filter pass rate, `0` test leakage). Domain-balanced training splits
(`5,090` balanced records: `4,590` train + `500` dev) are materialized under
`ml/data/interim/`. Final sign-off awaits human completion of the pending 5%
quality spot-check (`300` rows) and the blinded `150`-row dev ambiguity review.
Historical Qwen3-8B, Qwen3.5-9B, ESK-004 Claude, and v1.0/v1.1/v1.2 Qwen3.5-4B
artifacts are preserved separately and are not mixed into this dataset.

## Intended Use

This dataset is intended for training and development of Eskay v3's domain
classifier, ambiguity scorer, clarifying-question generator, and
schema-guided expansion model. `ml/data/test_frozen.jsonl` is reserved for
final evaluation and must not be used for generation, training, calibration,
or model selection; it is read only by explicit leakage guards.

## Source Corpus

The source corpus contains first-party synthetic examples generated from
Eskay templates. It contains no scraped or third-party text. The source
manifest identifies the source as `eskay_synthetic_prompts_v1`, licensed
`CC0-1.0`. Source inputs and their declared licenses are recorded in
`ml/data/sources_manifest.json`.

The corpus collector does not independently verify third-party license terms;
future externally sourced data must have its provenance and license reviewed
before inclusion.

| Domain | Train | Dev | Frozen test | Source ambiguous | Source clear |
|---|---:|---:|---:|---:|---:|
| `creative_concept` | 1,478 | 152 | 60 | 845 | 845 |
| `generic` | 1,478 | 152 | 60 | 845 | 845 |
| `marketing_content` | 1,478 | 152 | 60 | 845 | 845 |
| `research_framing` | 1,478 | 152 | 60 | 845 | 845 |
| `software_requirements` | 1,478 | 152 | 60 | 845 | 845 |
| **Total** | **7,390** | **760** | **300** | **4,225** | **4,225** |

The source columns are generator counts, not teacher or human labels. The
completed Qwen3 pilot's teacher labels are measured separately below; they
must not be interpreted as human-verified ground truth.

## Teacher Provenance and Clean-Room Policy

The initial local Ollama pilot used `qwen3:8b` (Qwen3-8B, Q4_K_M
quantization). Its downloaded model size was
5,225,388,164 bytes and its exact digest was
`sha256:500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41`.
The 14B Q4_K_M artifact was tested first; it
loaded at 9.6 GB on the 16-GiB machine, left only 12% system-wide memory free,
and Ollama truncated the 5,079-token fixed prompt at its default 4,096-token
context. That request was quarantined and did not produce an accepted
checkpoint. The smaller 8B Q4_K_M artifact is 5.2 GB and was run with a
12,288-token context to preserve the full prompt and output headroom.

The previously tested Qwen3-8B model card's `LICENSE` file declares
[Apache License 2.0](https://huggingface.co/Qwen/Qwen3-8B); the
Ollama artifact is documented at
[ollama.com/library/qwen3:8b](https://ollama.com/library/qwen3:8b). The
user initially selected Qwen3.5-9B for a fresh pilot, then selected 4B after
the larger variants failed memory/validation checks. Its model card and upstream
license declare Apache License 2.0:
[model card](https://huggingface.co/Qwen/Qwen3.5-9B),
[license](https://huggingface.co/Qwen/Qwen3.5-9B/raw/main/LICENSE),
[Ollama listing](https://ollama.com/library/qwen3.5:9b). the default local
`qwen3.5:9b` artifact reports NVFP4 quantization, 7,639,229,431 bytes, and
digest `sha256:d63f830f28d515fefea546f213fca7a75e9dd5176ef51a6deabc952d1c99a911`.
It runs with Ollama's MLX runner and a 12,288-token context; the model occupied
7.6 GB and left 18% system-wide memory free during the first smoke test. During
the short resumed run, free memory fell to 7%, so generation was stopped and
the model unloaded; free memory recovered to 30%. Both durable records passed
filtering (2/2); the first completed in 63.42 seconds. This is preliminary
throughput only, not a quality result. The separate official
`qwen3.5:9b-q4_K_M` variant has digest
`sha256:56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90`,
6,550,825,550 bytes, and Q4_K_M weights with a BF16 vision projector. It ran
with the llama.cpp runner at a 12,288-token context, occupied 5.0 GB, and left
32% system-wide memory free. Its one-record attempt took 357.88 seconds and
produced no accepted record: the first response had no message content and the
retry failed the required distinct-expansion check. The model was unloaded
afterward, restoring 30% free memory.
Qwen3-8B and Qwen3.5-9B outputs must not be mixed; they use separate
checkpoints and provenance. Different quantizations also use separate
checkpoints and provenance. The installed `qwen3.5:4b` artifact reports
NVFP4, 3,973,305,013 bytes, and digest
`sha256:7f3251fa6878a78a606bcb3c074283306e5ad2ea411a7774a9dd98a4bc7f2d13`.
It runs with the MLX runner at a 12,288-token context; it occupied 4.4 GB and
left 43% system-wide memory free during the one-record smoke test (50% free
afterward). The record passed filtering (1/1) in 77.18 seconds. This is
preliminary throughput only, not a quality result. The Ollama
distiller corrects only exact configured section labels emitted with a single
Markdown `#` to the required `##` before the unchanged strict validation; all
other structure and content checks remain enforced. The original retry
responses for the first three records are preserved in quarantine, while their
final accepted responses are in the checkpoint.
disk image passed its checksum, code-signature, and Gatekeeper checks.
The local distiller records the verified digest and `cost_usd: 0.0` on every
generated record. Apache-2.0 is the model artifact's license; that fact alone
does not determine the licensing status of generated outputs. Source-record
licenses remain separately recorded.

The 300-row ESK-004 Claude pilot and its legacy checkpoints are excluded from
all ESK-005 student-training inputs. The existing Claude-labeled records are
retained only as historical ESK-004 artifacts and must not be copied,
filtered, or combined into the Qwen3 corpus. ESK-005 performs no Claude API
calls.

## Pilot and Filtering

The historical Qwen3-8B pilot was a balanced 300-record sample drawn only from
`train.jsonl` and `dev.jsonl`. All 300 records passed schema/filter
validation: 300 accepted, 0 rejected, a 100% pass rate against the required
95% threshold. The mean per-record latency was 109.00 seconds (median 97.89);
the sum of accepted-record latencies was 9.08 hours. This is model-run
latency, not wall-clock elapsed time across pauses and retries. The local
usage ledger reports zero cost.

| Domain | Pilot records | Qwen3 ambiguous | Qwen3 clear |
|---|---:|---:|---:|
| `creative_concept` | 57 | 42 | 15 |
| `generic` | 55 | 22 | 33 |
| `marketing_content` | 72 | 51 | 21 |
| `research_framing` | 56 | 56 | 0 |
| `software_requirements` | 60 | 44 | 16 |
| **Total** | **300** | **215** | **85** |

The Qwen3-8B 15-record review sample was a deterministic, domain-stratified sample
(three records per domain; 10 teacher-ambiguous and 5 teacher-clear). The user
reviewed and approved it before full distillation. The
research-framing sample is all ambiguous because that pilot produced no
teacher-clear labels in that domain. It is stored at
`ml/data/raw/qwen3_pilot_review_15.jsonl`. Approval of the pilot sample does
not approve the new Qwen3.5-4B outputs and does not substitute for the later
random 5% full-corpus quality review.

A fresh balanced 300-record Qwen3.5-4B NVFP4 pilot is required because the
teacher changed from the smoke-tested models. It writes only to
`ml/data/distilled_qwen35_4b_nvfp4.jsonl`, with quarantine at
`ml/data/raw/qwen35_4b_nvfp4_quarantine.jsonl`. It is paused at 29/300
checkpoint rows; a partial filter accepted all 29, but the 95% requirement
applies to the complete 300-record pilot. Resume the same checkpoint, then
prepare a new 15-record user review before scaling. The approved full-corpus
target is 6,000 balanced train+dev records.

The historical Qwen3-8B checkpoint is `ml/data/distilled_qwen3.jsonl`. Invalid teacher
responses are written to `ml/data/raw/qwen3_quarantine.jsonl`; schema/filter
rejections are written separately to
`ml/data/raw/qwen3_filter_rejected.jsonl`. The accepted-only file is
`ml/data/distilled_qwen3_filtered.jsonl`. The 300-record pilot had no filter
rejections; teacher-generation retries and invalid responses remain in the
quarantine for traceability.

`ml/scripts/prepare_training_splits.py` accepts only records with local
Qwen3, Apache-2.0 model, zero-cost, and consistent model-digest provenance.
It emits `train_tasks.jsonl` and `dev_tasks.jsonl`, and checks IDs plus
high-similarity overlap against the frozen split.

## Final 6,000-Row Staged v2.0 Run (`qwen3.5:4b`, `nvfp4`)

Following user approval of the 300-record staged v2.0 pilot (`295/300 = 98.33%`
initial pass rate, `0` filter rejections), the full balanced 6,000-record run
completed via `ml/scripts/distill_teacher.py --provider local_openai --local-mode
staged --limit 6000` (prompt version `teacher_distill_qwen3_staged_v2.0`,
`reasoning_effort: "none"`, digest
`sha256:7f3251fa6878a78a606bcb3c074283306e5ad2ea411a7774a9dd98a4bc7f2d13`).
The final 2 quarantined records cleared on retry, yielding `6,000 / 6,000`
accepted records with `0` rejected by `filter_distilled.py`, `0` empty replies,
`0` `slot_check` leaks, `0` `B2B SaaS` boilerplate leaks, and `$0.00` cost
(`16,490` stage calls, `95.14%` first-try stage rate, `10,494,120` input tokens,
`5,315,863` output tokens, `35.5s` mean per-record latency, `59.17h` summed
model latency).

`ml/scripts/prepare_training_splits.py` was run with `--expected-count 6000
--min-records 5090` (keeping the strict 95% filter gate intact; the default
denominator remains `train + dev = 8,150` when `--expected-count` is omitted).
Source domains are balanced at `1,200` per domain (`train`: `5,432`, `dev`:
`568`); predicted `domain_id` agrees with `source_domain_id` on `5,427 / 6,000`
(`90.45%`). Balancing by teacher-predicted `domain_id` retains `5,090` records
(`4,590` train + `500` dev, dropping `842` train + `68` dev):

| Domain | Train (balanced) | Train ambig / clear | Dev (balanced) | Dev ambig / clear |
|---|---:|---:|---:|---:|
| `creative_concept` | 918 | 723 / 195 (`78.8%`) | 100 | 84 / 16 (`84.0%`) |
| `generic` | 918 | 312 / 606 (`34.0%`) | 100 | 26 / 74 (`26.0%`) |
| `marketing_content` | 918 | 524 / 394 (`57.1%`) | 100 | 57 / 43 (`57.0%`) |
| `research_framing` | 918 | 463 / 455 (`50.4%`) | 100 | 50 / 50 (`50.0%`) |
| `software_requirements` | 918 | 703 / 215 (`76.6%`) | 100 | 79 / 21 (`79.0%`) |
| **Total** | **4,590** | **2,725 / 1,865 (`59.4%`)** | **500** | **296 / 204 (`59.2%`)** |

Materialized task-formatted training examples (`ml/data/interim/`):

| Task | `train_tasks.jsonl` | `dev_tasks.jsonl` |
|---|---:|---:|
| `domain_classification` | 4,590 | 500 |
| `ambiguity_scoring` | 4,590 | 500 |
| `clarifying_question` | 2,725 | 296 |
| `schema_expansion` | 7,315 | 796 |
| **Total** | **19,220** | **2,092** |

## Human Review

The historical Qwen3-8B 15-record sample was reviewed and approved on
2026-12-23, and the staged v2.0 Qwen3.5-4B NVFP4 15-record pilot sample
(`ml/data/raw/qwen35_4b_nvfp4_staged_pilot_review_15.jsonl`) was reviewed and
approved prior to scaling.

The following post-generation human-review deliverables are prepared and
**pending** human annotation (no human-verified labels are fabricated):

- **5% quality spot-check (`300` rows):**
  `ml/data/interim/spot_check_review_template.jsonl` (pass completed file with
  `--spot-check-review`).
- **Blinded dev ambiguity benchmark (`150` rows):**
  `ml/data/interim/dev_ambiguity_review_template.jsonl` (save verified labels to
  `ml/data/dev_ambiguity_human.jsonl` for ESK-007).

## PII and Privacy

Source inputs are synthetic and are passed through the corpus collector's PII
scrubber for email addresses, phone numbers, usernames, and recognized API
token patterns. The local model endpoint must remain on loopback; prompts are
not sent to an external inference provider. No user prompt corpus is used.

## Split Integrity and SHA-256

The source split pipeline reports zero exact or >=80% normalized
word-trigram-similarity leaks across train, dev, and frozen test. It checks IDs
and text similarity before training-task generation. The following hashes are
the current source split hashes from `ml/data/split_manifest.json` (sorted JSON
object keys, one newline per record):

| Source split | Records | SHA-256 |
|---|---:|---|
| Train | 7,390 | `8e493fb23a8d86249e3a5952ed3698644b2235c81f7858d71ffa08303a4516d4` |
| Dev | 760 | `94c4653a42121ec62d5e12c5242126bd0fa794d63b1902e3200ab90983551b0f` |
| Frozen test | 300 | `1dcde680ba1b204b2b51f813f27399d2f7385b9887875401baa5bc96e193608c` |

Pilot data SHA-256 checksums (raw and filtered JSONL use canonical compact
JSON objects with one newline per record; the review sample uses the same
format):

| Pilot file | Records | SHA-256 |
|---|---:|---|
| `distilled_qwen3.jsonl` | 300 | `8c31b16d8f1d81dd895066c1885c6a6734aaf926e298c399dfadad52563a09d4` |
| `distilled_qwen3_filtered.jsonl` | 300 | `8c31b16d8f1d81dd895066c1885c6a6734aaf926e298c399dfadad52563a09d4` |
| `raw/qwen3_pilot_review_15.jsonl` | 15 | `3a413b39dccb6f5f691f6ecb231ed40dfcedecb86bf5dce2bdd0b514c9d6046e` |

Final staged v2.0 Qwen3.5-4B NVFP4 SHA-256 checksums (from
`ml/reports/esk005_dataset_summary.json`):

| File | Records | SHA-256 |
|---|---:|---|
| `distilled_qwen35_4b_nvfp4_staged.jsonl` | 6,000 | `ca2ec61086db81d461fbf1be566082b00370a94743ce34db16f3cc924d4fd46e` |
| `distilled_qwen35_4b_nvfp4_staged_filtered.jsonl` | 6,000 | `ca2ec61086db81d461fbf1be566082b00370a94743ce34db16f3cc924d4fd46e` |
| `raw/qwen35_4b_nvfp4_staged_filter_rejected.jsonl` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `interim/train_tasks.jsonl` | 19,220 | `97317c5057518f05c3b8100850b8e434bb6204615f5fb6daf2ae80856ae89b30` |
| `interim/dev_tasks.jsonl` | 2,092 | `2b32cfd6b7820519918947646f3739994a5edeef5435117a0a1490b5344be256` |

## Limitations and Pending Work

- The 6,000-row staged v2.0 Qwen3.5-4B NVFP4 corpus and its `5,090` strictly
  predicted-domain-balanced training splits (`19,220` train + `2,092` dev task
  examples) are generated with `0` filter rejections and `0` `test_frozen`
  ID or >=80% word-trigram overlaps.
- The 5% random quality spot-check (`300` rows) and the blinded `150`-row
  `dev_ambiguity_human.jsonl` benchmark remain **pending human review**. Do not
  treat teacher-generated labels as human-verified ground truth until those
  reviews are completed.
- The remaining `2,150` unselected `train`+`dev` source prompts (`1,958` train,
  `192` dev) were intentionally outside the 6,000-row target and remain unused.
- Historical Qwen3-8B (`308` rows), Qwen3.5-9B smoke attempts, ESK-004 Claude
  artifacts, and prior Qwen3.5-4B v1.0/v1.1/v1.2 checkpoints remain separate.
- Known minor pilot characteristics: occasional speculative details in Stage 3
  `Constraints` and per-domain ambiguity skew (`creative_concept` /
  `software_requirements` ~77–84% ambiguous vs. `generic` ~26–34%), mitigated
  by per-domain class weights recorded in
  `ml/reports/esk005_dataset_summary.json`.
