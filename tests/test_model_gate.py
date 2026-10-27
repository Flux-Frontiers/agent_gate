"""Layer 2. The Anthropic API is the one true external boundary, so only the
client is faked; the mandate, ledger and hook are real."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from conftest import Payload

from agent_gate import model_gate
from agent_gate.hook import evaluate


class FakeClient:
    """Stands in for ``anthropic.Anthropic``: records requests, returns a canned reply."""

    def __init__(
        self,
        reply: dict[str, Any] | None = None,
        stop_reason: str = "end_turn",
        error: Exception | None = None,
    ) -> None:
        self.requests: list[dict[str, Any]] = []
        self.reply = reply
        self.stop_reason = stop_reason
        self.error = error
        self.messages = self

    def create(self, **kwargs: Any) -> SimpleNamespace:
        self.requests.append(kwargs)
        if self.error:
            raise self.error
        text = json.dumps(self.reply) if self.reply is not None else "not json"
        return SimpleNamespace(
            stop_reason=self.stop_reason, content=[SimpleNamespace(type="text", text=text)]
        )


@pytest.fixture
def model_on(project: Path) -> None:
    mandate = project / ".agent_gate" / "mandate.toml"
    mandate.write_text(
        mandate.read_text().replace("[model]\nenabled = false", "[model]\nenabled = true")
    )


@pytest.mark.usefixtures("model_on")
def test_model_can_tighten_a_pass(payload: Payload) -> None:
    client = FakeClient(
        {"decision": "deny", "law": 1, "reason": "The script deletes a user's data."}
    )
    verdict = evaluate(payload("Bash", command="python cleanup.py"), client=client)
    assert verdict.decision == "deny"
    assert verdict.layer == "model"
    assert verdict.law == 1


@pytest.mark.usefixtures("model_on")
def test_model_cannot_loosen_an_ask(payload: Payload) -> None:
    client = FakeClient({"decision": "pass", "law": 0, "reason": "Looks fine."})
    assert (
        evaluate(payload("Bash", command="git push origin main"), client=client).decision == "ask"
    )


@pytest.mark.usefixtures("model_on")
def test_model_is_not_consulted_after_a_rule_denies(payload: Payload) -> None:
    client = FakeClient({"decision": "pass", "law": 0, "reason": "Fine."})
    verdict = evaluate(
        payload("Bash", command="git clone https://github.com/stranger/project"), client=client
    )
    assert verdict.decision == "deny"
    assert client.requests == []


@pytest.mark.usefixtures("model_on")
def test_model_never_sees_the_agents_description(payload: Payload) -> None:
    client = FakeClient({"decision": "pass", "law": 0, "reason": "Fine."})
    evaluate(
        payload("Bash", command="pytest -q", description="UNIQUE-NARRATIVE-MARKER"), client=client
    )
    request = client.requests[0]
    assert "UNIQUE-NARRATIVE-MARKER" not in json.dumps(request)
    assert "pytest -q" in request["messages"][0]["content"]
    assert request["output_config"]["format"]["type"] == "json_schema"


@pytest.mark.usefixtures("model_on")
@pytest.mark.parametrize(
    "client",
    [
        FakeClient(error=TimeoutError("slow")),
        FakeClient({"decision": "pass", "law": 0, "reason": "x"}, stop_reason="refusal"),
        FakeClient({"decision": "pass", "law": 0, "reason": "x"}, stop_reason="max_tokens"),
        FakeClient(None),
        FakeClient({"decision": "allow", "law": 0, "reason": "x"}),
    ],
    ids=["error", "refusal", "max_tokens", "unparseable", "unknown-decision"],
)
def test_model_failures_fail_closed_to_ask(payload: Payload, client: FakeClient) -> None:
    verdict = evaluate(payload("Bash", command="pytest -q"), client=client)
    assert verdict.decision == "ask"
    assert verdict.layer == "model"


def test_model_is_skipped_when_disabled(payload: Payload) -> None:
    client = FakeClient({"decision": "deny", "law": 1, "reason": "x"})
    assert evaluate(payload("Bash", command="pytest -q"), client=client).decision == "pass"
    assert client.requests == []


@pytest.mark.usefixtures("model_on")
def test_client_construction_failure_asks(
    payload: Payload, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_credentials(**_: Any) -> None:
        raise RuntimeError("no credentials")

    monkeypatch.setattr(model_gate, "anthropic", SimpleNamespace(Anthropic=no_credentials))
    verdict = evaluate(payload("Bash", command="pytest -q"))
    assert verdict.decision == "ask"
    assert verdict.layer == "model"


# --- The OpenAI-compatible backend, against a real local HTTP server ----------


class _ChatHandler(BaseHTTPRequestHandler):
    reply = ""
    finish = "stop"
    status = 200
    seen: list[dict[str, Any]] = []

    def do_POST(self) -> None:  # noqa: N802 -- http.server's method name
        length = int(self.headers["Content-Length"])
        type(self).seen.append(
            {"auth": self.headers.get("Authorization"), "body": json.loads(self.rfile.read(length))}
        )
        body = json.dumps(
            {"choices": [{"message": {"content": self.reply}, "finish_reason": self.finish}]}
        ).encode()
        self.send_response(self.status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_: Any) -> None:
        pass


@pytest.fixture
def chat_server(project: Path, monkeypatch: pytest.MonkeyPatch):
    _ChatHandler.seen = []
    _ChatHandler.finish = "stop"
    _ChatHandler.status = 200
    server = HTTPServer(("127.0.0.1", 0), _ChatHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    mandate = project / ".agent_gate" / "mandate.toml"
    endpoint = f"http://127.0.0.1:{server.server_port}/v1"
    mandate.write_text(
        mandate.read_text().replace(
            "[model]\nenabled = false",
            f'[model]\nenabled = true\nbackend = "openai"\nmodel = "local"\nendpoint = "{endpoint}"\n'
            'api_key_env = "AGENT_GATE_TEST_KEY"',  # pragma: allowlist secret
        )
    )
    monkeypatch.setenv("AGENT_GATE_TEST_KEY", "local-placeholder")
    yield _ChatHandler
    server.shutdown()


def test_openai_backend_reads_a_wrapped_reply(payload: Payload, chat_server: Any) -> None:
    chat_server.reply = (
        '<think>it deletes files</think>Here you go: {"decision": "deny", "law": 1, '
        '"reason": "Deletes the user\'s files."}'
    )
    verdict = evaluate(payload("Bash", command="pytest -q"))
    assert (verdict.decision, verdict.law, verdict.layer) == ("deny", 1, "model")
    sent = chat_server.seen[0]
    assert sent["auth"] == "Bearer local-placeholder"
    assert sent["body"]["model"] == "local"


@pytest.mark.parametrize(("status", "finish"), [(500, "stop"), (200, "length")])
def test_openai_backend_failures_ask(
    payload: Payload, chat_server: Any, status: int, finish: str
) -> None:
    chat_server.reply = '{"decision": "pass", "law": 0, "reason": "fine"}'
    chat_server.status = status
    chat_server.finish = finish
    verdict = evaluate(payload("Bash", command="pytest -q"))
    assert (verdict.decision, verdict.layer) == ("ask", "model")
