"""Schema configuration and expansion output validator for Eskay v3.

Validates:
1. Structural integrity of `schemas/schemas.v1.json` (versioned thresholds in (0, 1),
   ordered sections, non-empty high-impact slots, valid generic fallback).
2. Conformance of generated Markdown prompt expansions against a target domain schema
   (exact canonical `## <Header Label>` headings, strict ordering, no duplicates,
   no extra headers, non-empty bodies meeting `min_lines`, ignoring headings inside
   fenced code blocks).

Run self-tests:
    python schemas/validate_schema.py
Validate a Markdown file:
    python schemas/validate_schema.py --domain creative_concept --file path/to/output.md
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple


DEFAULT_SCHEMA_PATH = Path(__file__).resolve().parent / "schemas.v1.json"
FENCE_RE = re.compile(r"^\s*(```|~~~)")
H2_RE = re.compile(r"^##\s+(.+?)\s*$")
ANY_HEADING_RE = re.compile(r"^#{1,6}\s+(.+?)\s*$")
BOLD_COLON_HEADER_RE = re.compile(r"^\*\*(.+?):?\*\*:?\s*$")


@dataclass
class ValidationResult:
    """Result returned by schema pack and expansion validation routines."""

    valid: bool
    errors: List[str] = field(default_factory=list)
    parsed_sections: Dict[str, str] = field(default_factory=dict)


def load_schema_pack(path: Path = DEFAULT_SCHEMA_PATH) -> dict:
    """Load and validate structural invariants of the frozen schema config."""
    with Path(path).open("r", encoding="utf-8") as fh:
        pack = json.load(fh)

    errors = validate_schema_pack(pack)
    if errors:
        raise ValueError("Invalid schema pack configuration:\n- " + "\n- ".join(errors))
    return pack


def validate_schema_pack(pack: dict) -> List[str]:
    """Check versioned thresholds, domains, sections, and high-impact slots."""
    errors: List[str] = []

    if not isinstance(pack, dict):
        return ["Schema pack root must be a JSON object."]

    globals_cfg = pack.get("global_defaults")
    if not isinstance(globals_cfg, dict):
        errors.append("Missing `global_defaults` object.")
        return errors

    for key in ("domain_confidence_threshold", "ambiguity_threshold"):
        val = globals_cfg.get(key)
        if not isinstance(val, (int, float)) or isinstance(val, bool) or not (0.0 < float(val) < 1.0):
            errors.append(f"`global_defaults.{key}` must be a number in (0, 1); got {val!r}.")

    domains = pack.get("domains")
    if not isinstance(domains, dict) or not domains:
        errors.append("Missing or empty `domains` object.")
        return errors

    fallback_id = globals_cfg.get("fallback_domain_id")
    if fallback_id not in domains:
        errors.append(f"Fallback domain `{fallback_id}` missing from `domains`.")

    for domain_id, dom in domains.items():
        if dom.get("schema_id") != domain_id:
            errors.append(f"Domain `{domain_id}` schema_id mismatch: {dom.get('schema_id')!r}.")

        for t_key in ("domain_confidence_threshold", "ambiguity_threshold"):
            t_val = dom.get(t_key)
            if not isinstance(t_val, (int, float)) or isinstance(t_val, bool):
                errors.append(f"`{domain_id}.{t_key}` must be numeric.")
            elif not dom.get("is_fallback") and not (0.0 < float(t_val) < 1.0):
                errors.append(f"`{domain_id}.{t_key}` must be in (0, 1); got {t_val!r}.")
            elif dom.get("is_fallback") and t_key == "ambiguity_threshold" and not (0.0 < float(t_val) < 1.0):
                errors.append(f"`{domain_id}.{t_key}` must be in (0, 1); got {t_val!r}.")

        sections = dom.get("sections", [])
        if not isinstance(sections, list) or len(sections) < 2:
            errors.append(f"Domain `{domain_id}` must define at least 2 ordered sections.")
        else:
            seen_ids = set()
            seen_labels = set()
            for sec in sections:
                sid = sec.get("id")
                label = sec.get("header_label")
                min_lines = sec.get("min_lines", 1)
                if not sid or not label:
                    errors.append(f"Domain `{domain_id}` has section missing id or header_label.")
                if sid in seen_ids or label in seen_labels:
                    errors.append(f"Domain `{domain_id}` has duplicate section `{sid}` / `{label}`.")
                seen_ids.add(sid)
                seen_labels.add(label)
                if not isinstance(min_lines, int) or min_lines < 1:
                    errors.append(f"Domain `{domain_id}` section `{sid}` min_lines must be >= 1.")

        slots = dom.get("high_impact_slots", [])
        if not isinstance(slots, list) or not slots:
            errors.append(f"Domain `{domain_id}` must define non-empty `high_impact_slots`.")
        else:
            for slot in slots:
                for req in ("slot_id", "label", "default_assumption", "fallback_question"):
                    if not str(slot.get(req, "")).strip():
                        errors.append(f"Domain `{domain_id}` slot missing `{req}`.")

    return errors


def _extract_sections(text: str, expected_labels: List[str], strict: bool) -> Tuple[List[Tuple[str, str]], List[str]]:
    """Parse H2 headings outside fenced code blocks and report syntax/variant issues."""
    errors: List[str] = []
    entries: List[Tuple[str, List[str]]] = []
    expected_set = set(expected_labels)
    expected_lower_map = {lbl.lower(): lbl for lbl in expected_labels}

    in_fence = False
    fence_marker = ""
    current_label: Optional[str] = None
    preamble_lines: List[str] = []

    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()

        fence_match = FENCE_RE.match(raw_line)
        if fence_match:
            marker = fence_match.group(1)
            if not in_fence:
                in_fence = True
                fence_marker = marker
            elif marker == fence_marker:
                in_fence = False
                fence_marker = ""
            if current_label is not None:
                entries[-1][1].append(raw_line)
            elif stripped:
                preamble_lines.append(stripped)
            continue

        if not in_fence:
            h2_match = H2_RE.match(stripped)
            if h2_match:
                candidate = h2_match.group(1).strip()
                if strict and candidate.endswith(":"):
                    errors.append(
                        f"Line {line_no}: trailing colon not allowed in canonical H2 header `{stripped}`."
                    )
                    candidate_clean = candidate.rstrip(":").strip()
                else:
                    candidate_clean = candidate.rstrip(":").strip()

                if not strict and candidate_clean.lower() in expected_lower_map:
                    candidate_clean = expected_lower_map[candidate_clean.lower()]

                current_label = candidate_clean
                entries.append((candidate_clean, []))
                continue

            if strict:
                any_h = ANY_HEADING_RE.match(stripped)
                if any_h:
                    h_text = any_h.group(1).rstrip(":").strip()
                    if h_text.lower() in expected_lower_map:
                        errors.append(
                            f"Line {line_no}: section `{h_text}` must use canonical `## ` (H2) heading, got `{stripped}`."
                        )
                        continue
                bold_h = BOLD_COLON_HEADER_RE.match(stripped)
                if bold_h:
                    b_text = bold_h.group(1).rstrip(":").strip()
                    if b_text.lower() in expected_lower_map:
                        errors.append(
                            f"Line {line_no}: bold header `{stripped}` is not canonical; expected `## {expected_lower_map[b_text.lower()]}`."
                        )
                        continue

        if current_label is not None:
            entries[-1][1].append(raw_line)
        elif stripped:
            preamble_lines.append(stripped)

    if preamble_lines:
        errors.append(
            f"Unexpected text before first section header `{expected_labels[0]}`: {preamble_lines[0][:60]!r}"
        )

    parsed_pairs = [(lbl, "\n".join(body_lines).strip()) for lbl, body_lines in entries]
    if not strict:
        # Still reject unknown labels even in non-strict mode.
        for lbl, _ in parsed_pairs:
            if lbl not in expected_set:
                errors.append(f"Unexpected section header `{lbl}`.")
    return parsed_pairs, errors


def validate_expansion(
    text: str,
    domain_id: str,
    schema_pack: Optional[dict] = None,
    strict: bool = True,
) -> ValidationResult:
    """Validate an expanded Markdown prompt against `domain_id` in `schema_pack`."""
    pack = schema_pack if schema_pack is not None else load_schema_pack()
    domains = pack.get("domains", {})

    if domain_id not in domains:
        return ValidationResult(valid=False, errors=[f"Unknown domain_id `{domain_id}`."])

    dom = domains[domain_id]
    if not dom.get("enabled", False):
        return ValidationResult(valid=False, errors=[f"Domain `{domain_id}` is currently disabled."])

    if not isinstance(text, str) or not text.strip():
        return ValidationResult(valid=False, errors=["Expansion output is empty."])

    sections_cfg = dom["sections"]
    expected_labels = [s["header_label"] for s in sections_cfg]
    min_lines_map = {s["header_label"]: s.get("min_lines", 1) for s in sections_cfg}
    id_map = {s["header_label"]: s["id"] for s in sections_cfg}

    parsed_pairs, parse_errors = _extract_sections(text, expected_labels, strict=strict)
    errors = list(parse_errors)

    seen_labels: List[str] = []
    parsed_map: Dict[str, str] = {}

    for label, body in parsed_pairs:
        if label not in id_map:
            if strict:
                errors.append(f"Unexpected or non-canonical section header `{label}`.")
            continue
        if label in parsed_map:
            errors.append(f"Duplicate section header `{label}`.")
            continue
        seen_labels.append(label)
        parsed_map[label] = body

        non_empty_lines = [ln for ln in body.splitlines() if ln.strip()]
        req_lines = min_lines_map[label]
        if len(non_empty_lines) < req_lines:
            errors.append(
                f"Section `{label}` body has {len(non_empty_lines)} non-empty line(s); requires >= {req_lines}."
            )

    missing = [lbl for lbl in expected_labels if lbl not in parsed_map]
    if missing:
        errors.append("Missing required section(s): " + ", ".join(missing))

    if not missing and seen_labels != expected_labels:
        errors.append(
            f"Section ordering mismatch. Expected {expected_labels}, got {seen_labels}."
        )

    section_by_id = {id_map[lbl]: body for lbl, body in parsed_map.items() if lbl in id_map}
    return ValidationResult(valid=len(errors) == 0, errors=errors, parsed_sections=section_by_id)


def select_domain_with_fallback(scores: Dict[str, float], schema_pack: Optional[dict] = None) -> str:
    """Resolve domain classification scores using threshold and tie-break rules."""
    pack = schema_pack if schema_pack is not None else load_schema_pack()
    globals_cfg = pack["global_defaults"]
    domains = pack["domains"]
    fallback_id = globals_cfg["fallback_domain_id"]
    tie_eps = float(globals_cfg.get("multi_domain_tie_epsilon", 0.03))
    tie_order = globals_cfg.get("multi_domain_tie_break_order", [])

    candidates: List[Tuple[str, float]] = []
    for dom_id, score in scores.items():
        dom_cfg = domains.get(dom_id)
        if not dom_cfg or not dom_cfg.get("enabled", False) or dom_cfg.get("is_fallback"):
            continue
        threshold = float(dom_cfg.get("domain_confidence_threshold", globals_cfg["domain_confidence_threshold"]))
        if score >= threshold:
            candidates.append((dom_id, float(score)))

    if not candidates:
        return fallback_id

    max_score = max(score for _, score in candidates)
    top_tied = {dom_id for dom_id, score in candidates if (max_score - score) <= tie_eps}
    for dom_id in tie_order:
        if dom_id in top_tied:
            return dom_id

    candidates.sort(key=lambda item: item[1], reverse=True)
    return candidates[0][0]


def _build_worked_examples() -> Dict[str, str]:
    """Synthetic valid examples for every domain including SRS Appendix A Avatar Ikran."""
    return {
        "creative_concept": (
            "## Objectives\n"
            "Build an atmospheric third-person aerial dragon combat game inspired by Avatar, "
            "focused on bonding with and piloting an Ikran against Sky People forces.\n\n"
            "## Core Features\n"
            "- Free-flight aerial traversal across floating mountain biomes with thermal updrafts.\n"
            "- Lock-on dive attacks, tail sweeps, and dynamic aerial dogfights against gunships.\n\n"
            "## Visual/Technical Direction\n"
            "Target PC using Unreal Engine 5 with Lumen lighting, bioluminescent foliage shaders, "
            "and procedural wind physics.\n\n"
            "## UX Considerations\n"
            "Responsive pitch/roll banking controls, adaptive chase camera, and minimalist diegetic HUD.\n\n"
            "## Reasoning\n"
            "Focusing on a vertical-slice aerial combat arena avoids open-world bloat while delivering "
            "high graphical polish and immediate kinesthetic flight satisfaction.\n\n"
            "## Summary\n"
            "Create a detailed Unreal Engine 5 game design and technical architecture blueprint for an "
            "Ikran aerial combat vertical slice."
        ),
        "software_requirements": (
            "## Problem Statement\n"
            "Design a low-latency webhook ingestion service that validates signed payloads and "
            "routes events reliably without dropping bursts.\n\n"
            "## Scope\n"
            "In-scope: signature verification, deduplication, retry queue, and dead-letter inspection.\n\n"
            "## Functional Requirements\n"
            "- Verify HMAC-SHA256 headers before enqueueing.\n"
            "- Persist idempotency keys for 24 hours.\n"
            "```python\n"
            "## Example payload signature check comment inside code fence\n"
            "def verify_sig(secret: bytes, body: bytes, sig: str) -> bool:\n"
            "    return bool(secret and body and sig)\n"
            "```\n\n"
            "## Non-Functional Requirements\n"
            "Maintain p95 ingestion latency under 80ms at 2,000 requests/second.\n\n"
            "## Constraints\n"
            "Deploy in Python FastAPI backed by Redis and PostgreSQL with zero PII in application logs.\n\n"
            "## Summary\n"
            "Produce a production-ready FastAPI webhook architecture and schema design."
        ),
        "marketing_content": (
            "## Objective\n"
            "Drive developer sign-ups for Eskay v3's private beta launch.\n\n"
            "## Audience\n"
            "Software engineers, AI builders, and technical product managers using LLMs daily.\n\n"
            "## Key Message\n"
            "Turn one rough sentence into structured, high-performing prompts offline in seconds — "
            "with one smart clarifying question instead of bad guesses.\n\n"
            "## Tone/Style\n"
            "Crisp, pragmatic, engineer-to-engineer, avoiding generic AI buzzwords.\n\n"
            "## Channel Constraints\n"
            "Hero landing page headline (<10 words), 3 feature bullets, and a LinkedIn launch thread.\n\n"
            "## Summary\n"
            "Write high-converting launch copy emphasizing on-device privacy and zero-guess prompt clarity."
        ),
        "research_framing": (
            "## Motivation\n"
            "Hosted prompt generators guess missing user intent silently and incur per-call latency.\n\n"
            "## Research Question\n"
            "Does an on-device distilled model paired with a single-question ambiguity gate outperform "
            "unclarified expansion on downstream task quality?\n\n"
            "## Related Work Pointers\n"
            "Contrast against APE, OPRO, Meta-Prompting, DSPy, and LLMLingua-2.\n\n"
            "## Proposed Approach\n"
            "Distill 6k-10k teacher labels into a 60M-350M student with schema-constrained decoding.\n\n"
            "## Evaluation Plan\n"
            "Run blinded multi-rater evaluation on downstream outputs across 200-300 held-out prompts."
        ),
        "generic": (
            "## Objective\n"
            "Create a practical 4-week study roadmap to master SQL query optimization.\n\n"
            "## Key Requirements\n"
            "Cover B-tree indexes, EXPLAIN ANALYZE plans, join ordering, and window functions.\n\n"
            "## Context & Constraints\n"
            "Assume PostgreSQL 16 and 5 hours of study time per week.\n\n"
            "## Output Format\n"
            "Weekly checklist table with hands-on exercises and verification benchmarks.\n\n"
            "## Summary\n"
            "Deliver an actionable PostgreSQL performance study plan tailored to 5 hours/week."
        ),
    }


def run_self_tests() -> int:
    """Execute TC-001-1..4 and edge-case tests against schemas.v1.json."""
    pack = load_schema_pack()
    examples = _build_worked_examples()
    failures: List[str] = []

    def assert_true(cond: bool, name: str, detail: str = "") -> None:
        if cond:
            print(f"PASS: {name}")
        else:
            msg = f"FAIL: {name}" + (f" ({detail})" if detail else "")
            print(msg)
            failures.append(msg)

    # TC-001-4: Thresholds in (0, 1)
    g = pack["global_defaults"]
    assert_true(
        0 < g["ambiguity_threshold"] < 1 and 0 < g["domain_confidence_threshold"] < 1,
        "TC-001-4 thresholds in (0, 1)",
    )

    # TC-001-1 + per-domain validation (including code-fence safety)
    for dom_id, sample in examples.items():
        res = validate_expansion(sample, dom_id, pack, strict=True)
        assert_true(res.valid, f"TC-001-1 valid expansion for `{dom_id}`", "; ".join(res.errors))

    # TC-001-2: Missing section & swapped ordering
    missing_ux = examples["creative_concept"].replace("## UX Considerations\n", "")
    missing_ux = missing_ux.replace(
        "Responsive pitch/roll banking controls, adaptive chase camera, and minimalist diegetic HUD.\n\n",
        "",
    )
    res_missing = validate_expansion(missing_ux, "creative_concept", pack, strict=True)
    assert_true(
        not res_missing.valid and any("UX Considerations" in e for e in res_missing.errors),
        "TC-001-2a reject missing UX Considerations",
        "; ".join(res_missing.errors),
    )

    swapped = (
        "## Summary\nShort summary.\n\n"
        "## Objectives\nGoal.\n\n"
        "## Core Features\nFeatures.\n\n"
        "## Visual/Technical Direction\nUE5.\n\n"
        "## UX Considerations\nControls.\n\n"
        "## Reasoning\nWhy."
    )
    res_swapped = validate_expansion(swapped, "creative_concept", pack, strict=True)
    assert_true(
        not res_swapped.valid and any("ordering mismatch" in e.lower() for e in res_swapped.errors),
        "TC-001-2b reject out-of-order Summary before Objectives",
        "; ".join(res_swapped.errors),
    )

    # TC-001-3: Empty / whitespace-only section body
    empty_sec = examples["generic"].replace(
        "Weekly checklist table with hands-on exercises and verification benchmarks.",
        "   \n   ",
    )
    res_empty = validate_expansion(empty_sec, "generic", pack, strict=True)
    assert_true(
        not res_empty.valid and any("Output Format" in e for e in res_empty.errors),
        "TC-001-3 reject whitespace-only section body",
        "; ".join(res_empty.errors),
    )

    # Edge cases: non-canonical bold/colon headers rejected in strict mode
    bold_hdr = examples["generic"].replace("## Objective", "**Objective:**")
    res_bold = validate_expansion(bold_hdr, "generic", pack, strict=True)
    assert_true(not res_bold.valid, "EdgeCase reject bold-colon header in strict mode")

    colon_hdr = examples["generic"].replace("## Objective", "## Objective:")
    res_colon = validate_expansion(colon_hdr, "generic", pack, strict=True)
    assert_true(not res_colon.valid, "EdgeCase reject trailing colon in strict mode")

    # Edge case: disabled optional domain handling
    pack_disabled = json.loads(json.dumps(pack))
    pack_disabled["domains"]["research_framing"]["enabled"] = False
    res_disabled = validate_expansion(examples["research_framing"], "research_framing", pack_disabled, strict=True)
    assert_true(
        not res_disabled.valid and any("disabled" in e.lower() for e in res_disabled.errors),
        "EdgeCase reject disabled optional domain",
    )

    # Edge case: multi-domain tie-break & low-confidence generic fallback
    low_conf = select_domain_with_fallback({"creative_concept": 0.42, "marketing_content": 0.38}, pack)
    assert_true(low_conf == "generic", f"EdgeCase low confidence -> generic (got {low_conf})")

    tied = select_domain_with_fallback({"creative_concept": 0.72, "software_requirements": 0.71}, pack)
    assert_true(
        tied == "software_requirements",
        f"EdgeCase multi-domain tie-break favors software_requirements (got {tied})",
    )

    print(f"\nSummary: {len(failures)} failure(s).")
    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Eskay v3 schemas and Markdown expansions.")
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA_PATH, help="Path to schemas.v1.json")
    parser.add_argument("--domain", type=str, help="Target domain schema ID")
    parser.add_argument("--file", type=Path, help="Path to Markdown expansion output file")
    parser.add_argument("--non-strict", action="store_true", help="Allow minor case/colon variations")
    args = parser.parse_args()

    if args.file:
        if not args.domain:
            print("Error: --domain is required when validating --file.", file=sys.stderr)
            return 2
        pack = load_schema_pack(args.schema)
        content = args.file.read_text(encoding="utf-8")
        res = validate_expansion(content, args.domain, pack, strict=not args.non_strict)
        if res.valid:
            print(f"VALID: `{args.file}` conforms to schema `{args.domain}`.")
            return 0
        print(f"INVALID: `{args.file}` failed schema `{args.domain}`:")
        for err in res.errors:
            print(f"  - {err}")
        return 1

    return run_self_tests()


if __name__ == "__main__":
    raise SystemExit(main())
