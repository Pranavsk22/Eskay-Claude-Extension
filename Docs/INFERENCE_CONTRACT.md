# Eskay v3 — Inference, Model Artifact & Integration Contract

> **Traceability:** Plan v3 §5.1–5.3, §7, §10; SRS `FR-SCH-3`, `FR-AMB-1..5`, `FR-EXP-1..2`, `FR-FBK-3`, `FR-EVL-4`.
> **Schema Dependency:** Always validate domain IDs, ordered sections, thresholds, and fallback rules against [`schemas/schemas.v1.json`](../schemas/schemas.v1.json).

---

## 1. Purpose

This document defines the frozen I/O contract shared across all four consumers in Eskay v3 so ML training (`ml/`), browser product development (`eskay/`), hosted fallback (`hostedFallback.js`), and offline evaluation (`eval/`) integrate without blocking or format drift:

1. **Sandosh (`ml/`):** Exports ONNX models, tokenizer assets, and `eskay/model/model_manifest.json` matching these tensor and output formatting specs.
2. **Hitesh (`eskay/src/`):** Implements `inferenceAdapter.js` wrapping `mockInferenceAdapter.js`, `onnxEngine.js` (ONNX Runtime Web), and `hostedFallback.js` (Full-Power Mode) behind one identical JS API.
3. **Pranav (`eval/`):** Evaluates student, teacher, and raw conditions using the exact same prompt formatting and schema validation invariants.

---

## 2. JavaScript Inference Adapter API (`eskay/src/`)

Every inference backend (`mockInferenceAdapter.js`, `onnxEngine.js`, `hostedFallback.js`) **must** implement the following async/promise-compatible methods and return deterministic JSON envelopes without throwing uncaught exceptions on invalid user input or missing model assets.

### 2.1 `classifyAndScoreAmbiguity(rawInput, options?)`

**Input Parameters:**
```json
{
  "rawInput": "high graphics dragon game inspired by Avatar, Na'vi riding an Ikran, fighting Sky People",
  "options": {
    "userProfile": {
      "ambiguityThresholdOffset": 0.0,
      "domainDefaultSlots": {}
    },
    "maxInputChars": 1000,
    "schemaPack": "<loaded schemas.v1.json object>"
  }
}
```

**Success Return Shape (`ok: true`):**
```json
{
  "ok": true,
  "domainId": "creative_concept",
  "domainConfidence": 0.91,
  "domainScores": {
    "creative_concept": 0.91,
    "software_requirements": 0.04,
    "marketing_content": 0.03,
    "research_framing": 0.02
  },
  "isAmbiguous": true,
  "ambiguityScore": 0.34,
  "effectiveThreshold": 0.65,
  "missingSlots": [
    {
      "slotId": "target_platform_engine",
      "label": "Target Platform & Engine/Tech Stack",
      "confidence": 0.15,
      "expectedInfoGain": 0.84
    }
  ],
  "clarifyingQuestion": "Are you targeting a specific platform and engine or tech stack (e.g., PC with Unreal Engine 5, or mobile with Unity)?",
  "latencyMs": 18.4,
  "backendUsed": "onnx-wasm | onnx-webgpu | hosted-claude | mock"
}
```

**Invariants:**
1. If `topDomainScore < domain_confidence_threshold`, `domainId` **must** resolve to `"generic"` (`FR-SCH-2`).
2. `ambiguityScore` represents confidence in `[0.0, 1.0]` that **all** high-impact slots of `domainId` can be inferred directly from `rawInput` (plus `domainDefaultSlots`).
3. `isAmbiguous` is `true` iff `ambiguityScore < effectiveThreshold`, where `effectiveThreshold = clamp(base_ambiguity_threshold + ambiguityThresholdOffset, 0.25, 0.90)`.
4. When `isAmbiguous === true`, `clarifyingQuestion` **must** be a single concise question string ending in `?` (targeting `missingSlots[0]`, the highest `expectedInfoGain` slot). Never emit > 1 question (`NFR-USE-1`).
5. When `isAmbiguous === false`, `clarifyingQuestion` **must** be `null`.

---

### 2.2 `expandPrompt(request)`

**Input Parameters:**
```json
{
  "rawInput": "high graphics dragon game inspired by Avatar, Na'vi riding an Ikran, fighting Sky People",
  "domainId": "creative_concept",
  "clarificationQuestion": "Are you targeting a specific platform and engine or tech stack?",
  "clarificationAnswer": "PC desktop using Unreal Engine 5",
  "verbosityOverrides": {
    "objectives": "normal",
    "core_features": "detailed",
    "visual_technical_direction": "detailed",
    "ux_considerations": "normal",
    "reasoning": "concise",
    "summary": "concise"
  },
  "mode": "on_device | full_power | mock",
  "schemaPack": "<loaded schemas.v1.json object>"
}
```
> **Skip Handling (`FR-AMB-4`):** If the user skips or dismisses the clarifying question, callers pass `clarificationAnswer: null`. The adapter must expand cleanly using each missing slot's `default_assumption` from `schemas.v1.json`.

**Success Return Shape (`ok: true`):**
```json
{
  "ok": true,
  "domainId": "creative_concept",
  "usedDefaults": false,
  "sections": [
    { "id": "objectives", "header": "Objectives", "content": "..." },
    { "id": "core_features", "header": "Core Features", "content": "..." },
    { "id": "visual_technical_direction", "header": "Visual/Technical Direction", "content": "..." },
    { "id": "ux_considerations", "header": "UX Considerations", "content": "..." },
    { "id": "reasoning", "header": "Reasoning", "content": "..." },
    { "id": "summary", "header": "Summary", "content": "..." }
  ],
  "rawMarkdown": "## Objectives\n...\n\n## Core Features\n...",
  "latencyMs": 1420.5,
  "tokensGenerated": 286,
  "backendUsed": "onnx-wasm | onnx-webgpu | hosted-claude | mock"
}
```

**Invariants:**
1. `sections` must match `schemas.v1.json` for `domainId` in **exact order**, with every body non-empty (`min_lines >= 1`).
2. `rawMarkdown` must assemble canonical `## <header>\n<content>` blocks separated by `\n\n` and pass `validateExpansion(rawMarkdown, domainId, schemaPack, { strict: true })`.
3. Valid values for `verbosityOverrides[sectionId]` are `"concise"`, `"normal"`, `"detailed"` (defaulting to each section's `default_verbosity`).

---

### 2.3 Structured Error Contract (`ok: false`)

Adapters must never throw uncaught exceptions on bad inputs, missing manifest files, or unavailable WASM/WebGPU hardware. Return:

```json
{
  "ok": false,
  "errorCode": "EMPTY_INPUT | INPUT_TOO_LONG | UNKNOWN_OR_DISABLED_DOMAIN | MODEL_MANIFEST_MISSING | INVALID_MANIFEST | INFERENCE_UNAVAILABLE | NETWORK_ERROR",
  "message": "Human-readable diagnostic description",
  "recoverableWithFallback": true,
  "backendUsed": "onnx-wasm | mock | hosted-claude"
}
```

---

## 3. Prompt Delimiters & Model Text Formatting Protocol

To ensure identical tokenization between Python training (`ESK-008`–`ESK-010`) and JS runtime (`ESK-014`–`ESK-015`):

1. **Task Conditioning Format (Python & JS Parity):**
   - Domain/Ambiguity classification prompt prefix:
     `[ESKAY_GATE] <raw_input>`
   - Expansion prompt prefix (unclarified / skipped):
     `[ESKAY_EXPAND] [DOMAIN:<domain_id>] [VERBOSITY:<verbosity_tag>] <raw_input>`
   - Expansion prompt prefix (clarified):
     `[ESKAY_EXPAND] [DOMAIN:<domain_id>] [VERBOSITY:<verbosity_tag>] <raw_input> [CLARIFY_Q] <clarifying_question> [CLARIFY_A] <clarification_answer>`
2. **Constrained Output Markers:**
   - Every section begins on a new line with exact `## <Header Label>\n`.
   - Detailed token-level logit masking rules will be finalized by Sandosh in `Docs/CONSTRAINED_DECODING_SPEC.md` (`ESK-009`).

---

## 4. Model Bundle & `eskay/model/model_manifest.json` Specification

The `eskay/model/` directory shipped in the extension (and tested in Python/Node) must contain `model_manifest.json` conforming to [`eskay/model/model_manifest.example.json`](../eskay/model/model_manifest.example.json):

| Field | Type | Description |
|---|---|---|
| `manifest_version` | `string` | `"1.0.0"` |
| `model_pack_version` | `string` | Semantic version of trained weights (e.g. `"3.0.0-rc1"`) |
| `architecture` | `string` | `"encoder-decoder"`, `"decoder-only"`, or `"split-heads"` |
| `quantization` | `string` | `"int8"` (primary shipped) or `"fp32"` (dev baseline) |
| `tokenizer` | `object` | `{ "type": "bpe|wordpiece|sentencepiece", "file": "tokenizer.json", "config_file": "tokenizer_config.json", "max_input_tokens": 512, "max_output_tokens": 512 }` |
| `components` | `object` | Map of model components (`gate_classifier`, `question_generator`, `prompt_expander` — or unified entry) each specifying `file`, `sha256`, `input_names[]`, `output_names[]`, and `use_kv_cache` (`bool`) |
| `schema_pack_version` | `string` | Must match `schemas/schemas.v1.json` (`"1.0.0"`) |

### Missing Manifest Behavior
Calling `validateManifest(manifestOrNull)` when `model_manifest.json` is absent or malformed must return:
`{ ok: false, errorCode: "MODEL_MANIFEST_MISSING" | "INVALID_MANIFEST", recoverableWithFallback: true, message: "..." }`.

### Large Model Asset Git Strategy
- Never commit raw training checkpoints (`.pt`, `.safetensors`, `.ckpt`) to Git.
- If final quantized `.onnx` bundles in `eskay/model/` exceed **50 MB**, track `*.onnx` via **Git LFS** (`.gitattributes`: `eskay/model/*.onnx filter=lfs diff=lfs merge=lfs -text`) or document a deterministic fetch script + SHA-256 verification in `eskay/model/README.md` before `ESK-010` merges.
