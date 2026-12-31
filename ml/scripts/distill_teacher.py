#!/usr/bin/env python3
"""Generate resumable, schema-validated Claude teacher labels."""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import re
import sys
import time
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Any, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

import anthropic

from ml.scripts.collect_corpus import read_jsonl
from ml.scripts.filter_distilled import validate_distilled_record
from ml.scripts.split_dataset import find_split_leaks
from schemas.validate_schema import load_schema_pack

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = ROOT / "ml" / "data" / "train.jsonl"
DEFAULT_TEST_INPUT = ROOT / "ml" / "data" / "test_frozen.jsonl"
DEFAULT_ENV = ROOT / ".env"
DEFAULT_PROMPT = ROOT / "ml" / "prompts" / "teacher_distill_v1.txt"
DEFAULT_OUTPUT = ROOT / "ml" / "data" / "raw" / "teacher_checkpoint.jsonl"
DEFAULT_QUARANTINE = ROOT / "ml" / "data" / "raw" / "teacher_quarantine.jsonl"
DEFAULT_USAGE_LEDGER = ROOT / "ml" / "data" / "raw" / "teacher_usage.jsonl"
DEFAULT_QWEN3_OUTPUT = ROOT / "ml" / "data" / "distilled_qwen3.jsonl"
DEFAULT_QWEN3_QUARANTINE = ROOT / "ml" / "data" / "raw" / "qwen3_quarantine.jsonl"
DEFAULT_QWEN3_USAGE_LEDGER = ROOT / "ml" / "data" / "raw" / "qwen3_usage.jsonl"
DEFAULT_QWEN35_OUTPUT = ROOT / "ml" / "data" / "distilled_qwen35_9b.jsonl"
DEFAULT_QWEN35_QUARANTINE = ROOT / "ml" / "data" / "raw" / "qwen35_9b_quarantine.jsonl"
DEFAULT_QWEN35_USAGE_LEDGER = ROOT / "ml" / "data" / "raw" / "qwen35_9b_usage.jsonl"
DEFAULT_SCHEMA = ROOT / "schemas" / "schemas.v1.json"
DEFAULT_MODEL = "claude-haiku-5-5"
DEFAULT_QWEN3_MODEL = "qwen3:8b"
DEFAULT_LOCAL_BASE_URL = "http://localhost:11434/v1"
DEFAULT_LOCAL_MAX_OUTPUT_TOKENS = 4096
QWEN3_LICENSE = "Apache-2.0"
PROMPT_VERSION = "teacher_distill_v1.2"
QWEN3_PROMPT_VERSION = "teacher_distill_qwen3_v1.2"
QWEN3_STAGED_PROMPT_VERSION = "teacher_distill_qwen3_staged_v2.0"
USD_PER_MILLION_TOKENS = 1_000_000
BATCH_PRICE_MULTIPLIER = 0.5
MODEL_PRICES_USD_PER_MILLION = {
    # Anthropic API pricing docs, verified 2026-12-20; refresh before paid runs.
    "claude-haiku-5-5": (0.10, 0.50),
}
JSON_FENCE_RE = re.compile(r"\A```(?:json)?\s*(.*?)\s*```\Z", re.IGNORECASE | re.DOTALL)
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


def _local_qwen_model_family(model: str) -> Optional[str]:
    lowered = model.casefold()
    if lowered.startswith("qwen3.5:"):
        return "Qwen3.5"
    if lowered.startswith("qwen3:"):
        return "Qwen3"
    return None


class BudgetExceededError(RuntimeError):
    """Raised before an API call when its conservative cost estimate exceeds the cap."""


class LocalOpenAIError(RuntimeError):
    """Raised when the local OpenAI-compatible inference server fails."""


class LocalOpenAIClient:
    def __init__(self, base_url: str, timeout_seconds: float = 600.0):
        parsed = urlparse(base_url)
        if (
            parsed.scheme != "http"
            or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}
            or parsed.path.rstrip("/") != "/v1"
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("--base-url must be a localhost OpenAI-compatible /v1 endpoint.")
        if timeout_seconds <= 0 or not math.isfinite(timeout_seconds):
            raise ValueError("Local request timeout must be a positive finite number.")
        self.base_url = base_url.rstrip("/")
        self.server_root = f"{parsed.scheme}://{parsed.netloc}"
        self.timeout_seconds = timeout_seconds

    def _read_json(self, request: Request) -> dict[str, Any]:
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            raise LocalOpenAIError(f"Local inference server returned HTTP {exc.code}.") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise LocalOpenAIError(
                f"Could not reach local inference server: {type(exc).__name__}."
            ) from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise LocalOpenAIError("Local inference server returned invalid JSON.") from exc
        if not isinstance(payload, dict):
            raise LocalOpenAIError("Local inference server response must be a JSON object.")
        return payload

    async def get_model_digest(self, model: str) -> str:
        request = Request(
            f"{self.server_root}/api/tags",
            headers={"Accept": "application/json"},
        )
        payload = await asyncio.to_thread(self._read_json, request)
        models = payload.get("models")
        if not isinstance(models, list):
            raise LocalOpenAIError("Ollama model-list response is missing its models array.")
        matching = [
            item
            for item in models
            if isinstance(item, dict) and item.get("name") == model
        ]
        if len(matching) != 1:
            raise LocalOpenAIError(
                f"Qwen3 model {model!r} must be present exactly once in local Ollama."
            )
        digest = matching[0].get("digest")
        if isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest):
            digest = f"sha256:{digest}"
        if not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            raise LocalOpenAIError(f"Ollama returned an invalid digest for {model!r}.")
        return digest

    async def create(
        self,
        *,
        model: str,
        system_prompt: str,
        messages: list[dict[str, str]],
        max_tokens: int,
    ) -> dict[str, Any]:
        request_body = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                *messages,
            ],
            "max_tokens": max_tokens,
            "temperature": 0.1,
            "reasoning_effort": "none",
            "response_format": {"type": "json_object"},
            "stream": False,
        }
        request = Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(request_body, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        return await asyncio.to_thread(self._read_json, request)


def load_api_key(env_path: Path = DEFAULT_ENV) -> str:
    if not env_path.is_file():
        raise FileNotFoundError(f"API key file not found: {env_path}. Add ANTHROPIC_API_KEY to this ignored .env file.")
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        name, separator, value = line.partition("=")
        if separator and name.strip() == "ANTHROPIC_API_KEY":
            key = value.strip()
            if len(key) >= 2 and key[0] == key[-1] and key[0] in {"'", '"'}:
                key = key[1:-1]
            if key:
                return key
            raise ValueError(f"ANTHROPIC_API_KEY is empty in {env_path}.")
    raise ValueError(f"ANTHROPIC_API_KEY was not found in {env_path}.")


def load_system_prompt(
    prompt_path: Path,
    schema_pack: dict[str, Any],
    *,
    strip_slot_examples: bool = False,
) -> str:
    template = prompt_path.read_text(encoding="utf-8")
    marker = "{{DOMAINS_JSON}}"
    if template.count(marker) != 1:
        raise ValueError(f"{prompt_path} must contain exactly one {marker} placeholder.")
    enabled_domains = {
        domain_id: domain
        for domain_id, domain in schema_pack["domains"].items()
        if domain.get("enabled") is True
    }
    if strip_slot_examples:
        enabled_domains = {
            domain_id: {
                **domain,
                "high_impact_slots": [
                    {
                        key: value
                        for key, value in slot.items()
                        if key not in {"fallback_question", "default_assumption"}
                    }
                    for slot in domain.get("high_impact_slots", [])
                ],
            }
            for domain_id, domain in enabled_domains.items()
        }
    return template.replace(marker, json.dumps(enabled_domains, ensure_ascii=False, indent=2))


def select_balanced_records(
    records: list[dict[str, Any]], limit: Optional[int], seed: int = 20261216
) -> list[dict[str, Any]]:
    if limit is None:
        return list(records)
    if limit < 1:
        raise ValueError("--limit must be positive.")
    if limit > len(records):
        raise ValueError(f"--limit {limit} exceeds the {len(records)} available records.")

    buckets: dict[tuple[str, bool], list[dict[str, Any]]] = defaultdict(list)
    for row in records:
        domain_id = row.get("domain_id")
        ambiguous = row.get("is_ambiguous")
        if not isinstance(domain_id, str) or not isinstance(ambiguous, bool):
            raise ValueError("Balanced sampling requires each row to have domain_id and boolean is_ambiguous.")
        buckets[(domain_id, ambiguous)].append(row)

    import random

    rng = random.Random(seed)
    for bucket in buckets.values():
        rng.shuffle(bucket)
    selected: list[dict[str, Any]] = []
    bucket_keys = sorted(buckets)
    while len(selected) < limit:
        for key in bucket_keys:
            if buckets[key]:
                selected.append(buckets[key].pop())
                if len(selected) == limit:
                    break
    return selected


def load_distillation_records(
    input_path: Path,
    dev_input_path: Optional[Path] = None,
    test_input_path: Optional[Path] = DEFAULT_TEST_INPUT,
) -> list[dict[str, Any]]:
    input_paths = [input_path]
    if dev_input_path is not None:
        input_paths.append(dev_input_path)
    if any("test_frozen" in path.name.casefold() for path in input_paths):
        raise ValueError("Refusing to distill test_frozen data.")

    records: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for path in input_paths:
        for row in read_jsonl(path):
            record_id = row.get("id")
            if not isinstance(record_id, str) or not record_id:
                raise ValueError(f"Input record in {path} is missing a valid id.")
            if not isinstance(row.get("raw_input"), str) or not row["raw_input"].strip():
                raise ValueError(f"Input record {record_id!r} has empty raw_input.")
            if record_id in seen_ids:
                raise ValueError(f"Duplicate input record ID {record_id!r}.")
            seen_ids.add(record_id)
            records.append(row)

    if test_input_path is not None and test_input_path.is_file():
        test_records = read_jsonl(test_input_path)
        test_ids = {row.get("id") for row in test_records if isinstance(row.get("id"), str)}
        overlap = seen_ids & test_ids
        if overlap:
            raise ValueError(
                "Distillation inputs overlap test_frozen IDs: "
                f"{sorted(overlap)[:5]}"
            )
        leaks = find_split_leaks(
            {"distillation": records, "test_frozen": test_records}
        )
        if leaks:
            raise ValueError(
                "Distillation inputs contain exact or high-similarity text matching "
                f"test_frozen: {leaks[:3]}"
            )
    return records


def parse_teacher_json(response_text: str) -> dict[str, Any]:
    text = response_text.strip()
    fenced = JSON_FENCE_RE.fullmatch(text)
    if fenced:
        text = fenced.group(1).strip()
    payload = json.loads(text)
    if not isinstance(payload, dict):
        raise ValueError("Teacher response must be one JSON object.")
    return payload


def estimate_input_tokens(text: str) -> int:
    """Upper bound text tokens by UTF-8 bytes, with room for message framing."""
    return max(1, len(text.encode("utf-8")) + 32)


def estimate_request_cost_usd(
    system_prompt: str,
    user_message: str,
    max_output_tokens: int,
    input_price_per_million: float,
    output_price_per_million: float,
) -> float:
    estimated_input = estimate_input_tokens(system_prompt + user_message)
    return (
        estimated_input * input_price_per_million * 1.25
        + max_output_tokens * output_price_per_million
    ) / USD_PER_MILLION_TOKENS


def actual_cost_usd(
    input_tokens: int,
    output_tokens: int,
    input_price: float,
    output_price: float,
    cache_creation_input_tokens: int = 0,
    cache_read_input_tokens: int = 0,
) -> float:
    return (
        input_tokens * input_price
        + cache_creation_input_tokens * input_price * 1.25
        + cache_read_input_tokens * input_price * 0.1
        + output_tokens * output_price
    ) / USD_PER_MILLION_TOKENS


def _append_jsonl(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def _load_checkpoint(path: Path, model: str) -> tuple[set[str], dict[str, float]]:
    if not path.exists():
        return set(), {}
    rows = read_jsonl(path)
    completed: set[str] = set()
    costs: dict[str, float] = {}
    for row in rows:
        record_id = row.get("id")
        if not isinstance(record_id, str) or not record_id:
            raise ValueError(f"Checkpoint record in {path} is missing a valid id.")
        if record_id in completed:
            raise ValueError(f"Duplicate checkpoint id {record_id!r} in {path}.")
        if row.get("teacher_model") != model:
            raise ValueError(
                f"Checkpoint model mismatch for {record_id!r}: "
                f"{row.get('teacher_model')!r} != {model!r}."
            )
        cost = row.get("cost_usd")
        if (
            not isinstance(cost, (int, float))
            or isinstance(cost, bool)
            or not math.isfinite(cost)
            or cost < 0
        ):
            raise ValueError(f"Checkpoint record {record_id!r} has invalid cost_usd.")
        completed.add(record_id)
        costs[record_id] = float(cost)
    return completed, costs


def _load_usage_spend(
    path: Path, checkpoint_costs: dict[str, float]
) -> tuple[float, dict[str, dict[str, float | int]]]:
    if not path.exists():
        return sum(checkpoint_costs.values()), {
            record_id: {
                "cost_usd": cost,
                "input_tokens": 0,
                "output_tokens": 0,
                "cache_creation_input_tokens": 0,
                "cache_read_input_tokens": 0,
            }
            for record_id, cost in checkpoint_costs.items()
        }
    events = read_jsonl(path)
    request_ids: set[str] = set()
    usage_by_record: dict[str, dict[str, float | int]] = defaultdict(
        lambda: {
            "cost_usd": 0.0,
            "input_tokens": 0,
            "output_tokens": 0,
            "cache_creation_input_tokens": 0,
            "cache_read_input_tokens": 0,
        }
    )
    for event in events:
        request_id = event.get("request_id")
        record_id = event.get("id")
        cost = event.get("cost_usd")
        input_tokens = event.get("input_tokens")
        output_tokens = event.get("output_tokens")
        cache_creation_input_tokens = event.get("cache_creation_input_tokens", 0)
        cache_read_input_tokens = event.get("cache_read_input_tokens", 0)
        if not isinstance(request_id, str) or not request_id or request_id in request_ids:
            raise ValueError(f"Usage ledger {path} contains a missing or duplicate request_id.")
        if (
            not isinstance(record_id, str)
            or not isinstance(cost, (int, float))
            or isinstance(cost, bool)
            or not math.isfinite(cost)
            or cost < 0
            or not isinstance(input_tokens, int)
            or isinstance(input_tokens, bool)
            or input_tokens < 0
            or not isinstance(output_tokens, int)
            or isinstance(output_tokens, bool)
            or output_tokens < 0
            or not isinstance(cache_creation_input_tokens, int)
            or isinstance(cache_creation_input_tokens, bool)
            or cache_creation_input_tokens < 0
            or not isinstance(cache_read_input_tokens, int)
            or isinstance(cache_read_input_tokens, bool)
            or cache_read_input_tokens < 0
        ):
            raise ValueError(f"Usage ledger {path} contains an invalid billing record.")
        request_ids.add(request_id)
        usage_by_record[record_id]["cost_usd"] += float(cost)
        usage_by_record[record_id]["input_tokens"] += input_tokens
        usage_by_record[record_id]["output_tokens"] += output_tokens
        usage_by_record[record_id]["cache_creation_input_tokens"] += cache_creation_input_tokens
        usage_by_record[record_id]["cache_read_input_tokens"] += cache_read_input_tokens
    for record_id, checkpoint_cost in checkpoint_costs.items():
        usage = usage_by_record.get(record_id)
        ledger_cost = usage["cost_usd"] if usage else None
        if ledger_cost is None or not math.isclose(ledger_cost, checkpoint_cost, rel_tol=1e-7, abs_tol=1e-9):
            raise ValueError(f"Usage ledger and checkpoint costs disagree for record {record_id!r}.")
    return sum(usage["cost_usd"] for usage in usage_by_record.values()), dict(usage_by_record)


def _response_text(response: Any) -> str:
    text_parts = [
        block.text
        for block in response.content
        if getattr(block, "type", None) == "text" and isinstance(getattr(block, "text", None), str)
    ]
    if not text_parts:
        block_types = sorted(
            {
                str(getattr(block, "type", "unknown"))
                for block in response.content
            }
        )
        raise ValueError(f"Anthropic response contained no text block (types: {block_types}).")
    return "\n".join(text_parts)


def _retry_after_seconds(error: anthropic.APIStatusError, fallback: float) -> float:
    header = error.response.headers.get("retry-after")
    if header is not None:
        try:
            return max(0.0, float(header))
        except ValueError:
            pass
    return fallback


async def _create_with_backoff(
    client: Any,
    *,
    model: str,
    system_prompt: str,
    messages: list[dict[str, str]],
    max_tokens: int,
    max_attempts: int,
    retry_base_delay: float,
) -> Any:
    for attempt in range(max_attempts):
        try:
            return await client.messages.create(
                model=model,
                system=[
                    {
                        "type": "text",
                        "text": system_prompt,
                        "cache_control": {"type": "ephemeral"},
                    }
                ],
                messages=messages,
                max_tokens=max_tokens,
                thinking={"type": "disabled"},
                output_config={"effort": "low"},
            )
        except anthropic.APIConnectionError:
            if attempt + 1 == max_attempts:
                raise
            await asyncio.sleep(min(retry_base_delay * (2**attempt), 30.0))
        except anthropic.APIStatusError as exc:
            if exc.status_code not in RETRYABLE_STATUS_CODES or attempt + 1 == max_attempts:
                raise
            fallback = min(retry_base_delay * (2**attempt), 30.0)
            await asyncio.sleep(_retry_after_seconds(exc, fallback))
    raise RuntimeError("API retry loop exited unexpectedly.")


def _usage_counts(response: Any) -> tuple[int, int]:
    usage = getattr(response, "usage", None)
    input_tokens = getattr(usage, "input_tokens", None)
    output_tokens = getattr(usage, "output_tokens", None)
    cache_creation_input_tokens = getattr(usage, "cache_creation_input_tokens", 0) or 0
    cache_read_input_tokens = getattr(usage, "cache_read_input_tokens", 0) or 0
    if (
        not isinstance(input_tokens, int)
        or isinstance(input_tokens, bool)
        or input_tokens < 0
        or not isinstance(output_tokens, int)
        or isinstance(output_tokens, bool)
        or output_tokens < 0
        or not isinstance(cache_creation_input_tokens, int)
        or isinstance(cache_creation_input_tokens, bool)
        or cache_creation_input_tokens < 0
        or not isinstance(cache_read_input_tokens, int)
        or isinstance(cache_read_input_tokens, bool)
        or cache_read_input_tokens < 0
    ):
        raise ValueError("Anthropic response is missing valid token usage.")
    return input_tokens, output_tokens, cache_creation_input_tokens, cache_read_input_tokens


async def run_distillation(
    records: list[dict[str, Any]],
    client: Any,
    *,
    schema_pack: dict[str, Any],
    system_prompt: str,
    output_path: Path,
    quarantine_path: Path,
    usage_ledger_path: Path,
    model: str,
    max_output_tokens: int,
    max_cost_usd: float,
    input_price_per_million: float,
    output_price_per_million: float,
    limit: Optional[int] = None,
    seed: int = 20261216,
    max_api_attempts: int = 5,
    max_format_retries: int = 1,
    retry_base_delay: float = 1.0,
    allow_checkpoint_ids_outside_input: bool = False,
) -> dict[str, Any]:
    if max_api_attempts < 1:
        raise ValueError("max_api_attempts must be at least one.")
    if max_format_retries < 0:
        raise ValueError("max_format_retries cannot be negative.")
    if max_output_tokens < 1 or not math.isfinite(max_cost_usd) or max_cost_usd <= 0:
        raise ValueError("max_output_tokens and max_cost_usd must be positive.")
    if (
        not math.isfinite(input_price_per_million)
        or not math.isfinite(output_price_per_million)
        or input_price_per_million < 0
        or output_price_per_million < 0
    ):
        raise ValueError("Token prices cannot be negative.")

    record_ids = [row.get("id") for row in records]
    if any(not isinstance(record_id, str) or not record_id for record_id in record_ids):
        raise ValueError("Every input record must have a non-empty id.")
    if len(record_ids) != len(set(record_ids)):
        raise ValueError("Input records contain duplicate IDs.")

    selected = select_balanced_records(records, limit, seed)
    completed, checkpoint_costs = _load_checkpoint(output_path, model)
    spent, usage_by_record = _load_usage_spend(usage_ledger_path, checkpoint_costs)
    unknown_checkpoint_ids = completed - set(record_ids)
    if unknown_checkpoint_ids and not allow_checkpoint_ids_outside_input:
        raise ValueError(f"Checkpoint contains IDs absent from input: {sorted(unknown_checkpoint_ids)[:5]}")
    if spent >= max_cost_usd:
        raise BudgetExceededError(f"Checkpoint spend ${spent:.6f} has reached the ${max_cost_usd:.2f} budget cap.")

    processed = 0
    skipped = 0
    quarantined = 0
    started_at = time.perf_counter()
    for row in selected:
        record_id = row["id"]
        if record_id in completed:
            skipped += 1
            continue
        if not isinstance(row.get("raw_input"), str) or not row["raw_input"].strip():
            raise ValueError(f"Input record {record_id!r} has empty raw_input.")

        user_content = json.dumps(
            {"record_id": record_id, "raw_input": row["raw_input"]},
            ensure_ascii=False,
        )
        messages: list[dict[str, str]] = [{"role": "user", "content": user_content}]
        previous_usage = usage_by_record.get(record_id, {})
        input_tokens_total = int(previous_usage.get("input_tokens", 0))
        output_tokens_total = int(previous_usage.get("output_tokens", 0))
        cache_creation_tokens_total = int(previous_usage.get("cache_creation_input_tokens", 0))
        cache_read_tokens_total = int(previous_usage.get("cache_read_input_tokens", 0))
        record_cost = float(previous_usage.get("cost_usd", 0.0))
        record_started = time.perf_counter()
        completed_record = False

        for format_attempt in range(max_format_retries + 1):
            preflight_cost = estimate_request_cost_usd(
                system_prompt,
                "\n".join(message["content"] for message in messages),
                max_output_tokens,
                input_price_per_million,
                output_price_per_million,
            )
            if spent + preflight_cost > max_cost_usd:
                raise BudgetExceededError(
                    f"Record {record_id!r} may cost up to ${preflight_cost:.6f}; "
                    f"current spend is ${spent:.6f} against the ${max_cost_usd:.2f} cap. "
                    "No request was sent for this record."
                )

            try:
                response = await _create_with_backoff(
                    client,
                    model=model,
                    system_prompt=system_prompt,
                    messages=messages,
                    max_tokens=max_output_tokens,
                    max_attempts=max_api_attempts,
                    retry_base_delay=retry_base_delay,
                )
            except (anthropic.APIConnectionError, anthropic.APIStatusError) as exc:
                status = getattr(exc, "status_code", None)
                safe_error = f"{type(exc).__name__}" + (f" (HTTP {status})" if status else "")
                _append_jsonl(
                    quarantine_path,
                    {"id": record_id, "reason": "api_error", "error": safe_error},
                )
                raise RuntimeError(f"Teacher API failed for record {record_id!r}: {safe_error}") from exc

            (
                used_input,
                used_output,
                used_cache_creation,
                used_cache_read,
            ) = _usage_counts(response)
            input_tokens_total += used_input
            output_tokens_total += used_output
            cache_creation_tokens_total += used_cache_creation
            cache_read_tokens_total += used_cache_read
            attempt_cost = actual_cost_usd(
                used_input,
                used_output,
                input_price_per_million,
                output_price_per_million,
                cache_creation_input_tokens=used_cache_creation,
                cache_read_input_tokens=used_cache_read,
            )
            _append_jsonl(
                usage_ledger_path,
                {
                    "request_id": uuid.uuid4().hex,
                    "id": record_id,
                    "format_attempt": format_attempt + 1,
                    "input_tokens": used_input,
                    "output_tokens": used_output,
                    "cache_creation_input_tokens": used_cache_creation,
                    "cache_read_input_tokens": used_cache_read,
                    "cost_usd": attempt_cost,
                },
            )
            record_cost += attempt_cost
            spent += attempt_cost
            record_usage = usage_by_record.setdefault(
                record_id,
                {
                    "cost_usd": 0.0,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "cache_creation_input_tokens": 0,
                    "cache_read_input_tokens": 0,
                },
            )
            record_usage["cost_usd"] += attempt_cost
            record_usage["input_tokens"] += used_input
            record_usage["output_tokens"] += used_output
            record_usage["cache_creation_input_tokens"] += used_cache_creation
            record_usage["cache_read_input_tokens"] += used_cache_read
            response_text = ""
            validation_errors: list[str]
            try:
                response_text = _response_text(response)
                teacher_payload = parse_teacher_json(response_text)
                result = {
                    **teacher_payload,
                    "id": record_id,
                    "raw_input": row["raw_input"],
                    "source_domain_id": row.get("domain_id"),
                    "source_id": row.get("source_id"),
                    "license": row.get("license"),
                    "teacher_model": model,
                    "prompt_version": PROMPT_VERSION,
                    "usage": {
                        "input_tokens": input_tokens_total,
                        "output_tokens": output_tokens_total,
                        "cache_creation_input_tokens": cache_creation_tokens_total,
                        "cache_read_input_tokens": cache_read_tokens_total,
                    },
                    "cost_usd": round(record_cost, 10),
                    "latency_seconds": round(time.perf_counter() - record_started, 4),
                }
                validation_errors = validate_distilled_record(result, schema_pack)
            except (json.JSONDecodeError, ValueError) as exc:
                validation_errors = [str(exc)]

            if not validation_errors:
                _append_jsonl(output_path, result)
                completed.add(record_id)
                processed += 1
                completed_record = True
                break

            _append_jsonl(
                quarantine_path,
                {
                    "id": record_id,
                    "reason": "invalid_teacher_response",
                    "format_attempt": format_attempt + 1,
                    "errors": validation_errors,
                    "response": response_text,
                },
            )
            if format_attempt < max_format_retries:
                if response_text:
                    messages.append({"role": "assistant", "content": response_text})
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            "Correct the previous response. Fix every validation error below, "
                            "preserve the input intent, and return only the required JSON object. "
                            "For a bundled-question error, keep `missing_high_impact_slots` as needed, "
                            "but ask about ONLY the first/highest-information-gain slot. The question "
                            "must not ask about a second slot; do not join separate requests with "
                            "'and' or 'or'. For example, ask 'Who is the primary audience?' rather "
                            "than 'Who is the audience and how will they use this?'.\n"
                            + json.dumps(validation_errors, ensure_ascii=False)
                        ),
                    }
                )
        if not completed_record:
            quarantined += 1
        if spent > max_cost_usd:
            raise BudgetExceededError(
                f"Actual spend reached ${spent:.6f}, above the ${max_cost_usd:.2f} cap after "
                f"record {record_id!r}; no further requests will be sent."
            )

    return {
        "selected_count": len(selected),
        "processed_count": processed,
        "skipped_completed_count": skipped,
        "quarantined_count": quarantined,
        "actual_cost_usd": round(spent, 6),
        "elapsed_seconds": round(time.perf_counter() - started_at, 3),
        "checkpoint": str(output_path),
        "quarantine": str(quarantine_path),
        "model": model,
    }


def _local_response_text(response: dict[str, Any]) -> str:
    choices = response.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise ValueError("Local OpenAI response is missing its first choice.")
    message = choices[0].get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise ValueError("Local OpenAI response contains no message content.")
    return content


def _canonicalize_configured_section_heading_levels(
    payload: dict[str, Any], schema_pack: dict[str, Any]
) -> None:
    domains = schema_pack.get("domains")
    if not isinstance(domains, dict):
        return
    domain = domains.get(payload.get("domain_id"))
    if not isinstance(domain, dict):
        return
    sections = domain.get("sections")
    if not isinstance(sections, list):
        return
    labels = {
        section["header_label"]
        for section in sections
        if isinstance(section, dict) and isinstance(section.get("header_label"), str)
    }
    allow_objectives_singular = "Objective" in labels and "Objectives" not in labels

    def _canonical_label(candidate: str) -> Optional[str]:
        if candidate in labels:
            return candidate
        if allow_objectives_singular and candidate == "Objectives":
            return "Objective"
        return None

    for field in ("expansion_unclarified", "expansion_clarified"):
        expansion = payload.get(field)
        if not isinstance(expansion, str):
            continue
        raw_lines = expansion.splitlines(keepends=True)
        normalized_lines: list[str] = []
        seen_headings: set[str] = set()
        in_code_fence = False
        for index, line in enumerate(raw_lines):
            if line.lstrip().startswith(("```", "~~~")):
                in_code_fence = not in_code_fence
                normalized_lines.append(line)
                continue
            content = line.rstrip("\r\n")
            stripped = content.strip()
            if not in_code_fence:
                if stripped == "#":
                    next_non_empty = ""
                    for later_line in raw_lines[index + 1 :]:
                        later_stripped = later_line.strip()
                        if later_stripped:
                            next_non_empty = later_stripped
                            break
                    if next_non_empty.startswith(("## ", "# ")):
                        candidate = next_non_empty.lstrip("#").strip()
                    else:
                        candidate = next_non_empty
                    if _canonical_label(candidate) is not None:
                        continue
                if content.startswith(("## ", "# ")):
                    raw_label = content.split(" ", 1)[1]
                    canonical = _canonical_label(raw_label)
                    if canonical is not None:
                        line = f"## {canonical}{line[len(content):]}"
                        seen_headings.add(canonical)
                else:
                    canonical = _canonical_label(content)
                    if canonical is not None and canonical not in seen_headings:
                        line = f"## {canonical}{line[len(content):]}"
                        seen_headings.add(canonical)
            normalized_lines.append(line)
        payload[field] = "".join(normalized_lines)


def _local_usage_counts(response: dict[str, Any]) -> tuple[int, int]:
    usage = response.get("usage")
    if not isinstance(usage, dict):
        raise ValueError("Local OpenAI response is missing token usage.")
    prompt_tokens = usage.get("prompt_tokens")
    completion_tokens = usage.get("completion_tokens")
    if (
        not isinstance(prompt_tokens, int)
        or isinstance(prompt_tokens, bool)
        or prompt_tokens < 0
        or not isinstance(completion_tokens, int)
        or isinstance(completion_tokens, bool)
        or completion_tokens < 0
    ):
        raise ValueError("Local OpenAI response contains invalid token usage.")
    return prompt_tokens, completion_tokens


def _build_staged_classify_prompt(schema_pack: dict[str, Any]) -> str:
    lines = [
        "You are the Eskay v3 classifier and slot auditor.",
        "Return exactly one JSON object with keys: domain_id, domain_confidence, slot_check, slot_info_gain_estimate.",
        "Pick the single best enabled domain_id from the list below.",
        "In slot_check, include ONLY the exact high_impact_slots IDs of your chosen domain (never section names).",
        'Map each slot ID to either "stated: <short quote from raw_input>" if raw_input addresses it, or "missing" if raw_input does NOT mention it.',
        "In slot_info_gain_estimate, map each slot ID marked missing to an importance score from 0.0 to 1.0 (use {} if none are missing).",
        "Do not invent quotes; if raw_input does not address a slot, mark it missing.",
        "",
        "Domains and their exact high_impact_slots:",
    ]
    for domain_id, domain in schema_pack["domains"].items():
        if domain.get("enabled") is not True:
            continue
        lines.append(f"- {domain_id}: {domain.get('description', '')}")
        for slot in domain.get("high_impact_slots", []):
            lines.append(
                f"  - {slot['slot_id']}: {slot.get('label', '')} ({slot.get('why_high_impact', '')})"
            )
    return "\n".join(lines)


def _build_staged_expansion_prompt(
    domain_id: str, schema_pack: dict[str, Any], *, clarified: bool
) -> str:
    domain = schema_pack["domains"][domain_id]
    sections = domain["sections"]
    section_lines = "\n".join(
        f'- "{section["header_label"]}": {section.get("description", "")}'
        for section in sections
    )
    if clarified:
        return (
            "You are the Eskay v3 clarifying-question and prompt-expansion assistant.\n"
            f"Domain: {domain_id}\n"
            "Return exactly one JSON object with keys: "
            "clarifying_question, simulated_user_clarification, sections.\n"
            "- clarifying_question: exactly ONE concise, natural, single-line question strictly about the target_missing_slot. "
            "Never bundle separate slots with 'and' or 'or'. Never copy generic buyer/engine boilerplate.\n"
            "- simulated_user_clarification: one plausible, specific answer to that question.\n"
            "- sections: an object containing EVERY exact section key below with a non-empty, updated Markdown body "
            "that explicitly incorporates simulated_user_clarification (must differ meaningfully from unclarified_expansion) "
            "and does not contradict raw_input. Do not add markdown H1/H2 headers inside values.\n\n"
            f"Required exact section keys (in order):\n{section_lines}"
        )
    return (
        "You are the Eskay v3 structured prompt expander.\n"
        f"Domain: {domain_id}\n"
        "Return exactly one JSON object with one key: sections.\n"
        "- sections: an object containing EVERY exact section key below with a concise, complete, non-empty body "
        "derived strictly from raw_input alone. Label reasonable assumptions as assumptions. "
        "Do not invent unstated platform, engine, stack, or buyer-persona facts. "
        "Do not add markdown H1/H2 headers inside values.\n\n"
        f"Required exact section keys (in order):\n{section_lines}"
    )


def _render_canonical_sections(
    sections_obj: Any, domain_id: str, schema_pack: dict[str, Any]
) -> tuple[str, list[str]]:
    if not isinstance(sections_obj, dict):
        return "", ["`sections` must be a JSON object mapping section labels to bodies."]
    domain_sections = schema_pack["domains"][domain_id]["sections"]
    ordered_labels = [section["header_label"] for section in domain_sections]
    errors: list[str] = []
    missing = [label for label in ordered_labels if label not in sections_obj]
    if missing:
        errors.append(f"Missing required section key(s): {', '.join(missing)}.")
    parts: list[str] = []
    for label in ordered_labels:
        body = sections_obj.get(label)
        if not isinstance(body, str) or not body.strip():
            if label not in missing:
                errors.append(f"Section `{label}` must be a non-empty string.")
            continue
        cleaned_lines: list[str] = []
        for line in body.strip().splitlines():
            stripped = line.strip()
            if stripped == f"## {label}" or stripped == f"# {label}" or stripped == "#":
                continue
            cleaned_lines.append(line)
        cleaned = "\n".join(cleaned_lines).strip()
        if not cleaned:
            errors.append(f"Section `{label}` is empty after removing redundant heading.")
            continue
        parts.append(f"## {label}\n{cleaned}")
    if errors:
        return "", errors
    return "\n\n".join(parts), []


def _parse_staged_classification(
    payload: dict[str, Any], schema_pack: dict[str, Any]
) -> tuple[Optional[dict[str, Any]], list[str]]:
    domains = schema_pack["domains"]
    domain_id = payload.get("domain_id")
    if not isinstance(domain_id, str) or domain_id not in domains or not domains[domain_id].get("enabled"):
        return None, [f"Invalid or disabled domain_id `{domain_id}`."]
    confidence = payload.get("domain_confidence")
    if not isinstance(confidence, (int, float)) or isinstance(confidence, bool) or not 0 <= confidence <= 1:
        confidence = 0.8
    slot_defs = domains[domain_id].get("high_impact_slots", [])
    valid_slots = [slot["slot_id"] for slot in slot_defs]
    slot_check = payload.get("slot_check")
    if not isinstance(slot_check, dict):
        return None, ["`slot_check` must be a JSON object covering the domain's high_impact_slots."]
    if set(slot_check) != set(valid_slots):
        return None, [
            f"`slot_check` keys must exactly match {valid_slots}, got {sorted(slot_check)}."
        ]
    missing_slots: list[str] = []
    errors: list[str] = []
    for slot_id in valid_slots:
        val = slot_check[slot_id]
        if not isinstance(val, str) or not val.strip():
            errors.append(f"`slot_check[{slot_id}]` must be a non-empty string.")
            continue
        lowered = val.strip().lower()
        if lowered == "missing" or lowered.startswith("missing:"):
            missing_slots.append(slot_id)
        elif lowered.startswith("stated"):
            continue
        else:
            errors.append(
                f"`slot_check[{slot_id}]` must start with 'stated:' or be 'missing', got {val!r}."
            )
    if errors:
        return None, errors

    raw_ig = payload.get("slot_info_gain_estimate")
    if not isinstance(raw_ig, dict):
        raw_ig = {}
    info_gain: dict[str, float] = {}
    for rank, slot_id in enumerate(missing_slots):
        score = raw_ig.get(slot_id)
        if isinstance(score, (int, float)) and not isinstance(score, bool) and 0 <= score <= 1:
            info_gain[slot_id] = round(float(score), 4)
        else:
            # Deterministic descending fallback preserving schema slot priority order
            info_gain[slot_id] = round(max(0.5, 0.9 - rank * 0.1), 4)
    missing_slots.sort(key=lambda sid: info_gain[sid], reverse=True)
    ordered_ig = {sid: info_gain[sid] for sid in missing_slots}
    is_ambiguous = bool(missing_slots)
    if is_ambiguous:
        top_ig = ordered_ig[missing_slots[0]]
        ambiguity_score = round(max(0.05, min(0.64, 1.0 - top_ig * 0.5)), 4)
    else:
        ambiguity_score = round(max(0.75, min(1.0, float(confidence))), 4)
    return (
        {
            "domain_id": domain_id,
            "domain_confidence": round(float(confidence), 4),
            "missing_high_impact_slots": missing_slots,
            "is_ambiguous": is_ambiguous,
            "ambiguity_score": ambiguity_score,
            "slot_info_gain_estimate": ordered_ig,
        },
        [],
    )


async def _call_local_json_stage(
    client: Any,
    *,
    model: str,
    system_prompt: str,
    user_content: str,
    max_output_tokens: int,
    quarantine_path: Path,
    usage_ledger_path: Path,
    quarantine_provenance: dict[str, Any],
    record_id: str,
    stage_name: str,
    parser: Any,
    max_format_retries: int,
    max_empty_response_retries: int,
) -> tuple[Optional[Any], int, int]:
    messages: list[dict[str, str]] = [{"role": "user", "content": user_content}]
    input_tokens = 0
    output_tokens = 0
    empty_retries = 0
    for format_attempt in range(max_format_retries + 1):
        response_text: Optional[str] = None
        used_in = 0
        used_out = 0
        while response_text is None:
            try:
                response = await client.create(
                    model=model,
                    system_prompt=system_prompt,
                    messages=messages,
                    max_tokens=max_output_tokens,
                )
                used_in, used_out = _local_usage_counts(response)
                response_text = _local_response_text(response)
            except LocalOpenAIError as exc:
                _append_jsonl(
                    quarantine_path,
                    {
                        **quarantine_provenance,
                        "id": record_id,
                        "stage": stage_name,
                        "reason": "local_api_error",
                        "error": str(exc),
                    },
                )
                raise
            except ValueError as exc:
                _append_jsonl(
                    quarantine_path,
                    {
                        **quarantine_provenance,
                        "id": record_id,
                        "stage": stage_name,
                        "reason": "invalid_local_response",
                        "format_attempt": format_attempt + 1,
                        "empty_response_retry": empty_retries,
                        "errors": [str(exc)],
                    },
                )
                if empty_retries < max_empty_response_retries:
                    empty_retries += 1
                    continue
                break
        if response_text is None:
            return None, input_tokens, output_tokens

        input_tokens += used_in
        output_tokens += used_out
        _append_jsonl(
            usage_ledger_path,
            {
                **quarantine_provenance,
                "request_id": uuid.uuid4().hex,
                "id": record_id,
                "stage": stage_name,
                "format_attempt": format_attempt + 1,
                "input_tokens": used_in,
                "output_tokens": used_out,
                "cache_creation_input_tokens": 0,
                "cache_read_input_tokens": 0,
                "cost_usd": 0.0,
            },
        )
        try:
            parsed_json = parse_teacher_json(response_text)
            value, errors = parser(parsed_json)
        except (json.JSONDecodeError, ValueError) as exc:
            value, errors = None, [str(exc)]
        if not errors and value is not None:
            return value, input_tokens, output_tokens

        _append_jsonl(
            quarantine_path,
            {
                **quarantine_provenance,
                "id": record_id,
                "stage": stage_name,
                "reason": "invalid_teacher_response",
                "format_attempt": format_attempt + 1,
                "errors": errors,
                "response": response_text,
            },
        )
        if format_attempt < max_format_retries:
            messages.extend(
                [
                    {"role": "assistant", "content": response_text},
                    {
                        "role": "user",
                        "content": (
                            "Fix every validation error below and return only the required JSON object:\n"
                            + json.dumps(errors, ensure_ascii=False)
                        ),
                    },
                ]
            )
    return None, input_tokens, output_tokens


async def run_local_openai_staged_distillation(
    records: list[dict[str, Any]],
    client: Any,
    *,
    schema_pack: dict[str, Any],
    output_path: Path,
    quarantine_path: Path,
    usage_ledger_path: Path,
    model: str,
    model_digest: str,
    quantization: str,
    max_output_tokens: int,
    limit: Optional[int] = None,
    seed: int = 20261216,
    max_format_retries: int = 1,
    max_empty_response_retries: int = 2,
) -> dict[str, Any]:
    model_family = _local_qwen_model_family(model)
    if model_family is None:
        raise ValueError(
            "The local_openai ESK-005 provider only accepts Qwen3 or Qwen3.5 Ollama models."
        )
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", model_digest):
        raise ValueError("A verified Ollama sha256 model digest is required.")
    if not quantization.strip():
        raise ValueError("Qwen3 quantization metadata must be provided.")
    if max_output_tokens < 1 or max_format_retries < 0 or max_empty_response_retries < 0:
        raise ValueError("max_output_tokens must be positive and retry counts cannot be negative.")
    paths = (output_path.resolve(), quarantine_path.resolve(), usage_ledger_path.resolve())
    if len(set(paths)) != len(paths):
        raise ValueError("Qwen3 output, quarantine, and usage paths must be different files.")
    if any("test_frozen" in path.name.casefold() for path in paths):
        raise ValueError("Refusing to write Qwen3 distillation data to a test_frozen path.")

    record_ids = [row.get("id") for row in records]
    if any(not isinstance(record_id, str) or not record_id for record_id in record_ids):
        raise ValueError("Every input record must have a non-empty id.")
    if len(record_ids) != len(set(record_ids)):
        raise ValueError("Input records contain duplicate IDs.")

    selected = select_balanced_records(records, limit, seed)
    completed, checkpoint_costs = _load_checkpoint(output_path, model)
    for checkpoint_record in read_jsonl(output_path) if output_path.exists() else []:
        if (
            checkpoint_record.get("teacher_provider") != "local_openai"
            or checkpoint_record.get("teacher_model_family") != model_family
            or checkpoint_record.get("teacher_model_digest") != model_digest
            or checkpoint_record.get("teacher_license") != QWEN3_LICENSE
            or checkpoint_record.get("cost_usd") != 0.0
        ):
            raise ValueError(
                f"Checkpoint record {checkpoint_record['id']!r} does not match the "
                f"current {model_family} clean-room provenance."
            )
    unknown_checkpoint_ids = completed - set(record_ids)
    if unknown_checkpoint_ids:
        raise ValueError(
            f"Checkpoint contains IDs absent from input: {sorted(unknown_checkpoint_ids)[:5]}"
        )
    spent, usage_by_record = _load_usage_spend(usage_ledger_path, checkpoint_costs)
    if spent != 0:
        raise ValueError("Qwen3 local usage ledger must have cost_usd=0 for every request.")

    classify_prompt = _build_staged_classify_prompt(schema_pack)
    started_at = time.perf_counter()
    processed = 0
    skipped = 0
    quarantined = 0
    quarantine_provenance = {
        "teacher_provider": "local_openai",
        "teacher_model": model,
        "teacher_model_family": model_family,
        "teacher_model_digest": model_digest,
        "teacher_model_quantization": quantization,
    }

    for row in selected:
        record_id = row["id"]
        if record_id in completed:
            skipped += 1
            continue
        if not isinstance(row.get("raw_input"), str) or not row["raw_input"].strip():
            raise ValueError(f"Input record {record_id!r} has empty raw_input.")

        previous_usage = usage_by_record.get(record_id, {})
        input_tokens_total = int(previous_usage.get("input_tokens", 0))
        output_tokens_total = int(previous_usage.get("output_tokens", 0))
        record_started = time.perf_counter()

        # Stage 1: classify domain & audit high_impact_slots
        cls_data, in1, out1 = await _call_local_json_stage(
            client,
            model=model,
            system_prompt=classify_prompt,
            user_content=json.dumps(
                {"record_id": record_id, "raw_input": row["raw_input"]},
                ensure_ascii=False,
            ),
            max_output_tokens=min(512, max_output_tokens),
            quarantine_path=quarantine_path,
            usage_ledger_path=usage_ledger_path,
            quarantine_provenance=quarantine_provenance,
            record_id=record_id,
            stage_name="classify",
            parser=lambda obj: _parse_staged_classification(obj, schema_pack),
            max_format_retries=max_format_retries,
            max_empty_response_retries=max_empty_response_retries,
        )
        input_tokens_total += in1
        output_tokens_total += out1
        if cls_data is None:
            quarantined += 1
            continue

        domain_id = cls_data["domain_id"]
        # Stage 2: blind unclarified expansion (simulated answer does not exist yet!)
        exp_uncl_prompt = _build_staged_expansion_prompt(
            domain_id, schema_pack, clarified=False
        )
        exp_uncl, in2, out2 = await _call_local_json_stage(
            client,
            model=model,
            system_prompt=exp_uncl_prompt,
            user_content=json.dumps(
                {"raw_input": row["raw_input"], "domain_id": domain_id},
                ensure_ascii=False,
            ),
            max_output_tokens=min(1536, max_output_tokens),
            quarantine_path=quarantine_path,
            usage_ledger_path=usage_ledger_path,
            quarantine_provenance=quarantine_provenance,
            record_id=record_id,
            stage_name="expand_unclarified",
            parser=lambda obj, d=domain_id: (
                (lambda md, errs: (md if not errs else None, errs))(
                    *_render_canonical_sections(obj.get("sections"), d, schema_pack)
                )
            ),
            max_format_retries=max_format_retries,
            max_empty_response_retries=max_empty_response_retries,
        )
        input_tokens_total += in2
        output_tokens_total += out2
        if exp_uncl is None:
            quarantined += 1
            continue

        clarifying_question: Optional[str] = None
        simulated_answer: Optional[str] = None
        exp_clar = exp_uncl

        # Stage 3: only for ambiguous records
        if cls_data["is_ambiguous"]:
            top_slot_id = cls_data["missing_high_impact_slots"][0]
            slot_meta = next(
                s
                for s in schema_pack["domains"][domain_id]["high_impact_slots"]
                if s["slot_id"] == top_slot_id
            )
            exp_clar_prompt = _build_staged_expansion_prompt(
                domain_id, schema_pack, clarified=True
            )

            def _parse_stage3(
                obj: dict[str, Any], d: str = domain_id, unclar: str = exp_uncl
            ) -> tuple[Optional[dict[str, Any]], list[str]]:
                errors: list[str] = []
                q = obj.get("clarifying_question")
                a = obj.get("simulated_user_clarification")
                if not isinstance(q, str) or not q.strip():
                    errors.append("`clarifying_question` must be a non-empty string.")
                if not isinstance(a, str) or not a.strip():
                    errors.append("`simulated_user_clarification` must be a non-empty string.")
                rendered, sec_errors = _render_canonical_sections(
                    obj.get("sections"), d, schema_pack
                )
                errors.extend(sec_errors)
                if not errors and rendered == unclar:
                    errors.append("Clarified expansion must differ from unclarified expansion.")
                if not errors:
                    candidate = {
                        **cls_data,
                        "id": record_id,
                        "raw_input": row["raw_input"],
                        "clarifying_question": q.strip(),
                        "simulated_user_clarification": a.strip(),
                        "expansion_unclarified": unclar,
                        "expansion_clarified": rendered,
                    }
                    errors.extend(validate_distilled_record(candidate, schema_pack))
                if errors:
                    return None, errors
                return {
                    "clarifying_question": q.strip(),
                    "simulated_user_clarification": a.strip(),
                    "expansion_clarified": rendered,
                }, []

            s3_data, in3, out3 = await _call_local_json_stage(
                client,
                model=model,
                system_prompt=exp_clar_prompt,
                user_content=json.dumps(
                    {
                        "raw_input": row["raw_input"],
                        "target_missing_slot": {
                            "slot_id": top_slot_id,
                            "label": slot_meta.get("label", ""),
                            "why_high_impact": slot_meta.get("why_high_impact", ""),
                        },
                        "other_missing_slots_do_not_ask": cls_data["missing_high_impact_slots"][1:],
                        "unclarified_expansion": exp_uncl,
                    },
                    ensure_ascii=False,
                ),
                max_output_tokens=min(1800, max_output_tokens),
                quarantine_path=quarantine_path,
                usage_ledger_path=usage_ledger_path,
                quarantine_provenance=quarantine_provenance,
                record_id=record_id,
                stage_name="clarify_and_expand",
                parser=_parse_stage3,
                max_format_retries=max_format_retries,
                max_empty_response_retries=max_empty_response_retries,
            )
            input_tokens_total += in3
            output_tokens_total += out3
            if s3_data is None:
                quarantined += 1
                continue
            clarifying_question = s3_data["clarifying_question"]
            simulated_answer = s3_data["simulated_user_clarification"]
            exp_clar = s3_data["expansion_clarified"]

        result = {
            **cls_data,
            "id": record_id,
            "raw_input": row["raw_input"],
            "clarifying_question": clarifying_question,
            "simulated_user_clarification": simulated_answer,
            "expansion_unclarified": exp_uncl,
            "expansion_clarified": exp_clar,
            "source_domain_id": row.get("domain_id"),
            "source_id": row.get("source_id"),
            "license": row.get("license"),
            "teacher_provider": "local_openai",
            "teacher_model": model,
            "teacher_model_family": model_family,
            "teacher_model_digest": model_digest,
            "teacher_model_quantization": quantization,
            "teacher_license": QWEN3_LICENSE,
            "teacher_license_url": f"https://ollama.com/library/{model}",
            "prompt_version": QWEN3_STAGED_PROMPT_VERSION,
            "usage": {
                "input_tokens": input_tokens_total,
                "output_tokens": output_tokens_total,
                "cache_creation_input_tokens": 0,
                "cache_read_input_tokens": 0,
            },
            "cost_usd": 0.0,
            "latency_seconds": round(time.perf_counter() - record_started, 4),
        }
        validation_errors = validate_distilled_record(result, schema_pack)
        if validation_errors:
            _append_jsonl(
                quarantine_path,
                {
                    **quarantine_provenance,
                    "id": record_id,
                    "stage": "final_validate",
                    "reason": "invalid_teacher_response",
                    "errors": validation_errors,
                },
            )
            quarantined += 1
            continue
        _append_jsonl(output_path, result)
        completed.add(record_id)
        processed += 1

    elapsed = time.perf_counter() - started_at
    return {
        "selected_count": len(selected),
        "processed_count": processed,
        "skipped_completed_count": skipped,
        "quarantined_count": quarantined,
        "actual_cost_usd": 0.0,
        "elapsed_seconds": round(elapsed, 3),
        "seconds_per_processed_record": (
            round(elapsed / processed, 3) if processed else None
        ),
        "remaining_count": len(selected) - processed - skipped,
        "all_selected_complete": processed + skipped == len(selected),
        "checkpoint": str(output_path),
        "quarantine": str(quarantine_path),
        "model": model,
        "model_digest": model_digest,
        "provider": "local_openai",
        "local_mode": "staged",
    }


async def run_local_openai_distillation(
    records: list[dict[str, Any]],
    client: Any,
    *,
    schema_pack: dict[str, Any],
    system_prompt: str,
    output_path: Path,
    quarantine_path: Path,
    usage_ledger_path: Path,
    model: str,
    model_digest: str,
    quantization: str,
    max_output_tokens: int,
    limit: Optional[int] = None,
    seed: int = 20261216,
    max_format_retries: int = 1,
    max_empty_response_retries: int = 2,
) -> dict[str, Any]:
    model_family = _local_qwen_model_family(model)
    if model_family is None:
        raise ValueError(
            "The local_openai ESK-005 provider only accepts Qwen3 or Qwen3.5 Ollama models."
        )
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", model_digest):
        raise ValueError("A verified Ollama sha256 model digest is required.")
    if not quantization.strip():
        raise ValueError("Qwen3 quantization metadata must be provided.")
    if max_output_tokens < 1 or max_format_retries < 0 or max_empty_response_retries < 0:
        raise ValueError(
            "max_output_tokens must be positive and retry counts cannot be negative."
        )
    paths = (output_path.resolve(), quarantine_path.resolve(), usage_ledger_path.resolve())
    if len(set(paths)) != len(paths):
        raise ValueError("Qwen3 output, quarantine, and usage paths must be different files.")
    if any("test_frozen" in path.name.casefold() for path in paths):
        raise ValueError("Refusing to write Qwen3 distillation data to a test_frozen path.")

    record_ids = [row.get("id") for row in records]
    if any(not isinstance(record_id, str) or not record_id for record_id in record_ids):
        raise ValueError("Every input record must have a non-empty id.")
    if len(record_ids) != len(set(record_ids)):
        raise ValueError("Input records contain duplicate IDs.")

    selected = select_balanced_records(records, limit, seed)
    completed, checkpoint_costs = _load_checkpoint(output_path, model)
    for checkpoint_record in read_jsonl(output_path) if output_path.exists() else []:
        if (
            checkpoint_record.get("teacher_provider") != "local_openai"
            or checkpoint_record.get("teacher_model_family") != model_family
            or checkpoint_record.get("teacher_model_digest") != model_digest
            or checkpoint_record.get("teacher_license") != QWEN3_LICENSE
            or checkpoint_record.get("cost_usd") != 0.0
        ):
            raise ValueError(
                f"Checkpoint record {checkpoint_record['id']!r} does not match the "
                f"current {model_family} clean-room provenance."
            )
    unknown_checkpoint_ids = completed - set(record_ids)
    if unknown_checkpoint_ids:
        raise ValueError(
            f"Checkpoint contains IDs absent from input: {sorted(unknown_checkpoint_ids)[:5]}"
        )
    spent, usage_by_record = _load_usage_spend(usage_ledger_path, checkpoint_costs)
    if spent != 0:
        raise ValueError("Qwen3 local usage ledger must have cost_usd=0 for every request.")

    started_at = time.perf_counter()
    processed = 0
    skipped = 0
    quarantined = 0
    quarantine_provenance = {
        "teacher_provider": "local_openai",
        "teacher_model": model,
        "teacher_model_family": model_family,
        "teacher_model_digest": model_digest,
        "teacher_model_quantization": quantization,
    }
    for row in selected:
        record_id = row["id"]
        if record_id in completed:
            skipped += 1
            continue
        if not isinstance(row.get("raw_input"), str) or not row["raw_input"].strip():
            raise ValueError(f"Input record {record_id!r} has empty raw_input.")

        user_content = json.dumps(
            {"record_id": record_id, "raw_input": row["raw_input"]},
            ensure_ascii=False,
        )
        messages: list[dict[str, str]] = [
            {"role": "user", "content": f"{user_content}\n/no_think"}
        ]
        previous_usage = usage_by_record.get(record_id, {})
        input_tokens_total = int(previous_usage.get("input_tokens", 0))
        output_tokens_total = int(previous_usage.get("output_tokens", 0))
        record_started = time.perf_counter()
        completed_record = False

        empty_response_retries_used = 0
        for format_attempt in range(max_format_retries + 1):
            response_text: Optional[str] = None
            used_input = 0
            used_output = 0
            while response_text is None:
                try:
                    response = await client.create(
                        model=model,
                        system_prompt=system_prompt,
                        messages=messages,
                        max_tokens=max_output_tokens,
                    )
                    used_input, used_output = _local_usage_counts(response)
                    response_text = _local_response_text(response)
                except LocalOpenAIError as exc:
                    _append_jsonl(
                        quarantine_path,
                        {
                            **quarantine_provenance,
                            "id": record_id,
                            "reason": "local_api_error",
                            "error": str(exc),
                        },
                    )
                    raise
                except ValueError as exc:
                    _append_jsonl(
                        quarantine_path,
                        {
                            **quarantine_provenance,
                            "id": record_id,
                            "reason": "invalid_local_response",
                            "format_attempt": format_attempt + 1,
                            "empty_response_retry": empty_response_retries_used,
                            "errors": [str(exc)],
                        },
                    )
                    if empty_response_retries_used < max_empty_response_retries:
                        empty_response_retries_used += 1
                        continue
                    break
            if response_text is None:
                break

            input_tokens_total += used_input
            output_tokens_total += used_output
            _append_jsonl(
                usage_ledger_path,
                {
                    **quarantine_provenance,
                    "request_id": uuid.uuid4().hex,
                    "id": record_id,
                    "format_attempt": format_attempt + 1,
                    "input_tokens": used_input,
                    "output_tokens": used_output,
                    "cache_creation_input_tokens": 0,
                    "cache_read_input_tokens": 0,
                    "cost_usd": 0.0,
                },
            )
            record_usage = usage_by_record.setdefault(
                record_id,
                {
                    "cost_usd": 0.0,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "cache_creation_input_tokens": 0,
                    "cache_read_input_tokens": 0,
                },
            )
            record_usage["input_tokens"] += used_input
            record_usage["output_tokens"] += used_output

            validation_errors: list[str]
            try:
                teacher_payload = parse_teacher_json(response_text)
                teacher_payload.pop("slot_check", None)
                _canonicalize_configured_section_heading_levels(
                    teacher_payload, schema_pack
                )
                result = {
                    **teacher_payload,
                    "id": record_id,
                    "raw_input": row["raw_input"],
                    "source_domain_id": row.get("domain_id"),
                    "source_id": row.get("source_id"),
                    "license": row.get("license"),
                    "teacher_provider": "local_openai",
                    "teacher_model": model,
                    "teacher_model_family": model_family,
                    "teacher_model_digest": model_digest,
                    "teacher_model_quantization": quantization,
                    "teacher_license": QWEN3_LICENSE,
                    "teacher_license_url": f"https://ollama.com/library/{model}",
                    "prompt_version": QWEN3_PROMPT_VERSION,
                    "usage": {
                        "input_tokens": input_tokens_total,
                        "output_tokens": output_tokens_total,
                        "cache_creation_input_tokens": 0,
                        "cache_read_input_tokens": 0,
                    },
                    "cost_usd": 0.0,
                    "latency_seconds": round(time.perf_counter() - record_started, 4),
                }
                validation_errors = validate_distilled_record(result, schema_pack)
            except (json.JSONDecodeError, ValueError) as exc:
                validation_errors = [str(exc)]

            if not validation_errors:
                _append_jsonl(output_path, result)
                completed.add(record_id)
                processed += 1
                completed_record = True
                break

            _append_jsonl(
                quarantine_path,
                {
                    **quarantine_provenance,
                    "id": record_id,
                    "reason": "invalid_teacher_response",
                    "format_attempt": format_attempt + 1,
                    "errors": validation_errors,
                    "response": response_text,
                },
            )
            if format_attempt < max_format_retries:
                messages.extend(
                    [
                        {"role": "assistant", "content": response_text},
                        {
                            "role": "user",
                            "content": (
                                "Correct the previous response. Fix every validation error below, "
                                "preserve the input intent, and return only the required JSON object. "
                                "Ask about only the first/highest-information-gain missing slot; "
                                "never bundle separate slots with 'and' or 'or'.\n"
                                + json.dumps(validation_errors, ensure_ascii=False)
                                + "\n/no_think"
                            ),
                        },
                    ]
                )
        if not completed_record:
            quarantined += 1

    elapsed = time.perf_counter() - started_at
    return {
        "selected_count": len(selected),
        "processed_count": processed,
        "skipped_completed_count": skipped,
        "quarantined_count": quarantined,
        "actual_cost_usd": 0.0,
        "elapsed_seconds": round(elapsed, 3),
        "seconds_per_processed_record": (
            round(elapsed / processed, 3) if processed else None
        ),
        "remaining_count": len(selected) - processed - skipped,
        "all_selected_complete": processed + skipped == len(selected),
        "checkpoint": str(output_path),
        "quarantine": str(quarantine_path),
        "model": model,
        "model_digest": model_digest,
        "provider": "local_openai",
    }


async def run_batch_distillation(
    records: list[dict[str, Any]],
    client: Any,
    *,
    schema_pack: dict[str, Any],
    system_prompt: str,
    output_path: Path,
    quarantine_path: Path,
    usage_ledger_path: Path,
    model: str,
    max_output_tokens: int,
    max_cost_usd: float,
    input_price_per_million: float,
    output_price_per_million: float,
    limit: Optional[int] = None,
    seed: int = 20261216,
    poll_interval: float = 15.0,
) -> dict[str, Any]:
    if poll_interval <= 0 or not math.isfinite(poll_interval):
        raise ValueError("Batch polling interval must be positive.")
    if max_output_tokens < 1 or not math.isfinite(max_cost_usd) or max_cost_usd <= 0:
        raise ValueError("max_output_tokens and max_cost_usd must be positive.")
    if "test_frozen" in output_path.name.casefold():
        raise ValueError("Refusing to distill test_frozen data.")

    record_ids = [row.get("id") for row in records]
    if any(not isinstance(record_id, str) or not record_id for record_id in record_ids):
        raise ValueError("Every input record must have a non-empty id.")
    if len(record_ids) != len(set(record_ids)):
        raise ValueError("Input records contain duplicate IDs.")

    selected = select_balanced_records(records, limit, seed)
    record_by_id = {row["id"]: row for row in selected}
    completed, checkpoint_costs = _load_checkpoint(output_path, model)
    spent, _ = _load_usage_spend(usage_ledger_path, checkpoint_costs)
    pending = [row for row in selected if row["id"] not in completed]
    if not pending:
        return {
            "selected_count": len(selected),
            "processed_count": 0,
            "skipped_completed_count": len(selected),
            "quarantined_count": 0,
            "actual_cost_usd": round(spent, 6),
            "elapsed_seconds": 0.0,
            "checkpoint": str(output_path),
            "quarantine": str(quarantine_path),
            "model": model,
            "batch_id": None,
        }

    state_path = output_path.with_suffix(output_path.suffix + ".batch.json")
    if state_path.exists():
        state = json.loads(state_path.read_text(encoding="utf-8"))
        if state.get("model") != model or not isinstance(state.get("batch_id"), str):
            raise ValueError(f"Invalid or mismatched batch state in {state_path}.")
        batch_ids = state.get("record_ids")
        if not isinstance(batch_ids, list) or not batch_ids or any(
            not isinstance(record_id, str) or record_id not in record_by_id
            for record_id in batch_ids
        ):
            raise ValueError(
                f"Batch state in {state_path} contains IDs outside the selected input records."
            )
        if not set(row["id"] for row in pending).issubset(batch_ids):
            raise ValueError(f"Batch state in {state_path} omits pending input records.")
        batch_id = state["batch_id"]
        batch_record_ids = batch_ids
        batch = await client.messages.batches.retrieve(batch_id)
    else:
        batch_record_ids = [row["id"] for row in pending]
        requests = []
        estimated_total = 0.0
        for row in pending:
            if not isinstance(row.get("raw_input"), str) or not row["raw_input"].strip():
                raise ValueError(f"Input record {row['id']!r} has empty raw_input.")
            content = json.dumps(
                {"record_id": row["id"], "raw_input": row["raw_input"]},
                ensure_ascii=False,
            )
            estimated_total += estimate_request_cost_usd(
                system_prompt,
                content,
                max_output_tokens,
                input_price_per_million * BATCH_PRICE_MULTIPLIER,
                output_price_per_million * BATCH_PRICE_MULTIPLIER,
            )
            requests.append(
                {
                    "custom_id": row["id"],
                    "params": {
                        "model": model,
                        "max_tokens": max_output_tokens,
                        "system": [
                            {
                                "type": "text",
                                "text": system_prompt,
                                "cache_control": {"type": "ephemeral"},
                            }
                        ],
                        "messages": [{"role": "user", "content": content}],
                        "thinking": {"type": "disabled"},
                        "output_config": {"effort": "low"},
                    },
                }
            )
        if spent + estimated_total > max_cost_usd:
            raise BudgetExceededError(
                f"Batch worst-case estimate ${estimated_total:.6f} plus existing spend "
                f"${spent:.6f} exceeds the ${max_cost_usd:.2f} budget cap. No batch was submitted."
            )
        batch = await client.messages.batches.create(requests=requests)
        batch_id = batch.id
        state = {"batch_id": batch_id, "model": model, "record_ids": batch_record_ids}
        state_path.parent.mkdir(parents=True, exist_ok=True)
        temporary_state_path = state_path.with_suffix(state_path.suffix + ".tmp")
        temporary_state_path.write_text(json.dumps(state), encoding="utf-8")
        os.replace(temporary_state_path, state_path)

    started_at = time.perf_counter()
    while batch.processing_status != "ended":
        await asyncio.sleep(poll_interval)
        batch = await client.messages.batches.retrieve(batch_id)

    processed = 0
    skipped = len(selected) - len(pending)
    quarantined = 0
    seen_results: set[str] = set()

    class _BatchMessageClient:
        def __init__(self, message: Any):
            self.messages = self
            self.message = message

        async def create(self, **kwargs: Any) -> Any:
            return self.message

    results = await client.messages.batches.results(batch_id)
    async for item in results:
        record_id = item.custom_id
        if record_id not in batch_record_ids or record_id in seen_results:
            raise ValueError(f"Batch {batch_id} returned an unknown or duplicate custom_id {record_id!r}.")
        seen_results.add(record_id)
        result = item.result
        if result.type != "succeeded":
            error = getattr(result, "error", None)
            _append_jsonl(
                quarantine_path,
                {
                    "id": record_id,
                    "reason": "batch_request_error",
                    "batch_id": batch_id,
                    "error": str(error or result.type),
                },
            )
            quarantined += 1
            continue

        summary = await run_distillation(
            [record_by_id[record_id]],
            _BatchMessageClient(result.message),
            schema_pack=schema_pack,
            system_prompt=system_prompt,
            output_path=output_path,
            quarantine_path=quarantine_path,
            usage_ledger_path=usage_ledger_path,
            model=model,
            max_output_tokens=max_output_tokens,
            max_cost_usd=max_cost_usd,
            input_price_per_million=input_price_per_million * BATCH_PRICE_MULTIPLIER,
            output_price_per_million=output_price_per_million * BATCH_PRICE_MULTIPLIER,
            max_api_attempts=1,
            max_format_retries=0,
            allow_checkpoint_ids_outside_input=True,
        )
        processed += summary["processed_count"]
        quarantined += summary["quarantined_count"]

    missing_results = set(batch_record_ids) - seen_results
    for record_id in sorted(missing_results):
        _append_jsonl(
            quarantine_path,
            {
                "id": record_id,
                "reason": "missing_batch_result",
                "batch_id": batch_id,
            },
        )
        quarantined += 1

    state_path.unlink(missing_ok=True)
    final_completed, final_checkpoint_costs = _load_checkpoint(output_path, model)
    final_spent, _ = _load_usage_spend(usage_ledger_path, final_checkpoint_costs)
    return {
        "selected_count": len(selected),
        "processed_count": processed,
        "skipped_completed_count": skipped,
        "quarantined_count": quarantined,
        "actual_cost_usd": round(final_spent, 6),
        "elapsed_seconds": round(time.perf_counter() - started_at, 3),
        "checkpoint": str(output_path),
        "quarantine": str(quarantine_path),
        "model": model,
        "batch_id": batch_id,
    }


async def _run_cli(args: argparse.Namespace) -> dict[str, Any]:
    if args.provider == "local_openai":
        model = args.model or DEFAULT_QWEN3_MODEL
        if args.use_batch:
            raise ValueError("--use-batch is only supported by the Anthropic provider.")
        model_family = _local_qwen_model_family(model)
        if model_family is None:
            raise ValueError(
                "--provider local_openai requires a Qwen3 or Qwen3.5 Ollama model."
            )
        if model_family == "Qwen3.5" and not all(
            (args.output, args.quarantine, args.usage_ledger)
        ):
            raise ValueError(
                "Qwen3.5 requires explicit --output, --quarantine, and --usage-ledger "
                "paths so its provenance stays separate from Qwen3."
            )
        schema_pack = load_schema_pack(args.schema)
        system_prompt = load_system_prompt(
            args.prompt, schema_pack, strip_slot_examples=True
        )
        records = load_distillation_records(
            args.input,
            args.dev_input,
            args.test_input,
        )
        if not records:
            raise ValueError(f"No records found in {args.input}.")
        client = LocalOpenAIClient(args.base_url, args.local_timeout_seconds)
        model_digest = await client.get_model_digest(model)
        common_kwargs = {
            "schema_pack": schema_pack,
            "output_path": args.output
            or (DEFAULT_QWEN35_OUTPUT if model_family == "Qwen3.5" else DEFAULT_QWEN3_OUTPUT),
            "quarantine_path": args.quarantine
            or (
                DEFAULT_QWEN35_QUARANTINE
                if model_family == "Qwen3.5"
                else DEFAULT_QWEN3_QUARANTINE
            ),
            "usage_ledger_path": args.usage_ledger
            or (
                DEFAULT_QWEN35_USAGE_LEDGER
                if model_family == "Qwen3.5"
                else DEFAULT_QWEN3_USAGE_LEDGER
            ),
            "model": model,
            "model_digest": model_digest,
            "quantization": args.quantization,
            "max_output_tokens": args.local_max_output_tokens,
            "limit": args.limit,
            "seed": args.seed,
            "max_format_retries": args.format_retries,
        }
        if args.local_mode == "staged":
            return await run_local_openai_staged_distillation(
                records,
                client,
                **common_kwargs,
            )
        return await run_local_openai_distillation(
            records,
            client,
            system_prompt=system_prompt,
            **common_kwargs,
        )

    model = args.model or DEFAULT_MODEL
    input_price, output_price = MODEL_PRICES_USD_PER_MILLION.get(model, (None, None))
    if args.input_price_per_million is not None:
        input_price = args.input_price_per_million
    if args.output_price_per_million is not None:
        output_price = args.output_price_per_million
    if input_price is None or output_price is None:
        raise ValueError(
            f"No built-in prices for {model!r}; provide both per-million token price flags."
        )

    schema_pack = load_schema_pack(args.schema)
    system_prompt = load_system_prompt(args.prompt, schema_pack)
    records = load_distillation_records(
        args.input,
        args.dev_input,
        args.test_input,
    )
    if not records:
        raise ValueError(f"No records found in {args.input}.")
    api_key = load_api_key(args.env_file)
    client = anthropic.AsyncAnthropic(api_key=api_key, max_retries=0)
    try:
        shared_options = {
            "schema_pack": schema_pack,
            "system_prompt": system_prompt,
            "output_path": args.output or DEFAULT_OUTPUT,
            "quarantine_path": args.quarantine or DEFAULT_QUARANTINE,
            "usage_ledger_path": args.usage_ledger or DEFAULT_USAGE_LEDGER,
            "model": model,
            "max_output_tokens": args.max_output_tokens,
            "max_cost_usd": args.max_cost_usd,
            "input_price_per_million": input_price,
            "output_price_per_million": output_price,
            "limit": args.limit,
            "seed": args.seed,
        }
        if args.use_batch:
            return await run_batch_distillation(
                records,
                client,
                **shared_options,
                poll_interval=args.batch_poll_seconds,
            )
        return await run_distillation(
            records,
            client,
            **shared_options,
            max_api_attempts=args.retry_attempts,
            max_format_retries=args.format_retries,
            retry_base_delay=args.retry_base_delay,
        )
    finally:
        await client.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--provider",
        choices=("anthropic", "local_openai"),
        default="anthropic",
        help="Use the hosted Anthropic API or a localhost OpenAI-compatible Qwen3 server.",
    )
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--dev-input", type=Path, help="Also distill a separate development split.")
    parser.add_argument("--test-input", type=Path, default=DEFAULT_TEST_INPUT)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--quarantine", type=Path)
    parser.add_argument("--usage-ledger", type=Path)
    parser.add_argument("--env-file", type=Path, default=DEFAULT_ENV)
    parser.add_argument("--prompt", type=Path, default=DEFAULT_PROMPT)
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA)
    parser.add_argument("--model")
    parser.add_argument("--base-url", default=DEFAULT_LOCAL_BASE_URL)
    parser.add_argument("--local-timeout-seconds", type=float, default=600.0)
    parser.add_argument(
        "--local-max-output-tokens",
        type=int,
        default=DEFAULT_LOCAL_MAX_OUTPUT_TOKENS,
    )
    parser.add_argument(
        "--local-mode",
        choices=("single", "staged"),
        default="staged",
        help="For local_openai: staged splits classify/expand/clarify and derives bookkeeping in Python.",
    )
    parser.add_argument("--quantization", default="Q4_K_M")
    parser.add_argument("--limit", type=int, help="Process a balanced subset, e.g. --limit 300 for the pilot.")
    parser.add_argument("--seed", type=int, default=20261216)
    parser.add_argument("--max-output-tokens", type=int, default=4096)
    parser.add_argument("--max-cost-usd", type=float, default=2.0)
    parser.add_argument("--input-price-per-million", type=float)
    parser.add_argument("--output-price-per-million", type=float)
    parser.add_argument("--retry-attempts", type=int, default=5)
    parser.add_argument("--format-retries", type=int, default=1)
    parser.add_argument("--retry-base-delay", type=float, default=1.0)
    parser.add_argument(
        "--use-batch",
        action="store_true",
        help="Use the asynchronous Anthropic Message Batches API.",
    )
    parser.add_argument("--batch-poll-seconds", type=float, default=15.0)
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")
    if args.retry_attempts < 1 or args.format_retries < 0 or args.retry_base_delay < 0:
        parser.error("Retry attempts must be positive; format retries and delay cannot be negative.")
    if args.max_output_tokens < 1 or args.max_cost_usd <= 0:
        parser.error("Output token limit and budget must be positive.")
    if args.local_max_output_tokens < 1:
        parser.error("--local-max-output-tokens must be positive.")
    if args.local_timeout_seconds <= 0 or not math.isfinite(args.local_timeout_seconds):
        parser.error("--local-timeout-seconds must be positive.")
    if args.provider == "local_openai" and args.use_batch:
        parser.error("--use-batch is only supported by --provider anthropic.")
    try:
        summary = asyncio.run(_run_cli(args))
    except BudgetExceededError as exc:
        print(f"BUDGET STOP: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(summary, indent=2))
    if summary.get("all_selected_complete") is False:
        print(
            "INCOMPLETE: rerun the same command to resume quarantined/missing records.",
            file=sys.stderr,
        )
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
