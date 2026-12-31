# Eskay v3 — Distilled, On-Device Prompt Expansion with an Ask-or-Expand Gate
 
**A Major Project Implementation Plan**
 
Prepared for: Pranav S K
B.Tech Computer Science Engineering (Data Science & Business Systems)
SRM Institute of Science and Technology, Chennai — Class of 2028
 
Base repository lineage: Eskay v1 (Chrome extension, heuristic prompt shortening) → Eskay v2 (planned, prompt compression via distilled token classifier) → **Eskay v3 (this plan): prompt expansion, not compression**
 
---
 
## Contents
 
1. [Problem Statement](#1-problem-statement)
2. [Proposed Solution — Overview](#2-proposed-solution--overview)
3. [Why This Is Research-Worthy, Not Just a Build](#3-why-this-is-research-worthy-not-just-a-build)
4. [Related Work](#4-related-work)
5. [System Architecture](#5-system-architecture)
6. [Data & Distillation Methodology](#6-data--distillation-methodology)
7. [Model Design & Training Plan](#7-model-design--training-plan)
8. [The Ambiguity Gate — Ask vs. Expand](#8-the-ambiguity-gate--ask-vs-expand)
9. [Personalization Layer](#9-personalization-layer)
10. [Deployment Engineering](#10-deployment-engineering)
11. [Evaluation Plan](#11-evaluation-plan)
12. [Feasibility Assessment](#12-feasibility-assessment)
13. [Cost Analysis](#13-cost-analysis)
14. [Risk Register](#14-risk-register)
15. [Implementation Plan — Phases, Tasks, Deliverables, Timeline](#15-implementation-plan--phases-tasks-deliverables-timeline)
16. [Deliverables Checklist](#16-deliverables-checklist)
17. [Recommended Report / Paper Structure](#17-recommended-report--paper-structure)
18. [References](#18-references)
 
---
 
## 1. Problem Statement
 
Most people are bad at prompting language models, not because they lack intelligence, but because prompting is a skill nobody teaches, and the cost of being bad at it is invisible until the output is disappointing. A user who wants "a high-graphics dragon game inspired by Avatar" knows exactly what they mean in their head — the aerial combat, the bioluminescent world, the feeling of riding an Ikran — but what they type is a single sentence. The gap between the rich mental model and the thin text prompt is where quality is lost. The model has no way to ask "what platform, what engine, what does combat feel like" — it either guesses (often wrong, often generic) or produces a shallow response that matches the shallow input.
 
This is a universal failure mode, not a niche one: it shows up in game design briefs, software requirement specs, marketing copy requests, research-question framing, and everyday chat use. Existing fixes fall into two camps, both incomplete:
 
- **Manual prompt-engineering discipline** — effective, but most users don't have the time, vocabulary, or motivation to learn it, and it doesn't scale across every domain they might prompt in.
- **Hosted "prompt generator" features** (e.g., the OpenAI Playground's prompt-generation tool) — genuinely useful, but they share three structural weaknesses this project is built to address:
  1. **Every expansion is a full hosted LLM call.** There is no learning, no caching of the user's own patterns, and no way to run offline or at near-zero marginal cost.
  2. **They never ask.** If the input is genuinely ambiguous (which platform? which tone? which audience?), the tool fills the gap with a plausible-sounding default instead of surfacing the ambiguity to the user — so the "solid prompt" it hands back may be solid but wrong for what the user actually wanted.
  3. **There is no public evidence that the expanded prompt produces a *better downstream result* than the raw input** — only that it *looks* more detailed. A longer, more structured prompt is not automatically a better one; nobody has actually measured it end-to-end.
 
The problem, precisely: **users cannot reliably turn a rough idea into a prompt that gets them the output they actually want, and existing tools that try to help do so opaquely, without personalization, without cost-efficiency, and without asking when they should.**
 
---
 
## 2. Proposed Solution — Overview
 
Eskay v3 is a browser extension (and reusable local pipeline) that takes a user's rough, underspecified idea and turns it into a structured, high-quality prompt — but does so through a **small, distilled, on-device model** rather than a hosted call every time, and with an explicit **ambiguity gate** that decides, per input, whether to ask one clarifying question or to expand immediately.
 
At a glance:
 
1. **User types a rough idea** (e.g., "high graphics dragon game inspired by Avatar, Na'vi riding an Ikran, fighting Sky People").
2. **An ambiguity classifier** scores how complete the input is against what a good expansion in that domain requires. If critical information is missing (platform? engine? tone?), it surfaces **one** targeted clarifying question rather than guessing.
3. **A schema-guided expansion model** — a small, quantized, distilled transformer running client-side via ONNX Runtime Web — fills a domain-appropriate structured template (Objectives, Features, Visual/Technical Direction, UX, Reasoning, Summary — as in the game-design example; a different schema for SRS-style or marketing-style inputs).
4. **A personalization layer** learns from what the user edits, accepts, or regenerates, and adjusts verbosity, domain defaults, and question-asking aggressiveness per user over time, entirely on-device.
5. **The output** is a structured, ready-to-use prompt the user can copy into any downstream LLM — and, critically, the system is later evaluated not on how the prompt *looks*, but on how much better the *downstream output* is when the expanded prompt is used instead of the raw one.
 
This keeps the technical spine that made the Eskay v2 compression plan defensible — teacher-student distillation, on-device deployment, personalization, rigorous evaluation — and retargets it at expansion instead of compression, while adding the ambiguity gate as a genuinely novel component that has no equivalent in existing hosted tools.
 
---
 
## 3. Why This Is Research-Worthy, Not Just a Build
 
A major project write-up and an IEEE-track paper need a falsifiable hypothesis, not a feature description. Eskay v3 is built around three explicit, testable claims:
 
- **H1 — Distillation fidelity:** A small, on-device student model's expansions lead to downstream task outputs that are statistically indistinguishable in quality from expansions produced by the full-size teacher model (local Qwen3.5 for ESK-005), despite running at a fraction of the cost and with no server round-trip.
- **H2 — Value-add over raw prompting:** Executing an expanded prompt produces measurably better downstream outputs than executing the user's raw input, across multiple domains, as judged by blinded human raters — not merely "looks more detailed."
- **H3 — Elicitation beats guessing:** For inputs the ambiguity classifier flags as underspecified, asking one clarifying question before expanding produces better downstream outputs than expanding immediately with guessed defaults.
 
Each hypothesis has a direct, measurable test (Section 11). This is what separates Eskay v3 from "a nicer wrapper around GPT-4" — the project's deliverable is not just the tool, but evidence about *when structured elicitation and distillation help, and by how much.*
 
---
 
## 4. Related Work
 
- **Automatic Prompt Engineer (APE)** — Zhou et al., 2022. Generates and selects instructions automatically from input-output examples, optimized mainly for classification and reasoning tasks. Eskay v3 differs in targeting open-ended, creative/technical brief expansion rather than closed-task instruction search, and in running the generator on-device rather than as a search process over a hosted model.
- **OPRO — "Large Language Models as Optimizers"** — Yang et al., 2023. Uses an LLM to iteratively optimize prompts against a scoring function. Relevant to future work (closed-loop refinement using downstream execution feedback) but Eskay v3's core pipeline is single-shot, not iterative-optimization, for latency and on-device feasibility reasons.
- **PromptBreeder** — Fernando et al., 2023. Evolutionary self-referential prompt optimization. Same relationship to this project as OPRO: a natural extension, not the current scope.
- **Meta-Prompting** — Suzgun & Kalai, 2024. The closest conceptual neighbor — using a model to generate or restructure prompts for another model. Key differentiator for Eskay v3: meta-prompting work generally orchestrates large hosted models end-to-end, with no distillation to a small on-device model, no personalization, and no explicit ask-vs-expand gate.
- **DSPy** — Khattab et al., 2023. Treats prompts as programmatic "signatures" that get compiled/optimized. Eskay v3's schema-guided output format is philosophically related (structure over freeform text) but DSPy optimizes prompts for a fixed downstream program, not for a human end user typing a rough idea into a chat box.
- **Self-Refine** — Madaan et al., 2023. Models iteratively critique and improve their own outputs. Relevant precedent for the idea that "ask vs. answer immediately" and "refine before finalizing" measurably change output quality — supports H3's premise.
- **LLMLingua-2** — Pan et al., 2024. Not directly about expansion, but the direct methodological ancestor for this project's *distillation and deployment mechanism*: supervised token-level or schema-level learning from a teacher LLM, compressed to a small model, deployable client-side. Eskay v3 reuses this playbook in the opposite direction (expansion, not compression).
 
**Gap this project fills:** no existing published or shipped system combines (a) distillation of prompt-elaboration behavior into a small on-device model, (b) an explicit, separately-evaluated ambiguity-detection gate that chooses between asking and expanding, and (c) an evaluation methodology that measures *downstream task output quality*, not just surface prompt characteristics.
 
---
 
## 5. System Architecture
 
### 5.1 High-level pipeline
 
```
User rough input
      │
      ▼
[Ambiguity Classifier] ── flagged as ambiguous? ──► [Clarifying Question Generator] ──► user answer ──┐
      │ no                                                                                              │
      ▼                                                                                                 │
[Schema Selector] (detects domain: game design / SRS / marketing / research / generic)                  │
      │                                                                                                 │
      ▼◄────────────────────────────────────────────────────────────────────────────────────────────┘
[Schema-Guided Expansion Model] (small, quantized, on-device, ONNX Runtime Web)
      │
      ▼
[Structured Prompt Output] ── user edits / accepts / regenerates ──► [Personalization Layer] (on-device, updates local model state)
      │
      ▼
Copy-to-clipboard / send to target LLM
```
 
### 5.2 Components
 
| Component | Role | Where it runs |
|---|---|---|
| Ambiguity Classifier | Scores input completeness against domain-specific "required slots"; outputs ask/expand decision + confidence | Client-side, lightweight (small distilled classifier head) |
| Clarifying Question Generator | If ambiguous, generates the single highest-information-gain question | Client-side, or falls back to a small fixed question bank per domain if model confidence is low |
| Schema Selector | Detects which structured template applies (game design, SRS-style, marketing brief, generic) | Client-side, rule-assisted classifier |
| Schema-Guided Expansion Model | Core distilled model; fills the selected schema from the (possibly clarified) input | Client-side, ONNX Runtime Web, quantized |
| Personalization Layer | Tracks accept/edit/regenerate signal per user; adjusts verbosity and default assumptions | Client-side only, local storage, never leaves device |
| Evaluation Harness (offline, dev-only) | Runs baseline vs. Eskay v3 comparisons for the paper; not shipped in the extension | Local / server-side, dev environment only |
 
### 5.3 Why schema-guided generation, not free text
 
Constraining the model's output to a fixed schema (rather than letting it free-generate a paragraph) is the project's core engineering contribution alongside distillation. It gives:
 
- **Consistency** — every output has the same sections, which is what makes personalization (Section 9) and evaluation (Section 11) tractable; free-text outputs are much harder to compare or to track per-section edit behavior on.
- **Smaller model feasibility** — constrained/grammar-guided decoding lets a much smaller model produce structurally reliable output, because it isn't responsible for inventing structure, only for filling it — this is what makes on-device deployment realistic within the parameter budgets discussed in Section 7.
- **Debuggability for the ambiguity gate** — if a required schema slot (e.g., "Target Platform" in the game-design schema) has no support in the input and wasn't asked about, that is a concrete, checkable failure mode, not a vague "the output feels generic" judgment call.
 
---
 
## 6. Data & Distillation Methodology
 
### 6.1 Domains and schemas
 
Define 3–4 target domains at project start, each with its own fixed output schema, so the scope stays bounded:
 
1. **Creative/technical concept briefs** (games, apps, products) — schema: Objectives, Core Features, Visual/Technical Direction, UX Considerations, Reasoning, Summary (as in the Avatar-game example).
2. **Software requirement-style briefs** — schema: Problem Statement, Scope, Functional Requirements, Non-Functional Requirements, Constraints, Summary.
3. **Marketing/content briefs** — schema: Objective, Audience, Key Message, Tone/Style, Channel Constraints, Summary.
4. *(Optional, time permitting)* **Research-question framing** — schema: Motivation, Research Question, Related Work Pointers, Proposed Approach, Evaluation Plan.
 
### 6.2 Teacher-generated training data
 
- For each domain, collect or synthesize a corpus of rough, underspecified user inputs (self-authored variety + scraped/paraphrased public examples, e.g., from game-design forums, product-brief templates, r/gamedesign-style posts — respecting licensing, and documenting sourcing in a dataset card).
- **ESK-004** used Claude for its historical 300-record pilot. For **ESK-005 student-training data**, the current candidate is the Apache-2.0 Qwen3.5-4B NVFP4 model locally through Ollama on the 16-GiB machine; the Qwen3.5-9B attempts either caused memory pressure or failed the smoke check. Exclude every Claude-labeled record from the student corpus and do not send corpus prompts to a hosted teacher. Keep model checkpoints separate and record the exact digest, quantization, and license source.
- The selected local Qwen3.5 teacher produces, per input: (a) an ambiguity label (is this input missing information critical to a good expansion, and which schema slots are affected), (b) a clarifying question when ambiguous, and (c) a full schema-filled expansion, both for the raw input and for the (input + clarification) pair. Run a 300-record pilot first, require at least a 95% filter pass rate, measure throughput, and pause for human review of 15 records before scaling.
- Apache-2.0 describes the Qwen3.5 model artifact; it does not by itself determine the copyright or licensing status of generated outputs. Preserve the source-record license and document teacher provenance without making a broader legal conclusion.
- The approved full-corpus target is 6,000 balanced examples across domains, within the 6,000–10,000 range in the original project plan.
- Quality filters: reject teacher outputs that don't validate against the target schema (missing/malformed sections), and manually spot-check a random 5% sample before training, exactly as in the Eskay v2 plan's Section 5.3 equivalent.
 
### 6.3 Distillation target
 
The student model is trained to imitate three teacher behaviors jointly (or as separate small heads sharing a backbone, to keep the deployed model small):
 
1. Ambiguity scoring (classification/regression head).
2. Clarifying question generation (small seq2seq head, or template-filling if a full generative head proves too heavy for the size budget).
3. Schema-slot filling (the main generative task).
 
---
 
## 7. Model Design & Training Plan
 
- **Backbone candidates:** a small encoder-decoder or decoder-only model in the 60M–350M parameter range (e.g., a distilled T5-small/base-scale architecture, or a small open decoder model), chosen based on ONNX Runtime Web latency benchmarks run early in Phase 3 — pick the largest backbone that still hits an acceptable in-browser latency target (define this target, e.g., under 3–5 seconds for a full expansion on a mid-range laptop, before committing).
- **Multi-task training:** joint fine-tuning on the three distillation targets from Section 6.3, with schema-slot filling as the primary loss and the ambiguity/question heads as auxiliary losses — or, if this proves unstable, separate smaller models per head, evaluated for the latency/quality trade-off.
- **Constrained decoding:** enforce schema structure at inference time (section headers, ordering) via grammar-constrained or template-constrained decoding rather than relying purely on the model having memorized the format — this is what makes a small model's output reliably well-formed.
- **Quantization:** INT8 (or lower if quality holds) post-training quantization for ONNX deployment, benchmarked against the full-precision model on the offline evaluation set to quantify any quality loss from quantization specifically (this becomes one of the ablations in Section 11.4).
 
---
 
## 8. The Ambiguity Gate — Ask vs. Expand
 
This is the project's most distinctive and most defensible component, and it deserves explicit design attention rather than being treated as a minor feature.
 
- **Definition of "ambiguous":** an input is ambiguous with respect to a schema if one or more slots the schema treats as high-impact (defined per domain during schema design, e.g., "Target Platform" and "Tone" for the game-design schema) cannot be confidently filled from the input alone.
- **Decision rule:** if the classifier's confidence that all high-impact slots are inferable falls below a tuned threshold, ask; otherwise expand immediately. The threshold itself is a tunable parameter, and its effect on downstream quality vs. user friction (one extra question) is one of the evaluation's ablations.
- **Question selection:** when multiple slots are ambiguous, ask about the single slot with the highest expected information gain (approximated during training via how much the teacher's expansion changed between the unclarified and clarified versions of that input) — the goal is exactly **one** question, not an interrogation, to keep friction low.
- **Fallback behavior:** if the user ignores or skips the clarifying question, the system falls back to expand-with-defaults, and this event is itself logged (locally) as a personalization signal — some users will consistently prefer to skip and get a fast guess, and the personalization layer should learn that.
 
---
 
## 9. Personalization Layer
 
- **Signals tracked (on-device only):** which schema sections the user edits heavily vs. leaves untouched, whether they answer or skip clarifying questions, whether they regenerate or accept the first output, and which domain schemas they use most.
- **Mechanism:** a lightweight on-device model (bandit-style, as in the Eskay v2 plan, or a simpler exponentially-weighted preference vector if a full bandit proves unnecessary complexity for the gains it provides — decide this empirically in Phase 5, not by default) adjusts: default verbosity per section, the ambiguity threshold (more or less willing to ask), and domain-specific default assumptions (e.g., a user who always builds for mobile stops getting asked about platform).
- **Privacy stance:** no raw prompt content or personalization state ever leaves the device; this is a selling point in the UX and a clean answer to a likely panel/reviewer question about data handling.
 
---
 
## 10. Deployment Engineering
 
- **Runtime:** ONNX Runtime Web, matching the Eskay v2 plan's deployment approach — quantized model shipped with the extension bundle or fetched once and cached, zero server dependency for the core expansion flow.
- **Fallback tier:** an optional, clearly-labeled "use full-power mode" that calls a hosted teacher model directly for cases where the user wants maximum quality regardless of cost/latency — documented as a contingency, not the primary path, exactly as in the v2 plan's Section 8.2 equivalent.
- **Latency budgeting:** benchmark end-to-end latency (ambiguity check + expansion) across at least three device/browser tiers (high-end laptop, mid-range laptop, low-end/older device) before finalizing the backbone size in Section 7.
 
---
 
## 11. Evaluation Plan
 
This section is what turns the build into a paper. Structure it around the three hypotheses from Section 3.
 
### 11.1 Testing H1 — Distillation fidelity
 
- Generate expansions for a separately governed held-out evaluation set (200–300 inputs across domains) using both the local Qwen3.5 teacher and the distilled student model. Do not repurpose `test_frozen.jsonl` for teacher generation or training.
- Execute **both** expanded prompts against a fixed downstream target model (e.g., a consistent, separate LLM used only for this evaluation step, not the teacher itself, to avoid self-preference bias).
- Blind, randomized human evaluation (2+ raters, report inter-rater agreement — e.g., Cohen's kappa) judging downstream output quality on defined criteria (specificity, usefulness, faithfulness to user intent) — not judging the prompts themselves.
- Statistical test (paired t-test or Wilcoxon signed-rank, depending on score distribution) on whether student-expansion downstream quality differs significantly from teacher-expansion downstream quality. The goal is to demonstrate **no significant difference**, which is the actual claim of H1.
 
### 11.2 Testing H2 — Value-add over raw prompting
 
- Same held-out set: execute the user's **raw, unexpanded** input against the same fixed downstream model, alongside the Eskay v3-expanded version.
- Same blinded human evaluation and statistical test as 11.1, this time testing for a significant **improvement** with expansion.
- Include the OpenAI Playground's prompt-generation feature (or a comparable hosted baseline) as an additional comparison point where feasible, to directly support the "how is this different / better" question raised in Section 3.
 
### 11.3 Testing H3 — Elicitation beats guessing
 
- On the subset of test inputs the ambiguity classifier flags as genuinely underspecified, produce two versions: (a) expand immediately with guessed defaults (gate disabled), (b) ask the clarifying question, incorporate a (collected or simulated) answer, then expand.
- Same downstream-execution-and-blind-judgment methodology, testing whether (b) beats (a) significantly.
- Report the ambiguity classifier's own precision/recall against a human-labeled subset of "is this input actually ambiguous" — this is a standalone, citable result in its own right.
 
### 11.4 Ablations
 
- Schema-guided vs. free-text generation (does constrained decoding actually help quality/consistency, or just format compliance?).
- Quantized vs. full-precision student model (quality delta from deployment-grade quantization).
- Personalization on vs. off (does adapting to the user measurably improve accept-without-edit rate over a session history?).
- Ambiguity-gate threshold sensitivity (quality vs. friction trade-off curve as the ask/expand threshold varies).
 
### 11.5 Cost and latency reporting
 
A results table comparing (a) hosted-teacher-only pipeline, (b) Eskay v3 on-device pipeline, on: per-request marginal cost, median/95th-percentile latency across device tiers, and offline-capability (works without network, yes/no).
 
### 11.6 Threats to validity
 
Document explicitly, as a report/paper section, not an afterthought:
 
- **Internal validity:** teacher-labeling noise; mitigate via quality filters and manual spot-checks (Section 6.2).
- **Construct validity:** whether the chosen downstream-quality rubric actually captures "the prompt got the user what they wanted" — discuss limitations of any proxy metric used, and prefer human judgment over automated scoring wherever feasible.
- **External validity:** results are domain-limited to the 3–4 schemas chosen; explicitly scope the claim to those domains and name broader generalization as future work.
- **Evaluator bias:** avoid using the same model as both teacher and judge (Section 11.1–11.2 already address this by using a separate fixed downstream/judge model); report this design choice explicitly.
 
---
 
## 12. Feasibility Assessment
 
- **Data collection and teacher labeling:** feasible on a student budget and timeline — corpus size (6k–10k) is smaller than typical token-classification distillation corpora, since schema-slot generation needs fewer examples per behavior than token-level labeling.
- **Model training:** a 60M–350M parameter backbone is trainable on free-tier or low-cost cloud GPU credits (Colab Pro, Kaggle, or similar) within the timeline; full-scale hosted LLM training is explicitly out of scope and not needed.
- **On-device deployment:** ONNX Runtime Web is a mature, documented path (same as the Eskay v2 plan already scoped this) — the main open risk is latency on low-end devices, which is why Section 10 requires benchmarking before finalizing model size, not after.
- **Human evaluation:** the main resource constraint — budget real calendar time (Phase 6) and, if possible, recruit 2–3 peers as a second/third rater pool rather than relying on a single rater, to get a usable inter-rater agreement number.
- **Biggest execution risk:** scope creep across too many domains/schemas diluting the depth of evaluation in each. Mitigate by fixing the domain list (Section 6.1) at the end of Phase 1 and not revisiting it.
 
---
 
## 13. Cost Analysis
 
| Item | Est. Cost | Notes |
|---|---|---|
| Teacher labeling (local Qwen3.5, ~6k examples across 3 label types) | $0 API cost | Runs locally; hardware, electricity, and storage costs are not included |
| Downstream-execution evaluation calls (H1/H2/H3, ~200–300 test inputs × multiple conditions) | $10–20 | Use a smaller/cheaper model for the fixed downstream target where reasonable, provided it's held constant across conditions |
| Compute for training (student model, 60M–350M params) | $0–15 | Free-tier Colab/Kaggle GPU hours likely sufficient; budget a small amount for overflow |
| Hosting/misc (model artifact hosting, extension distribution) | ~$0 | GitHub + browser store free tiers |
| **Total estimated project cost** | **$30–80, one-time** | Re-check current API pricing immediately before each large batch, since rates change over time |
 
---
 
## 14. Risk Register
 
| Risk | Impact | Mitigation |
|---|---|---|
| Teacher labels inconsistent across ambiguity/question/expansion tasks | Student learns conflicting signals | Quality filters + manual spot-check sample (Section 6.2); consider separate model heads if joint training destabilizes |
| Small student model can't reliably follow schema structure | Malformed/incomplete outputs, undermines core value proposition | Constrained/template decoding (Section 7); fall back to a larger backbone if latency budget allows |
| Ambiguity classifier over- or under-triggers questions | Either annoying (too many questions) or unhelpful (misses real ambiguity) | Threshold tuned via the H3 ablation (Section 11.4) against human-labeled ambiguity judgments |
| Downstream-execution evaluation is expensive/slow to run at scale | Small, underpowered test set weakens statistical claims | Keep test set focused (200–300 well-chosen examples) rather than broad; report confidence intervals honestly rather than overclaiming significance |
| Evaluator/self-preference bias (model judging itself) | Inflated or misleading quality claims | Fixed, separate downstream/judge model; human evaluation on a subsample (Section 11.6) |
| Domain scope creep | Shallow coverage, weak ablations everywhere | Fix domain list at end of Phase 1; treat additional domains as explicit future work |
| Low human-rater availability | Small, low-power human evaluation | Recruit 2–3 peer raters early (Phase 1–2), don't leave this to the last phase |
| Comparison against hosted baseline (e.g., OpenAI Playground feature) becomes infeasible (API/UI changes, access limits) | Weakens the "how is this different" narrative | Treat as a nice-to-have comparison; the core H1–H3 claims don't depend on it |
 
---
 
## 15. Implementation Plan — Phases, Tasks, Deliverables, Timeline
 
Mapped to a six-month (24-week) major-project structure, with the write-up running in parallel from Phase 4 onward rather than only at the end — necessary if targeting an IEEE-track submission with its own deadline.
 
### Phase 1 — Scoping, Literature Review, Schema Design (Weeks 1–3)
 
**Tasks:**
- Finalize the 3–4 target domains and freeze the schema for each (no changes after this phase).
- Complete the related-work review (Section 4) as a draft report chapter.
- Recruit 2–3 peer raters for later human evaluation; brief them on the task so they're ready by Phase 6.
- Define the ambiguity-classifier's high-impact slots per schema.
 
**Deliverables:** Frozen domain/schema list; related-work chapter draft; rater pool identified.
 
### Phase 2 — Data Collection & Teacher Distillation (Weeks 4–8)
 
**Tasks:**
- Collect/author raw rough-input examples per domain.
- Run the local Qwen3.5 teacher-labeling pilot (~300 examples, $0 API cost) and manually review quality before scaling up; ESK-004 Claude pilot rows are excluded from student training.
- Scale to full corpus (6k–10k examples); apply quality filters; write the dataset card (sourcing, licensing, category breakdown).
 
**Deliverables:** Quality-filtered training corpus; dataset card; pilot-review notes.
 
### Phase 3 — Model Training & Backbone Selection (Weeks 9–13)
 
**Tasks:**
- Benchmark candidate backbone sizes for ONNX Runtime Web latency (before committing to final size).
- Train the multi-task student model (ambiguity, question generation, schema-slot filling).
- Implement constrained/template decoding for schema compliance.
- Run first offline benchmark: student vs. teacher, on a held-out dev split (not the final test set).
 
**Deliverables:** Trained student model (full precision); latency benchmark table; first honest offline results.
 
### Phase 4 — Deployment Engineering & Quantization (Weeks 14–16)
 
**Tasks:**
- Quantize the model for ONNX deployment; benchmark quality delta from quantization.
- Integrate into the browser extension (input box, question UI, structured output rendering).
- Begin drafting the paper's Introduction, Related Work, and Architecture sections in parallel.
 
**Deliverables:** Working quantized on-device pipeline inside the extension; draft paper sections 1–4.
 
### Phase 5 — Personalization Layer & Ambiguity Gate Tuning (Weeks 17–19)
 
**Tasks:**
- Implement the on-device personalization mechanism (Section 9).
- Run the ambiguity-gate threshold sensitivity study (part of Section 11.4, done early so it can inform the shipped default threshold).
- Internal dogfooding (you and peers using the tool daily) to catch obvious failure modes before formal evaluation.
 
**Deliverables:** Personalization layer live; tuned default ambiguity threshold with supporting data; dogfooding notes/bug list.
 
### Phase 6 — Formal Evaluation (Weeks 20–22)
 
**Tasks:**
- Freeze the held-out test set (200–300 inputs across domains); no further model changes once this starts.
- Run all H1/H2/H3 downstream-execution comparisons.
- Run blinded human evaluation with the recruited rater pool; compute inter-rater agreement.
- Run all ablations (Section 11.4); compile the cost/latency table (Section 11.5).
 
**Deliverables:** Complete results tables for H1, H2, H3, ablations, and cost/latency; statistical significance tests run and documented.
 
### Phase 7 — Write-Up, Paper Submission & Defense Prep (Weeks 23–24, overlapping with Phase 6's tail)
 
**Tasks:**
- Finalize the IEEE-track paper (venue chosen and deadline confirmed no later than end of Phase 4 — see Section 17); incorporate all Phase 6 results.
- Finalize the major-project report using the same results, expanded with full implementation detail.
- Build the demo video and defense presentation deck, built around the results tables, not just the architecture diagram.
- GitHub repository cleanup: code, dataset scripts, model training scripts, README with architecture diagram.
 
**Deliverables:** Submitted (or submission-ready) paper; final project report; demo video; presentation deck; polished public repository.
 
> **Note on sequencing:** unlike a pure engineering build, the venue and paper deadline should be locked in during Phase 1–2, not decided after Phase 6, because a conference submission deadline may not align with your department's defense date — plan backward from whichever is earlier.
 
---
 
## 16. Deliverables Checklist
 
- [ ] Frozen domain/schema definitions (Phase 1)
- [ ] Quality-filtered training corpus + dataset card (Phase 2)
- [ ] Trained student model, full precision + offline benchmark (Phase 3)
- [ ] Quantized, deployed on-device pipeline inside a working browser extension (Phase 4)
- [ ] On-device personalization layer + tuned ambiguity threshold (Phase 5)
- [ ] Complete H1/H2/H3 results with statistical tests, ablations, and cost/latency tables (Phase 6)
- [ ] IEEE-track paper draft/submission (Phase 7)
- [ ] Final major-project report (Phase 7)
- [ ] Demo video (3–5 minutes, real example end-to-end, including a clarifying-question interaction)
- [ ] Defense presentation deck
- [ ] Public GitHub repository: code, training scripts, dataset scripts, README with architecture diagram
 
---
 
## 17. Recommended Report / Paper Structure
 
1. Abstract
2. Introduction & Problem Statement (Section 1 of this plan)
3. Related Work (Section 4)
4. System Architecture (Section 5)
5. Methodology — Data & Distillation (Section 6)
6. Methodology — Model Training (Section 7)
7. Methodology — Ambiguity Gate (Section 8)
8. Methodology — Personalization (Section 9)
9. Implementation — Deployment Engineering (Section 10)
10. Results — H1: Distillation Fidelity (Section 11.1)
11. Results — H2: Value-Add over Raw Prompting (Section 11.2)
12. Results — H3: Elicitation vs. Guessing (Section 11.3)
13. Results — Ablations, Cost & Latency (Section 11.4–11.5)
14. Discussion — limitations, comparison to hosted prompt-generation tools, what the personalization/ambiguity data shows
15. Threats to Validity (Section 11.6)
16. Future Work — additional domains, iterative/closed-loop refinement (OPRO/PromptBreeder-style), multi-turn clarification
17. Conclusion
18. References
 
**Venue note:** target an IEEE Xplore–indexed student/regional conference realistic for a B.Tech major-project timeline (e.g., in the ICCCNT / ICACCS / ICAISS family or similar — confirm current CFPs and deadlines before committing, since these change yearly). Lock the venue and deadline in by the end of Phase 1–2 so Section 15's phase timeline can be planned backward from it.
 
---
 
## 18. References
 
- Zhou, Y., et al. (2022). *Large Language Models Are Human-Level Prompt Engineers.* (Automatic Prompt Engineer / APE).
- Yang, C., et al. (2023). *Large Language Models as Optimizers.* (OPRO).
- Fernando, C., et al. (2023). *PromptBreeder: Self-Referential Self-Improvement via Prompt Evolution.*
- Suzgun, M., & Kalai, A. T. (2024). *Meta-Prompting for AI Systems.*
- Khattab, O., et al. (2023). *DSPy: Compiling Declarative Language Model Calls into Self-Improving Pipelines.*
- Madaan, A., et al. (2023). *Self-Refine: Iterative Refinement with Self-Feedback.*
- Pan, Z., et al. (2024). *LLMLingua-2: Data Distillation for Efficient and Faithful Task-Agnostic Prompt Compression.*
- Eskay v1/v2 project lineage (internal project history — v1: heuristic Chrome-extension prompt shortener; v2: planned distilled prompt-compression system).
- Optional hosted full-power mode pricing — verify the chosen provider's official pricing before enabling paid runtime requests. ESK-005 local Qwen3.5 data labeling has no API charges.
 