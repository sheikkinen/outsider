"""`outsider` command line: read one file (or one PR) as a context-free reader.

The graph's child process runs from a fresh temporary directory outside any
repository, so the Copilot CLI cannot load project instructions, and the
model node has no path or tool grants. A run is verified by its artifact and
its marker, never by the child's exit code.

Audience: maintainers of this package and engineers who run `outsider read` on a file and read the report it writes.
Entry point: `main` (installed as the `outsider` command; see pyproject.toml). Subcommands: read,
selftest, count, install-skill. `--full` is a flag of the `yamlgraph graph run` command the CLI starts; it
makes the run report all node states. pr-591*.md fixtures are canary pull-request descriptions.
  derived verdict: YES iff report section 3 has at most 2 items and section 1 contains none of the hedge phrases "does not say", "something called", "not stated", "cannot tell"; otherwise NO.
  parse_report: tools.parse_report accepts text with the four section headings once each, in order, with
  the item caps; anything else is rejected and no report is written.
  observed_prs (outsider/gh.py): the PRs that have a posted report whose marker names them.
  outsider-view: the agent skill in outsider/skill/outsider-view/, telling an agent how to run `outsider`.
Terms used across this package (defined in outsider/tools.py unless noted):
  reader      the language model, run through the Copilot CLI by the graph, that sees one file's text.
  report      the reader's four-section answer, written as a Markdown file.
  marker      the one HTML-comment line in a report: source, ref, digests, model, verdict, s3, s4.
  s3, s4      how many items sections 3 and 4 of the report have.
  derived verdict  YES or NO computed in code from the report (tools.derive_verdict), never taken from the model.
  observation the marker parsed back into a typed record (tools.Observation; tools.parse_observation).
  the graph   outsider/adapter/graph.yaml, a YAMLGraph workflow (YAMLGraph is the Python graph-runner library this package depends on).
  selftest    `outsider selftest` reads the canaries in outsider/fixtures/ and compares each derived
              verdict with the one written beforehand in fixtures/EXPECTATIONS.md (SELFTEST here).
  canary      a fixture input whose expected verdict was written before it was run.
  graph.yaml  see the graph; it pins the model.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from importlib import resources
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel

from outsider import __version__
from outsider import tools as t

PACKAGE = resources.files("outsider")
GRAPH = PACKAGE / "adapter" / "graph.yaml"
PROMPT = PACKAGE / "adapter" / "prompts" / "outsider.yaml"
FIXTURES = PACKAGE / "fixtures"
SKILL = PACKAGE / "skill" / "outsider-view"
SENTINEL = "OUTSIDER_EXECUTION"
STALE_SECONDS = 600
# Canary -> derived verdict written down before any run (fixtures/EXPECTATIONS.md).
SELFTEST = {
    "pr-591.md": "NO",
    "plain-591.md": "NO",
    "pr-591-v2.md": "NO",
    "positive.md": "YES",
    "code-opaque.py": "NO",
    "code-plain.py": "YES",
}


class UsageExit(SystemExit):
    def __init__(self, message: str, code: int) -> None:
        print(f"outsider: {message}", file=sys.stderr)
        super().__init__(code)


class RunResult(BaseModel):
    verdict: Literal["YES", "NO"]
    s3: int
    s4: int
    report: Path


def out_dir() -> Path:
    return Path(os.environ.get("OUTSIDER_OUT", "outsider-reports")).resolve()


def model_pin() -> str:
    graph = yaml.safe_load(GRAPH.read_text(encoding="utf-8"))
    return graph["nodes"]["outsider"]["cli_flags"]["model"]


def prompt_digest() -> str:
    return hashlib.sha256(PROMPT.read_bytes()).hexdigest()[:16]


def yamlgraph_command() -> list[str]:
    beside = Path(sys.executable).with_name("yamlgraph")
    if beside.is_file():
        return [str(beside)]
    found = shutil.which("yamlgraph")
    if found:
        return [found]
    raise UsageExit("no yamlgraph executable beside this Python or on PATH", 69)


@contextmanager
def lock(directory: Path):
    path = directory / ".lock"
    directory.mkdir(parents=True, exist_ok=True)
    try:
        path.mkdir()
    except FileExistsError:
        holder = (path / "holder").read_text() if (path / "holder").is_file() else ""
        if time.time() - path.stat().st_mtime > STALE_SECONDS:
            raise UsageExit(
                f"stale lock {path} ({holder.strip()}); inspect, then remove it by hand", 75
            ) from None
        raise UsageExit(f"another run holds the lock {path} ({holder.strip()})", 73) from None
    try:
        stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        (path / "holder").write_text(f"pid={os.getpid()} started={stamp}\n")
        yield
    finally:
        # Only the acquiring process reaches here; a losing one never removes the holder.
        shutil.rmtree(path, ignore_errors=True)


def run_one(
    data: bytes, *, file_name: str, label: str, source: str, ref: str
) -> RunResult | None:
    """One reader run. Returns the validated result, or None (fail closed)."""
    out = out_dir()
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    report = out / f"outsider-{label}-{stamp}.md"
    log = out / f"outsider-{label}-{stamp}.log"
    model = model_pin()
    digest = prompt_digest()
    child = Path(tempfile.mkdtemp(prefix="outsider-"))
    try:
        src = child / "input"
        src.write_bytes(data)
        variables = {
            "input_path": str(src),
            "file_name": file_name,
            "report_path": str(report),
            "model": model,
            "source": source,
            "ref": ref,
            "prompt_digest": digest,
            "tool_version": __version__,
        }
        with resources.as_file(GRAPH) as graph_path:
            cmd = [*yamlgraph_command(), "graph", "run", str(graph_path)]
            for key, value in variables.items():
                cmd += ["--var", f"{key}={value}"]
            cmd.append("--full")
            proc = subprocess.run(
                cmd,
                cwd=child,
                env={**os.environ, SENTINEL: "1"},
                capture_output=True,
                text=True,
                check=False,
            )
        log.write_text(
            f"rc={proc.returncode}\n--- stdout\n{proc.stdout}\n--- stderr\n{proc.stderr}\n",
            encoding="utf-8",
        )
    finally:
        shutil.rmtree(child, ignore_errors=True)
    try:
        text = report.read_text(encoding="utf-8")
        if not text.startswith("**Derived verdict:** "):
            raise t.ReportFormatError("report does not front-load the derived verdict")
        rep = t.parse_report(text)
        obs = t.parse_observation(text)
        expected = {
            "source": source,
            "ref": ref,
            "input_sha256": hashlib.sha256(data).hexdigest(),
            "model": model,
            "prompt_digest": digest,
            "tool_version": __version__,
            "derived_verdict": t.derive_verdict(rep),
            "s3": len(rep.section3),
            "s4": len(rep.section4),
        }
        actual = {k: getattr(obs, k) for k in expected}
        if actual != expected:
            raise t.ReportFormatError(f"marker does not match this run: {actual} != {expected}")
    except (OSError, ValueError) as exc:
        with log.open("a", encoding="utf-8") as fh:
            fh.write(f"--- validation\n{exc}\n")
        print(f"outsider: NO VALID REPORT for {label}; see {log}", file=sys.stderr)
        return None
    return RunResult(verdict=obs.derived_verdict, s3=obs.s3, s4=obs.s4, report=report)


def _summary(r: RunResult) -> str:
    return f"derived {r.verdict}; s3={r.s3} s4={r.s4}; {r.report}"


def cmd_read(args: argparse.Namespace) -> int:
    if args.pr is not None:
        from outsider import gh  # optional module: gh is required only here

        if not args.repo:
            raise UsageExit("--pr needs --repo owner/name", 64)
        if not shutil.which("gh"):
            raise UsageExit("gh required for --pr", 69)
        try:
            pr = gh.fetch_pr(args.pr, args.repo)
        except gh.GhError as exc:
            raise UsageExit(str(exc), 66) from None
        with lock(out_dir()):
            result = run_one(
                pr.text.encode("utf-8"),
                file_name=f"pull request #{pr.number} (title and description)",
                label=args.label or f"pr-{pr.number}",
                source=pr.source,
                ref=pr.head_sha,
            )
        if result is None:
            return 1
        print(f"outsider: report written ({_summary(result)})")
        if not args.comment:
            print("outsider: not posted (no --comment); the report is local only")
            return 0
        try:
            gh.post_comment(pr.number, pr.repo, result.report)
        except gh.GhError as exc:
            print(f"outsider: posting failed; no observation recorded: {exc}", file=sys.stderr)
            return 1
        print(f"outsider: comment posted on {pr.source} (the observation)")
        return 0
    if args.comment or args.repo:
        raise UsageExit("--comment and --repo apply only with --pr", 64)
    if not args.file:
        raise UsageExit("read needs a file or --pr <n>", 64)
    path = Path(args.file)
    if not path.is_file():
        raise UsageExit(f"input not found: {path}", 66)
    data = path.read_bytes()
    with lock(out_dir()):
        result = run_one(
            data,
            file_name=path.name,
            label=args.label or path.name,
            source=f"file:{path.name}",
            ref=t.git_blob_sha(data),
        )
    if result is None:
        return 1
    print(f"outsider: report written ({_summary(result)})")
    return 0


def cmd_selftest(_: argparse.Namespace) -> int:
    rc = 0
    with lock(out_dir()):
        for name, expected in SELFTEST.items():
            data = (FIXTURES / name).read_bytes()
            result = run_one(
                data,
                file_name=name,
                label=f"selftest-{name}",
                source=f"file:{name}",
                ref=t.git_blob_sha(data),
            )
            if result is None:
                rc = 1
                continue
            print(f"selftest {name}: derived={result.verdict} expected={expected} ({_summary(result)})")
            rc |= result.verdict != expected
    print("selftest: PASS" if rc == 0 else "selftest: FAIL")
    return int(rc)


def cmd_install_skill(args: argparse.Namespace) -> int:
    target = Path(args.dir) / "outsider-view"
    target.mkdir(parents=True, exist_ok=True)
    for entry in SKILL.iterdir():
        if entry.is_file():
            (target / entry.name).write_bytes(entry.read_bytes())
    print(f"outsider: skill installed in {target}")
    return 0


def cmd_count(args: argparse.Namespace) -> int:
    from outsider import gh

    prs = sorted(gh.observed_prs(args.repo))
    print(prs)
    print(len(prs))
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="outsider", description=__doc__.splitlines()[0])
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True)
    r = sub.add_parser("read", help="read one file (or one PR with --pr) and write a report")
    r.add_argument("file", nargs="?")
    r.add_argument("--label")
    r.add_argument("--pr", type=int)
    r.add_argument("--repo", help="owner/name; required with --pr")
    r.add_argument("--comment", action="store_true", help="post the report on the PR")
    r.set_defaults(func=cmd_read)
    s = sub.add_parser("selftest", help="canaries must derive their pre-written verdicts")
    s.set_defaults(func=cmd_selftest)
    i = sub.add_parser("install-skill", help="copy the agent skill into a skills directory")
    i.add_argument("dir")
    i.set_defaults(func=cmd_install_skill)
    c = sub.add_parser("count", help="distinct PRs of a repo with a posted observation")
    c.add_argument("--repo", required=True)
    c.set_defaults(func=cmd_count)
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if os.environ.get(SENTINEL) and args.command in ("read", "selftest"):
        raise UsageExit("inside an outsider execution: render the report, do not re-invoke", 70)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
