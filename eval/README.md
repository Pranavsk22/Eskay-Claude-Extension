# Eskay v3 Offline Evaluation Harness (`eval/`)

> **Owner:** Pranav — Tickets `ESK-020` through `ESK-021`.
> **Dev-Only Policy (`FR-EVL-4`):** Strictly excluded from the shipped Chrome/Edge extension package (`eskay.zip`).

---

## Purpose
Provides reproducible offline validation of Eskay v3's downstream task quality and patentability claims (`SRS §8`, `Plan v3 §11`):
- **H1 — Distillation Fidelity:** Student INT8 vs. Teacher expanded prompt downstream quality.
- **H2 — Value-Add Over Raw:** Expanded prompts vs. raw unexpanded user inputs.
- **H3 — Elicitation vs. Guessing:** Ambiguity Gate (`ask 1 clarifying question -> expand`) vs. immediate guessed-default expansion.
- **Ablations & 3-Tier Latency:** Constrained vs. free-text, FP32 vs. INT8, personalization ON vs. OFF, threshold sweep, and High/Mid/Low hardware latency/cost tables (`NFR-PERF-2`).

## Bias Guardrail (`SRS §8.2`)
- The fixed downstream target LLM used to execute prompt conditions **must be distinct from the Claude teacher model** to prevent self-preference bias.
- Human rater interfaces must randomize and blind condition order (`raw`, `teacher`, `student`) with zero label leakage.
