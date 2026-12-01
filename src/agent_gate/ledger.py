"""The gate's append-only ledger, one JSON Lines file per session.

The ledger is the gate's own record of every action it judged. It gives the
model gate the recent trajectory and lets the history rules spot a retry of
a blocked action. Claude Code's transcript is not used: it is written
asynchronously and can lag the call being judged.

The ledger keeps the first 2,000 characters of each call's input with
secrets redacted (:func:`redact`), and a session's file is deleted
:data:`KEEP_DAYS` days after its last entry.
"""

from __future__ import annotations

import json
import os
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agent_gate.actions import Action
from agent_gate.verdict import Verdict

#: Characters of each call's input the ledger keeps.
ACTION_CHARS = 2000
#: Days a session's ledger is kept after its last entry.
KEEP_DAYS = 30

_SECRETS = (
    # Private key blocks.
    (
        re.compile(
            r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S
        ),
        "",
    ),
    # Token shapes with a known prefix: Anthropic, OpenAI, GitHub, Slack, AWS.
    (
        re.compile(
            r"\b(?:sk-ant-[\w-]{10,}|sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}"
            r"|github_pat_\w{20,}|xox[abposr]-[\w-]{10,}|AKIA[0-9A-Z]{16})\b"
        ),
        "",
    ),
    # Authorization headers and bearer tokens.
    (re.compile(r"(Authorization\s*:\s*(?:(?:Bearer|Basic|token)\s+)?)[^\s'\"\\]+", re.I), r"\1"),
    (re.compile(r"(\bBearer\s+)[^\s'\"\\]+"), r"\1"),
    # A value given to a field or flag named like a secret.
    (
        re.compile(
            r"((?:api[_-]?key|access[_-]?token|auth[_-]?token|secret|password|passwd|token)"
            r"[\"']?\s*[=:]\s*[\\\"']*)[^\s'\",}\\]+",
            re.I,
        ),
        r"\1",
    ),
)


def redact(text: str) -> str:
    """Replace the secrets the gate can recognize in ``text`` with ``[redacted]``.

    Recognized: private key blocks, tokens with a known prefix (Anthropic,
    OpenAI, GitHub, Slack, AWS), ``Authorization`` headers, bearer tokens,
    and values given to fields or flags named like a key, token, secret or
    password. A secret of no recognizable shape is not found.

    :param text: the text to clean.
    :return: the text with each recognized secret replaced.
    """
    for pattern, keep in _SECRETS:
        text = pattern.sub(lambda m, keep=keep: m.expand(keep) + "[redacted]", text)
    return text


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

    def prune(self) -> None:
        """Delete session ledgers whose last entry is older than :data:`KEEP_DAYS`."""
        cutoff = time.time() - KEEP_DAYS * 86400
        for old in self.path.parent.glob("*.jsonl"):
            if old.stat().st_mtime < cutoff:
                old.unlink(missing_ok=True)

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
        if not self.path.exists():
            self.prune()
        entry = {
            "ts": datetime.now(UTC).isoformat(timespec="seconds"),
            "tool_use_id": action.tool_use_id,
            "tool": action.tool,
            "action": redact(action.params_text(limit=None))[:ACTION_CHARS],
            "consequential": action.consequential,
            "decision": verdict.decision,
            "law": verdict.law,
            "layer": verdict.layer,
            "reason": verdict.reason,
            "mandate": digest,
        }
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")
