# MASTER_PROMPT.md — Eskay v3 (Distilled, On-Device Prompt Expansion with an Ask-or-Expand Gate)

> **For AI Coding Assistants:** This product specification is derived directly from the two authoritative source-of-truth documents: [`Docs/Eskay_Major_Project_Plan_v3.md`](./Eskay_Major_Project_Plan_v3.md) and [`Docs/Eskay_Major_Project_SRS.md`](./Eskay_Major_Project_SRS.md). Read those documents along with [`Docs/TASK_LIST.md`](./TASK_LIST.md) and [`Docs/INSTRUCTIONS.md`](./INSTRUCTIONS.md) before writing code. Note: **Eskay v3 is being built as a patentable product (not a research paper)**; empirical evaluations are preserved to prove product efficacy, patent novelty/non-obviousness, and project defense requirements.

---

## 0. Project Identity

| Field | Value |
|---|---|
| **Project Name** | Eskay v3 |
| **Product Category** | General-purpose browser extension (Manifest V3 popup / side panel) + reusable local inference pipeline |
| **Repo Lineage** | Built on Eskay v1 base repo (heuristic Chrome extension for Claude.ai); supersedes the planned Eskay v2 compression concept |
| **Target Platforms** | Chromium-based browsers (Chrome, Edge, Brave) supporting Manifest V3 & WebAssembly (`NFR-PORT-1`) — usable before pasting prompts into **any** target LLM |
| **Architecture Model** | 100% client-side on-device inference & personalization in default mode; zero mandatory server dependency |
| **Primary Tech Stack** | JavaScript (ES2022+), ONNX Runtime Web (WASM / WebGPU), Python/PyTorch (offline training/distillation/eval), Vanilla CSS/HTML |
| **Cost Constraint** | Near-zero runtime marginal cost in default on-device mode; optional opt-in "Full-Power Mode" hosted fallback |
| **Commercial Goal** | Launchable software product + **Patent Filing** (novel combination of distilled schema-guided expansion + ambiguity-gated single-question elicitation + on-device personalization) |
| **License** | Proprietary / Patent-Pending Product Track (see repo `LICENSE` for v1 baseline) |

---

## 1. Problem Statement & Product Thesis

Users frequently hold a rich mental model of what they want (a game concept, software spec, marketing brief) but type only a thin, underspecified sentence. Existing mitigations fail:
1. **Manual prompt-engineering skill** does not scale across domains.
2. **Hosted prompt generators** require a remote LLM call every time (ongoing cost, no offline mode, no user-level learning), **never ask** when critical context is missing (guessing defaults instead), and lack empirical proof of better downstream outputs.

**Eskay v3** closes this gap with a small, distilled, quantized on-device model behind an explicit **Ask-or-Expand Ambiguity Gate** that decides whether to ask **one** high-information-gain clarifying question or immediately expand the input into a fixed, versioned domain schema.

---

## 2. Non-Negotiable Architecture Constraints

### 2.1 Client-Side Privacy & Offline Default (`NFR-SEC-1`, `NFR-REL-1`)
- In the default operating mode, **no raw user prompt content or personalization state may leave the user's device**.
- Core flow (domain classification, ambiguity scoring, clarifying question generation, schema-guided expansion, and personalization updates) must function completely offline via **ONNX Runtime Web** (`WASM` / `WebGPU` bundled in the extension package).

### 2.2 Model & Schema Specifications (`Plan §6–7`, `FR-SCH-*`, `FR-EXP-*`)
- **Backbone Range**: Compact encoder-decoder or decoder-only model (`60M–350M` parameters) selected via early ONNX Runtime Web latency benchmarking.
- **Quantization**: INT8 (or lower if quality holds) quantized ONNX weights bundled with the extension (`eskay/model/`).
- **Latency Target (`NFR-PERF-1`)**: End-to-end execution (ambiguity check + expansion) must stay within the benchmarked target (e.g., `<= 3–5 seconds` on a mid-range consumer laptop).
- **Constrained / Template Decoding**: Section headers and ordering must be enforced structurally at inference time using versioned, inspectable schema configs (`FR-SCH-3`, `NFR-MAINT-1`) rather than relying purely on unconstrained free text.

### 2.3 Target Domains & Schemas (`Plan §6.1`, `FR-SCH-1..3`)
Fixed at project scoping in versioned config files:
1. **Creative / Technical Concept Briefs** (games, apps, products) — *Objectives, Core Features, Visual/Technical Direction, UX Considerations, Reasoning, Summary*
2. **Software Requirement-Style Briefs** — *Problem Statement, Scope, Functional Requirements, Non-Functional Requirements, Constraints, Summary*
3. **Marketing / Content Briefs** — *Objective, Audience, Key Message, Tone/Style, Channel Constraints, Summary*
4. *(Optional, time permitting)* **Research-Question Framing** — *Motivation, Research Question, Related Work Pointers, Proposed Approach, Evaluation Plan*
5. **Generic Fallback Schema** — Triggered automatically if domain classifier confidence falls below the defined threshold (`FR-SCH-2`).

### 2.4 Graceful Fallback & Optional Hosted Mode (`FR-FBK-1..3`, `NFR-REL-2`)
- If on-device inference fails or hardware/browser lacks support, surface a clear error state and offer the opt-in **Full-Power Mode** (HTTPS call to hosted Claude teacher model reusing the exact same schema and ambiguity-gate contract, with explicit network & API cost labeling).

---

## 3. Core Product Features

### FEATURE 1: Standalone Prompt-Authoring Extension UI (`SRS §4.1`, `FR-INP-*`)
- Manifest V3 popup or side panel featuring:
  - Input text box with configurable character cap (e.g., `1,000` chars) and validation/truncation notice (`FR-INP-1..2`).
  - Raw input is transient and not persisted beyond the current session unless explicitly saved locally (`FR-INP-3`).
  - Detected domain badge (with Generic fallback indicator).
  - Settings view (Full-Power Mode opt-in toggle + API key input when enabled, Reset Personalization action).

### FEATURE 2: The Ambiguity Gate — Ask vs. Expand (`Plan §8`, `FR-AMB-1..5`, `NFR-USE-1`)
- Scores confidence that all **high-impact slots** of the selected domain schema can be inferred from the raw input.
- Compares against a tunable, versioned threshold (`FR-AMB-5`).
- If below threshold, surfaces **exactly one** clarifying question targeting the single highest-expected-information-gain missing slot.
- User can **Answer**, **Skip**, or **Dismiss**:
  - Answering injects the clarification before expansion.
  - Skipping expands using domain defaults and records the skip locally as a personalization signal (`FR-AMB-4`).

### FEATURE 3: Schema-Guided Prompt Expansion & Editor (`FR-EXP-1..5`, `NFR-USE-2`)
- Generates structured sections matching the active domain schema via constrained/template decoding.
- Renders each section in an **inline editable view** inside the extension UI.
- Provides **Regenerate** and **Copy to Clipboard / Export** actions for pasting into any downstream LLM.

### FEATURE 4: On-Device Personalization Layer (`Plan §9`, `FR-PER-1..4`)
- Tracks local-only signals: section edit behavior, clarifying question answered vs. skipped, output accepted vs. regenerated, domain frequency.
- Uses a lightweight on-device mechanism (contextual bandit or exponentially-weighted preference vector) stored in `chrome.storage.local` to adapt per-section verbosity, ambiguity threshold, and domain defaults.
- Includes one-click **Reset Personalization** (`FR-PER-3`).

### FEATURE 5: Offline Evaluation & Patent Validation Harness — Dev-Only (`FR-EVL-1..4`, `SRS §8`)
- **Must NOT be shipped inside the end-user extension package (`FR-EVL-4`).**
- Evaluates downstream output quality (using a fixed downstream LLM distinct from the Claude teacher) across:
  - **H1 (Distillation Fidelity)**: Student vs. Teacher expanded prompts.
  - **H2 (Value-Add over Raw)**: Expanded prompts vs. raw user inputs (+ hosted baseline where feasible).
  - **H3 (Elicitation vs. Guessing)**: Clarified expansion vs. immediate guessed-default expansion on ambiguous inputs.
  - **Ablations & Hardware Benchmarking**: Constrained vs. free-text, FP32 vs. INT8, personalization on vs. off, ambiguity threshold sensitivity, and 3-tier device latency/cost table (`NFR-PERF-2`).
- Outputs feed directly into **Patent Claim Support** and the Major Project Report.

---

## 4. Planned Repository Structure (Eskay v3)

```text
Eskay/
├── Docs/                        # Authoritative Plan v3, SRS, TASK_LIST.md, INSTRUCTIONS.md
├── schemas/                     # Versioned domain schemas, high-impact slots, threshold defaults
├── ml/                          # Dev-only Python distillation, training, constrained decoding, ONNX export
├── eval/                        # Dev-only offline H1/H2/H3 harness, ablations, rater blinding tools
├── test/                        # Unit, integration, and regression test suites
└── eskay/                       # Shipped Manifest V3 browser extension (ZERO ml/ or eval/ dev files)
    ├── manifest.json            # MV3 config (sidePanel/popup, wasm-unsafe-eval CSP)
    ├── model/                   # Bundled INT8 quantized ONNX weights & tokenizer assets
    ├── vendor/                  # Local onnxruntime-web JS + WASM binaries
    ├── src/                     # Extension UI, schema selector, ambiguity gate, ORT inference, personalizer, fallback
    └── styles/                  # Extension design system & UI CSS
```

---

## 5. What NOT to Build (`SRS §1.5, §9.3`)

- No multi-turn (more than 1) clarifying question loop per request in v3.
- No iterative closed-loop execution refinement (OPRO/PromptBreeder) in v3.
- No server-side storage or telemetry of user prompts or personalization state.
- No unverified free-form text generation in place of schema-conforming expansion.
- Do not bundle `ml/` or `eval/` harnesses into the distributable `eskay.zip` extension package.

---

## 6. Definition of Done (Product & Patent Release)

1. Extension loads cleanly on Chromium MV3 browsers (Chrome/Edge) and operates offline end-to-end via ONNX Runtime Web within the benchmarked latency budget (`<= 3–5s` on mid-range hardware).
2. Output strictly conforms to versioned domain schemas via constrained decoding; Ambiguity Gate asks at most 1 clarifying question and supports Answer/Skip/Dismiss cleanly.
3. On-device personalization persists across browser restarts and resets cleanly on demand.
4. Full-Power Mode operates as an explicit opt-in HTTPS fallback with clear labeling.
5. Empirical validation (H1/H2/H3, ablations, 3-tier latency/cost benchmarks) is completed and compiled into the Patent Invention Disclosure & Major Project Defense package.
