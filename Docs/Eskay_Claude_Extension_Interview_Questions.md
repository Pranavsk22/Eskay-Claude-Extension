# Project: Eskay: Claude Web Extension
> **Scope Note:** These interview questions cover the **Eskay v1** Claude.ai browser extension baseline implemented in `eskay/`. For the active **Eskay v3** patentable product specification (Distilled, On-Device Prompt Expansion with an Ask-or-Expand Gate), see [`Docs/Eskay_Major_Project_Plan_v3.md`](./Eskay_Major_Project_Plan_v3.md) and [`Docs/Eskay_Major_Project_SRS.md`](./Eskay_Major_Project_SRS.md).

**Period:** May 2026 – Present | **Repo:** github.com/Pranavsk22/Eskay-Claude-Extension

## Resume snapshot
- Zero-backend Chrome extension, JavaScript, vector embeddings, IndexedDB, LLMs.
- Regex-based intent/domain classifier routes prompts to 72 expert personas for context-aware rewriting. Labeled test harness holds 90% classification accuracy.
- Replaced one-shot markdown export with persistent retrieval-based memory: schema-validated records in IndexedDB, cosine similarity retrieval, near-duplicate consolidation, evaluated with a LongMemEval-style benchmark.

## Fill in from the codebase
### 1. Problem and motivation
(What problem on claude.ai does this solve? Who is it for? What did you do before it existed?)
### 2. Tech stack (with versions) and why each was chosen
### 3. Architecture (manifest version, content script, service worker, popup, storage, data flow of a single prompt)
### 4. Features implemented (list each, with file paths)
### 5. Hard problems: what went wrong and how I fixed it
(Format: Problem → Cause → Fix → Result. Mine git history.)
### 6. Metrics and how they were measured
(90% accuracy: test set size, per-class results, how labeled. Memory benchmark: what was measured, baseline, result.)
### 7. Limitations and what I'd do next
### 8. Keywords for company matching
(Domains, problem types, technologies, 10-15 terms.)

## Recruiter questions to answer
1. Why a regex/rule-based classifier instead of an ML or LLM classifier? What are the tradeoffs, and where does it fail?
2. How was the 90% measured? Size and construction of the test set, who labeled it, confusion between classes, any overfitting to your own test cases?
3. How are the 72 personas defined, stored, and selected? What happens on ambiguous or multi-intent prompts?
4. How does a zero-backend extension hook into the Claude web UI (DOM injection, observers)? What breaks when the UI changes, and how did you handle that?
5. Where do embeddings come from (model, runs in-browser or API, dimension, size, latency)? Any cost or privacy consideration?
6. What is the IndexedDB schema? How is schema validation enforced, and how do you handle migrations?
7. How does retrieval work: brute-force cosine, top-k, thresholds? What happens at 10k+ memories?
8. How does near-duplicate consolidation work (threshold, merge rule)? Any case where it merged things it shouldn't have?
9. What is the LongMemEval-style benchmark you built: which question types, how many, metrics, results versus no-memory baseline?
10. Manifest V3 constraints (service worker lifecycle, permissions) you ran into?
11. Does the project include prompt compression / token reduction? If so, how is it done and what saving did you measure?
12. What was the single hardest bug and what did it teach you?
