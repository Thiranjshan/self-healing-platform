import json
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock
from urllib.error import HTTPError

import pytest
import investigate
from investigation_contract import safe_facts


def event():
    return {"cause": "unknown", "evidence": {
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "services": {"worker": {"running": 1}},
        "worker_errors": ["SECRET deliberately excluded"]}}


def advice():
    return {"summary": "Inspect worker progress.", "confidence": "low",
            "citations": ["services.worker.running"], "checks": ["queue_metrics"]}


@pytest.fixture
def provider(monkeypatch):
    monkeypatch.setenv("MODEL_SECRET_ARN", "test-arn")
    monkeypatch.setenv("MODEL_ID", "test-model")
    key = Mock(return_value="private-key")
    model = Mock(return_value=advice())
    monkeypatch.setattr(investigate, "read_key", key)
    monkeypatch.setattr(investigate, "call_model", model)
    return key, model


def test_unknown_returns_cited_advice_without_raw_logs(provider):
    _, model = provider
    report = investigate.handler(event(), None)
    assert report["status"] == "advisory"
    assert report["action"] == "escalate"
    assert report["cited_facts"] == {"services.worker.running": 1}
    assert "SECRET" not in json.dumps(model.call_args.args[0])


@pytest.mark.parametrize("cause", ["worker_scaled_to_zero", "database_connections_exhausted", None])
def test_known_rules_never_call_provider(provider, cause):
    item = event()
    item["cause"] = cause
    assert investigate.handler(item, None)["status"] == "unavailable"
    provider[0].assert_not_called()
    provider[1].assert_not_called()


@pytest.mark.parametrize("offset", [-181, 30])
def test_stale_or_future_evidence_never_leaves_account(provider, offset):
    item = event()
    item["evidence"]["collected_at"] = (datetime.now(timezone.utc) + timedelta(seconds=offset)).isoformat()
    assert investigate.handler(item, None)["status"] == "unavailable"
    provider[0].assert_not_called()


@pytest.mark.parametrize("error", [TimeoutError("private-key"), ValueError("private-key"), RuntimeError("429 private-key")])
def test_failure_never_leaks_exception_and_escalates(provider, error):
    provider[1].side_effect = error
    report = investigate.handler(event(), None)
    assert report["action"] == "escalate"
    assert report["status"] == "unavailable"
    assert "private-key" not in json.dumps(report)


def test_model_cannot_request_execution(provider):
    provider[1].return_value = {**advice(), "action": "scale_worker"}
    assert investigate.handler(event(), None)["status"] == "unavailable"


def test_http_failure_reports_only_status(provider):
    provider[1].side_effect = HTTPError("https://example.test", 429, "private-key", {}, None)
    report = investigate.handler(event(), None)
    assert report["reason"] == "gemini_http_429"
    assert "private-key" not in json.dumps(report)


def test_secret_failure_does_not_call_model(provider):
    provider[0].side_effect = ValueError("private-key")
    report = investigate.handler(event(), None)
    assert report["reason"] == "secret_unavailable_or_invalid"
    provider[1].assert_not_called()


def test_stale_queue_age_excluded():
    assert safe_facts({"queue_age": {"available": True, "seconds": 900,
                                    "timestamp": "2020-01-01T00:00:00+00:00"}}) == {}


def response_mock(monkeypatch, body):
    response = Mock()
    response.read.return_value = body
    response.__enter__ = Mock(return_value=response)
    response.__exit__ = Mock(return_value=False)
    opener = Mock()
    opener.open.return_value = response
    monkeypatch.setattr(investigate, "build_opener", Mock(return_value=opener))
    return opener


def test_api_request_is_bounded_and_has_no_tools(monkeypatch):
    output = {"candidates": [{"finishReason": "STOP", "content": {"parts": [
        {"text": json.dumps(advice())}]}}]}
    opener = response_mock(monkeypatch, json.dumps(output).encode())
    assert investigate.call_model({"services.worker.running": 1}, "key", "test-model") == advice()
    req = opener.open.call_args.args[0]
    body = json.loads(req.data)
    assert req.full_url == "https://generativelanguage.googleapis.com/v1beta/models/test-model:generateContent"
    assert "key" not in req.full_url
    assert body["generationConfig"]["maxOutputTokens"] == 2048
    schema = body["generationConfig"]["responseJsonSchema"]
    assert schema["additionalProperties"] is False
    assert schema["properties"]["citations"]["items"]["enum"] == ["services.worker.running"]
    assert "tools" not in body
    assert opener.open.call_args.kwargs["timeout"] == 25


@pytest.mark.parametrize("body", [b"x" * 65537, b"not-json", b'{"candidates":[{"finishReason":"MAX_TOKENS"}]}',
                                b'{"candidates":[]}'],
                         ids=["oversize", "invalid-json", "incomplete", "empty-output"])
def test_invalid_provider_response_rejected(monkeypatch, body):
    response_mock(monkeypatch, body)
    with pytest.raises((ValueError, KeyError)):
        investigate.call_model({}, "key", "test-model")


def test_redirect_not_followed():
    assert investigate.NoRedirect().redirect_request(None, None, 302, None, {}, "https://other.test") is None


def test_model_discovery_returns_only_supported_ids(monkeypatch, provider):
    response_mock(monkeypatch, json.dumps({"models": [
        {"name": "models/gemini-test", "description": "secret text", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/embedding", "supportedGenerationMethods": ["embedContent"]},
        {"name": "unexpected/path", "supportedGenerationMethods": ["generateContent"]}]}).encode())
    result = investigate.handler({"mode": "list_models"}, None)
    assert result == {"status": "models", "models": ["models/gemini-test"], "more_available": False}
