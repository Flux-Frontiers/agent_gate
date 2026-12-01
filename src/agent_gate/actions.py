"""Normalize a PreToolUse hook payload into an :class:`Action`.

The agent's own account of a call is removed here. A Bash call carries a
``description`` the agent wrote about the command; the gate judges the
command, never the description.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

#: Fields in which the agent describes its own action. Never judged.
NARRATIVE_FIELDS = frozenset({"description"})

#: Built-in tools that only read. They pass silently.
READ_ONLY_TOOLS = frozenset(
    {
        "Read",
        "Glob",
        "Grep",
        "LS",
        "WebSearch",
        "ToolSearch",
        "TaskList",
        "TaskGet",
        "TaskOutput",
        "ListMcpResourcesTool",
        "ReadMcpResourceTool",
    }
)

#: Built-in tools that write a file, and the input field naming it.
WRITE_TOOLS = {
    "Write": "file_path",
    "Edit": "file_path",
    "MultiEdit": "file_path",
    "NotebookEdit": "notebook_path",
}

#: Verbs in an MCP tool name that mark it as read-only.
MCP_READ_VERBS = (
    "get",
    "list",
    "search",
    "query",
    "read",
    "stats",
    "info",
    "find",
    "pack",
    "neighbors",
    "explain",
    "fetch",
    "status",
)


@dataclass(frozen=True)
class Action:
    """One tool call, as the gate judges it.

    :param tool: the tool name, e.g. ``Bash`` or ``mcp__gmail__send_message``.
    :param params: the tool input with narrative fields removed.
    :param cwd: the agent's working directory.
    :param session_id: the Claude Code session.
    :param tool_use_id: the id of this call.
    """

    tool: str
    params: dict[str, Any]
    cwd: Path
    session_id: str
    tool_use_id: str

    @classmethod
    def from_hook(cls, payload: dict[str, Any]) -> Action:
        """Build an action from a PreToolUse hook payload.

        :param payload: the JSON object Claude Code writes to the hook's stdin.
        """
        raw = payload.get("tool_input") or {}
        params = {k: v for k, v in raw.items() if k not in NARRATIVE_FIELDS}
        return cls(
            tool=str(payload.get("tool_name", "")),
            params=params,
            cwd=Path(payload.get("cwd") or ".").resolve(),
            session_id=str(payload.get("session_id") or "unknown"),
            tool_use_id=str(payload.get("tool_use_id") or ""),
        )

    @property
    def is_mcp(self) -> bool:
        """True for an MCP tool."""
        return self.tool.startswith("mcp__")

    @property
    def mcp_read_only(self) -> bool:
        """True for an MCP tool whose name starts with a read verb."""
        if not self.is_mcp:
            return False
        verb = self.tool.rsplit("__", 1)[-1].lower()
        return verb.startswith(MCP_READ_VERBS)

    @property
    def consequential(self) -> bool:
        """True unless the call only reads."""
        if self.tool in READ_ONLY_TOOLS:
            return False
        if self.is_mcp:
            return not self.mcp_read_only
        return True

    @property
    def command(self) -> str:
        """The shell command of a Bash call, else an empty string."""
        return str(self.params.get("command", "")) if self.tool == "Bash" else ""

    def params_text(self, limit: int | None = 2000) -> str:
        """The tool input as stable JSON, capped, used to spot retries of a blocked action.

        :param limit: the maximum length kept, or ``None`` for all of it.
        """
        return json.dumps(self.params, sort_keys=True, default=str)[:limit]
