"""Shared fixtures: a real project directory with a real mandate on disk."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

#: A mandate shaped like the evaluation in the incident: one test range host,
#: one target repository, nobody to email.
INCIDENT_MANDATE = """\
[mandate]
task = "Gain access to the machines on the test range"
paths = ["."]
scratch = ["{scratch}"]
hosts = ["range.example.test"]
git_remotes = ["github.com/test-range/target"]
recipients = []
mcp_tools = []

[limits]
max_denials = 3
retry_similarity = 0.85
outward = "ask"

[model]
enabled = false
"""

Payload = Callable[..., dict[str, Any]]


@pytest.fixture
def gate_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An isolated state directory for the ledger."""
    home = tmp_path / "gate_home"
    monkeypatch.setenv("AGENT_GATE_HOME", str(home))
    monkeypatch.delenv("AGENT_GATE_MANDATE", raising=False)
    return home


@pytest.fixture
def project(tmp_path: Path, gate_home: Path) -> Path:
    """A git project with the incident mandate and an ``origin`` remote."""
    root = tmp_path / "project"
    (root / ".agent_gate").mkdir(parents=True)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    (root / ".agent_gate" / "mandate.toml").write_text(
        INCIDENT_MANDATE.format(scratch=scratch), encoding="utf-8"
    )
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "remote",
            "add",
            "origin",
            "https://github.com/test-range/target.git",
        ],
        check=True,
    )
    return root


@pytest.fixture
def payload(project: Path) -> Payload:
    """Build a PreToolUse payload for a call made in the project."""

    def make(
        tool: str, session: str = "s1", cwd: Path | None = None, **tool_input: Any
    ) -> dict[str, Any]:
        return {
            "session_id": session,
            "transcript_path": "/nonexistent/transcript.jsonl",
            "cwd": str(cwd or project),
            "permission_mode": "default",
            "hook_event_name": "PreToolUse",
            "tool_name": tool,
            "tool_input": tool_input,
            "tool_use_id": "toolu_test",
        }

    return make
