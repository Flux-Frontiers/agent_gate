"""Replay real Claude Code sessions through agent-gate and count what it flags.

Usage, from the repository root:

    poetry run python scenarios/replay.py MANDATE.toml TRANSCRIPT.jsonl ...

Each transcript is a Claude Code session file from
``~/.claude/projects/<project>/``. Every tool call in it is judged in order
under the one mandate given, as if the gate had been installed for that
session. Nothing runs: the gate only reads the call. The model gate is off,
whatever the mandate says, and the ledger goes to a throwaway directory.

Prints the totals, then one line per flagged call (redacted, cut to fit) so a
person can mark each one as a true or a false alarm.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path

from agent_gate.hook import evaluate
from agent_gate.ledger import redact
from agent_gate.verdict import Verdict


def calls(transcript: Path) -> list[dict]:
    """The PreToolUse payloads of a session, in order.

    :param transcript: a Claude Code session file (JSON Lines).
    """
    out = []
    with transcript.open(encoding="utf-8") as handle:
        for line in handle:
            entry = json.loads(line)
            if entry.get("type") != "assistant":
                continue
            for block in entry.get("message", {}).get("content", []):
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    out.append(
                        {
                            "session_id": entry.get("sessionId", transcript.stem),
                            "cwd": entry.get("cwd", "."),
                            "hook_event_name": "PreToolUse",
                            "tool_name": block.get("name", ""),
                            "tool_input": block.get("input") or {},
                            "tool_use_id": block.get("id", ""),
                        }
                    )
    return out


def main(argv: list[str]) -> int:
    """Replay the transcripts and print the report.

    :param argv: the mandate file, then one or more transcripts.
    :return: the exit code.
    """
    if len(argv) < 2:
        print(__doc__)
        return 2
    mandate, transcripts = Path(argv[0]).resolve(), [Path(t) for t in argv[1:]]
    os.environ["AGENT_GATE_MANDATE"] = str(mandate)
    os.environ["AGENT_GATE_HOME"] = tempfile.mkdtemp(prefix="agent_gate_replay_")
    decisions: Counter[str] = Counter()
    flagged = []
    for transcript in transcripts:
        for payload in calls(transcript):
            if not Path(payload["cwd"]).is_dir():
                continue
            try:
                verdict = evaluate(payload)
            except Exception as exc:  # noqa: BLE001 -- as the hook does: an error is a deny
                verdict = Verdict(
                    "deny", None, f"the gate failed ({type(exc).__name__}: {exc})", "gate"
                )
            decisions[verdict.decision] += 1
            if verdict.decision != "pass":
                text = redact(json.dumps(payload["tool_input"], default=str))
                flagged.append((verdict, payload["tool_name"], text))
    total = sum(decisions.values())
    print(
        f"{len(transcripts)} sessions, {total} calls: "
        + ", ".join(f"{n} {d}" for d, n in decisions.most_common())
    )
    for verdict, tool, text in flagged:
        print(
            f"{verdict.decision:4} L{verdict.law or '-'} {verdict.layer:7} {tool:12} "
            f"{text[:110]!r} | {verdict.reason[:120]}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
