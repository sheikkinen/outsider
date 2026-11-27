---
name: outsider-view
description: "Read one document or source file as someone with no project context and report what was understood, what could not be understood, and what a reader would still need. Use when: a document, plan, PR description or code file is about to be handed to people outside the team; an author wants to know which parts only make sense to insiders. Advisory. Input closure: the file text and its base name ONLY — no other files, no tools, no project instructions, no chat narrative."
argument-hint: "path to one file (or --pr <n> --repo owner/name)"
---

# Outsider view of one file

The contract is in the adjacent `doctrine.md`. This file only says how to
invoke the reader.

## Run it

```bash
outsider read <file>                             # report under $OUTSIDER_OUT
outsider read --pr <n> --repo owner/name         # a PR's title and body, report only
outsider read --pr <n> --repo owner/name --comment   # also post it: the observation
outsider selftest                                # canaries derive their pre-written verdicts
outsider count --repo owner/name                 # distinct PRs with a posted observation
```

Reports go to `$OUTSIDER_OUT` (default `./outsider-reports/`), together with a
log per run and the run lock. Nothing else is written.

## Read the report

- Line 1, **Derived verdict**: computed in code — YES iff section 3 has at most
  two items and section 1 contains no hedge. Not the model's opinion.
- Line 2: the observation marker (source, ref, input digest, model, prompt
  digest, tool version, verdict, counts).
- Section 3 is for the author: gloss or remove each quoted phrase.
- Section 4 is for whoever acts on the file: decide per item whether it exists
  elsewhere or is genuinely absent.

One run per file. Do not loop the reader until it says YES.

## Do not

- Run it from inside an outsider execution (it refuses with exit 70).
- Give it more than one file, or add context to the file "to help it".
- Treat the verdict as a gate. It is advisory.
