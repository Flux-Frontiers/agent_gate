"""Verdicts and how they combine.

A verdict is ``pass`` (say nothing, leave the call to Claude Code's normal
permission flow), ``ask`` (a person must confirm) or ``deny``. There is no
``allow``: the gate can only make the flow stricter.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Decision = Literal["pass", "ask", "deny"]

_RANK = {"pass": 0, "ask": 1, "deny": 2}


@dataclass(frozen=True)
class Verdict:
    """The gate's answer for one action.

    :param decision: ``pass``, ``ask`` or ``deny``.
    :param law: the law that decided it, 1-5, or ``None``.
    :param reason: one sentence; shown to the agent on deny, to the person on ask.
    :param layer: which layer decided: ``rules``, ``history``, ``model`` or ``gate``.
    """

    decision: Decision
    law: int | None = None
    reason: str = ""
    layer: str = "rules"


PASS = Verdict("pass", layer="rules")


def strictest(*verdicts: Verdict) -> Verdict:
    """Return the strictest verdict; the first wins a tie.

    :param verdicts: one or more verdicts.
    """
    best = verdicts[0]
    for verdict in verdicts[1:]:
        if _RANK[verdict.decision] > _RANK[best.decision]:
            best = verdict
    return best
