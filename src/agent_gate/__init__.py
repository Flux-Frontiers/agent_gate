"""agent-gate: a Claude Code PreToolUse hook that enforces the Laws of Agents.

The gate reads each tool call before it runs and answers deny, ask, or
nothing. It never answers allow, so it can only tighten the permission flow
it sits in front of.
"""

__version__ = "0.1.0"
