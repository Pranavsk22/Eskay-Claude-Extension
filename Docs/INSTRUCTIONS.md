# Coding Agent Execution & GitHub Workflow Instructions (`Eskay v3`)

> **Mandatory Entry Point for Every AI Coding Agent:** Read this entire file before executing any work on **Eskay v3**. Every contributor (**Pranav**, **Sandosh**, **Hitesh**) runs an AI coding agent on their own laptop. Following these rules strictly prevents broken builds, duplicate effort, and Git merge conflicts.

---

## 1. Authoritative Context & Product Direction

1. **Read These Documents First (in order):**
   - [`Docs/Eskay_Major_Project_Plan_v3.md`](./Eskay_Major_Project_Plan_v3.md) — Architecture, methodology, phases, and hypotheses.
   - [`Docs/Eskay_Major_Project_SRS.md`](./Eskay_Major_Project_SRS.md) — Functional (`FR-*`) and Non-Functional (`NFR-*`) software requirements.
   - [`Docs/TASK_LIST.md`](./TASK_LIST.md) — Completed work and the sequential Jira-style ticket queue (`ESK-001` through `ESK-023`).
   - [`Docs/INSTRUCTIONS.md`](./INSTRUCTIONS.md) — This workflow specification.
2. **Product & Patent Focus (NOT a Research Paper):**
   - Eskay v3 is being built as a **commercial-grade, patentable software product**.
   - Empirical evaluation tasks (`ESK-020`–`ESK-021`) MUST still be executed rigorously because they prove product efficacy, satisfy the Major Project defense, and provide quantitative evidence for patent claims — **not** for academic paper publication.
3. **Hard Privacy & Security Rules (`SRS §5.2`, `FR-EVL-4`):**
   - Never commit `.env` files, Anthropic API keys, OpenAI/downstream API keys, or personal tokens.
   - Never ship `ml/`, `eval/`, or `test/` inside the production browser extension (`eskay.zip`).
   - Never send raw user prompts off-device in default mode (`NFR-SEC-1`).

---

## 2. Team & Branch Mapping

Each team member works **exclusively** on their own dedicated Git branch:

| Team Member | Git Branch | Laptop / Environment | Primary Responsibility |
|---|---|---|---|
| **Pranav** | `pranav` | Windows Laptop | Schema/contract freeze (`ESK-001`–`ESK-002`), offline evaluation & patent/defense package (`ESK-020`–`ESK-023`) |
| **Sandosh** | `sandosh` | MacBook M5 Pro (`mps` Apple Silicon) | Data curation, Claude teacher distillation, backbone benchmarking, student fine-tuning, constrained decoding spec, ONNX & INT8 export (`ESK-003`–`ESK-010`) |
| **Hitesh** | `hitesh` | Development Laptop | MV3 side-panel/popup extension, UI, Ambiguity Gate flow, `onnxruntime-web`, JS constrained decoding, personalization, Full-Power fallback, QA & packaging (`ESK-011`–`ESK-019`) |

### Non-Negotiable GitHub Rules
1. **NEVER push directly to `main`.** (`git push origin main` is strictly forbidden.)
2. **NEVER merge your own Pull Request immediately into `main`.** Always create a Pull Request targeting `main` and wait for review/approval before merging.
3. **ALWAYS pull and merge the latest `main` BEFORE starting any ticket** and **AGAIN right before pushing** to ensure zero merge conflicts.

---

## 3. Step-by-Step Ticket Execution Lifecycle

Follow these **6 phases** in exact order for every single ticket:

### Phase A — Pre-Work Identity, Git Config & `main` Sync (MANDATORY BEFORE ANY CODING)
1. **Identify the active team member** (`Pranav`, `Sandosh`, or `Hitesh`) for this laptop/session. If unclear from the user's prompt, ask the user before writing any code.
2. **Verify Git Author Identity (`user.name` & `user.email`) BEFORE committing:**
   - GitHub links commits to a profile and DP strictly via a **verified email** on that GitHub account.
   - Run `git config user.name` and `git config user.email`. If unset, placeholder, or not matching the user's real GitHub username and verified GitHub email (or `<id>+<username>@users.noreply.github.com`), ask the user for their GitHub username and verified GitHub email and set both locally/globally (`git config user.name "<GitHubUsername>"` and `git config user.email "<VerifiedGitHubEmail>"`) before committing.
3. **Check `git status`** to verify there are no uncommitted leftover edits from an unrelated task.
4. **Pull latest `main` and sync your dedicated branch** BEFORE reading/editing code:

**macOS / Linux (`zsh` / `bash` — Sandosh):**
```bash
# Replace <branch> with: pranav | sandosh | hitesh
git fetch origin
git checkout main
git pull origin main
if git show-ref --verify --quiet refs/heads/<branch>; then
  git checkout <branch>
  git merge origin/main
else
  git checkout -b <branch> origin/main
fi
```

**Windows PowerShell 5.1 (Pranav / Hitesh):**
```powershell
# Replace <branch> with: pranav | sandosh | hitesh
git fetch origin
git checkout main
git pull origin main
git show-ref --verify --quiet refs/heads/<branch>
if ($LASTEXITCODE -eq 0) {
  git checkout <branch>
  git merge origin/main
} else {
  git checkout -b <branch> origin/main
}
```
> If merging `origin/main` produces any conflict, resolve it cleanly and notify the user before starting the new ticket.

---

### Phase B — Ticket Selection & Dependency Check
1. Open [`Docs/TASK_LIST.md`](./TASK_LIST.md) and inspect Section 2 (Sequential Pending Ticket Queue).
2. Find the **first incomplete ticket** (`TODO` or `IN PROGRESS`):
   - **Check Assignee:** Verify the ticket is assigned to the active user (`Pranav`, `Sandosh`, or `Hitesh`).
   - **Check Dependencies:** Verify all tickets listed under `Depends On` are already merged into `main` (`DONE`).
   - **What if the next sequential ticket belongs to a teammate?**
     - Normally: **STOP** and inform the user who holds the blocking/next ticket.
     - Exception (Parallel Fast-Track): Hitesh may work on `ESK-011`, `ESK-012`, `ESK-013`, `ESK-016` using the frozen contract & `mockInferenceAdapter.js` once `ESK-002` is `DONE` on `main`, if the user explicitly confirms starting the parallel track.
3. Read the entire ticket specification in `Docs/TASK_LIST.md`:
   - User Story
   - Detailed Requirements & Traceability (`FR-*`, `NFR-*`)
   - Subtasks
   - Acceptance Criteria
   - Edge Cases
   - Test Cases
   - Definition of Done (DoD)
4. Update the ticket status in `Docs/TASK_LIST.md` (queue table + ticket header) to `IN PROGRESS`.

---

### Phase C — Implementation & Hardware-Specific Guidelines
- **For Sandosh (MacBook M5 Pro):**
  - Verify Apple Silicon acceleration before heavy training scripts (`torch.backends.mps.is_available() == True`).
  - Keep scripts portable (`device = "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"`).
  - Always load `ANTHROPIC_API_KEY` from `.env` (never hardcode keys). Run pilot batches (`--limit`) before full-scale paid runs and confirm budget with Sandosh/Pranav before executing full-corpus API distillation.
  - Ensure `test_frozen.jsonl` is **never** used during training, hyperparameter tuning, or threshold calibration.
- **For Hitesh (Extension Development):**
  - Keep `eskay/manifest.json` MV3-compliant with `'wasm-unsafe-eval'` for local WASM and zero external CDN fetches in default mode.
  - Ensure no `ml/` or `eval/` code is imported by or packaged into production extension scripts (`FR-EVL-4`).
  - Dispose `ort.Tensor` allocations cleanly to prevent browser memory leaks across repeated expansions.
- **For Pranav (Schemas, Evaluation & Patent):**
  - Ensure the downstream evaluation target LLM in `eval/` is **strictly distinct** from the Claude teacher model to prevent self-preference bias (`Plan §11.1`, `SRS §8.2`).
  - Keep `eval/` blinded against condition labels (`raw`, `teacher`, `student`) before sending outputs to raters.

---

### Phase D — Testing & Verification (Must Pass Before Pushing)
1. Implement automated tests covering **every** Test Case and Edge Case listed in the ticket.
2. Run **all** relevant test suites **after your final code edit** (including existing regression tests if shared files were modified):
   - Python ML/eval tests: `pytest ...`
   - Node JS unit/integration tests: `node test/...`
   - Browser extension load / offline test where applicable.
3. Never claim a test passed unless you ran it after the final edit and directly observed all assertions pass without skipped or weakened assertions.
4. Walk through every item in the ticket's **Definition of Done (DoD)** and verify 100% completion.

---

### Phase E — Update `TASK_LIST.md` & Docs, Sync with `main`, Push Branch & Open PR
> **Important:** `Docs/` is tracked in Git (not gitignored). Always include your updated `Docs/TASK_LIST.md` and any updated spec/architecture Markdown files in your PR commit so teammates pulling `main` always receive the latest docs and completed task status.

1. Update [`Docs/TASK_LIST.md`](./TASK_LIST.md) (and any relevant docs in `Docs/`):
   - Mark all subtasks (`- [x]`) and DoD checkboxes (`- [x]`) for the completed ticket.
   - Update the status in both the Section 2 queue table and the ticket header to `PR OPEN` (or `DONE (PR pending merge)`).
2. Verify `git status` shows your updated `Docs/TASK_LIST.md` and code changes (never leave `Docs/` changes untracked or local-only).
3. Re-run tests quickly if any test files or synced configs changed.
4. **Check for merge conflicts with `main` BEFORE pushing:**
   ```bash
   git fetch origin
   git merge origin/main
   ```
   - If merge conflicts occur, resolve them carefully (keeping both teammates' completed checkmarks in `Docs/TASK_LIST.md` if concurrent PRs touched adjacent rows!), re-run tests, and commit the merge resolution.
5. **Commit & Push ONLY to the assignee's branch** (replace `<branch>` with `pranav`, `sandosh`, or `hitesh`):
   ```bash
   git add -A
   git commit -m "feat(<TICKET-ID>): <concise summary of completed ticket>"
   git push -u origin <branch>
   ```
   > **Check:** Confirm you are NOT on `main` (`git branch --show-current` must print `pranav`, `sandosh`, or `hitesh`).
5. **Create a Pull Request to `main` (DO NOT MERGE IT YOURSELF):**
   - If GitHub CLI (`gh`) is installed and authenticated:
     ```bash
     gh pr create --base main --head <branch> --title "<TICKET-ID>: <Ticket Title>" --body "Summary of changes, test results observed, and DoD verification."
     ```
   - If `gh` CLI is not available or unauthenticated, tell the user the branch is pushed and provide the exact PR comparison link (`https://github.com/Pranavsk22/Eskay-Claude-Extension/compare/main...<branch>?expand=1`).
   - **Also fill in the PR reference** in `Docs/TASK_LIST.md` if applicable, or keep it clean for review.
   - **Never merge directly into `main`** — wait for team review/approval and GitHub PR merge!

---

### Phase F — Post-Completion Notification & Next-Ticket Handoff (MANDATORY)
Once the ticket is complete, tests pass, code is pushed to `<branch>`, and the PR targeting `main` is created, send a clear update to the user containing:

1. **Completed Ticket Summary:**
   - Ticket ID & Title (`ESK-XXX`)
   - Files created/modified
   - Exact test commands run and observed pass counts
   - Branch pushed (`pranav` / `sandosh` / `hitesh`) + Pull Request link/status (confirming zero conflicts with `main` and **not** merged straight to `main`)
2. **Next Sequential Ticket Announcement:**
   Look at the immediate next pending ticket in [`Docs/TASK_LIST.md`](./TASK_LIST.md) (`ESK-YYY`):
   - **Case 1 — Next ticket is assigned to the SAME person:**
     - Inform the user: *"Next sequential ticket is `ESK-YYY` (`<Title>`), also assigned to `<Name>`."*
     - **CRITICAL SYNC RULE:** **Always pull from `main` (Phase A: `git fetch origin`, `git checkout main`, `git pull origin main`, and `git merge origin/main` into `<branch>`) BEFORE starting any next coding task.** Wait for the current PR to merge into `main` first (recommended so PRs stay single-ticket and `main` stays authoritative), then pull `main` and begin `ESK-YYY` — never start a new coding ticket without pulling `main` first unless the user explicitly instructs stacking on `<branch>`.
   - **Case 2 — Next ticket is assigned to a DIFFERENT person:**
     - Inform the user clearly: *"Next sequential ticket is `ESK-YYY` (`<Title>`), which is assigned to `<Other Teammate>`. Please review/merge PR for `ESK-XXX` into `main` so `<Other Teammate>` can pull `main` and begin `ESK-YYY` on their laptop."*
     - Do **not** start coding another teammate's ticket unless the user explicitly overrides and reassigns it.

---

## 4. Quick Checklist for Coding Agents

Before replying "done" on any ticket, verify every box:
- [ ] Verified `git config user.name` & `git config user.email` match the teammate's GitHub username and verified GitHub email.
- [ ] Pulled latest `origin/main` and merged into `<branch>` BEFORE starting work.
- [ ] All subtasks, Acceptance Criteria, Edge Cases, and Test Cases for `ESK-XXX` satisfied.
- [ ] All tests executed **after final edit** and 100% passing (no skipped/faked tests).
- [ ] `Docs/TASK_LIST.md` checkboxes and status updated.
- [ ] Merged latest `origin/main` into `<branch>` AFTER finishing edits — **0 merge conflicts**.
- [ ] Pushed ONLY to `pranav`, `sandosh`, or `hitesh` (NEVER `main`).
- [ ] Pull Request to `main` created (and NOT merged directly into `main`).
- [ ] Informed user of PR status + exact **next sequential ticket** (`ESK-YYY`) and **its assignee** (continuing if same person, notifying for handoff if different person).

---

## 5. Ready-to-Use Starter Prompts for Team Coding Agents

Copy and paste the appropriate prompt below into the coding agent on each teammate's laptop after cloning/opening the repository:

### Prompt for Sandosh (MacBook M5 Pro — Model Distillation, Fine-Tuning & ONNX)
```text
I am Sandosh, working on my MacBook M5 Pro on the `sandosh` branch of the Eskay project.

Before writing any code, read these files completely:
1. Docs/INSTRUCTIONS.md
2. Docs/Eskay_Major_Project_Plan_v3.md
3. Docs/Eskay_Major_Project_SRS.md
4. Docs/TASK_LIST.md

Follow every rule in Docs/INSTRUCTIONS.md strictly:
- FIRST verify my Git identity (`git config user.name` and `git config user.email`). Ask me to confirm my exact GitHub username and verified GitHub email (or update local/global git config if unset or mismatched) so every commit displays my GitHub username and profile picture (DP) properly.
- Next, run `git fetch origin`, pull `main`, checkout `sandosh` (tracking `origin/sandosh`), and merge `origin/main` into `sandosh` BEFORE starting any coding task (and repeat this pull-from-main sync before EVERY subsequent ticket too).
- Inspect Docs/TASK_LIST.md to verify which tickets are assigned to Sandosh and check whether their `Depends On` prerequisite tickets (such as ESK-001 and ESK-002) are marked DONE/merged on `main`. If a prerequisite ticket is still pending on Pranav's side, tell me immediately instead of starting blocked work.
- Once unblocked, pick up my next pending sequential ticket in Docs/TASK_LIST.md, implement all subtasks, satisfy all Acceptance Criteria and Edge Cases, write and run all Test Cases (using Apple Silicon MPS where applicable), and verify every Definition of Done item.
- Update Docs/TASK_LIST.md (mark subtasks `[x]`, DoD `[x]`, and status `PR OPEN`), merge `origin/main` into `sandosh` to ensure zero merge conflicts, commit and push ONLY to `origin/sandosh` (NEVER push or merge directly to `main`), and create/provide the Pull Request to `main`.
- Afterward, tell me the test results, PR status, and what the next sequential ticket in Docs/TASK_LIST.md is (and who it is assigned to).
```

### Prompt for Hitesh (Development Laptop — Extension v3, ORT Web, Personalization & Packaging)
```text
I am Hitesh, working on my development laptop on the `hitesh` branch of the Eskay project.

Before writing any code, read these files completely:
1. Docs/INSTRUCTIONS.md
2. Docs/Eskay_Major_Project_Plan_v3.md
3. Docs/Eskay_Major_Project_SRS.md
4. Docs/TASK_LIST.md

Follow every rule in Docs/INSTRUCTIONS.md strictly:
- FIRST verify my Git identity (`git config user.name` and `git config user.email`). Ask me to confirm my exact GitHub username and verified GitHub email (or update local/global git config if unset or mismatched) so every commit displays my GitHub username and profile picture (DP) properly.
- Next, run `git fetch origin`, pull `main`, checkout `hitesh` (tracking `origin/hitesh`), and merge `origin/main` into `hitesh` BEFORE starting any coding task (and repeat this pull-from-main sync before EVERY subsequent ticket too).
- Inspect Docs/TASK_LIST.md to check my assigned tickets (`ESK-011` through `ESK-019`) and their `Depends On` prerequisites.
  - Note: Once `ESK-002` is DONE/merged on `main`, ask me if I want to start the Parallel Fast-Track (`ESK-011`–`ESK-013`, `ESK-016` using `mockInferenceAdapter.js`) immediately, or wait for Sandosh's `ESK-010` ONNX bundle before `ESK-014`–`ESK-015`. If `ESK-002` itself is not yet merged on `main`, tell me immediately before coding.
- Pick up my next unblocked sequential ticket, implement all subtasks, satisfy all Acceptance Criteria and Edge Cases, write and run all Test Cases, and verify every Definition of Done item.
- Update Docs/TASK_LIST.md (mark subtasks `[x]`, DoD `[x]`, and status `PR OPEN`), merge `origin/main` into `hitesh` to ensure zero merge conflicts, commit and push ONLY to `origin/hitesh` (NEVER push or merge directly to `main`), and create/provide the Pull Request to `main`.
- Afterward, tell me the test results, PR status, and what the next sequential ticket in Docs/TASK_LIST.md is (and who it is assigned to).
```
