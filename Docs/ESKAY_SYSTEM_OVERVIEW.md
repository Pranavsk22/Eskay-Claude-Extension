# Eskay System Overview: Architectural Blueprint & Technical Reference

> **Scope & Versioning Note:** Sections 1–7 of this document describe the **implemented Eskay v1 baseline codebase** (`eskay/`). The active Major Project product target is **Eskay v3 (Distilled, On-Device Prompt Expansion with an Ask-or-Expand Gate)**, defined in [`Docs/Eskay_Major_Project_Plan_v3.md`](./Eskay_Major_Project_Plan_v3.md) and [`Docs/Eskay_Major_Project_SRS.md`](./Eskay_Major_Project_SRS.md) and built as a **patentable product** (see Section 8).

This document provides a comprehensive, deep-dive technical specification of the **Eskay** browser extension and userscript system. It serves as a master engineering reference detailing the design patterns, mathematical formulations, network interception mechanics, tokenizer caching algorithms, memory architectures, prompt optimization pipelines, and evaluation harnesses implemented across the codebase.

---

## 1. Project Conception & Identity

Eskay is an on-device, privacy-first Chrome/Edge Manifest V3 browser extension and Tampermonkey userscript engineered specifically for **Claude.ai**. It optimizes prompts, monitors session and weekly usage quotas in real-time, eliminates context window surprises, and establishes an episodic, vector-backed persistent memory layer across chat sessions—all running 100% locally on the client machine.

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                                    ESKAY SYSTEM STACK                                  │
├──────────────────────────┬─────────────────────────────┬───────────────────────────────┤
│     Usage Dashboard      │       Prompt Optimizer      │   Vector Memory & Exporter    │
├──────────────────────────┼─────────────────────────────┼───────────────────────────────┤
│ • 5h Rolling Session Bar │ • Minimise Tokens (NLP)     │ • 384-d Feature Hashing       │
│ • 7d Rolling Weekly Bar  │ • Maximise Efficiency       │ • IndexedDB Vector Store      │
│ • 200k Context Counter   │ • 45-Category Classifier    │ • Top-5 Cosine Memory Recall  │
│ • Ephemeral Cache Timer  │ • 72-Persona Routing Matrix │ • Automated Consolidation     │
│ • Branch Switch Monitor  │ • 8 Interactive Toggles     │ • Context Handoff Exporter    │
│ • SSE Stream Listener    │ • Code-Preserving Parser    │ • Trajectory Visualizer       │
└──────────────────────────┴─────────────────────────────┴───────────────────────────────┘
```

### 1.1 Architectural Philosophy: 100% Client-Side Privacy
Eskay operates on an **absolute zero external telemetry** model. Private prompt data, code snippets, internal tool calls, and conversation history never leave the user's browser. All vector computations, text compression heuristics, token counting, and database indexing are executed locally on the client's CPU.

### 1.2 Core Capabilities
* **Real-Time Usage & Quota Dashboard**: Displays rolling 5-hour session utilization, 7-day weekly quota utilization, active conversation BPE token counts against the 200,000-token context limit, and a 5-minute prompt cache lifetime countdown.
* **Dual-Engine Prompt Optimizer**:
  * *Minimise Tokens*: Rule-based NLP compression pipeline that strips politeness fillers, meta-commentary, hedge phrases, and auxiliary syntax without modifying technical identifiers or core logic.
  * *Maximise Efficiency*: Enriches vague prompts by detecting user intent and query category across 45 domains, routing to one of 72 tailored persona archetypes in the `PERSONA_MATRIX`, and adding structured format guidelines.
* **Vector-Backed Persistent Memory Layer**: Automatically extracts goals, accomplishments, decisions, constraints, next steps, and code snippets from conversation trees, generates deterministic 384-dimensional feature embeddings, persists them in IndexedDB, and dynamically injects relevant context into new chat prompts.
* **Automated Memory Consolidation**: Prunes near-duplicate memories (cosine similarity $> 0.85$) while retaining the latest timestamps to prevent database bloat.
* **Context Exporter & Handoff Generator**: Generates clean, structured markdown handoff documents (`MASTER_PROMPT.md`) for seamless cross-session workflows.
* **Conversation Trajectory Visualizer**: Standalone and in-browser interactive inspection tool that renders chronological message trunks, token distributions, tool usage calls, and extracted knowledge blocks.

---

## 2. System Architecture & Network Interception Bridge

Browser extensions running under Manifest V3 execute content scripts in an **Isolated World** sandbox. While this provides security, it prevents scripts from intercepting native page-level network requests (`window.fetch`) or reading SPA state variables directly. Eskay resolves this through a hybrid two-world bridge architecture.

```mermaid
sequenceDiagram
    autonumber
    participant Claude as Claude.ai SPA (Main World)
    participant Inject as inject.js (Main World Script)
    participant Content as content.js (Extension Sandbox)
    participant UI as ui.js (Eskay Toolbar & Dashboard)
    participant Memory as vectorStore.js (IndexedDB)
    participant Exporter as contextExporter.js

    Note over Claude, Content: Hybrid DOM & PostMessage Bridge Protocol

    Claude->>Inject: window.fetch(url, options)
    alt Completion Initiated (/completion, /retry_completion)
        Inject-->>Content: ek:generation_start
        Content->>UI: Set Pending Cache State (Active Generation)
    else Conversation Tree Response Intercepted (/chat_conversations/{id}?tree=true)
        Inject-->>Content: ek:conversation (orgId, conversationId, treeData)
        Content->>Content: Tokenizer.computeConversationMetrics(treeData)
        Content->>UI: Update Context Token Count & 5m Cache Expiry
        Content->>Exporter: Cache Active Conversation Tree
    else SSE Message Limit Event (text/event-stream)
        Inject-->>Content: ek:message_limit (5h / 7d utilization & resets)
        Content->>UI: Render Session & Weekly Progress Bars
    end

    Note over UI, Memory: User Interaction Flows
    
    alt User Clicks "Recall Memory"
        UI->>Memory: EskayVectorStore.search(queryEmbedding, 5)
        Memory-->>UI: Top-5 Relevant Memory Records (Similarity > 0.10)
        UI->>Claude: Inject <eskay-memory> block into Chat Textarea
    else User Clicks "Retrieve Context"
        UI->>Exporter: EskayExporter.exportContext()
        Exporter->>Exporter: Chunk messages into Goals, Decisions, Constraints, Snippets
        Exporter->>Memory: Compute 384-d Embeddings & Save Records
        Exporter->>Memory: EskayConsolidator.consolidate() (Prune duplicates > 0.85)
        Exporter->>Claude: Download MASTER_PROMPT.md
    end
```

### 2.1 Main-World Script Injection (`inject.js`)
At `document_start`, [`content.js`](file:///d:/OneDrive/IOMEGA/Netbackup/Personal/Pranav/College/Github%20Projects/Eskay/eskay/src/content.js) dynamically injects [`inject.js`](file:///d:/OneDrive/IOMEGA/Netbackup/Personal/Pranav/College/Github%20Projects/Eskay/eskay/src/inject.js) into the webpage's DOM using a web-accessible script tag (`chrome.runtime.getURL('src/inject.js')`).

Once loaded into the page's execution context, `inject.js`:
1. **Wraps `window.fetch`**:
   - Detects completion triggers: When POST requests to `/completion` or `/retry_completion` are sent, dispatches an `ek:generation_start` event.
   - Parses Server-Sent Events (SSE): Reads incoming `text/event-stream` chunks, isolates lines starting with `data:`, parses JSON payloads, and forwards `message_limit` events containing `5h` and `7d` quota allocations to the content script.
   - Intercepts conversation trees: Catches responses from `/api/organizations/{orgId}/chat_conversations/{conversationId}?tree=true` and forwards the structured tree payload.
2. **Intercepts SPA Navigation**:
   - Overrides `history.pushState` and `history.replaceState` to dispatch custom `ek:urlchange` events on client-side routing transitions.
3. **Responds to Bridge Requests**:
   - Listens for `ek:request` messages from the content script and executes authenticated `fetch` calls or cryptographic operations in the main world.

### 2.2 Bidirectional Asynchronous Protocol
Communication between `content.js` and `inject.js` occurs over `window.postMessage` using structured message envelopes:

```json
{
  "ek": "Eskay",
  "type": "ek:request",
  "requestId": "1725360000000-abcd1234",
  "kind": "usage | conversation | hash",
  "payload": { ... }
}
```

The `BridgeClient` maintains a pending promise map and enforces strict timeouts:
* **Hash Requests (`kind: 'hash'`)**: 5,000ms timeout. Computes SHA-256 hashes using the Web Cryptography API (`crypto.subtle.digest`).
* **Usage Requests (`kind: 'usage'`)**: 15,000ms timeout. Queries `https://claude.ai/api/organizations/{orgId}/usage` with session cookies.
* **Conversation Tree Requests (`kind: 'conversation'`)**: 20,000ms timeout. Queries `https://claude.ai/api/organizations/{orgId}/chat_conversations/{conversationId}?tree=true&rendering_mode=messages&render_all_tools=true`.

### 2.3 Branch Switching & State Synchronization
When a user navigates between alternative message branches (the "1 / 3" pagination indicators in Claude's UI), a `MutationObserver` in `content.js` detects DOM text changes on the pagination container and automatically triggers a fresh conversation tree query, recalculating token metrics for the active branch in real time.

---

## 3. Real-Time Token Optimization & Caching Engine

Monitoring a 200,000-token context window on every keystroke and DOM change requires efficient, low-overhead tokenization.

```
Conversation Tree ──► Build Active Trunk (Leaf -> Root)
                             │
                             ▼
               Extract Countable Content Items
        (Text, Serialized Tool Calls, Attachments)
                             │
                             ▼
              Compute Message SHA-256 Fingerprint
                             │
            ┌────────────────┴────────────────┐
            ▼                                 ▼
      [Cache Hit]                       [Cache Miss]
   Return cached tokens             Run o200k_base BPE Tokenizer
        in O(1)                              │
                                             ▼
                                     Store in TokenCache
```

### 3.1 BPE Token Estimation & o200k_base Tokenizer
Eskay loads the [`o200k_base.js`](file:///d:/OneDrive/IOMEGA/Netbackup/Personal/Pranav/College/Github%20Projects/Eskay/eskay/src/o200k_base.js) byte-pair encoding (BPE) vocab files directly into the browser. [`tokenizer.js`](file:///d:/OneDrive/IOMEGA/Netbackup/Personal/Pranav/College/Github%20Projects/Eskay/eskay/src/tokenizer.js) accesses `globalThis.GPTTokenizer_o200k_base` to execute exact token counts.

If the BPE dictionary is unavailable, the system safely degrades to a conservative character-based heuristic:
$$\text{Tokens}_{\text{approx}} = \left\lceil \frac{\text{Length}(T)}{4} \right\rceil$$

### 3.2 Content Item Filtering & Serialization
When processing message payloads, [`tokenizer.js`](file:///d:/OneDrive/IOMEGA/Netbackup/Personal/Pranav/College/Github%20Projects/Eskay/eskay/src/tokenizer.js) applies strict content filtering (`isCountableContentItem`):
* **Excluded**: `thinking` and `redacted_thinking` blocks (internal reasoning); `image` and `document` binary blobs.
* **Included**: `text` content blocks.
* **Deterministic Serialization**: `tool_use` (id, name, input) and `tool_result` (tool_use_id, is_error, content) structures are serialized using `stableStringify` (a recursive JSON serializer that sorts object keys alphabetically).
* **Attachments**: Reads `extracted_content` strings from file attachments.

### 3.3 $O(1)$ Message-Level Token Caching
Re-tokenizing long, linear conversations (up to 200,000 tokens) on every update causes UI latency. Eskay eliminates this with a message-level caching mechanism:

1. **Trunk Reconstruction**: Traverses backwards from `conversation.current_leaf_message_uuid` through `parent_message_uuid` pointers until reaching `ROOT_MESSAGE_ID` (`00000000-0000-4000-8000-000000000000`), then reverses the array to obtain the active chronological message sequence.
2. **Message Fingerprinting**: Computes a composite fingerprint combining string length and an 8-byte SHA-256 hash:
   $$\text{Fingerprint}(M) = \text{Length}(\text{Serialized}(M)) + ":" + \text{SHA256}(\text{Serialized}(M))_{\text{first 8 bytes hex}}$$
3. **Cache Lookup**: If the message UUID exists in `TokenCache` and the fingerprint matches, the token count is returned in $O(1)$ time without re-running BPE encoding.
4. **Pruning**: Calls `tokenCache.pruneToMessageIds(trunkIds)` on every tree update to immediately evict message UUIDs from abandoned conversation branches.

### 3.4 5-Minute Prompt Cache Lifetime Tracking
Claude caches prompt prefixes with a 5-minute time-to-live (TTL). Eskay tracks the exact timestamp (`lastAssistantMs`) of the most recent assistant message in the active trunk:
$$\text{CachedUntil} = \text{lastAssistantMs} + 300{,}000\text{ ms}$$

The UI renders an active countdown timer (`MM:SS`), giving users visibility into prompt cache validity before submitting follow-up queries.

---

## 4. Prompt Optimizer Engine (MINIMIZE vs. MAXIMIZE)

The optimization engine in [`optimizer.js`](file:///d:/OneDrive/IOMEGA/Netbackup/Personal/Pranav/College/Github%20Projects/Eskay/eskay/src/optimizer.js) provides two distinct operating modes. Both modes strictly preserve code blocks verbatim.

```
                          [Raw Input Prompt]
                                   │
                                   ▼
                   Preserve Code & Inline Blocks
               (__ESKAY_PRESERVED_BLOCK_0__, ...)
                                   │
                                   ▼
                   Sanitize Stale Metadata Wrappers
                                   │
            ┌──────────────────────┴──────────────────────┐
            ▼                                             ▼
    [MINIMIZE TOKENS]                             [MAXIMIZE EFFICIENCY]
  • Strip Polite Fillers                        • Intent Detection (6 types)
  • Remove Hedge Phrases                        • Category Scoring (45 categories)
  • Imperative Verb Replacement                 • Domain Mapping (11 + default)
  • Sentence & Word Deduplication               • 72-Persona Routing Matrix
  • 14-Step Caveman Compression                 • Better-Prompting Rewrites
            │                                   • Constraint & Format Extraction
            │                                             │
            └──────────────────────┬──────────────────────┘
                                   │
                                   ▼
                      Apply Selected Sub-Options
              (Clarify, Step, Persona, Examples, Brutal)
                                   │
                                   ▼
                    Restore Verbatim Code Blocks
                                   │
                                   ▼
                       [Optimized Prompt]
```

### 4.1 Universal Pre-Processing & Code Preservation
Before applying any text transformations:
1. **Code Extraction (`preserveCodeBlocksAndRawCode`)**:
   - Fenced markdown blocks (` ```...``` `) and inline backticks (` `...` `) are extracted and replaced with indexed placeholders (`__ESKAY_PRESERVED_BLOCK_N__`).
   - A two-pass heuristic analyzer (`isCodeLine`) scans the remaining text line-by-line to detect raw unfenced code (checking for keywords like `def`, `class`, `import`, `const`, `function`, syntax characters like `{}();=`, and code indentation), grouping contiguous lines into preserved blocks.
2. **Sanitization (`sanitize`)**:
   - Strips existing persona headers (`You are...`), trailing constraints, format specifications, chain-of-thought triggers, and sample input/output pairs to prevent duplicate nesting when re-optimizing.
3. **Verbatim Restoration (`restoreCodeBlocksAndRawCode`)**:
   - Placeholders are restored in reverse order, ensuring code formatting, indentations, and special characters remain unchanged.

---

### 4.2 "Minimise Tokens" Mode (Telegraphic NLP Compression)
Designed to reduce token overhead by 20% to 40% while preserving semantic clarity:

#### A. Regex Optimization Rules (`MINIMIZE_RULES`)
* **Courtesy & Filler Stripping**: Removes conversational openers (`please`, `could you please`, `can you`, `would you mind`, `thank you`, `kindly`).
* **Meta-Commentary Removal**: Strips phrases like `I was thinking that maybe`, `I want to ask if`, `I am wondering if`.
* **Imperative Verb Replacement**: Simplifies structures (e.g., `I would like you to explain the concept of` $\rightarrow$ `Explain `, `write a function that` $\rightarrow$ `write function that `).
* **Hedge Phrase Removal**: Strips adverbs like `basically`, `essentially`, `literally`, `generally speaking`, `sort of`, `kind of`.
* **Connector Abbreviation**: Compresses wordy connectors (`in order to` $\rightarrow$ `to`, `for the purpose of` $\rightarrow$ `for`, `with the goal of` $\rightarrow$ `to`).

#### B. Redundancy Deduplication
* **Sentence Deduplication (`deduplicateSentences`)**: Splits text on sentence boundaries and eliminates duplicate sentences based on normalized alphanumeric keys.
* **Word-Sequence Deduplication (`removeDuplicateWordSequences`)**: Runs a sliding window search to find and remove repeating n-gram word sequences ($\ge 10$ words).

#### C. 14-Step Caveman Compression (`cavemanCompress`)
The text is split into sentences and processed through 14 sequential normalization stages:
1. Strips leading filler clauses (`I just think that`, `Honestly`, `If it's not too much trouble`).
2. Strips filler openers (`Could you please`, `I need you to`, `I want you to`).
3. Strips progressive self-references (`I'm trying to`, `I'm planning to`).
4. Strips meta-instructions to self (`make sure to`, `remember to`, `do the work`).
5. Strips filler phrases (`figure out`).
6. Replaces intent phrases (`help me understand the concept of` $\rightarrow$ `explain`).
7. Stems common verbs/nouns (`takes` $\rightarrow$ `take`, `returns` $\rightarrow$ `return`).
8. Strips hedge adverbs anywhere in the sentence (`just`, `really`, `very`, `quite`, `actually`).
9. Abbreviates prepositional connectors (`due to the fact that` $\rightarrow$ `because`, `at this point in time` $\rightarrow$ `now`, `with respect to` $\rightarrow$ `re:`, `in the event that` $\rightarrow$ `if`, `on the basis of` $\rightarrow$ `based on`).
10. Strips articles (`a`, `an`, `the`) unless preceding a capitalized proper noun.
11. Strips auxiliary verbs, pronouns, and prepositions (`this`, `that`, `these`, `my`, `your`, `is`, `are`, `was`, `were`, `be`, `me`, `us`, `i`, `you`).
12. Strips redundant sentence-ending words (`work`, `works`).
13. Normalizes whitespace.
14. Capitalizes the first letter of each remaining word for clean telegraphic formatting.

---

### 4.3 "Maximise Efficiency" Mode (Semantic Presets & 72-Persona Routing Matrix)
Rather than shortening text, this mode enriches user queries with expert context and structured constraints:

#### A. Dual Intent Classification
1. **Persona Intent (`detectIntent`)**: Classifies the query into one of 6 core action types:
   * `diagnose`: Debugging, fixing, error analysis, root-cause isolation.
   * `generate`: Building, writing, drafting, creating new assets.
   * `evaluate`: Code review, critique, feedback, audits.
   * `explain`: Mentoring, conceptual explanation, architecture overviews.
   * `decide`: Trade-off comparison, technology selection, decision-making.
   * `transform`: Refactoring, restructuring, translation, simplification.
2. **Structured Intent Type (`detectIntentType`)**: Evaluates query patterns with confidence scoring across 6 high-level intent categories: `learn_concept`, `review_critique`, `debug_fix`, `decide_choose`, `generate_create`, `plan_architect`, or `default`.

#### B. 45 Specialized Categories & Ambiguity Disambiguation
[`detectCategory`](file:///d:/OneDrive/IOMEGA/Netbackup/Personal/Pranav/College/Github%20Projects/Eskay/eskay/src/optimizer.js#L191) evaluates incoming prompts against 45 weighted category profiles, including:

| Category Domain Group | Specialized Categories |
|---|---|
| **Software & Systems** | `code`, `database_architecture`, `system_design`, `api_design`, `cloud_architecture`, `devops`, `cybersecurity`, `mobile`, `qa_testing`, `open_source_review` |
| **Data & AI** | `data_science`, `rag_architecture`, `data_engineering`, `prompt_engineering` |
| **Business & Strategy** | `business`, `startup_founder`, `venture_capital`, `pitch_deck`, `product_management`, `procurement` |
| **Finance & Legal** | `financial_analysis`, `trading`, `legal` |
| **Marketing & Growth** | `marketing`, `sales`, `seo`, `youtube_strategy`, `social_media`, `personal_brand` |
| **Career & Academic** | `resume`, `interview`, `career_strategy`, `academic_editing`, `research`, `math_physics`, `exam` |
| **Design, Content & Life**| `design`, `ux_research`, `creative_writing`, `translation`, `coaching`, `medical`, `government_policy`, `community_management`, `critical_review` |

**Ambiguity Guardrails (`AMBIGUOUS_TERMS`)**:
To prevent false-positive category triggers on polysemous words, positive and negative regex guards are applied:
* `resume`: Distinguishes "review my resume / CV" (positive) from "resume the download / script" (negative).
* `design`: Distinguishes "critique this UI mockup design" (positive) from "by design" or "system design" (negative).
* `model`: Distinguishes "train PyTorch ML model" (positive) from "role model" or "business model" (negative).

#### C. The 72-Persona Routing Matrix (`PERSONA_MATRIX`)
Categories map via `CATEGORY_TO_DOMAIN_MAP` into 11 primary domains (`code`, `database`, `design`, `resume`, `marketing`, `writing`, `finance`, `legal`, `medical`, `data_science`, `research`) plus `default`.

The `PERSONA_MATRIX` defines $12 \text{ domains} \times 6 \text{ intents} = 72$ fine-grained expert persona strings. For example:
* `code` + `diagnose` $\rightarrow$ *"a senior software engineer debugging a critical production outage with 10,000 active users experiencing 500 errors..."*
* `database` + `generate` $\rightarrow$ *"a lead database architect designing the schema for a high-throughput transaction system processing millions of rows..."*
* `legal` + `evaluate` $\rightarrow$ *"a corporate technology counsel reviewing an agreement before signing..."*

#### D. The "Learn Concept" Specialized Archetype (`buildLearnConceptPrompt`)
If `detectIntentType` identifies a `learn_concept` request with high confidence ($\ge 1$) and extracts a topic via `extractTopic`, it constructs a 4-part structured prompt:
1. A precise definition in 3 sentences or fewer.
2. What is IN scope (listing every distinct concern with a rationale).
3. What is commonly MISTAKEN for the topic.
4. Boundaries where the topic begins and ends.
5. Domain-specific concrete examples derived from `LEARN_FLAVOR`.

#### E. 18 Semantic Better-Prompting Rules (`applyBetterPromptingRules`)
Applies semantic replacements to convert unstructured queries into high-signal instructions (e.g., `"explain it to me"` $\rightarrow$ `"Act as [persona]"`, `"what is it?"` $\rightarrow$ `"Give me non-obvious angles."`, `"make me a summary"` $\rightarrow$ `"I want a non-generic answer."`).

#### F. Automatic Constraints & Output Formats
* **Constraint Extraction (`extractConstraints`)**: Detects output length limits (`under 50 lines`), programming language versions (`Python 3.11`, `React 18`), and negative constraints (`no external libraries`, `no comments`).
* **Format Detection (`detectFormat`)**: Automatically infers target format (`code block with inline comments`, `bulleted list`, `markdown table`, or `concise paragraphs`).

#### G. Interactive Modifier Toggles (Sub-Options)
Users can toggle 8 modifiers via the UI:
1. **Ask Clarification (`clarify`)**: Injects `"If anything is unclear, ask me before answering."`
2. **Step-by-Step Thinking (`step`)**: Injects `"Think through this step by step."`
3. **Set Persona (`persona`)**: Prepends the inferred domain/intent persona archetype.
4. **One-Shot Example (`oneshot`)**: Appends an input/output demonstration template (`[SAMPLE_INPUT] -> [SAMPLE_OUTPUT]`).
5. **Multi-Shot Examples (`multishot`)**: Appends three demonstration templates (mutually exclusive with one-shot).
6. **Specify Format (`format`)**: Appends explicit formatting requirements (`Format: <detected format>`).
7. **Request Context (`context`)**: Injects `"Tell me if you need more context to answer well."`
8. **Brutal Mode Switch (`brutal`)**: Injects `"Provide a brutal, honest, and completely unglazed critique. Do not sugarcoat, soften, or glaze any observations..."`

---

## 5. Local Vector-Backed Memory Layer & Consolidation

Eskay implements an on-device, vector-backed episodic memory architecture that persists key facts, constraints, decisions, and code snippets in IndexedDB, allowing users to transfer context across chat sessions.

```
Active Chat Messages
        │
        ▼
contextExporter.js (Segment & Classify)
  ├── Goals
  ├── Decisions & Accomplishments
  ├── Constraints
  ├── Code Snippets
  └── Next Steps / Questions
        │
        ▼
384-d Polynomial Feature Hashing (vectorStore.js)
        │
        ▼
IndexedDB Storage (EskayMemoryDB.records)
        │
        ▼
Automated Consolidation (consolidate.js)
  • Compare pairwise cosine similarity of same type
  • If similarity > 0.85 ──► Delete older record, keep newer
        │
        ▼
Download MASTER_PROMPT.md  <───  Ready for cross-session handoffs
```

### 5.1 Retrieval-Based Memory vs. Pure Summarization

| Evaluation Metric | Retrieval-Based Memory (Eskay) | Pure LLM Summarization |
|---|---|---|
| **Information Loss** | **Zero** for stored records; exact code snippets and constraints preserved verbatim. | **High**; compresses text, discarding specific parameters and code. |
| **Context Overhead** | **Low**; injects only top-$k$ relevant records ($k=5$). | **High**; summaries grow linearly with conversation depth. |
| **Execution Cost** | **Zero API cost**; local feature hashing on client CPU ($<2\text{ms}$). | **High token cost**; requires recurring remote LLM API calls. |
| **Cross-Session Portability**| **Seamless**; exports structured `MASTER_PROMPT.md` handoff documents. | **Manual**; requires copy-pasting chat transcripts. |

### 5.2 Schema Definition & Validation (`schema.js`)
All memory records conform to the schema defined in [`schema.js`](file:///d:/OneDrive/IOMEGA/Netbackup/Personal/Pranav/College/Github%20Projects/Eskay/eskay/memory/schema.js) and are validated before any IndexedDB transaction:

```json
{
  "id": "chat-uuid-decision-1725360000000-a1b2c3d4e",
  "sessionId": "chat-uuid",
  "timestamp": 1725360000000,
  "type": "goal | decision | constraint | snippet | nextStep",
  "text": "The database schema must use PostgreSQL UUIDs for all primary keys.",
  "embedding": [0.0512, -0.0821, 0.0, ..., 0.1142],
  "sourceMessageIndex": 4
}
```

### 5.3 Deterministic 384-Dimensional Feature Hashing (`vectorStore.js`)
To avoid downloading large model binaries (~23MB) or depending on external APIs, Eskay implements a deterministic, 384-dimensional polynomial feature hashing algorithm.

```
Input String
     │
     ▼
Tokenize words via /\b\w+\b/g
     │
     ▼
For each word: Compute 32-bit Polynomial Hash (Multiplier = 31)
     │
     ▼
Map Hash to Vector Dimension Index:  Index = |hash| % 384
     │
     ▼
Increment Vector Dimension:  v[Index] += 1
     │
     ▼
Apply L2 Euclidean Normalization:  e = v / ||v||2
```

#### Mathematical Formulation
Given an input text $T$, it is lowercased and tokenized into a word sequence $W = (w_1, w_2, \dots, w_n)$. An empty vector $\mathbf{v} \in \mathbb{R}^{384}$ is initialized: $\mathbf{v} = \mathbf{0}$.

For each word token $w$ with character length $L$:
$$\text{hash}(w) = \left( \sum_{i=0}^{L-1} \text{charCodeAt}(w_i) \cdot 31^{L-1-i} \right) \pmod{2^{32}}$$

The target dimension index is mapped via modular arithmetic:
$$\text{Index} = |\text{hash}(w)| \pmod{384}$$

The coordinate is incremented:
$$\mathbf{v}_{\text{Index}} \leftarrow \mathbf{v}_{\text{Index}} + 1$$

The vector is normalized using Euclidean $L_2$ norm:
$$\mathbf{e} = \frac{\mathbf{v}}{\|\mathbf{v}\|_2}, \quad \text{where } \|\mathbf{v}\|_2 = \sqrt{\sum_{j=0}^{383} \mathbf{v}_j^2}$$

### 5.4 IndexedDB Vector Store (`vectorStore.js`)
* **Database Name**: `EskayMemoryDB` (Version `1`).
* **Object Store**: `records` (Key path: `id`).
* **Indexes**: `sessionId`, `type`, `timestamp`.
* **Cosine Similarity Computation**:
  $$\text{Similarity}(\mathbf{q}, \mathbf{d}) = \mathbf{q} \cdot \mathbf{d} = \sum_{i=0}^{383} \mathbf{q}_i \mathbf{d}_i$$
* **Query Search**: The `search(queryEmbedding, limit = 5, options)` method computes dot-product similarity against candidate records, filters out weak matches ($\text{similarity} \le 0.10$), and returns the top-$k$ highest scoring records.

### 5.5 Context Extraction & Handoff Generation (`contextExporter.js`)
When the user clicks `Retrieve Context`:
1. **Tree/DOM Parsing**: Traverses the active conversation trunk (or falls back to DOM scraping).
2. **Entity Classification**:
   - **Primary Goal**: Extracts the user's opening non-greeting prompt.
   - **Accomplishments & Decisions**: Scans assistant messages for completion markers (`✅`, `completed`, `implemented`, `fixed`, `let's use`, `we decided`).
   - **Constraints**: Isolates sentences containing constraint keywords (`must`, `should`, `limit`, `constraint`, `cannot`, `do not`).
   - **Code Snippets**: Formats extracted code blocks with language tags (`Language: {lang}\n\`\`\`{lang}\n{code}\n\`\`\``).
   - **Next Steps**: Extracts pending checklist items (`todo`, `next`, `remaining`, `🔄`, `open questions`).
3. **Database Indexing**: Computes 384-d embeddings for all candidate records and writes them to IndexedDB.
4. **Auto-Consolidation**: Automatically executes `consolidate.js` to deduplicate records.
5. **Document Generation**: Formats and triggers a browser download of [`MASTER_PROMPT.md`](file:///d:/OneDrive/IOMEGA/Netbackup/Personal/Pranav/College/Github%20Projects/Eskay/Docs/MASTER_PROMPT.md), including primary goals, accomplishments, constraints, key decisions, code snippets, handoff continuation prompts, and full chat transcripts.

### 5.6 Memory Recall Injection
When the user clicks `Recall Memory`:
1. Computes the 384-d embedding of the current textarea input.
2. Queries IndexedDB for the top-5 most similar historical records ($\text{similarity} > 0.10$).
3. Injects the retrieved facts into the active chat textarea within `<eskay-memory>` tags:

```markdown
<eskay-memory>
### Relevant Context from Past Sessions:
- **[GOAL]**: Build a high-performance token counter extension for developer productivity.
- **[CONSTRAINT]**: All vector computations must execute locally on the client machine.
- **[DECISION]**: Use IndexedDB for storage and 384-d polynomial feature hashing for embeddings.
</eskay-memory>
```

### 5.7 Automated Memory Consolidation (`consolidate.js`)
To prevent memory database bloat over long-term usage:
1. Fetches all stored memory records from `EskayMemoryDB`.
2. Groups records by `type` and performs pairwise cosine similarity comparisons.
3. If two records share the same type and have $\text{similarity} > 0.85$:
   - The newer record (higher timestamp $\ge$) is retained.
   - The older superseded record is deleted from IndexedDB.
4. Consolidation executes automatically after every context retrieval and can be triggered manually via the toolbar `Consolidate` button.

---

## 6. Trajectory Visualizer & Debugger

Eskay provides both an in-extension modal ([`trajectoryVisualizer.js`](file:///d:/OneDrive/IOMEGA/Netbackup/Personal/Pranav/College/Github%20Projects/Eskay/eskay/src/trajectoryVisualizer.js)) and a standalone web tool ([`trajectory_viewer.html`](file:///d:/OneDrive/IOMEGA/Netbackup/Personal/Pranav/College/Github%20Projects/Eskay/trajectory_viewer.html)) for inspecting conversation dynamics.

```
┌────────────────────────────────────────────────────────────────────────┐
│                        Eskay Trajectory Inspector                      │
├────────────────────────────────────────────────────────────────────────┤
│ [Live Chat Trunk Badge]                [Filter: All | Human | Assistant]
├────────────────────────────────────────────────────────────────────────┤
│ ┌─ Message 1 (User) ─────────────────────────────── 42 tokens ───────┐ │
│ │ "Write a Python script for thread-safe LRU caching..."             │ │
│ └────────────────────────────────────────────────────────────────────┘ │
│ ┌─ Message 2 (Assistant) ────────────────────────── 418 tokens ──────┐ │
│ │ "Here is a complete thread-safe implementation using threading.Lock"│ │
│ │ ┌─ [Code Block: python] ─────────────────────────────────────────┐ │ │
│ │ │ class ThreadSafeLRUCache: ...                                  │ │ │
│ │ └────────────────────────────────────────────────────────────────┘ │ │
│ └────────────────────────────────────────────────────────────────────┘ │
├────────────────────────────────────────────────────────────────────────┤
│ Statistics: 2 Messages · 460 Total Tokens · 1 Code Block               │
└────────────────────────────────────────────────────────────────────────┘
```

* **Trunk Inspection**: Visualizes message sequences, role indicators (User vs. Assistant), and per-message token counts.
* **Tool & Artifact Rendering**: Formats structured tool execution blocks, tool responses, and syntax-highlighted code blocks.
* **Knowledge Entity View**: Displays segmented memory records (goals, decisions, constraints, next steps) extracted from the active session.
* **Export Capability**: Allows one-click export of the inspected trajectory to markdown format.

---

## 7. Evaluation & Differential Testing Frameworks

Eskay maintains a suite of automated unit, regression, differential, and benchmark tests to validate classification accuracy and memory recall before merging builds.

```
                               ┌────────────────────────────────┐
                               │       Eskay Test Suites        │
                               └───────────────┬────────────────┘
                                               │
             ┌───────────────────┬─────────────┴─────┬───────────────────┐
             ▼                   ▼                   ▼                   ▼
     ┌───────────────┐   ┌───────────────┐   ┌───────────────┐   ┌───────────────┐
     │ Persona &     │   │ Differential  │   │ Consolidation │   │ LongMemEval   │
     │ Intent Tests  │   │ Testing Suite │   │ Verification  │   │ Vector Recall │
     ├───────────────┤   ├───────────────┤   ├───────────────┤   ├───────────────┤
     │ • 33+ Prompts │   │ • Raw vs Min  │   │ • Near-dup    │   │ • Multi-sess  │
     │ • 60+ Intent  │   │ • Raw vs Max  │   │   pruning     │   │   seeding     │
     │   Cases       │   │ • Brutal Diff │   │ • Timestamp   │   │ • Top-1 Cos   │
     │ • ≥90% Target │   │ • Token Delta │   │   retention   │   │ • ≥80% Target │
     └───────────────┘   └───────────────┘   └───────────────┘   └───────────────┘
```

### 7.1 Test Suites Summary

| Test Harness | Target File | Verification Metric | Description |
|---|---|---|---|
| **Domain & Persona Routing** | [`test/persona-test-harness.js`](file:///d:/OneDrive/IOMEGA/Netbackup/Personal/Pranav/College/Github%20Projects/Eskay/test/persona-test-harness.js) | $\ge 90\%$ Domain Accuracy | Evaluates domain and persona routing accuracy against [`test/persona-cases.json`](file:///d:/OneDrive/IOMEGA/Netbackup/Personal/Pranav/College/Github%20Projects/Eskay/test/persona-cases.json) across expert and low-context novice queries. |
| **Intent Disambiguation** | [`test/intent-test-runner.js`](file:///d:/OneDrive/IOMEGA/Netbackup/Personal/Pranav/College/Github%20Projects/Eskay/test/intent-test-runner.js) | $\ge 90\%$ Intent Accuracy | Evaluates structured intent detection and keyword disambiguation (`resume`, `design`, `model`) against [`test/intent-disambiguation-cases.json`](file:///d:/OneDrive/IOMEGA/Netbackup/Personal/Pranav/College/Github%20Projects/Eskay/test/intent-disambiguation-cases.json). |
| **Differential Testing** | [`test/differential-tester.js`](file:///d:/OneDrive/IOMEGA/Netbackup/Personal/Pranav/College/Github%20Projects/Eskay/test/differential-tester.js) | Mode & Token Deltas | Compares outputs across MINIMIZE, MAXIMIZE, and Brutal modes on benchmark prompts, verifying token savings and persona stability. |
| **Memory Consolidation** | [`test/consolidation-test-runner.js`](file:///d:/OneDrive/IOMEGA/Netbackup/Personal/Pranav/College/Github%20Projects/Eskay/test/consolidation-test-runner.js) | 100% Prune Accuracy | Validates that near-duplicate records ($>0.85$ cosine similarity) are pruned while retaining recent timestamps. |
| **LongMemEval Vector Recall** | [`eskay/eval/recall_eval.js`](file:///d:/OneDrive/IOMEGA/Netbackup/Personal/Pranav/College/Github%20Projects/Eskay/eskay/eval/recall_eval.js) | $\ge 80\%$ Retrieval Accuracy | Multi-session retrieval benchmark in [`eskay/eval/eval_runner.html`](file:///d:/OneDrive/IOMEGA/Netbackup/Personal/Pranav/College/Github%20Projects/Eskay/eskay/eval/eval_runner.html) testing top-1 recall across diverse seeded sessions in [`eskay/eval/testset.json`](file:///d:/OneDrive/IOMEGA/Netbackup/Personal/Pranav/College/Github%20Projects/Eskay/eskay/eval/testset.json). |
| **Interactive Test Runner** | [`test_runner.html`](file:///d:/OneDrive/IOMEGA/Netbackup/Personal/Pranav/College/Github%20Projects/Eskay/test_runner.html) | All Unit Assertions | Comprehensive browser-based test suite validating optimizer transforms, schema validators, and persona inference. |

---

## 8. Major Project Product Transition Roadmap (Eskay v3)

The Major Project Plan and SRS structure the evolution of Eskay from the v1 heuristic Claude.ai utility (Sections 1–7) to **Eskay v3**, a **patentable product** delivering distilled, on-device **prompt expansion** with an explicit **Ask-or-Expand Ambiguity Gate** usable before pasting into any target LLM. *(Note: Eskay v3 supersedes the earlier planned Eskay v2 deletion-only compression concept.)*

```
  [ Eskay v1 (Implemented Baseline) ]
  • Rule-based regex token minimizer & caveman compression
  • Heuristic keyword & category persona routing
  • 384-dimensional polynomial feature hashing vector store
  • IndexedDB memory persistence & auto-consolidation
               │
               ▼
  [ Eskay v3 (Active Product & Patent Target) ]
  • Ambiguity Classifier + Single Clarifying Question Gate (Ask vs. Expand)
  • Versioned Domain Schema Selector (Creative/Concept, SRS, Marketing, Generic)
  • Distilled Student Expansion Model (60M–350M, INT8 ONNX Runtime Web, <= 3–5s)
  • Constrained / Template-Guided Decoding enforcing fixed schema sections
  • On-Device Personalization (verbosity, ambiguity threshold, domain defaults)
  • Optional Opt-In "Full-Power Mode" Hosted Fallback + Offline Eval Harness
```

### 8.1 Distilled Schema-Guided Expansion & Ambiguity Gate
* **Dataset Distillation**: Compiles 6,000–10,000 rough, underspecified prompts across 3–4 fixed domains; uses the Claude teacher API to generate (a) ambiguity labels and affected high-impact slots, (b) the single highest-information-gain clarifying question, and (c) full schema-conforming expansions (raw and clarified), with automated schema validation and a dataset card.
* **Student Training & Constrained Decoding**: Fine-tunes a compact 60M–350M backbone (selected after early ONNX Runtime Web latency benchmarking) and enforces schema section headers/ordering via constrained or template-guided decoding.
* **Quantization & Execution**: Exports models to INT8 quantized ONNX weights bundled inside the Manifest V3 popup/side-panel extension (`onnxruntime-web` with local WASM/WebGPU), targeting <= 3–5s end-to-end latency on mid-range laptops with zero server dependency.

### 8.2 On-Device Personalization & Full-Power Fallback
* **Local Personalization**: Tracks per-section user edits, clarifying-question answers vs. skips, accept vs. regenerate signals, and domain usage strictly in local storage (`chrome.storage.local`) to adapt section verbosity, the ambiguity-gate threshold, and domain defaults — with a user-accessible reset option (`FR-PER-1..4`).
* **Optional Full-Power Mode**: Provides an explicit opt-in toggle with network/API cost disclosure that invokes the hosted teacher model over HTTPS using the exact same schema and ambiguity-gate logic (`FR-FBK-1..3`, `NFR-REL-2`).
* **Offline Product & Patent Evaluation Harness**: A dev-only harness (never shipped in the extension) runs blinded downstream-execution evaluations (H1 distillation fidelity, H2 value-add over raw prompting, H3 elicitation vs. guessing), ablations, and 3-tier hardware latency benchmarks to validate product performance and support patent claims.

---

## 9. Key Technical Q&A Reference

This quick-reference section addresses critical technical questions for presentations, architecture reviews, and viva examinations.

### Q1: How does network interception function within Manifest V3's isolated extension sandbox?
Content scripts cannot directly intercept `window.fetch` or read page-level variables because they run in an isolated execution world. Eskay overcomes this by injecting `inject.js` into the page's DOM (Main World context) at `document_start`. `inject.js` wraps `window.fetch` to intercept Claude's JSON API responses (such as conversation trees) and SSE streams (message limit quotas), passing payloads back to the content script via asynchronous `window.postMessage` envelopes with unique request IDs and timeout guards.

### Q2: Why use a 384-dimensional polynomial feature-hashing algorithm instead of a standard transformer embedding model?
Standard transformer embedding models (e.g., `@xenova/transformers` with MiniLM) require downloading a ~23MB model binary on initial load. The polynomial feature-hashing algorithm requires zero network downloads, executes on the CPU in under 2ms, runs 100% locally with zero external dependencies, and provides sufficient cosine similarity signal for categorized goals, decisions, constraints, and code snippets.

### Q3: How does message-level token caching prevent browser UI lag in long chats?
Re-tokenizing long, linear chat histories (up to 200,000 tokens) on every user stroke is computationally expensive. Eskay implements message-level token caching in `tokenizer.js`. It serializes countable content items and computes a SHA-256 fingerprint for each message. Unmodified messages in the conversation trunk are read from `TokenCache` in $O(1)$ time, keeping total token calculation latency under 15ms.

### Q4: How does memory consolidation prevent database bloat over time?
When memories are indexed, `consolidate.js` computes pairwise cosine similarity between all stored records of the same type (`goal`, `decision`, `constraint`, `snippet`, `nextStep`). If two records have a similarity score $> 0.85$, it keeps the newer record (higher timestamp) and deletes the older duplicate from IndexedDB.

### Q5: How are code blocks protected during prompt compression?
`preserveCodeBlocksAndRawCode` extracts fenced code blocks (` ```...``` `), inline code (` `...` `), and unfenced multi-line code identified via two-pass syntax analysis (`isCodeLine`), replacing them with temporary indexed tokens (`__ESKAY_PRESERVED_BLOCK_N__`). After text compression or persona enrichment is complete, `restoreCodeBlocksAndRawCode` reinserts all code blocks verbatim.

### Q6: How does Eskay calculate 5-hour and 7-day session usage limits?
Eskay intercepts the `/usage` endpoint response and Claude's Server-Sent Event (SSE) streams. It parses the `message_limit` data structures to extract utilization percentages and reset timestamps for both the rolling 5-hour session window and the 7-day weekly window, dynamically rendering usage progress bars and reset countdowns in the UI toolbar.

---

*Eskay Architecture Blueprint — Maintained by the Eskay Core Engineering Team.*
