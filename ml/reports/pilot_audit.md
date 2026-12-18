# ESK-004 Claude Teacher Pilot Audit

Status: **COMPLETE**

Pilot completed 2026-12-18 with `claude-haiku-5-5`, reading
`ANTHROPIC_API_KEY` from the ignored repository-root `.env`. The credential was
not written to source, logs, or tracked files.

## Run Configuration and Results

- Input: balanced `ml/data/train.jsonl` subset, 300 records (60 per source
  domain); `test_frozen.jsonl` was not used.
- Model: `claude-haiku-5-5`.
- Thinking: disabled with `thinking: {"type": "disabled"}`; low effort set.
- Prompt caching: enabled on the fixed system prompt with the 5-minute
  ephemeral cache.
- Resume and spend tracking: per-record JSONL checkpoint and request-usage
  ledger.
- Hard spend cap: **$2.00**.
- API requests, including validation retries: **566**.
- Actual API spend: **$0.405141** (including failed attempts, cache writes,
  and cache reads), below the cap.
- Completed and independently accepted records: **300 / 300 (100%)**.
- Independent filter rejected: **0**; required minimum was 95%.
- Successful-record latency: mean **6.595 s**, p95 **10.857 s**.
- Prompt versions in accepted records: v1 **33**, v1.1 **213**, v1.2 **54**.
  The prompt was refined during the pilot in response to repeated bundled
  questions and non-canonical extra headings; each record retains its prompt
  version.
- Cache usage reported by the API: **22,666** cache-creation input tokens and
  **4,250,059** cache-read input tokens.

Validation errors were quarantined per attempt and retried. Recurring issues
included bundled questions, extra headings, inconsistent ambiguity/slot labels,
and malformed or empty-text responses. Prompt corrections and slot-aware
question validation resolved these failures; every selected record ultimately
passed the final filter.

## Manual 5% Spot-Check

A deterministic random sample of **15** accepted records was manually reviewed
(seed `20261218`): 4 software requirements, 4 generic, 3 marketing content,
2 research framing, and 2 creative concepts. The sample contained 13 ambiguous
and 2 non-ambiguous records.

- All 15 expansions used the exact configured section headings and order.
- All 13 ambiguous records asked one concise question targeting the first,
  highest-information-gain missing slot; no sampled question bundled separate
  slots.
- The simulated answers were plausible and reflected in the clarified output;
  clarified and unclarified expansions differed in the relevant sections.
- Both non-ambiguous records had null clarification fields and identical
  clarified/unclarified expansions.
- No prompt refinement was needed after the final sample review.

## Offline Verification

`.venv/bin/python -m pytest ml/tests/test_distill_filter.py -q`: **10 passed**.
Coverage includes mocked API parsing, retry/backoff, checkpoint resume,
cost/cache accounting, question validation, and the optional Batch API path.
