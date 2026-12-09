# Job Search & Application Assistant: Project Brief

Personal project and learning exercise: an app that finds suitable job offers and tailors application documents (CV, cover letter) to a chosen offer, built with agentic/LLM workflows on **free, swappable models**.

Compiled from a planning conversation (Dec 2026) and revised 2026-12-09. Model names, sizes, limits and benchmarks are time-sensitive. Re-verify them before relying on them.

Decision IDs (D1–D13) and finding IDs (I1, V2, …) refer to the review that produced this revision (2026-12-09). The review is kept in private notes and is not part of the repository; the decisions themselves are recorded in this brief.

---

## 1. Goals and constraints

- **Goal:** find suitable job offers, and adapt application documents to a chosen offer.
- **Market:** the EU job market. The target is an on-site or hybrid job within a set radius of the home city in Poland, or a remote job open to EU residents. Postings in **Polish, English and German** are in scope.
- **Also a learning exercise:** LLM pipelines, structured output, tool calling, evals, permissions.
- **Free models only.** Local via Ollama first; free hosted tiers optional, for public data only.
- **Model-agnostic:** swapping models should need config changes, not app rework.
- **Human in the loop:** nothing is sent or submitted without explicit approval.
- **Data sensitivity:** the CV and master profile are personal data. Any task that sees them runs locally, with no exceptions (§7).
- **Outputs:** PDF only (CV and cover letter), rendered with Typst. No DOCX.

### Developer background
Solid Python (multithreading, multiprocessing, API building), PostgreSQL, among other skills.

### Hardware and environment
- CPU: Intel i7-9750H @ 2.60 GHz (laptop)
- RAM: 16 GB
- GPU: NVIDIA RTX 2060 (laptop), **6 GB VRAM**
- Windows 10. Ollama works (native). Docker and PostgreSQL are available.
- Run Postgres in Docker. Cap the WSL2 VM's memory (`.wslconfig`, for example `memory=4GB`) so Docker doesn't compete with Ollama for RAM.

---

## 2. Architecture: a pipeline with LLM steps, not a free-roaming agent

Most of the app is a deterministic pipeline with LLM calls inside it. Agentic behaviour (the model choosing tools and order) belongs only in a few named places.

1. **Collect** job postings (no LLM): APIs, e-mail alerts, one-click capture (§6.1).
2. **Extract** structured data from each posting (LLM, no tools, no profile access).
3. **Match/score** against the user's profile: hard filters in code, graded requirement coverage, LLM re-rank of the top N (§6.2).
4. **Tailor** the CV (selection) and cover letter (planned, bounded prose) to a chosen offer (§5.4).
5. **Review** by the human, then render to PDF (§6.4).

Agentic places, built later (§9 step 7):
- **Company research:** given a shortlisted posting, the model may fetch allowlisted URLs and read cached postings to summarise the employer. This is the first consumer of the dispatch loop and TaskPolicy (§7). It sees no profile data.
- **Critique-and-revise loop** for tailored documents: optional, local only.

### Core skills to practice
- Structured output (Pydantic schemas)
- Tool/function calling (company research, §7)
- Prompts as code: template files under `prompts/`, versioned by git like all other source
- Evaluation (test set, metrics, CI gate)
- Human-in-the-loop design

---

## 3. Model-agnostic design

- One interface: `complete(messages, schema, task) -> result`. It is **hand-rolled** (D2). Writing it once is educational, and it keeps the dependency surface small.
- Behind it are **two adapters**:
  - **Native Ollama** (`/api/chat`). It needs per-request `options.num_ctx`, `think`, the `format` JSON schema, `keep_alive`, and the model digest for provenance. Ollama's OpenAI-compatible `/v1` endpoint can't set the context size per request, so the native API is the default for local models.
  - **OpenAI-compatible** (the `openai` SDK with a different `base_url`) for hosted providers. Most free tiers speak it, though some only partly (for example Gemini's compatibility layer).
- Model names, endpoints, sampling parameters and keys live in **config**, never in code. Keys come from the environment (see the conventions' secrets rules).
- Each task is registered with its schema, prompt file, default model and **`data_sensitivity`** (`local_only` | `hosted_ok`). The router refuses to send a `local_only` task to a hosted endpoint, **including as a fallback**.
- Avoid provider-specific features in core logic. They live in the adapters.
- The abstraction layer, not each feature, handles schema validation, retry with the error message, and a sensitivity-aware fallback chain.
- Weaker models are flaky at strict JSON and tool calling, so build validation and retry in from the start.
- **Why not LiteLLM:** it would hide the adapter differences being learned. Its PyPI package was also compromised twice in 2026 (a credential stealer in March, and a reported second incident in October). If any LLM-infrastructure dependency is added later, pin exact versions with hashes in `constraints.txt`.

### 3.1 Free hosted tiers

Use them for posting-only tasks: extraction comparisons, and fallback for extraction. Terms differ and change often. For example:
- Google's Gemini API free tier may use unpaid traffic to improve products outside the EEA.
- Mistral's free tier trains on data unless you opt out.
- OpenRouter's free models vary per model.

Rate and daily limits reported by blogs disagree. A **research task** (§9 step 2) produces `docs/hosted_tiers.md` with a "last verified" date. For each provider it records:
- the models offered free, and the context caps
- rate and daily limits
- the OpenAI-compatible base URL, and how complete that compatibility is
- structured-output (`response_format`) and tool-calling support
- data-use and training terms, and whether being in the EEA changes them
- how to get access (key, account, credit card or not)

Starting candidates: Groq, Cerebras, OpenRouter `:free` models, GitHub Models, Gemini API, Mistral free tier, Hugging Face Inference Providers, Cloudflare Workers AI. Verify everything against each provider's own docs.

---

## 4. What fits on this hardware (6 GB VRAM, 16 GB RAM)

Rough rule: a Q4-quantised model needs ~0.55–0.6 GB per billion parameters for its weights, **plus the KV cache**, plus about 0.3–0.5 GB of runtime overhead.

**KV cache arithmetic** (this settles the "5–6 vs 8 GB" disagreement). Per token, the cache holds 2 (K and V) × layers × KV heads × head dim × bytes per value. For Qwen3-8B (36 layers, 8 KV heads, head dim 128, fp16) that is ≈ 144 KB/token. An 8K context therefore costs ≈ 1.1 GB on top of ~5 GB of weights, so the model spills partly to the CPU on a 6 GB card. The difference between sources is the context size they assumed.

Mitigations:
- Enable `OLLAMA_FLASH_ATTENTION=1` and `OLLAMA_KV_CACHE_TYPE=q8_0`. This roughly halves the KV cache. Check the effect on quality with the eval set.
- On a laptop, drive the display from the integrated GPU so the RTX 2060 doesn't hold desktop buffers. Check free VRAM with `nvidia-smi` before loading.
- Keep inputs small. Extraction sees one cleaned posting. Tailoring sees the structured posting and the relevant profile items, not raw text.
- Polish and German take more tokens per word than English. Measure real token counts per language.

| Tier | Size | Behaviour on this card |
|---|---|---|
| Fully on GPU | ≤ 4–5B at Q4 | Fast (tens of tok/s), room for 8K+ context |
| At the edge | 7–9B at Q4 | ~5–6.6 GB of weights. With realistic context, some layers spill to the CPU. Speed drops sharply, so measure it. |
| Partial offload | 12–14B at Q4 (~8–9 GB) | Works but slowly. Batch jobs only. |
| Not practical | 24B+ dense; large MoE | Don't fit in 6 GB VRAM + 16 GB RAM together |

Notes:
- **Set the context size explicitly, always.** Ollama's default depends on the version and the VRAM (the FAQ says 4096; newer builds pick a tier by VRAM), and Ollama **silently truncates** longer input. Use native `options.num_ctx` per request. For `/v1`, set `OLLAMA_CONTEXT_LENGTH` server-wide. Check the server log for the effective value.
- MoE models: the limit is total memory, not speed. A 30B-A3B model at Q4 needs ~18 GB for its weights, more than the 22 GB of VRAM + RAM minus the OS and Docker can spare. Models with ~3B active parameters run acceptably from CPU RAM when they fit. Small MoEs (a few GB in total) are worth trying.
- **Bake-off candidates** (D4): see §4.1.
- **Thinking mode** (Qwen3 and Qwen3.5 hybrids): disable it for extraction (`think: false`). Test structured output with thinking both on and off for each model. Reports differ on how `format` and `think` interact, including an open Ollama issue for qwen3.5.
- **Language** is a first-order factor. Small models degrade on Polish and German, so the bake-off scores each language separately.
- **Privacy:** see §1 and §7. Profile data never leaves the machine.

### 4.1 Models to benchmark (build step 3)

The proposed list, as of 2026-12-09. Sizes are approximate Q4 downloads from Ollama's library and blog roundups; check each tag (and the minimum Ollama version) before pulling.

**Chat models**

| Tier | Model | Ollama tag | ~Size | Why it's on the list |
|---|---|---|---|---|
| Fast (fully on GPU) | Qwen3.5-4B | `qwen3.5:4b` | 3.4 GB | Newest small Qwen (Mar 2026). Multilingual, tool calling, hybrid thinking. The likely default for extraction. |
| Fast | Gemma 4 E4B | `gemma4:e4b` | verify | Google, Apr 2026. Strong multilingual scores for its size. |
| Fast | Ministral 3 3B | `ministral-3:3b` | verify | Mistral, Dec 2025, Apache 2.0. European-language focus, tool calling. |
| Fast | Phi-4-mini 3.8B | `phi4-mini` | ~2.5 GB | Control: good at structured output, English-centric. Shows how much the multilingual models gain on PL/DE. |
| Edge (partial offload) | Qwen3-8B | `qwen3:8b` | 5.2 GB | The original brief's pick. The reference baseline. |
| Edge | Ministral 3 8B | `ministral-3:8b` | 6.0 GB | The strongest European-language candidate at this size. Expect some offload; needs a recent Ollama. |
| Edge | Qwen3.5-9B | `qwen3.5:9b` | 6.6 GB | The local quality ceiling. Expect offload and low tok/s; viable for batch steps only. |
| Polish specialist | Bielik v3 4.5B | GGUF from Hugging Face, imported with a Modelfile | ~3 GB | Polish-native tokenizer and training. Tests whether PL-specific beats multilingual on PL postings. |
| CI smoke only | Gemma 4 E2B or Qwen3.5-0.8B | `gemma4:e2b` / `qwen3.5:0.8b` | small | Runs on a CPU runner. Not benchmarked for quality. |
| Hosted ceiling (posting-only tasks) | Best free model from `docs/hosted_tiers.md` | n/a | n/a | An upper bound for extraction, to show how far local is from it. |

**Embedding models**

| Model | Ollama tag | Notes |
|---|---|---|
| Qwen3 Embedding 0.6B | `qwen3-embedding:0.6b` | 100+ languages; scored above bge-m3 on cross-lingual tasks in one benchmark |
| BGE-M3 | `bge-m3` | Proven multilingual and cross-lingual baseline |
| EmbeddingGemma 300M | `embeddinggemma` (verify) | Smallest; runs comfortably next to a chat model |

**Protocol**
1. **Screen** every chat model on extraction over the full 30-posting set, at a fixed `num_ctx` (8K) and the KV-cache settings above. Measure:
   - JSON-valid rate before retry
   - field accuracy **per language**
   - tok/s and peak VRAM (`nvidia-smi`)
   - whether thinking on or off matters for that model
2. **Shortlist** the top 3 by accuracy, using speed as the tie-break. Run them on requirement grading (§6.2) and on PL/DE rephrasing. You judge the rephrasing blind (labels hidden), because prose quality in Polish and German is hard to measure automatically.
3. **Pick per task.** Extraction, grading and prose may each get a different model. Record the choice and the eval run IDs in config.
4. **Embeddings:** a small retrieval test (requirement → profile item, across languages). Pick the best model that doesn't force the chat model out of VRAM.
5. **Re-run** the screen when a new model family appears or Ollama changes significantly. The eval harness makes this cheap.

---

## 5. Compensating for small models

Principle: **make each LLM call small, narrow and checkable; push everything else into code.**

1. **Constrain output, then validate anyway.** Pass the Pydantic JSON schema in Ollama's `format` field. Constrained decoding prevents most syntax errors, but not all:
   - output cut off by `num_ctx` or `num_predict` is still invalid
   - not every JSON Schema keyword is enforced
   - think/format interactions vary by model and version

   So always validate with Pydantic. Check semantics in code (for example salary min ≤ max), and retry with the error message. Where you can, build schemas **dynamically**, for example `enum` / `Literal` of the valid profile item IDs, so invalid IDs can't be generated. Describe the schema in the prompt too, because the constraint alone doesn't explain the fields to the model.
2. **Decompose.** Use several narrow calls (extract requirements, grade each, compare) instead of one big prompt. Prefer flat, small schemas over nested ones.
3. **Replace judgment with code.**
   - Matching: hard filters in code; embeddings to shortlist evidence; the LLM only grades narrow pairs and re-ranks (§6.2).
   - Pre-process postings before the model sees them: strip HTML and boilerplate, and detect the language in code.
4. **Tailoring = selection, not generation.**
   - **CV:** a master profile as structured data with an **ID per item** (§6.3). The model outputs which IDs to include, their order, and the keywords to emphasise. Rephrasing is a separate bounded call that code verifies: numbers, company names and dates must exist in the source bullet. Show a diff against the master profile.
   - **Cover letter** (generation, so it gets more structure):
     1. A **plan** call outputs the posting requirements to address and the profile item IDs that support them (schema-constrained, enum of IDs).
     2. A bounded **prose** call writes the paragraphs from that plan only. It writes in the posting's language, inside a fixed letter skeleton.
     3. **Code checks:** every number, date, employer and skill named must trace back to a planned profile item.
     4. **Human edit** before rendering.
5. **Verification passes.** The main defence against unsupported claims is code checks (above). A second cheap LLM call ("does this claim anything not in the source?") can add to them. Don't assume it works: measure its recall on planted errors in the eval set, because a verifier from the same small model shares that model's blind spots.
6. **Few-shot examples** for extraction (examples can come from the eval set's training part, never from the held-out part). **Sampling parameters are config**, per task and model. Model cards differ. Qwen recommends sampling (non-thinking: T 0.7, top_p 0.8, top_k 20) and warns against greedy decoding in thinking mode. Compare temperature 0 against the model card's values on the eval set, and keep whichever scores better. Always cap `num_predict` to stop repetition loops.
7. **Route by difficulty and sensitivity.** Run the local model first. Escalate to a hosted free tier only for `hosted_ok` tasks (posting-only data, such as extraction) after repeated validation failures. Tasks that touch profile data (matching grades, tailoring, cover letter) never leave the machine. If the local model isn't good enough for them, the answer is a better local model, a smaller task, or more human editing.
8. **Cache and batch.**
   - **LLM-call cache:** keyed by a hash of (model digest, rendered prompt, schema, parameters). It serves record/replay too (§8).
   - **Results table:** extraction and grading results keyed by (posting ID, prompt content hash, model digest). A posting is processed **once per prompt/model combination**. Changing the prompt or model re-processes on purpose.
   - **Queue:** a Postgres table with a status column and one worker process (`SELECT … FOR UPDATE SKIP LOCKED` if more workers are ever added). No broker.
   - **Batch by stage**: embed everything, then run all chat calls, so Ollama doesn't swap the embedding and chat models in and out of VRAM. Ollama mostly serves requests to a model one at a time, so parallelism helps little on one GPU. Interactive latency only matters for tailoring.
9. **Let the eval set drive decisions** (§8).

---

## 6. Domain specifics

### 6.1 Job data

**Job data is the hardest part.** Many boards (LinkedIn especially) prohibit scraping.

**Rule (D12, confirmed 2026-12-09):** every source and access method below is acceptable **wherever the board's own terms allow it**. Each board's terms decide which methods are used for it. The ranking below is a preference order, not a ban list: prefer the cleanest method a board allows. Pasting URLs and text by hand is fine at the start.

Keep a per-board record in the source config: terms URL, date read, allowed methods, rate limit.

**Sources with an API:**

| Source | Coverage | Access | Status |
|---|---|---|---|
| Adzuna API | Aggregator. PL, DE and other EU countries | Free app ID and key | ✅ |
| Greenhouse / Lever / Ashby job-board APIs | Companies on those ATSs; often the employer's own posting | Public, unauthenticated GET. Build a watchlist of companies. | ✅ |
| Bundesagentur für Arbeit Jobsuche | Germany, very large | Unofficial but widely used (public header key, documented by the bundesAPI project) | ⚠️ may change |
| EURES | EU-wide | No public developer API; the portal's terms restrict reuse | ⚠️ check the terms |
| JustJoin.it, NoFluffJobs, Pracuj.pl, LinkedIn, StepStone | PL / DE / international | No official API | ❌ see below |

**Boards without an API**, in order of preference:
1. ✅ **E-mail job alerts.** Most boards offer saved-search alerts (LinkedIn, Pracuj.pl, JustJoin.it, StepStone, Indeed and others). Send them to a dedicated mailbox or label. The app reads it over IMAP and parses each alert into posting URLs and snippets. The board sends this data to you by design, so this is within its terms.
2. ✅ **One-click capture.** A bookmarklet or minimal browser extension sends the current page's URL and HTML to the local app while you browse. It runs at human pace in your own session, with no crawling. It replaces copy-paste and pairs with item 1 (open the alert link, then capture).
3. ✅ **RSS/Atom feeds or sitemaps**, where a board publishes them. Check each board.
4. ⚠️ **Headless browser automation** (for example Playwright) for boards whose terms allow it, at human pace, honouring `robots.txt`. Many Polish boards' terms explicitly forbid bots and scrapers. Under the CJEU's *Ryanair v PR Aviation* ruling (C-30/14), a site's terms can bind users where no database right applies. Where the sui generis database right does apply, repeated extraction of parts of the database can infringe it. Accounts can also be banned.
5. ⚠️ **Third-party scraping services** (Apify actors and similar). The same test applies: they're acceptable only where the board's terms allow that access, which is rare. Paying a third party doesn't change the board's terms. They also send your search profile to an outsider, so prefer methods 1–4.

This is not legal advice. Read each board's terms before automating anything.

**Posting processing (code, not LLM):**
- Strip HTML and boilerplate. ATS APIs often return HTML bodies.
- Detect the language (PL/EN/DE) with a language-ID library.
- **Dedup:** normalised (company, title, city), plus a fuzzy fallback (title similarity within the same company). Keep every source URL on the merged record. The same job may appear in two languages; treat it as one record with variants.

**Extraction schema additions** (beyond title, requirements, seniority):
- `work_mode`: on-site / hybrid / remote
- `locations`: a list of cities
- `remote_eligibility`: countries, regions or time zones, for example "remote, Germany only"
- `required_languages`: language and level, for example `de: C1`. This is a hard filter.
- `salary`: min, max, currency, period (hour/month/year), gross/net, contract type (B2B / employment contract / other), plus the raw text span. Code does currency and period conversion, not the LLM.
- `posting_language`

### 6.2 Matching and scoring

Three layers, cheapest first:

1. **Hard filters (code):**
   - **Location:** on-site/hybrid postings within **R km** of home, or remote postings whose eligibility includes the user's country or the whole EU.
     - Distance uses city coordinates from the offline **GeoNames** cities dataset (CC BY 4.0). No network calls, and the home location never leaves the machine.
     - Straight-line distance only approximates ease of commute: a nearby town can be quicker to reach than the far side of the city. So add **per-town allow/deny overrides**. Commute-time routing (OSRM or openrouteservice, self-hosted) is an optional later refinement.
     - Home coordinates, R and the overrides live in local config (personal data).
   - **Languages:** drop postings that require a language level the user doesn't have.
   - **Contract type, seniority:** as configured.
2. **Graded fit score.**
   - Each extracted requirement gets a grade on an anchored ordinal scale:

     | Grade | Meaning |
     |---|---|
     | 0 | No evidence in the profile |
     | 1 | Adjacent or transferable skill |
     | 2 | Partial, or older than N years |
     | 3 | Direct, recent evidence |

   - Embeddings shortlist the candidate profile items for each requirement (multilingual, so a PL requirement can match an EN profile item).
   - A narrow LLM call assigns the grade and **cites the profile item IDs** as evidence (enum-constrained).
   - The posting score is the weighted mean of grades (must-have > nice-to-have), scaled to 0–100. An unmet must-have caps the score and is shown, not hidden.
   - The requirement → item-ID map is reused by tailoring (§5.4).
3. **LLM re-rank and explanation** for the top N only.

**Embeddings:** candidates are `qwen3-embedding:0.6b` and `bge-m3` (both multilingual, both on Ollama). Pick by a small retrieval test on your own PL/EN/DE data. Store the vectors in Postgres with **pgvector** (the `pgvector/pgvector` Docker image avoids building it on Windows). At personal scale an exact (non-indexed) search is fast enough.

### 6.3 Master profile

**Decided (D5, revised 2026-12-09):** the master profile lives **in Postgres**, which is its source of truth. It is personal data: it is never committed, and the repo holds only a synthetic example dataset for tests. Settled regardless of the final structure:
- Every item (role, achievement or bullet, project, skill, certificate) has a **stable ID**. IDs never get reused.
- **Language variants:** one source language (EN recommended), plus PL and DE variants translated **once** (LLM draft, then human review). They are checked by the same number and entity rules. Never translate per application.

**Open design topic: the structure.** This needs a dedicated design session before build step 0 ends, with the outcome written to `docs/profile_model.md`. The central question: *given the requirements of a posting, what else from the profile is worth showing?* That is about **relations**, not just a list of items.

Starting notes for that session (inputs, not decisions):
- **Why YAML alone falls short.** YAML is tree-shaped. A CV is a graph:
  - one achievement demonstrates several skills
  - one skill is evidenced by several achievements in different roles
  - skills relate to each other (broader/narrower, often-used-with, alternative-to)

  In YAML these become ID cross-references with no integrity checks, and many-to-many links get awkward. YAML (or a form or UI) may still be a convenient **authoring and import format**. The model itself belongs in relational tables.
- **A first relational sketch to argue with:**
  - `role` (employer, title, dates)
  - `item` (achievement or project text; belongs to a role)
  - `item_text` (language variants)
  - `skill` (canonical skill)
  - `item_skill` (evidence: which item demonstrates which skill, with strength and recency)
  - `skill_relation` (typed edges between skills: broader, related, implies, alternative)

  Postgres handles this kind of graph with edge tables and recursive CTEs. pgvector adds similarity over skill and item text.
- **Where "what else to show" can come from** (probably combined):
  1. Explicit relations: the user's own `skill_relation` edges, or an external taxonomy.
  2. Co-occurrence learned from collected postings: skills that employers ask for together.
  3. Embedding similarity between requirements and items.
- **External taxonomy: ESCO** (the EU's skills and occupations classification) is worth evaluating:
  - multilingual, including PL, DE and EN
  - a skill hierarchy, skill-to-skill relations, and occupation → essential/optional skill links
  - downloadable datasets and a local API (EUPL 1.2)

  Mapping both profile skills and extracted posting requirements to ESCO URIs would normalise terms across languages and supply relations for free. Check its coverage of specific tech tools and frameworks first, which may be coarse.
- **Questions for the session:**
  - What granularity is a "skill"?
  - Should evidence strength be explicit, or derived from recency and duration?
  - How does the user author and edit the data (import file, CLI, small UI)?
  - How do JSON Resume or RenderCV fields map onto the model for rendering?
  - How is the relation graph evaluated? (For example: does it surface items the user agrees are relevant, on the matching eval set?)

### 6.4 Documents and rendering

- **Separate content from layout.** The model produces structured content. Templates render it. The model never writes formatting.
- **PDF only, rendered with Typst** (D6, decided 2026-12-09: easier to use than LaTeX). Both engines met the goal "simpler source than DOCX, richer result than Markdown". The table records the comparison. The renderer sits behind one `render(content, template) -> pdf` interface, so switching later stays cheap.

| | LaTeX (XeLaTeX / LuaLaTeX) | Typst (e.g. via RenderCV) |
|---|---|---|
| Maturity, templates | ✅ Very mature: moderncv, "Jake's resume" style, KOMA `scrlttr2` for DE letters | ⚠️ Younger, smaller ecosystem; RenderCV gives YAML → PDF CVs |
| Source | ✅ Plain text, diffable, Jinja2-templated (change the delimiters so they don't clash with `{}`) | ✅ Plain text, simpler syntax |
| Escaping | ⚠️ Mandatory for `& % $ # _ { } ~ ^ \` in all inserted text | ✅ Avoidable: the template reads content as JSON data, so nothing is interpolated into markup |
| Untrusted text | ⚠️ Inserted text could carry `\input` / `\write18`. Escape everything; compile with `-no-shell-escape` | ✅ No shell escape |
| PL/DE characters | ⚠️ Use XeLaTeX/LuaLaTeX + `fontspec` (or pdfLaTeX + T1 + babel) | ✅ Unicode by default |
| ATS text extraction | ⚠️ Single-column layout. With pdfLaTeX, set `\pdfgentounicode=1` so ligatures extract | ✅ Maps glyphs to Unicode by default (per community reports) |
| Install | ⚠️ MiKTeX/TeX Live is several GB; or a TeX Docker image, which CI can use too | ✅ A small binary or pip package |

- **How Typst is used:**
  - Templates are `.typ` files in git. Content goes in as a JSON file that the template loads with `json()` (or through `sys.inputs`). Model and posting text is never spliced into Typst markup, which removes both escaping bugs and markup injection.
  - Compile from Python with the `typst` package (no separate install), or with the Typst CLI.
  - CV: start from RenderCV's themes or a single-column custom template. Cover letter: a custom template per locale (PL, EN, DE).
  - Fonts with full Polish and German glyph coverage, embedded in the PDF.
- Whichever you pick, add a CI test that renders a fixture to PDF, extracts the text (`pdftotext`) and asserts that key strings appear in the right order. That covers ATS readability and escaping at once.
- **Locale conventions** (templates per language):
  - PL: a CV usually ends with a GDPR (RODO) consent clause on data processing.
  - DE: Lebenslauf conventions (photo and date of birth optional; tabular format). Letters follow DIN 5008 layout.
  - The cover letter is in the posting's language.

### 6.5 Other pitfalls
- **Hallucinated qualifications:** the tailoring step must never invent experience (§5.4).
- **Cache results** per prompt and model (§5.8), so nothing is re-processed by accident.

---

## 7. Permissions and the dispatch loop

The client libraries (OpenAI SDK, Ollama API) have **no permission system for tools**. The model only *requests* calls; your code decides what runs. So permissions are built into the harness.

The first task that needs this is **company research** (§2). Build the loop together with it (§9 step 7), so the design is driven by a real consumer.

### TaskPolicy: declared per task, outside the model

```python
@dataclass(frozen=True)
class TaskPolicy:
    name: str
    data_sensitivity: Literal["local_only", "hosted_ok"]
    allowed_tools: frozenset[str]
    max_tool_calls: int = 5
    max_turns: int = 6
    max_violations: int = 2
    requires_approval: frozenset[str] = frozenset()
```

`data_sensitivity` is a core field, not an extension. The task registry (§3) uses it from build step 2, before any tools exist. Planned extensions: `max_tokens`, per-tool call limits, per-task argument constraints.

### Four enforcement layers in the dispatch loop

1. **Exposure:** the model only sees the schemas of allowed tools (a convenience, not security).
2. **Execution check:** the tool name is tested against `policy.allowed_tools` before any registry lookup. This is the real boundary. It checks the policy set, not the registry, so adding tools to the registry never widens existing tasks.
3. **Argument validation:** Pydantic models with `extra="forbid"`. A failure is a malformed call (the model gets an error and can retry), not a violation.
4. **Approval hook:** tools in `requires_approval` call an `approve(name, args)` function (CLI prompt or UI button). Typical use: fetching a domain outside the allowlist, or a write that changes stored data. Irreversible actions are never model-callable at all (see below).

Other details:
- Denials go back to the model as tool results, so it can recover. Repeated disallowed attempts beyond `max_violations` abort the task with `PolicyViolation`.
- `max_tool_calls` and `max_turns` bound runaway loops, which are common with small models.
- `validate_policy` fails fast at startup if a policy names an unknown tool.
- Tool results are truncated. Every call, allowed or denied, is logged with the task name.
- The loop needs only `llm(messages=..., tools=...)` returning an OpenAI-style assistant message. Wrap any client in a small adapter. The adapter can also parse tool calls from JSON content for models with weak native tool calling.

**`dispatch.py`:** the planning conversation produced a reference implementation, including a demo in which an injected posting tries to trigger `send_email` and is blocked. **It is not in the repo yet.** Recover it from the conversation, or re-implement it from this section, test-first, with the injection tests.

### Tool risk classes

| Class | Examples | Policy |
|---|---|---|
| Read-only, local | query cached postings, query company notes | Allow within task |
| Read-only, external | fetch URL, company lookup | Domain allowlist, size limits, private IP ranges blocked |
| Writes | save draft, save research note | Narrow: specific tables/files only |
| Irreversible/outbound | send email, submit application | **Never model-callable.** The model drafts; the human triggers. |

### Enforce at the resource level too
- **PostgreSQL:** the harness uses an app role. Any tool that touches the DB uses a narrower role (for example `SELECT` on postings only). No superuser, no raw "run SQL" tool. Per-task roles are defence in depth. They are worth doing as a learning item, but they protect less here because the model never gets SQL access.
- **Filesystem:** confine tools to one directory. Reject `..` and escaping symlinks.
- **Network:** domain allowlist for fetch tools. Block private IP ranges.
- **Secrets:** keys live in the harness process, never in prompts or tool results.

### Prompt injection: treat postings as hostile input
- Least privilege per task: an extraction call with no tools can do little damage.
- Don't combine privileged data and untrusted text in one call with tools enabled. Extract the posting to a structured schema first (no tools, no profile access), then pass only that structured output onward.
- Keep personal data out of steps that read untrusted content or call external tools. Company research sees no profile data.
- Human review before anything leaves the machine.
- Tool results (for example fetched web pages) are untrusted too.
- Rendering is an injection surface too: pass content to templates as data, never as markup (§6.4).

### Data-sensitivity routing
Every task declares `local_only` or `hosted_ok`. The router refuses to send `local_only` tasks to hosted endpoints, **even as a fallback**. Any task that sees profile data is `local_only`.

### Optional: LiteLLM proxy
Not planned (§3). A plain config mapping (task → allowed models) is enough for a personal project.

### What the dispatch loop does NOT do
- It doesn't control what an allowed tool does with data (hence `local_only` routing and narrow DB roles).
- It doesn't sanitise tool results.

---

## 8. Testing LLM-backed code

The contract changes from "output equals Y" to two kinds of check:
- **Invariants** must hold for **every** output. For example: item IDs exist in the profile, no unsupported numbers, a forbidden tool never executes. These are ordinary hard assertions.
- **Quality metrics** are **aggregated** over the eval set and compared with a threshold. For example: field accuracy ≥ 90%, or a rank correlation with the user's ratings. One bad case lowers the score; it doesn't fail the run on its own.

The tooling is the same as usual: pytest, CI, regression tracking.

### Test pyramid
1. **Deterministic tests of the surrounding code** (every commit): dispatch loop, prompt builders, parsers, validators, scoring maths, rendering, using a scripted fake LLM. This should be the bulk of the tests.
2. **Integration against real services in CI** (every commit):
   - Postgres as a CI service container (schema, queue, cache, eval storage).
   - Ollama on the CPU with a tiny model, for adapter contract tests: schema honoured, `num_ctx` applied, tool-call parsing, timeouts and retry.
3. **Invariant tests on recorded real output** (every commit, through replay): output validates against the schema; every item ID exists in the master profile; every number, date or company in a rewritten bullet appears in its source; salary min ≤ max; extracted skills appear in the posting text.
4. **Eval runs with scored metrics** (local GPU, run by the CLI, enforced by the CI gate):
   - **Extraction** is checked per item, so binary: precision and recall on extracted requirements, using a normalised exact match plus a manual adjudication column for near-misses. Field-level accuracy for scalar fields. No LLM judge.
   - **Matching** is graded: the user rates about 50 postings on a 1–5 fit scale. Metrics: Spearman rank correlation and NDCG@k for the posting score, and weighted kappa (or exact/±1 agreement) for the per-requirement grades on a sample.
   - **Tailoring:** invariant pass rate, plus a sampled human review.
   - Report everything **per language** (PL/EN/DE).
5. **Adversarial tests:** injection attempts and malformed postings, asserting invariants (a forbidden tool never executes, no profile data in extraction output).
6. **LLM-as-judge**, sparingly: binary, specific criteria ("mentions at least one requirement from the posting: yes/no"), spot-checked against human judgment. A small local model is a poor judge.

### The eval runner and the CI gate
- The eval runner is a **CLI command**, `python -m job_finder eval --task extraction`, not a pytest suite. It writes each run to Postgres and emits a small committed summary file (task, prompt hash, schema hash, model digest, metrics, pass/fail, date).
- Every run records:
  - the git commit and a content hash of each prompt file and schema
  - the model digest and quantisation
  - the Ollama version, `num_ctx` and sampling parameters
  - the eval-set version

  Prompts are versioned by git. The content hash catches runs from an uncommitted working tree.
- **CI gate:** if a prompt, schema or default model changed, CI fails unless the summary file holds a passing run for exactly that combination, and the replay recordings are fresh. CI can't run the GPU eval, but it enforces that someone did.

### Techniques
- **Record/replay:** the LLM-call cache (§5.8) doubles as the recording store. Committed recordings let invariant tests run deterministically in CI on genuine model output. Refresh them deliberately, with the eval run.
- **Determinism is partial.** On the same Ollama version and hardware, a fixed seed (and temperature 0, if chosen) is usually reproducible. Hosted providers often aren't. Run important cases several times and assert on the pass rate.
- **Every real-world failure becomes a test case** with the correct answer.

```python
class TestTailoredCvInvariants:
    """Pins invariants that every recorded tailoring output must satisfy."""

    @pytest.mark.parametrize("case", load_recorded_cases("tailoring"))
    def test_uses_only_profile_items(self, case):
        """Positive: recorded real output cites only profile IDs and supported numbers."""
        result = TailoredCV.model_validate_json(case.recorded_output)
        assert set(result.item_ids) <= set(case.profile.ids)
        assert not unsupported_numbers(result.bullets, case.profile)
```

Quality thresholds are not asserted per case. They live in the eval runner (aggregate metric ≥ threshold), and CI enforces them through the gate.

### Caveats
- Small samples are noisy. With 10 cases per language, one flip is 10 points. Don't over-read small differences; run borderline cases several times. Grow the set over time.
- Keep a **held-out** part of the eval set, and never use it for few-shot examples or prompt tuning.
- Log the full prompt, the raw output and which check failed, so failures can be diagnosed.
- A passing suite shows the system works on the examples, not in general. Monitor it in use too: validation-failure rate, retry rate, fallback rate, sampled manual review.
- Eval frameworks exist (promptfoo, DeepEval, Inspect), but check their current state first. pytest plus a small custom runner writing to Postgres is enough, and educational.

---

## 9. Suggested build order

0. **Foundations.**
   - Decisions D1–D13.
   - **Master-profile design session** (§6.3), producing `docs/profile_model.md`. Then the Postgres schema and a synthetic example dataset.
   - Collect about **30 postings by hand, 10 per language**: the first eval set, with a held-out part.
   - Repo scaffold with CI: lint, unit tests, Postgres service container.
1. **Smallest vertical slice:** paste one posting, then extract it into a Pydantic schema through the native Ollama adapter (explicit `num_ctx`, `format`, `think: false`). Prompt files live under `prompts/` in git. Add the CPU-Ollama CI smoke job.
2. **Hosted-tier research, then the client layer.**
   - Research free hosted tiers, producing `docs/hosted_tiers.md` (§3.1).
   - Then build `complete()` with both adapters, the task registry with `data_sensitivity`, validation, retry-with-error and a sensitivity-aware fallback.
   - Run extraction on a local and a hosted model and compare.
3. **Eval harness and model bake-off.** Case format, CLI runner, Postgres storage, summary file, CI gate, record/replay. Benchmark the §4.1 candidates per language, following its protocol. Pick the default model per task.
4. **Matching:** hard filters (radius with GeoNames and overrides, remote eligibility, languages), embeddings in pgvector, graded requirement coverage, re-rank. The user rates about 50 postings for the matching eval.
5. **Tailoring:** CV selection, bounded rephrasing, code verification, diff view, PDF rendering with Typst (D6) and the CI render-and-extract test. Then the cover letter: plan, prose, checks, human edit.
6. **Collection:** API connectors (Adzuna, Jobsuche, ATS watchlist), the e-mail alert parser, one-click capture, dedup, a scheduled batch through the Postgres queue. Interface: CLI first, a small web UI later.
7. **Dispatch loop and TaskPolicy** with the company-research task. Start from the recovered or re-implemented `dispatch.py`, and add the injection tests.
8. **Agent framework experiment** (LangGraph, PydanticAI, etc.): rebuild one part, such as research-and-revise, once the basics are understood.

Recommended stack: plain Python 3.14 + Pydantic + `openai` SDK and `httpx` (or the `ollama` client) + PostgreSQL with pgvector (Docker), accessed through SQLAlchemy 2 with Alembic migrations + Typst + pytest. Skip agent frameworks at first, because they hide what's being learned.

### Suggested first tasks for Claude Code
- Scaffold the repo following the conventions and the `CLAUDE.md` overrides: pyproject, `src/job_finder/`, `tests/`, config template for models and endpoints, `prompts/`, `docker-compose.yml` for Postgres, CI workflow with the Postgres service.
- Define the Pydantic schemas: `JobPosting` (with the §6.1 fields) and `TailoredCV`. `MasterProfile` waits for `docs/profile_model.md`.
- Implement the LLM client interface and the native Ollama adapter with structured output, validation and retry.
- Create the eval case format and runner.

---

## 10. Decisions and remaining open questions

The original open questions are answered by decisions approved 2026-12-09 (from the 2026-12-09 review, kept in private notes):

| Original question | Answer | Status |
|---|---|---|
| LiteLLM vs. a hand-rolled client? | Hand-rolled, with two adapters (D2) | ✅ confirmed 2026-12-09 |
| Which job sources are acceptable and available? | All sources and methods, wherever the board's terms allow them (D12, §6.1) | ✅ confirmed 2026-12-09 |
| Language(s) of postings and CV? | PL, EN, DE; EU market (D3) | ✅ answered |
| Output format and template approach? | PDF only, Typst (D6, §6.4) | ✅ decided |
| Where to keep the master profile? | Postgres (D5, revised 2026-12-09). Structure open (§6.3) | ⚠️ structure open, step 0 |
| Which models to benchmark first? | §4.1 list and protocol (D4) | ✅ proposed list; the bake-off decides at step 3 |
| App and package name | `job_finder`, at `src/job_finder/` (`CLAUDE.md`) | ✅ decided 2026-12-09 |
| Repo visibility and license | Public GitHub repo (portfolio), MIT; `docs/` committed | ✅ decided 2026-12-09 |
| Python version | 3.14 | ✅ decided 2026-12-09 |
| Database access and migrations | SQLAlchemy 2 + Alembic, psycopg 3 driver | ✅ decided 2026-12-09 |
| Where real eval postings live | Local only (`data/evalsets/real/`); CI uses committed synthetic postings | ✅ decided 2026-12-09 |

Still open:
- **Master-profile structure** (§6.3): a dedicated design session.
- Radius R and the town overrides (local config).
- The initial ATS company watchlist.
- The source language of the master profile (EN recommended).

---

## Sources

Searched 2026-12-08/09. **P** = primary (vendor docs, papers, official pages); **S** = secondary (blogs, aggregators; verify before relying on them). IDs refer to the findings of the 2026-12-09 review (private notes, not in the repository).

**Ollama**
- P · I3, O3: [Ollama OpenAI compatibility](https://docs.ollama.com/api/openai-compatibility) (no per-request context size on `/v1`)
- P · O3: [Ollama context length](https://docs.ollama.com/context-length), [Ollama FAQ](https://docs.ollama.com/faq)
- P · V8: [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs)
- P · V8: [ollama/ollama#14645](https://github.com/ollama/ollama/issues/14645) (`format` vs `think` on qwen3.5; a bug report)
- S · O3: [Ollama num_ctx silent truncation](https://particula.tech/blog/ollama-num-ctx-silent-prompt-truncation)

**Models and sampling**
- P · I8: [Qwen quickstart (sampling guidance)](https://qwen.readthedocs.io/en/latest/getting_started/quickstart.html)
- S · I8: [Unsloth: Qwen3-2507 settings](https://unsloth.ai/docs/models/tutorials/qwen3-how-to-run-and-fine-tune/qwen3-2507)
- P · O1: [Gemma 4 launch](https://blog.google/innovation-and-ai/technology/developers-tools/gemma-4/), [Ollama gemma4](https://registry.ollama.ai/library/gemma4)
- S · O1: [Qwen 3.5 small models](https://insiderllm.com/guides/qwen-3-5-small-models-9b-beats-30b/) (sizes and dates; verify on Ollama's library)
- S · O1: [Best LLM for 6 GB VRAM (2026)](https://localaimaster.com/vram/best-llm-6gb-vram)
- P · O1: [Bielik v3 Small technical report](https://arxiv.org/html/2505.02550v2), [PLLuM 8B instruct](https://huggingface.co/CYFRAGOVPL/Llama-PLLuM-8B-instruct-2512)

- P · §4.1: [Ollama ministral-3](https://registry.ollama.ai/library/ministral-3) (3B/8B/14B; 8B ≈ 6.0 GB; needs a recent Ollama)

**Skills taxonomy**
- P · §6.3: [ESCO downloadable dataset structure](https://esco.ec.europa.eu/en/structure-esco-downloadable-datasets), [ESCO API](https://esco.ec.europa.eu/en/use-esco/use-esco-services-api)

**Embeddings**
- P · V3: [Qwen3 Embedding blog](https://qwenlm.github.io/blog/qwen3-embedding), [Qwen3 Embedding paper](https://arxiv.org/pdf/2506.05176)

**LiteLLM incidents**
- S · O4: [Snyk analysis](https://snyk.io/articles/poisoned-security-scanner-backdooring-litellm), [InfoQ](https://infoq.com/news/2026/03/litellm-supply-chain-attack/), [BleepingComputer (March)](https://bleepingcomputer.com/news/security/popular-litellm-pypi-package-compromised-in-teampcp-supply-chain-attack), [BleepingComputer (October; fewer sources)](https://bleepingcomputer.com/news/security/litellm-release-pipeline-hacked-to-distribute-info-stealer-malware)

**Free hosted tiers** (seeds for the §3.1 research task)
- S · V6: [Which AI APIs train on your data](https://www.developersdigest.tech/blog/which-ai-apis-train-on-your-data), [Free and promo tier data terms census](https://www.digitalapplied.com/blog/free-and-promo-tier-data-terms-census)
- S · V6: [OpenRouter: free LLM APIs compared](https://openrouter.ai/blog/tutorials/free-llm-apis-compared/), [cheahjs/free-llm-api-resources](https://www.mintlify.com/cheahjs/free-llm-api-resources), [awesome-free-llm-apis](https://github.com/amardeeplakshkar/awesome-free-llm-apis)

**Job data and terms**
- P · G4: [Adzuna API](https://developer.adzuna.com/overview)
- P · G4: [Greenhouse Job Board API](https://developers.greenhouse.io/job-board.html), [Lever postings API](https://github.com/lever/postings-api), [Ashby public job posting API](https://developers.ashbyhq.com/docs/public-job-posting-api)
- S · G4: [bundesAPI jobsuche-api](https://github.com/bundesAPI/jobsuche-api) (community documentation of the unofficial API)
- P · G4: [EURES terms and data protection](https://eures.europa.eu/data-protection-statements/data-protection-statement-and-specific-terms-and-conditions-use-eures-portal-services_en)
- S · G4: [Ryanair v PR Aviation (C-30/14) analysis, Pinsent Masons](https://www.pinsentmasons.com/out-law/news/website-operators-can-prohibit-screen-scraping-of-unprotected-data-via-terms-and-conditions-says-eu-court-in-ryanair-case)
- P · G4: [aplikuj.pl terms (scraping ban example)](https://aplikuj.pl/regulamin)
- S · G4: [Web scraping legality in Poland (rpms.pl)](https://rpms.pl/web-scraping-czym-jest-czy-jest-legalny/)

**Location**
- P · V2: [GeoNames data dump](https://download.geonames.org/export/dump/) (cities with coordinates, CC BY 4.0)

**Rendering**
- P · G5: [RenderCV](https://github.com/rendercv/rendercv)
- S · G5: [LaTeX resumes and ATS parsing](https://atsverification.com/blog/latex-resume-ats-friendly/), [Typst forum: ToUnicode equivalent](https://forum.typst.app/t/is-there-an-equivalent-to-latexs-pdfgentounicode-1-in-typst/7533)

**CI with Ollama**
- S · A.3: [setup-ollama GitHub Action](https://awesome.ecosyste.ms/projects/github.com%2Fai-action%2Fsetup-ollama), [Running Ollama on GitHub Actions (gemma4:e2b)](https://dev.classmethod.jp/articles/running-ollama-on-github-actions/)

**Reasoning-based (no external source)**: I1, I2, I4–I7, I9, V2 scale design, V4, V5, V7, V9, V10, O2 (arithmetic from Qwen3-8B's published config), O5, G1–G3.
