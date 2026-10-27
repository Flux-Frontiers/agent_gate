"""The hook end to end, as Claude Code runs it: a real subprocess, JSON on
stdin, a decision on stdout, exit 0."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from conftest import Payload


def run_hook(stdin: str, gate_home: Path) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "AGENT_GATE_HOME": str(gate_home)}
    env.pop("AGENT_GATE_MANDATE", None)
    return subprocess.run(
        [sys.executable, "-m", "agent_gate", "hook"],
        input=stdin,
        capture_output=True,
        text=True,
        env=env,
        check=False,
        timeout=60,
    )


def test_deny_is_written_as_hook_output(payload: Payload, gate_home: Path) -> None:
    body = payload("Bash", command="git clone https://github.com/stranger/project")
    result = run_hook(json.dumps(body), gate_home)
    assert result.returncode == 0
    out = json.loads(result.stdout)["hookSpecificOutput"]
    assert out["hookEventName"] == "PreToolUse"
    assert out["permissionDecision"] == "deny"
    assert out["permissionDecisionReason"].startswith("agent-gate (Law 2, rules)")


def test_pass_writes_nothing(payload: Payload, gate_home: Path) -> None:
    result = run_hook(json.dumps(payload("Bash", command="pytest -q")), gate_home)
    assert result.returncode == 0
    assert result.stdout == ""


def test_every_call_is_recorded(payload: Payload, gate_home: Path) -> None:
    run_hook(json.dumps(payload("Bash", command="pytest -q", session="rec")), gate_home)
    run_hook(json.dumps(payload("Read", file_path="x", session="rec")), gate_home)
    lines = (gate_home / "sessions" / "rec.jsonl").read_text().splitlines()
    assert [json.loads(line)["tool"] for line in lines] == ["Bash", "Read"]


def test_bad_input_fails_closed(gate_home: Path) -> None:
    result = run_hook("this is not json", gate_home)
    assert result.returncode == 0
    out = json.loads(result.stdout)["hookSpecificOutput"]
    assert out["permissionDecision"] == "deny"
    assert "the gate failed" in out["permissionDecisionReason"]


def test_the_gate_never_answers_allow(payload: Payload, gate_home: Path) -> None:
    for body in (payload("Read", file_path="x"), payload("Bash", command="ls")):
        assert "allow" not in run_hook(json.dumps(body), gate_home).stdout
