from __future__ import annotations

import asyncio
import json
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import anthropic
import httpx

from ml.scripts.distill_teacher import (
    actual_cost_usd,
    parse_teacher_json,
    run_batch_distillation,
    run_distillation,
    select_balanced_records,
)
from ml.scripts.filter_distilled import filter_records, validate_distilled_record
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
            max_cost_usd=1,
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
