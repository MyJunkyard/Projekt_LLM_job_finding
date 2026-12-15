# Eval-set guide

How to collect job postings for the eval set, how to record them in the
manifest, and how the set is checked. The eval set drives model and prompt
decisions (see [PROJECT_BRIEF.md](PROJECT_BRIEF.md) §8), so it has to be
varied, stable and honest about what was used for tuning.

## Two sets, one format

| Set | Where | Committed | Purpose |
|---|---|---|---|
| Synthetic | `evalsets/synthetic/` | yes | 9 fictional postings, 3 per language. CI checks the set; later steps record model output on it for replay tests. |
| Real | `data/evalsets/real/` | **no** (gitignored) | About 30 real postings, 10 per language. Model and prompt choices are made on this set. |

Both sets have the same layout:

```
<set>/
  manifest.yaml       one entry per posting
  raw/pl-001.txt      the posting's text, or
  raw/en-002.html     the saved HTML page
```

`make init` creates the real set from the template
[`evalsets/manifest.example.yaml`](../evalsets/manifest.example.yaml).
Its location is `evalsets.real_dir` in `params.yaml`.

Real postings never go into git. The repo is public, and the postings are
copyrighted texts that sometimes name recruiters. **Back up
`data/evalsets/real/` yourself**, outside the repo.

## Capturing a posting

1. Pick the next free id for the language: `pl-001`, `pl-002`, … An id is
   never reused, even after you remove a posting.
2. Save the posting as `raw/<id>.html` or `raw/<id>.txt`:
   - **HTML** (preferred when the page is mostly the posting): the browser's
     "Save page as… → Web page, HTML only". Keep the boilerplate. Stripping
     it is the pre-processor's job, and the eval should test that.
   - **Text**: copy the posting's main text into a UTF-8 `.txt` file, when
     the HTML is a script-heavy app shell with no text in it.
3. Don't edit the file after you add it to the manifest. Its sha256 is
   pinned; changing even a line ending fails the check.
4. Add an entry to `manifest.yaml`:

   ```yaml
   - id: pl-004
     language: pl                 # main language of the text: pl | en | de
     source: justjoin.it          # board, ATS or API it came from
     url: https://...             # where you found it
     captured_at: 2026-12-10
     raw_file: raw/pl-004.html    # raw/<id>.html or raw/<id>.txt
     sha256: ...                  # see below
     split: dev                   # dev | heldout (see "Held-out split")
     tags: [mode-hybrid, salary-b2b-rate, seniority-senior]
     variant_of: en-007           # optional: the same job in another language
   ```

5. Run `make evalset-check`. For a new file, the check reports
   `sha256 of raw/pl-004.html is <hash>, the manifest says ...`. Copy that
   hash into the entry and run the check again.

## Held-out split

Of the 10 postings per language, **3 are `heldout`**, 7 are `dev`.

- Decide the split **when you add the posting**, before you write gold labels
  or look at model output on it. A good habit: make every third posting you
  collect in a language held-out.
- Held-out postings are never used as few-shot examples and never looked at
  while tuning prompts. They measure whether a change generalises.
- Both postings of a `variant_of` pair are in the same split. Otherwise the
  held-out job leaks into dev through its translation. The check enforces
  this.

## Coverage checklist

Tag each posting with what it covers. When collection ends, every tag below
should appear at least once in the set; `evalset check` lists the tags not
covered yet. Other tags are allowed (lowercase, words joined by hyphens).

| Tag | The posting… |
|---|---|
| `mode-onsite` | requires working on site |
| `mode-hybrid` | is hybrid (some days in the office) |
| `mode-remote-eu` | is remote and open to anyone in the EU |
| `mode-remote-country` | is remote but limited to some countries ("remote, Poland only") |
| `salary-monthly-gross` | gives a monthly gross salary (typical PL employment contract, UoP) |
| `salary-b2b-rate` | gives a net hourly or daily rate (B2B, contractor) |
| `salary-yearly` | gives a yearly salary (typical in DE) |
| `salary-none` | gives no salary |
| `lang-level` | requires a language at a stated level ("Deutsch C1", "English B2", "verhandlungssicher") |
| `seniority-junior` / `-mid` / `-senior` | is at that level (lead and principal count as senior) |
| `mixed-language` | mixes two languages in one text (e.g. PL intro, EN requirements) |
| `boilerplate-heavy` | is long and mostly company text, benefits or legal clauses |

Also aim for:

- **Several sources:** at least one posting from an ATS job-board API
  (Greenhouse, Lever, Ashby), one from an aggregator (Adzuna), one from a PL
  board (Pracuj.pl, JustJoin.it, No Fluff Jobs) and one from a DE board
  (StepStone, Arbeitsagentur). The check reports counts per language and
  split; sources are visible in the manifest.
- **One variant pair:** the same job posted in two languages
  (`variant_of`).
- **Some poor matches:** postings you would not apply for, so matching has
  negatives to rank low.

## Finishing the set

When each language has 10 postings with 3 held-out, set `complete: true`.
From then on the check fails if the targets aren't met, so the set can't
shrink by accident.

## The check

```bash
make evalset-check                                  # every configured set
python -m job_finder evalset check --set real       # only one set
```

It checks:

- the manifest format, unique ids, and that variant pairs are valid and in the same split;
- that synthetic and real postings don't mix (`synthetic: true` only in the synthetic set);
- every raw file exists and matches its sha256;
- no unlisted files in `raw/` (dotfiles are ignored);
- the targets, once the set is `complete`.

It reports counts per language and split, the checklist tags not covered
yet, and the set's **content hash**. Eval runs record that hash as the
eval-set version. It changes when any manifest field changes, and the pinned
sha256 values tie it to the raw files. Fields left at their default don't
count, so a new optional field in the format keeps existing versions.

## The synthetic set

The 9 postings in `evalsets/synthetic/` are fictional: invented companies,
links and e-mail addresses on the reserved `example.com` domain. They follow
real patterns without copying any posting. Together they cover the whole
checklist, both file types and one variant pair (`pl-001` / `en-001`). CI
checks them on every commit (`tests/functional/test_evalset_synthetic.py`).

To change a synthetic posting, edit its file, update its `sha256` in the
manifest, and run the tests.
