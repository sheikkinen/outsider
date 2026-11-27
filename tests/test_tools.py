"""Typed report boundary, derived verdict and observation marker.

Ported from the reader tests of the csap repository this package was copied from. The tested module
`outsider.tools` is outsider/tools.py (report parser, verdict rule, marker). Downstream, the marker is read back
by outsider/gh.py to count pull requests that have a posted report. Prompt content beyond the
headings is in adapter/prompts/outsider.yaml. Audience: maintainers running `pytest`.
MARKER_FIELDS is the ordered list of fields every marker must carry; `ref` is the git blob SHA of the
file (or the PR head SHA); prompt_digest is the SHA-256 of the reader's prompt text; `outsider_result`
is the graph state key holding the model's raw text, which finalize_report turns into the report.
"""

from __future__ import annotations

import hashlib
import re

import pytest
import yaml
from pydantic import ValidationError

from outsider import tools
from outsider.cli import PROMPT

GOOD = """## 1. In my own words

This module adds a checker that flags unlinked claims for maintainers.

## 2. Could I act on this file from its text alone?

YES

It states what it does and how to call it.

## 3. Words and references I could not understand

- **“CAP”** · What is a CAP?

## 4. What a reader would still need

- [ ] Test results.
"""

MARKER_KEYS = [k for k, _ in tools.MARKER_FIELDS]


def _obs(**over):
    base = {
        "ts": "2026-09-05T12:11:22Z",
        "source": "file:README.md",
        "ref": "1edb9e82" + "0" * 32,
        "input_sha256": "acb34bfc" + "1" * 56,
        "model": "gpt-5.6-sol",
        "prompt_digest": "3f9c2a1b0d4e5f67",
        "tool_version": "0.1.0",
        "derived_verdict": "NO",
        "s3": 4,
        "s4": 6,
    }
    base.update(over)
    return tools.Observation(**base)


def _marker_line(text: str) -> str:
    lines = [ln for ln in text.splitlines() if ln.strip()]
    assert lines[0].startswith("**Derived verdict:**")
    return lines[1]


def test_parse_good_report():
    r = tools.parse_report(GOOD)
    assert r.restatement.startswith("This module adds")
    assert r.model_opinion == "YES"
    assert [i.quote for i in r.section3] == ["CAP"]
    assert r.section4 == ["Test results."]


@pytest.mark.parametrize(
    "mutation",
    [
        lambda t: t.replace("## 3. Words", "## 3 Words"),
        lambda t: t.replace("## 4. What", "## 5. What"),
        lambda t: t + "\n## 1. In my own words\n\nagain\n",
        lambda t: t.replace("## 2.", "## X.").replace("## 3.", "## 2.").replace("## X.", "## 3."),
        lambda t: re.sub(r"(## 1\. In my own words\n)\nThis module[^\n]*\n", r"\1", t),
        lambda t: t.replace("YES\n", "MAYBE\n"),
        lambda t: t.replace(
            "- **“CAP”** · What is a CAP?", "\n".join(f"- **“T{i}”** · Q{i}?" for i in range(9))
        ),
        lambda t: t.replace("- [ ] Test results.", "\n".join(f"- [ ] item {i}" for i in range(11))),
        lambda t: t.replace("YES\n\nIt states what it does and how to call it.", "YES\n"),
        lambda t: t.replace("- **“CAP”** · What is a CAP?", "- **“CAP”**"),
        lambda t: t.replace("- [ ] Test results.", "- [ ] "),
        lambda t: t.replace(
            "## 3. Words and references I could not understand",
            "## 3. Words and references I could not understand (extra)",
        ),
        # the PR-only heading of the csap reader is no longer accepted
        lambda t: t.replace(
            "## 2. Could I act on this file from its text alone?",
            "## 2. Could I decide whether to merge this from the description alone?",
        ),
    ],
)
def test_parse_fails_closed(mutation):
    with pytest.raises(tools.ReportFormatError):
        tools.parse_report(mutation(GOOD))


def test_prompt_headings_and_example_match_the_parser():
    user = yaml.safe_load(PROMPT.read_text(encoding="utf-8"))["user"]
    for heading in tools.HEADINGS:
        assert user.count(heading) == 1, heading
    body = user.split(tools.HEADINGS[2], 1)[1].split(tools.HEADINGS[3], 1)[0]
    bullets = [ln.strip() for ln in body.splitlines() if ln.strip().startswith("- ")]
    assert len(bullets) == 1
    report = tools.parse_report(GOOD.replace("- **“CAP”** · What is a CAP?", bullets[0]))
    assert [(i.quote, i.question) for i in report.section3] == [
        ("exact short phrase", "one-line question")
    ]


def test_bold_only_item_is_rejected():
    with pytest.raises(tools.ReportFormatError, match="no quoted phrase"):
        tools.parse_report(GOOD.replace("“CAP”", "CAP"))


def test_nothing_is_empty_list():
    t = GOOD.replace("- **“CAP”** · What is a CAP?", "nothing").replace("- [ ] Test results.", "Nothing")
    r = tools.parse_report(t)
    assert r.section3 == [] and r.section4 == []


def test_derived_yes_requires_low_count_and_no_hedge():
    assert tools.derive_verdict(tools.parse_report(GOOD)) == "YES"
    two = GOOD.replace("- **“CAP”** · What is a CAP?", "- **“CAP”** · a?\n- **“REQ”** · b?")
    assert tools.derive_verdict(tools.parse_report(two)) == "YES"
    three = GOOD.replace(
        "- **“CAP”** · What is a CAP?", "- **“CAP”** · a?\n- **“REQ”** · b?\n- **“FR”** · c?"
    )
    assert tools.derive_verdict(tools.parse_report(three)) == "NO"


@pytest.mark.parametrize("hedge", ["does not say", "Something Called", "NOT STATED", "cannot tell"])
def test_derived_no_on_hedge_case_insensitive(hedge):
    t = GOOD.replace("for maintainers.", f"for maintainers; the text {hedge} who.")
    assert tools.derive_verdict(tools.parse_report(t)) == "NO"


def test_rendered_report_round_trips():
    r = tools.parse_report(GOOD)
    out = tools.render_report(r, _obs(derived_verdict="YES", s3=1, s4=1))
    assert out.startswith("**Derived verdict:** YES")
    assert "non-authoritative" in out
    again = tools.parse_report(out)
    assert again.model_opinion == r.model_opinion
    assert again.section3 == r.section3 and again.section4 == r.section4
    assert tools.parse_observation(out) == _obs(derived_verdict="YES", s3=1, s4=1)


def test_marker_fields_complete_unique_and_pathless():
    out = tools.render_report(tools.parse_report(GOOD), _obs())
    marker = _marker_line(out)
    assert marker.startswith("<!-- outsider reader | ") and marker.endswith(" -->")
    for key in MARKER_KEYS:
        assert marker.count(f"| {key}: ") == 1, key
    assert "| source: file:README.md | ref: 1edb9e82" in marker
    assert "| verdict: NO | s3: 4 | s4: 6 -->" in marker
    assert out.count("<!-- outsider reader |") == 1


@pytest.mark.parametrize(
    "bad",
    [
        {"ref": "1edb9e82" + "0" * 31},
        {"ref": "g" * 40},
        {"input_sha256": "ab" * 31},
        {"input_sha256": "-"},
        {"ts": "2026-09-05T12:11:22+00:00"},
        {"derived_verdict": "MAYBE"},
        {"s3": -1},
        {"source": "file:docs/README.md"},  # a path is not a base name
        {"source": "/tmp/x.md"},
        {"source": "gh:owner/repo"},  # no PR number
        {"source": "-"},
    ],
)
def test_observation_rejects_malformed_fields(bad):
    with pytest.raises(ValidationError):
        _obs(**bad)


def test_observation_accepts_pr_source_and_placeholder_ref():
    assert _obs(source="gh:o/r#12").source == "gh:o/r#12"
    assert _obs(ref="-").ref == "-"


def test_parse_observation_fails_closed():
    with pytest.raises(tools.ReportFormatError):
        tools.parse_observation(GOOD)
    out = tools.render_report(tools.parse_report(GOOD), _obs())
    marker = _marker_line(out)
    with pytest.raises(tools.ReportFormatError):
        tools.parse_observation(out.replace("## 1.", marker + "\n## 1.", 1))
    with pytest.raises(tools.ReportFormatError):
        tools.parse_observation(out.replace("| ref: ", "| ts: 2030-01-01T00:00:00Z | ref: ", 1))


def test_observation_survives_crlf():
    out = tools.render_report(tools.parse_report(GOOD), _obs())
    assert tools.parse_observation(out.replace("\n", "\r\n")) == _obs()


def test_git_blob_sha_matches_git():
    # `printf 'hello\n' | git hash-object --stdin`
    assert tools.git_blob_sha(b"hello\n") == "ce013625030ba8dba906f756967f9e9ca394464a"


def test_finalize_report_builds_observation_from_state(tmp_path):
    src = tmp_path / "input"
    src.write_bytes(b"print('hi')\n")
    report = tmp_path / "out" / "report.md"
    result = tools.finalize_report(
        {
            "outsider_result": {"output": GOOD},
            "input_path": str(src),
            "report_path": str(report),
            "model": "gpt-5.6-sol",
            "source": "file:hi.py",
            "ref": "a" * 40,
            "prompt_digest": "p" * 16,
            "tool_version": "0.1.0",
        }
    )
    assert result["derived_verdict"] == "YES"
    text = report.read_text(encoding="utf-8")
    obs = tools.parse_observation(text)
    assert (obs.source, obs.ref, obs.tool_version) == ("file:hi.py", "a" * 40, "0.1.0")
    assert obs.input_sha256 == hashlib.sha256(src.read_bytes()).hexdigest()
    assert (obs.s3, obs.s4) == (1, 1)
    assert str(src) not in text and str(tmp_path) not in text


def test_finalize_report_rejects_empty_output(tmp_path):
    with pytest.raises(tools.ReportFormatError):
        tools.finalize_report({"outsider_result": {"output": "  "}})
