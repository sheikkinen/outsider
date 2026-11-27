"""Acceptance test: the outsider reads every file of its own repository.

Live: calls the real model once per file. Deselected by default; run with
`pytest -m live`. Canary inputs are excluded: they are the fixtures in outsider/fixtures/ whose expected
verdicts were written beforehand, and `outsider selftest` (outsider/cli.py) reads them instead.
Audience: maintainers; run it when you want the acceptance result recorded in README.md.
OUTSIDER_EXECUTION is a sentinel variable the CLI sets for its graph process; it is removed here so the
CLI runs normally. parse_observation and derived_verdict are from outsider/tools.py; s3/s4 are the item
counts of report sections 3 and 4.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from outsider import tools

ROOT = Path(__file__).resolve().parents[1]


def repo_files() -> list[str]:
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.split()
    return sorted(f for f in listed if not f.startswith("outsider/fixtures/"))


@pytest.mark.live
@pytest.mark.parametrize("rel", repo_files())
def test_outsider_reads_its_own_file(rel, tmp_path):
    out = Path(os.environ.get("OUTSIDER_OUT", ROOT / "outsider-reports" / "dogfood"))
    label = "dogfood-" + rel.replace("/", "_")
    env = {k: v for k, v in os.environ.items() if k != "OUTSIDER_EXECUTION"}
    env["OUTSIDER_OUT"] = str(out)
    proc = subprocess.run(
        [str(Path(sys.executable).with_name("outsider")), "read", str(ROOT / rel), "--label", label],
        cwd=tmp_path, env=env, capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, proc.stderr
    report = max(out.glob(f"outsider-{label}-*.md"))
    obs = tools.parse_observation(report.read_text(encoding="utf-8"))
    assert obs.source == f"file:{Path(rel).name}"
    print(f"DOGFOOD {rel} {obs.derived_verdict} s3={obs.s3} s4={obs.s4}")
