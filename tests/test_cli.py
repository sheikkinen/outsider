"""Tests of outsider/cli.py with a fake graph runner. Audience: maintainers running `pytest`.
derived verdict: YES iff report section 3 has at most 2 items and section 1 contains none of the hedge phrases "does not say", "something called", "not stated", "cannot tell"; otherwise NO.
marker format: <!-- outsider reader | ts | source | ref | input | model | prompt | tool | verdict | s3 | s4 -->
Terms: the reader/report/marker/s3/s4/derived verdict are defined in outsider/tools.py;
`outsider.cli` is outsider/cli.py; the graph is outsider/adapter/graph.yaml.
`env` is the fixture in tests/conftest.py. `cli.GRAPH` is the packaged graph.yaml; `cli.SELFTEST` maps
each canary input to its expected verdict. `parse_observation` and `derived_verdict` are from
outsider/tools.py; s3/s4 are the section 3 and 4 item counts. doctrine.md is outsider/skill/outsider-view/doctrine.md.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from outsider import cli


def _record(env: Path) -> dict:
    import json

    return json.loads((env / "record.json").read_text())


def _input(env: Path, name: str = "adder.py", text: str = "def add(a, b):\n    return a + b\n") -> Path:
    d = env / "project" / "src"
    d.mkdir(parents=True, exist_ok=True)
    p = d / name
    p.write_text(text, encoding="utf-8")
    return p


def test_read_file_writes_validated_report(env):
    src = _input(env)
    assert cli.main(["read", str(src)]) == 0
    reports = list((env / "out").glob("outsider-adder.py-*.md"))
    assert len(reports) == 1
    from outsider import tools

    obs = tools.parse_observation(reports[0].read_text(encoding="utf-8"))
    assert obs.source == "file:adder.py"
    assert obs.ref == tools.git_blob_sha(src.read_bytes())
    assert obs.model == cli.model_pin() and obs.prompt_digest == cli.prompt_digest()
    assert obs.derived_verdict == "YES" and (obs.s3, obs.s4) == (0, 1)
    assert not (env / "out" / ".lock").exists()


def test_input_closure_child_sees_only_text_and_base_name(env):
    src = _input(env)
    cli.main(["read", str(src)])
    rec = _record(env)
    cwd = Path(rec["cwd"]).resolve()
    assert cwd.name.startswith("outsider-") and not cwd.exists()  # fresh and removed
    assert env.resolve() not in cwd.parents and Path.cwd().resolve() not in cwd.parents
    assert rec["sentinel"] == "1"
    assert rec["state"]["file_name"] == "adder.py"
    assert rec["input_text"] == src.read_text(encoding="utf-8")
    assert Path(rec["state"]["input_path"]).parent.resolve() == cwd
    # no variable carries the original path or its directories
    assert not any("project" in v for v in rec["state"].values())


def test_graph_grants_no_access_and_prompt_takes_only_text_and_name():
    import yaml

    text = cli.GRAPH.read_text(encoding="utf-8")
    graph = yaml.safe_load(text)
    node = graph["nodes"]["outsider"]
    assert node["type"] == "copilot" and node["cli_flags"]["model"]
    assert "allow_all" not in text
    assert set(node["variables"]) == {"file_name", "file_text"}
    prompt = cli.PROMPT.read_text(encoding="utf-8")
    import re

    assert set(re.findall(r"{{\s*(\w+)\s*}}", prompt)) == {"file_name", "file_text"}


def test_graph_failure_fails_closed(env, monkeypatch, capsys):
    monkeypatch.setenv("FAKE_GRAPH_FAIL", "1")
    assert cli.main(["read", str(_input(env))]) == 1
    assert "NO VALID REPORT" in capsys.readouterr().err
    assert not list((env / "out").glob("*.md"))


def test_malformed_model_text_fails_closed(env, capsys):
    (env / "model_output.md").write_text("## 1. In my own words\n\nonly one\n", encoding="utf-8")
    assert cli.main(["read", str(_input(env))]) == 1
    assert "NO VALID REPORT" in capsys.readouterr().err


@pytest.mark.parametrize(
    "mutation",
    ["| source: file:adder.py |=>| source: file:other.py |", "<!-- outsider reader |=><!-- x |"],
)
def test_report_whose_marker_does_not_match_the_run_is_rejected(env, monkeypatch, capsys, mutation):
    monkeypatch.setenv("FAKE_MARKER_MUTATION", mutation)
    assert cli.main(["read", str(_input(env))]) == 1
    assert "NO VALID REPORT" in capsys.readouterr().err


def test_losing_process_leaves_the_lock_intact(env):
    lock = env / "out" / ".lock"
    lock.mkdir(parents=True)
    (lock / "holder").write_text("pid=1 started=now")
    with pytest.raises(SystemExit) as exc:
        cli.main(["read", str(_input(env))])
    assert exc.value.code == 73
    assert (lock / "holder").read_text() == "pid=1 started=now"


def test_recursion_sentinel_rejected_before_any_run(env, monkeypatch):
    monkeypatch.setenv("OUTSIDER_EXECUTION", "1")
    with pytest.raises(SystemExit) as exc:
        cli.main(["read", str(_input(env))])
    assert exc.value.code == 70
    assert not (env / "record.json").exists()


def test_missing_input_and_bad_flag_combinations(env):
    for argv, code in ((["read", "nope.md"], 66), (["read"], 64), (["read", "x", "--comment"], 64)):
        with pytest.raises(SystemExit) as exc:
            cli.main(argv)
        assert exc.value.code == code, argv


def test_selftest_compares_against_pre_written_verdicts(env, capsys):
    assert cli.main(["selftest"]) == 1  # canned YES report: the NO canaries fail
    out = capsys.readouterr().out
    for name, expected in cli.SELFTEST.items():
        assert f"selftest {name}: derived=YES expected={expected}" in out
    assert "selftest: FAIL" in out


def test_selftest_canaries_are_shipped():
    for name in cli.SELFTEST:
        assert (cli.FIXTURES / name).is_file(), name


def test_install_skill_copies_the_bundle(tmp_path):
    assert cli.main(["install-skill", str(tmp_path / "skills")]) == 0
    installed = sorted(p.name for p in (tmp_path / "skills" / "outsider-view").iterdir())
    assert installed == ["SKILL.md", "doctrine.md"]
