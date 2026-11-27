"""Optional GitHub source and sink, through the `gh` CLI.

The core never imports this module; `gh` is needed only when it is used.
A posted PR comment carrying a validated report is the durable observation
of that PR; `distinct_observed_prs` counts them from the markers alone.

Audience: maintainers of this package and engineers who run `outsider read` on a file and read the report it writes.
  parse_observation   reads a report's marker into a typed Observation (outsider/tools.py);
                      obs.ref is the marker's `ref`: the PR head SHA for a PR report.
  PLACEHOLDER         outsider/tools.py: "-", the ref of an input with no git SHA; a report with it
                      is not an observation of a PR.
  "outsider reader"   the text in every marker, used to find PR comments that are reports.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Iterable
from pathlib import Path

from pydantic import BaseModel

from outsider.tools import PLACEHOLDER, ReportFormatError, parse_observation


class GhError(RuntimeError):
    """A `gh` call failed."""


class PullRequest(BaseModel):
    repo: str
    number: int
    title: str
    body: str
    head_sha: str

    @property
    def source(self) -> str:
        return f"gh:{self.repo}#{self.number}"

    @property
    def text(self) -> str:
        return f"# {self.title}\n\n{self.body}\n"


def _gh(*args: str) -> str:
    proc = subprocess.run(["gh", *args], capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise GhError(f"gh {' '.join(args[:2])} failed: {proc.stderr.strip()}")
    return proc.stdout


def fetch_pr(number: int, repo: str) -> PullRequest:
    data = json.loads(
        _gh("pr", "view", str(number), "-R", repo, "--json", "title,body,headRefOid")
    )
    return PullRequest(
        repo=repo,
        number=number,
        title=data["title"],
        body=data["body"],
        head_sha=data["headRefOid"],
    )


def post_comment(number: int, repo: str, report: Path) -> None:
    _gh("pr", "comment", str(number), "-R", repo, "--body-file", str(report))


def is_observation_comment(body: str, *, repo: str, pr: int) -> bool:
    """True when *body* is a posted outsider report about this PR of this repo."""
    try:
        obs = parse_observation(body)
    except (ReportFormatError, ValueError):
        return False
    return obs.source == f"gh:{repo}#{pr}" and obs.ref != PLACEHOLDER


def distinct_observed_prs(comments: Iterable[tuple[int, str]], *, repo: str) -> set[int]:
    return {
        pr for pr, body in comments if is_observation_comment(body, repo=repo, pr=pr)
    }


def observed_prs(repo: str) -> set[int]:
    """Query GitHub for PRs of *repo* with an observation comment.

    The search only narrows candidates (it cannot see markers); the reducer
    decides. A fresh comment can take ~45 minutes to become searchable.
    """
    numbers = json.loads(
        _gh(
            "search", "prs", "--repo", repo, "--match", "comments", "outsider reader",
            "--limit", "1000", "--json", "number",
        )
    )
    comments: list[tuple[int, str]] = []
    for n in (d["number"] for d in numbers):
        bodies = _gh(
            "api", f"repos/{repo}/issues/{n}/comments", "--paginate", "--jq", ".[].body | @json"
        )
        comments += [(n, json.loads(line)) for line in bodies.splitlines() if line]
    return distinct_observed_prs(comments, repo=repo)
