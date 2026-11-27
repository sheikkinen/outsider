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


