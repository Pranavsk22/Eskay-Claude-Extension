# Progress Tracker (Done & Pending Tasks — Eskay v3)

> **Source of Truth:** [`Docs/Eskay_Major_Project_Plan_v3.md`](./Eskay_Major_Project_Plan_v3.md) and [`Docs/Eskay_Major_Project_SRS.md`](./Eskay_Major_Project_SRS.md).
> **Active Execution Queue:** For the detailed Jira-style sequential ticket queue assigned across **Pranav**, **Sandosh**, and **Hitesh**, see [`Docs/TASK_LIST.md`](./TASK_LIST.md) and [`Docs/INSTRUCTIONS.md`](./INSTRUCTIONS.md).
> **Product Goal:** Eskay v3 is built as a **patentable product** (not a research paper).

---

## Completed Foundation (Eskay v1 Base Platform & v3 Specifications)

These deliverables establish the baseline Manifest V3 repository and the frozen Eskay v3 requirements:

- [x] **Eskay v1 Base Browser Extension (`eskay/`)**:
  - Manifest V3 scaffolding (`eskay/manifest.json`), icons, and Vanilla CSS styling tokens (`eskay/styles/toolbar.css`).
  - Client-side `o200k_base` BPE tokenizer with SHA-256 `TokenCache` (`eskay/src/o200k_base.js`, `eskay/src/tokenizer.js`).
  - Heuristic optimizer v1 (`eskay/src/optimizer.js`), Claude.ai main-world interception bridge (`eskay/src/inject.js`, `eskay/src/content.js`), and quota tracker (`eskay/src/usageTracker.js`).
  - IndexedDB local vector store (`eskay/memory/schema.js`, `eskay/memory/vectorStore.js`, `eskay/memory/consolidate.js`), context exporter (`eskay/src/contextExporter.js`), trajectory visualizer (`eskay/src/trajectoryVisualizer.js`), and regression test suites (`test/*`, `eskay/eval/*`).
- [x] **Eskay v3 Planning & Requirements Documentation**:
  - [`Docs/Eskay_Major_Project_Plan_v3.md`](./Eskay_Major_Project_Plan_v3.md) — Major project architecture and phase plan.
  - [`Docs/Eskay_Major_Project_SRS.md`](./Eskay_Major_Project_SRS.md) — IEEE 830 Software Requirements Specification (`FR-*`, `NFR-*`).
  - Docs aligned to v3 product & patent track (`MASTER_PROMPT.md`, `user.md`, `ESKAY_SYSTEM_OVERVIEW.md`, `TASK_LIST.md`, `INSTRUCTIONS.md`).

---

## Pending Roadmap (Eskay v3 Product & Patent Pipeline)

All remaining work is broken into 23 sequential, Jira-style tickets (`ESK-001` through `ESK-023`) in [`Docs/TASK_LIST.md`](./TASK_LIST.md):

1. **Phase 1 — Schema Freeze & Integration Contracts (`ESK-001` to `ESK-002` — Pranav)**
   - Freeze 3–4 target domain schemas, Generic fallback, high-impact slots, tunable ambiguity threshold config, and model/extension I/O contracts.
2. **Phases 2–4A — Teacher Distillation, Backbone Benchmarking, Student Training & INT8 ONNX Export (`ESK-003` to `ESK-010` — Sandosh on MacBook M5 Pro)**
   - Rough-input corpus collection (6k–10k + held-out test split), Claude teacher pilot (~300) and full distillation run + dataset card.
   - Backbone latency benchmarking via ONNX Runtime Web, training Ambiguity Gate + Clarifying Question + Schema Selector + Schema-Guided Expansion Student Model (60M–350M), constrained decoding specification, INT8 quantization, and model artifact export.
3. **Phases 4B–5 — Extension v3 Product Engineering, ORT Web, Personalization, Fallback & QA (`ESK-011` to `ESK-019` — Hitesh)**
   - MV3 popup/side-panel refactor with local WASM CSP, structured editable output UI, Ambiguity Gate UI (single question + Answer/Skip/Dismiss), ONNX Runtime Web loader + JS constrained decoder, on-device personalization + Reset, opt-in Full-Power hosted fallback, unit/integration/latency test suite, and clean production `eskay.zip` packaging.
4. **Phases 6–7 — Empirical Product Validation, Patent Filing Package & Major Project Defense (`ESK-020` to `ESK-023` — Pranav)**
   - Dev-only offline downstream evaluation harness (`FR-EVL-1..4`), blinded peer human evaluation (H1/H2/H3, Cohen's kappa, Wilcoxon/t-test), 4 ablations, 3-tier hardware latency/cost table, Patent Invention Disclosure & Claim Evidence Package, and Major Project Report / Demo / Defense Deck.
