# Outsider doctrine — the context-free reader

## What it is

An adversarial reader of one file. It reads a document or a source file as a
competent engineer who has never seen the project, and reports in four fixed
sections:

1. In my own words — what the file is, does or claims, and for whom.
2. Could I act on this file from its text alone? — YES/NO plus one reason;
   the model's opinion, recorded and never used as the decision.
3. Words and references I could not understand — at most 8, each an exact
   quoted phrase plus a one-line question.
4. What a reader would still need — at most 10 checklist items.

Its ignorance is the instrument. Context would blunt it.

## Inverted input closure (hard boundary)

- Input: the text of one file and its base name. Not its path, not the
  repository name, not neighbouring files, not this doctrine.
- The model node has no path grants and no tool grants
  (`allow_all_paths` and `allow_all_tools` are absent from the graph, outsider/adapter/graph.yaml, the YAMLGraph file that defines the reader).
- The graph runs from a fresh temporary directory outside any repository, so
  the Copilot CLI that runs the model cannot load project instructions. A reader who can see the
  rulebook is not an outsider.
- The model is pinned in that graph; the pin is recorded in every report.

## Derived verdict

Computed in code from the validated report, never asked of the model:
**YES** iff section 3 has at most two items **and** section 1 contains none of
`does not say`, `something called`, `not stated`, `cannot tell`
(case-insensitive). Otherwise **NO**.

The reader is a nagger: hard to please, and the same text can draw five items
in one run and none in the next. Hence: advisory, one run per file, never a
loop to YES, and any future gate must first measure repeat-run variance.

## Fail closed

The model's text is a claim. It is parsed into a typed report or rejected:
four headings, each exactly once, on complete lines and in order; a non-empty
restatement; a YES/NO opinion line with a reason; quoted section-3 phrases
with questions; the caps. A rejected text produces no report. The caller then
checks the written report's marker against what it asked for (source, ref,
input digest, model, prompt digest, tool version, verdict, counts) and rejects
any mismatch. The child process's exit code is never trusted.

## Observation

Each report carries one marker line:
`<!-- outsider reader | ts | source | ref | input | model | prompt | tool | verdict | s3 | s4 -->`.
`source` is `file:<basename>` or `gh:<owner/repo>#<n>`; `ref` is the git blob
SHA of the file or the PR head SHA. For PRs, a report posted as a comment is the
durable observation; `outsider count` counts distinct PRs from markers that
name that PR, never from prose.

## What it is not

Not a code reviewer, not a rewriter, not a gate, not automated. It does not
post unless asked to, does not approve, merge or block. Output is advisory
until a human acts on it.
