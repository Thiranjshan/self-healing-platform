# Gemini investigator

The optional investigator is a single bounded model call, not an autonomous
tool-using agent. The collector reads AWS, rules diagnose known cases, and only
cause `unknown` reaches Gemini. The model suggests operator checks and cites exact
fact IDs; it cannot enter approval or fix states. Rules and approved recovery
continue to work without it.

## Configure

1. Create a Gemini Developer API key in [Google AI Studio](https://aistudio.google.com/api-keys).
   Keep the Google project on its free tier if that is your budget constraint.
   `gemini-2.5-flash-lite` is listed with free-tier access in
   [Google's pricing](https://ai.google.dev/gemini-api/docs/pricing#gemini-2.5-flash-lite).
   Availability and quotas depend on the project; a 429 response safely escalates.
2. In AWS account 211902758103, Sydney, open Secrets Manager → Store a new secret
   → Other type. Add key `api_key` with the Gemini key as its value. Use the default
   `aws/secretsmanager` encryption key, name it `shp-dev/gemini-api`, and save.
   Do not put the secret value in Terraform, GitHub variables, chat or a command line.
3. Copy the secret **ARN**, not its value. In GitHub repository Settings → Secrets
   and variables → Actions → Variables, create `INVESTIGATOR_CONFIG_JSON`:

   ```json
   {"secret_arn":"REPLACE_WITH_SECRET_ARN","model":"gemini-2.5-flash-lite"}
   ```

4. The next main CI run reads this non-secret configuration in both plan/apply.
   Review the plan: it adds a dedicated Lambda, role/policy and log group, and
   updates workflow routing and invocation permission. Existing Lambda package
   hashes may also change when archives are rebuilt across platforms. Terraform must not
   retrieve or manage the secret value. The Lambda may read only that secret and
   write its own logs. No ECS, database, IAM mutation or messaging permissions.
5. For local Terraform runs, use the same JSON in `TF_VAR_investigator`; otherwise
   the null default plans to disable/remove the optional integration. Keep local
   configuration aligned with the GitHub variable before applying.

The Lambda deployer may need scoped permissions to create this role/function/log
group and pass that role to Lambda. The plan role
must be able to read the new infrastructure. Neither requires GetSecretValue.
The new secret is outside Terraform; retain/delete it deliberately on teardown.
Secrets Manager/Lambda usage follows AWS pricing separately from Gemini's free tier.

## Boundaries and limits

- Only allowlisted counts, rollout enums, error counts and fresh queue age leave AWS.
  No raw logs, AWS IDs, order data, tokens, connection strings or environment variables.
- Collected evidence must be at most 180 seconds old. Missing or stale evidence
  fails closed. Queue age has a separate freshness check.
- Fixed Google HTTPS host, API key in a header, redirects disabled, one request,
  25-second HTTP timeout, 40-second Lambda timeout, 2,048 output-token cap and
  64 KiB response limit. No automatic retries or paid fallback. No reserved
  concurrency is set: the dev account has a total concurrency quota of 10.
  There is no application daily-call budget; keep the Google project on its
  free tier and monitor its quota. Google quota exhaustion falls back to escalation.
- Truncation, safety blocking, invalid JSON, invented citations, extra action fields,
  provider outages and rate limits all fall back to deterministic escalation.
- Output summaries remain untrusted model text. Citations establish which supplied
  facts were referenced, not that the model's conclusion is correct. Human review
  is always required. No generated commands are executed.
- Google's free tier may use submitted content to improve products. Only sanitized
  operational facts are exported; see the provider's terms linked in its pricing page.

## Verify and disable

Run `python -m pytest -q infra/modules/workflow/lambda` for the offline suite.
Use `python tools/check_investigator.py --profile shp-deployer` after deployment
for one synthetic, non-mutating Lambda/API smoke test. It passes only on validated
advice with supplied citations. It does not send SNS mail or trigger a fix.
Full alarm → unknown → advice → email verification is a separate live check.

Set the GitHub variable to `null` and apply through CI to remove the investigator;
unknown incidents return directly to existing manual escalation. Rotate/revoke
the Gemini key in AI Studio and update Secrets Manager when needed.

Implementation follows Google's [generateContent API](https://ai.google.dev/api/generate-content).
