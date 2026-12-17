"""Bounded external investigation; no AWS remediation APIs or model tools."""
import json
import os
import re
from datetime import datetime, timezone
from urllib.request import Request, build_opener, HTTPRedirectHandler

from investigation_contract import SYSTEM_PROMPT, safe_facts, validate_advice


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
            "generationConfig": {"maxOutputTokens": 2048, "responseMimeType": "application/json"}}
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


def handler(event, context):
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
        key = read_key(os.environ["MODEL_SECRET_ARN"])
        report = validate_advice(call_model(facts, key, os.environ["MODEL_ID"]), facts)
        return {"status": "advisory", **report}
    except Exception:
        # Provider errors may contain credentials or user content. Do not echo them.
        return fallback("provider_or_evidence_validation_failed")
