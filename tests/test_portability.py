"""AC-1: the package carries no host-repository coupling."""

from __future__ import annotations

import re

from outsider import cli

FORBIDDEN = re.compile(r"\.github|REPO_ROOT|customer-service|yamlgraph/feature|terveystalo|sheikkinen")


def test_shipped_files_name_no_host_repository():
    offenders = [
        str(p.relative_to(cli.PACKAGE.parent))
        for p in cli.PACKAGE.rglob("*")
        if p.is_file() and p.suffix in {".py", ".yaml", ".md"} and "__pycache__" not in p.parts
        and "fixtures" not in p.parts  # canary inputs are data, not coupling
        and FORBIDDEN.search(p.read_text(encoding="utf-8"))
    ]
    assert offenders == []
