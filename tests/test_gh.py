"""Tests of outsider/gh.py with a fake `gh` command. Audience: maintainers running `pytest`.
derived verdict: YES iff report section 3 has at most 2 items and section 1 contains none of the hedge phrases "does not say", "something called", "not stated", "cannot tell"; otherwise NO.
marker format: <!-- outsider reader | ts | source | ref | input | model | prompt | tool | verdict | s3 | s4 -->
Report sections: 3 = quoted words the reader could not understand, one item per phrase with a question; 4 = a checklist
of what a reader would still need, one item per bullet. s3 and s4 in the marker are those item counts.
`env` (tests/conftest.py) makes a temp project and output directory and swaps in the fake graph runner;
VALID_REPORT is a model text with the four headings that parse_report accepts. The graph is
adapter/graph.yaml.
Terms: the reader/report/marker/s3/s4/derived verdict are defined in outsider/tools.py;
`outsider.cli` is outsider/cli.py; the graph is outsider/adapter/graph.yaml.
`env` and VALID_REPORT (a well-formed report text) are in tests/conftest.py; `cli.PACKAGE` is the outsider/ package directory. An Observation is a report's marker parsed into a
record (outsider/tools.py); a PR comment counts as one when its marker names that repo and PR with a real
head SHA (gh.is_observation_comment). s3/s4: section 3 and 4 item counts.
"""

from __future__ import annotations

import stat
import sys

import pytest
from conftest import VALID_REPORT

from outsider import cli, gh, tools

HEAD = "a" * 40
FAKE_GH = """#!{py}
import json, os, shutil, sys
args = sys.argv[1:]
with open(os.environ["GH_LOG"], "a") as fh:
    fh.write(json.dumps(args) + "\\n")
if args[:2] == ["pr", "view"]:
    print(json.dumps({{"title": "T", "body": "B body", "headRefOid": "{head}"}}))
elif args[:2] == ["pr", "comment"]:
    shutil.copy(args[args.index("--body-file") + 1], os.environ["GH_POSTED"])
    sys.exit(int(os.environ.get("GH_COMMENT_RC", "0")))
else:
    sys.exit(2)
"""


@pytest.fixture
def fake_gh(env, monkeypatch):
    b = env / "bin"
    b.mkdir()
    exe = b / "gh"
    exe.write_text(FAKE_GH.format(py=sys.executable, head=HEAD), encoding="utf-8")
    exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{b}:{__import__('os').environ['PATH']}")
    monkeypatch.setenv("GH_LOG", str(env / "gh.log"))
    monkeypatch.setenv("GH_POSTED", str(env / "posted.md"))
    return env


def _calls(env):
    import json

    return [json.loads(ln) for ln in (env / "gh.log").read_text().splitlines()]


def test_pr_comment_posts_the_report_byte_for_byte(fake_gh):
    assert cli.main(["read", "--pr", "42", "--repo", "o/r", "--comment"]) == 0
    reports = list((fake_gh / "out").glob("outsider-pr-42-*.md"))
    assert len(reports) == 1
    posted = fake_gh / "posted.md"
    assert posted.read_bytes() == reports[0].read_bytes()
    obs = tools.parse_observation(posted.read_text(encoding="utf-8"))
    assert (obs.source, obs.ref) == ("gh:o/r#42", HEAD)
    assert [c[:2] + [c[c.index("-R") + 1]] for c in _calls(fake_gh)] == [
        ["pr", "view", "o/r"],
        ["pr", "comment", "o/r"],
    ]
    assert gh.is_observation_comment(posted.read_text(), repo="o/r", pr=42)


def test_pr_without_comment_is_report_only(fake_gh, capsys):
    assert cli.main(["read", "--pr", "42", "--repo", "o/r"]) == 0
    assert not (fake_gh / "posted.md").exists()
    assert "not posted" in capsys.readouterr().out


def test_comment_failure_exits_nonzero(fake_gh, monkeypatch, capsys):
    monkeypatch.setenv("GH_COMMENT_RC", "1")
    assert cli.main(["read", "--pr", "42", "--repo", "o/r", "--comment"]) == 1
    assert "no observation recorded" in capsys.readouterr().err


def test_pr_needs_repo(fake_gh):
    with pytest.raises(SystemExit) as exc:
        cli.main(["read", "--pr", "42"])
    assert exc.value.code == 64


def _report(source: str, ref: str = HEAD) -> str:
    rep = tools.parse_report(VALID_REPORT)
    obs = tools.Observation(
        ts="2026-11-27T10:00:00Z", source=source, ref=ref, input_sha256="1" * 64,
        model="m", prompt_digest="p", tool_version="0.1.0", derived_verdict="YES", s3=0, s4=1,
    )
    return tools.render_report(rep, obs)


def test_reducer_counts_only_markers_attributed_to_that_pr():
    comments = [
        (42, _report("gh:o/r#42")),
        (42, _report("gh:o/r#42")),  # duplicate
        (43, _report("gh:o/r#99")),  # another PR's report
        (44, _report("gh:x/y#44")),  # another repo
        (45, _report("file:README.md")),  # a copied file report
        (46, _report("gh:o/r#46", ref="-")),
        (47, "I ran the outsider reader; looks fine."),
        (48, "<!-- outsider reader | ts: broken -->"),
    ]
    assert gh.distinct_observed_prs(comments, repo="o/r") == {42}


def test_core_does_not_import_gh():
    for mod in ("outsider/cli.py", "outsider/tools.py"):
        text = (cli.PACKAGE / mod.split("/", 1)[1]).read_text(encoding="utf-8")
        top = [ln for ln in text.splitlines() if ln.startswith(("import ", "from "))]
        assert not any("gh" in ln.split() for ln in top), mod
