from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from ml.scripts.collect_corpus import write_jsonl
from ml.scripts.prepare_training_splits import (
    _read_source_splits,
    balance_domain_records,
    build_task_examples,
    calculate_filter_stats,
    compute_ambiguity_class_weights,
    create_human_review_template,
    create_spot_check_template,
    prepare_training_splits,
    validate_human_review,
    validate_spot_check_review,
    validate_task_examples,
)
from schemas.validate_schema import load_schema_pack

SCHEMA_PACK = load_schema_pack()
DOMAIN_IDS = sorted(
    domain_id
    for domain_id, domain in SCHEMA_PACK["domains"].items()
    if domain.get("enabled")
)


def source_record(record_id: str, domain_id: str, split: str, ambiguous: bool) -> dict:
    raw_input = (
        f"Plan {split} item {record_id} for {domain_id.replace('_', ' ')} "
        f"using distinct objective {record_id} and feature {record_id}."
    )
    return {
        "id": record_id,
        "raw_input": raw_input,
        "domain_id": domain_id,
        "is_ambiguous": ambiguous,
        "source_id": "test-authored",
        "source_type": "original_synthetic",
        "license": "CC0-1.0",
    }


def expansion_for(domain_id: str, suffix: str) -> str:
    return "\n\n".join(
        f"## {section['header_label']}\n{suffix} details for {section['header_label']}."
        for section in SCHEMA_PACK["domains"][domain_id]["sections"]
    )


def teacher_record(source: dict, ambiguous: bool) -> dict:
    domain_id = source["domain_id"]
    slot_id = SCHEMA_PACK["domains"][domain_id]["high_impact_slots"][0]["slot_id"]
    missing_slots = [slot_id] if ambiguous else []
    return {
        "id": source["id"],
        "raw_input": source["raw_input"],
        "source_domain_id": domain_id,
        "source_id": source["source_id"],
        "license": source["license"],
        "teacher_provider": "local_openai",
        "teacher_model": "qwen3:14b",
        "teacher_model_family": "Qwen3",
        "teacher_model_digest": f"sha256:{'a' * 64}",
        "teacher_model_quantization": "Q4_K_M",
        "teacher_license": "Apache-2.0",
        "teacher_license_url": "https://ollama.com/library/qwen3:14b",
        "prompt_version": "teacher_distill_qwen3_v1.0",
        "cost_usd": 0.0,
        "domain_id": domain_id,
        "domain_confidence": 0.95,
        "missing_high_impact_slots": missing_slots,
        "is_ambiguous": ambiguous,
        "ambiguity_score": 0.8 if ambiguous else 0.2,
        "clarifying_question": (
            SCHEMA_PACK["domains"][domain_id]["high_impact_slots"][0]["fallback_question"]
            if ambiguous
            else None
        ),
        "simulated_user_clarification": "Use a specific, practical option." if ambiguous else None,
        "expansion_unclarified": expansion_for(domain_id, "Unclarified"),
        "expansion_clarified": expansion_for(domain_id, "Clarified") if ambiguous else expansion_for(domain_id, "Unclarified"),
        "slot_info_gain_estimate": {slot_id: 0.9} if ambiguous else {},
    }


def make_source_splits() -> dict[str, list[dict]]:
    train: list[dict] = []
    dev: list[dict] = []
    frozen: list[dict] = []
    for domain_id in DOMAIN_IDS:
        train.extend(
            [
                source_record(f"train-{domain_id}-ambiguous", domain_id, "training", True),
                source_record(f"train-{domain_id}-clear", domain_id, "training", False),
            ]
        )
        dev.extend(
            [
                source_record(f"dev-{domain_id}-ambiguous", domain_id, "development", True),
                source_record(f"dev-{domain_id}-clear", domain_id, "development", False),
            ]
        )
        frozen.append(source_record(f"frozen-{domain_id}", domain_id, "frozen", True))
    return {"train": train, "dev": dev, "test_frozen": frozen}


def test_training_examples_are_multitask_schema_valid_and_weighted():
    source_splits = make_source_splits()
    teacher_records = [
        teacher_record(source, source["is_ambiguous"])
        for split_name in ("train", "dev")
        for source in source_splits[split_name]
    ]

    task_splits, manifest = prepare_training_splits(
        teacher_records, source_splits, SCHEMA_PACK, min_records=20
    )

    assert manifest["test_leakage"]["id_overlap"] == 0
    assert manifest["test_leakage"]["high_similarity_pairs"] == 0
    assert manifest["accepted_teacher_record_counts"] == {"train": 10, "dev": 10}
    assert manifest["teacher_provenance"] == {
        "provider": "local_openai",
        "model": "qwen3:14b",
        "model_family": "Qwen3",
        "model_digest": f"sha256:{'a' * 64}",
        "quantization": "Q4_K_M",
        "license": "Apache-2.0",
        "cost_usd": 0.0,
    }
    for split_name, examples in task_splits.items():
        validate_task_examples(examples, SCHEMA_PACK)
        assert Counter(example["task"] for example in examples) == {
            "domain_classification": 10,
            "ambiguity_scoring": 10,
            "clarifying_question": 5,
            "schema_expansion": 15,
        }
        assert all(example["sample_weight"] == 1 for example in examples if example["task"] == "ambiguity_scoring")


def test_prepare_training_splits_rejects_underfilled_and_test_examples():
    source_splits = make_source_splits()
    test_source = source_splits["test_frozen"][0]
    with pytest.raises(ValueError, match="at least 21 domain-balanced"):
        prepare_training_splits(
            [
                teacher_record(source, source["is_ambiguous"])
                for split_name in ("train", "dev")
                for source in source_splits[split_name]
            ],
            source_splits,
            SCHEMA_PACK,
            min_records=21,
        )

    with pytest.raises(ValueError, match="leaked from test_frozen"):
        prepare_training_splits(
            [teacher_record(test_source, True)],
            source_splits,
            SCHEMA_PACK,
            min_records=0,
        )


def test_prepare_training_splits_rejects_legacy_claude_provenance():
    source_splits = make_source_splits()
    legacy_record = teacher_record(source_splits["train"][0], True)
    legacy_record.update(
        teacher_provider="anthropic",
        teacher_model="claude-haiku-5-5",
        teacher_model_family="Claude",
        teacher_license="unknown",
        cost_usd=0.01,
    )

    with pytest.raises(ValueError, match="local Qwen Apache-2.0 zero-cost provenance"):
        prepare_training_splits(
            [legacy_record], source_splits, SCHEMA_PACK, min_records=0
        )


def test_prepare_training_splits_accepts_consistent_qwen35_provenance():
    source_splits = make_source_splits()
    teacher_records = [
        teacher_record(source, source["is_ambiguous"])
        for split_name in ("train", "dev")
        for source in source_splits[split_name]
    ]
    for record in teacher_records:
        record["teacher_model"] = "qwen3.5:9b"
        record["teacher_model_family"] = "Qwen3.5"
        record["teacher_license_url"] = "https://ollama.com/library/qwen3.5:9b"

    _, manifest = prepare_training_splits(
        teacher_records, source_splits, SCHEMA_PACK, min_records=20
    )

    assert manifest["teacher_provenance"]["model"] == "qwen3.5:9b"
    assert manifest["teacher_provenance"]["model_family"] == "Qwen3.5"


def test_source_split_check_rejects_id_and_near_duplicate_leakage(tmp_path: Path):
    source_splits = make_source_splits()
    duplicated = {name: [dict(row) for row in rows] for name, rows in source_splits.items()}
    duplicated["test_frozen"][0]["id"] = duplicated["train"][0]["id"]
    with pytest.raises(ValueError, match="appears in both"):
        _read_source_splits_from_paths(tmp_path, duplicated)

    near_duplicate = {name: [dict(row) for row in rows] for name, rows in source_splits.items()}
    near_duplicate["test_frozen"][0]["raw_input"] = near_duplicate["train"][0]["raw_input"]
    with pytest.raises(ValueError, match="high-similarity cross-split leaks"):
        _read_source_splits_from_paths(tmp_path, near_duplicate)


def _read_source_splits_from_paths(
    tmp_path: Path, splits: dict[str, list[dict]]
) -> dict[str, list[dict]]:
    paths = {}
    for split_name, records in splits.items():
        path = tmp_path / f"{split_name}.jsonl"
        write_jsonl(path, records)
        paths[split_name] = path
    return _read_source_splits(paths["train"], paths["dev"], paths["test_frozen"])


def test_ambiguity_review_template_is_blinded_balanced_and_deterministic():
    dev_records = []
    for domain_id in DOMAIN_IDS:
        dev_records.extend(
            source_record(f"review-{domain_id}-{index}", domain_id, "review", index % 2 == 0)
            for index in range(35)
        )

    template = create_human_review_template(dev_records, sample_size=150, seed=19)
    repeated = create_human_review_template(dev_records, sample_size=150, seed=19)

    assert template == repeated
    assert len(template) == 150
    assert Counter(row["domain_id"] for row in template) == {domain: 30 for domain in DOMAIN_IDS}
    assert all(row["human_is_ambiguous"] is None for row in template)
    assert all(row["review_status"] == "pending" for row in template)
    assert all("is_ambiguous" not in row for row in template)


def test_human_review_requires_complete_verified_labels():
    dev_records = [
        source_record(f"review-{domain_id}-{index}", domain_id, "review", index % 2 == 0)
        for domain_id in DOMAIN_IDS
        for index in range(30)
    ]
    template = create_human_review_template(dev_records, sample_size=150, seed=5)
    verified = []
    for row in template:
        ambiguous = row["id"].endswith("-0")
        slot = SCHEMA_PACK["domains"][row["domain_id"]]["high_impact_slots"][0]["slot_id"]
        verified.append(
            {
                **row,
                "human_is_ambiguous": ambiguous,
                "human_missing_high_impact_slots": [slot] if ambiguous else [],
                "reviewer": "Sandosh",
                "review_status": "verified",
            }
        )

    validate_human_review(verified, template, SCHEMA_PACK)
    with pytest.raises(ValueError, match="must be boolean"):
        validate_human_review(template, template, SCHEMA_PACK)


def test_spot_check_template_is_exactly_five_percent_and_pending():
    records = [
        teacher_record(
            source_record(f"spot-{index}", DOMAIN_IDS[index % len(DOMAIN_IDS)], "training", index % 2 == 0),
            index % 2 == 0,
        )
        for index in range(300)
    ]

    template = create_spot_check_template(records, seed=11)

    assert len(template) == 15
    assert template == create_spot_check_template(records, seed=11)
    assert template == create_spot_check_template(list(reversed(records)), seed=11)
    assert all(row["human_review"]["review_status"] == "pending" for row in template)


def test_spot_check_review_requires_all_rows_and_reports_pass_metrics():
    records = [
        teacher_record(
            source_record(f"spot-{index}", DOMAIN_IDS[index % len(DOMAIN_IDS)], "training", index % 2 == 0),
            index % 2 == 0,
        )
        for index in range(300)
    ]
    template = create_spot_check_template(records, seed=13)
    reviewed = []
    for row in template:
        reviewed.append(
            {
                **row,
                "human_review": {
                    "schema_complete": True,
                    "label_matches_input": True,
                    "clarification_behavior_correct": True,
                    "expansions_are_useful": True,
                    "notes": "",
                    "reviewer": "Sandosh",
                    "review_status": "verified",
                },
            }
        )

    metrics = validate_spot_check_review(reviewed, template)

    assert metrics["reviewed_count"] == 15
    assert metrics["pass_count"] == 15
    assert metrics["pass_rate"] == 1
    assert all(rate == 1 for rate in metrics["check_pass_rates"].values())
    with pytest.raises(ValueError, match="review is incomplete"):
        validate_spot_check_review(reviewed[:-1], template)


def test_class_weights_address_severe_ambiguity_skew():
    records = [
        {"domain_id": "creative_concept", "is_ambiguous": index < 19}
        for index in range(20)
    ]

    weights = compute_ambiguity_class_weights(records)

    assert weights["creative_concept"]["true"] == 20 / 38
    assert weights["creative_concept"]["false"] == 10
    assert weights["creative_concept"]["false"] > weights["creative_concept"]["true"]


def test_domain_balancing_drops_only_excess_majority_examples():
    records = [
        {"id": f"creative-{index}", "domain_id": "creative_concept"}
        for index in range(3)
    ] + [
        {"id": f"software-{index}", "domain_id": "software_requirements"}
        for index in range(2)
    ]

    balanced = balance_domain_records(
        records, ["creative_concept", "software_requirements"], seed=7
    )

    assert len(balanced) == 4
    assert Counter(record["domain_id"] for record in balanced) == {
        "creative_concept": 2,
        "software_requirements": 2,
    }


def test_filter_metrics_enforce_rejection_rate_and_checkpoint_consistency():
    stats = calculate_filter_stats(950, 50, 1000)

    assert stats["pass_rate"] == 0.95
    assert stats["rejection_rate"] == 0.05
    with pytest.raises(ValueError, match="below the required"):
        calculate_filter_stats(94, 6, 100)
    with pytest.raises(ValueError, match="checkpoint count"):
        calculate_filter_stats(90, 5, 100)


def test_filter_metrics_support_explicit_expected_count_subset():
    stats = calculate_filter_stats(6000, 0, 6000, expected_count=6000)

    assert stats["expected_record_count"] == 6000
    assert stats["pass_rate"] == 1.0
    assert stats["missing_label_count"] == 0
    with pytest.raises(ValueError, match="below the required"):
        calculate_filter_stats(6000, 0, 6000, expected_count=8150)
