# Profile guide

How to write your master profile, load it into the database and keep it
safe. The model behind it (what a role, item or skill is, and why) is in
[profile_model.md](profile_model.md). A complete fictional example is the
synthetic persona,
[tests/fixtures/profile/synthetic_persona.yaml](../tests/fixtures/profile/synthetic_persona.yaml).

## The workflow

The database is the source of truth. You edit a YAML copy of it:

```bash
make profile-export      # database → data/profile/profile.yaml
# edit data/profile/profile.yaml
make profile-import      # shows what changes, asks, then writes
make profile-export      # writes the IDs of new roles and items into the file
```

The first time, the database is empty: copy the persona to
`data/profile/profile.yaml`, replace its content with yours, and import it.
The commands behind the targets:

```bash
python -m job_finder profile import PATH [--yes | --dry-run]
python -m job_finder profile export PATH
```

- `import` validates the whole file first, then lists each change (`add`,
  `change … : fields`, `retire`) and asks before writing. `--dry-run` only
  lists; `--yes` writes without asking (scripts, CI). Without a terminal,
  one of the two is required.
- `export` overwrites the file. If the file had other content (edits you
  haven't imported), the old version is kept next to it as
  `profile.yaml.<date>-<time>.bak`, e.g. `profile.yaml.20261215-142501.bak`.
  Backups are never overwritten; delete old ones yourself.

`data/profile/` is gitignored: your profile is personal data and never goes
into the repo.

## The file

```yaml
version: 1
basics: …          # name, contact data, links, headline and summary
roles: …           # jobs, degrees, volunteering, each with its items
items: …           # standalone items: side projects, certificates, courses
skills: …          # the skill vocabulary, with labels, refs and relations
languages: …       # spoken languages and levels
```

### Roles and items

```yaml
roles:
- id: r03                       # leave out for a new role
  kind: work                    # work | education | volunteer
  organisation: Zielony Most Software Sp. z o.o.
  location: Wrocław
  start: 2023-03                # 2023 or 2023-03; never a full date
  # no end: the role is current
  employment_type: full-time
  texts:
    en:
      title: Backend Developer
    pl:
      title: Programistka backendu
      status: reviewed
  items:
  - id: i007                    # leave out for a new item
    kind: achievement
    texts:
      en:
        text: Built the route-import API in FastAPI and PostgreSQL …
    skills:                     # skill → core | supporting
      fastapi: core
      docker: supporting
```

- **Item kinds:** `achievement`, `responsibility` (a bullet: needs `text`),
  and `project`, `thesis`, `certificate`, `course`, `publication`, `award`
  (need a `title`; `text` is optional).
- An item in a role has no dates of its own unless they differ from the
  role's. A standalone item (under top-level `items:`) needs a `start`.
- `skills` on an item is the evidence: `core` if the item is about that
  skill, `supporting` if the skill was used but wasn't the point. Every
  skill you claim needs at least one item; for a skill without a natural
  bullet, add a short item ("Fortran: numerical simulation codes").

### Texts and translations

Every role and item has an `en` text, which is the source. `pl` and `de` are
translations with a `status`:

- `draft`: not reviewed yet (e.g. machine-translated); not used in documents;
- `reviewed`: checked by you; used in documents.

When a translation is imported, it records a hash of the English text it was
made from (`source_hash`, written back by export; don't edit it). If you
later change the English text, import warns that the translation is stale.
Update it, keep `status: reviewed`, and delete its `source_hash` line, so the
next import records the new English text.

### Skills

```yaml
skills:
- id: postgresql                # lowercase slug, never reused
  name: PostgreSQL
  kind: tool                    # language | library | tool | platform |
                                # practice | domain | concept
  labels:                       # aliases and translations, per language
    en: [Postgres]
  refs:                         # the same skill in outside vocabularies
    stackoverflow: postgresql
    wikidata: {ref: Q192490, label: PostgreSQL}
  broader: [relational-databases]
  related: [sqlalchemy]
- id: relational-databases
  name: Relational databases
  kind: concept
```

- **Concepts** are groups such as "relational databases". A concept has at
  least one skill listing it under `broader`, and no item links to it
  directly: link the concrete skill (`postgresql`) instead.
- **Relations:** `broader` points to a group the skill belongs to;
  `alternative` means either would do the job (`django` / `fastapi`);
  `related` means often used together. `alternative` and `related` have no
  direction: write each pair once, under either skill. The profile keeps it
  under the skill whose id sorts first, and export writes it there.
- **Shorthands:** a label, relation or ref written as a plain string is
  yours. The long form records where it came from, e.g.
  `{label: Statistik, source: wikidata}` or
  `{skill: pydantic, source: stackoverflow}`.

### Spoken languages

```yaml
languages:
- code: de                      # ISO 639-1
  level: B2                     # A1 … C2, or native
  note: Fluent in meetings; formal writing is slower.
  certificate: i013             # optional: the certificate item
```

## IDs and removing things

- Roles are `r01`, `r02`, …; items `i001`, `i002`, …. Import gives new
  entries the next free number; export writes it into the file.
- **Removing** a role, item or skill from the file **retires** it: it stays
  in the database (generated CVs and match results refer to it) and is left
  out of exports and prompts. Its ID is never used again, and import refuses
  a file that brings it back. To restore something, add it as a new entry.
- Spoken languages, labels, refs and relations are simply replaced.

## Backup

```bash
make profile-backup      # export + pg_dump into data/profile/
```

This writes the profile file and a full SQL dump (which also holds retired
entries) into `data/profile/`. Neither is in git: copy them off the machine.

## What the database enforces

Import validates the file before writing, but the database checks the same
rules for any writer: roles, items and skills can't be deleted; concepts
have no evidence and at least one narrower skill; IDs, kinds, levels and
dates must be valid; the English text is the source and translations carry
their `source_hash`.
