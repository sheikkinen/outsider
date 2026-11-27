# outsider

A reader with no context. Give it one file — a document, a plan, a pull
request description, a source file or a config file — and it reports what
an engineer who has never seen your project can and cannot understand from
that file alone.

The reader is a language model run through the Copilot CLI. It sees only the
file's text and its base name. It runs from an empty temporary directory, has
no file or tool access, and cannot load your project's agent instructions.

## Install

```bash
pip install -e .            # or: uv pip install -e ".[dev]"
```

Needs Python 3.11+, the [YAMLGraph](https://pypi.org/project/yamlgraph/)
package (installed as a dependency; it runs the three-step graph), and an
authenticated `copilot` CLI that can use the pinned model (`gpt-6.2-sol`).
The `gh` CLI is needed only for pull requests.

## Use

```bash
outsider read path/to/file.md                 # one report
outsider read path/to/file.md --label name    # label used in the report's file name
outsider read --pr 42 --repo owner/name       # a PR's title and body
outsider read --pr 42 --repo owner/name --comment   # and post the report on the PR
outsider selftest                             # six canaries vs. pre-written verdicts
outsider count --repo owner/name              # PRs that have a posted report
outsider install-skill <skills-dir>           # copy the agent skill, e.g. into .github/skills
```

Reports, one log per run and the run lock go to `$OUTSIDER_OUT`
(default `./outsider-reports/`). Nothing else is written.

## What a report says

Line 1 is the **derived verdict**, computed in code: YES when section 3 lists
at most two items and section 1 uses none of the hedge phrases ("does not
say", "something called", "not stated", "cannot tell"). Line 2 is a hidden
HTML comment recording what was read and how (the observation marker). Then
four sections:

1. **In my own words** — the reader's summary of the file.
2. **Could I act on this file from its text alone?** — the model's own YES/NO.
   Kept for information only; it says YES too easily to be used.
3. **Words and references I could not understand** — up to 8 quoted phrases,
   each with a question. The author should explain or remove each one.
4. **What a reader would still need** — up to 10 items the file does not
   provide.

The reader is strict and not repeatable: the same file can get five items
in one run and none in the next. Treat a report as advice. Run it once per
file, and do not keep rerunning until it says YES. A better use of repeated
runs is the loop described in the dogfood record below: read the section-3
items, explain the real gaps in the file, then run again.

A model text that does not follow the four-section format is rejected and no
report is written; the command exits 1. The written report is also checked
against the run that produced it (file digest, model, prompt digest,
version, counts) before it is accepted.

## Terms

- **reader** — the language model, run through the Copilot CLI by the graph, that sees one file's text.
- **report** — the reader's four-section answer, written as a Markdown file (see "What a report says").
- **marker** — the one HTML-comment line in a report: `ts | source | ref | input | model | prompt | tool | verdict | s3 | s4`.
- **s3, s4** — how many items sections 3 and 4 of the report have.
- **derived verdict** — YES or NO computed in code from the report, never taken from the model.
- **observation** — a marker parsed back into a typed record; a posted PR comment that carries one is the durable record of that PR.
- **the graph** — `outsider/adapter/graph.yaml`, a YAMLGraph workflow (YAMLGraph is the Python graph-runner library this package depends on).
- **canary** — a fixture input whose expected verdict was written down before it was run; `outsider selftest` checks them.

## Layout

| Path | What it is |
|---|---|
| `outsider/cli.py` | the `outsider` command: lock, clean child directory, runs the graph, validates the report |
| `outsider/tools.py` | parser, typed report, verdict rule, marker; also the graph's two Python steps |
| `outsider/gh.py` | optional GitHub source and sink (fetch PR, post comment, count) |
| `outsider/adapter/graph.yaml` | YAMLGraph graph: read file → model → validate and write report |
| `outsider/adapter/prompts/outsider.yaml` | the reader's prompt |
| `outsider/skill/outsider-view/` | agent skill (`SKILL.md`) and its contract (`doctrine.md`: what the reader may see, how the verdict is derived, what the tool is not) |
| `outsider/fixtures/` | canary inputs and their expectations, written before each run |
| `tests/` | unit tests (fakes stand in for the model and `gh`) and the live acceptance test |
| `MANIFEST.yaml` | where this came from and what changed |

## Tests

```bash
.venv/bin/python -m pytest              # unit tests; fakes stand in for yamlgraph and gh
.venv/bin/python -m pytest -m live      # dogfood: the real reader on every file of this repository
```

The live run calls the model once per file (about 20 s each).

## Dogfood record

The acceptance test runs `outsider read` once on every file of this
repository except the canary inputs (the selftest covers those). Every run
must produce a valid report; any rejected model text fails it.

**Baseline** (2026-11-27, `gpt-6.2-sol`, package 0.1.0): 18 of 18 valid
reports, acceptance test passed; 2 files YES, 16 NO.

**Improvement loop** (same day): for each file, read the reader's section-3
items, add an in-file explanation of every real gap (comments, docstrings and
glossary entries only; no behavior changed), and run the reader again; at most
5 rounds per file, stopping a file at its first YES. Result: every file
reached YES within 5 rounds.

| Round of first YES | Files |
|---|---|
| 1 (no change needed) | `SKILL.md`, `doctrine.md`, `outsider/__init__.py` |
| 2 | `prompts/outsider.yaml`, `gh.py`, `tools.py`, `test_dogfood.py`, `test_portability.py` |
| 3 | `MANIFEST.yaml`, `.gitignore`, `pyproject.toml`, `cli.py`, `test_cli.py` |
| 4 | `README.md`, `graph.yaml`, `conftest.py`, `test_gh.py` |
| 5 | `test_tools.py` |

**Confirmation run** on the final files (one run each): 18 of 18 valid
reports, acceptance test passed; **11 YES, 7 NO**. The NO files were
`outsider/__init__.py`, `gh.py`, `doctrine.md`, `pyproject.toml`,
`test_cli.py`, `test_dogfood.py` and `test_tools.py`, each with 0 to 4
section-3 items or a hedge.

What this shows:

- The reader finds real gaps, and filling them moves files from NO to YES:
  YES went from 2 of 18 to 11 of 18 on identical runs (one per file).
- It is not stable. All seven NO files in the confirmation run had reached YES
  earlier, most with no edit since (two of them, `outsider/__init__.py` and
  `doctrine.md`, were YES in round 1), and the items it flags change from run to
  run. A single YES is weak evidence and a single NO is advice, not a defect.
- What it flags in code is mostly cross-module names and unexplained
  abbreviations. Adding a short header to each file (who it is for, the few terms
  it uses, where the rest is defined) removed most of them; this copies a little
  definition text into several files on purpose, since each file is read alone.
- One of my own glosses was wrong (it said a function stored a value that it in
  fact reads); the reader caught it as a contradiction in a later round.
  Explanations added to please the reader still need a human check.
