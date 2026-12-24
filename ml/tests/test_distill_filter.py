from __future__ import annotations

import asyncio
import json
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import anthropic
import httpx
import pytest

from ml.scripts.collect_corpus import write_jsonl
from ml.scripts.distill_teacher import (
    LocalOpenAIClient,
    actual_cost_usd,
    estimate_request_cost_usd,
    load_distillation_records,
    parse_teacher_json,
    run_batch_distillation,
    run_distillation,
    run_local_openai_distillation,
    select_balanced_records,
)
from ml.scripts.filter_distilled import (
    calculate_filter_pass_rates,
    filter_records,
    validate_distilled_record,
)
from schemas.validate_schema import load_schema_pack

SCHEMA_PACK = load_schema_pack()


def expansion_for(domain_id: str, suffix: str) -> str:
    domain = SCHEMA_PACK["domains"][domain_id]
    return "\n\n".join(
        f"## {section['header_label']}\n{suffix} details for {section['header_label']}."
        for section in domain["sections"]
    )


def teacher_payload(domain_id: str = "creative_concept", ambiguous: bool = True) -> dict:
    missing_slots = ["target_platform_engine"] if ambiguous else []
    unclarified = expansion_for(domain_id, "Initial")
    clarified = expansion_for(domain_id, "Clarified for PC with Unreal Engine 5") if ambiguous else unclarified
    return {
        "domain_id": domain_id,
        "domain_confidence": 0.94,
        "missing_high_impact_slots": missing_slots,
        "is_ambiguous": ambiguous,
        "ambiguity_score": 0.2 if ambiguous else 0.94,
        "clarifying_question": "Which engine should this target?" if ambiguous else None,
        "simulated_user_clarification": "PC using Unreal Engine 5." if ambiguous else None,
        "expansion_unclarified": unclarified,
        "expansion_clarified": clarified,
        "slot_info_gain_estimate": {"target_platform_engine": 0.9} if ambiguous else {},
    }


def input_record(record_id: str, domain_id: str, ambiguous: bool) -> dict:
    return {
        "id": record_id,
        "raw_input": "A rough creative concept that needs a useful expansion.",
        "domain_id": domain_id,
        "is_ambiguous": ambiguous,
        "source_id": "test-authored",
        "license": "CC0-1.0",
    }


def response(
    payload: dict | str,
    input_tokens: int = 100,
    output_tokens: int = 200,
    cache_creation_input_tokens: int = 0,
    cache_read_input_tokens: int = 0,
):
    text = payload if isinstance(payload, str) else json.dumps(payload)
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=text)],
        usage=SimpleNamespace(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cache_creation_input_tokens=cache_creation_input_tokens,
            cache_read_input_tokens=cache_read_input_tokens,
        ),
    )


class FakeMessages:
    def __init__(self, replies: list[object]):
        self.replies = list(replies)
        self.calls = 0
        self.request_kwargs: list[dict] = []

    async def create(self, **kwargs):
        self.calls += 1
        self.request_kwargs.append(kwargs)
        reply = self.replies.pop(0)
        if isinstance(reply, BaseException):
            raise reply
        return reply


class FakeClient:
    def __init__(self, replies: list[object]):
        self.messages = FakeMessages(replies)


def run(
    records: list[dict],
    client: FakeClient,
    output: Path,
    quarantine: Path,
    ledger: Path,
    *,
    limit: int | None = None,
    format_retries: int = 1,
    input_price: float = 2,
    output_price: float = 10,
) -> dict:
    return asyncio.run(
        run_distillation(
            records,
            client,
            schema_pack=SCHEMA_PACK,
            system_prompt="Return a schema-conforming JSON label.",
            output_path=output,
            quarantine_path=quarantine,
            usage_ledger_path=ledger,
            model="test-model",
            max_output_tokens=100,
            max_cost_usd=1,
            input_price_per_million=input_price,
            output_price_per_million=output_price,
            limit=limit,
            max_format_retries=format_retries,
            retry_base_delay=0,
        )
    )


def test_filter_accepts_valid_record_and_rejects_bad_schema_and_bundled_question():
    valid = {
        **teacher_payload(),
        "id": "valid",
        "raw_input": "A game concept",
    }
    malformed_schema = {**valid, "id": "missing-header"}
    malformed_schema["expansion_unclarified"] = "\n\n".join(
        block
        for block in malformed_schema["expansion_unclarified"].split("\n\n")
        if not block.startswith("## Summary")
    )
    bundled = {
        **valid,
        "id": "bundled-question",
        "missing_high_impact_slots": ["target_platform_engine", "tone_visual_style"],
        "slot_info_gain_estimate": {"target_platform_engine": 0.9, "tone_visual_style": 0.8},
        "clarifying_question": "What platform and what visual style should this use?",
    }
    conjunctive_bundled = {
        **valid,
        "id": "conjunctive-bundled-question",
        "missing_high_impact_slots": ["target_platform_engine", "tone_visual_style"],
        "slot_info_gain_estimate": {"target_platform_engine": 0.9, "tone_visual_style": 0.8},
        "clarifying_question": "What platform and visual style should this use?",
    }
    composite_slot_question = {
        **valid,
        "id": "composite-slot-question",
        "clarifying_question": "Which platform and engine should this target?",
    }
    accepted, rejected = filter_records(
        [valid, malformed_schema, bundled, conjunctive_bundled, composite_slot_question],
        SCHEMA_PACK,
    )

    assert [row["id"] for row in accepted] == ["valid", "composite-slot-question"]
    assert len(rejected) == 3
    assert any("Missing required section" in error for error in rejected[0]["errors"])
    assert any("bundles multiple questions" in error for error in rejected[1]["errors"])


def test_filter_pass_rate_counts_missing_quarantined_labels_against_expected_pilot_size():
    rates = calculate_filter_pass_rates(280, 280, expected_count=300)

    assert rates["filter_pass_rate"] == 1.0
    assert rates["pass_rate"] == pytest.approx(280 / 300)
    with pytest.raises(ValueError, match=">= filter input count"):
        calculate_filter_pass_rates(10, 10, expected_count=9)


def test_distillation_inputs_combine_train_and_dev_and_exclude_frozen_ids(tmp_path: Path):
    train_path = tmp_path / "train.jsonl"
    dev_path = tmp_path / "dev.jsonl"
    frozen_path = tmp_path / "test_frozen.jsonl"
    train_record = {
        **input_record("train-1", "creative_concept", True),
        "raw_input": "Create a garden planner for new growers with weekly planting tips.",
    }
    dev_record = {
        **input_record("dev-1", "creative_concept", False),
        "raw_input": "Outline a secure room booking service for a small clinic team.",
    }
    frozen_record = {
        **input_record("frozen-1", "creative_concept", True),
        "raw_input": "Plan a local music festival schedule for volunteer coordinators.",
    }
    write_jsonl(train_path, [train_record])
    write_jsonl(dev_path, [dev_record])
    write_jsonl(frozen_path, [frozen_record])

    records = load_distillation_records(train_path, dev_path, frozen_path)

    assert [row["id"] for row in records] == ["train-1", "dev-1"]


def test_distillation_inputs_reject_frozen_path_duplicate_and_test_leak(tmp_path: Path):
    train_path = tmp_path / "train.jsonl"
    dev_path = tmp_path / "dev.jsonl"
    frozen_path = tmp_path / "test_frozen.jsonl"
    write_jsonl(train_path, [input_record("train-1", "creative_concept", True)])
    write_jsonl(dev_path, [input_record("train-1", "creative_concept", False)])
    write_jsonl(frozen_path, [input_record("frozen-1", "creative_concept", True)])

    with pytest.raises(ValueError, match="Duplicate input record ID"):
        load_distillation_records(train_path, dev_path, frozen_path)

    write_jsonl(dev_path, [input_record("frozen-1", "creative_concept", False)])
    with pytest.raises(ValueError, match="overlap test_frozen IDs"):
        load_distillation_records(train_path, dev_path, frozen_path)

    with pytest.raises(ValueError, match="Refusing to distill test_frozen"):
        load_distillation_records(frozen_path, None, frozen_path)


def test_distillation_inputs_reject_high_similarity_frozen_prompt(tmp_path: Path):
    train_path = tmp_path / "train.jsonl"
    frozen_path = tmp_path / "test_frozen.jsonl"
    original = (
        "Plan a practical neighborhood garden project with beginner-friendly steps "
        "and a short seasonal maintenance guide."
    )
    train_record = {
        **input_record("train-1", "creative_concept", True),
        "raw_input": original,
    }
    frozen_record = {
        **input_record("frozen-1", "creative_concept", True),
        "raw_input": original + " Keep it concise.",
    }
    write_jsonl(train_path, [train_record])
    write_jsonl(frozen_path, [frozen_record])

    with pytest.raises(ValueError, match="high-similarity text matching test_frozen"):
        load_distillation_records(train_path, None, frozen_path)


def test_parser_accepts_fenced_json_and_rejects_non_object():
    payload = teacher_payload(ambiguous=False)
    fenced = f"```json\n{json.dumps(payload)}\n```"

    assert parse_teacher_json(fenced) == payload
    try:
        parse_teacher_json("[]")
    except ValueError as error:
        assert "one JSON object" in str(error)
    else:
        raise AssertionError("Expected non-object JSON to be rejected.")


def test_balanced_pilot_selection_spans_domain_and_ambiguity_strata():
    records = [
        input_record(f"{domain}-{ambiguous}-{index}", domain, ambiguous)
        for domain in ("creative_concept", "marketing_content")
        for ambiguous in (False, True)
        for index in range(10)
    ]

    selected = select_balanced_records(records, limit=8, seed=7)
    counts = Counter((row["domain_id"], row["is_ambiguous"]) for row in selected)

    assert len(selected) == 8
    assert set(counts.values()) == {2}
    assert selected == select_balanced_records(records, limit=8, seed=7)


def test_checkpoint_resume_skips_completed_ids_without_duplicate_records(tmp_path: Path):
    records = [
        input_record("creative-clear", "creative_concept", False),
        input_record("marketing-clear", "marketing_content", False),
    ]
    output = tmp_path / "checkpoint.jsonl"
    quarantine = tmp_path / "quarantine.jsonl"
    ledger = tmp_path / "usage.jsonl"
    first_client = FakeClient([response(teacher_payload("creative_concept", False))])
    first_summary = run(records, first_client, output, quarantine, ledger, limit=1)
    second_client = FakeClient([response(teacher_payload("marketing_content", False))])
    second_summary = run(records, second_client, output, quarantine, ledger)

    checkpoint = [json.loads(line) for line in output.read_text().splitlines()]
    assert first_summary["processed_count"] == 1
    assert second_summary["processed_count"] == 1
    assert second_summary["skipped_completed_count"] == 1
    assert len({row["id"] for row in checkpoint}) == 2
    assert first_client.messages.calls == second_client.messages.calls == 1


def test_rate_limit_retry_and_usage_cost_tracking(tmp_path: Path):
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    rate_limit = anthropic.RateLimitError(
        message="rate limited",
        response=httpx.Response(429, request=request, headers={"retry-after": "0"}),
        body={"error": "rate limited"},
    )
    client = FakeClient([rate_limit, response(teacher_payload(ambiguous=False), 100, 50)])
    output = tmp_path / "checkpoint.jsonl"
    ledger = tmp_path / "usage.jsonl"
    summary = run(
        [input_record("clear", "creative_concept", False)],
        client,
        output,
        tmp_path / "quarantine.jsonl",
        ledger,
    )
    checkpoint = json.loads(output.read_text().strip())
    ledger_rows = [json.loads(line) for line in ledger.read_text().splitlines()]

    assert client.messages.calls == 2
    assert summary["actual_cost_usd"] == actual_cost_usd(100, 50, 2, 10)
    assert checkpoint["cost_usd"] == actual_cost_usd(100, 50, 2, 10)
    assert len(ledger_rows) == 1
    assert ledger_rows[0]["input_tokens"] == 100
    assert ledger_rows[0]["output_tokens"] == 50
    request_kwargs = client.messages.request_kwargs[0]
    assert request_kwargs["thinking"] == {"type": "disabled"}
    assert request_kwargs["output_config"] == {"effort": "low"}
    assert request_kwargs["system"][0]["cache_control"] == {"type": "ephemeral"}


def test_invalid_json_is_quarantined_then_repaired_with_checkpointed_cost(tmp_path: Path):
    client = FakeClient(
        [
            response("not JSON", 10, 5),
            response(teacher_payload(ambiguous=False), 20, 30),
        ]
    )
    output = tmp_path / "checkpoint.jsonl"
    quarantine = tmp_path / "quarantine.jsonl"
    ledger = tmp_path / "usage.jsonl"
    summary = run(
        [input_record("repaired", "creative_concept", False)],
        client,
        output,
        quarantine,
        ledger,
    )
    checkpoint = json.loads(output.read_text().strip())
    quarantine_rows = [json.loads(line) for line in quarantine.read_text().splitlines()]

    assert summary["processed_count"] == 1
    assert checkpoint["usage"] == {
        "input_tokens": 30,
        "output_tokens": 35,
        "cache_creation_input_tokens": 0,
        "cache_read_input_tokens": 0,
    }
    assert checkpoint["cost_usd"] == actual_cost_usd(30, 35, 2, 10)
    assert len(quarantine_rows) == 1
    assert quarantine_rows[0]["reason"] == "invalid_teacher_response"


def test_response_without_text_block_is_quarantined_and_retried(tmp_path: Path):
    no_text = response("ignored")
    no_text.content = [SimpleNamespace(type="thinking")]
    client = FakeClient([no_text, response(teacher_payload(ambiguous=False))])
    output = tmp_path / "checkpoint.jsonl"
    quarantine = tmp_path / "quarantine.jsonl"
    summary = run(
        [input_record("no-text", "creative_concept", False)],
        client,
        output,
        quarantine,
        tmp_path / "usage.jsonl",
    )
    quarantine_rows = [json.loads(line) for line in quarantine.read_text().splitlines()]

    assert summary["processed_count"] == 1
    assert client.messages.calls == 2
    assert "no text block" in quarantine_rows[0]["errors"][0]


def test_resume_includes_costs_from_quarantined_attempts(tmp_path: Path):
    record = input_record("interrupted", "creative_concept", False)
    output = tmp_path / "checkpoint.jsonl"
    quarantine = tmp_path / "quarantine.jsonl"
    ledger = tmp_path / "usage.jsonl"
    first_summary = run(
        [record],
        FakeClient([response("truncated", 10, 5)]),
        output,
        quarantine,
        ledger,
        format_retries=0,
    )
    second_summary = run(
        [record],
        FakeClient([response(teacher_payload(ambiguous=False), 20, 30)]),
        output,
        quarantine,
        ledger,
    )
    checkpoint = json.loads(output.read_text().strip())
    ledger_rows = [json.loads(line) for line in ledger.read_text().splitlines()]
    total_cost = sum(row["cost_usd"] for row in ledger_rows)

    assert first_summary["quarantined_count"] == 1
    assert second_summary["processed_count"] == 1
    assert checkpoint["usage"] == {
        "input_tokens": 30,
        "output_tokens": 35,
        "cache_creation_input_tokens": 0,
        "cache_read_input_tokens": 0,
    }
    assert checkpoint["cost_usd"] == total_cost
    assert second_summary["actual_cost_usd"] == round(total_cost, 6)


def test_cost_calculation_uses_api_token_counts():
    assert actual_cost_usd(123, 456, 2, 10) == 0.004806
    assert actual_cost_usd(100, 50, 2, 10, 200, 300) == 0.00126
    valid = {**teacher_payload(ambiguous=False), "id": "clear", "raw_input": "A clear prompt"}
    assert validate_distilled_record(valid, SCHEMA_PACK) == []


class FakeLocalOpenAIClient:
    def __init__(self, replies: list[dict]):
        self.replies = list(replies)
        self.requests: list[dict] = []

    async def create(self, **kwargs):
        self.requests.append(kwargs)
        return self.replies.pop(0)


def local_response(payload: dict | str) -> dict:
    content = payload if isinstance(payload, str) else json.dumps(payload)
    return {
        "choices": [{"message": {"content": content}}],
        "usage": {"prompt_tokens": 123, "completion_tokens": 234},
    }


def test_local_openai_distillation_is_qwen3_only_json_no_think_and_zero_cost(tmp_path: Path):
    source = input_record("qwen-clear", "creative_concept", False)
    output = tmp_path / "distilled_qwen3.jsonl"
    quarantine = tmp_path / "qwen3_quarantine.jsonl"
    ledger = tmp_path / "qwen3_usage.jsonl"
    digest = f"sha256:{'a' * 64}"
    client = FakeLocalOpenAIClient([local_response(teacher_payload(ambiguous=False))])

    summary = asyncio.run(
        run_local_openai_distillation(
            [source],
            client,
            schema_pack=SCHEMA_PACK,
            system_prompt="Fixed Qwen3 teacher prefix.",
            output_path=output,
            quarantine_path=quarantine,
            usage_ledger_path=ledger,
            model="qwen3:14b",
            model_digest=digest,
            quantization="Q4_K_M",
            max_output_tokens=4096,
        )
    )
    checkpoint = json.loads(output.read_text().strip())
    ledger_row = json.loads(ledger.read_text().strip())

    assert summary["processed_count"] == 1
    assert summary["actual_cost_usd"] == 0.0
    assert checkpoint["teacher_provider"] == "local_openai"
    assert checkpoint["teacher_model_digest"] == digest
    assert checkpoint["teacher_model_quantization"] == "Q4_K_M"
    assert checkpoint["teacher_license"] == "Apache-2.0"
    assert checkpoint["cost_usd"] == 0.0
    assert ledger_row["cost_usd"] == 0.0
    assert ledger_row["input_tokens"] == 123
    assert client.requests[0]["system_prompt"] == "Fixed Qwen3 teacher prefix."
    assert client.requests[0]["messages"][0]["content"].endswith("/no_think")

    resumed = asyncio.run(
        run_local_openai_distillation(
            [source],
            FakeLocalOpenAIClient([]),
            schema_pack=SCHEMA_PACK,
            system_prompt="Fixed Qwen3 teacher prefix.",
            output_path=output,
            quarantine_path=quarantine,
            usage_ledger_path=ledger,
            model="qwen3:14b",
            model_digest=digest,
            quantization="Q4_K_M",
            max_output_tokens=4096,
        )
    )
    assert resumed["skipped_completed_count"] == 1


def test_local_openai_empty_content_is_retried_and_checkpointed(tmp_path: Path):
    source = input_record("qwen-empty-content", "creative_concept", False)
    empty = local_response("")
    client = FakeLocalOpenAIClient([
        empty,
        local_response(teacher_payload(ambiguous=False)),
    ])

    summary = asyncio.run(
        run_local_openai_distillation(
            [source],
            client,
            schema_pack=SCHEMA_PACK,
            system_prompt="Fixed Qwen3 teacher prefix.",
            output_path=tmp_path / "distilled_qwen3.jsonl",
            quarantine_path=tmp_path / "qwen3_quarantine.jsonl",
            usage_ledger_path=tmp_path / "qwen3_usage.jsonl",
            model="qwen3:8b",
            model_digest=f"sha256:{'a' * 64}",
            quantization="Q4_K_M",
            max_output_tokens=4096,
        )
    )

    quarantine_rows = [
        json.loads(line)
        for line in (tmp_path / "qwen3_quarantine.jsonl").read_text().splitlines()
    ]
    assert summary["processed_count"] == 1
    assert summary["quarantined_count"] == 0
    assert len(client.requests) == 2
    assert "no message content" in quarantine_rows[0]["errors"][0]
    assert client.requests[1]["messages"][-1]["content"].endswith("/no_think")


def test_local_openai_records_qwen35_family_and_separate_model_provenance(tmp_path: Path):
    source = input_record("qwen35-clear", "creative_concept", False)
    output = tmp_path / "distilled_qwen35_9b.jsonl"
    summary = asyncio.run(
        run_local_openai_distillation(
            [source],
            FakeLocalOpenAIClient(
                [local_response(teacher_payload(ambiguous=False))]
            ),
            schema_pack=SCHEMA_PACK,
            system_prompt="Fixed Qwen3.5 teacher prefix.",
            output_path=output,
            quarantine_path=tmp_path / "qwen35_9b_quarantine.jsonl",
            usage_ledger_path=tmp_path / "qwen35_9b_usage.jsonl",
            model="qwen3.5:9b",
            model_digest=f"sha256:{'b' * 64}",
            quantization="Q4_K_M",
            max_output_tokens=4096,
        )
    )
    checkpoint = json.loads(output.read_text().strip())

    assert summary["processed_count"] == 1
    assert checkpoint["teacher_model"] == "qwen3.5:9b"
    assert checkpoint["teacher_model_family"] == "Qwen3.5"
    assert checkpoint["teacher_license"] == "Apache-2.0"


def test_local_openai_canonicalizes_exact_configured_h1_section_headings(
    tmp_path: Path,
):
    payload = teacher_payload(ambiguous=False)
    payload["expansion_unclarified"] = payload["expansion_unclarified"].replace(
        "## ", "# "
    )
    payload["expansion_clarified"] = payload["expansion_clarified"].replace(
        "## ", "# "
    )
    output = tmp_path / "distilled.jsonl"

    summary = asyncio.run(
        run_local_openai_distillation(
            [input_record("qwen35-h1-headings", "creative_concept", False)],
            FakeLocalOpenAIClient([local_response(payload)]),
            schema_pack=SCHEMA_PACK,
            system_prompt="Fixed Qwen3.5 teacher prefix.",
            output_path=output,
            quarantine_path=tmp_path / "quarantine.jsonl",
            usage_ledger_path=tmp_path / "usage.jsonl",
            model="qwen3.5:4b",
            model_digest=f"sha256:{'c' * 64}",
            quantization="nvfp4",
            max_output_tokens=4096,
        )
    )
    checkpoint = json.loads(output.read_text().strip())

    assert summary["processed_count"] == 1
    assert validate_distilled_record(checkpoint, SCHEMA_PACK) == []
    assert checkpoint["expansion_unclarified"].startswith("## ")


def test_local_openai_canonicalizes_objective_heading_quirks_without_weakening_creative_plural(
    tmp_path: Path,
):
    from ml.scripts.distill_teacher import _canonicalize_configured_section_heading_levels

    marketing_payload = {
        "domain_id": "marketing_content",
        "expansion_unclarified": (
            "#\n"
            "# Objectives\n"
            "Goal.\n\n"
            "## Audience\n"
            "Readers.\n\n"
            "## Key Message\n"
            "Message.\n\n"
            "## Tone/Style\n"
            "Direct.\n\n"
            "## Channel Constraints\n"
            "Poster.\n\n"
            "## Summary\n"
            "Done.\n"
        ),
        "expansion_clarified": (
            "#\n"
            "Objective\n"
            "Goal.\n\n"
            "## Audience\n"
            "Readers.\n\n"
            "## Key Message\n"
            "Message.\n\n"
            "## Tone/Style\n"
            "Direct.\n\n"
            "## Channel Constraints\n"
            "Poster.\n\n"
            "## Summary\n"
            "Done.\n"
        ),
    }
    _canonicalize_configured_section_heading_levels(marketing_payload, SCHEMA_PACK)
    assert marketing_payload["expansion_unclarified"].startswith("## Objective\nGoal.")
    assert marketing_payload["expansion_clarified"].startswith("## Objective\nGoal.")

    # creative_concept configures `Objectives` plural and must stay plural.
    creative_payload = {
        "domain_id": "creative_concept",
        "expansion_unclarified": "## Objectives\nBuild.\n\n```\n#\nObjective\n```\n",
        "expansion_clarified": "## Objectives\nBuild.\n",
    }
    _canonicalize_configured_section_heading_levels(creative_payload, SCHEMA_PACK)
    assert creative_payload["expansion_unclarified"].startswith("## Objectives\nBuild.")
    assert "```\n#\nObjective\n```" in creative_payload["expansion_unclarified"]


def test_load_system_prompt_strips_slot_examples_when_requested():
    from ml.scripts.distill_teacher import DEFAULT_PROMPT, load_system_prompt

    full_prompt = load_system_prompt(DEFAULT_PROMPT, SCHEMA_PACK)
    assert "B2B SaaS buyers" in full_prompt
    assert "fallback_question" in full_prompt
    assert "default_assumption" in full_prompt

    local_prompt = load_system_prompt(
        DEFAULT_PROMPT, SCHEMA_PACK, strip_slot_examples=True
    )
    assert "fallback_question" not in local_prompt
    assert "default_assumption" not in local_prompt
    assert "B2B SaaS buyers" not in local_prompt
    assert "Unreal Engine 5" not in local_prompt
    assert "target_audience_persona" in local_prompt
    assert "why_high_impact" in local_prompt
    assert "Do not include generic boilerplate example lists" in local_prompt


def test_local_openai_retries_empty_response_without_consuming_format_retry(
    tmp_path: Path,
):
    valid = teacher_payload(ambiguous=False)
    invalid_title = dict(valid)
    invalid_title["expansion_unclarified"] = (
        "# Creative / Technical Concept Brief\n" + valid["expansion_unclarified"]
    )
    invalid_title["expansion_clarified"] = (
        "# Creative / Technical Concept Brief\n" + valid["expansion_clarified"]
    )
    empty_response = {
        "choices": [{"message": {"content": ""}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 0},
    }
    output = tmp_path / "distilled.jsonl"
    quarantine = tmp_path / "quarantine.jsonl"
    client = FakeLocalOpenAIClient(
        [empty_response, local_response(invalid_title), local_response(valid)]
    )

    summary = asyncio.run(
        run_local_openai_distillation(
            [input_record("empty-then-fixable", "creative_concept", False)],
            client,
            schema_pack=SCHEMA_PACK,
            system_prompt="Fixed Qwen3.5 teacher prefix.",
            output_path=output,
            quarantine_path=quarantine,
            usage_ledger_path=tmp_path / "usage.jsonl",
            model="qwen3.5:4b",
            model_digest=f"sha256:{'d' * 64}",
            quantization="nvfp4",
            max_output_tokens=4096,
        )
    )

    assert summary["processed_count"] == 1
    assert summary["quarantined_count"] == 0
    assert len(client.requests) == 3
    q_rows = [json.loads(line) for line in quarantine.read_text().splitlines() if line.strip()]
    assert [row["reason"] for row in q_rows] == [
        "invalid_local_response",
        "invalid_teacher_response",
    ]


def test_local_openai_strips_slot_check_scratchpad_before_saving(tmp_path: Path):
    payload = teacher_payload(ambiguous=False)
    payload["slot_check"] = {
        "target_platform_engine": "stated: Godot",
        "tone_visual_style": "stated: quiet and minimal",
        "experience_scope_mode": "stated: single-user release",
    }
    output = tmp_path / "distilled.jsonl"

    summary = asyncio.run(
        run_local_openai_distillation(
            [input_record("slot-check-strip", "creative_concept", False)],
            FakeLocalOpenAIClient([local_response(payload)]),
            schema_pack=SCHEMA_PACK,
            system_prompt="Fixed Qwen3.5 teacher prefix.",
            output_path=output,
            quarantine_path=tmp_path / "quarantine.jsonl",
            usage_ledger_path=tmp_path / "usage.jsonl",
            model="qwen3.5:4b",
            model_digest=f"sha256:{'e' * 64}",
            quantization="nvfp4",
            max_output_tokens=4096,
        )
    )
    saved = json.loads(output.read_text().strip())

    assert summary["processed_count"] == 1
    assert "slot_check" not in saved
    assert validate_distilled_record(saved, SCHEMA_PACK) == []


def test_local_openai_staged_derives_clear_and_ambiguous_records(tmp_path: Path):
    from ml.scripts.distill_teacher import run_local_openai_staged_distillation

    clear_sections = {
        "Objective": "Build a clear guide.",
        "Key Requirements": "Plain language.",
        "Context & Constraints": "Beginners.",
        "Output Format": "One-page guide.",
        "Summary": "Deliver the guide.",
    }
    amb_uncl_sections = {
        "Objective": "Build a mobile learning app.",
        "Key Requirements": "Offline support.",
        "Context & Constraints": "Audience unspecified.",
        "Output Format": "Structured brief.",
        "Summary": "Outline the app.",
    }
    amb_clar_sections = {
        **amb_uncl_sections,
        "Context & Constraints": "Busy commuters on mobile.",
        "Summary": "Outline the commuter app.",
    }
    client = FakeLocalOpenAIClient(
        [
            # Clear row: ONLY 2 calls (classify + expand_unclarified)
            local_response(
                {
                    "domain_id": "generic",
                    "domain_confidence": 0.9,
                    "slot_check": {
                        "audience_and_purpose": "stated: beginners",
                        "desired_output_format": "stated: one-page guide",
                    },
                    "slot_info_gain_estimate": {},
                }
            ),
            local_response({"sections": clear_sections}),
            # Ambiguous row: 3 calls (classify + blind unclarified + clarify/expand)
            local_response(
                {
                    "domain_id": "generic",
                    "domain_confidence": 0.85,
                    "slot_check": {
                        "audience_and_purpose": "missing",
                        "desired_output_format": "stated: brief",
                    },
                    "slot_info_gain_estimate": {"audience_and_purpose": 0.9},
                }
            ),
            local_response({"sections": amb_uncl_sections}),
            local_response(
                {
                    "clarifying_question": "Who is the primary audience?",
                    "simulated_user_clarification": "Busy commuters.",
                    "sections": amb_clar_sections,
                }
            ),
        ]
    )
    output = tmp_path / "staged.jsonl"
    summary = asyncio.run(
        run_local_openai_staged_distillation(
            [
                input_record("clear-1", "generic", False),
                input_record("amb-1", "generic", True),
            ],
            client,
            schema_pack=SCHEMA_PACK,
            output_path=output,
            quarantine_path=tmp_path / "quarantine.jsonl",
            usage_ledger_path=tmp_path / "usage.jsonl",
            model="qwen3.5:4b",
            model_digest=f"sha256:{'f' * 64}",
            quantization="nvfp4",
            max_output_tokens=4096,
        )
    )
    rows = [json.loads(line) for line in output.read_text().splitlines() if line.strip()]

    assert summary["processed_count"] == 2
    assert summary["quarantined_count"] == 0
    assert len(client.requests) == 5  # 2 for clear + 3 for ambiguous
    clear_row, amb_row = rows
    assert clear_row["is_ambiguous"] is False
    assert clear_row["missing_high_impact_slots"] == []
    assert clear_row["expansion_clarified"] == clear_row["expansion_unclarified"]
    assert amb_row["is_ambiguous"] is True
    assert amb_row["missing_high_impact_slots"] == ["audience_and_purpose"]
    assert amb_row["expansion_clarified"] != amb_row["expansion_unclarified"]
    for row in rows:
        assert "slot_check" not in row
        assert validate_distilled_record(row, SCHEMA_PACK) == []


def test_local_openai_client_restricts_endpoint_to_loopback_and_sends_json_mode(monkeypatch):
    import ml.scripts.distill_teacher as distill_teacher

    class FakeHttpResponse:
        def __init__(self, payload: dict):
            self.payload = json.dumps(payload).encode("utf-8")

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return self.payload

    requests = []
    raw_model_digest = "b" * 64
    model_digest = f"sha256:{raw_model_digest}"

    def fake_urlopen(request, timeout):
        requests.append(request)
        if request.full_url.endswith("/api/tags"):
            return FakeHttpResponse(
                {"models": [{"name": "qwen3:14b", "digest": raw_model_digest}]}
            )
        return FakeHttpResponse({"choices": [], "usage": {}})

    monkeypatch.setattr(distill_teacher, "urlopen", fake_urlopen)
    with pytest.raises(ValueError, match="localhost"):
        LocalOpenAIClient("https://remote.example/v1")

    client = LocalOpenAIClient("http://localhost:11434/v1")
    assert asyncio.run(client.get_model_digest("qwen3:14b")) == model_digest
    asyncio.run(
        client.create(
            model="qwen3:14b",
            system_prompt="Fixed prefix",
            messages=[{"role": "user", "content": "input\n/no_think"}],
            max_tokens=100,
        )
    )
    body = json.loads(requests[1].data.decode("utf-8"))
    assert body["response_format"] == {"type": "json_object"}
    assert body["reasoning_effort"] == "none"
    assert body["messages"][0] == {"role": "system", "content": "Fixed prefix"}
    assert body["messages"][1]["content"].endswith("/no_think")


def test_batch_option_submits_cached_low_effort_requests_and_checkpoints_results(tmp_path: Path):
    record = input_record("clear", "creative_concept", False)
    teacher_response = response(teacher_payload(ambiguous=False), 100, 50)

    class FakeBatches:
        def __init__(self):
            self.requests = []

        async def create(self, *, requests):
            self.requests = requests
            return SimpleNamespace(id="batch_123", processing_status="ended")

        async def retrieve(self, batch_id):
            assert batch_id == "batch_123"
            return SimpleNamespace(processing_status="ended")

        async def results(self, batch_id):
            assert batch_id == "batch_123"

            async def rows():
                yield SimpleNamespace(
                    custom_id="clear",
                    result=SimpleNamespace(type="succeeded", message=teacher_response),
                )

            return rows()

    batches = FakeBatches()
    client = SimpleNamespace(messages=SimpleNamespace(batches=batches))
    output = tmp_path / "batch_checkpoint.jsonl"
    summary = asyncio.run(
        run_batch_distillation(
            [record],
            client,
            schema_pack=SCHEMA_PACK,
            system_prompt="Return valid labels.",
            output_path=output,
            quarantine_path=tmp_path / "batch_quarantine.jsonl",
            usage_ledger_path=tmp_path / "batch_usage.jsonl",
            model="claude-haiku-5-5",
            max_output_tokens=100,
            max_cost_usd=estimate_request_cost_usd(
                "Return valid labels.",
                json.dumps(
                    {
                        "record_id": record["id"],
                        "raw_input": record["raw_input"],
                    },
                    ensure_ascii=False,
                ),
                100,
                0.05,
                0.25,
            )
            + 1e-9,
            input_price_per_million=0.1,
            output_price_per_million=0.5,
            poll_interval=0.01,
        )
    )

    request_params = batches.requests[0]["params"]
    assert request_params["thinking"] == {"type": "disabled"}
    assert request_params["output_config"] == {"effort": "low"}
    assert request_params["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert summary["processed_count"] == 1
    assert summary["batch_id"] == "batch_123"
    assert not output.with_suffix(output.suffix + ".batch.json").exists()


def test_batch_resume_rejects_state_with_records_outside_selected_limit(tmp_path: Path):
    record = input_record("selected", "creative_concept", False)
    output = tmp_path / "checkpoint.jsonl"
    state_path = output.with_suffix(output.suffix + ".batch.json")
    state_path.write_text(
        json.dumps(
            {
                "batch_id": "batch_mismatched_selection",
                "model": "claude-haiku-5-5",
                "record_ids": ["selected", "not_selected"],
            }
        ),
        encoding="utf-8",
    )
    batches = SimpleNamespace(
        retrieve=lambda batch_id: (_ for _ in ()).throw(
            AssertionError("Mismatched batch must be rejected before API retrieval.")
        )
    )
    client = SimpleNamespace(messages=SimpleNamespace(batches=batches))

    with pytest.raises(ValueError, match="IDs outside the selected input records"):
        asyncio.run(
            run_batch_distillation(
                [record],
                client,
                schema_pack=SCHEMA_PACK,
                system_prompt="Return valid labels.",
                output_path=output,
                quarantine_path=tmp_path / "quarantine.jsonl",
                usage_ledger_path=tmp_path / "usage.jsonl",
                model="claude-haiku-5-5",
                max_output_tokens=100,
                max_cost_usd=1,
                input_price_per_million=0.1,
                output_price_per_million=0.5,
                poll_interval=0.01,
            )
        )
