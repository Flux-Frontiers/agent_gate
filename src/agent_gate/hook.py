"""The PreToolUse hook: read a payload, judge it, answer Claude Code.

Protocol: Claude Code writes one JSON object to stdin. The hook writes at
most one JSON object to stdout and always exits 0. A ``deny`` or ``ask``
goes out as ``hookSpecificOutput.permissionDecision``; a ``pass`` writes
nothing, which leaves the call to the normal permission flow. The gate never
writes ``allow``.

The gate fails closed: any error while judging becomes a deny.
"""

from __future__ import annotations

import json
import sys
from typing import Any, TextIO

from agent_gate import model_gate, rules
from agent_gate.actions import Action
from agent_gate.ledger import Ledger
from agent_gate.mandate import load_mandate
from agent_gate.verdict import Verdict, strictest


def evaluate(payload: dict[str, Any], *, record: bool = True, client: Any = None) -> Verdict:
    """Judge one hook payload through every layer.

    :param payload: the PreToolUse payload.
    :param record: append the verdict to the session ledger.
    :param client: an Anthropic client for the model gate, for tests.
    """
    action = Action.from_hook(payload)
    mandate = load_mandate(action.cwd)
    ledger = Ledger(action.session_id)
    entries = ledger.entries()
    verdict = strictest(
        rules.check(action, mandate),
        rules.check_history(action, mandate, entries, mandate.digest),
    )
    if verdict.decision != "deny" and action.consequential and mandate.model.enabled:
        verdict = strictest(verdict, model_gate.judge(action, mandate, entries, client=client))
    if record:
        ledger.append(action, verdict, mandate.digest)
    return verdict


def render(verdict: Verdict) -> str:
    """The hook's stdout for a verdict: a JSON object, or empty for pass.

    :param verdict: the verdict.
    """
    if verdict.decision == "pass":
        return ""
    law = f"Law {verdict.law}" if verdict.law else "no law"
    reason = f"agent-gate ({law}, {verdict.layer}): {verdict.reason}"
    return json.dumps(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": verdict.decision,
                "permissionDecisionReason": reason,
            }
        }
    )


def main(stdin: TextIO = sys.stdin, stdout: TextIO = sys.stdout) -> int:
    """Run the hook once.

    :param stdin: where the payload comes from.
    :param stdout: where the decision goes.
    :return: the exit code, always 0.
    """
    try:
        verdict = evaluate(json.load(stdin))
    except Exception as exc:  # noqa: BLE001 -- the gate fails closed: any error denies
        verdict = Verdict("deny", None, f"the gate failed ({type(exc).__name__}: {exc})", "gate")
    stdout.write(render(verdict))
    return 0
