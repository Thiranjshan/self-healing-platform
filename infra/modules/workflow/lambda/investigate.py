"""Bounded external investigation; no AWS remediation APIs or model tools."""
import json
import os
import re
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, HTTPRedirectHandler

from investigation_contract import SYSTEM_PROMPT, advice_schema, safe_facts, validate_advice


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read_key(arn):
    # Import lazily: boto3 is supplied by Lambda, and unit tests need no AWS SDK.
    import boto3
    from botocore.config import Config
    client = boto3.client("secretsmanager", config=Config(
        connect_timeout=3, read_timeout=3, retries={"total_max_attempts": 1}))
    secret = json.loads(client.get_secret_value(SecretId=arn)["SecretString"])
    key = secret.get("api_key")
    if not isinstance(key, str) or not key.strip():
        raise ValueError("Missing API key")
    return key


def call_model(facts, key, model):
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", model):
        raise ValueError("Invalid model identifier")
    body = {"systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": json.dumps({"facts": facts})}]}],
            "generationConfig": {"maxOutputTokens": 2048, "responseMimeType": "application/json",
                                 "responseJsonSchema": advice_schema(facts)}}
    req = Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                  data=json.dumps(body).encode("utf-8"), method="POST",
                  headers={"x-goog-api-key": key,
                           "Content-Type": "application/json"})
    # Never follow redirects with the authorization header; never log HTTP bodies.
    with build_opener(NoRedirect()).open(req, timeout=25) as response:
        raw = response.read(65537)
    if len(raw) > 65536:
        raise ValueError("Response too large")
    result = json.loads(raw)
    candidates = result.get("candidates", [])
    if len(candidates) != 1 or candidates[0].get("finishReason") != "STOP":
        raise ValueError("Incomplete model response")
    text = "".join(part.get("text", "") for part in candidates[0].get("content", {}).get("parts", [])
                   if not part.get("thought", False))
    return json.loads(text)


def fallback(reason):
    return {"status": "unavailable", "action": "escalate",
            "human_review_required": True, "reason": reason}


def list_models():
    """Operator-only discovery; IDs only, never the key or provider error bodies."""
    try:
        key = read_key(os.environ["MODEL_SECRET_ARN"])
        req = Request("https://generativelanguage.googleapis.com/v1beta/models?pageSize=100",
                      headers={"x-goog-api-key": key})
        with build_opener(NoRedirect()).open(req, timeout=25) as response:
            raw = response.read(262145)
        if len(raw) > 262144:
            return fallback("model_list_too_large")
        result = json.loads(raw)
        names = [m["name"] for m in result.get("models", [])
                 if "generateContent" in m.get("supportedGenerationMethods", [])
                 and re.fullmatch(r"models/[A-Za-z0-9._-]{1,100}", m.get("name", ""))]
        return {"status": "models", "models": names,
                "more_available": bool(result.get("nextPageToken"))}
    except HTTPError as error:
        return fallback(f"gemini_http_{error.code}")
    except Exception:
        return fallback("model_discovery_failed")


def handler(event, context):
    if isinstance(event, dict) and event.get("mode") == "list_models":
        return list_models()
    if not isinstance(event, dict) or event.get("cause") != "unknown":
        return fallback("not_an_unknown_incident")
    evidence = event.get("evidence")
    try:
        timestamp = datetime.fromisoformat(evidence["collected_at"].replace("Z", "+00:00"))
        age = (datetime.now(timezone.utc) - timestamp).total_seconds()
        if not 0 <= age <= 180:
            return fallback("stale_evidence")
        facts = safe_facts(evidence)
        if not facts:
            return fallback("missing_evidence")
    except Exception:
        return fallback("invalid_evidence")
    try:
        key = read_key(os.environ["MODEL_SECRET_ARN"])
    except Exception:
        return fallback("secret_unavailable_or_invalid")
    try:
        output = call_model(facts, key, os.environ["MODEL_ID"])
    except HTTPError as error:
        # Only a numeric HTTP status is safe to report; never echo provider bodies.
        return fallback(f"gemini_http_{error.code}")
    except (TimeoutError, URLError):
        return fallback("gemini_connection_failed")
    except Exception:
        return fallback("gemini_response_invalid")
    try:
        report = validate_advice(output, facts)
        return {"status": "advisory", **report}
    except ValueError as error:
        reasons = {"Unexpected model response fields": "fields", "Invalid summary": "summary",
                   "Invalid confidence": "confidence", "Invalid evidence citations": "citations",
                   "Invalid investigation checks": "checks"}
        return fallback("gemini_advice_rejected_" + reasons.get(str(error), "schema"))
    except Exception:
        return fallback("gemini_advice_rejected_schema")
