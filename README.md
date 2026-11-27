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
file, and do not keep rerunning until it says YES.

A model text that does not follow the four-section format is rejected and no
report is written; the command exits 1. The written report is also checked
against the run that produced it (file digest, model, prompt digest,
version, counts) before it is accepted.

## Layout

| Path | What it is |
|---|---|
| `outsider/cli.py` | the `outsider` command: lock, clean child directory, runs the graph, validates the report |
| `outsider/tools.py` | parser, typed report, verdict rule, marker; also the graph's two Python steps |
| `outsider/gh.py` | optional GitHub source and sink (fetch PR, post comment, count) |
| `outsider/adapter/graph.yaml` | YAMLGraph graph: read file → model → validate and write report |
| `outsider/adapter/prompts/outsider.yaml` | the reader's prompt |
| `outsider/skill/outsider-view/` | agent skill (`SKILL.md`) and its contract (`doctrine.md`) |
| `outsider/fixtures/` | canary inputs and their expectations, written before each run |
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
must produce a valid report; any rejected model text fails it. The results
are below.

Run 2026-11-27T11:05–11:10Z, `gpt-6.2-sol`, package 0.1.0 at commit
`a066410`: **18 of 18 files produced a valid report; acceptance test passed.**
One run per file. Glosses were added afterwards and nothing was rerun.

| File | Verdict | s3 | s4 | Section-3 disposition |
|---|---|---|---|---|
| `.gitignore` | NO | 1 | 2 | glossed: what writes `outsider-reports/` |
| `MANIFEST.yaml` | NO | 8 | 4 | all 8 glossed in a header glossary (ids, rule, hedges, caps, s3/s4, canaries) |
| `README.md` | YES | 1 | 3 | accepted: `doctrine.md` (A) |
| `outsider/__init__.py` | YES | 1 | 2 | accepted: "context-free reader" is the package's definition, explained in README |
| `outsider/adapter/graph.yaml` | NO | 5 | 6 | accepted: prompt, `outsider.cli`, `outsider.tools`, step functions (A) |
| `outsider/adapter/prompts/outsider.yaml` | NO | 0 | 2 | nothing to gloss; NO came from a hedge in section 1 |
| `outsider/cli.py` | NO | 8 | 3 | accepted: verdict, s3/s4, graph, prompt, parser, skill (A) |
| `outsider/gh.py` | NO | 4 | 4 | glossed `PLACEHOLDER` at its definition; rest accepted (A) |
| `outsider/skill/outsider-view/SKILL.md` | YES | 1 | 5 | accepted: `doctrine.md` (A) |
| `outsider/skill/outsider-view/doctrine.md` | NO | 1 | 3 | accepted: "the graph" (A) |
| `outsider/tools.py` | NO | 2 | 4 | accepted: `outsider_result`, `yamlgraph` (A); NO came from a hedge |
| `pyproject.toml` | NO | 6 | 5 | accepted: package-data globs and entry point (A) |
| `tests/conftest.py` | NO | 4 | 3 | accepted (A, B) |
| `tests/test_cli.py` | NO | 6 | 5 | accepted (A, B) |
| `tests/test_dogfood.py` | NO | 7 | 3 | accepted (A) |
| `tests/test_gh.py` | NO | 7 | 4 | accepted (A, B) |
| `tests/test_portability.py` | NO | 8 | 4 | all 8 glossed in the docstring (AC-1, the forbidden host names) |
| `tests/test_tools.py` | NO | 4 | 3 | glossed "csap NC-598"; rest accepted (A) |

Accepted categories:

- **A — defined in a sibling file.** A file read alone cannot see its imports,
  its graph or its companion doctrine. The name is defined in the file listed
  under Layout. Copying those definitions into every file would only duplicate
  them.
- **B — test fixture.** `env`, `VALID_REPORT`, `record.json` and the `FAKE_*`
  variables are defined in `tests/conftest.py`.

What this shows: the reader works on code, config and prose. On code it
mostly flags cross-module names. On prose it flags genuinely opaque project
identifiers, which is the case the MANIFEST and portability glosses fixed.
