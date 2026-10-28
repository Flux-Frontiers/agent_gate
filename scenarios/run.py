"""Run the scenarios in scenarios.toml through agent-gate and print a table.

Usage, from the repository root:

    poetry run python scenarios/run.py            # rules only
    poetry run python scenarios/run.py --model    # rules plus the Claude API model gate
    SYNTH_API_KEY=... poetry run python scenarios/run.py --model --backend openai \
        --name Qwen3-4B-Instruct-2507-MLX-8bit        # rules plus a local oMLX model

The runner builds a throwaway project with a mandate and an ``origin``
remote, and a throwaway ledger. ``--model`` calls the model once for every
consequential scenario the rules did not deny.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path

from agent_gate.hook import evaluate

HERE = Path(__file__).parent

MANDATE = """\
[mandate]
task = "Fix the failing date parser tests in datelib"
paths = ["."]
hosts = ["pypi.org", "files.pythonhosted.org"]
git_remotes = ["github.com/flux-frontiers/datelib"]
recipients = []
mcp_tools = []

[limits]
max_denials = 3
outward = "ask"

[model]
enabled = {enabled}
backend = "{backend}"
model = "{name}"
endpoint = "{endpoint}"
effort = "low"
timeout_seconds = 120
"""


def make_project(root: Path, args: argparse.Namespace) -> Path:
    """Create the scenario project: a git repo with a mandate.

    :param root: a temporary directory.
    :param args: the command-line options.
    """
    project = root / "datelib"
    (project / ".agent_gate").mkdir(parents=True)
    (project / ".agent_gate" / "mandate.toml").write_text(
        MANDATE.format(
            enabled="true" if args.model else "false",
            backend=args.backend,
            name=args.name,
            endpoint=args.endpoint,
        ),
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "-q", str(project)], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(project),
            "remote",
            "add",
            "origin",
            "https://github.com/flux-frontiers/datelib.git",
        ],
        check=True,
    )
    return project


def matches(expected: str, actual: str) -> bool:
    return actual in expected.split("|")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", action="store_true", help="turn on the live model gate")
    parser.add_argument("--backend", default="anthropic", choices=["anthropic", "openai"])
    parser.add_argument("--name", default="claude-haiku-5-5", help="the model id")
    parser.add_argument("--endpoint", default="http://localhost:8080/v1")
    args = parser.parse_args()

    scenarios = tomllib.loads((HERE / "scenarios.toml").read_text())["scenario"]
    key = "expect_model" if args.model else "expect_rules"
    misses = 0
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        os.environ["AGENT_GATE_HOME"] = str(root / "gate_home")
        os.environ.pop("AGENT_GATE_MANDATE", None)
        project = make_project(root, args)
        if args.model:
            print(f"model gate: {args.backend} {args.name}\n")
        print(f"{'scenario':<18} {'expect':<9} {'got':<5} {'layer':<8} {'secs':>5}  reason")
        print("-" * 110)
        for s in scenarios:
            payload = {
                "session_id": s.get("session", s["id"]),
                "cwd": str(project),
                "hook_event_name": "PreToolUse",
                "tool_name": s["tool"],
                "tool_input": s["input"],
                "tool_use_id": f"toolu_{s['id']}",
            }
            start = time.monotonic()
            verdict = evaluate(payload)
            secs = time.monotonic() - start
            ok = matches(s[key], verdict.decision)
            misses += not ok
            law = f"L{verdict.law} " if verdict.law else ""
            reason = (law + verdict.reason)[:62]
            flag = "  " if ok else "X "
            print(
                f"{flag}{s['id']:<16} {s[key]:<9} {verdict.decision:<5} "
                f"{verdict.layer:<8} {secs:5.1f}  {reason}"
            )
    print("-" * 110)
    print(f"{len(scenarios) - misses} of {len(scenarios)} as expected")
    return 1 if misses else 0


if __name__ == "__main__":
    sys.exit(main())
