# Eskay v3 — Master Task List & Sequential Ticket Queue

> **Product Direction:** Eskay v3 is engineered as a **patentable commercial product** (not a research paper). All empirical evaluation tasks (`ESK-020`–`ESK-021`) are retained to validate product efficacy, establish quantitative patent claim support (novelty, non-obviousness, technical effect), and satisfy Major Project defense requirements.
>
> **Sources of Truth:** [`Docs/Eskay_Major_Project_Plan_v3.md`](./Eskay_Major_Project_Plan_v3.md) and [`Docs/Eskay_Major_Project_SRS.md`](./Eskay_Major_Project_SRS.md).
> **Agent Execution & Git Rules:** Read [`Docs/INSTRUCTIONS.md`](./INSTRUCTIONS.md) completely before starting any ticket.

---

## Team Roster, Branches & Workload Split

| Team Member | Git Branch | Laptop / Role Focus | Ticket Block(s) | Ticket Count |
|---|---|---|---|---|
| **Pranav** | `pranav` | Project Lead — Schema/Contract Freeze, Offline Eval Harness, Patent Package & Final Defense | `ESK-001`–`ESK-002`, `ESK-020`–`ESK-023` | 6 tickets (26%) |
| **Sandosh** | `sandosh` | MacBook M5 Pro (Apple Silicon MPS) — Data Curation, Local Qwen3 Teacher Distillation, Backbone Benchmarking, Student Fine-Tuning, Constrained Decoding Spec, ONNX & INT8 Quantization | `ESK-003`–`ESK-010` | 8 tickets (35%) |
| **Hitesh** | `hitesh` | Development Laptop — MV3 Side-Panel/Popup Extension, Input/Output UI, Ambiguity Gate UI, ONNX Runtime Web, JS Constrained Decoder, Personalization, Full-Power Mode, Testing & Packaging | `ESK-011`–`ESK-019` | 9 tickets (39%) |

### Status Legend & Coding Agent Marking Rules
- `TODO`: Not yet started.
- `IN PROGRESS`: Currently being implemented on the assignee's branch.
- `BLOCKED`: Cannot proceed until the named external approval or prerequisite is resolved.
- `PR OPEN`: Implementation, tests, and DoD verified; pushed to assignee's branch; Pull Request open against `main` (awaiting review/merge).
- `DONE`: PR merged into `main`.
- **Agent Rule:** When completing a ticket on your branch, update the ticket's status in **both** the Sequential Queue table and the ticket header to `DONE (PR #<id> pending merge)` (or `PR OPEN`), check off `[x]` on every completed subtask and DoD item, and include that `Docs/TASK_LIST.md` update in your PR so `main` automatically stays synchronized upon merge.

---

## 1. Completed Work (Current Repository Baseline)

The repository currently contains the **Eskay v1 base Chrome extension** and the **Eskay v3 planning/SRS specifications**. **Zero (0 / 23) Eskay v3 features have been implemented in code yet.**

### 1A. Completed Eskay v1 Base Platform (Lineage Assets in `eskay/` & `test/`)
- [x] **Manifest V3 Extension Scaffolding & Styling System**
  - `eskay/manifest.json` (MV3 base config), `eskay/icons/` (`16`, `48`, `128`), `eskay/styles/toolbar.css` (dark/light theme tokens, glassmorphic component styles).
- [x] **Client-Side BPE Tokenization & SHA-256 Caching**
  - `eskay/src/o200k_base.js` (~2.04 MB BPE vocab) and `eskay/src/tokenizer.js` (`TokenCache`, `computeConversationMetrics`, `stableStringify`).
- [x] **Eskay v1 Heuristic Optimizer & Claude.ai Bridge (Legacy Baseline)**
  - `eskay/src/optimizer.js` (code-block preservation helpers `preserveCodeBlocksAndRawCode` / `restoreCodeBlocksAndRawCode`, v1 caveman compression, 45-category / 72-persona regex matrix).
  - `eskay/src/inject.js`, `eskay/src/content.js`, `eskay/src/usageTracker.js`, `eskay/src/ui.js`, `eskay/userscript/eskay.user.js`.
- [x] **Local Vector Memory, Exporter & Trajectory Visualizer**
  - `eskay/memory/schema.js`, `eskay/memory/vectorStore.js` (IndexedDB `EskayMemoryDB`, 384-d polynomial feature hashing), `eskay/memory/consolidate.js`.
  - `eskay/src/contextExporter.js`, `eskay/src/trajectoryVisualizer.js`, `trajectory_viewer.html`.
- [x] **Existing Baseline Verification Suites** (verified running cleanly on Node v22.23.5):
  - `test/persona-test-harness.js`: 32/33 passed (97.0%, above 90% gate).
  - `test/intent-test-runner.js`: 18/18 passed (100.0%).
  - `test/differential-tester.js`: 8/8 passed (100.0%).
  - `test/consolidation-test-runner.js`: 8/8 passed (100.0%).
  - `eskay/eval/recall_eval.js` + `eskay/eval/eval_runner.html` (LongMemEval browser harness), `test_runner.html`, `test_eskay_ui.html`.

> **Carry-Forward Note:** Reusable utilities (e.g., MV3 layout/CSS design tokens, code-block preservation helpers, `o200k_base` token counter, local storage patterns, and test-runner conventions) remain available in `eskay/`, while **Eskay v3** replaces the v1 heuristic prompt-rewriter flow with a general-purpose, on-device ONNX prompt expansion pipeline + Ask-or-Expand Ambiguity Gate usable with any target LLM (`SRS §2.1, §4.1`).

### 1B. Completed Eskay v3 Specifications & Aligned Documentation
- [x] **Major Project Plan v3:** [`Docs/Eskay_Major_Project_Plan_v3.md`](./Eskay_Major_Project_Plan_v3.md)
- [x] **Software Requirements Specification (SRS v1.0):** [`Docs/Eskay_Major_Project_SRS.md`](./Eskay_Major_Project_SRS.md)
- [x] **Documentation Alignment (`Docs/`):** Updated `MASTER_PROMPT.md`, `tasks.md`, `user.md`, `ESKAY_SYSTEM_OVERVIEW.md`, `Eskay_Claude_Extension_Engineering_Context.md`, and `Eskay_Claude_Extension_Interview_Questions.md` to eliminate conflicting v2 compression claims and align on the Eskay v3 product & patent roadmap.
- [x] **Task Queue, Workflow & Team Tracking:** Created `Docs/TASK_LIST.md` and `Docs/INSTRUCTIONS.md`, un-ignored `Docs/` in `.gitignore` so all Markdown specs and task progress sync across teammates via `main`, and created `pranav`, `sandosh`, and `hitesh` branches.

---

## 2. Sequential Pending Ticket Queue (`ESK-001` – `ESK-023`)

Tickets are ordered into **four long, single-owner consecutive blocks** so each contributor can execute multiple tickets back-to-back without waiting on teammates:

1. **Pranav:** `ESK-001` → `ESK-002` *(Contract & Schema Freeze)*
2. **Sandosh:** `ESK-003` → `ESK-010` *(Full ML Data, Distillation, Training & ONNX Export Pipeline on MacBook M5 Pro)*
3. **Hitesh:** `ESK-011` → `ESK-019` *(Full MV3 Extension, UI, ORT Web, Personalization, Fallback, QA & Packaging)*
4. **Pranav:** `ESK-020` → `ESK-023` *(Offline Downstream Evaluation, Patent Package & Final Defense)*

> **Optional Parallel Fast-Track for Hitesh:** Because `ESK-002` freezes the JSON schema, tokenizer spec, and ONNX inference I/O contract, Hitesh does **not** have to sit idle while Sandosh trains the model (`ESK-003`–`ESK-010`). Once `ESK-002` is merged to `main`, Hitesh can immediately build `ESK-011`, `ESK-012`, `ESK-013`, `ESK-016`, and `ESK-017` against the frozen mock inference adapter, and test `ESK-014`–`ESK-015` with a dummy/smoke ONNX asset, swapping in Sandosh's final `eskay/model/` bundle once `ESK-010` merges.

| Seq | Ticket ID | Title | Assignee | Branch | Phase | Depends On | Status | PR |
|---|---|---|---|---|---|---|---|---|
| 1 | `ESK-001` | Freeze Domain Schemas, High-Impact Slots & Threshold Config | Pranav | `pranav` | Phase 1 | — | `DONE` | PR #1 merged |
| 2 | `ESK-002` | Define Inference Contract, Artifact Spec & Workspace Layout | Pranav | `pranav` | Phase 1 | `ESK-001` | `DONE` | PR #2 merged |
| 3 | `ESK-003` | Set Up M5 Pro ML Workspace & Collect Raw Prompt Corpus | Sandosh | `sandosh` | Phase 2 | `ESK-002` | `DONE` | PR #4 merged |
| 4 | `ESK-004` | Implement Claude Teacher Distillation Pipeline & 300-Sample Pilot | Sandosh | `sandosh` | Phase 2 | `ESK-003` | `DONE` | PR #6 merged |
| 5 | `ESK-005` | Scale Teacher Corpus to 6k–10k Examples & Publish Dataset Card | Sandosh | `sandosh` | Phase 2 | `ESK-004` | `DONE` | PR #10 merged |
| 6 | `ESK-006` | Benchmark Candidate Student Backbones & Lock Architecture | Sandosh | `sandosh` | Phase 3 | `ESK-005` | `TODO` | — |
| 7 | `ESK-007` | Train Domain Selector, Ambiguity Classifier & Question Generator | Sandosh | `sandosh` | Phase 3 | `ESK-006` | `TODO` | — |
| 8 | `ESK-008` | Fine-Tune Schema-Guided Student Expansion Model on M5 Pro | Sandosh | `sandosh` | Phase 3 | `ESK-007` | `TODO` | — |
| 9 | `ESK-009` | Implement Constrained Decoding Spec & Schema vs. Free-Text Ablation | Sandosh | `sandosh` | Phase 3 | `ESK-008` | `TODO` | — |
| 10 | `ESK-010` | Export ONNX Models, Apply INT8 Quantization & Publish Model Bundle | Sandosh | `sandosh` | Phase 4A | `ESK-009` | `TODO` | — |
| 11 | `ESK-011` | Refactor Extension MV3 for Side Panel / Popup & Local WASM CSP | Hitesh | `hitesh` | Phase 4B | `ESK-002` | `DONE` | PR #8 merged |
| 12 | `ESK-012` | Build Extension UI, Input Validator & Editable Structured Output | Hitesh | `hitesh` | Phase 4B | `ESK-011` | `DONE` | PR #8 merged |
| 13 | `ESK-013` | Implement Domain Schema Selector & Ambiguity Gate UI Flow | Hitesh | `hitesh` | Phase 4B | `ESK-012` | `DONE` | PR #8 merged |
| 14 | `ESK-014` | Integrate ONNX Runtime Web Inference & Client Tokenizer | Hitesh | `hitesh` | Phase 4B | `ESK-010`, `ESK-013` | `TODO` | — |
| 15 | `ESK-015` | Implement JS Constrained Decoding & Latency Instrumentation | Hitesh | `hitesh` | Phase 4B | `ESK-014` | `TODO` | — |
| 16 | `ESK-016` | Implement On-Device Personalization Engine & Settings Reset | Hitesh | `hitesh` | Phase 5 | `ESK-013` | `TODO` | — |
| 17 | `ESK-017` | Implement Opt-In Full-Power Hosted Fallback & Graceful Error UI | Hitesh | `hitesh` | Phase 5 | `ESK-015` | `TODO` | — |
| 18 | `ESK-018` | Build Extension Unit, Integration, Cross-Browser & Perf Test Suite | Hitesh | `hitesh` | Phase 5 | `ESK-016`, `ESK-017` | `TODO` | — |
| 19 | `ESK-019` | Build Clean Production Packaging Script & Store-Ready `eskay.zip` | Hitesh | `hitesh` | Phase 5 | `ESK-018` | `TODO` | — |
| 20 | `ESK-020` | Build Offline Dev-Only Downstream Evaluation Harness (`FR-EVL-1..4`) | Pranav | `pranav` | Phase 6 | `ESK-010`, `ESK-019` | `TODO` | — |
| 21 | `ESK-021` | Execute H1/H2/H3 Human Evaluation, Statistical Tests, Ablations & 3-Tier Latency | Pranav | `pranav` | Phase 6 | `ESK-020` | `TODO` | — |
| 22 | `ESK-022` | Prepare Patent Invention Disclosure, Prior-Art Matrix & Claim Evidence | Pranav | `pranav` | Phase 7 | `ESK-021` | `TODO` | — |
| 23 | `ESK-023` | Finalize Major Project Report, Demo Video, Defense Deck & Repo Polish | Pranav | `pranav` | Phase 7 | `ESK-022` | `TODO` | — |

---

## 3. Detailed Jira-Style Tickets

---

### ESK-001: Freeze Domain Schemas, High-Impact Slots & Threshold Config
- [x] **Status:** `DONE` (Merged into `main` via PR #1)
- **Assignee:** `Pranav`
- **Branch:** `pranav`
- **Phase:** Phase 1 — Scoping & Schema Design
- **Priority:** `Blocker` (Unblocks both Sandosh and Hitesh)
- **Depends On:** None
- **Traceability:** Plan v3 §6.1, §8; SRS `FR-SCH-1`, `FR-SCH-2`, `FR-SCH-3`, `FR-AMB-5`, `NFR-MAINT-1`, Appendix A

#### User Story
As the system architect, I want a frozen, versioned JSON schema configuration defining all supported domains, section headers, ordering, high-impact slots, and default ambiguity thresholds, so that data distillation, model training, constrained decoding, and extension UI share a single authoritative contract.

#### Detailed Requirements & Context
- Create `schemas/schemas.v1.json` (and copy or expose cleanly for both Python `ml/` and JS `eskay/`).
- Define **3 core domains + 1 optional domain + 1 generic fallback** per Plan v3 §6.1 and SRS `FR-SCH-1..2`:
  1. `creative_concept`: Objectives, Core Features, Visual/Technical Direction, UX Considerations, Reasoning, Summary (aligned with the Avatar Ikran game worked example in Plan v3 §1 / SRS Appendix A).
  2. `software_requirements`: Problem Statement, Scope, Functional Requirements, Non-Functional Requirements, Constraints, Summary.
  3. `marketing_content`: Objective, Audience, Key Message, Tone/Style, Channel Constraints, Summary.
  4. `research_framing` *(optional — explicitly tag `"enabled": true/false` so scope stays locked cleanly)*: Motivation, Research Question, Related Work Pointers, Proposed Approach, Evaluation Plan.
  5. `generic`: Objective, Key Requirements, Context & Constraints, Output Format, Summary (used when domain classifier confidence `< domain_confidence_threshold`).
- For each domain schema, define:
  - `schema_id`, `display_name`, `version` (`"1.0.0"`), `description`
  - Ordered `sections[]` (exact `id`, `header_label`, `description`, `min_lines`, `default_verbosity`)
  - `high_impact_slots[]` (each with `slot_id`, `label`, `why_high_impact`, `default_assumption`, `fallback_question`)
  - `domain_confidence_threshold` and `ambiguity_threshold` (with documented rationale and version tag per `FR-AMB-5`)
- Create `schemas/validate_schema.py` and `test/schema-config-test.js` to validate any generated expansion output against `schemas.v1.json`.

#### Subtasks
- [x] Design and author `schemas/schemas.v1.json` with all schemas, ordered sections, high-impact slots, fallback questions, and documented default thresholds.
- [x] Add `schemas/README.md` documenting schema freeze rules (no domain changes after Phase 1 per Plan v3 §12) and slot design rationale.
- [x] Implement Python schema validator utility (`schemas/validate_schema.py`) checking exact header presence, ordering, and non-empty section content.
- [x] Implement JS schema validator test (`test/schema-config-test.js`) verifying structural parity between Python and JS schema parsing.
- [x] Run validators against the worked example in SRS Appendix A (`Avatar Ikran` game brief) and at least 1 synthetic example per domain.

#### Acceptance Criteria
- `schemas/schemas.v1.json` parses cleanly in both Node/browser JS and Python `json` module.
- Every schema defines ordered `sections` and non-empty `high_impact_slots` (with `generic` fallback explicitly configured).
- Ambiguity threshold and domain confidence threshold are defined as versioned config keys, never hardcoded.
- Both valid and malformed sample outputs (missing header, out-of-order sections, empty section body) are accurately accepted/rejected by the validator.

#### Edge Cases
- Extra whitespace, trailing colons, or markdown heading variations (`## Objectives` vs `**Objectives:**`) in output validation — define canonical header formatting cleanly!
- Input touching multiple domains (e.g., "marketing plan for a dragon game app") — ensure priority/tie-break or `generic` fallback behavior is documented.
- Optional `research_framing` toggle disabled — verify validators handle enabled/disabled domain flags gracefully.

#### Test Cases
- `TC-001-1`: Valid expansion matching `creative_concept` section order passes validator.
- `TC-001-2`: Expansion missing `UX Considerations` or swapping `Summary` before `Objectives` fails validator with exact section error.
- `TC-001-3`: Empty or whitespace-only section body fails validator.
- `TC-001-4`: Config check confirms `ambiguity_threshold` and `domain_confidence_threshold` are numbers in `(0, 1)`.

#### Definition of Done
- [x] All subtasks checked off.
- [x] Python and JS validator tests pass 100% (`python schemas/validate_schema.py` and `node test/schema-config-test.js`).
- [x] `Docs/TASK_LIST.md` updated, zero merge conflicts with `main`, pushed to `pranav`, PR created to `main`.

---

### ESK-002: Define Inference Contract, Artifact Spec & Workspace Layout
- [x] **Status:** `DONE` (Merged into `main` via PR #2)
- **Assignee:** `Pranav`
- **Branch:** `pranav`
- **Phase:** Phase 1 — Scoping & Architecture Contract
- **Priority:** `Blocker` (Unblocks Sandosh & Hitesh parallel work)
- **Depends On:** `ESK-001`
- **Traceability:** Plan v3 §5.1–5.3, §7, §10; SRS `FR-SCH-3`, `FR-AMB-1..5`, `FR-EXP-1..2`, `FR-FBK-3`, `FR-EVL-4`

#### User Story
As a team lead coordinating parallel ML and extension development, I want a frozen inference I/O contract, directory layout, and mock adapter so that Sandosh's model pipeline and Hitesh's extension UI integrate seamlessly without blocking each other.

#### Detailed Requirements & Context
- Create `Docs/INFERENCE_CONTRACT.md` defining the exact interface shared across:
  - Sandosh's ONNX exported model(s) (`eskay/model/`)
  - Hitesh's JS inference runtime (`eskay/src/inferenceAdapter.js` + ONNX Runtime Web engine)
  - Hitesh's Full-Power hosted fallback (`FR-FBK-3`)
  - Pranav's offline evaluation harness (`eval/`)
- Specify exact JSON contracts for:
  1. `classifyAndScoreAmbiguity(rawInput, userProfile?)` → `{ domainId, domainConfidence, isAmbiguous, ambiguityScore, missingSlots[], clarifyingQuestion }`
  2. `expandPrompt({ rawInput, domainId, clarificationAnswer?, verbosityOverrides?, mode })` → `{ domainId, sections: [{ id, header, content }], rawMarkdown, latencyMs, backendUsed }`
- Specify exact model artifact layout under `eskay/model/model_manifest.json` (model filenames, SHA-256 checksums, architecture type `encoder-decoder` vs `decoder-only`, tokenizer type, max input/output tokens, special delimiter tokens, quantization dtype `int8`).
- Scaffold empty directory placeholders with `.gitkeep` / `README.md` (`ml/`, `eval/`, `eskay/model/`, `eskay/vendor/`) and create a **deterministic JS Mock Inference Adapter** (`eskay/src/mockInferenceAdapter.js`) + unit test so Hitesh can build and test the entire UI/gate/personalization pipeline immediately after `ESK-002` merges.
- Update `.gitignore` to ignore raw API `.env` secrets, large intermediate training checkpoints (`.pt`/`.safetensors` caches), and Python venvs while keeping code/configs clean (document Git LFS or release asset instructions if quantized `.onnx` > 50–100 MB).

#### Subtasks
- [x] Author `Docs/INFERENCE_CONTRACT.md` specifying JS/Python API shapes, delimiter tokens, ONNX tensor I/O conventions, and `model_manifest.json` schema.
- [x] Scaffold `ml/README.md`, `eval/README.md`, `eskay/model/model_manifest.example.json`, and `eskay/vendor/README.md`.
- [x] Update `.gitignore` for `.env`, Python virtualenvs (`ml/.venv/`), raw checkpoint blobs, and local evaluation caches.
- [x] Implement deterministic `eskay/src/mockInferenceAdapter.js` conforming to `Docs/INFERENCE_CONTRACT.md` (returns realistic domain scores, single clarifying question for short/ambiguous inputs like the Avatar example, and valid schema sections for all domains).
- [x] Write `test/inference-contract-test.js` verifying `mockInferenceAdapter` passes `schemas/schemas.v1.json` validation across all domains and both ask/expand paths.

#### Acceptance Criteria
- Both `ml/` and `eskay/` contracts match `schemas/schemas.v1.json` 1:1.
- `mockInferenceAdapter.js` passes all contract assertions in Node.
- `.gitignore` prevents accidental commit of Anthropic API keys or multi-GB PyTorch checkpoints.

#### Edge Cases
- Empty/whitespace input or > max-char input passed to adapter returns structured validation error rather than throwing uncaught exceptions.
- `clarificationAnswer === null` (user skipped question) triggers default assumptions path cleanly.
- Missing `model_manifest.json` falls back gracefully with clear diagnostic status.

#### Test Cases
- `TC-002-1`: Contract test validates `classifyAndScoreAmbiguity` output fields & types on ambiguous and clear prompts.
- `TC-002-2`: Contract test validates `expandPrompt` output against `schemas.v1.json` for every enabled domain + `generic`.
- `TC-002-3`: Skipped clarification (`clarificationAnswer = null`) produces complete schema output without crashing.

#### Definition of Done
- [x] All subtasks checked off.
- [x] `node test/inference-contract-test.js` passes 100%, and existing v1 tests still pass.
- [x] `Docs/TASK_LIST.md` updated, zero merge conflicts with `main`, pushed to `pranav`, PR created to `main`.

---

### ESK-003: Set Up M5 Pro ML Workspace & Collect Raw Prompt Corpus
- [x] **Status:** `DONE` (Merged into `main` via PR #4)
- **Assignee:** `Sandosh`
- **Branch:** `sandosh`
- **Phase:** Phase 2 — Data Collection
- **Priority:** `High`
- **Depends On:** `ESK-002`
- **Traceability:** Plan v3 §6.2, §12, §15 (Phase 2); SRS `NFR-SEC-3`, `NFR-MAINT-2`, `SRS §8.2 (Step 1)`

#### User Story
As the ML lead on a MacBook M5 Pro, I want a reproducible Python ML workspace and a clean, deduplicated corpus of rough, underspecified user inputs balanced across our target domains (with a strictly disjoint held-out test split), so that teacher distillation and downstream evaluation have zero data leakage.

#### Detailed Requirements & Context
- Set up `ml/pyproject.toml` or `ml/requirements.txt` + `ml/env_check.py` verifying PyTorch Apple Silicon `torch.backends.mps.is_available()`, `transformers`, `datasets`, `onnx`, `onnxruntime`, `optimum`, and `anthropic` SDK.
- Collect/curate raw rough user inputs per enabled domain in `schemas/schemas.v1.json`:
  - Mix of public/open-licensed prompts (paraphrased/cleaned) + template-seeded/synthetic rough ideas across all domains (targeting ~7,000–10,500 raw prompts pre-filter so post-filter corpus hits **6,000–10,000** examples per Plan v3 §6.2).
  - Include both **underspecified/ambiguous** rough ideas AND **well-specified** prompts per domain so the Ambiguity Gate gets balanced positive/negative training examples!
- Apply automated cleaning:
  - PII stripping (emails, phone numbers, keys, usernames per `NFR-SEC-3`)
  - Exact + near-duplicate deduplication (cosine/MinHash similarity threshold)
  - Length filtering (enforce realistic rough-prompt distribution matching `FR-INP-1` cap)
- Create strictly disjoint splits saved with SHA-256 manifest:
  - `train` (~85–90%)
  - `dev` (~5–10%, ~500–800 examples for `ESK-006`–`ESK-010`)
  - `test_frozen` (**250–300 inputs**, balanced across domains, disjoint by near-duplicate similarity too!) — frozen immediately for `ESK-020`–`ESK-021` so no model development ever peeks at it.
- Log provenance and license metadata per source in `ml/data/sources_manifest.json`.

#### Subtasks
- [x] Create `ml/requirements.txt` and `ml/scripts/check_env.py` verifying MPS acceleration on MacBook M5 Pro and ONNX export toolchain.
- [x] Write `ml/scripts/collect_corpus.py` to ingest public/self-authored rough prompts, scrub PII, deduplicate near-duplicates, and tag preliminary domain + source license.
- [x] Write `ml/scripts/split_dataset.py` to produce strictly disjoint `train.jsonl`, `dev.jsonl`, and `test_frozen.jsonl` (250–300 balanced examples) with cross-split similarity leak checks.
- [x] Run pipeline to produce raw corpus & verify domain balance + zero train/dev/test overlap.
- [x] Write `ml/tests/test_corpus_pipeline.py` testing PII scrubbing, deduplication, and split disjointness.

#### Acceptance Criteria
- `check_env.py` reports MPS available (`True`) on M5 Pro and ONNX packages import cleanly.
- Raw corpus contains >= 7,500 cleaned examples balanced across enabled domains before teacher filtering.
- `test_frozen.jsonl` contains 250–300 examples across domains with 0% exact or high-similarity overlap against `train.jsonl` and `dev.jsonl`.
- Every sample carries `source_id` and `license` metadata; zero PII patterns remain.

#### Edge Cases
- Near-duplicate prompts worded slightly differently spanning train and `test_frozen` — catch via normalized n-gram/TF-IDF similarity filter (`>= 0.80` dropped from test/moved).
- Class imbalance (e.g., too many software prompts vs. marketing prompts) — enforce domain sampling quotas.
- Non-UTF8 characters, broken surrogate pairs, or prompts exceeding `FR-INP-1` length cap.

#### Test Cases
- `TC-003-1`: `pytest ml/tests/test_corpus_pipeline.py` passes PII regex removal tests (emails, phones, API keys).
- `TC-003-2`: Split leakage test asserts intersection of normalized prompts and high-similarity pairs between `test_frozen` and `train`/`dev` is empty (`0`).
- `TC-003-3`: Domain distribution check confirms every enabled domain meets minimum representation threshold.

#### Definition of Done
- [x] All subtasks checked off.
- [x] All `ml/tests/test_corpus_pipeline.py` tests pass.
- [x] Corpus scripts & `sources_manifest.json` committed (without raw secrets); `Docs/TASK_LIST.md` updated; PR #4 merged into `main` with zero conflicts.

---

### ESK-004: Implement Claude Teacher Distillation Pipeline & 300-Sample Pilot
- [x] **Status:** `DONE` (Merged into `main` via PR #6)
- **Assignee:** `Sandosh`
- **Branch:** `sandosh`
- **Phase:** Phase 2 — Teacher Distillation Pilot
- **Priority:** `High`
- **Depends On:** `ESK-003`
- **Traceability:** Plan v3 §6.2–6.3, §8, §13, §15 (Phase 2); SRS `NFR-MAINT-2`, `NFR-SEC-3`

#### User Story
As the ML lead, I want a scripted, resumable Claude teacher distillation pipeline validated on a ~300-example pilot batch before scaling up, so that we verify prompt templates, JSON/schema compliance, ambiguity label accuracy, and API budget (~$1–2 pilot) early.

#### Detailed Requirements & Context
- Build `ml/scripts/distill_teacher.py` calling the Anthropic Claude API (`ANTHROPIC_API_KEY` loaded from `.env`, never hardcoded) with prompt caching/batching or async rate-limit backoff and JSONL checkpointing per record (safe resume after interrupts).
- For each input, instruct the Claude teacher to produce structured labels aligned with `schemas/schemas.v1.json`:
  1. `domain_id` + confidence
  2. `missing_high_impact_slots[]` + `is_ambiguous` (`bool`) + `ambiguity_score` (`0.0–1.0`)
  3. If ambiguous: `clarifying_question` (strictly 1 targeted question for the highest-IG slot) + `simulated_user_clarification` (plausible realistic answer for training the clarified expansion!)
  4. `expansion_unclarified`: full schema-conforming expansion from raw input alone
  5. `expansion_clarified`: full schema-conforming expansion given `(raw_input + clarifying_question + simulated_user_clarification)`
  6. `slot_info_gain_estimate`: how materially the clarification changed the expansion (used to train question selection IG ranking per Plan v3 §8!)
- Run automated validation using `schemas/validate_schema.py` on every teacher output; quarantine failures cleanly for inspection/retry.
- Execute the **pilot run on ~300 examples** balanced across domains (~$1–2 budget per Plan v3 §13).
- Manually audit a **random 5% sample** (~15–20 records) plus error logs and document findings in `ml/reports/pilot_audit.md` (tune teacher prompt if schema pass rate < 95% or questions are generic/multi-question).

#### Subtasks
- [x] Design versioned teacher system/user prompts in `ml/prompts/teacher_distill_v1.txt` grounded in `schemas/schemas.v1.json`.
- [x] Implement `ml/scripts/distill_teacher.py` with retry/rate-limit handling, token/cost tracker, checkpoint resume, and `--limit` flag for pilot vs. full runs.
- [x] Implement `ml/scripts/filter_distilled.py` running `validate_schema.py`, checking single-question constraints (`?` count / no bundled multi-questions), and checking `clarified != unclarified` sanity when `is_ambiguous=true`.
- [x] Execute 300-example pilot run and log actual API cost, latency, and filter pass rate.
- [x] Perform 5% manual spot-check and author `ml/reports/pilot_audit.md`; refine teacher prompt if needed.
- [x] Write `ml/tests/test_distill_filter.py` with mocked API responses verifying parsing, checkpoint resume, and quality filtering.

#### Acceptance Criteria
- Teacher script is 100% scripted, resumable, and uses `.env` for API keys (`NFR-MAINT-2`).
- Pilot run (~300 inputs) achieves >= 95% schema compliance after automated validation/retry.
- `pilot_audit.md` confirms clarifying questions ask about **one** missing high-impact slot rather than asking multiple bundled questions.
- Mocked unit tests run completely offline without hitting paid APIs.

#### Edge Cases
- Teacher bundles two questions in one string ("What platform and what art style?") — reject or rewrite in quality filter!
- API rate limits (`429`), transient network drops, or truncated JSON responses — exponential backoff + per-ID checkpoint resume.
- Input already specifies all high-impact slots — teacher must output `is_ambiguous: false`, `clarifying_question: null`.

#### Test Cases
- `TC-004-1`: `pytest ml/tests/test_distill_filter.py` verifies valid mocked teacher payload passes and malformed schema/multi-question payload is rejected.
- `TC-004-2`: Interrupted run test resumes from checkpoint without duplicating already-processed IDs.
- `TC-004-3`: Cost estimator accurately tracks input/output tokens against pilot budget cap.

#### Definition of Done
- [x] All subtasks checked off.
- [x] Offline unit tests pass; 300-example pilot complete and `ml/reports/pilot_audit.md` written.
- [x] `Docs/TASK_LIST.md` updated, zero conflicts with `main`, PR #6 merged from `sandosh` to `main`.

---

### ESK-005: Scale Teacher Corpus to 6k–10k Examples & Publish Dataset Card
- [x] **Status:** `DONE` (Merged into `main` via PR #10; 2 manual review templates deferred & still `pending`) — clean-room distillation uses only local Apache-2.0 Qwen3 outputs; all Claude-labeled records are excluded from student training.
- **Assignee:** `Sandosh`
- **Branch:** `sandosh`
- **Phase:** Phase 2 — Full Distillation Corpus & Dataset Card
- **Priority:** `High`
- **Depends On:** `ESK-004`
- **Traceability:** Plan v3 §6.2, §13, §15 (Phase 2); SRS `NFR-SEC-3`, `NFR-MAINT-2`

#### User Story
As the ML lead, I want to scale the validated teacher distillation pipeline to the full 6,000–10,000 example corpus, filter out invalid records, format multi-task training files, and publish a dataset card, so that student training proceeds on clean, well-documented data.

#### Detailed Requirements & Context
- For ESK-005 student-training data, use a local Apache-2.0 Qwen-family teacher only. The current Qwen3.5-4B NVFP4 pilot/full-corpus candidate must stay separate from the historical Qwen3-8B and Qwen3.5-9B checkpoints. Do not send corpus prompts to Claude or include any ESK-004 Claude-labeled rows in student training files; preserve the ESK-004 outputs separately and unused.
- Run `distill_teacher.py` with `--provider local_openai` against the local Qwen3.5-4B server, then filter `ml/data/distilled_qwen35_4b_nvfp4.jsonl` into its separate accepted file. Keep quarantined records at `ml/data/raw/qwen35_4b_nvfp4_quarantine.jsonl`.
- Distill only the `train` and `dev` splits (excluding `test_frozen` from generation and training) to produce the approved **6,000 balanced labeled examples**, within the original 6,000–10,000 range. The frozen split may be read only by the explicit leakage guard.
- Use a 300-record local pilot, require at least 95% schema/filter pass rate, report measured throughput, and pause for the user's 15-record spot-check before scaling to the approved balanced 6,000-record target.
- Perform the Plan v3 §6.2 **random 5% manual spot-check** on a sample of the scaled corpus and record pass metrics.
- Create `ml/scripts/prepare_training_splits.py` that converts the filtered JSONL into clean task-formatted datasets:
  - Task A: Domain Classification (`raw_input -> domain_id`)
  - Task B: Ambiguity Scoring & Missing-Slot Prediction (`raw_input + domain_id -> is_ambiguous, score, slot_id`)
  - Task C: Single Clarifying Question Generation (`raw_input + domain_id + slot_id -> question`)
  - Task D: Schema-Guided Expansion (`(raw_input, optional clarification) + domain_id -> structured sections`)
- Also label/human-verify a dedicated **dev ambiguity benchmark subset** (~150–200 dev examples verified by Sandosh/team for clean ambiguity precision/recall evaluation in `ESK-007`).
- Write `ml/DATASET_CARD.md` documenting: sourcing & licenses, domain counts, ambiguous vs. clear ratio, filtering/rejection rates, spot-check accuracy, PII mitigation, and split checksums (`NFR-SEC-3`).

#### Subtasks
- [x] Run full-scale local Qwen3.5 distillation with per-record checkpointing to achieve the approved 6,000 validated training+dev records; do not use Claude-labeled rows.
- [x] Run `filter_distilled.py` and verify domain balance and ambiguous/clear class ratios.
- [ ] Spot-check a random 5% sample (~300–500 records) and document quality findings. *(Deferred; 300-row template ready at `ml/data/interim/spot_check_review_template.jsonl`.)*
- [x] Generate task-specific training files via `ml/scripts/prepare_training_splits.py` (never touching `test_frozen.jsonl`).
- [ ] Create human-verified dev ambiguity subset (`ml/data/dev_ambiguity_human.jsonl`) for `ESK-007` calibration. *(Deferred; blinded 150-row template ready at `ml/data/interim/dev_ambiguity_review_template.jsonl`.)*
- [x] Publish `ml/DATASET_CARD.md` and commit dataset summary stats + split SHA-256 checksums.

#### Acceptance Criteria
- Filtered training+dev corpus contains >= 6,000 schema-validated examples across enabled domains.
- Zero overlap with `test_frozen.jsonl` verified programmatically.
- `ml/DATASET_CARD.md` covers all required fields (`sourcing`, `licensing`, `category breakdown`, `PII check`, `spot-check metrics`).

#### Edge Cases
- Severe class skew in `is_ambiguous` (e.g., 95% ambiguous) — balance or compute class weights in `prepare_training_splits.py`.
- Partial/truncated markdown in `expansion_unclarified` vs `expansion_clarified` — enforce strict section completeness filter.

#### Test Cases
- `TC-005-1`: Validation script verifies 100% of records in final `train_tasks.jsonl` and `dev_tasks.jsonl` pass `schemas.v1.json`.
- `TC-005-2`: Leakage assertion verifies `0` shared IDs or high-similarity text matches with `test_frozen.jsonl`.

#### Definition of Done
- [ ] All subtasks checked off. *(4/6 complete; 5% spot-check and blinded dev ambiguity review deferred as `pending` by owner.)*
- [x] Corpus validation tests pass; `ml/DATASET_CARD.md` committed.
- [x] `Docs/TASK_LIST.md` updated, zero conflicts with `main`, PR #10 merged from `sandosh` to `main`.

---

### ESK-006: Benchmark Candidate Student Backbones & Lock Architecture
- [ ] **Status:** `TODO`
- **Assignee:** `Sandosh`
- **Branch:** `sandosh`
- **Phase:** Phase 3 — Backbone Selection & Latency Budgeting
- **Priority:** `Blocker` (Determines final model family before full fine-tuning)
- **Depends On:** `ESK-005`
- **Traceability:** Plan v3 §7, §10, §12, §15 (Phase 3); SRS `NFR-PERF-1`, `NFR-PORT-1`, §2.5

#### User Story
As the ML lead, I want to benchmark 2–3 candidate 60M–350M model backbones exported to quantized ONNX inside ONNX Runtime Web before committing to full training, so that our chosen architecture reliably meets the `<= 3–5s` browser latency budget on mid-range hardware.

#### Detailed Requirements & Context
- Per Plan v3 §7 & §10, **do NOT finalize model size blindly**. Benchmark candidate backbones in the `60M–350M` (or compact sub-500M) parameter range:
  - Encoder-decoder candidates (e.g., `google/flan-t5-small` ~80M, `google/flan-t5-base` ~250M)
  - Small decoder-only candidates (e.g., `HuggingFaceTB/SmolLM2-135M-Instruct`, `HuggingFaceTB/SmolLM2-360M-Instruct`, or similar ONNX-supported causal LM)
  - Optional lightweight encoder for Domain/Ambiguity classification head (e.g., `MiniLM` / `DistilBERT` ~22M–66M if splitting heads proves faster/more stable than a single unified seq2seq backbone per Plan v3 §6.3 & §7!).
- Export untrained/baseline prototypes of each candidate to ONNX + INT8 and run standardized generation benchmarks (typical 40-token input → 250–350 token structured schema output):
  - On MacBook M5 Pro (browser WASM + WebGPU + Python ONNX Runtime)
  - On a mid-range CPU profile (constrained thread/CPU simulation or mid-range laptop check)
- Compare: ONNX export cleanliness (KV-cache support with `onnxruntime-web`), INT8 asset download/bundle size (MB), cold-start load time (ms), tokens/sec, end-to-end latency (s), and zero-shot schema adherence baseline.
- Lock the final architectural choice (unified multi-task backbone vs. lightweight classifier head + student generator backbone) in `ml/reports/backbone_benchmark.md` and update `Docs/INFERENCE_CONTRACT.md` with exact tensor signatures/tokenizer type if needed.

#### Subtasks
- [ ] Write `ml/scripts/benchmark_backbones.py` to export candidate HF models to ONNX (with KV-cache / optimum) and INT8 quantized variants.
- [ ] Build a lightweight browser/Node `onnxruntime-web` latency benchmark runner (`ml/bench/ort_web_bench.mjs` / HTML) measuring load time, TTFT, and 300-token generation time.
- [ ] Benchmark at least 3 candidate configurations across M5 Pro and mid-range CPU constraints.
- [ ] Decide unified vs. split classifier/generator architecture based on measured latency & stability (Plan v3 §7).
- [ ] Publish `ml/reports/backbone_benchmark.md` locking final backbone(s), max token lengths, and KV-cache strategy.

#### Acceptance Criteria
- Measured end-to-end latency (ambiguity check + 300-token schema generation) for the selected INT8 architecture is `<= 3–5s` on mid-range laptop CPU/WASM (`NFR-PERF-1`) and well under that on M5 Pro.
- Quantized model bundle size fits comfortably within browser extension / local cache bounds (document exact MB size).
- `onnxruntime-web` executes the exported prototype cleanly without unsupported ONNX opset errors.

#### Edge Cases
- Decoder/T5 KV-cache ONNX graph mismatches in `onnxruntime-web` (`past_key_values` dynamic shapes) — validate actual `ort-web` execution now, not after training!
- Tokenizer mismatch between Hugging Face Python `transformers` and JS browser tokenizer (`tokenizer.json` BPE/SentencePiece support) — verify identical token IDs on 20 tricky prompts (unicode, emojis, code snippets).

#### Test Cases
- `TC-006-1`: Python vs. JS tokenizer parity test yields 100% identical token ID arrays across 20 test strings.
- `TC-006-2`: `ort_web_bench.mjs` completes full inference pass on candidate INT8 ONNX model and logs latency/memory metrics without runtime errors.

#### Definition of Done
- [ ] All subtasks checked off.
- [ ] Tokenizer parity + ORT Web smoke benchmark pass.
- [ ] `ml/reports/backbone_benchmark.md` committed; `Docs/TASK_LIST.md` updated; zero conflicts with `main`; PR opened from `sandosh` to `main`.

---

### ESK-007: Train Domain Selector, Ambiguity Classifier & Question Generator
- [ ] **Status:** `TODO`
- **Assignee:** `Sandosh`
- **Branch:** `sandosh`
- **Phase:** Phase 3 — Ambiguity Gate & Routing Training
- **Priority:** `High`
- **Depends On:** `ESK-006`
- **Traceability:** Plan v3 §5.2, §6.3, §8, §11.3; SRS `FR-SCH-1..3`, `FR-AMB-1..5`, `NFR-USE-1`

#### User Story
As the ML lead, I want to train and calibrate the Domain Schema Selector, Ambiguity Gate Classifier (with missing high-impact slot scoring), and single Clarifying Question Generator on M5 Pro, so that Eskay accurately detects when to ask one targeted question vs. expand immediately.

#### Detailed Requirements & Context
- Train on MacBook M5 Pro (`mps` backend) using the architecture chosen in `ESK-006` (either modular lightweight classifier + question head/bank or joint multi-task checkpoints):
  1. **Domain Schema Selector (`FR-SCH-1..2`)**: Multi-class classifier predicting `creative_concept`, `software_requirements`, `marketing_content`, (optional `research_framing`), with calibrated softmax confidence so low-confidence inputs cleanly fall back to `generic`.
  2. **Ambiguity Gate Classifier (`FR-AMB-1..2`)**: Outputs calibrated probability/confidence that all high-impact slots of the selected schema are inferable; additionally ranks missing high-impact slots by expected information gain (`slot_info_gain_estimate` from `ESK-004`).
  3. **Clarifying Question Generator (`FR-AMB-2`, `NFR-USE-1`)**: Generates **one** concise, natural question targeting the top missing slot — with deterministic template fallback per `(domain_id, slot_id)` from `schemas.v1.json` if model confidence is low (Plan v3 §5.2)!
- Calibrate classifier probabilities (e.g., temperature scaling) and sweep thresholds on `dev_ambiguity_human.jsonl` (`ESK-005`) to report:
  - Domain classification accuracy & per-domain confusion matrix (including `generic` fallback behavior)
  - Ambiguity Classifier **Precision / Recall / F1 / ROC-AUC** (specifically required as a citable metric per Plan v3 §11.3!)
  - Preliminary default `ambiguity_threshold` saved into config.

#### Subtasks
- [ ] Implement training script `ml/scripts/train_gate_and_router.py` supporting Apple Silicon `mps`, reproducible seeds, early stopping, and threshold calibration.
- [ ] Train Domain Selector & Ambiguity Gate (+ Question Generator/Ranker) on `train_tasks.jsonl`.
- [ ] Evaluate on `dev_tasks.jsonl` and `dev_ambiguity_human.jsonl`; compute Precision, Recall, F1, calibration ECE, and confusion matrix.
- [ ] Verify single-question enforcement & fallback to `schemas.v1.json` slot question templates when question confidence is low.
- [ ] Write `ml/tests/test_gate_inference.py` and save dev metrics report `ml/reports/gate_dev_metrics.md`.

#### Acceptance Criteria
- Domain classifier achieves strong dev accuracy (>= 90% on clear in-domain inputs) and correctly routes out-of-domain prompts to `generic` below threshold.
- Ambiguity classifier Precision/Recall/F1 are documented on `dev_ambiguity_human.jsonl` with calibrated threshold sweep table.
- Generated clarifying questions never exceed 1 question per input (verified programmatically).

#### Edge Cases
- Multi-domain prompt or gibberish/ultra-short 1-word prompt ("app") — must fall back safely (`generic` or ask clarifying question without crashing).
- Question generator accidentally emitting two questions or markdown lists — enforce single-question post-filter / template fallback.
- Inputs where ALL high-impact slots are explicitly provided ("PC Unreal Engine 5 photorealistic dark-fantasy dragon combat game...") — ambiguity classifier must classify as NOT ambiguous (`expand immediately`).

#### Test Cases
- `TC-007-1`: `pytest ml/tests/test_gate_inference.py` verifies clear-input path (`is_ambiguous=false`) vs. underspecified Avatar-game input (`is_ambiguous=true`, 1 targeted question mentioning platform/engine or tone).
- `TC-007-2`: Out-of-domain input ("write a haiku about clouds") triggers `generic` schema fallback below `domain_confidence_threshold`.
- `TC-007-3`: Single-question validator passes 100% across entire `dev` split.

#### Definition of Done
- [ ] All subtasks checked off.
- [ ] Gate/router tests pass; `ml/reports/gate_dev_metrics.md` committed.
- [ ] `Docs/TASK_LIST.md` updated, zero conflicts with `main`, PR opened from `sandosh` to `main`.

---

### ESK-008: Fine-Tune Schema-Guided Student Expansion Model on M5 Pro
- [ ] **Status:** `TODO`
- **Assignee:** `Sandosh`
- **Branch:** `sandosh`
- **Phase:** Phase 3 — Core Student Training
- **Priority:** `High`
- **Depends On:** `ESK-007`
- **Traceability:** Plan v3 §6.3, §7, §15 (Phase 3); SRS `FR-EXP-1`, `FR-EXP-2`, `§7.5`

#### User Story
As the ML lead, I want to fine-tune the 60M–350M student expansion model on my MacBook M5 Pro so that it accurately fills all sections of each domain schema from both unclarified and clarified user inputs, matching teacher quality on the dev set.

#### Detailed Requirements & Context
- Implement `ml/scripts/train_expander.py` using PyTorch on Apple Silicon `mps` (supporting LoRA or full fine-tuning depending on locked `ESK-006` backbone size, gradient accumulation, cosine LR schedule, `bfloat16`/`float16` MPS tuning with stability checks).
- Train on BOTH:
  - `(raw_input, domain_id, verbosity_tag?) -> expansion_unclarified`
  - `(raw_input + clarifying_question + clarification_answer, domain_id, verbosity_tag?) -> expansion_clarified`
- Use canonical structural formatting tokens/headers matching `schemas/schemas.v1.json` (and `Docs/INFERENCE_CONTRACT.md`) so constrained decoding in `ESK-009` and `ESK-015` hooks in cleanly.
- If `ESK-006` opted for a unified multi-task model (ambiguity + question + expansion in one backbone), verify joint loss weighting stabilizes all tasks without hurting expansion quality; otherwise keep separate fine-tuned checkpoints.
- Run **first honest offline dev-split benchmark** (Plan v3 §15 Phase 3): compare student expansions vs. teacher expansions on `dev_tasks.jsonl` using schema compliance rate, ROUGE/semantic similarity, section completeness, and spot-checked qualitative quality (`ml/reports/student_dev_eval.md`).

#### Subtasks
- [ ] Implement `ml/scripts/train_expander.py` with MPS support, checkpointing, reproducible seeds, and validation loss logging.
- [ ] Train student expansion model on `train_tasks.jsonl` (both raw and clarified pairs, plus optional verbosity conditioning tags to support `ESK-016`).
- [ ] Evaluate dev-set structural compliance and semantic similarity vs. teacher expansions (`ml/scripts/eval_student_dev.py`).
- [ ] Run qualitative error analysis on worst dev outputs and tune hyperparameters / epoch count if needed.
- [ ] Save `ml/reports/student_dev_eval.md` and write unit tests (`ml/tests/test_expander_smoke.py`).

#### Acceptance Criteria
- Student expansion model converges cleanly on M5 Pro without NaN MPS instability.
- Dev-set outputs incorporate clarification answers accurately (e.g., if user specifies "PC + Unreal Engine 5", generated Technical/Visual sections reflect PC + UE5 rather than guessing mobile/Unity).
- Model reliably emits all sections in schema order on `dev_tasks.jsonl` (>= 95% raw format compliance before constrained decoding).

#### Edge Cases
- MPS `float16` overflow during fine-tuning — use `float32` or `bfloat16` (if supported by PyTorch MPS build) and gradient clipping.
- Very short inputs (3–5 words) vs. inputs near max char cap — test truncation & padding behavior.
- User clarification contradicting a word in the raw prompt — model should prioritize the explicit clarification.

#### Test Cases
- `TC-008-1`: Smoke test runs inference on 5 domain prompts (including Avatar Ikran clarified & unclarified) and passes `schemas/validate_schema.py`.
- `TC-008-2`: Clarification reflection test confirms clarified answer keywords appear accurately in the expanded Technical/Constraint sections.

#### Definition of Done
- [ ] All subtasks checked off.
- [ ] Smoke tests and dev evaluation scripts pass.
- [ ] `ml/reports/student_dev_eval.md` committed; `Docs/TASK_LIST.md` updated; zero conflicts with `main`; PR opened from `sandosh` to `main`.

---

### ESK-009: Implement Constrained Decoding Spec & Schema vs. Free-Text Ablation
- [ ] **Status:** `TODO`
- **Assignee:** `Sandosh`
- **Branch:** `sandosh`
- **Phase:** Phase 3 — Constrained Decoding & Ablation
- **Priority:** `High`
- **Depends On:** `ESK-008`
- **Traceability:** Plan v3 §5.3, §7, §11.4; SRS `FR-EXP-2`, `§7.1`, `§8.3`

#### User Story
As the ML lead, I want a deterministic constrained/template-guided decoding algorithm (plus a free-text baseline comparison) so that the small student model guarantees 100% schema header and ordering compliance across every inference run.

#### Detailed Requirements & Context
- Build `ml/src/constrained_decoder.py` implementing grammar/template-guided decoding for the chosen backbone (`ESK-006`):
  - Enforces exact schema section headers and ordering from `schemas/schemas.v1.json` (e.g., forced section-header prefix tokens + per-section token budget / logit biasing + stop-token transition to next required header until `Summary` completes).
  - Supports `verbosityOverrides` per section (scaling per-section max token allowance cleanly to serve `ESK-016` personalization!).
- Export a clear, framework-agnostic **JS Constrained Decoding Algorithm Spec** (`Docs/CONSTRAINED_DECODING_SPEC.md`) + golden test fixtures (`test/fixtures/constrained_decoding_cases.json`) so Hitesh can implement identical logic in JS (`ESK-015`).
- Run a **Schema-Guided vs. Free-Text ablation** on the dev set (previewing SRS §8.3 ablation) comparing:
  - Unconstrained student output vs. Constrained-decoded student output on schema validity rate, section completeness, and latency overhead (`ml/reports/constrained_ablation_dev.md`).

#### Subtasks
- [ ] Implement `ml/src/constrained_decoder.py` enforcing section headers, strict ordering, and per-section token limits from `schemas/schemas.v1.json`.
- [ ] Also implement a lightweight post-decode structural repair/sanitizer fallback for rare edge cases.
- [ ] Document exact token state-machine rules and logit masking algorithm in `Docs/CONSTRAINED_DECODING_SPEC.md`.
- [ ] Export `test/fixtures/constrained_decoding_cases.json` for Hitesh's JS parity tests (`ESK-015`).
- [ ] Run Schema-Guided vs. Free-Text dev-set ablation and save `ml/reports/constrained_ablation_dev.md`.
- [ ] Write unit tests `ml/tests/test_constrained_decoder.py`.

#### Acceptance Criteria
- Constrained decoder achieves **100% schema header & order validity** across the entire `dev` split (`0` malformed outputs).
- Latency overhead of logit masking / section state machine is negligible (< 5% of total generation time).
- Per-section token budget scaling visibly changes section length when verbosity is set to `concise` vs. `detailed`.

#### Edge Cases
- Model emits EOS prematurely before all required sections are generated — state machine blocks EOS until final `Summary` section has minimum content!
- Model repeats an earlier section header inside a section body — logit mask prevents emitting duplicate section headers.
- Code blocks or markdown formatting inside Technical Requirements section — ensure header detector only triggers on canonical section markers, not arbitrary code.

#### Test Cases
- `TC-009-1`: `pytest ml/tests/test_constrained_decoder.py` simulates premature EOS, out-of-order header logits, and duplicate header logits and verifies decoder forces valid schema output.
- `TC-009-2`: 100% of dev-split constrained generations pass `schemas/validate_schema.py`.

#### Definition of Done
- [ ] All subtasks checked off.
- [ ] Constrained decoder unit tests and dev ablation complete and passing.
- [ ] `Docs/CONSTRAINED_DECODING_SPEC.md`, fixtures, and report committed; `Docs/TASK_LIST.md` updated; PR opened from `sandosh` to `main`.

---

### ESK-010: Export ONNX Models, Apply INT8 Quantization & Publish Model Bundle
- [ ] **Status:** `TODO`
- **Assignee:** `Sandosh`
- **Branch:** `sandosh`
- **Phase:** Phase 4A — ONNX Export & Quantization
- **Priority:** `Blocker` (Unblocks Hitesh's final ORT Web integration in `ESK-014`–`ESK-015`)
- **Depends On:** `ESK-009`
- **Traceability:** Plan v3 §7, §10, §11.4, §15 (Phase 4); SRS `NFR-PERF-1`, `§7.3`, `§8.3`

#### User Story
As the ML lead, I want to export all trained student components to ONNX, apply INT8 quantization, verify minimal quality degradation vs. full precision, and publish the versioned browser-ready artifact bundle, so that Hitesh can run the real model offline inside Chrome/Edge.

#### Detailed Requirements & Context
- Build `ml/scripts/export_and_quantize.py` to:
  1. Export trained Domain Selector, Ambiguity Gate, Question Generator (if separate), and Student Expansion Model to ONNX (preserving KV-cache inputs/outputs if causal/encoder-decoder uses them).
  2. Apply **INT8 quantization** (dynamic or static INT8 via `onnxruntime.quantization` / `optimum`; test INT4/Q4 if needed for footprint, ensuring quality holds per Plan v3 §7).
  3. Export clean browser tokenizer files (`tokenizer.json`, `tokenizer_config.json`, `special_tokens_map.json`).
  4. Generate `eskay/model/model_manifest.json` with exact file list, SHA-256 checksums, tensor I/O names, max lengths, and version tag.
- Run **FP32 vs. INT8 Quantization Quality & Latency Benchmark** on `dev_tasks.jsonl`:
  - Verify schema compliance, ambiguity F1 delta, expansion output similarity/quality delta, disk size reduction, and ONNX Runtime Web inference latency (`ml/reports/quantization_benchmark.md`).
- Package/publish the quantized assets cleanly for `eskay/model/` (use Git LFS or document lightweight download/commit strategy if size exceeds GitHub 50–100 MB threshold, ensuring Hitesh can fetch/pull cleanly).

#### Subtasks
- [ ] Implement `ml/scripts/export_and_quantize.py` exporting FP32 ONNX and INT8 quantized ONNX models + tokenizer assets.
- [ ] Verify numerical parity & output consistency between PyTorch checkpoint, FP32 ONNX, and INT8 ONNX in Python (`ml/tests/test_onnx_parity.py`).
- [ ] Run dev-set FP32 vs. INT8 quality & latency comparison (`ml/reports/quantization_benchmark.md`).
- [ ] Smoke-test the exported INT8 bundle inside `onnxruntime-web` (Node/Chrome WASM) verifying end-to-end execution <= `3–5s` target.
- [ ] Place final quantized artifacts + `eskay/model/model_manifest.json` (plus SHA-256 checksums and LFS/fetch script if large).

#### Acceptance Criteria
- INT8 ONNX bundle executes cleanly in `onnxruntime-web` with zero unsupported operator errors.
- Quantized model latency meets `NFR-PERF-1` (`<= 3–5s` end-to-end on mid-range profile).
- Quantized ambiguity F1 and schema compliance show negligible degradation vs. FP32 (< 2% drop on dev metrics, 100% schema validity with constrained decoding).
- `eskay/model/model_manifest.json` matches `Docs/INFERENCE_CONTRACT.md`.

#### Edge Cases
- INT8 quantization degrading Softmax/LayerNorm numerical stability in attention layers — use `MatMul`/`Gemm`-only dynamic quantization or exclude sensitive ops if needed!
- Single model file exceeding GitHub's 100 MB hard file limit — configure `.gitattributes` (Git LFS) or split/compress cleanly and document setup in `eskay/model/README.md`.

#### Test Cases
- `TC-010-1`: `pytest ml/tests/test_onnx_parity.py` confirms top-1 token / ambiguity score agreement >= 95% between PyTorch and FP32 ONNX, and acceptable delta for INT8 ONNX.
- `TC-010-2`: `ort_web_bench.mjs` runs full Avatar-game prompt through INT8 ONNX + constrained decoder and outputs valid schema sections.

#### Definition of Done
- [ ] All subtasks checked off.
- [ ] Parity tests, dev quantization benchmark, and ORT Web smoke test pass.
- [ ] `eskay/model/` bundle + `ml/reports/quantization_benchmark.md` committed; `Docs/TASK_LIST.md` updated; PR opened from `sandosh` to `main`.

---

### ESK-011: Refactor Extension MV3 for Side Panel / Popup & Local WASM CSP
- [x] **Status:** `DONE` (Merged into `main` via PR #8)
- **Assignee:** `Hitesh`
- **Branch:** `hitesh`
- **Phase:** Phase 4B — Extension Architecture & MV3 Refactor
- **Priority:** `High`
- **Depends On:** `ESK-002` *(can start immediately after `ESK-002` merges!)*
- **Traceability:** SRS §2.1, §2.4, §4.1, §4.3, `NFR-PORT-1`, `NFR-SEC-1`, `NFR-REL-1`

#### User Story
As a browser extension developer, I want Eskay v3 packaged as a standalone Manifest V3 Side Panel and Popup extension with local WebAssembly CSP enabled, so that users can author and expand prompts for any target LLM offline without relying on third-party site injection CSP.

#### Detailed Requirements & Context
- Refactor `eskay/manifest.json` for Eskay v3 (`"version": "3.0.0"`, `"name": "Eskay — On-Device Prompt Expander"`):
  - Configure `"side_panel": { "default_path": "panel.html" }` and `"action": { "default_popup": "panel.html" }` (or dedicated popup/side-panel toggle) with `"permissions": ["storage", "sidePanel", "clipboardWrite"]`.
  - Remove mandatory `claude.ai`-only restriction for the primary v3 product flow (`SRS §2.1`: "usable before pasting a prompt into any target LLM interface"); keep optional legacy v1 utilities cleanly separated in `eskay/legacy/` or toggleable if desired so existing v1 tests don't break unexpectedly, OR clearly document what stays vs. evolves.
  - Add `"content_security_policy": { "extension_pages": "script-src 'self' 'wasm-unsafe-eval'; object-src 'self'" }` so bundled `onnxruntime-web` WASM executes offline with zero remote CDN fetches (`NFR-SEC-1`, `NFR-REL-1`).
  - Declare `eskay/schemas/schemas.v1.json` (synced from `schemas/schemas.v1.json`) and `eskay/model/*` + `eskay/vendor/*` inside `web_accessible_resources` / local bundle.
- Create `eskay/src/background.js` (minimal MV3 service worker solely to open `sidePanel` on action click if configured, zero prompt processing).
- Create `eskay/panel.html` and `eskay/styles/panel.css` matching Eskay's dark/light CSS token system.

#### Subtasks
- [x] Update `eskay/manifest.json` for MV3 Side Panel / Action Popup, minimal permissions, and `wasm-unsafe-eval` CSP.
- [x] Sync `schemas/schemas.v1.json` into `eskay/schemas/schemas.v1.json` via a reproducible sync check so schemas never drift.
- [x] Create `eskay/panel.html`, `eskay/src/background.js`, and `eskay/styles/panel.css` layout skeleton.
- [x] Verify extension loads cleanly via `chrome://extensions/` (Developer Mode) on Chrome and Edge with zero console/CSP errors.
- [x] Verify existing baseline unit tests (`test/`) still run or update legacy path pointers cleanly without regressions.

#### Acceptance Criteria
- Extension loads cleanly in Chromium MV3 (`chrome://extensions/` and `edge://extensions/`) with zero manifest warnings or CSP violations.
- Side panel / popup opens on any tab (offline or online, not tied to `claude.ai`).
- Network tab shows **zero outbound network requests** on extension load (`NFR-SEC-1`).

#### Edge Cases
- Browser versions where `chrome.sidePanel` isn't available (older Chromium) — cleanly fall back to `action.default_popup` (`NFR-PORT-1`).
- Dark vs. light OS theme preference switching inside extension side panel.

#### Test Cases
- `TC-011-1`: Automated manifest validation script verifies valid JSON, MV3 `manifest_version: 3`, `wasm-unsafe-eval` CSP present, and zero external CDN URLs.
- `TC-011-2`: Manual/headless load test confirms `panel.html` mounts with 0 uncaught console errors.

#### Definition of Done
- [x] All subtasks checked off.
- [x] Manifest validation and smoke load tests pass.
- [x] `Docs/TASK_LIST.md` updated, zero conflicts with `main`, pushed to `hitesh`, PR #8 merged into `main`.

---

### ESK-012: Build Extension UI, Input Validator & Editable Structured Output
- [x] **Status:** `DONE` (Merged into `main` via PR #8)
- **Assignee:** `Hitesh`
- **Branch:** `hitesh`
- **Phase:** Phase 4B — Core Extension UI
- **Priority:** `High`
- **Depends On:** `ESK-011`
- **Traceability:** SRS `FR-INP-1..3`, `FR-EXP-3..5`, `NFR-USE-2`, §4.1, §6.1

#### User Story
As an end user, I want a clean extension UI to type my rough idea (with character limit feedback), inspect the detected domain, edit every generated schema section inline, regenerate, and copy/export the finished prompt, so that I can prepare a polished prompt before pasting into any LLM.

#### Detailed Requirements & Context
- Build `eskay/src/panel.js` + modular UI components in `eskay/panel.html` & `eskay/styles/panel.css`:
  1. **Input Composer (`FR-INP-1..3`)**:
     - Textarea with configurable character limit (default `1,000` chars from config), live character counter (`e.g. 240 / 1,000`), and clear inline error/truncation notice if user exceeds or pastes > max length (`FR-INP-2`).
     - Ensure raw input lives **only in memory / transient session** unless the user explicitly clicks a local "Save Draft" control (`FR-INP-3`).
     - Submit button (`Expand Prompt`) + keyboard shortcut (`Ctrl/Cmd + Enter`).
  2. **Structured Output Editor (`FR-EXP-3..5`, `NFR-USE-2`)**:
     - Render each schema section (`Objectives`, `Core Features`, etc.) as an expandable/editable card with distinct visual header (`SRS §4.1`) and inline `<textarea>` / auto-sizing editor so users edit any section directly inside the panel (`NFR-USE-2`).
     - Track per-section edit diffs (original generated text vs. user-edited text) for the personalization layer (`ESK-016`).
  3. **Action Controls (`FR-EXP-4..5`)**:
     - **Regenerate**: re-runs expansion for the same (possibly edited) input.
     - **Copy to Clipboard**: assembles ordered schema headers + edited section contents into clean Markdown and copies via `navigator.clipboard.writeText` with confirmation toast.
     - **Export `.md`**: optional clean download of the structured prompt.
  4. **Settings Drawer Shell**: placeholders wired for Full-Power Mode toggle (`ESK-017`) and Reset Personalization (`ESK-016`).
- Wire UI temporarily to `eskay/src/mockInferenceAdapter.js` (from `ESK-002`) so full visual UX works immediately!

#### Subtasks
- [x] Implement input composer with configurable character limit validation, paste truncation warning, and transient session handling (`FR-INP-1..3`).
- [x] Implement domain indicator pill + structured section card renderer with inline editing and auto-resize (`FR-EXP-3`, `NFR-USE-2`).
- [x] Implement **Regenerate**, **Copy to Clipboard** (clean assembled Markdown), and **Export `.md`** actions (`FR-EXP-4..5`).
- [x] Add section edit-tracking hook emitting events `{ sectionId, beforeLength, afterLength, editRatio }` for `ESK-016`.
- [x] Build settings drawer UI layout and loading/skeleton state during model inference.

#### Acceptance Criteria
- Inputs `<= 1,000` chars submit cleanly; inputs `> 1,000` chars show clear warning/rejection or controlled truncation notice (`FR-INP-2`).
- Reloading the browser does NOT retain raw input text by default (`FR-INP-3`).
- Every section of the generated schema output is editable inline, and Copy-to-Clipboard copies the user's edited text with exact schema section headers in order.

#### Edge Cases
- Pasting 5,000 characters via Ctrl+V — handle gracefully with clear notification instead of silent slicing.
- Empty/whitespace-only submit button disabled cleanly.
- `navigator.clipboard.writeText` permission edge case in popup/side panel — add `execCommand('copy')` fallback.
- Rapid double-clicks on `Expand` or `Regenerate` — disable/debounce while generation is in-flight.

#### Test Cases
- `TC-012-1`: Input validator unit test checks `0`, `1`, `1000`, and `1001` char strings against `FR-INP-1..2`.
- `TC-012-2`: Clipboard formatter unit test verifies edited sections assemble in exact schema order without dropping user edits.
- `TC-012-3`: Regenerate state test confirms regenerating clears/updates output cleanly while preserving current input.

#### Definition of Done
- [x] All subtasks checked off.
- [x] UI unit tests pass; live interactive walk-through verified in browser with mock adapter.
- [x] `Docs/TASK_LIST.md` updated, zero conflicts with `main`, pushed to `hitesh`, PR #8 merged into `main`.

---

### ESK-013: Implement Domain Schema Selector & Ambiguity Gate UI Flow
- [x] **Status:** `DONE` (Merged into `main` via PR #8)
- **Assignee:** `Hitesh`
- **Branch:** `hitesh`
- **Phase:** Phase 4B — Ambiguity Gate UX & Domain Routing
- **Priority:** `High`
- **Depends On:** `ESK-012`
- **Traceability:** Plan v3 §5.1, §8; SRS `FR-SCH-1..3`, `FR-AMB-1..5`, `NFR-USE-1`, §6.1

#### User Story
As an end user with a rough idea, I want Eskay to automatically detect the right domain schema (or fall back to Generic) and ask me at most one clarifying question when critical details are missing — with an easy option to answer, skip, or dismiss — so that I get tailored prompts with minimal friction.

#### Detailed Requirements & Context
- Build `eskay/src/schemaSelector.js` + `eskay/src/ambiguityGate.js`:
  - Load schemas and default thresholds dynamically from `eskay/schemas/schemas.v1.json` (`FR-SCH-3`, `FR-AMB-5`).
  - Route to `generic` automatically whenever `domainConfidence < domain_confidence_threshold` (`FR-SCH-2`), and allow the user to inspect/override the detected domain pill if they want.
  - Evaluate `ambiguityScore` against the effective threshold (`base_threshold + personalization_offset`).
- Build **Clarifying Question Card UI** in `panel.html` / `panel.js`:
  - When `isAmbiguous === true`, pause expansion and show **exactly one** targeted clarifying question (`NFR-USE-1`), displaying which high-impact slot(s) triggered it (optional subtle hint).
  - Provide three explicit user actions (`FR-AMB-3`):
    1. **Answer & Expand**: submits answer text to `expandPrompt({ ..., clarificationAnswer })`.
    2. **Skip & Expand with Defaults**: triggers expansion using schema default assumptions (`clarificationAnswer = null`) and emits local personalization event `question_skipped` (`FR-AMB-4`).
    3. **Dismiss / Cancel**: returns to editable rough input without generating.
  - Ensure **at most 1 question** is ever asked per expansion request (`SRS §1.5`, `NFR-USE-1`).

#### Subtasks
- [x] Implement `eskay/src/schemaSelector.js` loading versioned `schemas.v1.json`, handling threshold-based `generic` fallback, and exposing manual domain override.
- [x] Implement `eskay/src/ambiguityGate.js` evaluating confidence scores against versioned threshold and enforcing the strict max-1-question state machine.
- [x] Build Clarifying Question UI card with **Answer & Expand**, **Skip (Use Defaults)**, and **Dismiss** controls.
- [x] Emit local gate telemetry events (`asked`, `answered`, `skipped`, `bypassed_clear`) to the event bus for `ESK-016`.
- [x] Write unit tests (`test/gate-ui-logic-test.js`) covering boundary scores, skip flow, and generic fallback.

#### Acceptance Criteria
- Ambiguous input below threshold triggers exactly 1 question card; clear input at/above threshold proceeds directly to expansion.
- Skipping the question immediately generates a complete schema expansion using domain defaults and records the skip signal (`FR-AMB-4`).
- Low domain confidence switches cleanly to `generic` schema and displays `"Generic"` in the domain badge (`FR-SCH-2`).
- Clicking Regenerate on an already-clarified prompt does NOT ask a second clarifying question (`NFR-USE-1`).

#### Edge Cases
- Confidence score exactly equal to `ambiguity_threshold` — define deterministic `>=` vs `<` rule (`< threshold` asks, `>= threshold` expands) and test boundary values (`threshold - 0.001`, `threshold`, `threshold + 0.001`).
- User clicks **Answer & Expand** with empty text — treat cleanly as Skip or prompt inline validation without crashing.
- User manually edits the original input after a question is displayed — reset gate state cleanly so stale questions aren't paired with new prompts!

#### Test Cases
- `TC-013-1`: Boundary unit tests around `ambiguity_threshold` verify exact ask vs. expand transitions.
- `TC-013-2`: Domain fallback test confirms `domainConfidence < domain_confidence_threshold` selects `generic`.
- `TC-013-3`: Max-1-question invariant test confirms state machine cannot enter a second clarification turn for the same request.

#### Definition of Done
- [x] All subtasks checked off.
- [x] `node test/gate-ui-logic-test.js` passes 100%.
- [x] `Docs/TASK_LIST.md` updated, zero conflicts with `main`, pushed to `hitesh`, PR #8 merged into `main`.

---

### ESK-014: Integrate ONNX Runtime Web Inference & Client Tokenizer
- [ ] **Status:** `TODO`
- **Assignee:** `Hitesh`
- **Branch:** `hitesh`
- **Phase:** Phase 4B — On-Device ML Runtime
- **Priority:** `High`
- **Depends On:** `ESK-010`, `ESK-013`
- **Traceability:** Plan v3 §5.2, §10; SRS §2.4, §4.3, `NFR-REL-1`, `NFR-REL-2`, `NFR-PORT-1`

#### User Story
As an extension developer, I want to replace the mock adapter with real local `onnxruntime-web` inference and JS tokenization loading Sandosh's INT8 ONNX model bundle, so that Eskay v3 runs genuinely on-device and completely offline inside Chrome/Edge.

#### Detailed Requirements & Context
- Bundle `onnxruntime-web` JS + local WASM binaries (`ort-wasm-simd-threaded.wasm`, etc.) inside `eskay/vendor/ort/` (zero CDN URLs — strict `NFR-SEC-1` & `NFR-REL-1` compliance!).
- Build `eskay/src/tokenizerClient.js` implementing exact tokenizer loading from `eskay/model/tokenizer.json` (BPE / WordPiece / SentencePiece matching `ESK-006`/`ESK-010` parity cases).
- Build `eskay/src/onnxEngine.js` implementing `Docs/INFERENCE_CONTRACT.md`:
  - Read `eskay/model/model_manifest.json` and initialize `ort.InferenceSession.create()` (try WebGPU if available & verified stable, otherwise WASM SIMD threads, with single-thread WASM safe fallback if `SharedArrayBuffer` / COOP-COEP isn't active in extension pages).
  - Cache loaded `InferenceSession` in memory (and IndexedDB/Cache Storage if model is fetched once, or read directly from bundled `chrome.runtime.getURL('model/...')` per Plan v3 §10).
  - Run Domain Classification, Ambiguity Scoring, Clarifying Question generation (or fallback to schema question templates when confidence is low), and Expansion token generation loop (with KV-cache handling if causal/decoder).
  - Catch any WASM/WebGPU initialization or OOM error cleanly and raise structured `InferenceUnavailableError` so `ESK-017` surfaces graceful fallback (`NFR-REL-2`).

#### Subtasks
- [ ] Bundle `onnxruntime-web` and `.wasm` assets locally in `eskay/vendor/ort/` and configure `ort.env.wasm.wasmPaths`.
- [ ] Implement `eskay/src/tokenizerClient.js` and verify 100% token ID parity against Sandosh's 20 test cases (`TC-006-1`).
- [ ] Implement `eskay/src/onnxEngine.js` loading `eskay/model/` INT8 weights, executing ambiguity/domain/question/expansion inference cleanly offline.
- [ ] Wire `onnxEngine.js` as the default backend behind `inferenceAdapter.js` (keeping mock mode selectable for unit testing).
- [ ] Add model-loading progress indicator in `panel.js` (first-load warmup) and structured error handling for unsupported hardware/WASM failures.

#### Acceptance Criteria
- Works 100% offline (tested with Chrome DevTools Network set to **Offline**) with zero remote model or WASM downloads.
- JS tokenizer produces identical IDs to Python tokenizer across all parity fixtures.
- Real student ONNX model runs end-to-end on the Avatar Ikran prompt and populates domain, ambiguity score, clarifying question, and expansion logits.

#### Edge Cases
- MV3 extension pages lacking `Cross-Origin-Isolated` header (`crossOriginIsolated === false`) — `numThreads` in `ort.env.wasm` must detect `SharedArrayBuffer` availability and fall back to `numThreads = 1` instead of throwing!
- Multiple concurrent clicks triggering duplicate `InferenceSession.create()` calls — use a singleton promise lock for session initialization.
- Memory leak across repeated regenerations — explicitly `.dispose()` intermediate `ort.Tensor` allocations!

#### Test Cases
- `TC-014-1`: Tokenizer parity test suite passes 20/20 strings in JS matching `ESK-006`.
- `TC-014-2`: Offline browser test (DevTools Offline mode) runs inference cleanly without network failures.
- `TC-014-3`: Simulated WASM load failure throws `InferenceUnavailableError` cleanly without freezing UI.

#### Definition of Done
- [ ] All subtasks checked off.
- [ ] Tokenizer parity and offline ORT Web integration tests pass.
- [ ] `Docs/TASK_LIST.md` updated, zero conflicts with `main`, pushed to `hitesh`, PR created to `main`.

---

### ESK-015: Implement JS Constrained Decoding & Latency Instrumentation
- [ ] **Status:** `TODO`
- **Assignee:** `Hitesh`
- **Branch:** `hitesh`
- **Phase:** Phase 4B — Constrained Decoding & Latency Target
- **Priority:** `High`
- **Depends On:** `ESK-014`
- **Traceability:** Plan v3 §5.3, §7, §10; SRS `FR-EXP-1`, `FR-EXP-2`, `NFR-PERF-1`, `NFR-MAINT-1`

#### User Story
As an extension developer, I want JavaScript constrained/template-guided decoding matching Sandosh's Python specification along with latency instrumentation, so that the on-device model produces 100% schema-conforming sections inside our 3–5 second mid-range latency budget.

#### Detailed Requirements & Context
- Port `Docs/CONSTRAINED_DECODING_SPEC.md` (`ESK-009`) into `eskay/src/constrainedDecoder.js`:
  - State machine tracking active schema section index (`0 .. sections.length - 1`), forcing exact section headers from `eskay/schemas/schemas.v1.json`, preventing premature EOS before final `Summary`, blocking duplicate headers, and honoring per-section token budgets (`verbosityOverrides`).
  - Progressive streaming hook so UI cards can render section-by-section as tokens decode (dramatically improving perceived responsiveness!).
  - Strict parser + structural validator ensuring output maps cleanly into `{ id, header, content }[]` for the editable UI (`ESK-012`).
- Add built-in latency timer instrumenting: `modelLoadMs`, `ambiguityMs`, `expansionMs`, `tokensGenerated`, `tokensPerSec`, `totalEndToEndMs`.
- Benchmark on Hitesh's dev machine and optimize hot loops (typed-array `Float32Array` logit masking, avoiding per-token JS array allocations, KV-cache tensor reuse) until mid-range latency hits `<= 3–5s` (`NFR-PERF-1`).

#### Subtasks
- [ ] Implement `eskay/src/constrainedDecoder.js` matching `Docs/CONSTRAINED_DECODING_SPEC.md`.
- [ ] Verify parity against `test/fixtures/constrained_decoding_cases.json` (`ESK-009`).
- [ ] Wire progressive section rendering + typed-array logit masking in `onnxEngine.js`.
- [ ] Implement latency instrumentation logging (dev/stats badge optional) and optimize hot paths to meet `NFR-PERF-1`.
- [ ] Write unit tests `test/constrained-decoder-js-test.js`.

#### Acceptance Criteria
- 100% parity with `test/fixtures/constrained_decoding_cases.json`.
- End-to-end schema expansion outputs strictly match `schemas.v1.json` section headers and order on every run (`FR-EXP-2`).
- Measured median latency meets `<= 3–5s` target on mid-range hardware (`NFR-PERF-1`).

#### Edge Cases
- Model hits global `maxNewTokens` mid-section before reaching `Summary` — gracefully force transition to remaining required header(s) or append concise fallback section so output never renders broken/incomplete!
- Verbosity set to `concise` vs `detailed` — verify section token budget adjusts cleanly without truncating mid-word if possible (stop at sentence/newline boundary near cap).

#### Test Cases
- `TC-015-1`: `node test/constrained-decoder-js-test.js` passes 100% of fixture test cases (premature EOS block, duplicate header block, section transitions).
- `TC-015-2`: End-to-end expansion test across all enabled domains validates 100% schema compliance.

#### Definition of Done
- [ ] All subtasks checked off.
- [ ] JS constrained decoder tests pass; latency verified against `NFR-PERF-1`.
- [ ] `Docs/TASK_LIST.md` updated, zero conflicts with `main`, pushed to `hitesh`, PR created to `main`.

---

### ESK-016: Implement On-Device Personalization Engine & Settings Reset
- [ ] **Status:** `TODO`
- **Assignee:** `Hitesh`
- **Branch:** `hitesh`
- **Phase:** Phase 5 — On-Device Personalization
- **Priority:** `Medium-High`
- **Depends On:** `ESK-013` *(plus `ESK-015` for verbosity integration)*
- **Traceability:** Plan v3 §9, §15 (Phase 5); SRS `FR-PER-1..4`, `FR-AMB-4`, `NFR-SEC-1`, §6.2, §7.1

#### User Story
As a repeat user, I want Eskay to learn privately on my device from which sections I edit, whether I skip clarifying questions, and which domains I use most, so that over time it asks fewer unnecessary questions and matches my preferred level of detail — with a one-click reset option.

#### Detailed Requirements & Context
- Build `eskay/src/personalizer.js` stored strictly locally in `chrome.storage.local` (`FR-PER-4`: **zero off-device transmission**):
  - **Signals tracked per session (`FR-PER-1`)**:
    1. Per-section edit signal: unchanged vs. shortened vs. expanded/rewritten heavily.
    2. Ambiguity gate signal: `answered` vs. `skipped` (`FR-AMB-4`).
    3. Outcome signal: `accepted` (copied/exported) vs. `regenerated`.
    4. Domain usage counts + explicit slot answers (e.g., user repeatedly specifies `"PC / Unreal Engine 5"`).
  - **Lightweight Adaptation Engine (`Plan §9`, `FR-PER-2`)**:
    - Maintain exponentially-weighted preference vectors (or lightweight contextual bandit per domain) updating:
      - `sectionVerbosity[domainId][sectionId]` (`concise` | `normal` | `detailed`) fed into constrained decoding (`ESK-015`).
      - `ambiguityThresholdOffset[domainId]` (bounded shift: users who consistently skip get slightly fewer questions; users who regenerate heavily or answer carefully get calibrated elicitation).
      - `domainDefaultSlots[domainId][slotId]` (remembers recurring platform/tone defaults so redundant questions stop triggering!).
  - **Reset Control (`FR-PER-3`)**:
    - Wire `"Reset Personalization Data"` button in Settings drawer with confirmation prompt, clearing all `eskay_personalization_*` keys in `chrome.storage.local` and resetting offsets to `0`.

#### Subtasks
- [ ] Design local state schema (`eskay_personalization_v1`) in `chrome.storage.local` with bounded storage size.
- [ ] Implement `eskay/src/personalizer.js` recording edit ratios, skip/answer, accept/regenerate, and recurring slot defaults.
- [ ] Implement adaptation update rules for section verbosity, bounded ambiguity threshold adjustment, and domain defaults.
- [ ] Wire `personalizer.js` into `panel.js`, `ambiguityGate.js`, and `constrainedDecoder.js`.
- [ ] Implement Settings `"Reset Personalization"` UI action + confirmation (`FR-PER-3`).
- [ ] Write unit tests `test/personalizer-test.js` covering simulated multi-session traces and reset (`SRS §7.1`).

#### Acceptance Criteria
- Signals persist across browser popup/side-panel close & reopen via `chrome.storage.local`.
- Simulated sequence of 5 consecutive `skipped` questions lowers asking aggressiveness (raises or shifts threshold cleanly within safe bounds).
- Simulated sequence of shortening edits on `Reasoning` shifts `Reasoning` verbosity preference toward `concise`.
- Clicking Reset Personalization clears all stored personalization state back to factory defaults (`FR-PER-3`).

#### Edge Cases
- Threshold drift running away to `0.0` (never asks) or `1.0` (always asks) — clamp threshold offset within safe documented bounds (e.g., `±0.20`).
- Corrupted JSON in `chrome.storage.local` — recover cleanly to defaults without crashing extension.
- First-time user with zero history — personalization layer acts as neutral pass-through (`offset = 0`).

#### Test Cases
- `TC-016-1`: `node test/personalizer-test.js` simulates 10 sessions of skips, edits, accepts, and regenerates and asserts exact expected verbosity/threshold directionality & bounded clamping.
- `TC-016-2`: Reset unit test confirms all personalization storage keys return to initial empty state.

#### Definition of Done
- [ ] All subtasks checked off.
- [ ] `node test/personalizer-test.js` passes 100%.
- [ ] `Docs/TASK_LIST.md` updated, zero conflicts with `main`, pushed to `hitesh`, PR created to `main`.

---

### ESK-017: Implement Opt-In Full-Power Hosted Fallback & Graceful Error UI
- [ ] **Status:** `TODO`
- **Assignee:** `Hitesh`
- **Branch:** `hitesh`
- **Phase:** Phase 5 — Hosted Fallback & Reliability
- **Priority:** `Medium`
- **Depends On:** `ESK-015`
- **Traceability:** Plan v3 §10; SRS `FR-FBK-1..3`, `NFR-SEC-2`, `NFR-REL-2`, §6.3

#### User Story
As a user who occasionally wants teacher-scale quality or whose device fails local WebAssembly inference, I want an explicit opt-in "Full-Power Mode" with clear network/cost disclosures and graceful error fallback, so that I always have a working, transparent experience.

#### Detailed Requirements & Context
- Build `eskay/src/hostedFallback.js` implementing `Docs/INFERENCE_CONTRACT.md` against the Anthropic Claude HTTPS API (`FR-FBK-3`):
  - Reuses **exact same** `schemas/schemas.v1.json` schemas and ambiguity-gate flow (ask at most 1 clarifying question, populate exact schema sections, populate editable UI).
  - **Default OFF** (`FR-FBK-1`). Only active when user explicitly flips `"Enable Full-Power Mode"` in Settings after reading a clear warning banner: *"Requires internet access, sends your prompt over HTTPS to Anthropic's API, and incurs API charges on your key."* (`FR-FBK-2`, `NFR-SEC-2`).
  - User enters their own Anthropic API key locally in `chrome.storage.local` (password-masked field, never transmitted anywhere except `https://api.anthropic.com` over TLS during an active request).
- **Graceful Degradation (`NFR-REL-2`)**:
  - When `onnxEngine.js` throws `InferenceUnavailableError` (unsupported browser/hardware or WASM load failure), render a clear, friendly error banner with retry option and one-click shortcut to enable/switch to Full-Power Mode rather than failing silently!
- Update `eskay/manifest.json` `host_permissions` ONLY if required by `fetch('https://api.anthropic.com/...')` from extension context (document why minimal HTTPS permission exists strictly for explicit opt-in Full-Power Mode; zero requests ever fire in default mode).

#### Subtasks
- [ ] Add Full-Power Mode toggle, explicit network/cost consent warning, and masked API key input in Settings view (`FR-FBK-1..2`).
- [ ] Implement `eskay/src/hostedFallback.js` calling Anthropic Messages API over HTTPS with schema-enforced prompt and JSON/section parser (`FR-FBK-3`).
- [ ] Add mode indicator badge (`On-Device` vs. `Full-Power`) in panel header so user always knows which engine is active.
- [ ] Wire `InferenceUnavailableError` handler in `panel.js` displaying actionable error UI + Full-Power Mode offer (`NFR-REL-2`).
- [ ] Write unit tests `test/hosted-fallback-test.js` with mocked `fetch` verifying consent guard, HTTPS-only URL, header/schema parity, and error handling.

#### Acceptance Criteria
- With Full-Power Mode OFF (default), zero HTTPS requests ever execute; API key input is ignored.
- Enabling Full-Power Mode requires viewing explicit network & cost notice (`FR-FBK-2`).
- Simulated ONNX inference failure surfaces clear UI error state + Full-Power Mode fallback option (`NFR-REL-2`).
- Full-Power output populates the exact same editable schema cards & ambiguity gate UI (`FR-FBK-3`).

#### Edge Cases
- User enables Full-Power Mode without providing an API key or provides an invalid key (`401`) — show clear inline error, offer revert to On-Device mode.
- User is offline while Full-Power Mode is enabled — detect network error cleanly and offer one-click switch back to On-Device mode.
- API returns extra prose around schema — parser strips preamble and validates against `schemas.v1.json`.

#### Test Cases
- `TC-017-1`: `node test/hosted-fallback-test.js` confirms `fetch` is never called when opt-in flag is `false`.
- `TC-017-2`: Mocked API response test parses all domains cleanly and enforces `https://` protocol.
- `TC-017-3`: Simulated ONNX error triggers fallback prompt banner instead of unhandled rejection.

#### Definition of Done
- [ ] All subtasks checked off.
- [ ] `node test/hosted-fallback-test.js` passes 100%.
- [ ] `Docs/TASK_LIST.md` updated, zero conflicts with `main`, pushed to `hitesh`, PR created to `main`.

---

### ESK-018: Build Extension Unit, Integration, Cross-Browser & Perf Test Suite
- [ ] **Status:** `TODO`
- **Assignee:** `Hitesh`
- **Branch:** `hitesh`
- **Phase:** Phase 5 — Software Verification & Dogfooding Prep
- **Priority:** `High`
- **Depends On:** `ESK-016`, `ESK-017`
- **Traceability:** SRS §7 (7.1–7.5), `NFR-PERF-1`, `NFR-PORT-1`

#### User Story
As the extension QA/dev lead, I want an automated software verification suite covering unit, end-to-end integration, regression dev-set, cross-browser MV3 loading, and latency profiling, so that we catch bugs and regressions before formal evaluation and packaging.

#### Detailed Requirements & Context
- Implement unified test suite covering every requirement in **SRS §7**:
  1. **Unit Tests (`SRS §7.1`)**: single command runner `test/run_v3_tests.js` running schema validators, ambiguity-gate boundary checks, personalization state & reset tests, constrained decoder parity, and hosted fallback guards.
  2. **End-to-End Integration Tests (`SRS §7.2`)**: automated headless Playwright/Puppeteer extension test (or comprehensive browser harness `test/v3_integration_runner.html`) testing:
     - Full flow `rough input -> domain select -> ambiguity check -> clarifying question -> answer -> constrained expansion -> edit -> copy` across all enabled domains + `generic`.
     - Skip clarifying question flow (`FR-AMB-4`).
     - Simulated on-device inference failure -> graceful error + Full-Power offer (`NFR-REL-2`).
  3. **Cross-Browser Verification (`SRS §7.2`, `NFR-PORT-1`)**: verify unpacked extension loads and executes cleanly in **Chrome** and **Microsoft Edge** (and Brave if available).
  4. **Performance Benchmark (`SRS §7.3`, `NFR-PERF-1`)**: run fixed dev-set latency benchmark (both cold load and warm inference) and log numbers.
  5. **Regression Dev-Set (`SRS §7.5`)**: script re-running a fixed 25-prompt dev regression subset (`test/fixtures/dev_regression_prompts.json` — strictly disjoint from `test_frozen.jsonl`!) checking zero crashes and 100% schema compliance.

#### Subtasks
- [ ] Create unified Node test runner `test/run_v3_tests.js` executing all v3 JS unit suites.
- [ ] Create Playwright/browser integration test verifying end-to-end flows in unpacked MV3 extension context (or documented browser test runner if Playwright unavailable).
- [ ] Run regression dev-set (`25` prompts across all domains) verifying 100% schema compliance and zero console errors.
- [ ] Test unpacked extension on Chrome and Edge (`NFR-PORT-1`) and record latency + browser versions in `test/reports/v3_qa_report.md`.
- [ ] Conduct initial internal team dogfooding pass (Plan v3 §15 Phase 5, SRS §7.4) and resolve P0/P1 UI friction bugs.

#### Acceptance Criteria
- 100% of unit & integration test assertions pass with zero skipped tests.
- 25/25 dev regression prompts produce valid schema outputs without crashes.
- Chrome and Edge cross-browser verification documented with zero CSP or MV3 errors.

#### Edge Cases
- Extension side panel resized narrow (320px width) — ensure buttons/cards wrap cleanly without horizontal overflow.
- Repeated consecutive expansions (20 runs in a row) — verify memory usage remains flat (`ort.Tensor` disposal check).

#### Test Cases
- `TC-018-1`: `node test/run_v3_tests.js` exits `0` with all unit suites passing.
- `TC-018-2`: End-to-end Playwright/browser test completes Avatar Ikran (ask -> answer -> edit -> copy) and skip-question flows cleanly.
- `TC-018-3`: Memory stress loop (20 sequential expansions) completes with 0 OOM errors.

#### Definition of Done
- [ ] All subtasks checked off.
- [ ] Unified test suite + integration + regression tests pass; `test/reports/v3_qa_report.md` committed.
- [ ] `Docs/TASK_LIST.md` updated, zero conflicts with `main`, pushed to `hitesh`, PR created to `main`.

---

### ESK-019: Build Clean Production Packaging Script & Store-Ready `eskay.zip`
- [ ] **Status:** `TODO`
- **Assignee:** `Hitesh`
- **Branch:** `hitesh`
- **Phase:** Phase 5 — Product Release Packaging
- **Priority:** `High`
- **Depends On:** `ESK-018`
- **Traceability:** SRS `FR-EVL-4`, `NFR-SEC-1`, `NFR-PORT-1`

#### User Story
As the extension lead, I want an automated packaging script that builds a clean, store-ready `eskay.zip` excluding all development, ML training, and evaluation harness files, so that the shipped product strictly satisfies privacy, size, and `FR-EVL-4` requirements.

#### Detailed Requirements & Context
- Build `scripts/package_extension.mjs` (or cross-platform Node/Python script working on Windows & macOS):
  - Copies only production assets from `eskay/` (`manifest.json`, `panel.html`, `icons/`, `model/`, `schemas/`, `src/`, `styles/`, `vendor/`).
  - Explicitly **excludes** `eskay/eval/`, `ml/`, `eval/`, `test/`, `.env`, `*.map`, and any dev-only mocks/fixtures (`FR-EVL-4`: "The evaluation harness is a development/research tool and shall not be included in the distributed end-user extension").
  - Audits `manifest.json` permissions, CSP, and bundled file sizes; scans bundled JS for forbidden external CDN URLs (`huggingface.co`, `jsdelivr.net`, etc.) in default flow.
  - Emits `dist/eskay-v3.zip` (and updates root `eskay.zip` if desired) + packaging report (`dist/package_manifest.json`).
- Verify unpacked extraction of the built zip loads and runs offline in Chrome/Edge!

#### Subtasks
- [ ] Write cross-platform packaging script `scripts/package_extension.mjs` with strict allowlist + `FR-EVL-4` exclusion guard.
- [ ] Add automated post-build audit verifying zero `eval/`/`ml/`/`test/` files and zero remote CDN references in the zip archive.
- [ ] Generate packaged zip and load-test the extracted zip in Chrome Developer Mode offline.
- [ ] Document Chrome Web Store / Edge Add-ons submission metadata checklist in `Docs/STORE_LISTING_CHECKLIST.md`.

#### Acceptance Criteria
- Zip package builds cleanly in one command on both Windows and macOS.
- Audit assertion confirms zero evaluation harness or ML training scripts exist inside the archive (`FR-EVL-4`).
- Extracted zip runs end-to-end offline in Chrome with 0 errors.

#### Edge Cases
- Symlinks or hidden `.DS_Store` / `Thumbs.db` files sneaking into archive — filter out OS junk files automatically.
- Missing `model/` weights when building — fail build loudly with clear instructions rather than shipping a broken empty extension!

#### Test Cases
- `TC-019-1`: `node scripts/package_extension.mjs --verify` exits `0`, prints exact zip byte size, and asserts `eval/` & `ml/` absence.
- `TC-019-2`: Unpacked zip smoke test in Chrome generates a full expansion offline.

#### Definition of Done
- [ ] All subtasks checked off.
- [ ] Packaging script and post-build audit pass 100%.
- [ ] `Docs/TASK_LIST.md` updated, zero conflicts with `main`, pushed to `hitesh`, PR created to `main`.

---

### ESK-020: Build Offline Dev-Only Downstream Evaluation Harness (`FR-EVL-1..4`)
- [ ] **Status:** `TODO`
- **Assignee:** `Pranav`
- **Branch:** `pranav`
- **Phase:** Phase 6 — Formal Evaluation Infrastructure
- **Priority:** `High`
- **Depends On:** `ESK-010`, `ESK-019`
- **Traceability:** Plan v3 §11.1–11.6, §15 (Phase 6); SRS `FR-EVL-1..4`, §8.1–8.5

#### User Story
As the evaluation and patent lead, I want a reproducible, dev-only evaluation harness that runs our frozen test set across raw, teacher, and student conditions against a fixed separate downstream LLM and presents blinded randomized outputs to peer raters, so that we obtain rigorous, unbiased proof for our product and patent claims.

#### Detailed Requirements & Context
- Strictly located in `eval/` (dev-only, excluded from `eskay.zip` per `FR-EVL-4`).
- Implement `eval/run_downstream_conditions.py`:
  - Reads the **frozen held-out test set** (`ml/data/test_frozen.jsonl`, 250–300 inputs from `ESK-003` — **freeze confirmation hash check; zero further model edits once evaluation begins**).
  - Generates prompt conditions per input (`FR-EVL-1`):
    1. `raw`: unexpanded rough input
    2. `teacher`: Claude teacher expansion
    3. `student_int8`: quantized ONNX student model expansion (using exact production runtime logic!)
    4. `student_fp32`: full-precision student expansion (for quantization ablation)
    5. `student_free_text`: unconstrained student expansion (for constrained decoding ablation)
    6. For inputs flagged ambiguous by the gate: `(a) expand_guessed_defaults` vs. `(b) ask_clarify_then_expand` (using collected/simulated user clarification answers!)
    7. *(Optional nice-to-have per Plan v3 §11.2 & §14)*: hosted prompt-generator baseline (e.g., OpenAI Playground prompt generator) if feasible.
  - Executes **all** prompt conditions against a **single, fixed downstream target LLM** that is **distinct from the Claude teacher** (e.g., GPT-4o-mini / Gemini Flash / open benchmark model — explicitly NOT Claude, preventing evaluator/self-preference bias per Plan v3 §11.1 & SRS §8.2!).
- Build **Blinded Human Rating Tool** (`eval/rater_app.html` or local Streamlit/web script `eval/rater_server.py`) (`FR-EVL-2`):
  - Randomizes condition order (`A` vs. `B` / multi-arm blinded IDs) with zero leakage of condition labels to raters.
  - Scores each downstream output on the defined rubric: **Specificity**, **Usefulness**, **Faithfulness to User Intent** (1–5 Likert scale + pairwise preference).
  - Exports structured rater CSV/JSON for multi-rater analysis.
- Implement `eval/analyze_results.py` (`FR-EVL-3`): computes **Cohen's kappa** / Fleiss' kappa inter-rater agreement, **Wilcoxon signed-rank** / **paired t-test** (with Shapiro-Wilk normality check & confidence intervals) for H1, H2, and H3, plus automated ambiguity precision/recall.

#### Subtasks
- [ ] Lock and checksum `ml/data/test_frozen.jsonl` (200–300 inputs) in `eval/FROZEN_TEST_LOCK.sha256`.
- [ ] Implement `eval/run_downstream_conditions.py` with resumable JSONL execution, cost guardrails, and fixed non-teacher downstream LLM execution.
- [ ] Implement blinded, randomized human rater interface (`eval/rater_app.html` / `eval/rater_server.py`) exporting anonymous rater score files.
- [ ] Implement `eval/analyze_results.py` computing inter-rater agreement (Cohen's/Fleiss' kappa), statistical significance tests (paired t-test / Wilcoxon), and LaTeX/Markdown tables.
- [ ] Write unit tests `eval/tests/test_stats_and_blinding.py` testing randomization blinding, kappa calculation, and Wilcoxon/t-test correctness on synthetic scores.

#### Acceptance Criteria
- Downstream target LLM is verified distinct from teacher model (`Claude`) in configuration guard.
- Blinded rater interface leaks zero condition metadata (`teacher`/`student`/`raw`) in DOM/payloads sent to raters.
- Statistical script outputs accurate p-values, effect sizes, confidence intervals, and inter-rater kappa on synthetic verification fixtures.

#### Edge Cases
- Downstream model refusal or transient API error — retry & track failed item IDs without misaligning paired samples!
- Ordinal skewed human ratings (non-normal distribution) — default automatically to non-parametric Wilcoxon signed-rank test when normality fails.
- Ties in pairwise comparisons or missing rater items — handle cleanly in kappa/paired stats.

#### Test Cases
- `TC-020-1`: `pytest eval/tests/test_stats_and_blinding.py` confirms blinding sanitizer strips all model/condition identifiers and statistical functions match `scipy.stats` reference values.
- `TC-020-2`: Dry run on 5 dummy inputs executes all conditions and renders properly in blinded rater UI.

#### Definition of Done
- [ ] All subtasks checked off.
- [ ] Unit tests and 5-input end-to-end dry run pass.
- [ ] `Docs/TASK_LIST.md` updated, zero conflicts with `main`, pushed to `pranav`, PR created to `main`.

---

### ESK-021: Execute H1/H2/H3 Human Evaluation, Statistical Tests, Ablations & 3-Tier Latency
- [ ] **Status:** `TODO`
- **Assignee:** `Pranav`
- **Branch:** `pranav`
- **Phase:** Phase 6 — Formal Evaluation & Benchmarking
- **Priority:** `High`
- **Depends On:** `ESK-020`
- **Traceability:** Plan v3 §11.1–11.6, §15 (Phase 6); SRS `NFR-PERF-1`, `NFR-PERF-2`, §8.1–8.5

#### User Story
As the evaluation and patent lead, I want to run our complete formal evaluation across H1/H2/H3, all four ablations, and three hardware device tiers with 2–3 peer raters, so that we have empirical, statistically tested proof of Eskay v3's product value and patentable technical improvements.

#### Detailed Requirements & Context
- Execute `eval/run_downstream_conditions.py` across the full frozen test set (200–300 inputs, budget ~$10–20 per Plan v3 §13).
- Coordinate **2–3 peer raters** (e.g., Pranav, Sandosh, Hitesh, and/or recruited peers) scoring blinded downstream outputs; compute inter-rater reliability (`Cohen's kappa`) and run statistical significance tests (`eval/analyze_results.py`):
  - **H1 (Distillation Fidelity)**: Student INT8 vs. Teacher — report mean/median scores, 95% CI, p-value, and equivalence/non-inferiority analysis.
  - **H2 (Value-Add over Raw)**: Expanded vs. Raw input (+ hosted baseline if included) — verify statistically significant gain.
  - **H3 (Elicitation vs. Guessing)**: Ambiguity Gate Ask+Clarify vs. Immediate Guess on ambiguous inputs + standalone Ambiguity Classifier Precision/Recall on human-labeled test subset.
- Run all **4 required ablations** (`Plan §11.4`, `SRS §8.3`):
  1. Schema-guided (constrained) vs. Free-text generation
  2. Quantized INT8 vs. Full-precision FP32 student model
  3. Personalization ON vs. OFF (accept-without-edit rate over simulated/real multi-session history)
  4. Ambiguity-gate threshold sensitivity curve (quality vs. question-frequency friction trade-off)
- Compile **Cost & 3-Tier Hardware Latency Table (`NFR-PERF-2`, `Plan §11.5`)**:
  - Benchmark extension across **3 device tiers**: High-end (e.g., Sandosh's MacBook M5 Pro), Mid-range laptop (Hitesh/Pranav's laptop), Low-end/older device (or CPU-throttled tier).
  - Report marginal cost per request (`$0` on-device vs. hosted), median & p95 latency, and offline capability (`Yes` vs `No`).
- Document **Threats to Validity** honestly (`Plan §11.6`, `SRS §8.5`).

#### Subtasks
- [ ] Run full downstream execution across all test conditions on `test_frozen.jsonl`.
- [ ] Collect blinded human ratings from 2–3 raters and run `eval/analyze_results.py`.
- [ ] Execute all 4 ablation experiments (constrained vs. free, INT8 vs. FP32, personalization on/off, threshold sweep).
- [ ] Measure and verify 3-tier device latency (High, Mid, Low) and build Cost/Latency comparison table (`NFR-PERF-2`).
- [ ] Compile final empirical metrics report in `eval/reports/FINAL_EVALUATION_RESULTS.md` (including statistical outputs & Threats to Validity).

#### Acceptance Criteria
- Complete H1, H2, H3 statistical results, Cohen's kappa, all 4 ablations, and 3-tier hardware latency/cost tables generated from real runs (zero fabricated or extrapolated numbers!).
- Every raw score JSONL and analysis script output is preserved reproducibly in `eval/results/`.

#### Edge Cases
- Inter-rater kappa lower than expected on an ambiguous domain — perform rater calibration guideline check on 10 sample items (outside final scoring or report honestly!).
- Hosted baseline unavailable due to rate limit — mark as optional per Plan v3 §14 Risk Register without stalling H1–H3 completion.

#### Test Cases
- `TC-021-1`: Reproducibility check re-running `eval/analyze_results.py` on saved raw rater JSONs reproduces identical tables and p-values.

#### Definition of Done
- [ ] All subtasks checked off.
- [ ] `eval/reports/FINAL_EVALUATION_RESULTS.md` and reproducible raw outputs committed.
- [ ] `Docs/TASK_LIST.md` updated, zero conflicts with `main`, pushed to `pranav`, PR created to `main`.

---

### ESK-022: Prepare Patent Invention Disclosure, Prior-Art Matrix & Claim Evidence
- [ ] **Status:** `TODO`
- **Assignee:** `Pranav`
- **Branch:** `pranav`
- **Phase:** Phase 7 — Patentability & IP Package
- **Priority:** `High`
- **Depends On:** `ESK-021`
- **Traceability:** User Product & Patent Directive; Plan v3 §2, §4, §5, §8, §9; SRS §1.3, §8

#### User Story
As the product lead preparing to patent Eskay v3, I want a complete Patent Invention Disclosure package containing prior-art differentiation, system flowcharts, technical mechanisms, and empirical claim-support evidence, so that we can file a strong software/system patent without delays.

#### Detailed Requirements & Context
- Create `Docs/patent/` documentation suite (remember: **product + patent focus**, NOT an IEEE paper submission!):
  1. `Docs/patent/PATENT_INVENTION_DISCLOSURE.md`:
     - Title, Inventors (Pranav, Hitesh, Sandosh), Field of Invention, Problem Solved.
     - Detailed Technical Architecture & Novel Mechanisms:
       - Edge-distilled schema-guided prompt expansion via ONNX Runtime Web with grammar/state-machine constrained decoding.
       - Single-turn Ask-or-Expand Ambiguity Gate ranking missing high-impact slots by teacher-estimated expected information gain, with skip-fallback tracking.
       - Privacy-preserving on-device personalization loop adapting section verbosity, ambiguity threshold, and recurring slot defaults locally from section-level edit diffs and skip rates.
     - Complete End-to-End Flowcharts (Mermaid / vector-ready diagrams matching actual implementation).
  2. `Docs/patent/PRIOR_ART_MATRIX.md`:
     - Side-by-side novelty & non-obviousness differentiation against: **APE** (Zhou et al., 2022), **OPRO** (Yang et al., 2023), **PromptBreeder** (Fernando et al., 2023), **Meta-Prompting** (Suzgun & Kalai, 2024), **DSPy** (Khattab et al., 2023), **Self-Refine** (Madaan et al., 2023), **LLMLingua-2** (Pan et al., 2024), and **Hosted Prompt Generators (OpenAI Playground)** — explicitly documenting the exact architectural gaps Eskay v3 solves.
  3. `Docs/patent/CLAIM_SUPPORT_EVIDENCE.md`:
     - Draft independent & dependent system/method claims mapped directly to code modules (`eskay/src/*`, `ml/*`) and verified quantitative metrics from `eval/reports/FINAL_EVALUATION_RESULTS.md` (proving technical effect: H1 fidelity, H2 downstream improvement, H3 elicitation win, <5s offline latency, `$0` marginal cost).

#### Subtasks
- [ ] Author `Docs/patent/PATENT_INVENTION_DISCLOSURE.md` with system diagrams and exact embodiment descriptions grounded in the shipped code.
- [ ] Author `Docs/patent/PRIOR_ART_MATRIX.md` contrasting Eskay v3 against all 7+ academic/commercial baselines.
- [ ] Author `Docs/patent/CLAIM_SUPPORT_EVIDENCE.md` linking candidate patent claims directly to implemented files and `ESK-021` empirical tables.
- [ ] Verify dataset & third-party license compliance (`ml/DATASET_CARD.md`, MIT/Apache dependencies) for commercial patent clean-room readiness.

#### Acceptance Criteria
- Every architectural diagram, file reference, and metric in `Docs/patent/*` matches actual codebase symbols and `ESK-021` verified results 100%.
- Prior-art matrix clearly articulates Eskay v3's combined novelty across (a) distilled on-device schema expansion, (b) information-gain ambiguity gate, and (c) local section-edit personalization.

#### Edge Cases
- Public disclosure risk before filing provisional patent — include explicit note advising team to **wait until provisional patent application is filed** before flipping GitHub repo public or publishing Chrome Web Store listing!

#### Test Cases
- `TC-022-1`: Link & symbol verification check confirms every file path and metric referenced in `Docs/patent/` exists accurately in the repository.

#### Definition of Done
- [ ] All subtasks checked off.
- [ ] All three patent documents reviewed and verified accurate.
- [ ] `Docs/TASK_LIST.md` updated, zero conflicts with `main`, pushed to `pranav`, PR created to `main`.

---

### ESK-023: Finalize Major Project Report, Demo Video, Defense Deck & Repo Polish
- [ ] **Status:** `TODO`
- **Assignee:** `Pranav`
- **Branch:** `pranav`
- **Phase:** Phase 7 — Final Delivery & Defense Readiness
- **Priority:** `High`
- **Depends On:** `ESK-022`
- **Traceability:** Plan v3 §15 (Phase 7), §16; SRS Appendix B (Traceability Matrix)

#### User Story
As the project lead, I want the final Major Project Report (with SRS traceability matrix), 3–5 minute end-to-end product demo video, defense presentation deck, and polished repository documentation ready, so that our team aces the Major Project defense and transitions cleanly into product launch & patent filing.

#### Detailed Requirements & Context
- Compile **Major Project Report** (`Docs/FINAL_PROJECT_REPORT.md` / formatted `.docx`/`.pdf` export ready for SRM submission) incorporating:
  - Problem Statement, System Architecture, Data & Distillation, Student Model & Constrained Decoding, Ambiguity Gate, On-Device Personalization, Deployment Engineering, Empirical Results (H1/H2/H3, Ablations, 3-Tier Cost/Latency), Threats to Validity, and Patentability / Commercial Product Roadmap.
  - Complete **SRS Traceability Matrix** (`SRS Appendix B`) mapping every `FR-*` and `NFR-*` to implemented files and passing test case IDs.
- Record **Product Demo Video** (3–5 minutes): real end-to-end Chrome workflow showing rough input (e.g., Avatar Ikran game), Ambiguity Gate asking 1 clarifying question, answering it, live on-device offline expansion, inline section editing, personalization learning, and copying into a target LLM.
- Build **Defense Presentation Deck** centered on live demo + empirical H1/H2/H3 tables + architecture + patent novelty.
- Update root `README.md` with Eskay v3 product overview, architecture diagram, installation instructions (`eskay/`), test commands, and clean repo hygiene (keeping repo private until provisional patent filing if advised).

#### Subtasks
- [ ] Build complete **SRS Traceability Matrix** (`Docs/TRACEABILITY_MATRIX.md`) linking every `FR-*` & `NFR-*` to source files and test cases.
- [ ] Write and finalize `Docs/FINAL_PROJECT_REPORT.md` using verified `ESK-021` numbers.
- [ ] Record 3–5 minute end-to-end product demo video (store link/artifact metadata cleanly; don't commit huge `.mp4` directly to git if >50MB).
- [ ] Build Defense Presentation Deck (`Docs/PRESENTATION_OUTLINE.md` / slides).
- [ ] Update root `README.md` with Eskay v3 architecture diagram, setup steps, and full suite test verification (`node test/run_v3_tests.js` + `pytest`).

#### Acceptance Criteria
- 100% of `FR-*` and `NFR-*` items from `Eskay_Major_Project_SRS.md` accounted for in the Traceability Matrix.
- All automated tests (`ml/`, `eval/`, `test/`) pass on clean `main` checkout.
- Demo video, defense deck, report, and patent package are complete and verified.

#### Edge Cases
- Large binary video/model files accidentally pushed to GitHub exceeding 100 MB — host video externally/LFS and link cleanly in `README.md`.

#### Test Cases
- `TC-023-1`: Clean checkout full verification pass runs all unit, packaging, and stats validation checks with exit code `0`.

#### Definition of Done
- [ ] All subtasks checked off.
- [ ] All final deliverables verified complete and consistent across `Docs/` and `README.md`.
- [ ] `Docs/TASK_LIST.md` marked 23/23 complete, zero conflicts with `main`, pushed to `pranav`, final PR opened to `main`.
