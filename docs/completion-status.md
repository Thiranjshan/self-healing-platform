# Completion status

Updated 2026-12-17. This file separates implementation from live verification.

- CI/CD: rule-based release merged in PR #12. Operator confirmed infrastructure,
  API and worker deployment jobs green, both services running, and healthy HTTP response.
- Failure catalogue: database error alarm/rule and bounded recovery added. Unit
  tests pass locally. Live zero-worker approval/recovery and replay of 33 failed
  orders passed. Scale-to-two recovery and restoration to one normal-speed worker
  also passed. Synthetic database log → alarm → diagnosis → escalation passed.
  Workflow-failure notification testing remains pending.
- Investigation: optional Gemini API advisor implemented with an allowlist of
  exported facts, evidence citations, bounded calls and no remediation permissions.
  Disabled until its secret ARN and model are configured. Live Gemini verification
  is pending a securely stored API key. Deterministic rules remain authoritative.
- Hardening: existing encrypted state/storage, private RDS, limited task IAM and
  one-day backups; workflow failure alarms added. An undeployed production configuration now includes private ECS/endpoints, mandatory
  HTTPS, seven-day backups, deletion protection and CloudTrail. Live production
  verification, IAM admin-permission reduction and the deferred vulnerability gate
  remain open. No domain is available for HTTPS.
- Showcase: architecture, failure catalogue and operator runbook written. Live
  recovery evidence and alarm-to-confirmation timing recorded in
  [the verification report](live-verification-2026-12-17.md). Recorded video remains pending.

Do not describe this project as fully complete or production-ready until these
items have evidence. Do not deploy a second environment or paid network endpoints
without documenting the resulting cost and account compatibility.
