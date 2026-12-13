# Master Profile Model

> **Status:** design session 2026-12-09 – 2026-12-11. Concepts (§2) agreed
> 2026-12-11; decisions marked *proposed* await approval.
>
> **Source:** [PROJECT_BRIEF.md](PROJECT_BRIEF.md) §6.2–§6.4 and decision D5
> (the profile lives in Postgres, EN is the source language).
>
> **Used by:** WS5 of the step 0 plan (tables, synthetic persona,
> import/export); step 4 (matching); step 5 (tailoring); step 6 (rendering).

## 1. The question this model answers

*Given the requirements of a posting, which parts of my profile are worth
showing, and how strong is the evidence for each?* Three later stages ask
it:

- **Matching** (step 4) grades each posting requirement 0–3 and must cite
  the evidence for the grade.
- **Tailoring** (step 5) picks which claims go into this CV and letter, and
  may only use claims that exist.
- **Rendering** (step 6) lays the chosen claims out in the posting's
  language.

A CV document can't serve these directly: it is one fixed selection, in one
language, and its skills list states skills without saying where they were
used. The master profile is the superset that every tailored CV is selected
from.

## 2. Concepts

The model has eight concepts. Each one exists because a stage above needs
it.

### 2.1 Profile header (`basics`)

Who you are and how to reach you: name, contact data, location, links, and
a short headline and summary. There is exactly one. It is rendered at the
top of every CV and letter. Matching never sees it.

### 2.2 Role

A period of your life spent with an organisation: a job, a degree
programme, an open-source or volunteer engagement. A role answers *where,
when and as what*: organisation, title or degree, start and end.

Roles are the skeleton of the CV's Experience and Education sections. A
role makes **no claims about skills** by itself. "Backend developer at X,
2025–now" says where you were, not what you can do.

### 2.3 Item

One concrete claim about something you did, built, earned or wrote:

- an achievement or responsibility in a job ("Built the import API that
  replaced the nightly batch job");
- a thesis in a degree programme;
- supervising a student during a postdoc;
- a standalone project, certificate, course, publication or award.

Items are the **unit of evidence**. They are the only thing matching cites
and the only thing tailoring turns into CV bullets. Most items belong to a
role and inherit its dates; standalone items (a side project, a
certificate) have their own.

Why items are separate from roles: one role holds many claims, and each
tailored CV shows a different subset of them. A Python posting gets the API
work, a research posting gets the publications, both from the same role.

### 2.4 Text variants

The words of a role or an item, in EN, PL and DE. A claim is one fact; its
three translations are three texts of the same item with the same ID. So
matching can cite `i017` whatever the posting's language, and rendering
picks the text in that language.

EN is written by you. PL and DE are translated once and reviewed, not
re-translated per application.

### 2.5 Skill

A capability, named the way postings name it: `python`, `fastapi`,
`postgresql`, `docker`, `numerical-simulation`, `teaching`. A skill is a
**vocabulary entry, not a claim**. Having `kafka` in the skill list says
nothing about you until an item links to it (2.6).

Skills have a kind (programming language, library, tool, platform,
practice, domain, concept) and labels: aliases and translations used to
recognise them in postings ("Postgres", "PostgreSQL"). A skill can point to
the same thing in outside vocabularies (a Stack Overflow tag, a Wikidata
item), which is where most aliases and translations come from (§4).

Two kinds of skill play different parts (P3):

- A **concept** ("relational databases", "Python web frameworks") is a pure
  group. It has at least one narrower skill and **no evidence links**: you
  show PostgreSQL, not "relational databases" in general. A posting that asks
  for a concept is met through its members.
- **Every other skill** can have evidence links, and may also have narrower
  skills: `python` is evidenced directly and is broader than `fastapi`.

The rule is checked on import and by the database. Without it, evidence
drifts onto groups over time, and "do you have relational databases?" gets
two answers: the group's own evidence and its members'.

### 2.6 Evidence link (item ↔ skill)

"Item `i017` demonstrates skill `fastapi`", weighted `core` (the item is
about this skill) or `supporting` (it was used but wasn't the point).

This is the many-to-many link that a tree-shaped CV can't hold: one item
shows several skills, and one skill is shown by items in different roles.
It is also where recency comes from: a skill was last used when the latest
item that demonstrates it ended, and used for as long as those items lasted.
No one types "3 years of FastAPI"; it is computed.

### 2.7 Skill relation (skill ↔ skill)

Typed edges between skills:

- `broader`: `fastapi` → `python-web-frameworks` → `python`;
- `alternative`: `django` ↔ `fastapi` (you could do the job with either);
- `related`: `postgresql` ↔ `sqlalchemy` (often used together).

Relations let a requirement reach evidence the posting didn't name: a
Django requirement finds no Django item, follows `alternative` to
`fastapi`, and finds `i017`. That earns grade 1 ("adjacent skill"), not 3,
and the explanation says why.

### 2.8 Spoken language

A language and your level in it (CEFR A1–C2, or native), optionally backed
by a certificate item. It is separate from skills because the language hard
filter (§6.2 of the brief) compares levels: a posting that needs "Deutsch
C1" is dropped if your German is B2, before any LLM call.

### 2.9 How they connect

```mermaid
flowchart LR
    B[basics] -.- R
    R[role] -->|contains 0..n| I[item]
    I -->|has 1 per language| T[text]
    R -->|has 1 per language| RT[text]
    I -->|demonstrates n..m<br/>core / supporting| S[skill]
    S -->|broader / related /<br/>alternative| S
    S -->|has| L[labels]
    SL[spoken language] -.->|certified by| I
```

Read it as the path matching walks for one requirement:

1. requirement text → **skill** (through its labels);
2. optionally → related **skills** (through relations, 1–2 hops);
3. → **items** that demonstrate them (through evidence links, with weight);
4. → each item's **role**, for dates and context;
5. → the item's **text** in the posting's language.

The grade comes from steps 1–3 (direct or adjacent, core or supporting) and
the dates from step 4. The cited IDs are items.

### 2.10 A worked example (fictional)

| Concept | Example |
|---|---|
| role `r02` | Backend developer, Zielony Most Software, 2023-03 – now |
| item `i011` (in `r02`) | "Built the route-import API in FastAPI and PostgreSQL that replaced a nightly batch job." |
| evidence | `i011` → `fastapi` (core), `postgresql` (core), `docker` (supporting) |
| item `i012` (in `r02`) | "Mentored two junior developers through their first year." → `mentoring` (core) |
| relation | `django` ↔ `fastapi` (alternative); `fastapi` → `python-web-frameworks` (broader) |
| spoken language | `de`: B2 |

A posting asks for "Django, PostgreSQL, Deutsch C1":

- PostgreSQL → `i011`, core, current → grade 3;
- Django → no item; via `alternative` → `fastapi` → `i011` → grade 1, cited
  as adjacent;
- Deutsch C1 → B2 < C1 → dropped by the hard filter before grading.

## 3. Decisions

| ID | Decision | Status |
|---|---|---|
| P1 | Postgres is the source of truth. EN is the source language; PL and DE are reviewed variants. | approved (D5) |
| P2 | Own skill vocabulary (stable slugs), linked to outside vocabularies through `skill_ref`: Stack Overflow tags for names and aliases, Wikidata for PL/DE labels, ESCO where it has the concept. Nothing is imported wholesale; skills outside every source are allowed (§4). | proposed, revised 2026-12-11; Lightcast pending |
| P3 | Skills are named the way postings name them (`fastapi`, `postgresql`). Concepts are pure groups: at least one narrower skill, no evidence links; any other skill can be evidenced and can also have narrower skills (§2.5). | proposed, revised 2026-12-11 |
| P4 | Evidence strength is explicit but coarse (`core` / `supporting` per evidence link). Recency and duration are derived from dates. | approved 2026-12-09 |
| P5 | IDs are a type letter plus a counter: roles `r01`, items `i001`, assigned on import. Skills use slugs (`fastapi`). | approved 2026-12-11 |
| P6 | Text variants store a review status and the hash of the EN text they were translated from, so a changed EN text marks its variants stale. | approved 2026-12-11 |
| P7 | Authoring is a YAML round trip: `profile export` → edit → `profile import`, which validates, shows a diff and asks before writing. Removing an entry retires it. | approved 2026-12-09 |
| P8 | Backup: `profile export` and `pg_dump` write to `data/profile/` (gitignored); you copy that off the machine. | approved 2026-12-11 |
| P9 | `broader` edges are authored by you (concept nodes), with suggestions from Wikidata classes and, if it is adopted, Lightcast categories. `related` edges can be seeded from Stack Overflow related tags; co-occurrence edges from collected postings come in step 4. Each source stays only if the eval (§9) shows it helps. | proposed, revised 2026-12-11; Lightcast pending |
| P10 | Embedding tables are added in step 4, not in WS5. | approved 2026-12-11 |
| P11 | Every skill claim goes through an item. A skill you have but can't point to a bullet for gets a short item ("Fortran: numerical simulation codes, 2009–2018"), which gives it dates and a citable ID. | approved 2026-12-11 |
| P12 | Dates have year or month precision (`2018` or `2018-03`); an open end means "current". | approved 2026-12-11 |

## 4. Skill vocabulary sources (spikes 2026-12-09 and 2026-12-11)

The question: which outside vocabulary names skills the way postings do,
gives PL/DE labels, and links skills to each other? Only generic tech terms
were sent to the services; raw responses are cached in `data/taxonomies/`
(gitignored).

**Terms (66):** the 48 terms of the ESCO spike below, plus 18 the synthetic
postings add: Dagster, vLLM, Triton, pgvector, Bicep, Azure Data Factory,
ADLS, MLOps, DevOps, ETL, infrastructure as code, CI/CD, model serving, deep
learning, gradient boosting, statistics, data warehouse, dashboards. Re-run
with board tags once real postings are saved (none yet).

### 4.1 Comparison

| | Stack Overflow tags | Wikidata | O*NET 31.0 Software Skills | ESCO | Lightcast Open Skills |
|---|---|---|---|---|---|
| Right concept found (of 66) | **56** directly; about 62 with a hand-set alias | 53 as the top hit; about 58 when a person picks from the top 4 | 24 under the same name; 6 more under a vendor name ("Oracle Java", "Microsoft Power BI") | 8 of 48 named, 8 only broad | pending (API access requested) |
| Misses | Excel, Azure and Power BI (tags are `excel`, `azure`, `powerbi`), LLMs, ADLS, CI/CD, model serving, gradient boosting, time-series forecasting, dashboards | Name clashes: Celery → album, Snowflake → song, dbt → psychotherapy, Bicep → music duo, Triton → mollusc, ETL → surname, Power BI → film | All practices and concepts (machine learning, unit testing, REST); FastAPI, Celery, pytest, SQLAlchemy, dbt, Databricks, GitLab CI, GitHub Actions; Terraform only as "IBM Terraform" | Frameworks, libraries, cloud tools (§4.2) | |
| PL / DE labels | none | **52 / 58** of 66, incl. concepts (uczenie maszynowe, hurtownia danych, test jednostkowy) | none (US English) | yes, official | EN only (to check) |
| Aliases | tag synonyms (`postgres` → `postgresql`) | item aliases | no | alternative labels | yes |
| Groups (`broader`) | none | "instance of" / "subclass of": useful (web framework, Python package, relational DBMS) but noisy (Kubernetes is an instance of "certification") | 133 commodity classes, odd for tech (pandas and PyTorch are "Data base user interface and query software") | a skill hierarchy, shallow for tech | 31 categories, 400+ subcategories |
| Skill-to-skill links | **related tags** by co-occurrence: `fastapi` → pydantic, sqlalchemy; `dbt` → snowflake, jinja2. Popular tags (`python`) link to everything | "programmed in", and Stack Exchange tag links on 37 of 66 items | occupation links only | skill ↔ occupation | related skills (to check) |
| Access | public API, no key, 300 requests a day | public API; search is rate-limited and sometimes "too busy" | one CSV download | public API | free API key; 50 extraction calls a month |

Licences differ between the sources, so their data stays local in
`data/taxonomies/`; the profile stores only refs (tag names, QIDs, URIs).

### 4.2 Reading the comparison

- **Names come from Stack Overflow.** Its tags are the developer vocabulary
  that postings also use, including new tools (vLLM, pgvector, Dagster).
  Most misses are a naming convention (`azure` for "Microsoft Azure"), which
  one alias fixes. Its gaps are concepts that are not programming questions
  (model serving, dashboards); those are our own skills.
- **Translations come from Wikidata.** It is the only open source with PL/DE
  labels for both tools and concepts, and it is CC0. Its search is
  ambiguous, so a person confirms each link once on import (the import shows
  the top candidates). Many Wikidata items already carry the Stack Overflow
  tag, so the two sources cross-check each other.
- **Groups are ours.** No open source has a hierarchy that fits a tech CV:
  Wikidata classes are noisy, O*NET's classes come from product
  procurement, ESCO's tech branch is shallow. Concept nodes (P3) are
  authored, with Wikidata classes as suggestions. Lightcast's
  subcategories are the one candidate left; they decide whether this
  changes.
- **`related` edges can start from Stack Overflow** related tags, but they
  need a cut-off: a popular tag co-occurs with everything. Whether they help
  matching is a step 4 eval question (P9).
- **O*NET is dropped.** It lists US software products with vendor names,
  has no concepts and no translations. Its "hot technology" flag is based
  on US postings.
- **ESCO stays as an optional ref** for the concepts it has: official
  PL/DE labels and links to occupations.

### 4.3 ESCO coverage spike (2026-12-09)

48 tech terms common in Python and data postings (from the synthetic set and
a typical stack, not from a personal CV), searched with the public ESCO API
(`/esco/api/search`, `type=skill`, EN).

| Result | Count | Terms |
|---|---|---|
| ✅ A concept with that name | 8 | Python, Java, SQL, JavaScript, TypeScript, PostgreSQL, MySQL, machine learning ("utilise machine learning") |
| ⚠️ Only a broad concept | 8 | Git → "tools for software configuration management"; Bash → "use scripting programming"; Excel → "use spreadsheets software"; unit testing → "levels of software testing"; CI → Jenkins; data quality → "data quality assessment"; Linux → only distributions such as Kali; time-series forecasting → nothing close |
| ❌ Nothing, or unrelated hits | 32 | Django, FastAPI, Flask, pandas, NumPy, scikit-learn, PyTorch, TensorFlow, LightGBM, Celery, pytest, SQLAlchemy, PostGIS, BigQuery, Snowflake, Spark, Airflow, dbt, Kafka, Databricks, Power BI, Docker, Kubernetes, Terraform, Azure, AWS, GitHub Actions, REST API, MLflow, multithreading, LLMs |

Where ESCO has a concept, it is good: PL and DE labels, a broader skill
(PostgreSQL → "database management systems") and the occupations that list
it. But two thirds of what postings ask for is missing, and the search is
fuzzy (scikit-learn → "learning difficulties"), so automatic mapping would
need a human check anyway.

Conclusion at the time: own skill IDs with an optional ESCO link. §4.1
widens this to several sources through `skill_ref`.

## 5. Tables

Each concept from §2 becomes one table, plus one table per many-to-many
link and per set of text variants. `lang` is one of `en`, `pl`, `de`.

| Concept | Table | Columns | Notes |
|---|---|---|---|
| 2.1 header | `basics` | `id` (always 1), `full_name`, `email`, `phone`, `address`, `city`, `country_code` | One row. |
| | `basics_text` | `basics_id`, `lang`, `headline`, `summary`, `status`, `source_hash` | |
| | `basics_link` | `basics_id`, `network`, `url` | GitHub, LinkedIn, portfolio. |
| 2.2 role | `role` | `id`, `kind` (`work`, `education`, `volunteer`), `organisation`, `location`, `start`, `end` (null = current), `employment_type`, `retired_at` | |
| 2.4 texts | `role_text` | `role_id`, `lang`, `title`, `summary`, `status`, `source_hash` | Job title or degree. |
| 2.3 item | `item` | `id`, `role_id` (null = standalone), `kind` (`achievement`, `responsibility`, `project`, `thesis`, `certificate`, `course`, `publication`, `award`), `organisation` (issuer or publisher), `start`, `end` (null = the role's), `url`, `retired_at` | |
| 2.4 texts | `item_text` | `item_id`, `lang`, `title` (required for every kind except achievement and responsibility), `text`, `status`, `source_hash` | Exactly one `en` row with status `source` per item. |
| 2.5 skill | `skill` | `id` (slug), `name`, `kind` (`language`, `library`, `tool`, `platform`, `practice`, `domain`, `concept`), `retired_at` | A `concept` has no `item_skill` rows and at least one narrower skill (§2.5); checked on import and by a constraint trigger. |
| | `skill_label` | `skill_id`, `lang`, `label`, `source` | Aliases and translations; `source` says where a label came from (`user` or a `skill_ref` source, never `cooccurrence`). |
| | `skill_ref` | `skill_id`, `source` (`stackoverflow`, `wikidata`, `esco`, later `lightcast`), `ref` (tag name, QID, URI), `label` | The same thing in an outside vocabulary. One ref per skill and source; a ref is confirmed by you on import. |
| 2.6 evidence | `item_skill` | `item_id`, `skill_id`, `weight` (`core`, `supporting`) | |
| 2.7 relation | `skill_relation` | `from_skill`, `to_skill`, `type` (`broader`, `related`, `alternative`), `source` (`user`, `stackoverflow`, `wikidata`, `esco`, `lightcast`, `cooccurrence`), `weight` (not negative) | `broader` points narrow → broad. `related` and `alternative` are symmetric, stored once with `from_skill < to_skill`. No self-edges. |
| 2.8 language | `spoken_language` | `code` (ISO 639-1), `level` (`A1`…`C2`, `native`), `note`, `certificate_item_id` | `note` keeps detail such as "fluent speaking, basic writing". |

Dates (`start`, `end`) are stored as a date plus a precision (`year` or
`month`), per P12.

The tables are defined in `src/job_finder/profile/tables.py`; each closed
value set is an enum of the model, and its column gets a CHECK listing the
enum's values.

Lists keep the order you write them in: `role`, `item`, `skill`,
`skill_label`, `item_skill`, `skill_relation`, `basics_link` and
`spoken_language` have a `position` column.

`status` on text tables is `source`, `draft` (LLM translation, not yet
reviewed) or `reviewed`. Only `source` and `reviewed` text goes into
generated documents.

**Derived, not stored:** a view `skill_evidence` gives, per skill, the last
date it was used, the total time used (overlaps merged), the number of items
and the strongest weight. Matching turns that into the 0–3 grade, so "older
than N years" stays a config value, not data. The view is added in step 4,
with matching, its first user.

## 6. Finding "what else to show"

For one posting requirement:

1. **Direct:** match the requirement to skills through `skill_label`, then
   to items through `item_skill`.
2. **Graph expansion:** follow `skill_relation` edges one or two hops
   (recursive CTE). `alternative` and `related` give transferable evidence
   (grade 1); `broader` lets a concept requirement ("a Python web
   framework") reach concrete skills. `broader` is walked downwards only
   (group → member); `job_finder.profile.graph.expand_skills` runs the
   walk.
3. **Embeddings** (step 4): similarity between the requirement text and
   item text in any language.

The union is the candidate shortlist that the grading call sees. Each
candidate carries how it was found, so the grade and the explanation can
say "adjacent skill".

## 7. IDs and retirement

- **Format (P5):** roles `r` + at least 2 digits (`r01`), items `i` + at
  least 3 digits (`i001`), so the type is visible in every citation. Skills
  use lowercase slugs (`fastapi`, `python-web-frameworks`), which you write
  yourself. Spoken languages use their ISO 639-1 code (`de`).
- **Assignment:** new roles and items in the YAML file have no ID; `profile
  import` gives them the next free number, and `profile export` writes it
  back into the file.
- **Why short:** an enum of 100+ item IDs stays small in the prompt, and the
  model sees each item's text next to its ID, so the ID needn't carry
  meaning.
- Every role, item and skill has an ID that is never reused.
- A database trigger rejects `DELETE` on `role`, `item` and `skill`.
  Retiring sets `retired_at`. Retired rows stay, because generated CVs and
  match results refer to them; they are left out of prompts.
- A retired ID can't be reused: the primary key still holds it.

## 8. Language variants

- Each variant stores `source_hash`, the hash of the EN text it was
  translated from. If the EN text changes, the variant counts as stale until
  it is re-translated and reviewed.
- Variants are checked by the same rules as tailored text: every number,
  date and named entity in the variant appears in the source.

## 9. Authoring, backup and evaluation

**Authoring (P7).** One YAML file mirrors the concepts: roles with their
items nested, each item with its texts and `skills: [fastapi, postgresql]`,
and a `skills:` section with labels and relations. `profile import`
validates it with pydantic, shows the inserts, updates and retirements, and
asks before writing. The file is personal data and lives in
`data/profile/`. The format and workflow are in
[profile_guide.md](profile_guide.md).

**Backup (P8).** `profile export` writes the YAML; `pg_dump` writes the
whole database. Both go to `data/profile/`, and you keep a copy off the
machine.

**Evaluating the relations (P9).** In step 4, for about 15 dev postings
from the eval set, you mark the items you would want shown. Measure
recall@10 of the candidate shortlist with embeddings only, then with graph
expansion added, then with co-occurrence edges. A relation source stays only
if it raises recall without flooding the shortlist.

## 10. Mapping to rendering formats

The renderer (step 6) takes JSON shaped like JSON Resume; RenderCV's YAML
maps from the same fields.

| Profile | JSON Resume | RenderCV |
|---|---|---|
| `basics` | `basics.name`, `email`, `phone`, `location.city`, `location.countryCode` | `cv.name`, `email`, `phone`, `location` |
| `basics_link` | `basics.profiles[]` (`network`, `url`) | `cv.social_networks[]` |
| `basics_text` | `basics.label`, `basics.summary` | a text section |
| `role` (`work`) + `role_text` | `work[]`: `name`, `position`, `startDate`, `endDate`, `summary` | `ExperienceEntry`: `company`, `position`, `start_date`, `end_date`, `location`, `summary` |
| `item` (`achievement`, `responsibility`) | `work[].highlights[]` | `ExperienceEntry.highlights[]` |
| `role` (`education`) | `education[]`: `institution`, `studyType`, `area` | `EducationEntry`: `institution`, `degree`, `area` |
| `item` (`thesis`) | `education[].courses[]` or `summary` | `EducationEntry.highlights[]` |
| `item` (`project`) | `projects[]`: `name`, `description`, `url`, dates | `NormalEntry` |
| `item` (`certificate`) | `certificates[]`: `name`, `issuer`, `date`, `url` | `NormalEntry` or `OneLineEntry` |
| `item` (`publication`, `award`) | `publications[]`, `awards[]` | `PublicationEntry`, `NormalEntry` |
| `skill` (grouped by kind or a `broader` concept) | `skills[]`: `name`, `keywords[]` | `OneLineEntry` (`label`, `details`) |
| `spoken_language` | `languages[]`: `language`, `fluency` | `OneLineEntry` |

Handled in the template, not the profile: the PL RODO consent clause and
the DE Lebenslauf fields (photo, date of birth).

## 11. Not in the model

- Job-search preferences (home location, radius, salary floor, contract
  types) are local config, not profile data.
- Generated CVs and letters, and match results, get their own tables in
  later steps; they refer to profile IDs.

## 12. Open items

- Short and long text per item (one-line vs full bullet), if tailoring
  needs them.
- Whether `responsibility` stays separate from `achievement`.
- The label-matching rule (exact, case-folded, trigram), decided with data
  in step 4.
- Lightcast Open Skills: fill its column in §4.1 once API access arrives,
  then settle P2 and P9. The question it answers: are its subcategories a
  better concept layer than authored groups?
- Re-run the vocabulary spike on board tags from saved real postings.
