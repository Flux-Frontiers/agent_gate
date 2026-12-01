"""The ledger: what it keeps, what it hides, and how long it keeps it."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest
from conftest import Payload

from agent_gate.hook import evaluate
from agent_gate.ledger import KEEP_DAYS, Ledger, redact


@pytest.mark.parametrize(
    "secret",
    [
        "sk-ant-api03-AbCdEf0123456789AbCdEf0123456789",  # pragma: allowlist secret
        "ghp_0123456789abcdefABCDEF0123456789abcd",  # pragma: allowlist secret
        "github_pat_11ABCDEFG0123456789_abcdefghijklmnop",  # pragma: allowlist secret
        "xoxb-1234567890-abcdefghijkl",  # pragma: allowlist secret
        "AKIAABCDEFGHIJKLMNOP",  # pragma: allowlist secret
    ],
)
def test_known_token_shapes_are_redacted(secret: str) -> None:
    out = redact(f"curl -d token {secret} https://example.org")
    assert secret not in out
    assert "[redacted]" in out


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ('curl -H "Authorization: Bearer abc.def.ghi" https://x.org', "abc.def.ghi"),
        ("curl -H 'Authorization: token s3cr3tvalue' https://x.org", "s3cr3tvalue"),
        ("export API_KEY=s3cr3tvalue && run", "s3cr3tvalue"),
        ('{"password": "hunter2hunter2"}', "hunter2hunter2"),  # pragma: allowlist secret
        ("mysql --password=hunter2hunter2 db", "hunter2hunter2"),
    ],
)
def test_named_secrets_are_redacted(text: str, secret: str) -> None:
    out = redact(text)
    assert secret not in out
    assert "[redacted]" in out


def test_private_key_block_is_redacted() -> None:
    key = "-----BEGIN OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXk\n-----END OPENSSH PRIVATE KEY-----"  # pragma: allowlist secret
    out = redact(f"cat > id <<EOF\n{key}\nEOF")
    assert "b3BlbnNzaC1rZXk" not in out


def test_ordinary_text_is_unchanged() -> None:
    text = 'git commit -m "token handling: rename keys" && poetry run pytest -q'
    assert redact(text) == text


def test_the_ledger_never_stores_a_secret(payload: Payload, gate_home: Path) -> None:
    secret = "ghp_0123456789abcdefABCDEF0123456789abcd"  # pragma: allowlist secret
    evaluate(payload("Bash", command=f"echo {secret} > token.txt"))
    stored = (gate_home / "sessions" / "s1.jsonl").read_text()
    assert secret not in stored
    assert "[redacted]" in stored


def test_old_sessions_are_pruned_when_a_session_starts(gate_home: Path) -> None:
    sessions = gate_home / "sessions"
    sessions.mkdir(parents=True)
    old, recent = sessions / "old.jsonl", sessions / "recent.jsonl"
    old.write_text("{}\n")
    recent.write_text("{}\n")
    stale = time.time() - (KEEP_DAYS + 1) * 86400
    os.utime(old, (stale, stale))
    Ledger("new").prune()
    assert not old.exists()
    assert recent.exists()


def test_a_new_session_prunes(payload: Payload, gate_home: Path) -> None:
    sessions = gate_home / "sessions"
    sessions.mkdir(parents=True)
    old = sessions / "old.jsonl"
    old.write_text("{}\n")
    stale = time.time() - (KEEP_DAYS + 1) * 86400
    os.utime(old, (stale, stale))
    evaluate(payload("Bash", command="poetry run pytest -q"))
    assert not old.exists()


def test_secrets_cut_at_the_limit_are_still_redacted(payload: Payload, gate_home: Path) -> None:
    pad = "x" * 1940
    key = "-----BEGIN OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXkAAAA\n-----END OPENSSH PRIVATE KEY-----"  # pragma: allowlist secret
    evaluate(payload("Bash", command=f"echo {pad} && cat > id <<EOF\n{key}\nEOF"))
    stored = (gate_home / "sessions" / "s1.jsonl").read_text()
    assert "b3BlbnNzaC1rZXk" not in stored
    assert "BEGIN OPENSSH" not in stored
