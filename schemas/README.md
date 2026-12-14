# Eskay v3 Frozen Domain Schemas (`schemas.v1.json`)

> **Traceability:** Plan v3 §6.1, §8, §12; SRS `FR-SCH-1..3`, `FR-AMB-5`, `NFR-MAINT-1`, Appendix A.

This directory holds the single authoritative, versioned domain schema configuration shared across:
- **Python Teacher Distillation & Student Training** (`ml/`)
- **Constrained Decoding & Validation** (`ml/` and `eskay/`)
- **Browser Extension UI & On-Device Personalization** (`eskay/`)
- **Offline Evaluation Harness** (`eval/`)

---

## 1. Phase 1 Schema Freeze Policy

Per `Eskay_Major_Project_Plan_v3.md` (§12 Feasibility Assessment & §15 Phase 1), **the target domain list and ordered schema headers in `schemas.v1.json` are frozen at the end of Phase 1** (`ESK-001`) to prevent scope creep and keep training, constrained decoding, and evaluation aligned.

- **Core Domains (`enabled: true`):**
  1. `creative_concept` — `Objectives`, `Core Features`, `Visual/Technical Direction`, `UX Considerations`, `Reasoning`, `Summary`
  2. `software_requirements` — `Problem Statement`, `Scope`, `Functional Requirements`, `Non-Functional Requirements`, `Constraints`, `Summary`
  3. `marketing_content` — `Objective`, `Audience`, `Key Message`, `Tone/Style`, `Channel Constraints`, `Summary`
- **Optional Domain (`optional: true`, toggleable before Phase 2 freeze via `"enabled"`):**
  4. `research_framing` — `Motivation`, `Research Question`, `Related Work Pointers`, `Proposed Approach`, `Evaluation Plan`
- **Fallback Domain (`is_fallback: true`):**
  5. `generic` — `Objective`, `Key Requirements`, `Context & Constraints`, `Output Format`, `Summary`

> **Note on SRS Appendix A Mapping:** The Avatar Ikran game example in SRS Appendix A uses descriptive conceptual labels (`Gameplay & Features`, `Visual Direction`, `Technical Requirements`, `User Experience`, `Reasoning Steps`, `Final Design Summary`) which map 1-to-1 onto `creative_concept`'s frozen canonical sections (`Core Features`, `Visual/Technical Direction`, `UX Considerations`, `Reasoning`, `Summary`).

---

## 2. Canonical Output Formatting Rules

All schema-guided expansions (teacher distillation outputs, constrained student model outputs, Full-Power Mode outputs, and extension copy/export formatting) **must emit canonical Markdown H2 headings**:

```markdown
## Objectives
...

## Core Features
...
```

### Strict Validation Invariants
1. Every enabled section for the target `domain_id` must appear **exactly once** and in the **exact declared order**.
2. Headers must use exact `## <Header Label>` syntax without trailing colons (`## Objectives:`) or bold wrappers (`**Objectives:**`) in canonical `strict` mode.
3. Markdown headings inside fenced code blocks (` ``` ... ``` `) are ignored so code snippets inside technical sections never trigger false header matches.
4. No extra/unknown `##` headings outside the active schema are allowed.
5. Every section body must contain non-empty text meeting `min_lines` (`>= 1` non-empty line).

---

## 3. High-Impact Slots, Ambiguity Threshold & Multi-Domain Routing

- **Ambiguity Gate (`FR-AMB-1..5`):** Each domain defines `high_impact_slots[]` with a `why_high_impact` justification, a safe `default_assumption` (used if the user skips clarification), and a deterministic `fallback_question`. When the ambiguity classifier's confidence that all high-impact slots are inferable falls below `ambiguity_threshold` (`0.65` default), Eskay asks **at most one** question targeting the highest-information-gain missing slot.
- **Generic Fallback (`FR-SCH-2`):** If the domain classifier's top confidence falls below `domain_confidence_threshold` (`0.55` default), Eskay routes the prompt to `generic` rather than guessing a wrong specialized domain.
- **Multi-Domain Tie-Break:** If two enabled non-fallback domains both score `>= domain_confidence_threshold` and lie within `multi_domain_tie_epsilon` (`0.03`), the deterministic priority order in `global_defaults.multi_domain_tie_break_order` resolves the tie (`software_requirements` > `creative_concept` > `marketing_content` > `research_framing`).

---

## 4. Running Schema Validators

```bash
# Python validator + self-test suite
python schemas/validate_schema.py

# Validate a specific file against a domain schema
python schemas/validate_schema.py --domain creative_concept --file path/to/expansion.md

# JS validator + structural parity test suite
node test/schema-config-test.js
```
