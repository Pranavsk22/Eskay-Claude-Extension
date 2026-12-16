#!/usr/bin/env python3
"""Create deterministic stratified, leakage-checked corpus splits."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

try:
    from ml.scripts.collect_corpus import (
        DEFAULT_OUTPUT,
        MAX_INPUT_CHARS,
        ROOT,
        load_enabled_domains,
        normalize_prompt,
        prompt_ngrams,
        read_jsonl,
        write_jsonl,
    )
except ModuleNotFoundError:
    from collect_corpus import (  # type: ignore[no-redef]
        DEFAULT_OUTPUT,
        MAX_INPUT_CHARS,
        ROOT,
        load_enabled_domains,
        normalize_prompt,
        prompt_ngrams,
        read_jsonl,
        write_jsonl,
    )

DEFAULT_DATA_DIR = ROOT / "ml" / "data"
NEAR_DUPLICATE_THRESHOLD = 80


def _split_counts(total: int, test_size: int, dev_fraction: float) -> tuple[int, int, int]:
    if total < test_size + 2:
        raise ValueError(f"Need at least {test_size + 2} examples in domain; got {total}")
    dev_size = max(1, round(total * dev_fraction))
    if total - test_size - dev_size < 1:
        raise ValueError("Split fractions leave no training examples")
    return total - test_size - dev_size, dev_size, test_size


def _select_balanced(records: list[dict[str, Any]], test_count: int, dev_count: int, seed: int) -> dict[str, list[dict[str, Any]]]:
    rng = random.Random(seed)
    by_label: dict[bool, list[dict[str, Any]]] = defaultdict(list)
    for row in records:
        by_label[bool(row.get("is_ambiguous", False))].append(row)
    for rows in by_label.values():
        rng.shuffle(rows)

    test: list[dict[str, Any]] = []
    dev: list[dict[str, Any]] = []
    train: list[dict[str, Any]] = []
    for label, rows in sorted(by_label.items()):
        test_quota = test_count // 2
        dev_quota = dev_count // 2
        if label:
            test_quota += test_count % 2
            dev_quota += dev_count % 2
        if len(rows) < test_quota + dev_quota + 1:
            raise ValueError(f"Not enough examples for ambiguity class {label}")
        test.extend(rows[:test_quota])
        dev.extend(rows[test_quota : test_quota + dev_quota])
        train.extend(rows[test_quota + dev_quota :])
    rng.shuffle(test)
    rng.shuffle(dev)
    rng.shuffle(train)
    if len(test) != test_count or len(dev) != dev_count:
        raise ValueError("Ambiguity-stratified split did not meet requested sizes")
    return {"train": train, "dev": dev, "test_frozen": test}


def find_split_leaks(
    splits: dict[str, list[dict[str, Any]]],
    threshold: int = NEAR_DUPLICATE_THRESHOLD,
) -> list[dict[str, Any]]:
    """Return exact or >=threshold text-similarity pairs spanning any split."""
    split_names = list(splits)
    leaks: list[dict[str, Any]] = []
    normalized: dict[str, dict[str, tuple[str, set[str]]]] = {
        name: {
            row["id"]: (normalize_prompt(row["raw_input"]), prompt_ngrams(row["raw_input"]))
            for row in rows
        }
        for name, rows in splits.items()
    }
    for left_index, left_name in enumerate(split_names):
        for right_name in split_names[left_index + 1 :]:
            right_index: dict[str, set[str]] = defaultdict(set)
            for record_id, (_, grams) in normalized[right_name].items():
                for gram in grams:
                    right_index[gram].add(record_id)
            for left_id, (left_text, left_grams) in normalized[left_name].items():
                candidates: set[str] = set()
                for gram in left_grams:
                    candidates.update(right_index.get(gram, ()))
                for right_id in candidates:
                    right_text, right_grams = normalized[right_name][right_id]
                    if left_text == right_text:
                        similarity = 100.0
                    else:
                        union = left_grams | right_grams
                        similarity = 100 * len(left_grams & right_grams) / len(union) if union else 0
                    if similarity >= threshold:
                        leaks.append({"left_id": left_id, "right_id": right_id, "similarity": similarity, "splits": [left_name, right_name]})
    return leaks


def split_records(
    records: Iterable[dict[str, Any]],
    seed: int = 20261216,
    test_count_per_domain: int = 60,
    dev_fraction: float = 0.09,
    max_chars: int = MAX_INPUT_CHARS,
    similarity_threshold: int = NEAR_DUPLICATE_THRESHOLD,
    expected_domains: set[str] | None = None,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    if test_count_per_domain < 1:
        raise ValueError("test_count_per_domain must be positive")
    if not 0 < dev_fraction < 1:
        raise ValueError("dev_fraction must be between 0 and 1")
    rows = list(records)
    domains: dict[str, list[dict[str, Any]]] = defaultdict(list)
    seen_ids: set[str] = set()
    for row in rows:
        prompt = row.get("raw_input")
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > max_chars:
            raise ValueError(f"Invalid prompt length/content for record {row.get('id')!r}")
        if not row.get("source_id") or not row.get("license"):
            raise ValueError(f"Missing provenance metadata for record {row.get('id')!r}")
        if not isinstance(row.get("is_ambiguous"), bool):
            raise ValueError(f"Missing boolean ambiguity label for record {row.get('id')!r}")
        if row.get("id") in seen_ids:
            raise ValueError(f"Duplicate record id {row.get('id')!r}")
        seen_ids.add(row["id"])
        domains[row["domain_id"]].append(row)

    if expected_domains is not None:
        missing_domains = expected_domains - domains.keys()
        unexpected_domains = domains.keys() - expected_domains
        if missing_domains or unexpected_domains:
            raise ValueError(
                f"Domain mismatch; missing={sorted(missing_domains)}, unexpected={sorted(unexpected_domains)}"
            )

    splits: dict[str, list[dict[str, Any]]] = {"train": [], "dev": [], "test_frozen": []}
    domain_stats = {}
    for offset, (domain_id, domain_rows) in enumerate(sorted(domains.items())):
        train_count, dev_count, test_count = _split_counts(
            len(domain_rows), test_count_per_domain, dev_fraction
        )
        selected = _select_balanced(domain_rows, test_count, dev_count, seed + offset)
        for split_name, split_rows in selected.items():
            splits[split_name].extend(split_rows)
        domain_stats[domain_id] = {
            "total": len(domain_rows),
            "train": train_count,
            "dev": dev_count,
            "test_frozen": test_count,
            "ambiguous": sum(bool(row.get("is_ambiguous")) for row in domain_rows),
            "clear": sum(not bool(row.get("is_ambiguous")) for row in domain_rows),
        }

    leaks = find_split_leaks(splits, similarity_threshold)
    if leaks:
        sample = leaks[:3]
        raise ValueError(f"Found {len(leaks)} exact/high-similarity cross-split leaks: {sample}")

    digest_map = {
        split_name: hashlib.sha256(
            "".join(
                json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n"
                for row in split_rows
            ).encode("utf-8")
        ).hexdigest()
        for split_name, split_rows in splits.items()
    }
    report = {
        "seed": seed,
        "similarity_metric": "Jaccard similarity over normalized word trigrams",
        "similarity_threshold_percent": similarity_threshold,
        "domain_counts": domain_stats,
        "split_counts": {name: len(split_rows) for name, split_rows in splits.items()},
        "sha256": digest_map,
        "cross_split_leaks": len(leaks),
    }
    return splits, report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--seed", type=int, default=20261216)
    parser.add_argument("--test-count-per-domain", type=int, default=60)
    parser.add_argument("--dev-fraction", type=float, default=0.09)
    parser.add_argument("--similarity-threshold", type=int, default=NEAR_DUPLICATE_THRESHOLD)
    parser.add_argument("--schema", type=Path, default=ROOT / "schemas" / "schemas.v1.json")
    args = parser.parse_args()

    if not 1 <= args.similarity_threshold <= 100:
        parser.error("--similarity-threshold must be in [1, 100]")
    rows = read_jsonl(args.input)
    splits, report = split_records(
        rows,
        args.seed,
        args.test_count_per_domain,
        args.dev_fraction,
        similarity_threshold=args.similarity_threshold,
        expected_domains=set(load_enabled_domains(args.schema)),
    )

    args.output_dir.mkdir(parents=True, exist_ok=True)
    for split_name, split_rows in splits.items():
        write_jsonl(args.output_dir / f"{split_name}.jsonl", split_rows)
    report_path = args.output_dir / "split_manifest.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
