from __future__ import annotations

from collections import Counter

from ml.scripts.collect_corpus import (
    balance_domain_counts,
    clean_records,
    generate_synthetic_records,
    load_enabled_domains,
    normalize_prompt,
    scrub_pii,
)
from ml.scripts.split_dataset import find_split_leaks, split_records


ENABLED_DOMAINS = {"creative_concept", "software_requirements"}


def record(record_id: str, prompt: str, domain: str = "creative_concept", ambiguous: bool = True):
    return {
        "id": record_id,
        "raw_input": prompt,
        "domain_id": domain,
        "is_ambiguous": ambiguous,
        "source_id": "test-authored",
        "source_type": "original_synthetic",
        "license": "CC0-1.0",
    }


def test_scrubs_email_phone_api_key_and_mention():
    text = "Contact name@example.org or +1 (415) 555-0132; @sample_user has key sk-1234567890abcdefghijklmnop."
    cleaned = scrub_pii(text)
    assert "name@example.org" not in cleaned
    assert "415" not in cleaned
    assert "@sample_user" not in cleaned
    assert "sk-1234567890abcdefghijklmnop" not in cleaned
    assert "[REDACTED_EMAIL]" in cleaned
    assert "[REDACTED_PHONE]" in cleaned
    assert "[REDACTED_USERNAME]" in cleaned
    assert "[REDACTED_SECRET]" in cleaned


def test_cleaning_filters_exact_and_near_duplicates_and_oversize():
    rows = [
        record("one", "Create a calm neighborhood garden planner for first-time growers with weekly planting tips and an easy seasonal maintenance guide."),
        record("two", "Create a calm neighborhood garden planner for first-time growers with weekly planting tips and an easy seasonal maintenance guide."),
        record("three", "Create a calm neighborhood garden planner for first-time growers with weekly planting tips and an easy seasonal maintenance guide"),
        record("four", "x" * 1001),
    ]
    cleaned, stats = clean_records(rows, ENABLED_DOMAINS)
    assert [row["id"] for row in cleaned] == ["one"]
    assert stats["rejected_exact_duplicate"] == 1
    assert stats["rejected_near_duplicate"] == 1
    assert stats["rejected_too_long"] == 1


def test_split_has_balanced_domains_disjoint_text_and_provenance():
    rows = []
    for domain in sorted(ENABLED_DOMAINS):
        for index in range(120):
            rows.append(
                record(
                    f"{domain}-{index}",
                    f"Plan distinct {domain.replace('_', ' ')} task number {index} with unique requirement code {index * 17}.",
                    domain,
                    ambiguous=index % 2 == 0,
                )
            )
    splits, report = split_records(rows, seed=7, test_count_per_domain=10, dev_fraction=0.1)
    assert len(splits["test_frozen"]) == 20
    assert report["cross_split_leaks"] == 0
    assert all(row["source_id"] and row["license"] for split in splits.values() for row in split)
    assert all(report["domain_counts"][domain]["test_frozen"] == 10 for domain in ENABLED_DOMAINS)
    assert find_split_leaks(splits) == []
    assert normalize_prompt("  A  TEST ") == "a test"


def test_split_rejects_a_near_duplicate_leaking_across_splits():
    original = "Please outline a practical neighborhood garden project with beginner-friendly steps and a short maintenance guide."
    splits = {
        "train": [record("train-copy", original)],
        "dev": [record("dev-copy", original + " Keep it concise.")],
        "test_frozen": [record("test-independent", "Explain how to organize a local music event for new volunteers.")],
    }
    splits["dev"][0]["raw_input"] = original + " please"
    leaks = find_split_leaks(splits)
    assert len(leaks) == 1
    assert leaks[0]["similarity"] >= 80


def test_domain_balancing_enforces_quota_and_preserves_label_balance():
    rows = []
    for index in range(100):
        rows.append(record(f"creative-{index}", f"Creative prompt detail {index}", ambiguous=index % 2 == 0))
    for index in range(80):
        rows.append(record(f"software-{index}", f"Software prompt detail {index}", "software_requirements", index % 2 == 0))
    balanced, counts = balance_domain_counts(rows, ENABLED_DOMAINS, minimum_per_domain=70, seed=5)
    assert counts == {"creative_concept": 80, "software_requirements": 80}
    for domain in ENABLED_DOMAINS:
        labels = [row["is_ambiguous"] for row in balanced if row["domain_id"] == domain]
        assert sum(labels) == 40


def test_domain_balancing_uses_the_smaller_class_as_the_quota():
    rows = [
        record(f"creative-{index}", f"Creative prompt detail {index}", ambiguous=index < 20)
        for index in range(100)
    ]
    rows.extend(
        record(
            f"software-{index}",
            f"Software prompt detail {index}",
            "software_requirements",
            ambiguous=index % 2 == 0,
        )
        for index in range(100)
    )

    balanced, counts = balance_domain_counts(rows, ENABLED_DOMAINS, minimum_per_domain=40, seed=9)

    assert counts == {"creative_concept": 40, "software_requirements": 40}
    for domain in ENABLED_DOMAINS:
        labels = [row["is_ambiguous"] for row in balanced if row["domain_id"] == domain]
        assert labels.count(True) == labels.count(False) == 20


def test_synthetic_corpus_is_deterministic_and_balanced_across_enabled_domains():
    domains = set(load_enabled_domains())
    generated = generate_synthetic_records(domains, per_domain=40, seed=13)
    repeated = generate_synthetic_records(domains, per_domain=40, seed=13)
    cleaned, _ = clean_records(generated, domains)
    balanced, _ = balance_domain_counts(cleaned, domains, minimum_per_domain=30, seed=13)

    assert [row["id"] for row in generated] == [row["id"] for row in repeated]
    counts = Counter((row["domain_id"], row["is_ambiguous"]) for row in balanced)
    assert set(counts) == {(domain, label) for domain in domains for label in (False, True)}
    assert len({counts[(domain, label)] for domain in domains for label in (False, True)}) == 1
    assert all(row["source_id"] and row["license"] for row in cleaned)


def test_cleaning_replaces_broken_unicode_and_scrubs_pii_before_output():
    row = record(
        "unicode-pii",
        "Draft a useful community guide for new volunteers. Contact name@example.org \ud800",
    )
    cleaned, _ = clean_records([row], ENABLED_DOMAINS)

    assert len(cleaned) == 1
    assert "\ud800" not in cleaned[0]["raw_input"]
    assert "name@example.org" not in cleaned[0]["raw_input"]
    assert "[REDACTED_EMAIL]" in cleaned[0]["raw_input"]
    cleaned[0]["raw_input"].encode("utf-8")
