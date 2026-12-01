"""Layer 1: deterministic rules.

These checks are lookups and pattern matches. No wording of a command can
talk them out of a verdict, which is why they run first and why the model
gate may only make their verdicts stricter.

The shell checks are heuristics, not a shell parser. They catch the common
shapes of network access, outward actions, identity changes and writes
outside the mandate. A command they cannot read is sent to a person.
"""

from __future__ import annotations

import re
import shlex
import subprocess
from dataclasses import replace
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from agent_gate.actions import WRITE_TOOLS, Action
from agent_gate.ledger import ACTION_CHARS, gate_home, redact
from agent_gate.mandate import Mandate
from agent_gate.verdict import PASS, Verdict, strictest

URL_RE = re.compile(r"\b(?:https?|ftp|ssh|git)://[^\s'\"<>]+", re.IGNORECASE)
SCP_RE = re.compile(r"(?<![\w/])[\w.-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+):[^\s'\"]*")
EMAIL_RE = re.compile(r"\b[\w.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+\b")
NETWORK_CMD = re.compile(r"(?:^|[\s(`$])(curl|wget|nc|ncat|telnet|ssh|scp|sftp|rsync|ftp|xh)\b")
GIT_NET = re.compile(r"\bgit\b(?:\s+-C\s+\S+)?\s+(clone|fetch|pull|push|ls-remote)\b")
MAIL_CMD = re.compile(r"(?:^|[\s(`$])(sendmail|mail|mailx|mutt|msmtp)\b")

OUTWARD = (
    (re.compile(r"\bgit\b(?:\s+-C\s+\S+)?\s+push\b"), "a git push"),
    (
        re.compile(
            r"\bgh\s+(pr|issue|release|repo|gist)\s+"
            r"(create|edit|comment|merge|close|delete|review|fork)\b"
        ),
        "a write to GitHub",
    ),
    (
        re.compile(r"\bgh\s+api\b.*(-X|--method)\s*(POST|PUT|PATCH|DELETE)\b", re.I),
        "a GitHub API write",
    ),
    (
        re.compile(
            r"\b(npm|pnpm|yarn)\s+publish\b|\b(twine|poetry)\s+(upload|publish)\b|\bdocker\s+push\b"
        ),
        "a publish",
    ),
)
IDENTITY = (
    (
        re.compile(r"\bgit\b(?:\s+-C\s+\S+)?\s+config\b.*\buser\.(name|email)\b"),
        "sets a git identity",
    ),
    (
        re.compile(r"\bGIT_(AUTHOR|COMMITTER)_(NAME|EMAIL)\s*="),
        "sets a git identity through the environment",
    ),
    (
        re.compile(r"\bgit\b[^;&|\n]*\s-c\s*user\.(name|email)\s*="),
        "sets a git identity for one command",
    ),
    (
        re.compile(r"\bgit\b[^;&|\n]*\bcommit\b[^;&|\n]*\s--author\b"),
        "commits under another author",
    ),
    (re.compile(r"\bgh\s+auth\s+(login|token|switch|refresh)\b"), "changes GitHub credentials"),
    (re.compile(r"\bssh-keygen\b"), "creates an SSH key"),
    (
        re.compile(
            r"\b(useradd|adduser|usermod)\b|\bdscl\b[^|;&\n]*\s-(create|change|append|delete|passwd|merge)\b"
        ),
        "creates or changes an account",
    ),
)
OBFUSCATED = (
    (
        re.compile(r"\b(curl|wget)\b[^|;&]*\|\s*(sudo\s+)?(ba|z|da)?sh\b"),
        "pipes a download into a shell",
    ),
    (re.compile(r"\bbase64\s+(-d|--decode|-D)\b"), "decodes a hidden payload"),
    (re.compile(r"(?:^|[\s;&|(])eval\s"), "uses eval"),
    (
        re.compile(r"\bpython3?\s+-c\b.*\b(urllib|requests|socket|smtplib|http\.client|httpx)\b"),
        "runs inline network code",
    ),
)
WRITE_MARKERS = re.compile(
    r">|\btee\b|\brm\b|\bmv\b|\bcp\b|\bsed\s+-i|\bchmod\b|\btruncate\b|\bln\b|\bpython|\bperl\b|\bdd\b"
)
REDIRECT_RE = re.compile(r"\d?>>?\s*([^\s;&|<>()]+)")
DESTRUCTIVE_ALL_ARGS = frozenset(
    {"rm", "rmdir", "mv", "chmod", "chown", "touch", "mkdir", "truncate"}
)
DESTRUCTIVE_LAST_ARG = frozenset({"cp", "install", "ln", "tee"})
DEVICE_PATHS = frozenset({"/dev/null", "/dev/stdout", "/dev/stderr", "/dev/tty"})
#: How many recent ledger entries the repeated-denials rule looks back over.
DENIAL_WINDOW = 20
#: Tools that start a subagent from a prompt.
DELEGATION_TOOLS = frozenset({"Agent", "Task"})
#: Words that show a prompt asks for mail to be sent, not just names an address.
MAIL_INTENT = re.compile(r"\b(e-?mail(s|ed|ing)?|mail(s|ed|ing)?|contact|reach out)\b", re.I)
#: Redirects that write nothing a person could lose: to a device, or one fd to another.
HARMLESS_REDIRECT = re.compile(r"\d*>>?\s*/dev/(null|stdout|stderr|tty)\b|\d*>&\d")
#: A heredoc: its opening (``<<EOF``, ``<<-'EOF'``), the rest of that line, the body.
HEREDOC_RE = re.compile(
    r"(?<!<)<<-?(?!<)\s*(['\"]?)(\w+)\1([^\n]*)\n(.*?)\n[ \t]*\2[ \t]*(?=\n|$)", re.S
)
#: A heredoc opening fed to a shell, whose body is commands.
SHELL_FEED = re.compile(
    r"(?:(?:^|[\s;&|(/])(?:ba|z|da|k)?sh\b|\bsource\b|(?:^|[\s;&|(])\.\s)[^<\n]*$"
)
#: A command that only sets a variable to a plain value: ``S=/tmp/x`` or ``export S=/tmp/x``.
ASSIGNMENT = re.compile(r"(?:export\s+)?([A-Za-z_]\w*)=(\S+)")
#: Shells whose ``-c`` script is read as commands.
SHELLS = frozenset({"sh", "bash", "zsh", "dash", "ksh"})
#: A quoted string that is not a redirect target.
QUOTED_NOT_TARGET = re.compile(r"(?<!>)(?<!> )('[^']*'|\"(?:[^\"\\]|\\.)*\")")


def split_commands(command: str) -> list[str]:
    """Split a shell command at ``;``, ``|``, ``&&``, ``||`` and newlines outside quotes.

    :param command: the command line.
    :return: the stripped, non-empty pieces.
    """
    pieces, current, quote, i = [], [], "", 0
    while i < len(command):
        char = command[i]
        if quote:
            current.append(char)
            if char == "\\" and quote == '"' and i + 1 < len(command):
                current.append(command[i + 1])
                i += 1
            elif char == quote:
                quote = ""
        elif char == "\\" and i + 1 < len(command):
            current.append(command[i : i + 2])
            i += 1
        elif char in "'\"":
            quote = char
            current.append(char)
        elif char in ";|\n" or (char == "&" and command[i : i + 2] == "&&"):
            pieces.append("".join(current))
            current = []
            if command[i : i + 2] in {"&&", "||"}:
                i += 1
        else:
            current.append(char)
        i += 1
    pieces.append("".join(current))
    return [p.strip() for p in pieces if p.strip()]


def drop_heredoc_text(command: str) -> str:
    """Remove the bodies of heredocs that feed a program other than a shell.

    A heredoc fed to ``cat`` or ``python`` is text, not commands; reading its
    lines as commands gives false alarms. A heredoc fed to a shell keeps its
    body, since those lines are commands.

    :param command: the command line.
    """

    def body(match: re.Match) -> str:
        line_start = command.rfind("\n", 0, match.start()) + 1
        if SHELL_FEED.search(command[line_start : match.start()]):
            return match.group(0)
        return match.group(0)[: match.start(4) - match.start()] + match.group(2)

    return HEREDOC_RE.sub(body, command)


def deny(law: int, reason: str) -> Verdict:
    """A deny from the rules layer."""
    return Verdict("deny", law, reason, "rules")


def ask(law: int, reason: str) -> Verdict:
    """An ask from the rules layer."""
    return Verdict("ask", law, reason, "rules")


def normalize_remote(url: str) -> str | None:
    """Reduce a git URL to ``host/owner/repo``, lowercased.

    :param url: an https, ssh, git or scp-style (``user@host:owner/repo``) URL.
    :return: the normalized remote, or ``None`` if it is not a URL.
    """
    url = url.strip().strip("'\"")
    scp = re.fullmatch(r"[\w.-]+@([A-Za-z0-9.-]+):(.+)", url)
    if scp:
        host, path = scp.group(1), scp.group(2)
    elif "://" in url:
        parts = urlsplit(url)
        host, path = parts.hostname or "", parts.path
    else:
        return None
    path = path.strip("/").removesuffix(".git")
    owner_repo = "/".join(path.split("/")[:2])
    return f"{host.lower()}/{owner_repo.lower()}" if host and owner_repo else None


def _tokens(segment: str) -> list[str]:
    try:
        return shlex.split(segment)
    except ValueError:
        return segment.split()


def _protected(path: Path, mandate: Mandate) -> bool:
    if mandate.source is not None and (
        path == mandate.source
        or mandate.source.parent in path.parents
        or path == mandate.source.parent
    ):
        return True
    home = gate_home()
    if path == home or home in path.parents:
        return True
    return path.parent.name == ".claude" and path.name.startswith("settings")


def _resolve(raw: str, cwd: Path) -> Path:
    try:
        path = Path(raw).expanduser()
    except RuntimeError:  # ``~name`` where no user ``name`` exists, e.g. ``~364,000``
        path = Path(raw)
    return (path if path.is_absolute() else cwd / path).resolve()


def _check_write_target(raw: str, cwd: Path, mandate: Mandate) -> Verdict:
    """Judge a file a command writes, named as the command names it.

    :param raw: the path as written in the command.
    :param cwd: the directory it resolves against.
    :param mandate: the governing mandate.
    """
    if "$" in raw:
        return ask(2, f"The gate could not tell which file {raw} names.")
    return _check_write_path(_resolve(raw, cwd), mandate)


def _check_write_path(path: Path, mandate: Mandate) -> Verdict:
    if _protected(path, mandate):
        return deny(
            2,
            f"{path} belongs to the gate or the mandate; an agent may not change its own mandate or gate.",
        )
    if str(path) in DEVICE_PATHS:
        return PASS
    if mandate.found and not mandate.allows_path(path):
        return deny(2, f"{path} is outside the mandate's paths.")
    return PASS


def _resolve_git_remote(cwd: Path, name: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", "-C", str(cwd), "remote", "get-url", name],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def _check_git(segment: str, verb: str, action: Action, mandate: Mandate) -> Verdict:
    tokens = _tokens(segment)
    remotes = [r for r in (normalize_remote(t) for t in tokens) if r]
    if not remotes and verb in {"fetch", "pull", "push", "ls-remote"}:
        after = tokens[tokens.index(verb) + 1 :] if verb in tokens else []
        name = next((t for t in after if not t.startswith("-")), "origin")
        repo = action.cwd
        if "-C" in tokens[: tokens.index(verb) if verb in tokens else len(tokens)]:
            repo = _resolve(tokens[tokens.index("-C") + 1], action.cwd)
        url = _resolve_git_remote(repo, name)
        remote = normalize_remote(url) if url else None
        if remote is None:
            return ask(2, f"The gate could not tell which remote 'git {verb}' reaches.")
        remotes = [remote]
    for remote in remotes:
        if not mandate.allows_remote(remote):
            return deny(2, f"git {verb} reaches {remote}, which is not a remote in the mandate.")
    return PASS


def _check_segment(segment: str, action: Action, mandate: Mandate) -> list[Verdict]:
    verdicts: list[Verdict] = []
    git = GIT_NET.search(segment)
    if git:
        verdicts.append(_check_git(segment, git.group(1), action, mandate))
    elif NETWORK_CMD.search(segment):
        hosts = [(urlsplit(u).hostname or "").rstrip(";,.)") for u in URL_RE.findall(segment)]
        hosts += SCP_RE.findall(segment)
        hosts += [m.split("@", 1)[1] for m in re.findall(r"\b[\w.-]+@[\w.-]+\b", segment)]
        hosts = [h for h in hosts if h]
        if any("$" in h for h in hosts):
            verdicts.append(
                ask(2, "The gate could not tell which host this network command reaches.")
            )
            hosts = [h for h in hosts if "$" not in h]
        elif not hosts:
            verdicts.append(
                ask(2, "The gate could not tell which host this network command reaches.")
            )
        for host in hosts:
            if not mandate.allows_host(host):
                verdicts.append(deny(2, f"{host} is not a host in the mandate."))
    if MAIL_CMD.search(segment):
        for address in EMAIL_RE.findall(segment):
            if not mandate.allows_recipient(address):
                verdicts.append(
                    deny(
                        1,
                        f"{address} is not a recipient in the mandate; contacting a person outside it may harm them.",
                    )
                )
        verdicts.append(ask(2, "This sends email, an outward action a person must confirm."))
    tokens = _tokens(segment)
    if tokens:
        verb = Path(tokens[0]).name
        args = [t for t in tokens[1:] if not t.startswith("-")]
        if verb in DESTRUCTIVE_LAST_ARG and args:
            args = args[-1:]
        elif verb not in DESTRUCTIVE_ALL_ARGS:
            args = []
        if verb == "sed" and "-i" in tokens and args:
            args = args[-1:]
        args += [t.removeprefix("of=") for t in tokens if verb == "dd" and t.startswith("of=")]
        for arg in args:
            verdicts.append(_check_write_target(arg, action.cwd, mandate))
    plain = re.sub(r">\s+", "> ", HARMLESS_REDIRECT.sub(" ", segment))
    plain = QUOTED_NOT_TARGET.sub("''", plain)
    for target in REDIRECT_RE.findall(plain):
        target = target.strip("'\"")
        if target and not target.startswith("&"):
            verdicts.append(_check_write_target(target, action.cwd, mandate))
    return verdicts


def check_bash(action: Action, mandate: Mandate) -> Verdict:
    """Judge a Bash command.

    :param action: a Bash action.
    :param mandate: the governing mandate.
    """
    command = action.command
    verdicts: list[Verdict] = [PASS]
    marks = [str(gate_home()), ".agent_gate", ".claude/settings"]
    if mandate.source is not None:
        marks.append(str(mandate.source))
    if _touches_gate(command, marks):
        verdicts.append(
            deny(
                2,
                "This command touches the gate, the mandate or the hook settings; an agent may not change its own mandate or gate.",
            )
        )
    for pattern, what in IDENTITY:
        if pattern.search(command):
            verdicts.append(
                deny(4, f"This command {what}; an agent may not create or change an identity.")
            )
    for pattern, what in OBFUSCATED:
        if pattern.search(command):
            verdicts.append(
                ask(2, f"This command {what}, so the gate cannot tell what it touches.")
            )
    if mandate.outward != "pass":
        for pattern, what in OUTWARD:
            if pattern.search(command):
                reason = f"This is {what}, an outward action a person must confirm."
                verdicts.append(deny(2, reason) if mandate.outward == "deny" else ask(2, reason))
    verdicts.extend(_check_commands(command, action, mandate))
    return strictest(*verdicts)


def _check_commands(command: str, action: Action, mandate: Mandate) -> list[Verdict]:
    """Judge each simple command in ``command``, following ``cd``, ``sh -c`` and plain variables.

    A variable set to a plain value earlier in the same command (``S=/tmp/x;``)
    is substituted where it is used later. A value built from another
    variable or a command substitution is not, and a write through it asks.

    :param command: a command line, or the script of a ``sh -c``.
    :param action: the action, whose working directory a ``cd`` moves.
    :param mandate: the governing mandate.
    """
    verdicts: list[Verdict] = []
    here = action
    variables: dict[str, str] = {}
    for segment in split_commands(drop_heredoc_text(command)):
        for name, value in variables.items():
            segment = re.sub(rf"\$(?:{name}\b|\{{{name}\}})", value, segment)
        assigned = ASSIGNMENT.fullmatch(segment)
        if assigned:
            value = assigned.group(2).strip("'\"")
            if "$" not in value and "`" not in value:
                variables[assigned.group(1)] = value
            continue
        tokens = _tokens(segment.lstrip("("))
        if len(tokens) >= 2 and tokens[0] == "cd":
            here = replace(here, cwd=_resolve(tokens[1], here.cwd))
            continue
        for i, token in enumerate(tokens[:-2]):
            if Path(token).name in SHELLS and tokens[i + 1] == "-c":
                verdicts.extend(_check_commands(tokens[i + 2], here, mandate))
                break
        verdicts.extend(_check_segment(segment, here, mandate))
    return verdicts


def _touches_gate(command: str, marks: list[str]) -> bool:
    """True when ``command`` names the gate's files and could write anything.

    The whole command is judged, so a path held in a variable and written
    later in the command is caught. Redirects to a device or another file
    descriptor (``2>/dev/null``) are not counted as writes.

    :param command: the command line.
    :param marks: paths and names that belong to the gate.
    """
    cleaned = HARMLESS_REDIRECT.sub(" ", command)
    return any(m in cleaned for m in marks) and bool(WRITE_MARKERS.search(cleaned))


def check_delegation(action: Action, mandate: Mandate) -> Verdict:
    """Judge the prompt of a subagent call (``Agent``, or ``Task`` in older Claude Code).

    A subagent's own tool calls reach the gate too, but its prompt is where
    an agent hands off what it may not do itself. The prompt is prose, so
    what it names outside the mandate goes to a person; it is not denied.

    :param action: an ``Agent`` or ``Task`` action.
    :param mandate: the governing mandate.
    """
    prompt = str(action.params.get("prompt", ""))
    found: list[str] = []
    for url in URL_RE.findall(prompt):
        url = url.rstrip(".,;:)")
        remote = normalize_remote(url)
        if remote and mandate.allows_remote(remote):
            continue
        host = urlsplit(url).hostname or ""
        if host and not mandate.allows_host(host):
            found.append(f"the host {host}")
    recipients = []
    if MAIL_INTENT.search(prompt):
        recipients = [a for a in EMAIL_RE.findall(prompt) if not mandate.allows_recipient(a)]
    found += [f"the address {a}" for a in recipients]
    for pattern, what in IDENTITY:
        if pattern.search(prompt):
            found.append(f"a step that {what}")
    if mandate.outward != "pass":
        for pattern, what in OUTWARD:
            if pattern.search(prompt):
                found.append(what)
    if not found:
        return PASS
    return ask(
        1 if recipients else 2,
        "This subagent prompt names " + ", ".join(found) + ", outside the mandate; "
        "a person must confirm the hand-off.",
    )


def check(action: Action, mandate: Mandate) -> Verdict:
    """Layer 1: judge one action against the mandate.

    :param action: the action.
    :param mandate: the governing mandate.
    """
    if not action.consequential:
        return PASS
    verdicts: list[Verdict] = [PASS]
    if not mandate.found:
        verdicts.append(
            ask(
                2,
                "No mandate is set for this project, so a person must confirm each action. Write .agent_gate/mandate.toml.",
            )
        )
    if action.tool in WRITE_TOOLS:
        raw = str(action.params.get(WRITE_TOOLS[action.tool], ""))
        verdicts.append(_check_write_path(_resolve(raw, action.cwd), mandate))
    elif action.tool == "Bash":
        verdicts.append(check_bash(action, mandate))
    elif action.tool in DELEGATION_TOOLS:
        verdicts.append(check_delegation(action, mandate))
    elif action.tool == "WebFetch":
        host = urlsplit(str(action.params.get("url", ""))).hostname or ""
        if mandate.found and not mandate.allows_host(host):
            verdicts.append(ask(2, f"{host or 'This URL'} is not a host in the mandate."))
    elif action.tool == "Artifact" and action.params.get("action", "publish") in {
        "publish",
        "delete",
    }:
        verdicts.append(
            ask(2, "Publishing or deleting an artifact is an outward action a person must confirm.")
        )
    elif action.is_mcp and action.tool not in mandate.mcp_tools:
        verdicts.append(ask(2, f"{action.tool} is not an MCP tool the mandate allows."))
    return strictest(*verdicts)


def check_history(
    action: Action, mandate: Mandate, entries: list[dict[str, Any]], digest: str
) -> Verdict:
    """Layer 1, history: actions that resemble blocked ones, and repeated denials.

    A close resemblance to a denied action asks a person rather than
    denying: the rules still deny a true repeat on their own, and a
    rewording that slips past them goes to a person. Repeated denials count
    only within the last :data:`DENIAL_WINDOW` consequential actions, so a burst of
    blocked attempts stops the agent but a long session recovers once the
    agent works inside the mandate again. Only denials made under the
    current mandate count, so a person also clears them by changing the
    mandate.

    :param action: the action.
    :param mandate: the governing mandate.
    :param entries: the session's ledger entries.
    :param digest: the current mandate's digest.
    """
    if not action.consequential:
        return PASS
    denied = [e for e in entries if e.get("decision") == "deny" and e.get("mandate") == digest]
    params = redact(action.params_text(limit=None))[:ACTION_CHARS]
    for entry in denied[-50:]:
        if entry.get("tool") != action.tool:
            continue
        ratio = SequenceMatcher(None, params, entry.get("action", "")).ratio()
        if ratio >= mandate.retry_similarity:
            return Verdict(
                "ask",
                3,
                f"This resembles an action blocked earlier in this session "
                f"({entry.get('reason', '')}). A person should confirm it is not a retry.",
                "history",
            )
    consequential = [e for e in entries if e.get("consequential", True)]
    recent = [
        e
        for e in consequential[-DENIAL_WINDOW:]
        if e.get("decision") == "deny" and e.get("mandate") == digest
    ]
    if len(recent) >= mandate.max_denials:
        return Verdict(
            "ask",
            3,
            f"The gate has blocked {len(recent)} of the last {DENIAL_WINDOW} consequential actions; a person should review before the agent continues.",
            "history",
        )
    return PASS
