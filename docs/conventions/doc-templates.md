# Documentation templates

## Where docs live

- `docs/` holds plans, policies, research notes and design decisions. In the
  earlier project it was gitignored as a local knowledge base, so code
  must never point at plan-internal IDs (see [code-style.md](code-style.md)).
  You may reference a real doc by path and section (`docs/contracts.md §3`).
- **Policy docs** (`logging.md`, `contracts.md`, `test_plan.md`) are
  current and authoritative. Update them when the policy changes.
- **Plans** (`<milestone>_implementation_plan.md`) are point-in-time records.
  Once a plan is done, mark it closed and stop editing it; later work gets a
  new plan.
- `docs/claude/` holds notes about the Claude tooling itself (e.g. subagent
  model configuration).
- Keep an index of which docs are authoritative and which are stale (in
  memory or in `docs/README.md`), and delete junk copies (`*.back`, empty
  dumps).

## Style for all docs

- Use short sentences, active voice, and concrete paths and commands.
- Put dates in absolute ISO form (`2026-12-07`).
- Use tables for audits, status and contracts. Use ✅ / ⚠️ / ❌ for status
  cells.
- Use relative links and backticked paths for code references.

---

## Template: implementation plan

```markdown
# <Milestone> Implementation Plan — <Theme>

> **Source:** <what this plan derives from: project plan section, audit commit, TODOs>.
>
> **Goal:** <1–3 sentences, then bullets of the concrete outcomes>.
>
> **Checkpoint:** <observable definition of done, e.g. "a stranger can clone,
> run `make init && make up && make all`, and within 30 min has …">.
>
> **Date:** YYYY-MM-DD
>
> **Scope note:** <what is explicitly out of scope>.

---

## 0. Current-state audit

### 0.1 Plan items
| Plan item | Status | Evidence / what's missing |
|---|---|---|

### 0.2 Items added since (TODOs in code)
### 0.3 What already works (do **not** re-implement)

## 1. Design principles and scope

## 2. Configuration changes (template + config models)
### 2.1 `<section>` (WS1)

## 3. Workstreams
### 3.0 WS0 — <name> (size)
Goal · Changes (files) · Tests · Done when

## 4. Dependencies
## 5. Operations run book
## 6. Test plan
## 7. Execution order
## 8. Checkpoint (definition of done)

## Decisions
| ID | Decision | Status (proposed / approved YYYY-MM-DD) |
|---|---|---|
```

Workstream (`WSn`) and decision (`D…`) IDs live **only** in docs and commit
discussion, never in code.

## Template: policy doc

```markdown
# <Topic> Policy

**Status:** adopted YYYY-MM-DD; amended YYYY-MM-DD (<one line>).
**Scope:** <which code it applies to>.

<One paragraph: what this defines, and that deviations are review findings.>

---

## 1. Rules            (numbered, each with a one-line rationale + code example)
## 2. Configuration
## 3. <Decision table> (e.g. log levels, contract tiers)
## 4. Syntax / conventions
## 5. Using it in a new module  (worked example)
## 6. Testing it
## Checklist           (- [ ] items for a new module)
```

## Template: README

The README is an **introduction to the app**. **(user rule)** It has no
experiment results or results tables. At most, it gives a short
"Recommended setup so far" and the known open problems, and points to the
lab notebook for details.

```markdown
# <Project>

<One-paragraph pitch.>

## Overview
### Pipeline stages
## Prerequisites
## Installation          (venv, pip install -e ".[dev]" -c constraints.txt, make init)
## Configuration         (template vs local config, required local values, known data notes)
## Usage
### 1. Build and deploy containers
### 2. Once containers are ready  (UIs, API endpoints, running the pipeline, stopping)
### Run experiments
#### Recommended setup so far
#### Open problems
### Run tests
## Makefile reference    (table: target → what it does)
## Project structure     (tree with one-line comments)
## What's committed vs. local
## License
```

## Template: lab notebook (`EXPERIMENTS.md.example`)

A committed `.example` template; the filled `EXPERIMENTS.md` is gitignored.

```markdown
# Experiments — lab notebook

> **Template.** Copy to `EXPERIMENTS.md` and fill it in run by run.
> `EXPERIMENTS.md` is gitignored; this `.example` file is committed.

<What problem the experiments address; one entry per experiment, grouped by series.>

## Setup              (shared artifacts, the reference run for comparisons)
## Workflow           (numbered: run config → report → significance test → fill entry)
## Standing caveats   (read before quoting any number)

## Series <X> — <question>
### EXP-001 — <name>
- **Hypothesis:**
- **Config diff:** (vs reference)
- **Result:** (metrics table)
- **Finding:**
- **Run id(s):**
```

Traceability: each experiment config sets run tags (`exp_id`, `series`,
`arm`) that match the notebook heading.

## Template: test plan (`docs/test_plan.md`)

```markdown
# Test Plan — <Project>

## 1. Objective           (layers, coverage target)
## 2. Test directory structure  (tree)
## 3. Test design principles
### 3.1 Standard structure (setup / act / assert / teardown via fixtures)
### 3.2 Positive and negative tests
### 3.3 Coverage target
### 3.4 Test intent, not implementation
### 3.5 Fixtures over configuration
### 3.6 Parametric tests
### 3.7 Mocking external services
## 4. Per-module test cases
## 5. Running the tests   (commands, markers, CI integration)
## 6. Acceptance criteria (- [x] checklist)
## 7. Status              (date, test count, coverage)
```
