#!/usr/bin/env python3
"""Validate distilled examples and materialize reproducible multi-task splits."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from ml.scripts.collect_corpus import read_jsonl, write_jsonl
from ml.scripts.filter_distilled import validate_distilled_record
from ml.scripts.split_dataset import find_split_leaks
from schemas.validate_schema import load_schema_pack, validate_expansion

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TRAIN_INPUT = ROOT / "ml" / "data" / "train.jsonl"
DEFAULT_DEV_INPUT = ROOT / "ml" / "data" / "dev.jsonl"
DEFAULT_TEST_INPUT = ROOT / "ml" / "data" / "test_frozen.jsonl"
DEFAULT_TEACHER_INPUT = ROOT / "ml" / "data" / "distilled_qwen3_filtered.jsonl"
DEFAULT_RAW_TEACHER_INPUT = ROOT / "ml" / "data" / "distilled_qwen3.jsonl"
DEFAULT_FILTER_REJECTIONS = ROOT / "ml" / "data" / "raw" / "qwen3_filter_rejected.jsonl"
DEFAULT_OUTPUT_DIR = ROOT / "ml" / "data" / "interim"
DEFAULT_MANIFEST = ROOT / "ml" / "reports" / "esk005_dataset_summary.json"
DEFAULT_REVIEW_TEMPLATE = DEFAULT_OUTPUT_DIR / "dev_ambiguity_review_template.jsonl"
DEFAULT_SPOT_CHECK_TEMPLATE = DEFAULT_OUTPUT_DIR / "spot_check_review_template.jsonl"
DEFAULT_HUMAN_REVIEW = ROOT / "ml" / "data" / "dev_ambiguity_human.jsonl"
SIMILARITY_THRESHOLD_PERCENT = 80
DEFAULT_REVIEW_SAMPLE_SIZE = 150


def _read_source_splits(
    train_path: Path, dev_path: Path, test_path: Path
) -> dict[str, list[dict[str, Any]]]:
    splits = {
        "train": read_jsonl(train_path),
        "dev": read_jsonl(dev_path),
        "test_frozen": read_jsonl(test_path),
    }
    all_ids: dict[str, str] = {}
    for split_name, records in splits.items():
        seen_in_split: set[str] = set()
        for record in records:
            record_id = record.get("id")
            raw_input = record.get("raw_input")
            if not isinstance(record_id, str) or not record_id:
                raise ValueError(f"{split_name} contains a record without a valid id.")
            if record_id in seen_in_split:
                raise ValueError(f"{split_name} contains duplicate ID {record_id!r}.")
            seen_in_split.add(record_id)
            if not isinstance(raw_input, str) or not raw_input.strip():
                raise ValueError(f"{split_name} record {record_id!r} has empty raw_input.")
            previous_split = all_ids.get(record_id)
            if previous_split is not None:
                raise ValueError(
                    f"Record ID {record_id!r} appears in both {previous_split} and {split_name}."
                )
            all_ids[record_id] = split_name

    leaks = find_split_leaks(splits, threshold=SIMILARITY_THRESHOLD_PERCENT)
    if leaks:
        raise ValueError(
            f"Found {len(leaks)} exact or high-similarity cross-split leaks "
            f"(threshold {SIMILARITY_THRESHOLD_PERCENT}%): {leaks[:3]}"
        )
    return splits


def _source_record_index(
    splits: dict[str, list[dict[str, Any]]],
) -> tuple[dict[str, tuple[str, dict[str, Any]]], dict[str, set[str]]]:
    records_by_id: dict[str, tuple[str, dict[str, Any]]] = {}
    ids_by_split: dict[str, set[str]] = {}
    for split_name, records in splits.items():
        ids_by_split[split_name] = set()
        for record in records:
            record_id = record["id"]
            records_by_id[record_id] = (split_name, record)
            ids_by_split[split_name].add(record_id)
    return records_by_id, ids_by_split


def _validate_teacher_records(
    records: list[dict[str, Any]],
    source_by_id: dict[str, tuple[str, dict[str, Any]]],
    schema_pack: dict[str, Any],
) -> dict[str, list[dict[str, Any]]]:
    accepted_by_split: dict[str, list[dict[str, Any]]] = {"train": [], "dev": []}
    seen_ids: set[str] = set()
    provenance: set[tuple[str, ...]] = set()
    for record in records:
        provider = record.get("teacher_provider")
        model = record.get("teacher_model")
        digest = record.get("teacher_model_digest")
        quantization = record.get("teacher_model_quantization")
        teacher_license = record.get("teacher_license")
        cost = record.get("cost_usd")
        model_family = None
        if isinstance(model, str):
            if model.casefold().startswith("qwen3.5:"):
                model_family = "Qwen3.5"
            elif model.casefold().startswith("qwen3:"):
                model_family = "Qwen3"
        if (
            provider != "local_openai"
            or model_family is None
            or record.get("teacher_model_family") != model_family
            or not isinstance(digest, str)
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest)
            or not isinstance(quantization, str)
            or not quantization.strip()
            or teacher_license != "Apache-2.0"
            or not isinstance(cost, (int, float))
            or isinstance(cost, bool)
            or cost != 0.0
        ):
            raise ValueError(
                f"Distilled record {record.get('id')!r} is missing valid local Qwen "
                "Apache-2.0 zero-cost provenance."
            )

        provenance.add((provider, model, model_family, digest, quantization, teacher_license))

        record_id = record.get("id")
        if not isinstance(record_id, str) or not record_id:
            raise ValueError("A distilled record is missing a valid id.")
        if record_id in seen_ids:
            raise ValueError(f"Distilled input contains duplicate ID {record_id!r}.")
        seen_ids.add(record_id)

        source_entry = source_by_id.get(record_id)
        if source_entry is None:
            raise ValueError(
                f"Distilled record {record_id!r} is not in train or dev; "
                "test_frozen and unknown records are not allowed."
            )
        split_name, source = source_entry
        if split_name == "test_frozen":
            raise ValueError(f"Distilled record {record_id!r} leaked from test_frozen.")
        if record.get("raw_input") != source.get("raw_input"):
            raise ValueError(f"Distilled record {record_id!r} changed its source raw_input.")
        if record.get("source_domain_id") != source.get("domain_id"):
            raise ValueError(f"Distilled record {record_id!r} has mismatched source domain.")
        for field in ("source_id", "license"):
            if record.get(field) != source.get(field):
                raise ValueError(f"Distilled record {record_id!r} has mismatched {field}.")

        errors = validate_distilled_record(record, schema_pack)
        if errors:
            raise ValueError(
                f"Distilled record {record_id!r} failed schema/quality validation: "
                + "; ".join(errors)
            )
        accepted_by_split[split_name].append(record)
    if len(provenance) > 1:
        raise ValueError("Distilled records mix different Qwen model provenance.")
    return accepted_by_split


def compute_ambiguity_class_weights(
    train_records: list[dict[str, Any]],
) -> dict[str, dict[str, float]]:
    counts: dict[str, Counter[bool]] = defaultdict(Counter)
    for record in train_records:
        counts[record["domain_id"]][record["is_ambiguous"]] += 1

    weights: dict[str, dict[str, float]] = {}
    for domain_id, domain_counts in sorted(counts.items()):
        total = sum(domain_counts.values())
        if not domain_counts[True] or not domain_counts[False]:
            raise ValueError(
                f"Training data for {domain_id!r} must include both ambiguity classes."
            )
        weights[domain_id] = {
            "false": total / (2 * domain_counts[False]),
            "true": total / (2 * domain_counts[True]),
        }
    return weights


def balance_domain_records(
    records: list[dict[str, Any]], enabled_domains: list[str], seed: int
) -> list[dict[str, Any]]:
    by_domain: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        by_domain[record["domain_id"]].append(record)
    missing_domains = set(enabled_domains) - by_domain.keys()
    if missing_domains:
        raise ValueError(f"No valid teacher records for domains: {sorted(missing_domains)}.")
    quota = min(len(by_domain[domain_id]) for domain_id in enabled_domains)
    if quota == 0:
        raise ValueError("Cannot balance domains when a domain has no valid records.")

    rng = random.Random(seed)
    balanced: list[dict[str, Any]] = []
    for domain_id in enabled_domains:
        candidates = sorted(by_domain[domain_id], key=lambda row: row["id"])
        balanced.extend(rng.sample(candidates, quota))
    return sorted(balanced, key=lambda row: row["id"])


def _task_example(
    record: dict[str, Any],
    split_name: str,
    task: str,
    input_data: dict[str, Any],
    target: dict[str, Any],
    sample_weight: float | None = None,
) -> dict[str, Any]:
    example = {
        "id": record["id"],
        "split": split_name,
        "task": task,
        "domain_id": record["domain_id"],
        "input": input_data,
        "target": target,
    }
    if sample_weight is not None:
        example["sample_weight"] = sample_weight
    return example


def build_task_examples(
    records: list[dict[str, Any]],
    split_name: str,
    class_weights: dict[str, dict[str, float]],
    schema_pack: dict[str, Any],
) -> list[dict[str, Any]]:
    examples: list[dict[str, Any]] = []
    for record in sorted(records, key=lambda row: row["id"]):
        domain_id = record["domain_id"]
        raw_input = record["raw_input"]
        is_ambiguous = record["is_ambiguous"]
        missing_slots = record["missing_high_impact_slots"]
        slot_id = missing_slots[0] if is_ambiguous else None

        examples.append(
            _task_example(
                record,
                split_name,
                "domain_classification",
                {"raw_input": raw_input},
                {"domain_id": domain_id},
            )
        )
        examples.append(
            _task_example(
                record,
                split_name,
                "ambiguity_scoring",
                {"raw_input": raw_input, "domain_id": domain_id},
                {
                    "is_ambiguous": is_ambiguous,
                    "ambiguity_score": record["ambiguity_score"],
                    "missing_high_impact_slots": missing_slots,
                    "slot_id": slot_id,
                },
                class_weights[domain_id][str(is_ambiguous).lower()],
            )
        )
        if is_ambiguous:
            question_input = {
                "raw_input": raw_input,
                "domain_id": domain_id,
                "slot_id": slot_id,
            }
            examples.append(
                _task_example(
                    record,
                    split_name,
                    "clarifying_question",
                    question_input,
                    {"question": record["clarifying_question"]},
                )
            )

        examples.append(
            _task_example(
                record,
                split_name,
                "schema_expansion",
                {"raw_input": raw_input, "domain_id": domain_id, "clarification": None},
                {"markdown": record["expansion_unclarified"], "condition": "unclarified"},
            )
        )
        if is_ambiguous:
            examples.append(
                _task_example(
                    record,
                    split_name,
                    "schema_expansion",
                    {
                        "raw_input": raw_input,
                        "domain_id": domain_id,
                        "clarification": {
                            "question": record["clarifying_question"],
                            "answer": record["simulated_user_clarification"],
                        },
                    },
                    {"markdown": record["expansion_clarified"], "condition": "clarified"},
                )
            )

    validate_task_examples(examples, schema_pack)
    return examples


def validate_task_examples(
    examples: list[dict[str, Any]], schema_pack: dict[str, Any]
) -> None:
    domains = schema_pack["domains"]
    for example in examples:
        domain_id = example.get("domain_id")
        if domain_id not in domains or not domains[domain_id].get("enabled"):
            raise ValueError(f"Task record has unknown or disabled domain {domain_id!r}.")
        task = example.get("task")
        input_data = example.get("input")
        target = example.get("target")
        if not isinstance(input_data, dict) or not isinstance(target, dict):
            raise ValueError(f"Task record {example.get('id')!r} has invalid input/target.")
        if not isinstance(input_data.get("raw_input"), str) or not input_data["raw_input"].strip():
            raise ValueError(f"Task record {example.get('id')!r} has empty raw_input.")

        if task == "domain_classification":
            if target.get("domain_id") != domain_id:
                raise ValueError(f"Task record {example['id']!r} has an invalid domain target.")
        elif task == "ambiguity_scoring":
            score = target.get("ambiguity_score")
            missing_slots = target.get("missing_high_impact_slots")
            valid_slots = {
                slot["slot_id"] for slot in domains[domain_id].get("high_impact_slots", [])
            }
            if not isinstance(target.get("is_ambiguous"), bool):
                raise ValueError(f"Task record {example['id']!r} has invalid ambiguity target.")
            if not isinstance(score, (int, float)) or isinstance(score, bool) or not 0 <= score <= 1:
                raise ValueError(f"Task record {example['id']!r} has invalid ambiguity score.")
            if (
                not isinstance(missing_slots, list)
                or any(slot_id not in valid_slots for slot_id in missing_slots)
            ):
                raise ValueError(f"Task record {example['id']!r} has invalid missing slots.")
            slot_id = target.get("slot_id")
            if target["is_ambiguous"]:
                if not missing_slots or slot_id != missing_slots[0]:
                    raise ValueError(f"Task record {example['id']!r} has invalid top slot.")
            elif missing_slots or slot_id is not None:
                raise ValueError(f"Clear task record {example['id']!r} must not target a slot.")
        elif task == "clarifying_question":
            question = target.get("question")
            slots = {slot["slot_id"] for slot in domains[domain_id].get("high_impact_slots", [])}
            if (
                not isinstance(question, str)
                or question.count("?") != 1
                or not isinstance(input_data.get("slot_id"), str)
                or input_data["slot_id"] not in slots
            ):
                raise ValueError(f"Task record {example['id']!r} has invalid question target.")
        elif task == "schema_expansion":
            result = validate_expansion(target.get("markdown"), domain_id, schema_pack, strict=True)
            if not result.valid:
                raise ValueError(
                    f"Task record {example['id']!r} has invalid schema expansion: "
                    + "; ".join(result.errors)
                )
        else:
            raise ValueError(f"Task record {example.get('id')!r} has unknown task {task!r}.")


def create_human_review_template(
    dev_records: list[dict[str, Any]],
    sample_size: int = DEFAULT_REVIEW_SAMPLE_SIZE,
    seed: int = 20261216,
) -> list[dict[str, Any]]:
    if not 150 <= sample_size <= 200:
        raise ValueError("Human ambiguity review sample size must be between 150 and 200.")
    by_domain: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in dev_records:
        by_domain[record["domain_id"]].append(record)
    if not by_domain:
        raise ValueError("Development split is empty.")

    domains = sorted(by_domain)
    base_quota, remainder = divmod(sample_size, len(domains))
    rng = random.Random(seed)
    selected: list[dict[str, Any]] = []
    for index, domain_id in enumerate(domains):
        quota = base_quota + (1 if index < remainder else 0)
        candidates = sorted(by_domain[domain_id], key=lambda row: row["id"])
        if len(candidates) < quota:
            raise ValueError(
                f"Need {quota} dev examples for {domain_id!r}; found {len(candidates)}."
            )
        selected.extend(rng.sample(candidates, quota))

    return [
        {
            "id": record["id"],
            "domain_id": record["domain_id"],
            "raw_input": record["raw_input"],
            "human_is_ambiguous": None,
            "human_missing_high_impact_slots": None,
            "reviewer": None,
            "review_status": "pending",
        }
        for record in sorted(selected, key=lambda row: row["id"])
    ]


def create_spot_check_template(
    records: list[dict[str, Any]], seed: int = 20261216
) -> list[dict[str, Any]]:
    sample_size = math.ceil(len(records) * 0.05)
    if not sample_size:
        raise ValueError("Cannot create a spot-check template from an empty dataset.")
    rng = random.Random(seed)
    selected = rng.sample(sorted(records, key=lambda row: row["id"]), sample_size)
    return [
        {
            "id": record["id"],
            "domain_id": record["domain_id"],
            "raw_input": record["raw_input"],
            "is_ambiguous": record["is_ambiguous"],
            "missing_high_impact_slots": record["missing_high_impact_slots"],
            "clarifying_question": record["clarifying_question"],
            "expansion_unclarified": record["expansion_unclarified"],
            "expansion_clarified": record["expansion_clarified"],
            "human_review": {
                "schema_complete": None,
                "label_matches_input": None,
                "clarification_behavior_correct": None,
                "expansions_are_useful": None,
                "notes": "",
                "reviewer": None,
                "review_status": "pending",
            },
        }
        for record in sorted(selected, key=lambda row: row["id"])
    ]


def validate_spot_check_review(
    review_records: list[dict[str, Any]],
    expected_records: list[dict[str, Any]],
) -> dict[str, Any]:
    expected_by_id = {record["id"]: record for record in expected_records}
    seen_ids: set[str] = set()
    pass_count = 0
    reviewer_names: set[str] = set()
    check_pass_counts = Counter()
    checks = (
        "schema_complete",
        "label_matches_input",
        "clarification_behavior_correct",
        "expansions_are_useful",
    )
    for record in review_records:
        record_id = record.get("id")
        if not isinstance(record_id, str) or record_id not in expected_by_id:
            raise ValueError(f"Spot-check review contains unexpected ID {record_id!r}.")
        if record_id in seen_ids:
            raise ValueError(f"Spot-check review contains duplicate ID {record_id!r}.")
        seen_ids.add(record_id)
        expected = expected_by_id[record_id]
        for field in (
            "domain_id",
            "raw_input",
            "is_ambiguous",
            "missing_high_impact_slots",
            "clarifying_question",
            "expansion_unclarified",
            "expansion_clarified",
        ):
            if record.get(field) != expected.get(field):
                raise ValueError(f"Spot-check review changed {field} for {record_id!r}.")

        review = record.get("human_review")
        if not isinstance(review, dict) or review.get("review_status") != "verified":
            raise ValueError(f"Spot-check record {record_id!r} is not marked verified.")
        if any(not isinstance(review.get(field), bool) for field in checks):
            raise ValueError(f"Spot-check record {record_id!r} needs boolean review checks.")
        reviewer = review.get("reviewer")
        if not isinstance(reviewer, str) or not reviewer.strip():
            raise ValueError(f"Spot-check record {record_id!r} needs a reviewer.")
        notes = review.get("notes")
        if not isinstance(notes, str):
            raise ValueError(f"Spot-check notes for {record_id!r} must be a string.")
        reviewer_names.add(reviewer.strip())
        check_pass_counts.update(field for field in checks if review[field])
        if all(review[field] for field in checks):
            pass_count += 1

    if seen_ids != set(expected_by_id):
        missing = sorted(set(expected_by_id) - seen_ids)
        raise ValueError(f"Spot-check review is incomplete; {len(missing)} IDs are missing.")
    return {
        "status": "verified",
        "reviewed_count": len(review_records),
        "pass_count": pass_count,
        "pass_rate": pass_count / len(review_records) if review_records else 0.0,
        "check_pass_rates": {
            field: check_pass_counts[field] / len(review_records) if review_records else 0.0
            for field in checks
        },
        "reviewers": sorted(reviewer_names),
    }


def validate_human_review(
    human_records: list[dict[str, Any]],
    expected_records: list[dict[str, Any]],
    schema_pack: dict[str, Any],
) -> None:
    expected_by_id = {record["id"]: record for record in expected_records}
    seen_ids: set[str] = set()
    for record in human_records:
        record_id = record.get("id")
        if not isinstance(record_id, str) or record_id not in expected_by_id:
            raise ValueError(f"Human review contains unexpected ID {record_id!r}.")
        if record_id in seen_ids:
            raise ValueError(f"Human review contains duplicate ID {record_id!r}.")
        seen_ids.add(record_id)
        source = expected_by_id[record_id]
        if record.get("raw_input") != source["raw_input"] or record.get("domain_id") != source["domain_id"]:
            raise ValueError(f"Human review changed source content for {record_id!r}.")
        label = record.get("human_is_ambiguous")
        slots = record.get("human_missing_high_impact_slots")
        reviewer = record.get("reviewer")
        valid_slots = {
            slot["slot_id"]
            for slot in schema_pack["domains"][source["domain_id"]].get("high_impact_slots", [])
        }
        if not isinstance(label, bool):
            raise ValueError(f"Human review label for {record_id!r} must be boolean.")
        if (
            not isinstance(slots, list)
            or any(not isinstance(slot_id, str) or slot_id not in valid_slots for slot_id in slots)
            or len(slots) != len(set(slots))
        ):
            raise ValueError(f"Human review slots for {record_id!r} are invalid.")
        if label and not slots:
            raise ValueError(f"Ambiguous human review record {record_id!r} needs a missing slot.")
        if not label and slots:
            raise ValueError(f"Clear human review record {record_id!r} must have no missing slots.")
        if not isinstance(reviewer, str) or not reviewer.strip():
            raise ValueError(f"Human review record {record_id!r} needs a reviewer.")
        if record.get("review_status") != "verified":
            raise ValueError(f"Human review record {record_id!r} is not marked verified.")
    if seen_ids != set(expected_by_id):
        missing = sorted(set(expected_by_id) - seen_ids)
        raise ValueError(f"Human review is incomplete; {len(missing)} IDs are missing.")


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _label_counts(records: list[dict[str, Any]]) -> dict[str, Any]:
    domains: dict[str, dict[str, int]] = {}
    for domain_id in sorted({record["domain_id"] for record in records}):
        rows = [record for record in records if record["domain_id"] == domain_id]
        ambiguous = sum(record["is_ambiguous"] is True for record in rows)
        clear = sum(record["is_ambiguous"] is False for record in rows)
        domains[domain_id] = {
            "total": len(rows),
            "ambiguous": ambiguous,
            "clear": clear,
            "ambiguous_ratio": ambiguous / len(rows) if rows else 0.0,
        }
    return domains


def calculate_filter_stats(
    accepted_count: int,
    rejected_count: int,
    raw_record_count: int | None,
    min_pass_rate: float = 0.95,
    expected_count: int | None = None,
) -> dict[str, Any]:
    if (
        accepted_count < 0
        or rejected_count < 0
        or (raw_record_count is not None and raw_record_count < 0)
        or not 0 <= min_pass_rate <= 1
    ):
        raise ValueError("Filter counts and minimum pass rate are invalid.")
    filter_input_count = accepted_count + rejected_count
    if raw_record_count is not None and raw_record_count != filter_input_count:
        raise ValueError(
            "Teacher checkpoint count does not equal filtered accepted + rejected "
            f"records ({raw_record_count} != {filter_input_count})."
        )
    pass_rate_denominator = expected_count if expected_count is not None else filter_input_count
    if (
        not isinstance(pass_rate_denominator, int)
        or isinstance(pass_rate_denominator, bool)
        or pass_rate_denominator < filter_input_count
    ):
        raise ValueError("Expected teacher record count must be >= filter input count.")
    pass_rate = accepted_count / pass_rate_denominator if pass_rate_denominator else 0.0
    if filter_input_count and pass_rate < min_pass_rate:
        raise ValueError(
            f"Filter pass rate {pass_rate:.3%} is below the required "
            f"{min_pass_rate:.3%}."
        )
    return {
        "raw_record_count": raw_record_count,
        "filter_input_count": filter_input_count,
        "expected_record_count": pass_rate_denominator,
        "accepted_record_count": accepted_count,
        "rejected_record_count": rejected_count,
        "pass_rate": pass_rate,
        "filter_pass_rate": accepted_count / filter_input_count if filter_input_count else 0.0,
        "rejection_rate": rejected_count / filter_input_count if filter_input_count else 0.0,
        "missing_label_count": pass_rate_denominator - filter_input_count,
        "effective_failure_rate": 1 - pass_rate,
    }


def prepare_training_splits(
    teacher_records: list[dict[str, Any]],
    source_splits: dict[str, list[dict[str, Any]]],
    schema_pack: dict[str, Any],
    *,
    min_records: int = 6000,
    seed: int = 20261216,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    if min_records < 0:
        raise ValueError("min_records cannot be negative.")
    source_by_id, _ = _source_record_index(source_splits)
    validated_by_split = _validate_teacher_records(teacher_records, source_by_id, schema_pack)
    enabled_domains = [
        domain_id
        for domain_id, domain in schema_pack["domains"].items()
        if domain.get("enabled") is True
    ]
    accepted_by_split = {
        split_name: balance_domain_records(records, enabled_domains, seed + index)
        for index, (split_name, records) in enumerate(validated_by_split.items())
    }
    balanced_count = sum(len(records) for records in accepted_by_split.values())
    if balanced_count < min_records:
        raise ValueError(
            f"Need at least {min_records} domain-balanced train+dev records; "
            f"found {balanced_count}."
        )

    class_weights = compute_ambiguity_class_weights(accepted_by_split["train"])
    task_splits = {
        split_name: build_task_examples(records, split_name, class_weights, schema_pack)
        for split_name, records in accepted_by_split.items()
    }
    all_accepted = accepted_by_split["train"] + accepted_by_split["dev"]
    provenance_record = all_accepted[0] if all_accepted else None
    manifest = {
        "source_record_counts": {
            split_name: len(records) for split_name, records in source_splits.items()
        },
        "validated_teacher_record_counts": {
            split_name: len(records) for split_name, records in validated_by_split.items()
        },
        "accepted_teacher_record_counts": {
            split_name: len(records) for split_name, records in accepted_by_split.items()
        },
        "dropped_for_domain_balance": {
            split_name: len(validated_by_split[split_name]) - len(accepted_by_split[split_name])
            for split_name in accepted_by_split
        },
        "accepted_domain_counts": {
            split_name: _label_counts(records)
            for split_name, records in accepted_by_split.items()
        },
        "ambiguity_class_weights": class_weights,
        "teacher_provenance": (
            {
                "provider": provenance_record["teacher_provider"],
                "model": provenance_record["teacher_model"],
                "model_family": provenance_record["teacher_model_family"],
                "model_digest": provenance_record["teacher_model_digest"],
                "quantization": provenance_record["teacher_model_quantization"],
                "license": "Apache-2.0",
                "cost_usd": 0.0,
            }
            if provenance_record
            else None
        ),
        "task_record_counts": {
            split_name: dict(Counter(example["task"] for example in examples))
            for split_name, examples in task_splits.items()
        },
        "test_leakage": {
            "id_overlap": 0,
            "high_similarity_pairs": 0,
            "similarity_threshold_percent": SIMILARITY_THRESHOLD_PERCENT,
        },
    }
    return task_splits, manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train-input", type=Path, default=DEFAULT_TRAIN_INPUT)
    parser.add_argument("--dev-input", type=Path, default=DEFAULT_DEV_INPUT)
    parser.add_argument("--test-input", type=Path, default=DEFAULT_TEST_INPUT)
    parser.add_argument("--teacher-input", type=Path, default=DEFAULT_TEACHER_INPUT)
    parser.add_argument("--raw-teacher-input", type=Path, default=DEFAULT_RAW_TEACHER_INPUT)
    parser.add_argument("--filter-rejections", type=Path, default=DEFAULT_FILTER_REJECTIONS)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--manifest-output", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--review-template-output", type=Path, default=DEFAULT_REVIEW_TEMPLATE)
    parser.add_argument("--spot-check-template-output", type=Path, default=DEFAULT_SPOT_CHECK_TEMPLATE)
    parser.add_argument("--spot-check-review", type=Path)
    parser.add_argument("--human-review", type=Path, default=DEFAULT_HUMAN_REVIEW)
    parser.add_argument("--schema", type=Path, default=ROOT / "schemas" / "schemas.v1.json")
    parser.add_argument("--min-records", type=int, default=6000)
    parser.add_argument("--min-filter-pass-rate", type=float, default=0.95)
    parser.add_argument(
        "--expected-count",
        type=int,
        help=(
            "Expected teacher-labeled record count for the pass-rate denominator "
            "(defaults to train + dev source count)."
        ),
    )
    parser.add_argument("--review-sample-size", type=int, default=DEFAULT_REVIEW_SAMPLE_SIZE)
    parser.add_argument("--seed", type=int, default=20261216)
    parser.add_argument(
        "--review-template-only",
        action="store_true",
        help="Create a blinded human-review template without requiring teacher labels.",
    )
    args = parser.parse_args()
    if args.min_records < 0:
        parser.error("--min-records cannot be negative")
    if not 0 <= args.min_filter_pass_rate <= 1:
        parser.error("--min-filter-pass-rate must be between 0 and 1")
    if args.expected_count is not None and args.expected_count < 1:
        parser.error("--expected-count must be positive")
    if not 150 <= args.review_sample_size <= 200:
        parser.error("--review-sample-size must be between 150 and 200")

    source_splits = _read_source_splits(args.train_input, args.dev_input, args.test_input)
    review_template = create_human_review_template(
        source_splits["dev"], args.review_sample_size, args.seed
    )
    write_jsonl(args.review_template_output, review_template)
    if args.review_template_only:
        print(
            json.dumps(
                {
                    "review_template_count": len(review_template),
                    "review_template": str(args.review_template_output),
                    "review_status": "pending human annotation",
                },
                indent=2,
            )
        )
        return 0

    schema_pack = load_schema_pack(args.schema)
    teacher_records = read_jsonl(args.teacher_input)
    if not teacher_records:
        parser.error(f"No valid teacher records found in {args.teacher_input}.")
    raw_checkpoint_exists = args.raw_teacher_input.is_file()
    raw_teacher_records = (
        read_jsonl(args.raw_teacher_input) if raw_checkpoint_exists else []
    )
    rejected_records = (
        read_jsonl(args.filter_rejections) if args.filter_rejections.is_file() else []
    )
    filtering_stats = calculate_filter_stats(
        len(teacher_records),
        len(rejected_records),
        len(raw_teacher_records) if raw_checkpoint_exists else None,
        args.min_filter_pass_rate,
        expected_count=(
            args.expected_count
            if args.expected_count is not None
            else len(source_splits["train"]) + len(source_splits["dev"])
        ),
    )
    spot_check_template = create_spot_check_template(teacher_records, args.seed)
    write_jsonl(args.spot_check_template_output, spot_check_template)
    task_splits, manifest = prepare_training_splits(
        teacher_records,
        source_splits,
        schema_pack,
        min_records=args.min_records,
        seed=args.seed,
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    file_hashes: dict[str, str] = {}
    for split_name, examples in task_splits.items():
        output_path = args.output_dir / f"{split_name}_tasks.jsonl"
        write_jsonl(output_path, examples)
        file_hashes[output_path.name] = _file_sha256(output_path)
    manifest["source_split_sha256"] = {
        split_name: _file_sha256(path)
        for split_name, path in (
            ("train", args.train_input),
            ("dev", args.dev_input),
            ("test_frozen", args.test_input),
        )
    }
    manifest["task_file_sha256"] = file_hashes
    manifest["teacher_input_sha256"] = _file_sha256(args.teacher_input)
    manifest["filtering"] = {
        **filtering_stats,
        "raw_checkpoint_sha256": (
            _file_sha256(args.raw_teacher_input)
            if args.raw_teacher_input.is_file()
            else None
        ),
        "rejection_file_sha256": (
            _file_sha256(args.filter_rejections)
            if args.filter_rejections.is_file()
            else None
        ),
    }
    if args.spot_check_review is not None:
        spot_check_review = read_jsonl(args.spot_check_review)
        manifest["spot_check"] = validate_spot_check_review(
            spot_check_review, spot_check_template
        )
        manifest["spot_check"]["sha256"] = _file_sha256(args.spot_check_review)
    else:
        manifest["spot_check"] = {
            "sample_count": len(spot_check_template),
            "sampling_fraction": 0.05,
            "seed": args.seed,
            "status": "pending human review",
            "template_path": str(args.spot_check_template_output),
        }
    if args.human_review.is_file():
        human_records = read_jsonl(args.human_review)
        validate_human_review(human_records, review_template, schema_pack)
        manifest["human_review"] = {
            "status": "verified",
            "count": len(human_records),
            "sha256": _file_sha256(args.human_review),
        }
    else:
        manifest["human_review"] = {
            "status": "pending",
            "template_count": len(review_template),
            "template_path": str(args.review_template_output),
        }
    args.manifest_output.parent.mkdir(parents=True, exist_ok=True)
    args.manifest_output.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
