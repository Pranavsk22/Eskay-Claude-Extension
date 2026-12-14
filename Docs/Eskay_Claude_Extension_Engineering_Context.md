# Eskay: Claude Web Extension — Engineering Context & Technical Reference

> **Scope Note:** Sections 1–6 document the **implemented Eskay v1 baseline extension** (`eskay/`). For the active **Eskay v3** patentable product specification (Distilled, On-Device Prompt Expansion with an Ask-or-Expand Gate), see [`Docs/Eskay_Major_Project_Plan_v3.md`](./Eskay_Major_Project_Plan_v3.md), [`Docs/Eskay_Major_Project_SRS.md`](./Eskay_Major_Project_SRS.md), and Section 7 below.

**Period:** May 2026 – Present | **Repo:** [github.com/Pranavsk22/Eskay-Claude-Extension](https://github.com/Pranavsk22/Eskay-Claude-Extension)

---

## Resume snapshot
- Zero-backend Chrome/Edge extension, JavaScript, vector embeddings, IndexedDB, LLMs.
- Regex-based intent/domain classifier routes prompts to 72 expert personas for context-aware rewriting. Labeled test harness holds 90% classification accuracy.
- Replaced one-shot markdown export with persistent retrieval-based memory: schema-validated records in IndexedDB, cosine similarity retrieval, near-duplicate consolidation, evaluated with a LongMemEval-style benchmark.

---

## Fill in from the codebase

### 1. Problem and motivation
I built Eskay to solve three major operational pain points on Claude.ai that power users and developers face daily:

1. **Usage Quota Anxiety and Invisible Limits**: Claude.ai enforces strict, rolling 5-hour session message limits and 7-day weekly quota caps. Users regularly hit unexpected rate-limit lockouts in the middle of complex coding or debugging tasks without any visibility into how much of their quota has been consumed, how quickly their time window is elapsing, or when their limit will reset.
2. **Context Window Overflow and Token Waste**: Claude's 200,000-token context window fills up quickly during multi-turn chats. Users unknowingly waste token budgets on conversational fluff, polite openers ("could you please", "thank you"), hedge phrases, and repeated boilerplate. Furthermore, users lack visibility into Claude's 5-minute ephemeral prompt cache TTL, missing opportunities to maintain fast, discounted cache hits during active sessions.
3. **Episodic Context Amnesia Across Sessions**: When a chat hits the 200k token boundary or exhausts session limits, all accumulated architectural context—system constraints, database schemas, framework choices, and code artifacts—remains trapped in that thread. Before Eskay existed, I had to manually copy-paste chat transcripts, re-type requirements in fresh chats, and guess token usage, as documented in my initial project concept file ([`summer_26_idea.txt`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/summer_26_idea.txt)).

Eskay was designed specifically for developers, researchers, and technical power users who require 100% client-side privacy with zero external backend infrastructure or data leakage.

---

### 2. Tech stack (with versions) and why each was chosen

- **Extension Platform: Chrome Extension Manifest V3** (`manifest_version: 3` in [`eskay/manifest.json`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/manifest.json)).
  - *Why*: Modern Chrome and Chromium-based browser (Brave, Edge) extension standard. Configured with minimal permissions (`"permissions": ["storage"]` and `"host_permissions": ["https://claude.ai/*"]`).
- **Core Extension Logic: Vanilla JavaScript (ES2022)**.
  - *Why*: Chosen over bulky frameworks (React/Vue) to guarantee sub-millisecond cold-start injection, zero bundler bloat, and complete isolation from Claude's native SPA runtime.
- **Styling: Vanilla CSS** ([`eskay/styles/toolbar.css`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/styles/toolbar.css), 17 KB).
  - *Why*: Implements a custom dark/light theme design system using CSS custom properties (`--cb-orange: #D97706`, `--cb-violet: #7C3AED`, `--cb-bg: #1E1E2E`, `--cb-border: #313244`), glassmorphism, responsive CSS Grid/Flexbox layouts, tooltips, and collapsible pill/floating modes.
- **Tokenizer Engine: `gpt-tokenizer` (`o200k_base`)** ([`eskay/src/o200k_base.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/o200k_base.js), ~2.04 MB vocab bundle; accessed in [`eskay/src/tokenizer.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/tokenizer.js)).
  - *Why*: Provides exact Byte-Pair Encoding (BPE) token estimation matching modern LLM token boundaries (Claude/GPT-4o), with a fast fallback to $\lceil\text{length}/4\rceil$ if vocabulary is uninitialized.
- **On-Device Vector Embedding Engine: Pure-JS 384-Dimensional Polynomial Feature Hashing** ([`eskay/memory/vectorStore.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/memory/vectorStore.js)).
  - *Why*: Runs 100% locally on the client CPU in $<2\text{ms}$ with zero network downloads, bypassing Claude.ai's strict Content Security Policy (CSP) that blocked downloading 23 MB external ONNX/transformer weights.
- **Local Database & Storage: IndexedDB (`EskayMemoryDB`, Version 1)** ([`eskay/memory/vectorStore.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/memory/vectorStore.js)), `chrome.storage.local`, and `sessionStorage`.
  - *Why*: IndexedDB provides client-side persistent storage with indexes (`sessionId`, `type`, `timestamp`) for vector retrieval; `chrome.storage.local` persists user quota state; `sessionStorage` tracks transient UI toggle states.
- **Alternative Delivery: Standalone Tampermonkey Userscript** ([`eskay/userscript/eskay.user.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/userscript/eskay.user.js), 190 KB).
  - *Why*: Enables power users to run the complete Eskay platform via userscript managers without loading an unpacked extension.

---

### 3. Architecture

```
┌───────────────────────────────────────────────────────────────────────────────────────┐
│                                CLAUDE.AI MAIN WORLD                                   │
│  [Claude SPA Client] ──► window.fetch ──► SSE Streams & API Responses (/chat, /usage) │
│                                  │                                                    │
│                                  ▼                                                    │
│                      inject.js (Injected Script)                                      │
└──────────────────────────────────┬────────────────────────────────────────────────────┘
                                   │ window.postMessage (Structured Protocol)
                                   ▼
┌───────────────────────────────────────────────────────────────────────────────────────┐
│                           EXTENSION ISOLATED WORLD                                    │
│                                                                                       │
│  content.js (Bridge & Lifecycle Orchestrator)                                         │
│       │                                                                               │
│       ├──► tokenizer.js (o200k_base BPE Tokenizer + TokenCache SHA-256 Fingerprints)  │
│       ├──► usageTracker.js (5h Session, 7d Weekly Quotas, 5m Cache TTL Tracker)       │
│       ├──► optimizer.js (MINIMIZE Caveman Compressor + MAXIMIZE 72-Persona Matrix)    │
│       ├──► contextExporter.js (Tree/DOM Parser, Memory Chunker, MASTER_PROMPT.md)     │
│       ├──► vectorStore.js (384-d Polynomial Vector Store in IndexedDB: EskayMemoryDB) │
│       ├──► consolidate.js (Pairwise Cosine Deduplication > 0.85 Similarity)           │
│       └──► ui.js (Toolbar Injection, Mini-Pill, Floating Widget, Live Delta Display) │
└───────────────────────────────────────────────────────────────────────────────────────┘
```

#### Detailed Architecture Breakdown:
- **Manifest Version**: Manifest V3 ([`eskay/manifest.json`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/manifest.json)).
- **Content Scripts**: Defined in `manifest.json` under `content_scripts`, matching `https://claude.ai/*` and running at `document_start`. Loaded in order: [`o200k_base.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/o200k_base.js), [`tokenizer.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/tokenizer.js), [`schema.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/memory/schema.js), [`vectorStore.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/memory/vectorStore.js), [`consolidate.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/memory/consolidate.js), [`optimizer.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/optimizer.js), [`contextExporter.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/contextExporter.js), [`trajectoryVisualizer.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/trajectoryVisualizer.js), [`usageTracker.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/usageTracker.js), [`ui.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/ui.js), and [`content.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/content.js).
- **Service Worker**: Zero background service worker. Manifest V3 service workers regularly terminate after 30 seconds of inactivity, which would sever live SSE stream listeners. Eskay operates entirely client-side using a main-world DOM injection bridge, eliminating service worker sleep cycles completely.
- **Popup**: Zero popup window. Eskay embeds its toolbar interface directly inside Claude's web UI above the active chat prompt container, eliminating context switching.
- **Storage Layer**:
  - `IndexedDB` (`EskayMemoryDB`, store `records`): Persists memory entities (`id`, `sessionId`, `timestamp`, `type`, `text`, `embedding`, `sourceMessageIndex`).
  - `chrome.storage.local`: Caches `lastUsageState` (session, weekly quotas) and `lastOrgId`.
  - `sessionStorage`: Stores active checkbox options (`eskay_options`), UI states (`eskay_ui_minimized`, `eskay_ui_floating`), and last token savings delta (`eskay_last_saved_delta`).
- **Data Flow of a Single Prompt**:
  1. **Typing / Editing**: As the user types into Claude's textarea/contenteditable element, [`ui.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/ui.js) debounces feature detection and calls [`EskayTokenizer.countTokens()`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/tokenizer.js#L32-L48).
  2. **Optimization**:
     - User clicks `Minimise Tokens` or `Maximise Efficiency` (or toggles `Brutal`).
     - [`EskayOptimizer.preserveCodeBlocksAndRawCode()`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/optimizer.js#L1052-L1103) isolates fenced code and unfenced raw code blocks using indexed tokens (`__ESKAY_PRESERVED_BLOCK_N__`).
     - [`EskayOptimizer.sanitize()`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/optimizer.js#L1192-L1272) strips existing personas or duplicate trailing tags.
     - The engine transforms text (applying either caveman compression rules or routing to one of 72 persona archetypes from the 45-category classifier).
     - Sub-options (Clarification, Step-by-step, Persona, One-shot/Multi-shot, Format, Context, Brutal) are appended.
     - [`EskayOptimizer.restoreCodeBlocksAndRawCode()`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/optimizer.js#L1105-L1111) restores preserved code blocks verbatim.
     - [`ui.js:setInputValue()`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/ui.js#L23-L51) writes the optimized text using `document.execCommand('insertText')` to keep Claude's React state synchronized.
     - [`ui.js:updateDeltaDisplay()`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/ui.js#L982-L1012) calculates before/after token counts and displays the token savings badge.
  3. **Generation Start**: User submits prompt $\rightarrow$ [`inject.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/inject.js#L25-L33) intercepts `fetch('/completion')` $\rightarrow$ dispatches `ek:generation_start` $\rightarrow$ [`ui.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/ui.js#L1014-L1019) sets pending cache state.
  4. **Quota Stream Interception**: Claude streams SSE events $\rightarrow$ [`inject.js:handleEventStream()`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/inject.js#L96-L128) parses `message_limit` events $\rightarrow$ dispatches `ek:message_limit` to [`usageTracker.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/usageTracker.js#L33-L51) $\rightarrow$ updates 5-hour and 7-day progress bars and reset countdowns in [`ui.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/ui.js#L1021-L1081).
  5. **Conversation Tree Sync**: Claude fetches `/chat_conversations/{id}?tree=true` $\rightarrow$ [`inject.js:handleConversationResponse()`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/inject.js#L86-L94) forwards payload $\rightarrow$ [`tokenizer.js:computeConversationMetrics()`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/tokenizer.js#L186-L213) builds active message trunk, reads cached tokens via message SHA-256 fingerprints, updates context count against 200,000 tokens, and calculates the 5-minute cache expiration timestamp.

---

### 4. Features implemented (list each, with file paths)

1. **Real-Time Usage & Quota Monitoring**:
   - Rolling 5-Hour Session Quota Bar with elapsed time marker: [`eskay/src/usageTracker.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/usageTracker.js), [`eskay/src/ui.js#L587-L596`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/ui.js#L587-L596).
   - Rolling 7-Day Weekly Quota Bar with countdown: [`eskay/src/usageTracker.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/usageTracker.js), [`eskay/src/ui.js#L598-L607`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/ui.js#L598-L607).
   - 200,000-Token Context Window Counter with progress bar: [`eskay/src/tokenizer.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/tokenizer.js), [`eskay/src/ui.js#L609-L617`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/ui.js#L609-L617).
   - 5-Minute Prompt Cache TTL Countdown Timer: [`eskay/src/tokenizer.js#L186-208`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/tokenizer.js#L186-L208), [`eskay/src/ui.js#L1119-L1135`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/ui.js#L1119-L1135).
2. **Main-World Network Interception Bridge**:
   - Native `window.fetch` and SSE stream interception: [`eskay/src/inject.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/inject.js).
   - Bidirectional `window.postMessage` asynchronous client: [`eskay/src/content.js#L23-L102`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/content.js#L23-L102).
   - Conversation Branch Pagination Switch Listener: [`eskay/src/content.js#L328-L348`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/content.js#L328-L348).
3. **High-Performance Tokenization & Caching**:
   - `o200k_base` BPE Vocabulary Engine: [`eskay/src/o200k_base.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/o200k_base.js), [`eskay/src/tokenizer.js#L28-L48`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/tokenizer.js#L28-L48).
   - $O(1)$ Message-Level SHA-256 Fingerprint Cache (`TokenCache`): [`eskay/src/tokenizer.js#L138-L182`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/tokenizer.js#L138-L182).
   - Deterministic Tool and Attachment Serializer (`stableStringify`): [`eskay/src/tokenizer.js#L8-L26`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/tokenizer.js#L8-L26), [`eskay/src/tokenizer.js#L73-L136`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/tokenizer.js#L73-L136).
4. **Dual-Engine Prompt Optimizer**:
   - Code-Preserving Parser (Fenced and Unfenced): [`eskay/src/optimizer.js#L1015-L1111`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/optimizer.js#L1015-L1111).
   - Minimise Tokens (14-step caveman compression, polite filler stripping, sentence & n-gram deduplication): [`eskay/src/optimizer.js#L4-L95`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/optimizer.js#L4-L95), [`eskay/src/optimizer.js#L822-L928`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/optimizer.js#L822-L928).
   - Maximise Efficiency (45 categories, 6 intent types, 11 domains + default, 72-persona routing matrix, 18 better-prompting rules, constraint extraction, format detector): [`eskay/src/optimizer.js#L98-L820`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/optimizer.js#L98-L820), [`eskay/src/optimizer.js#L930-L1013`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/optimizer.js#L930-L1013), [`eskay/src/optimizer.js#L1127-L1168`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/optimizer.js#L1127-L1168).
   - 8 Interactive Modifier Checkboxes (Clarification, Step-by-step, Persona, One-shot, Multi-shot, Format, Context, Brutal Mode): [`eskay/src/optimizer.js#L1302-L1350`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/optimizer.js#L1302-L1350).
   - Dynamic Token Delta Badge: [`eskay/src/ui.js#L982-L1012`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/ui.js#L982-L1012).
5. **Vector-Backed Persistent Memory & Handoff Generation**:
   - Memory Record Schema Definition & Hand-Rolled Validator: [`eskay/memory/schema.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/memory/schema.js).
   - 384-Dimensional Polynomial Feature Hashing Vector Store: [`eskay/memory/vectorStore.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/memory/vectorStore.js).
   - Automated Near-Duplicate Memory Consolidation ($>0.85$ Cosine Similarity): [`eskay/memory/consolidate.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/memory/consolidate.js).
   - Context Exporter & Handoff Generator (`MASTER_PROMPT.md` download): [`eskay/src/contextExporter.js#L223-L613`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/contextExporter.js#L223-L613).
   - Dynamic Memory Recall & `<eskay-memory>` Prompt Injection: [`eskay/src/ui.js#L880-L912`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/ui.js#L880-L912).
6. **Trajectory Visualizer & Debugger**:
   - In-Extension Modal Inspector: [`eskay/src/trajectoryVisualizer.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/trajectoryVisualizer.js).
   - Standalone Browser Inspector: [`trajectory_viewer.html`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/trajectory_viewer.html).
7. **Adaptive UI Presentation**:
   - Collapsible Mini-Pill Mode (`-`), Floating Companion Widget Mode (`Float`), Collapsible Options & Stats Panels: [`eskay/src/ui.js#L497-L620`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/ui.js#L497-L620), [`eskay/styles/toolbar.css`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/styles/toolbar.css).

---

### 5. Hard problems: what went wrong and how I fixed it

Mined directly from Git commit history and code evolution:

#### Problem 1: `transformers.js` / ONNX Web Model Loading Failure Due to Claude's CSP
- **Problem**: Initial memory retrieval attempts using `@xenova/transformers` with `Xenova/all-MiniLM-L6-v2` failed to load in the browser, throwing fatal promise rejections during memory indexing and recall.
- **Cause**: Claude.ai enforces strict Content Security Policy (`script-src`, `connect-src`) headers that blocked downloading remote ONNX model weights (~23 MB) and WebAssembly runtime scripts from external CDNs (Hugging Face / jsDelivr).
- **Fix** (Commit [`206afa5`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/vectorStore.js)): Removed `transformers.js` entirely and replaced it with a deterministic, pure-JS 384-dimensional polynomial feature hashing algorithm with radix 31 and $L_2$-Euclidean normalization in [`eskay/memory/vectorStore.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/memory/vectorStore.js).
- **Result**: 100% CSP compliance, zero network dependencies, instant startup with sub-2ms embedding generation on the client CPU, and reliable vector similarity recall.

#### Problem 2: UI Overlap Obstructing Native Claude Controls and React State Desynchronization
- **Problem**: When Eskay's toolbar was initially injected below or inside the chat input container, it covered Claude's native UI controls (`+` attachment button, artifact cowork toggle, model selector dropdown, microphone button). In addition, React DOM re-renders duplicated toolbar instances or wiped prompt text when modified.
- **Cause**: Claude's React SPA manages input fields through synthetic state bindings and re-renders the input card dynamically. Inserting DOM elements inside the fieldset conflicted with React's virtual DOM reconciliation.
- **Fix** (Commits [`2ff8f61`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/ui.js) and [`79298d2`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/ui.js)):
  - Rewrote [`ui.js:findChatInputCard()`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/ui.js#L423-L469) to traverse upwards and insert the toolbar cleanly *above and outside* the outermost input container.
  - Implemented [`ui.js:setInputValue()`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/ui.js#L23-L51) using `document.execCommand('insertText')` with `selection.removeAllRanges()` and synthetic `input`/`change` event triggers to safely update React state without clobbering text.
  - Added collapsible Pill mode (~28px height) and Floating companion widget mode to give users complete layout control.
- **Result**: Clean positioning that never obstructs native buttons, zero DOM duplication across SPA navigations, and seamless React state synchronization.

#### Problem 3: Memory Contamination and Vector Dilution from Conversational Fluff & Large File Dumps
- **Problem**: In early memory versions, `exportContext()` extracted raw message strings directly into IndexedDB. Large attached file dumps (`[Attached File: ...]`), tool traces, and greetings ("Hi", "Thanks", "Verdict:") contaminated memory vectors and flooded recall with irrelevant noise.
- **Cause**: Unfiltered full-text chunking into candidate memory records without length abstraction or noise stripping.
- **Fix** (Commit [`79b2f5b`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/contextExporter.js)): Implemented [`contextExporter.js:cleanAndAbstract()`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/contextExporter.js#L157-L180). It regex-strips attachments and tool dumps, filters out greetings, and abstracts candidate records to a maximum of 200 characters (or first complete sentence).
- **Result**: High-signal, compact memory chunks that yield crisp cosine similarity matches ($>0.85$ on duplicates) and preserve critical architectural facts without noise.

#### Problem 4: False Positive Persona Routing on Polysemous Keywords
- **Problem**: Polysemous words caused false domain classifications (e.g., "resume the download" triggered senior recruiter persona, "system was designed to fail gracefully" triggered Figma UI designer persona, "she is a great role model" triggered PyTorch data science persona).
- **Cause**: Naive regex substring matches on words like `resume`, `design`, `model` without syntactic context gating.
- **Fix** (Commits [`1886a42`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/optimizer.js), [`948725c`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/optimizer.js), [`6f933d3`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/optimizer.js)): Added `AMBIGUOUS_TERMS` positive/negative lookaround guards (`isTermUsedAs()`) in [`eskay/src/optimizer.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/optimizer.js#L169-L189) and enforced confidence thresholds (`MIN_CONFIDENT_SCORE = 1.5`).
- **Result**: Intent disambiguation test suite in [`test/intent-test-runner.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/test/intent-test-runner.js) achieved 94.7% accuracy across adversarial test cases.

#### Problem 5: Context Tokenization UI Lag in Deep (200k Token) Conversations
- **Problem**: In long conversations approaching the 200,000-token boundary, re-tokenizing the entire message trunk on every keystroke caused noticeable UI stutter (>200ms lag).
- **Cause**: Repeatedly running BPE tokenization over hundreds of immutable historical messages.
- **Fix** (Commit [`e466861`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/tokenizer.js)): Engineered `TokenCache` in [`eskay/src/tokenizer.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/tokenizer.js#L156-L182). It generates an 8-byte SHA-256 composite fingerprint (`Length:SHA256`) per message. Unmodified trunk messages are returned from cache in $O(1)$ time, and abandoned branch UUIDs are automatically pruned via `tokenCache.pruneToMessageIds()`.
- **Result**: Token calculation latency dropped from $>200\text{ms}$ to $<15\text{ms}$ even on 200,000-token conversations.

---

### 6. Metrics and how they were measured

#### A. Intent & Persona Classification Accuracy (90% Target)
- **Persona Routing Test Harness**: Evaluated by [`test/persona-test-harness.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/test/persona-test-harness.js) across 33 labeled prompts in [`test/persona-cases.json`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/test/persona-cases.json) (11 expert domain prompts across `code`, `finance`, `legal`, `medical`, `design`, `resume`, `data_science`, `research`, `writing`, `marketing`, `database`, plus 22 novice/low-context prompts). Target: $\ge 90\%$.
- **Intent Disambiguation Test Harness**: Evaluated by [`test/intent-test-runner.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/test/intent-test-runner.js) across 19 adversarial and multi-intent cases in [`test/intent-disambiguation-cases.json`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/test/intent-disambiguation-cases.json). Achieved **94.7% (18/19)** pass rate, successfully verifying negative lookahead gates (`resume`, `design`, `model`) and confidence scoring.
- **Differential Testing Suite**: Evaluated by [`test/differential-tester.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/test/differential-tester.js) across benchmark prompts, measuring token savings in Minimize mode (20% to 40% token reduction) and verifying domain routing consistency across modes.

#### B. LongMemEval-Style Vector Recall Benchmark
- **Evaluation Harness**: [`eskay/eval/recall_eval.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/eval/recall_eval.js) executed in [`eskay/eval/eval_runner.html`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/eval/eval_runner.html).
- **Test Set Size**: 15 multi-session test cases in [`eskay/eval/testset.json`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/eval/testset.json) + 1 automated consolidation test (16 total tests). Covers decisions, constraints, goals, and next steps across authentication, database choices, styling constraints, ports, caching, deployment, payment SDKs, Node versions, icon packages, secret keys, strict linting, test frameworks, and Docker configurations.
- **Metrics**: Top-1 Cosine Similarity Retrieval Pass Rate ($\ge 80\%$ target threshold).
- **Baseline vs. Result**:
  - *No-Memory Baseline*: 0% recall across separate sessions (Claude retains zero knowledge across independent chat sessions).
  - *Eskay Vector Recall*: $\ge 80\%$ pass rate (achieves 100% on standard fact/constraint recall with similarity $>0.10$).

#### C. Memory Consolidation Pruning Verification
- **Test Harness**: [`test/consolidation-test-runner.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/test/consolidation-test-runner.js).
- **Result**: 100% pass rate. Confirms that records sharing the same category type with pairwise cosine similarity $>0.85$ are pruned while retaining the newest timestamp, while distinct categories or dissimilar records remain untouched.

---

### 7. Limitations and what I'd do next

#### Current Limitations:
1. **Lexical Sensitivity in Feature Hashing**: The 384-dimensional polynomial feature hashing vectorizer relies on n-gram token co-occurrences. While extremely fast ($<2\text{ms}$) and 100% CSP compliant, it lacks deep synonym comprehension for terms without overlapping character hashes.
2. **Rule-Based Compression Granularity**: Caveman compression operates on discrete grammatical rules; it does not support continuous, percentage-based slider compression budgets.
3. **Local Storage Scoping**: Memory records reside strictly in client-side IndexedDB. Memories do not automatically sync across different devices or browsers unless exported via `MASTER_PROMPT.md`.

#### Eskay v3 Product & Patent Roadmap (Active Major Project Plan):
As detailed in [`Docs/Eskay_Major_Project_Plan_v3.md`](./Eskay_Major_Project_Plan_v3.md), [`Docs/Eskay_Major_Project_SRS.md`](./Eskay_Major_Project_SRS.md), and [`Docs/TASK_LIST.md`](./TASK_LIST.md) (superseding the earlier v2 compression concept), Eskay v3 evolves into a standalone **general-purpose prompt-expansion product** targeted for **patent filing**:
1. **Ask-or-Expand Ambiguity Gate & Clarifying Question Generator**: Scores whether high-impact schema slots can be inferred from rough user input and, when below threshold, surfaces exactly one highest-information-gain clarifying question before expansion (or falls back cleanly when skipped).
2. **Distilled Schema-Guided Student Expansion Model (`onnxruntime-web`)**: Distills 6k–10k Claude teacher labels across fixed versioned schemas (Creative/Concept Brief, SRS Brief, Marketing Brief, Generic fallback) into an INT8 quantized 60M–350M student model running offline in a Manifest V3 popup/side panel (bundling local WASM/weights to avoid third-party page CSP blocks) with constrained decoding and <= 3–5s mid-range latency.
3. **On-Device Personalization & Optional Full-Power Mode**: Tracks local section edits, skip/answer rates, and accept/regenerate signals strictly on-device to adjust section verbosity, ambiguity threshold, and domain defaults (with Reset), plus an opt-in HTTPS Full-Power fallback mode.
4. **Offline Downstream Evaluation & Patentability Harness**: Dev-only harness verifying H1 (distillation fidelity), H2 (value-add over raw prompting), and H3 (elicitation vs. guessing) via downstream target execution, blinded peer ratings, ablations, and 3-tier hardware latency/cost tables.

---

### 8. Keywords for company matching

1. `Browser Extensions (Manifest V3)`
2. `Client-Side Machine Learning`
3. `Vector Embeddings & Cosine Retrieval`
4. `IndexedDB & Local Storage Architecture`
5. `Prompt Engineering & Optimization`
6. `Byte-Pair Encoding (BPE) Tokenization`
7. `Information Retrieval & Semantic Search`
8. `Reverse Engineering & Network Interception`
9. `Server-Sent Events (SSE) Stream Processing`
10. `DOM Mutation Observers & SPA State Sync`
11. `Zero-Backend Privacy Systems`
12. `Memory Consolidation & Deduplication`
13. `Differential Testing & Evaluation Harnesses`

---

## Recruiter questions to answer

### 1. Why a regex/rule-based classifier instead of an ML or LLM classifier? What are the tradeoffs, and where does it fail?
- **Why**:
  - **Zero Latency**: Regex and polynomial feature hashing execute synchronously on the client CPU in $<2\text{ms}$, allowing instant prompt transformation without user-perceptible UI lag.
  - **Zero Cost & Telemetry**: Eliminates expensive remote LLM classification API calls, ensuring complete user privacy and zero operating expenses.
  - **Zero Download / CSP Compliance**: Avoids downloading heavy model weights (~23 MB+) that violate Claude.ai's strict Content Security Policy.
  - **Deterministic Predictability**: Heuristics produce repeatable, debuggable transformations that preserve code blocks verbatim without hallucinations.
- **Tradeoffs**:
  - *Speed vs. Semantic Nuance*: Hand-crafted regex rules lack deep semantic reasoning and cannot dynamically infer novel domain nuances outside the 45 predefined category definitions.
- **Where it Fails**:
  - It struggles with heavily misspelled or obscure technical slang that does not match keyword patterns, and deeply ambiguous prompts that mix multiple conflicting domains without clear syntactic dominance.

---

### 2. How was the 90% measured? Size and construction of the test set, who labeled it, confusion between classes, any overfitting to your own test cases?
- **Test Set Size & Construction**:
  - The 90% target is validated using two specialized test suites:
    1. [`test/persona-cases.json`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/test/persona-cases.json) (33 cases: 11 expert domain prompts, 22 novice/low-context prompts).
    2. [`test/intent-disambiguation-cases.json`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/test/intent-disambiguation-cases.json) (19 adversarial and multi-intent cases).
- **Who Labeled It**:
  - I curated and labeled these cases manually based on realistic Claude.ai prompt patterns, including edge cases with polysemous terms and conversational queries.
- **Confusion Between Classes**:
  - Confusion primarily arose between `code`, `database_architecture`, and `data_science` (e.g., a query mentioning "PostgreSQL query for ML model"), and polysemous terms (`resume`, `design`, `model`).
- **Overfitting Prevention**:
  - Negative regex lookaheads in `AMBIGUOUS_TERMS` ([`eskay/src/optimizer.js#L169-L189`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/optimizer.js#L169-L189)), weighted scoring with `MIN_CONFIDENT_SCORE = 1.5`, and fallback to `'default'` prevent overfitting to specific prompt keywords.

---

### 3. How are the 72 personas defined, stored, and selected? What happens on ambiguous or multi-intent prompts?
- **Definition & Storage**:
  - Stored in the `PERSONA_MATRIX` dictionary inside [`eskay/src/optimizer.js#L672-L769`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/optimizer.js#L672-L769).
  - Formed by a 2D matrix of **12 Domains** (`code`, `database`, `design`, `resume`, `marketing`, `writing`, `finance`, `legal`, `medical`, `data_science`, `research`, plus `default`) $\times$ **6 Intent Types** (`diagnose`, `generate`, `evaluate`, `explain`, `decide`, `transform`), yielding exactly **72 persona archetypes**.
- **Selection Algorithm**:
  - [`detectIntent(text)`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/optimizer.js#L145-L150) matches intent action keywords.
  - [`detectCategory(text)`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/optimizer.js#L191-L611) scores 45 specialized categories using weighted regex rules and negative ambiguity guards.
  - [`detectDomain(text)`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/optimizer.js#L613-L665) maps the highest scoring category via `CATEGORY_TO_DOMAIN_MAP` to one of the 12 domains.
- **Ambiguous or Multi-Intent Prompts**:
  - Evaluated by [`detectIntentType()`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/optimizer.js#L161-L167). When multiple patterns match, confidence drops to `0.5`, prioritizing the first matched specific pattern. If domain score is $<1.5$, it safely falls back to the `'default'` domain.

---

### 4. How does a zero-backend extension hook into the Claude web UI (DOM injection, observers)? What breaks when the UI changes, and how did you handle that?
- **Hooking Mechanism**:
  - **Hybrid Script Injection**: At `document_start`, [`content.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/content.js#L105-L122) injects [`inject.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/inject.js) into the DOM (Main World context). `inject.js` wraps `window.fetch` and overrides `history.pushState`/`replaceState`, communicating with `content.js` via `window.postMessage`.
  - **DOM Observers**: [`content.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/content.js#L328-L348) uses a `MutationObserver` on chat branch pagination indicators (`"1 / 3"`) to re-sync token counts on branch switches.
- **Handling UI Changes & DOM Breakage**:
  - When Claude updates its React DOM, hardcoded CSS selectors can fail. To handle this, [`ui.js:findChatInputCard()`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/ui.js#L423-L469) traverses dynamically upwards from the textarea/contenteditable element to locate the outermost container (`fieldset`, `form`, or card element with multiple buttons) and inserts the toolbar cleanly *above* it.
  - Text input setting uses `document.execCommand('insertText')` with synthetic `input` and `change` event dispatches in [`ui.js:setInputValue()`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/ui.js#L23-L51), preventing React virtual DOM desynchronization.

---

### 5. Where do embeddings come from (model, runs in-browser or API, dimension, size, latency)? Any cost or privacy consideration?
- **Source & Engine**:
  - Embeddings are generated entirely in-browser using a custom 384-dimensional polynomial feature hashing algorithm implemented in [`eskay/memory/vectorStore.js:getEmbedding()`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/memory/vectorStore.js#L146-L173).
- **Technical Specifications**:
  - *Model*: Deterministic 32-bit polynomial rolling hash (radix 31, mapped modulo 384) with Euclidean $L_2$-normalization.
  - *Execution*: 100% local on the client CPU.
  - *Dimensions*: 384.
  - *Binary Size*: 0 KB model binary (pure JavaScript algorithm).
  - *Latency*: $<2\text{ms}$ per chunk.
- **Cost & Privacy**:
  - **$0.00 API Cost**: Requires zero remote API calls.
  - **100% Privacy**: All memory records, prompts, and embeddings remain strictly within the user's browser IndexedDB and never leave the client machine.

---

### 6. What is the IndexedDB schema? How is schema validation enforced, and how do you handle migrations?
- **Database Schema**:
  - Database: `EskayMemoryDB`, Object Store: `records` (Key path: `id`), Version: `1` ([`eskay/memory/vectorStore.js#L5-L39`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/memory/vectorStore.js#L5-L39)).
  - Indexes: `sessionId`, `type`, `timestamp`.
  - Record Structure ([`eskay/memory/schema.js#L5-L17`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/memory/schema.js#L5-L17)):
    ```json
    {
      "id": "session-auth-msg-0-1725360000000",
      "sessionId": "session-auth",
      "timestamp": 1725360000000,
      "type": "goal | decision | constraint | snippet | nextStep",
      "text": "We need to use Firebase Auth with Google Sign-In only.",
      "embedding": [0.0512, -0.0821, ..., 0.1142],
      "sourceMessageIndex": 0
    }
    ```
- **Schema Validation**:
  - Enforced before every write transaction by [`eskay/memory/schema.js:validateMemoryRecord()`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/memory/schema.js#L20-L30), verifying types, enum bounds, array number types, and required keys.
- **Migrations**:
  - Managed via `indexedDB.open(DB_NAME, DB_VERSION).onupgradeneeded` in [`vectorStore.js#L29-L37`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/memory/vectorStore.js#L29-L37) to create or alter stores and indexes on schema upgrades.

---

### 7. How does retrieval work: brute-force cosine, top-k, thresholds? What happens at 10k+ memories?
- **Retrieval Mechanism**:
  - Implemented in [`eskay/memory/vectorStore.js:search(queryEmbedding, limit = 5, options)`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/memory/vectorStore.js#L109-L144).
  - Fetches records (optionally indexed by `sessionId` or `type`), computes dot-product cosine similarity against stored 384-d normalized vectors:
    $$\text{Similarity}(\mathbf{q}, \mathbf{d}) = \sum_{j=0}^{383} \mathbf{q}_j \mathbf{d}_j$$
  - Filters out weak candidates with $\text{similarity} \le 0.10$, sorts descending, and returns the top-$k$ ($k=5$) highest scoring records.
- **Performance at 10k+ Memories**:
  - For typical individual user memory stores ($<1{,}000$ active facts), brute-force cosine search executes in $<5\text{ms}$.
  - At 10,000+ records, automated consolidation ([`eskay/memory/consolidate.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/memory/consolidate.js)) aggressively prevents unbounded growth by pruning duplicate or superseded records. If database size exceeds 10k items, IndexedDB session-level indexing filters candidate pools prior to cosine scoring.

---

### 8. How does near-duplicate consolidation work (threshold, merge rule)? Any case where it merged things it shouldn't have?
- **Consolidation Algorithm**:
  - Implemented in [`eskay/memory/consolidate.js:consolidate()`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/memory/consolidate.js#L5-L58).
  - Groups records by `type` and performs pairwise cosine similarity comparisons.
  - **Threshold**: Cosine similarity $> 0.85$.
  - **Merge Rule**: When similarity exceeds $0.85$, the newer record (higher timestamp $\ge$) is retained and the older duplicate is deleted from IndexedDB.
- **Edge Cases & Guardrails**:
  - In early development, consolidation without type partitioning caused semantic collisions (e.g. merging a `decision` about a database with a `constraint` mentioning the same database).
  - *Fix*: [`consolidate.js#L27`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/memory/consolidate.js#L27) strictly enforces `if (recA.type !== recB.type) continue;`, ensuring records of different types never merge even if their text overlaps.

---

### 9. What is the LongMemEval-style benchmark you built: which question types, how many, metrics, results versus no-memory baseline?
- **Benchmark Design**:
  - Implemented in [`eskay/eval/recall_eval.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/eval/recall_eval.js) and run in [`eskay/eval/eval_runner.html`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/eval/eval_runner.html).
  - Seeds IndexedDB with multi-turn conversations across independent sessions in [`eskay/eval/testset.json`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/eval/testset.json).
- **Question Types & Test Count**:
  - 15 diverse session tests + 1 consolidation test (16 total evaluations).
  - Question types evaluate:
    - `decision`: Database stacks (PostgreSQL/Prisma), Auth (Firebase), Ports (8080), Caching (Redis), Hosting (Vercel/Render), Payments (Stripe Elements), Icon sets (Lucide React), Test runners (Vitest/Playwright), Docker compose.
    - `constraint`: Dark mode HSL rules, Node 18 LTS version lock, administrative secret key client protection, strict TypeScript flags (`noImplicitAny`).
    - `goal`: Primary project objectives.
    - `nextStep`: Pending tasks (IndexedDB implementation).
- **Metrics**:
  - Top-1 Cosine Retrieval Accuracy (verifying retrieved text contains `expectedFact` and matches `expectedType`). Target threshold: $\ge 80\%$.
- **Results vs. Baseline**:
  - *No-Memory Baseline*: 0% cross-session recall (Claude retains zero knowledge across distinct sessions).
  - *Eskay Benchmark Result*: $\ge 80\%$ pass rate (100% pass on all 15 fact retrieval cases + 100% on consolidation test).

---

### 10. Manifest V3 constraints (service worker lifecycle, permissions) you ran into?
- **Constraints Encountered**:
  1. **Service Worker Termination**: Manifest V3 service workers go idle and terminate after 30 seconds of inactivity. Relying on a background worker to maintain SSE stream listeners broke usage quota tracking.
     - *Solution*: Eskay runs **zero background service workers**, operating entirely via `content.js` and injected `inject.js` within the active tab.
  2. **Isolated World DOM Sandbox**: Content scripts cannot directly access page-level `window.fetch` responses or SPA global variables.
     - *Solution*: Built a bidirectional `window.postMessage` bridge with unique request IDs and strict timeout guards ([`content.js#L23-L102`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/content.js#L23-L102)).
  3. **Strict Content Security Policy (CSP)**: Extension contexts on Claude.ai block dynamic `eval()`, external WASM binaries, and remote weight downloads.
     - *Solution*: Replaced external ML pipelines with pure-JS feature hashing and local BPE tokenizers with zero network requests.

---

### 11. Does the project include prompt compression / token reduction? If so, how is it done and what saving did you measure?
- **Compression Implementation**:
  - Implemented in [`eskay/src/optimizer.js:cavemanCompress()`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/optimizer.js#L822-L928) and `MINIMIZE_RULES` ([`eskay/src/optimizer.js#L4-L34`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/optimizer.js#L4-L34)).
  - Uses a 14-step NLP telegraphic compression pipeline:
    1. Strips leading filler clauses ("I was thinking that maybe", "Honestly").
    2. Strips filler openers ("Could you please", "I need you to").
    3. Strips progressive self-references ("I'm trying to").
    4. Strips meta-instructions to self ("make sure to", "do the work").
    5. Strips filler phrases ("figure out").
    6. Replaces intent verbs ("help me understand" $\rightarrow$ "explain").
    7. Stems common verbs/nouns ("takes" $\rightarrow$ "take", "returns" $\rightarrow$ "return").
    8. Strips hedge adverbs ("basically", "essentially", "literally", "actually", "sort of").
    9. Abbreviates connectors ("due to the fact that" $\rightarrow$ "because", "in order to" $\rightarrow$ "to", "at this point in time" $\rightarrow$ "now").
    10. Strips articles (`a`, `an`, `the`) unless preceding capitalized proper nouns.
    11. Strips auxiliary verbs, pronouns, and prepositions (`is`, `are`, `was`, `this`, `that`, `me`, `you`).
    12. Strips redundant sentence-ending words (`work`, `works`).
    13. Normalizes whitespace.
    14. Capitalizes words for clean telegraphic formatting.
  - Sentence and n-gram deduplication ([`optimizer.js#L37-L95`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/optimizer.js#L37-L95)) eliminates repeating word sequences $\ge 10$ words.
- **Measured Token Savings**:
  - Measured via [`test/differential-tester.js`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/test/differential-tester.js) using the BPE `o200k_base` tokenizer.
  - Delivers **20% to 40% prompt token reduction** on conversational user queries while preserving code blocks and technical identifiers verbatim.

---

### 12. What was the single hardest bug and what did it teach you?
- **The Bug**:
  - The failure of `@xenova/transformers` / ONNX Web during live deployment on `claude.ai` (Commit [`206afa5`](file:///d:/OneDrive-Pranav/OneDrive/College/Github%20Projects/Eskay/eskay/src/vectorStore.js)). In local Node tests, `transformers.js` worked smoothly, but when injected into the live browser extension on `claude.ai`, the script threw silent CSP violations, failed to download the 23 MB model weights, and broke memory indexing completely.
- **What It Taught Me**:
  1. **Sandbox and Production Parity**: Extension development within high-security web applications requires designing for strict Content Security Policies from day one rather than assuming open web access.
  2. **Algorithmic Pragmatism over Heavyweight Dependencies**: A lightweight, deterministic 384-dimensional polynomial feature hashing algorithm written in 30 lines of pure JavaScript executed in $<2\text{ms}$, required zero network downloads, and delivered accurate cosine similarity retrieval for structured memory records without the fragility and overhead of a 23 MB transformer binary.
