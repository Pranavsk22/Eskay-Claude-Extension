#!/usr/bin/env python3
"""Validate teacher-labeled records and quarantine malformed examples."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Iterable

from ml.scripts.collect_corpus import read_jsonl, write_jsonl
from schemas.validate_schema import load_schema_pack, validate_expansion

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = ROOT / "ml" / "data" / "distilled_qwen3.jsonl"
DEFAULT_OUTPUT = ROOT / "ml" / "data" / "distilled_qwen3_filtered.jsonl"
DEFAULT_QUARANTINE = ROOT / "ml" / "data" / "raw" / "qwen3_filter_rejected.jsonl"
DEFAULT_SCHEMA = ROOT / "schemas" / "schemas.v1.json"
SLOT_COORDINATOR_RE = re.compile(
    r"\b(?:and|or)\b|[,;]|\?\s*(?:what|which|where|when|why|who|how)\b",
    re.IGNORECASE,
)
SLOT_TOPIC_PATTERNS = {
    "target_platform_engine": re.compile(r"\b(?:platform|engine|tech stack)\b", re.IGNORECASE),
    "tone_visual_style": re.compile(r"\b(?:visual style|art style|tone|realism)\b", re.IGNORECASE),
    "experience_scope_mode": re.compile(
        r"\b(?:experience scope|play mode|usage mode|prototype|vertical slice|multiplayer|single-player)\b",
        re.IGNORECASE,
    ),
    "tech_stack_runtime": re.compile(
        r"\b(?:tech stack|runtime|language|framework|deployment environment)\b", re.IGNORECASE
    ),
    "scale_latency_sla": re.compile(
        r"\b(?:scale|latency|uptime|reliability|traffic|user scale)\b", re.IGNORECASE
    ),
    "auth_data_constraints": re.compile(
        r"\b(?:auth|privacy|compliance|sensitive data|PII)\b", re.IGNORECASE
    ),
    "target_audience_persona": re.compile(
        r"\b(?:audience|persona|buyer|consumer)\b", re.IGNORECASE
    ),
    "distribution_channel": re.compile(
        r"\b(?:channel|format|deliverable|landing page|linkedin|email sequence|video script)\b",
        re.IGNORECASE,
    ),
    "brand_voice_cta": re.compile(
        r"\b(?:brand voice|brand tone|call to action|CTA)\b", re.IGNORECASE
    ),
    "hypothesis_baselines": re.compile(
        r"\b(?:hypothesis|baseline|comparison|control group)\b", re.IGNORECASE
    ),
    "evaluation_metrics_dataset": re.compile(
        r"\b(?:dataset|benchmark|success metrics|evaluation metrics)\b", re.IGNORECASE
    ),
    "audience_and_purpose": re.compile(
        r"\b(?:audience|intended for|end use|use it|purpose)\b", re.IGNORECASE
    ),
    "desired_output_format": re.compile(
        r"\b(?:format|level of detail|bullets|checklist|walkthrough|full draft)\b", re.IGNORECASE
    ),
}

REQUIRED_FIELDS = {
    "id",
    "raw_input",
    "domain_id",
    "domain_confidence",
    "missing_high_impact_slots",
    "is_ambiguous",
    "ambiguity_score",
    "clarifying_question",
    "simulated_user_clarification",
    "expansion_unclarified",
    "expansion_clarified",
    "slot_info_gain_estimate",
}


def _is_probability(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 1


def _mentions_multiple_missing_slots(question: str, missing_slots: list[str]) -> bool:
    if len(missing_slots) < 2:
        return False

    mentions = [
        (match.start(), match.end(), slot_id)
        for slot_id in missing_slots
        if slot_id in SLOT_TOPIC_PATTERNS
        for match in SLOT_TOPIC_PATTERNS[slot_id].finditer(question)
    ]
    for index, (start, end, slot_id) in enumerate(mentions):
        for other_start, other_end, other_slot_id in mentions[index + 1 :]:
            if slot_id == other_slot_id:
                continue
            left, right = sorted(((start, end), (other_start, other_end)))
            if SLOT_COORDINATOR_RE.search(question[left[1] : right[0]]):
                return True
    return False


def validate_distilled_record(record: dict[str, Any], schema_pack: dict[str, Any]) -> list[str]:
    errors = [f"Missing required field `{field}`." for field in sorted(REQUIRED_FIELDS - record.keys())]
    if errors:
        return errors

    domains = schema_pack.get("domains", {})
    domain_id = record["domain_id"]
    if not isinstance(domain_id, str) or domain_id not in domains or not domains[domain_id].get("enabled", False):
        return [f"Unknown or disabled domain `{domain_id}`."]

    for field in ("domain_confidence", "ambiguity_score"):
        if not _is_probability(record[field]):
            errors.append(f"`{field}` must be a number in [0, 1].")
    if not isinstance(record["id"], str) or not record["id"].strip():
        errors.append("`id` must be a non-empty string.")
    if not isinstance(record["raw_input"], str) or not record["raw_input"].strip():
        errors.append("`raw_input` must be a non-empty string.")
    if not isinstance(record["is_ambiguous"], bool):
        errors.append("`is_ambiguous` must be a boolean.")

    domain_slots = {slot["slot_id"] for slot in domains[domain_id].get("high_impact_slots", [])}
    missing_slots = record["missing_high_impact_slots"]
    if (
        not isinstance(missing_slots, list)
        or any(not isinstance(slot_id, str) or slot_id not in domain_slots for slot_id in missing_slots)
        or len(missing_slots) != len(set(missing_slots))
    ):
        errors.append("`missing_high_impact_slots` must contain unique slot IDs from the selected domain.")
        missing_slots = []

    info_gain = record["slot_info_gain_estimate"]
    if not isinstance(info_gain, dict):
        errors.append("`slot_info_gain_estimate` must map slot IDs to scores in [0, 1].")
        info_gain = {}
    else:
        if set(info_gain) != set(missing_slots):
            errors.append("`slot_info_gain_estimate` keys must exactly match `missing_high_impact_slots`.")
        for slot_id, score in info_gain.items():
            if slot_id not in domain_slots or not _is_probability(score):
                errors.append(f"Invalid information-gain score for slot `{slot_id}`.")
        if missing_slots and all(slot_id in info_gain and _is_probability(info_gain[slot_id]) for slot_id in missing_slots):
            highest_score = max(info_gain[slot_id] for slot_id in missing_slots)
            if info_gain[missing_slots[0]] != highest_score:
                errors.append("The first missing slot must have the highest information-gain score.")

    if not isinstance(record["is_ambiguous"], bool):
        is_ambiguous = False
    else:
        is_ambiguous = record["is_ambiguous"]
    question = record["clarifying_question"]
    simulated_answer = record["simulated_user_clarification"]
    if is_ambiguous:
        if not missing_slots:
            errors.append("Ambiguous records must identify at least one missing high-impact slot.")
        if not isinstance(question, str) or not question.strip():
            errors.append("Ambiguous records require one clarifying question.")
        else:
            if question.count("?") != 1 or "\n" in question.strip():
                errors.append("Clarifying question must be one single-line question.")
            if _mentions_multiple_missing_slots(question, missing_slots):
                errors.append("Clarifying question bundles multiple questions.")
        if not isinstance(simulated_answer, str) or not simulated_answer.strip():
            errors.append("Ambiguous records require a simulated clarification answer.")
        if record["expansion_unclarified"] == record["expansion_clarified"]:
            errors.append("Clarified and unclarified expansions must differ for ambiguous records.")
    else:
        if missing_slots:
            errors.append("Non-ambiguous records must not list missing high-impact slots.")
        if question is not None:
            errors.append("Non-ambiguous records must set `clarifying_question` to null.")
        if simulated_answer is not None:
            errors.append("Non-ambiguous records must set `simulated_user_clarification` to null.")

    for field in ("expansion_unclarified", "expansion_clarified"):
        expansion = record[field]
        if not isinstance(expansion, str) or not expansion.strip():
            errors.append(f"`{field}` must be non-empty Markdown.")
            continue
        result = validate_expansion(expansion, domain_id, schema_pack, strict=True)
        errors.extend(f"{field}: {message}" for message in result.errors)

    return errors


def filter_records(
    records: Iterable[dict[str, Any]], schema_pack: dict[str, Any]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for record in records:
        errors = validate_distilled_record(record, schema_pack)
        record_id = record.get("id")
        if isinstance(record_id, str) and record_id in seen_ids:
            errors.append(f"Duplicate record ID `{record_id}`.")
        elif isinstance(record_id, str):
            seen_ids.add(record_id)
        if errors:
            rejected.append({"id": record_id, "errors": errors, "record": record})
        else:
            accepted.append(record)
    return accepted, rejected


def calculate_filter_pass_rates(
    accepted_count: int,
    input_count: int,
    expected_count: int | None = None,
) -> dict[str, float | int]:
    if (
        not isinstance(accepted_count, int)
        or isinstance(accepted_count, bool)
        or accepted_count < 0
        or not isinstance(input_count, int)
        or isinstance(input_count, bool)
        or input_count < 1
        or accepted_count > input_count
    ):
        raise ValueError("Filter counts must be non-negative integers with accepted <= input.")
    if expected_count is None:
        expected_count = input_count
    if (
        not isinstance(expected_count, int)
        or isinstance(expected_count, bool)
        or expected_count < input_count
    ):
        raise ValueError("Expected record count must be an integer >= filter input count.")
    return {
        "input_count": input_count,
        "expected_count": expected_count,
        "filter_pass_rate": accepted_count / input_count,
        "pass_rate": accepted_count / expected_count,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--quarantine", type=Path, default=DEFAULT_QUARANTINE)
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA)
    parser.add_argument("--min-pass-rate", type=float, default=0.95)
    parser.add_argument(
        "--expected-count",
        type=int,
        help="Include missing/quarantined labels in the pass-rate denominator.",
    )
    args = parser.parse_args()
    if not 0 <= args.min_pass_rate <= 1:
        parser.error("--min-pass-rate must be in [0, 1]")
    if args.expected_count is not None and args.expected_count < 1:
        parser.error("--expected-count must be positive")

    records = read_jsonl(args.input)
    if not records:
        parser.error(f"No distilled records found in {args.input}")
    if args.expected_count is not None and args.expected_count < len(records):
        parser.error("--expected-count cannot be smaller than the filter input count")
    accepted, rejected = filter_records(records, load_schema_pack(args.schema))
    write_jsonl(args.output, accepted)
    write_jsonl(args.quarantine, rejected)
    pass_rates = calculate_filter_pass_rates(
        len(accepted),
        len(records),
        args.expected_count,
    )
    print(
        json.dumps(
            {
                "accepted_count": len(accepted),
                "rejected_count": len(rejected),
                **pass_rates,
                "output": str(args.output),
                "quarantine": str(args.quarantine),
            },
            indent=2,
        )
    )
    return 0 if pass_rates["pass_rate"] >= args.min_pass_rate else 1


if __name__ == "__main__":
    raise SystemExit(main())
