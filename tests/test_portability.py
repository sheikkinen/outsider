"""Acceptance criterion 1 (AC-1, the first portability requirement for this package):
shipped files name no host repository.

`cli.PACKAGE` is the installed `outsider` package directory (outsider/ in the repo); `cli` is
outsider/cli.py. "The old skill" is the agent skill's copy inside the source repository's `.github`.
Audience: maintainers running `pytest`; the test reads the files in the package as installed from this
repository and needs no setup.

The forbidden names are those of the repositories this package was extracted
from: the csap repository (customer-service-agent-platform, GitHub org
terveystalo), the yamlgraph repository (owner sheikkinen, feature requests
under yamlgraph/feature-requests), the `.github` directory where the old skill
lived, and REPO_ROOT, the old shell wrapper's repository-root variable.
"""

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
