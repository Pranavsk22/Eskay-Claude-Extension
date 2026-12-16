#!/usr/bin/env python3
"""Collect and sanitize original or explicitly licensed rough-prompt records."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = ROOT / "schemas" / "schemas.v1.json"
DEFAULT_OUTPUT = ROOT / "ml" / "data" / "cleaned_corpus.jsonl"
DEFAULT_MANIFEST = ROOT / "ml" / "data" / "sources_manifest.json"
MAX_INPUT_CHARS = 1000
NEAR_DUPLICATE_THRESHOLD = 80

EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
PHONE_RE = re.compile(r"(?<!\w)\+?\d(?:[\s().-]*\d){8,14}(?!\w)")
API_KEY_RE = re.compile(
    r"\b(?:api[_-]?key\s*[:=]\s*['\"]?[A-Za-z0-9_-]{8,}|"
    r"AIza[0-9A-Za-z_-]{30,}|"
    r"AKIA[A-Z0-9]{16}|"
    r"github_pat_[A-Za-z0-9_]{20,}|"
    r"sk-[A-Za-z0-9_-]{12,}|"
    r"sk-ant-[A-Za-z0-9_-]{12,}|"
    r"gh[pousr]_[A-Za-z0-9]{20,}|"
    r"xox[baprs]-[A-Za-z0-9-]{10,})\b",
    re.IGNORECASE,
)
USERNAME_RE = re.compile(r"(?<![\w.+-])@[A-Za-z0-9_]{2,32}\b")

INTRODUCTIONS = (
    "I am sketching an early concept:",
    "This is a rough starting point:",
    "I am shaping a first draft for",
    "Help me develop this initial idea:",
)

PROMPT_FRAMES: dict[str, tuple[str, ...]] = {
    "creative_concept": (
        "{intro} {idea} for {audience}. Aim to {goal}; include {feature}.",
        "Help me shape {idea} as an experience for {audience}. It should {goal} and offer {feature}.",
        "Develop an initial direction for {idea}, aimed at {audience}. Prioritize {feature} so it can {goal}.",
        "Explore {idea} for {audience}, with {feature} supporting the goal to {goal}.",
        "I need a first-pass brief for {idea}. The audience is {audience}; make it {goal} and include {feature}.",
        "Turn {idea} into a concept for {audience}. Build around {feature} and help people {goal}.",
    ),
    "software_requirements": (
        "{intro} {idea} for {users}. It should {goal} and include {capability}.",
        "Outline {idea} for {users}; the system needs to {goal}, with {capability}.",
        "Help plan a service for {idea}. Its users are {users}; it should {goal} and support {capability}.",
        "Draft requirements for {idea}, serving {users}. Focus on helping them {goal} through {capability}.",
        "I want to scope {idea} for {users}. Make the main outcome to {goal}, including {capability}.",
        "Propose a first version of {idea}. Design it for {users}, so they can {goal} using {capability}.",
    ),
    "marketing_content": (
        "{intro} {idea} for {audience}. The campaign should {goal} and communicate that {message}.",
        "Create a campaign brief for {idea}. Reach {audience}, aim to {goal}, and emphasize that {message}.",
        "Help promote {idea} to {audience}. The content should {goal}; its central message is that {message}.",
        "I need an initial marketing direction for {idea}. Speak to {audience}, {goal}, and explain that {message}.",
        "Develop content about {idea} for {audience}. Encourage readers to {goal} while showing that {message}.",
        "Plan a clear launch message for {idea}. It should connect with {audience}, {goal}, and convey that {message}.",
    ),
    "research_framing": (
        "{intro} {idea}, focusing on {population}. I want to {goal}.",
        "Frame an investigation into {idea} among {population}. The aim is to {goal}.",
        "Help develop a focused inquiry about {idea}. Consider {population} and seek to {goal}.",
        "I am exploring {idea} with {population}; use the work to {goal}.",
        "Draft an initial study direction for {idea}, centered on {population}. It should {goal}.",
        "Propose a useful research framing for {idea}. Focus on {population} and try to {goal}.",
    ),
    "generic": (
        "{intro} {idea} for {audience}. The goal is to {goal}, including {detail}.",
        "Help me plan {idea} for {audience}; make it {goal} and add {detail}.",
        "Develop a practical starting point for {idea}. It is for {audience} and should {goal}, with {detail}.",
        "I need an initial outline for {idea}, aimed at {audience}. Focus on helping people {goal} through {detail}.",
        "Shape {idea} into something useful for {audience}. Keep the purpose to {goal} and include {detail}.",
        "Create a first draft about {idea}. Support {audience} to {goal}, using {detail}.",
    ),
}

DOMAIN_CONTENT: dict[str, dict[str, tuple[str, ...]]] = {
    "creative_concept": {
        "idea": (
            "a cooperative underwater exploration game",
            "a neighborhood garden planning app",
            "a compact home energy monitor",
            "a story-driven museum audio experience",
            "a modular desk accessory for shared workspaces",
            "a wildlife photography learning game",
            "a low-waste meal planning tool",
            "a tactile music-making installation",
            "a local history walking tour",
            "a family-friendly astronomy activity",
            "a bicycle safety companion",
            "a relaxing train-station puzzle game",
            "a community sports scheduling tool",
            "a small indoor herb-growing kit",
            "a visual language-learning adventure",
            "a repair-first household inventory app",
        ),
        "audience": (
            "curious beginners",
            "families with school-age children",
            "independent creators",
            "busy commuters",
            "small community groups",
            "people learning a new skill",
            "older adults",
            "first-time visitors",
        ),
        "goal": (
            "make the main activity feel welcoming",
            "help people build a useful daily habit",
            "make complex information easier to explore",
            "encourage creative experimentation",
            "turn a short break into a satisfying experience",
            "make collaboration feel natural",
            "support confident first-time use",
            "help users make practical decisions",
        ),
        "feature": (
            "clear progress and gentle guidance",
            "simple customization and saved preferences",
            "a small set of meaningful choices",
            "accessible controls and readable feedback",
            "useful offline behavior",
            "a calm, uncluttered interface",
        ),
        "platform": ("desktop", "mobile", "web", "tablet", "cross-platform"),
        "engine": ("Godot", "Unity", "Unreal Engine", "React Native", "a browser stack"),
        "style": ("warm and playful", "quiet and minimal", "bright and illustrative", "grounded and natural"),
        "scope": ("a focused prototype", "a small single-user release", "a cooperative pilot", "a modular first release"),
    },
    "software_requirements": {
        "idea": (
            "a volunteer shift coordination service",
            "a private household budget dashboard",
            "a searchable equipment checkout system",
            "a neighborhood issue reporting portal",
            "a document review workflow",
            "a small clinic appointment reminder",
            "a team knowledge base",
            "a delivery status notification service",
            "a community event registration system",
            "a lightweight inventory tracker",
            "a secure feedback collection tool",
            "a recurring maintenance planner",
            "a library room booking service",
            "a shared project status dashboard",
            "a local archive search interface",
            "a customer support triage queue",
        ),
        "users": (
            "a small operations team",
            "members of a local organization",
            "first-time customers",
            "staff working across several locations",
            "a volunteer coordinator",
            "people using assistive technology",
            "a distributed product team",
            "administrators and everyday users",
        ),
        "goal": (
            "reduce repetitive manual work",
            "make status visible without extra meetings",
            "help users complete routine tasks reliably",
            "keep records consistent and searchable",
            "reduce missed updates",
            "make common actions easier to learn",
            "support a clear audit trail",
            "simplify coordination between participants",
        ),
        "capability": (
            "role-based access and a simple activity history",
            "search, filtering, and clear empty states",
            "notifications with user-controlled preferences",
            "a review step before important changes",
            "exportable records and basic reporting",
            "validation with actionable error messages",
        ),
        "stack": ("Python with FastAPI", "TypeScript with Node.js", "Java with Spring Boot", "a managed serverless stack"),
        "scale": ("a few hundred monthly users", "a small internal team", "a growing regional service", "several thousand daily requests"),
        "constraint": ("least-privilege access", "encrypted data at rest", "a documented backup policy", "screen-reader friendly forms"),
    },
    "marketing_content": {
        "idea": (
            "a refillable household cleaning product",
            "a weekend pottery workshop",
            "a community bicycle repair service",
            "a simple personal finance course",
            "a local farm produce subscription",
            "a reusable lunch container",
            "a neighborhood arts festival",
            "a beginner-friendly language club",
            "a compact travel coffee kit",
            "a public library digital service",
            "a seasonal plant-care guide",
            "a repair café membership",
            "a low-cost music lesson series",
            "a small-batch stationery collection",
            "a family nature walk program",
            "a community composting initiative",
        ),
        "audience": (
            "first-time buyers",
            "local families",
            "students and early-career professionals",
            "people seeking practical gifts",
            "small business owners",
            "environmentally curious households",
            "weekend hobbyists",
            "community volunteers",
        ),
        "goal": (
            "increase sign-ups for an introductory offer",
            "explain the practical value in plain language",
            "encourage attendance at a local event",
            "build awareness without sounding pushy",
            "help returning customers discover a new option",
            "make the first purchase feel low risk",
            "share a clear and memorable launch message",
            "invite people to try a short demonstration",
        ),
        "message": (
            "small changes can make routines easier",
            "useful design should be accessible to everyone",
            "local participation creates lasting value",
            "quality can be simple and practical",
            "learning is better when it feels welcoming",
            "repair and reuse are worth celebrating",
        ),
        "tone": ("friendly and direct", "optimistic but understated", "informative and reassuring", "playful without slang"),
        "channel": ("a short email sequence", "a local poster and social post", "a landing page", "a community newsletter"),
        "budget": ("a modest community budget", "a small launch budget", "organic outreach only", "a limited paid-social test"),
    },
    "research_framing": {
        "idea": (
            "how public libraries support digital confidence",
            "the effect of short breaks on focused work",
            "ways community gardens encourage participation",
            "how people learn unfamiliar software",
            "the accessibility of transit information",
            "how households decide to repair appliances",
            "the role of reminders in building routines",
            "how small teams share operational knowledge",
            "the use of captions in short learning videos",
            "how first-time visitors navigate museums",
            "factors affecting reusable packaging adoption",
            "how people evaluate local information online",
            "the impact of clear forms on service completion",
            "how remote teams handle handoffs",
            "the role of visual feedback in beginner tools",
            "barriers to joining neighborhood activities",
        ),
        "population": (
            "adult first-time users",
            "participants in a small local program",
            "students in an introductory course",
            "staff at community organizations",
            "people using public transit",
            "households in mixed urban neighborhoods",
            "remote workers in small teams",
            "visitors with varied accessibility needs",
        ),
        "goal": (
            "identify practical barriers and helpful supports",
            "compare experiences across different user groups",
            "understand which parts of the process cause friction",
            "summarize changes that could improve participation",
            "measure whether guidance improves task completion",
            "describe how users make decisions over time",
            "develop a focused question for a small pilot study",
            "find gaps that merit a larger follow-up study",
        ),
        "method": ("short interviews and a small diary study", "a survey followed by usability sessions", "a mixed-method pilot", "a review of anonymized service records"),
        "setting": ("one metropolitan region", "a university program", "several community centers", "a remote-work setting"),
        "evaluation": ("task completion and participant feedback", "recurring themes and confidence ratings", "accessibility observations and completion time", "a preregistered comparison with clear limitations"),
    },
    "generic": {
        "idea": (
            "a practical guide for organizing a shared workspace",
            "a short workshop about everyday digital safety",
            "a checklist for planning a neighborhood event",
            "a simple way to explain a new process",
            "a beginner activity for learning basic design",
            "a resource for comparing local service options",
            "a reusable template for project handoffs",
            "a concise introduction to home energy saving",
            "a plan for a small community showcase",
            "a friendly guide to maintaining a bicycle",
            "a set of prompts for a reflective journal",
            "a straightforward overview of meal preparation",
            "a starter kit for a creative group",
            "a clear process for collecting feedback",
            "a lightweight personal learning plan",
            "a family activity for exploring local nature",
        ),
        "audience": (
            "someone with no prior experience",
            "a busy household",
            "a small community group",
            "people with limited time",
            "a mixed-age audience",
            "a first-time participant",
            "a small team",
            "people who prefer clear instructions",
        ),
        "goal": (
            "make the next steps easy to understand",
            "help people get started with confidence",
            "keep the process useful and manageable",
            "present the key choices without jargon",
            "make the result easy to adapt",
            "encourage steady progress",
            "explain trade-offs in a balanced way",
            "support a clear decision",
        ),
        "detail": (
            "a short sequence of practical actions",
            "examples that feel realistic",
            "a concise summary and a few options",
            "plain language and clear headings",
            "a simple way to adapt the result",
            "a quick check for common pitfalls",
        ),
        "format": ("a one-page guide", "a short checklist", "a step-by-step plan", "a concise comparison table"),
        "constraint": ("keep the language accessible", "avoid unnecessary jargon", "make the steps easy to scan", "include low-cost options"),
    },
}

def load_enabled_domains(schema_path: Path = SCHEMA_PATH) -> list[str]:
    schema_pack = json.loads(schema_path.read_text(encoding="utf-8"))
    return [
        domain_id
        for domain_id, domain in schema_pack["domains"].items()
        if domain.get("enabled") is True
    ]


def normalize_prompt(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text)
    normalized = normalized.encode("utf-8", "replace").decode("utf-8")
    return " ".join(normalized.casefold().split())


def prompt_ngrams(text: str, size: int = 3) -> set[str]:
    tokens = normalize_prompt(text).split()
    if len(tokens) < size:
        return {" ".join(tokens)} if tokens else set()
    return {" ".join(tokens[index : index + size]) for index in range(len(tokens) - size + 1)}


def ngram_similarity(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def scrub_pii(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).encode("utf-8", "replace").decode("utf-8")
    text = EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    text = API_KEY_RE.sub("[REDACTED_SECRET]", text)

    def redact_phone(match: re.Match[str]) -> str:
        digit_count = sum(character.isdigit() for character in match.group())
        return "[REDACTED_PHONE]" if 9 <= digit_count <= 15 else match.group()

    text = PHONE_RE.sub(redact_phone, text)
    return USERNAME_RE.sub("[REDACTED_USERNAME]", text)


def _stable_id(source_id: str, prompt: str) -> str:
    digest = hashlib.sha256(f"{source_id}\0{normalize_prompt(prompt)}".encode("utf-8")).hexdigest()
    return f"p_{digest[:20]}"


def _format_prompt(
    domain_id: str,
    fields: dict[str, tuple[str, ...]],
    index: int,
    rng: random.Random,
) -> tuple[str, bool, str]:
    intro = rng.choice(INTRODUCTIONS)
    idea = rng.choice(fields["idea"])
    ambiguous = index % 2 == 0
    family = f"{domain_id}:{'ambiguous' if ambiguous else 'specified'}:{index % 4}"

    if domain_id == "creative_concept":
        audience = rng.choice(fields["audience"])
        goal = rng.choice(fields["goal"])
        feature = rng.choice(fields["feature"])
        prompt = rng.choice(PROMPT_FRAMES[domain_id]).format(
            intro=intro, idea=idea, audience=audience, goal=goal, feature=feature
        )
        if not ambiguous:
            platform = rng.choice(fields["platform"])
            engine = rng.choice(fields["engine"])
            style = rng.choice(fields["style"])
            scope = rng.choice(fields["scope"])
            prompt += f" Target {platform} using {engine}, with a {style} direction and {scope}."
    elif domain_id == "software_requirements":
        users = rng.choice(fields["users"])
        goal = rng.choice(fields["goal"])
        capability = rng.choice(fields["capability"])
        prompt = rng.choice(PROMPT_FRAMES[domain_id]).format(
            intro=intro, idea=idea, users=users, goal=goal, capability=capability
        )
        if not ambiguous:
            prompt += (
                f" Preferred stack: {rng.choice(fields['stack'])}; "
                f"expected scale: {rng.choice(fields['scale'])}; "
                f"key constraint: {rng.choice(fields['constraint'])}."
            )
    elif domain_id == "marketing_content":
        audience = rng.choice(fields["audience"])
        goal = rng.choice(fields["goal"])
        message = rng.choice(fields["message"])
        prompt = rng.choice(PROMPT_FRAMES[domain_id]).format(
            intro=intro, idea=idea, audience=audience, goal=goal, message=message
        )
        if not ambiguous:
            prompt += (
                f" Use a {rng.choice(fields['tone'])} tone "
                f"for {rng.choice(fields['channel'])}, "
                f"within {rng.choice(fields['budget'])}."
            )
    elif domain_id == "research_framing":
        population = rng.choice(fields["population"])
        goal = rng.choice(fields["goal"])
        prompt = rng.choice(PROMPT_FRAMES[domain_id]).format(
            intro=intro, idea=idea, population=population, goal=goal
        )
        if not ambiguous:
            prompt += (
                f" Use {rng.choice(fields['method'])} "
                f"in {rng.choice(fields['setting'])}, "
                f"evaluated through {rng.choice(fields['evaluation'])}."
            )
    elif domain_id == "generic":
        audience = rng.choice(fields["audience"])
        goal = rng.choice(fields["goal"])
        detail = rng.choice(fields["detail"])
        prompt = rng.choice(PROMPT_FRAMES[domain_id]).format(
            intro=intro, idea=idea, audience=audience, goal=goal, detail=detail
        )
        if not ambiguous:
            prompt += (
                f" Present it as {rng.choice(fields['format'])}; "
                f"{rng.choice(fields['constraint'])}."
            )
    else:
        raise ValueError(f"No original prompt templates are defined for enabled domain {domain_id!r}")

    return prompt, ambiguous, family


def generate_synthetic_records(
    domains: Iterable[str], per_domain: int = 1600, seed: int = 20261216
) -> list[dict[str, Any]]:
    if per_domain < 1:
        raise ValueError("per_domain must be positive")
    records: list[dict[str, Any]] = []
    for domain_index, domain_id in enumerate(sorted(domains)):
        if domain_id not in DOMAIN_CONTENT:
            raise ValueError(f"No templates are defined for enabled domain {domain_id!r}")
        rng = random.Random(seed + domain_index)
        for index in range(per_domain):
            prompt, ambiguous, family = _format_prompt(
                domain_id, DOMAIN_CONTENT[domain_id], index, rng
            )
            source_id = "eskay_synthetic_prompts_v1"
            records.append(
                {
                    "id": _stable_id(source_id, prompt),
                    "raw_input": prompt,
                    "domain_id": domain_id,
                    "is_ambiguous": ambiguous,
                    "source_id": source_id,
                    "source_type": "original_synthetic",
                    "license": "CC0-1.0",
                    "template_family": family,
                }
            )
    return records


def balance_domain_counts(
    records: Iterable[dict[str, Any]],
    enabled_domains: set[str],
    minimum_per_domain: int = 1500,
    seed: int = 20261216,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    by_domain = {domain_id: [] for domain_id in enabled_domains}
    for row in records:
        by_domain[row["domain_id"]].append(row)

    counts = {domain_id: len(rows) for domain_id, rows in by_domain.items()}
    missing = [domain_id for domain_id, count in counts.items() if count < minimum_per_domain]
    if missing:
        details = ", ".join(f"{domain_id}={counts[domain_id]}" for domain_id in sorted(missing))
        raise ValueError(f"Domains below the minimum of {minimum_per_domain} cleaned examples: {details}")

    balanced_capacities = {
        domain_id: 2 * min(
            sum(row["is_ambiguous"] == label for row in rows)
            for label in (False, True)
        )
        for domain_id, rows in by_domain.items()
    }
    quota = min(balanced_capacities.values())
    quota -= quota % 2
    if quota < 2:
        raise ValueError("No balanced corpus can be formed; each domain needs both ambiguity labels")
    balanced: list[dict[str, Any]] = []
    for offset, domain_id in enumerate(sorted(enabled_domains)):
        grouped = {False: [], True: []}
        for row in by_domain[domain_id]:
            grouped[row["is_ambiguous"]].append(row)
        class_quota = quota // 2
        if min(len(grouped[False]), len(grouped[True])) < class_quota:
            raise ValueError(f"Domain {domain_id!r} cannot meet a balanced ambiguity-label quota")
        rng = random.Random(seed + offset)
        for rows in grouped.values():
            rng.shuffle(rows)
            balanced.extend(rows[:class_quota])
    return balanced, {domain_id: quota for domain_id in sorted(enabled_domains)}


def _near_duplicate(left: set[str], right: set[str], threshold: int = NEAR_DUPLICATE_THRESHOLD) -> bool:
    return ngram_similarity(left, right) * 100 >= threshold


def clean_records(
    records: Iterable[dict[str, Any]], enabled_domains: set[str], max_chars: int = MAX_INPUT_CHARS
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    cleaned: list[dict[str, Any]] = []
    seen_exact: set[str] = set()
    counts: Counter[str] = Counter()
    accepted_ngrams: list[set[str]] = []
    ngram_index: dict[str, set[int]] = {}

    for record in records:
        counts["input"] += 1
        source_id = str(record.get("source_id", "")).strip()
        license_name = str(record.get("license", "")).strip()
        domain_id = str(record.get("domain_id", "")).strip()
        prompt_value = record.get("raw_input", record.get("prompt", ""))
        if not isinstance(prompt_value, str):
            counts["rejected_invalid_prompt"] += 1
            continue
        prompt = scrub_pii(prompt_value).strip()
        normalized = normalize_prompt(prompt)
        if not source_id or not license_name or domain_id not in enabled_domains:
            counts["rejected_missing_metadata"] += 1
            continue
        if not isinstance(record.get("is_ambiguous"), bool):
            counts["rejected_missing_ambiguity_label"] += 1
            continue
        if not normalized:
            counts["rejected_empty"] += 1
            continue
        if len(prompt) > max_chars:
            counts["rejected_too_long"] += 1
            continue
        if normalized in seen_exact:
            counts["rejected_exact_duplicate"] += 1
            continue
        grams = prompt_ngrams(prompt)
        candidates: set[int] = set()
        # At Jaccard >=80%, every 20%+1 probe subset shares a trigram with a near-duplicate.
        probe_count = min(len(grams), len(grams) // 5 + 1)
        for gram in sorted(grams, key=lambda item: len(ngram_index.get(item, ())))[:probe_count]:
            candidates.update(ngram_index.get(gram, ()))
        if any(
            4 * len(grams) <= 5 * len(accepted_ngrams[index])
            and 4 * len(accepted_ngrams[index]) <= 5 * len(grams)
            and _near_duplicate(grams, accepted_ngrams[index])
            for index in candidates
        ):
            counts["rejected_near_duplicate"] += 1
            continue

        seen_exact.add(normalized)
        accepted_index = len(accepted_ngrams)
        accepted_ngrams.append(grams)
        for gram in grams:
            ngram_index.setdefault(gram, set()).add(accepted_index)
        cleaned_row = dict(record)
        cleaned_row.update(
            {
                "id": str(record.get("id") or _stable_id(source_id, prompt)),
                "raw_input": prompt,
                "domain_id": domain_id,
                "source_id": source_id,
                "source_type": str(record.get("source_type", "licensed_external")),
                "license": license_name,
            }
        )
        cleaned_row.pop("prompt", None)
        cleaned.append(cleaned_row)
        counts["accepted"] += 1
    return cleaned, dict(counts)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    records = []
    with path.open("rb") as stream:
        for line_number, raw_line in enumerate(stream, start=1):
            try:
                line = raw_line.decode("utf-8", errors="replace")
                if not line.strip():
                    continue
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON in {path} line {line_number}: {exc}") from exc
            if not isinstance(record, dict):
                raise ValueError(f"Expected a JSON object in {path} line {line_number}")
            records.append(record)
    return records


def write_jsonl(path: Path, records: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        for record in records:
            stream.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def write_sources_manifest(path: Path, records: list[dict[str, Any]], stats: dict[str, int]) -> None:
    grouped: dict[str, dict[str, Any]] = {}
    for row in records:
        source_id = row["source_id"]
        source_type = row["source_type"]
        default_description = (
            "Original examples generated from first-party Eskay templates; no third-party text included."
            if source_type == "original_synthetic"
            else "Contributor-supplied source with an explicitly declared license; review source metadata before use."
        )
        source_details = {
            "source_id": source_id,
            "source_type": source_type,
            "license": row["license"],
            "source_url": row.get("source_url"),
            "attribution": row.get("attribution"),
            "description": row.get("source_description", default_description),
            "record_count": 0,
            "domain_counts": {},
        }
        item = grouped.setdefault(source_id, source_details)
        for field in ("source_type", "license", "source_url", "attribution"):
            if item[field] != source_details[field]:
                raise ValueError(f"Inconsistent {field} metadata for source_id {source_id!r}")
        item["record_count"] += 1
        item["domain_counts"][row["domain_id"]] = item["domain_counts"].get(row["domain_id"], 0) + 1
    payload = {
        "manifest_version": "1.0.0",
        "generated_by": "ml/scripts/collect_corpus.py",
        "privacy": "Emails, phone numbers, usernames, and recognized API tokens are redacted before output.",
        "collection_stats": stats,
        "sources": sorted(grouped.values(), key=lambda item: item["source_id"]),
        "source_policy": "Every input requires a source_id and explicit license metadata; the pipeline does not verify license terms.",
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, action="append", default=[], help="Input JSONL (repeatable)")
    parser.add_argument(
        "--generate-per-domain",
        type=int,
        default=0,
        help="Generate this many original examples per enabled schema domain (use 2100 for the 10,500-record target)",
    )
    parser.add_argument("--minimum-per-domain", type=int, default=1500)
    parser.add_argument("--seed", type=int, default=20261216)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--schema", type=Path, default=SCHEMA_PATH)
    parser.add_argument("--max-chars", type=int, default=MAX_INPUT_CHARS)
    args = parser.parse_args()

    enabled_domains = set(load_enabled_domains(args.schema))
    records: list[dict[str, Any]] = []
    if args.generate_per_domain:
        records.extend(generate_synthetic_records(enabled_domains, args.generate_per_domain, args.seed))
    for source_path in args.input:
        records.extend(read_jsonl(source_path))
    if not records:
        parser.error("Provide --input and/or a positive --generate-per-domain value")

    cleaned, stats = clean_records(records, enabled_domains, args.max_chars)
    if not cleaned:
        raise SystemExit("No usable corpus records remained after validation and filtering")
    cleaned, balanced_counts = balance_domain_counts(
        cleaned, enabled_domains, args.minimum_per_domain, args.seed
    )
    stats["accepted_before_domain_balance"] = stats["accepted"]
    stats["accepted"] = len(cleaned)
    stats["dropped_for_domain_balance"] = stats["accepted_before_domain_balance"] - len(cleaned)
    write_jsonl(args.output, cleaned)
    write_sources_manifest(args.manifest, cleaned, stats)
    print(
        json.dumps(
            {
                "output": str(args.output),
                "records": len(cleaned),
                "domains": balanced_counts,
                "stats": stats,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
