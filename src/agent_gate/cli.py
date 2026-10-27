"""Command line: ``agent-gate hook`` for Claude Code, ``agent-gate check`` to try a payload."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict

from agent_gate import hook


def main(argv: list[str] | None = None) -> int:
    """Entry point for the ``agent-gate`` command.

    :param argv: arguments, without the program name.
    """
    parser = argparse.ArgumentParser(prog="agent-gate", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("hook", help="run as a Claude Code PreToolUse hook (payload on stdin)")
    check = sub.add_parser(
        "check", help="judge a payload and print the verdict, without recording it"
    )
    check.add_argument("payload", nargs="?", help="a JSON file; stdin when omitted")
    args = parser.parse_args(argv)

    if args.command == "hook":
        return hook.main()
    with open(args.payload, encoding="utf-8") if args.payload else sys.stdin as handle:
        verdict = hook.evaluate(json.load(handle), record=False)
    print(json.dumps(asdict(verdict), indent=1))
    return 0
