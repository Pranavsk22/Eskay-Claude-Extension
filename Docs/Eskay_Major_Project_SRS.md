# Software Requirements Specification
## Eskay v3: Distilled, On-Device Prompt Expansion with an Ask-or-Expand Gate
 
**Author:** Pranav S K  
**Programme:** B.Tech CSE (Data Science & Business Systems), SRM Institute of Science and Technology, Chennai  
**Version:** 1.0
 
## Table of Contents
 
1. [Introduction](#1-introduction)
   - [Purpose](#11-purpose)
   - [Problem Faced by the User](#12-problem-faced-by-the-user)
   - [Proposed Solution](#13-proposed-solution-summary)
   - [Intended Audience](#14-intended-audience)
   - [Scope](#15-scope)
   - [Definitions, Acronyms, and Abbreviations](#16-definitions-acronyms-and-abbreviations)
   - [References](#17-references)
   - [Document Overview](#18-document-overview)
2. [Overall Description](#2-overall-description)
3. [Functional Requirements](#3-functional-requirements)
4. [External Interface Requirements](#4-external-interface-requirements)
5. [Non-Functional Requirements](#5-non-functional-requirements)
6. [System Features](#6-system-features-detailed)
7. [Testing Strategy](#7-testing-strategy)
8. [Benchmark and Research Evaluation Methodology](#8-benchmark-and-research-evaluation-methodology)
9. [Constraints, Assumptions, and Future Work](#9-constraints-assumptions-and-future-work)
- [Appendix A — Worked Example](#appendix-a--worked-example)
- [Appendix B — Traceability Note](#appendix-b--traceability-note)
 
## 1. Introduction
 
### 1.1 Purpose
 
This document specifies the software requirements for Eskay v3, a browser-based system that converts a user’s rough, underspecified idea into a structured, high-quality prompt, using a small distilled on- device model rather than a hosted large-language-model call for every request. This SRS follows the general structure of the IEEE 830 standard and is intended to guide implementation, testing, and the accompanying evaluation reported in a major-project report and an associated research paper.
 
### 1.2 Problem Faced by the User
 
Users routinely struggle to translate a clear idea in their head into a prompt detailed enough for a language model to act on well. A prompt such as “high graphics dragon game inspired by Avatar, Na’vi riding an Ikran, fighting Sky People” captures the user’s intent, but omits information (platform, engine, tone, scope, technical constraints) that materially changes the quality of any response built from it. Two existing mitigations are incomplete:
 
Manual prompt-engineering skill does not scale — most users have neither the time nor the vocabulary to consistently write detailed, well-structured prompts across every domain they might use an LLM for. Hosted “prompt generator” tools (e.g., the prompt-generation feature in the OpenAI Playground) help but have three unaddressed weaknesses: every expansion requires a full hosted model call (no learning, no offline capability, ongoing marginal cost); they never ask a clarifying question when the input is genuinely ambiguous, silently guessing instead; and there is no public evidence that the expanded prompt actually produces a better downstream result, only that it looks more detailed.
 
### 1.3 Proposed Solution (Summary)
 
Eskay v3 addresses this with: (a) an ambiguity classifier that decides, per input, whether to ask one clarifying question or expand immediately; (b) a schema-guided expansion model, distilled from a large teacher model down to a small model that runs client-side via ONNX Runtime Web; and (c) an on-device personalization layer
 
that adapts verbosity, default assumptions, and question-asking behavior to the individual user over time, without any prompt content leaving the device. The system is evaluated not by how the generated prompts look, but by whether executing them against a downstream model produces measurably better results than executing the user’s raw input — the central empirical claim the project is built to test.
 
### 1.4 Intended Audience
 
The project evaluator / examination panel, as the primary technical record of what was built and why. Any collaborator or future contributor extending the system. Reviewers of the associated research paper submission, as a detailed methodology reference.
 
### 1.5 Scope
 
Eskay v3 is a browser extension (with an underlying reusable local pipeline) that:
 
Accepts a short, informal user-written idea as input, in one of a fixed set of supported domains (creative/technical concept briefs, software-requirement-style briefs, marketing/content briefs, and optionally research-question framing). Determines whether the input is ambiguous with respect to the relevant domain schema and, if so, asks exactly one targeted clarifying question. Produces a structured, schema-conforming expanded prompt using an on-device, quantized, distilled model. Learns from the user’s edit/accept/regenerate behavior to personalize future expansions, entirely on-device. Is evaluated via a dedicated offline harness (not shipped to end users) that compares raw-input, teacher-expanded, and student- expanded prompts on downstream task output quality.
 
Out of scope for this version: multi-turn (more than one) clarifying questions per request; iterative/closed-loop prompt refinement using downstream execution feedback (flagged as future work); support for domains beyond the fixed schema list chosen in the project’s scoping phase; server-side storage of any user prompt content.
 
### 1.6 Definitions, Acronyms, and
 
Abbreviations Term                             Meaning The teacher model                      generates high-quality training labels via distillation (ESK-004 used Claude for its historical pilot; ESK-005 uses local Apache-2.0 Qwen3 and excludes Claude labels from student training) The small, distilled, quantized Student model                      model that runs on-device in the shipped extension A fixed, domain-specific structured template (e.g., Objectives, Features, Visual Schema Direction, UX, Reasoning, Summary) that an expansion must conform to
 
The component/decision point Ambiguity gate                      that determines whether to ask a clarifying question or expand immediately A schema field flagged, per domain, as significantly affecting High-impact slot output quality if left unfilled (e.g., “Target Platform”) The client-side inference runtime ONNX Runtime Web                    used to run the quantized student model in-browser The result produced by executing a (raw or expanded) Downstream output                   prompt against a separate, fixed target LLM — the actual object of evaluation
 
### 1.7 References
 
Zhou, Y., et al. (2022). Large Language Models Are Human-Level Prompt Engineers. Yang, C., et al. (2023). Large Language Models as Optimizers. Fernando, C., et al. (2023). PromptBreeder: Self-Referential Self- Improvement via Prompt Evolution. Suzgun, M., & Kalai, A. T. (2024). Meta-Prompting for AI Systems. Khattab, O., et al. (2023). DSPy: Compiling Declarative Language Model Calls into Self-Improving Pipelines. Madaan, A., et al. (2023). Self-Refine: Iterative Refinement with Self-Feedback. Pan, Z., et al. (2024). LLMLingua-2: Data Distillation for Efficient and Faithful Task-Agnostic Prompt Compression. Eskay v1/v2 internal project history (heuristic Chrome-extension prompt shortener; planned distilled prompt-compression system).
 
### 1.8 Document Overview
 
Section 2 describes the product at a high level (perspective, functions, user classes, constraints). Section 3 lists specific functional requirements organized by feature. Section 4 covers external interface requirements. Section 5 specifies non-functional requirements (performance, security/privacy, reliability, usability, portability). Section 6 defines system features in detail with use-case- style descriptions. Section 7 describes the testing strategy. Section 8 describes the benchmark and research-evaluation methodology, distinct from ordinary software testing. Section 9 lists constraints and assumptions. Appendices follow.
 
## 2. Overall Description
 
### 2.1 Product Perspective
 
Eskay v3 is a standalone browser extension with an underlying local- first inference pipeline; it is the next evolution of the Eskay project lineage (v1: heuristic prompt-shortening extension; v2: planned distilled prompt-compression system). It is not a plugin to Jira, Slack, or any third-party product — it is a general-purpose prompt-authoring
 
aid usable before pasting a prompt into any target LLM interface. A companion, dev-only evaluation harness (not distributed to end users) supports the research evaluation described in Section 8.
 
### 2.2 Product Functions (Summary)
 
Accept a rough natural-language idea from the user. Classify the input’s domain (which schema applies). Classify whether the input is ambiguous with respect to that schema’s high-impact slots. If ambiguous, generate and display one clarifying question; accept (or accept skipping) the user’s answer. Generate a schema-conforming structured expansion of the (possibly clarified) input, on-device. Allow the user to edit, accept, or regenerate the output. Track (on-device only) the user’s interaction signal to personalize future sessions. Provide a copy-to-clipboard / export action for the finished prompt.
 
### 2.3 User Classes and Characteristics
 
Needs from the User class           Characteristics system Limited experience Clear clarifying structuring prompts; questions; sensible Novice prompt writer    may not know what schema defaults; low information a good friction prompt needs Knows roughly what        Fast expansion, Experienced/technical they want but wants       minimal unnecessary user                  to save time              questions, easy structuring it            editing Personalization that reduces repeated Uses the tool across Repeat user (any                                questions and multiple sessions in class)                                          matches their usual a similar domain verbosity/style over time Access to the offline evaluation harness, logs of ambiguity- Needs to inspect and    gate decisions Project evaluator / validate system         (locally, for the researcher behavior and results    researcher’s own testing), and reproducible benchmark results
 
### 2.4 Operating Environment
 
Client: modern Chromium-based browser (extension manifest v3 compatible), running on Windows, macOS, or Linux desktop/laptop hardware. Inference: entirely client-side via ONNX Runtime Web for the shipped student model; no mandatory server dependency for the core expansion flow. Optional hosted fallback tier: calls a hosted teacher-scale model
 
directly when the user explicitly opts into “full-power mode” (Section 3.6); requires network access only in that mode. Development/evaluation environment: Python-based training and evaluation harness, run locally or on a cloud GPU instance (e.g., Colab/Kaggle) during development; not part of the shipped product.
 
### 2.5 Design and Implementation
 
Constraints The student model must be small enough to run with acceptable latency (target defined and validated in Phase 3 of the project plan) on mid-range consumer laptop hardware via ONNX Runtime Web. No raw user prompt content or personalization state may be transmitted off-device in the default operating mode. Output must conform to a fixed, versioned schema per domain; free-form, unstructured output is not acceptable for the primary flow. The system must degrade gracefully (fall back to the optional hosted tier or a clear error state) if on-device inference fails or is unsupported by the browser/hardware.
 
### 2.6 Assumptions and Dependencies
 
Assumes local availability of the selected Qwen3 model artifact and Ollama runtime during ESK-005 distillation; the shipped product does not depend on either at runtime. ESK-005 student-training data excludes Claude-labeled pilot rows. Assumes ONNX Runtime Web continues to support the chosen model architecture and quantization scheme at time of deployment. Assumes a small pool of peer raters is available during the evaluation phase for human judgment tasks (Section 8). Depends on the availability and continued licensing terms of any public corpora used for training-data collection (documented in a dataset card, per the project plan).
 
## 3. Functional Requirements
 
Each requirement is labeled FR-- for traceability to test cases in Section 7.
 
### 3.1 Input Handling
 
- **FR-INP-1**: The system shall accept free-text user input of up to a
 
configurable maximum length (e.g., 1,000 characters) via the extension’s input UI.
 
- **FR-INP-2**: The system shall reject or truncate input exceeding the
 
configured maximum length, with a clear message to the user.
 
- **FR-INP-3**: The system shall not persist raw input content beyond
 
the current session unless the user explicitly saves it locally.
 
### 3.2 Domain / Schema Selection
 
- **FR-SCH-1**: The system shall classify the input into one of the
 
supported domain schemas (creative/technical concept brief, software-requirement-style brief, marketing/content brief, and optionally research-question framing).
 
- **FR-SCH-2**: If the domain classifier’s confidence falls below a
 
defined threshold, the system shall default to a generic schema rather than guessing a specific one incorrectly.
 
- **FR-SCH-3**: The active schema and its high-impact slots shall be
 
defined in a versioned, inspectable configuration, not hard-coded inline with the model.
 
### 3.3 Ambiguity Gate
 
- **FR-AMB-1**: The system shall score, per input, the confidence that
 
all high-impact slots of the selected schema can be filled without further user input.
 
- **FR-AMB-2**: If confidence is below the tuned threshold, the system
 
shall generate exactly one clarifying question targeting the single highest information-gain missing slot.
 
- **FR-AMB-3**: The system shall allow the user to answer, skip, or
 
dismiss the clarifying question.
 
- **FR-AMB-4**: If the user skips the clarifying question, the system
 
shall proceed to expansion using schema-appropriate default assumptions and shall record this event locally as a personalization signal.
 
- **FR-AMB-5**: The ambiguity threshold shall be a tunable, versioned
 
parameter, not hard-coded without a documented default.
 
### 3.4 Prompt Expansion
 
- **FR-EXP-1**: Given a (possibly clarified) input and a selected
 
schema, the system shall generate a structured output populating each schema section.
 
- **FR-EXP-2**: The generated output shall conform to the schema’s
 
defined section headers and ordering (validated via constrained/template decoding).
 
- **FR-EXP-3**: The system shall display the generated output in an
 
editable form, allowing the user to modify any section directly.
 
- **FR-EXP-4**: The system shall provide a “regenerate” action that
 
produces a new expansion attempt for the same (possibly edited) input.
 
- **FR-EXP-5**: The system shall provide a “copy to clipboard” / export
 
action for the finished, user-approved output.
 
### 3.5 Personalization
 
- **FR-PER-1**: The system shall record, on-device only, per-session
 
signals: which schema sections were edited, whether the clarifying question was answered or skipped, and whether the output was accepted or regenerated.
 
- **FR-PER-2**: The system shall use accumulated on-device signals to
 
adjust, for future sessions: default verbosity per schema section, the ambiguity-gate threshold, and domain-specific default assumptions.
 
- **FR-PER-3**: The system shall provide a user-accessible option to
 
reset all locally stored personalization state.
 
- **FR-PER-4**: No personalization state shall be transmitted off-device
 
in the default operating mode.
 
### 3.6 Optional Hosted Fallback (“Full-Power
 
Mode”)
 
- **FR-FBK-1**: The system shall provide an explicit, opt-in mode in
 
which expansion is performed by a hosted teacher-scale model instead of the on-device student model.
 
- **FR-FBK-2**: The system shall clearly label full-power mode as
 
requiring network access and (if applicable) incurring API cost, before the user enables it.
 
- **FR-FBK-3**: Full-power mode shall reuse the same schema and
 
ambiguity-gate logic as the on-device path, differing only in which model performs the expansion.
 
### 3.7 Evaluation Harness (Development-
 
Only)
 
- **FR-EVL-1**: The evaluation harness shall support running a fixed
 
test set of inputs through: raw input, teacher expansion, and student expansion, producing downstream outputs from each via a fixed target model.
 
- **FR-EVL-2**: The evaluation harness shall support presenting
 
downstream outputs to human raters in a blinded, randomized- order format for scoring.
 
- **FR-EVL-3**: The evaluation harness shall compute and report inter-
 
rater agreement and statistical significance tests (Section 8) on collected scores.
 
- **FR-EVL-4**: The evaluation harness is a development/research tool
 
and shall not be included in the distributed end-user extension.
 
## 4. External Interface Requirements
 
### 4.1 User Interfaces
 
A browser-extension popup or side panel providing: input text box, domain indicator, clarifying-question prompt (when triggered), structured output display with per-section editing, regenerate/copy actions, and a settings view (full-power mode toggle, personalization reset). Output sections shall be visually distinguished (e.g., headers matching the schema) so the structure is immediately legible, matching the format demonstrated in the project’s worked example (Objectives, Gameplay & Features, Visual Direction, Technical Requirements, User Experience, Reasoning Steps, Final Design Summary).
 
### 4.2 Hardware Interfaces
 
None beyond standard consumer laptop/desktop CPU (and GPU, if available and supported by ONNX Runtime Web for acceleration); no specialized hardware is required.
 
### 4.3 Software Interfaces
 
ONNX Runtime Web: client-side inference engine for the
 
quantized student model. Local Qwen3.5/Ollama OpenAI-compatible endpoint: used only during offline ESK-005 data generation. An optional hosted teacher API may be used at runtime only in full-power mode (Section 3.6), under its separate user-consent and credentials requirements. Browser extension platform APIs (manifest v3): for UI rendering, local storage, and clipboard access. Local storage (browser-provided): for personalization state; no external database in the default mode.
 
### 4.4 Communication Interfaces
 
No external network communication is required for the default (on-device) expansion flow. ESK-005 data generation communicates only with the localhost Qwen3.5/Ollama endpoint; HTTPS calls are optional and limited to the separately enabled full-power mode at runtime.
 
## 5. Non-Functional Requirements
 
### 5.1 Performance Requirements
 
- **NFR-PERF-1**: End-to-end latency (ambiguity check plus
 
expansion) on a mid-range consumer laptop shall not exceed a defined target (e.g., 3–5 seconds), validated by benchmarking in the project’s deployment-engineering phase before the final model size is locked in.
 
- **NFR-PERF-2**: The system shall report benchmarked latency
 
across at least three device/browser tiers (high-end, mid-range, low-end) as part of the project’s results.
 
### 5.2 Security and Privacy Requirements
 
- **NFR-SEC-1**: No raw prompt content or personalization state shall
 
leave the user’s device in the default operating mode.
 
- **NFR-SEC-2**: Data used in full-power mode (Section 3.6) shall be
 
transmitted only over HTTPS and only for the duration of that single request.
 
- **NFR-SEC-3**: Any corpus data collected from public sources for
 
training shall be documented (sourcing, licensing) in a dataset card, and no personally identifying information shall be knowingly included.
 
### 5.3 Reliability / Availability
 
- **NFR-REL-1**: The on-device expansion flow shall function without
 
network connectivity.
 
- **NFR-REL-2**: If on-device inference fails (e.g., unsupported
 
browser/hardware), the system shall present a clear error state and, where available, offer full-power mode as a fallback rather than failing silently.
 
### 5.4 Usability
 
- **NFR-USE-1**: The clarifying question, when triggered, shall be a
 
single, clearly phrased question — the system shall not present more than one question per expansion request.
 
- **NFR-USE-2**: The structured output shall be editable inline without
 
requiring the user to leave the extension UI.
 
### 5.5 Portability
 
- **NFR-PORT-1**: The extension shall run on any Chromium-based
 
browser supporting manifest v3 and WebAssembly (required by ONNX Runtime Web).
 
### 5.6 Maintainability
 
- **NFR-MAINT-1**: Domain schemas shall be defined in versioned
 
configuration files, separable from model code, so new domains can be added without retraining the ambiguity or expansion heads from scratch where feasible.
 
- **NFR-MAINT-2**: The distillation data pipeline (teacher labeling,
 
filtering, dataset card generation) shall be scripted and reproducible, not performed via ad hoc manual steps.
 
## 6. System Features (Detailed)
 
### 6.1 Feature: Ambiguity-Gated Expansion
 
Description: The core end-to-end flow — user enters a rough idea, the system decides whether to ask or expand, and produces a structured prompt.
 
Priority: High (core feature; without this, there is no product).
 
Stimulus/Response sequence: 1. User enters rough input and submits. 2. System selects a domain schema (FR-SCH-1–3). 3. System evaluates ambiguity (FR-AMB-1). If ambiguous, system displays one clarifying question (FR-AMB-2) and waits for an answer or skip (FR- AMB-3–4). 4. System generates the structured expansion (FR-EXP-1– 2) and displays it for editing (FR-EXP-3). 5. User edits, accepts, or regenerates (FR-EXP-4); on acceptance, copies/exports the result (FR- EXP-5).
 
### 6.2 Feature: On-Device Personalization
 
Description: The system adapts to an individual user’s patterns over repeated use, without any data leaving the device.
 
Priority: Medium-High (central to the project’s research claims around personalization, though the core expansion flow functions without it).
 
Stimulus/Response sequence: 1. After each session, the system updates locally stored signal counters (FR-PER-1). 2. On the next session, the ambiguity threshold and default verbosity/assumptions are adjusted accordingly (FR-PER-2) before the next expansion is generated.
 
### 6.3 Feature: Full-Power (Hosted) Mode
 
Description: An explicit opt-in path using a hosted teacher-scale model instead of the on-device student model, for users prioritizing maximum quality over cost/latency/offline capability.
 
Priority: Low-Medium (documented contingency and comparison point, not the primary shipped experience).
 
### 6.4 Feature: Offline Evaluation Harness
 
Description: A development-only tool that runs the three-way comparison (raw input vs. teacher expansion vs. student expansion) against a fixed downstream model and collects blinded human ratings, supporting the project’s H1–H3 hypotheses.
 
Priority: High for the research/academic deliverable, not applicable to end users (not shipped).
 
## 7. Testing Strategy
 
Testing is split into conventional software verification (this section) and research-oriented benchmark evaluation (Section 8) — the two serve different purposes and use different methods.
 
### 7.1 Unit Testing
 
Schema validators: confirm that generated output conforming to / violating the schema is correctly accepted / rejected by the constrained-decoding validation logic. Ambiguity-gate threshold logic: confirm correct ask/expand decisions given synthetic confidence scores at and around the threshold boundary. Personalization state updates: confirm signal counters update correctly given simulated session event sequences, and that the reset action (FR-PER-3) clears state correctly.
 
### 7.2 Integration Testing
 
End-to-end flow test: rough input → domain selection → ambiguity check → (optional) clarifying question → expansion → output display, across each supported domain schema. Fallback path test: simulate on-device inference failure and confirm the system correctly surfaces the error state / full-power mode offer (NFR-REL-2). Cross-browser test: confirm the extension loads and functions on the minimum supported Chromium-based browser versions (NFR- PORT-1).
 
### 7.3 Performance Testing
 
Latency benchmarking across the three device tiers specified in NFR-PERF-1–2, both for the full-precision and quantized model, to validate the deployment-engineering decisions in the project plan.
 
### 7.4 Usability Testing
 
Small-scale dogfooding with peers (as scoped in the project plan’s Phase 5) to catch UI friction points — particularly whether the single clarifying question is perceived as helpful rather than annoying — before formal evaluation begins.
 
### 7.5 Regression Testing
 
A fixed dev-set (distinct from the frozen evaluation test set in Section 8) re-run after any model or schema change, to catch quality regressions before they reach the frozen evaluation phase.
 
## 8. Benchmark and Research
 
Evaluation Methodology This section is distinct from Section 7: it defines how the project’s core research claims are tested, not just whether the software runs correctly.
 
### 8.1 Hypotheses Under Test
 
H1 — Distillation fidelity: downstream output quality from student-model expansions is not significantly different from teacher-model expansions. H2 — Value-add over raw prompting: downstream output quality from expanded prompts is significantly better than from raw, unexpanded user input. H3 — Elicitation beats guessing: for inputs flagged as ambiguous, asking a clarifying question before expanding produces significantly better downstream output quality than expanding immediately with guessed defaults.
 
### 8.2 Evaluation Method
 
## 1. Freeze a held-out test set of 200–300 rough inputs across all
 
supported domains, disjoint from any training or dev data.
 
## 2. Generate conditions per input: raw input; teacher expansion;
 
student expansion; (for the ambiguous subset) gate-enabled expansion with clarification vs. gate-disabled expansion with guessed defaults.
 
## 3. Execute every condition against a single, fixed downstream
 
target model (held constant across all conditions, and distinct from the teacher model, to avoid self-preference bias).
 
## 4. Blind, randomized-order human evaluation of the resulting
 
downstream outputs by 2–3 raters, scoring on defined criteria (specificity, usefulness, faithfulness to stated intent) using a consistent rubric.
 
## 5. Compute inter-rater agreement (e.g., Cohen’s kappa or
 
equivalent) to establish rating reliability.
 
## 6. Run statistical significance tests (paired t-test or Wilcoxon
 
signed-rank test, chosen based on score distribution) for each hypothesis comparison.
 
### 8.3 Ablation Studies
 
Schema-guided (constrained) generation vs. free-text generation. Full-precision vs. quantized student model. Personalization enabled vs. disabled (measured via accept-without- edit rate over a simulated or real session history). Ambiguity-gate threshold sensitivity (quality vs. user-friction trade- off curve).
 
### 8.4 Additional Benchmark Comparisons
 
Where feasible, include a hosted baseline comparison (e.g., the OpenAI Playground’s prompt-generation feature applied to the same held-out inputs) to directly ground the “how is this different from existing tools” claim in measured data rather than assertion. Report a cost/latency comparison table: hosted-teacher-only pipeline vs. Eskay v3 on-device pipeline, covering marginal cost per request, latency across device tiers, and offline capability.
 
### 8.5 Threats to Validity
 
Internal validity: possible noise in teacher-generated training labels; mitigated by quality filtering and manual spot-checks during data collection. Construct validity: the chosen downstream-quality rubric is a proxy for “did the user get what they wanted” — this limitation is acknowledged explicitly rather than treated as a settled metric. External validity: results are scoped to the fixed set of domains/schemas evaluated; broader generalization is named as future work, not claimed. Evaluator bias: mitigated by using a downstream/judge model distinct from the teacher model, and by including blinded human evaluation rather than relying solely on automated scoring.
 
## 9. Constraints, Assumptions, and
 
Future Work
 
### 9.1 Constraints
 
Student model size is bounded by the latency target validated on mid-range consumer hardware (Section 5.1); this bounds achievable output quality relative to the teacher model. Domain coverage is fixed to the schemas chosen during project scoping; adding a new domain requires new teacher-labeled data and, at minimum, fine-tuning of the schema-selection and expansion components. The project’s budget and timeline (per the accompanying project plan) bound the size of the human-evaluation rater pool and the held-out test set.
 
### 9.2 Assumptions
 
The selected local Qwen3.5 model artifact and Ollama runtime remain available for the ESK-005 data-collection phase. No Claude API access or Claude-labeled records are required for ESK-005 student training. ONNX Runtime Web continues to support the chosen model architecture and quantization approach through the deployment phase. Peer raters recruited for human evaluation remain available through the evaluation phase (Phase 6 of the project plan).
 
### 9.3 Future Work (Explicitly Out of Scope
 
for This Version) Multi-turn clarification (more than one question per request) for cases where a single question is insufficient. Iterative, closed-loop prompt refinement using actual downstream execution feedback (OPRO/PromptBreeder-style optimization). Expansion to additional domains beyond the fixed schema set chosen at project scoping. Mobile-browser support, contingent on ONNX Runtime Web / WebAssembly performance on mobile hardware.
 
## Appendix A — Worked Example
 
Raw user input (creative/technical concept brief domain): “I want to create a high graphics dragon game inspired by Avatar, where you are a Na’vi flying an Ikran(dragon). You can control where the dragon goes and attack the sky people.”
 
Ambiguity gate: flags “Target Platform/Engine” and “Tone/Realism Level” as unfilled high-impact slots; asks: “Are you targeting a specific platform and engine (e.g., PC with Unreal Engine 5), or should I propose a reasonable default?”
 
Schema-conforming expansion output (abbreviated): structured sections for Objectives, Gameplay & Features, Visual Direction, Technical Requirements, User Experience, Reasoning Steps, and Final Design Summary — matching the format used as this project’s worked reference example throughout the design and planning process.
 
## Appendix B — Traceability Note
 
Functional requirement IDs (FR-) in Section 3 and non-functional requirement IDs (NFR-) in Section 5 are referenced directly by the corresponding test cases described in Section 7, to support a traceability matrix in the final project report.
 