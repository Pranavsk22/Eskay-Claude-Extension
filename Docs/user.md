# Division of Labor: Team Members, Coding Agents & Human Responsibilities (Eskay v3)

> **Source of Truth:** [`Docs/Eskay_Major_Project_Plan_v3.md`](./Eskay_Major_Project_Plan_v3.md) and [`Docs/Eskay_Major_Project_SRS.md`](./Eskay_Major_Project_SRS.md).
> **Product Track:** Eskay v3 is built as a **patentable product** (not a research paper).
> **Execution Guide:** See [`Docs/TASK_LIST.md`](./TASK_LIST.md) and [`Docs/INSTRUCTIONS.md`](./INSTRUCTIONS.md).

---

## 1. Team Ownership Split

Eskay v3 work is divided across three contributors working on their own laptops with AI coding agents:

| Team Member | Branch | Hardware / Focus | Assigned Scope |
|---|---|---|---|
| **Sandosh** | `sandosh` | MacBook M5 Pro (Apple Silicon MPS) | **Model Distillation & Fine-Tuning Lead:** Corpus collection, Claude teacher distillation scripts & dataset card, candidate backbone latency benchmarking, Ambiguity Classifier + Clarifying Question + Schema-Guided Student training, constrained decoding spec, ONNX export & INT8 quantization (`ESK-003`–`ESK-010`). |
| **Hitesh** | `hitesh` | Development Laptop | **Product & Extension Engineering Lead:** MV3 side-panel/popup extension refactor, input & structured editable UI, Ambiguity Gate UI flow, ONNX Runtime Web client inference & JS constrained decoder, on-device personalization layer, Full-Power hosted fallback, software unit/integration tests, and production store packaging (`ESK-011`–`ESK-019`). |
| **Pranav** | `pranav` | Project Lead Laptop | **Architecture Freeze, Evaluation & Patent Lead:** Freezing domain schemas & model I/O contracts (`ESK-001`–`ESK-002`), offline dev-only downstream evaluation harness (`FR-EVL-*`), blinded peer evaluation & ablations (H1/H2/H3 + 3-tier latency/cost tables), Patent Disclosure & Prior-Art/Claim Evidence Package, and Major Project Report / Demo / Defense Deck (`ESK-020`–`ESK-023`). |

---

## 2. What AI Coding Agents Do (Per Ticket in `TASK_LIST.md`)

On each teammate's laptop, their AI coding agent is responsible for:
1. **Git Sync & Safe Branching**: Pulling latest `origin/main` before starting work, implementing changes only on the teammate's dedicated branch (`pranav`, `sandosh`, or `hitesh`), verifying zero conflicts with `main`, pushing to that branch, and raising a Pull Request to `main` (never pushing or merging straight to `main`).
2. **ML & Data Engineering Scripts (Sandosh's Agent)**: Writing corpus preparation, Anthropic teacher distillation + quality-filtering scripts, PyTorch/MPS fine-tuning pipelines, constrained-decoding validators, ONNX export & INT8 quantization scripts, and automated offline verification tests.
3. **Extension Engineering & QA (Hitesh's Agent)**: Building the Manifest V3 popup/side-panel UI, domain schema loader, Ambiguity Gate UI, `onnxruntime-web` WASM/WebGPU inference integration, JS constrained decoder, local personalization storage logic, Full-Power HTTPS fallback, and unit/integration/packaging scripts.
4. **Evaluation Harness & Patent/Report Support (Pranav's Agent)**: Building the offline downstream evaluation harness (`eval/`), statistical significance & inter-rater agreement scripts (Cohen's kappa, Wilcoxon/paired t-test), ablation runners, and technical patent disclosure / traceability documentation.

---

## 3. What Humans Must Execute Directly (Outside Agent Capabilities)

Due to API billing, local hardware isolation, browser store accounts, human judgment requirements, and legal filings, the team members themselves handle:

1. **Anthropic / Downstream Evaluator API Keys & Budget Approval (Sandosh & Pranav)**:
   - Supply personal API keys via `.env` (never committed to git) for the 300-example pilot (~$1–2), full 6k–10k teacher distillation run (~$20–45), and downstream target LLM evaluation runs (~$10–20).
   - Review the 5% manual pilot quality spot-check before approving the full-scale corpus run.
2. **Long-Running Training Oversight & Model Checkpoints (Sandosh)**:
   - Launch and monitor training runs on the MacBook M5 Pro (or cloud GPU overflow if needed) and verify exported `.onnx` model artifacts before pushing/linking via Git LFS or release storage.
3. **Interactive Browser Testing & 3-Tier Device Benchmarking (Hitesh & All)**:
   - Load unpacked `eskay/` in Chrome/Edge (`chrome://extensions/`), verify live side-panel UX, clipboard/export ergonomics, and offline inference behavior.
   - Measure latency across 3 real device tiers (high-end e.g. M5 Pro, mid-range laptop, low-end/older laptop) for `NFR-PERF-2`.
4. **Human Peer Evaluation Pool (Pranav & Peers)**:
   - Recruit 2–3 peer raters early and run blinded downstream output scoring via the evaluation harness to generate genuine inter-rater agreement (`Cohen's kappa`) and statistical proof for H1/H2/H3.
5. **Product Release & Patent Filing (Pranav & Team)**:
   - Submit `eskay.zip` to Chrome Web Store / Edge Add-ons if publishing publicly.
   - Review and file the Patent Invention Disclosure / Provisional Application with patent counsel or institutional IP cell using the empirical results package.
