"""Test support for the outsider tests. Audience: maintainers running `pytest`.
derived verdict: YES iff report section 3 has at most 2 items and section 1 contains none of the hedge phrases "does not say", "something called", "not stated", "cannot tell"; otherwise NO.
marker format: <!-- outsider reader | ts | source | ref | input | model | prompt | tool | verdict | s3 | s4 -->
tools.finalize_report(state): reads state keys outsider_result (the model's text), source, ref, input_path, model,
prompt_digest, tool_version and report_path; validates the text; writes the report (with its marker) to report_path.
Report sections: 3 = quoted words the reader could not understand, one item per phrase with a question; 4 = a checklist
of what a reader would still need, one item per bullet. s3 and s4 in the marker are those item counts.
Used by tests/test_cli.py and tests/test_gh.py, which assert on the exit code, the written report and the
recorded command line.
Terms: the reader/report/marker/s3/s4/derived verdict are defined in outsider/tools.py;
`outsider.cli` is outsider/cli.py; the graph is outsider/adapter/graph.yaml.
`env` (a fixture here) makes a temp project and output directory and replaces the YAMLGraph command with
FAKE_YAMLGRAPH, which runs the real `tools.finalize_report` on canned model text (VALID_REPORT)
without calling a model. FAKE_* environment variables steer it; OUTSIDER_EXECUTION is the sentinel
variable the CLI sets (to a non-empty marker value) for the graph process, to mark runs it started; `cli.yamlgraph_command` returns the command the CLI runs.
"""

from __future__ import annotations

import sys

import pytest

from outsider import cli

FAKE_YAMLGRAPH = r'''
"""Stand-in for `yamlgraph graph run`: runs the real finalize tool on canned model text."""
import json, os, sys
from pathlib import Path
from outsider import tools

argv = sys.argv[1:]
state = dict(argv[i + 1].split("=", 1) for i, a in enumerate(argv) if a == "--var")
Path(os.environ["FAKE_RECORD"]).write_text(json.dumps({
    "cwd": os.getcwd(), "argv": argv, "state": state,
    "sentinel": os.environ.get("OUTSIDER_EXECUTION"),
    "input_text": Path(state["input_path"]).read_text(encoding="utf-8"),
}))
if os.environ.get("FAKE_GRAPH_FAIL"):
    sys.exit(1)
state["outsider_result"] = {"output": Path(os.environ["FAKE_MODEL_OUTPUT"]).read_text(encoding="utf-8")}
tools.finalize_report(state)
mutation = os.environ.get("FAKE_MARKER_MUTATION")
if mutation:
    report = Path(state["report_path"])
    text = report.read_text(encoding="utf-8")
    old, new = mutation.split("=>")
    report.write_text(text.replace(old, new), encoding="utf-8")
'''

VALID_REPORT = """## 1. In my own words

A small module that adds two numbers for callers.

## 2. Could I act on this file from its text alone?

YES

It says what it does.

## 3. Words and references I could not understand

nothing

## 4. What a reader would still need

- [ ] Test results.
"""


@pytest.fixture
def env(tmp_path, monkeypatch):
    fake = tmp_path / "fake_yamlgraph.py"
    fake.write_text(FAKE_YAMLGRAPH, encoding="utf-8")
    model_out = tmp_path / "model_output.md"
    model_out.write_text(VALID_REPORT, encoding="utf-8")
    monkeypatch.setattr(cli, "yamlgraph_command", lambda: [sys.executable, str(fake)])
    monkeypatch.delenv("OUTSIDER_EXECUTION", raising=False)
    monkeypatch.setenv("OUTSIDER_OUT", str(tmp_path / "out"))
    monkeypatch.setenv("FAKE_MODEL_OUTPUT", str(model_out))
    monkeypatch.setenv("FAKE_RECORD", str(tmp_path / "record.json"))
    monkeypatch.chdir(tmp_path)
    return tmp_path


