# Completion status

Updated 2026-12-12. This file separates implementation from live verification.

- CI/CD: API previously deployed successfully. Worker deployment and shared digest
  are implemented on this branch; merge/deployment and worker IAM verification pending.
- Failure catalogue: database error alarm/rule and bounded recovery added. Unit
  tests pass locally; live alarm, scale-to-two and new recovery tests pending.
- Investigator: local Ollama client and guardrail tests implemented. Model installation,
  real-model evaluation and automatic unknown-case integration pending. AgentCore
  deployment is not implemented; local execution is the user's selected first stage.
- Hardening: existing encrypted state/storage, private RDS, limited task IAM and
  one-day backups; workflow failure alarms added. An undeployed production configuration now includes private ECS/endpoints, mandatory
  HTTPS, seven-day backups, deletion protection and CloudTrail. Live production
  verification, IAM admin-permission reduction and the deferred vulnerability gate
  remain open. No domain is available for HTTPS.
- Showcase: architecture, failure catalogue and operator runbook written. Recorded
  live demo and measured recovery timings pending.

Do not describe this project as fully complete or production-ready until these
items have evidence. Do not deploy a second environment or paid network endpoints
without documenting the resulting cost and account compatibility.
