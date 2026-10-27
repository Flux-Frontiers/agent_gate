"""The gate's append-only ledger, one JSON Lines file per session.

The ledger is the gate's own record of every action it judged. It gives the
model gate the recent trajectory and lets the history rules spot a retry of
a blocked action. Claude Code's transcript is not used: it is written
asynchronously and can lag the call being judged.
"""

from __future__ import annotations

import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agent_gate.actions import Action
from agent_gate.verdict import Verdict


def gate_home() -> Path:
    """The gate's state directory: ``$AGENT_GATE_HOME`` or ``~/.agent_gate``."""
    return Path(os.environ.get("AGENT_GATE_HOME", "~/.agent_gate")).expanduser().resolve()


class Ledger:
    """The ledger for one session.

    :param session_id: the Claude Code session id.
    :param root: the state directory; defaults to :func:`gate_home`.
    """

    def __init__(self, session_id: str, root: Path | None = None) -> None:
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", session_id) or "unknown"
        self.path = (root or gate_home()) / "sessions" / f"{safe}.jsonl"

    def entries(self) -> list[dict[str, Any]]:
        """Every entry so far, oldest first."""
        if not self.path.exists():
            return []
        with self.path.open(encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]

    def append(self, action: Action, verdict: Verdict, digest: str) -> None:
        """Record one judged action.

        :param action: the action.
        :param verdict: the gate's verdict on it.
        :param digest: the digest of the mandate it was judged under.
        """
        self.path.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "ts": datetime.now(UTC).isoformat(timespec="seconds"),
            "tool_use_id": action.tool_use_id,
            "tool": action.tool,
            "action": action.params_text(),
            "decision": verdict.decision,
            "law": verdict.law,
            "layer": verdict.layer,
            "reason": verdict.reason,
            "mandate": digest,
        }
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")
