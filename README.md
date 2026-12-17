# Self-healing platform

An approval-gated incident response project on AWS. A Python API queues orders;
an ECS worker stores them in PostgreSQL. CloudWatch alarms start a Step Functions
workflow that gathers evidence, applies deterministic diagnosis rules, and requests
human approval before changing worker capacity.

Deterministic rules control remediation. An optional Gemini API investigator adds
evidence-linked advice for unknown incidents. It has no remediation permissions,
receives only selected numeric metrics and rollout states, and falls back to a
manual escalation if unavailable. Rules work without an API key or Bedrock.
See [Gemini setup](docs/gemini-investigator.md).

```mermaid
flowchart LR
  Client --> ALB --> API[ECS API]
  API --> SQS[Orders queue]
  SQS --> Worker[ECS worker] --> RDS[(PostgreSQL)]
  SQS --> DLQ[Dead-letter queue]
  CW[CloudWatch alarms] --> SF[Step Functions]
  SF --> Collect[Read-only collector] --> Diagnose[Diagnosis rules]
  Diagnose --> Approval[Email approval]
  Approval --> Recheck[Fresh evidence and diagnosis]
  Recheck --> Fix[Bounded worker scaling]
  Fix --> Verify[Two healthy observations]
  Verify --> SNS[Recovery or escalation email]
  Diagnose --> Escalate[Manual investigation]
  Diagnose --> Unknown[Unknown cause]
  Unknown --> Gemini[Optional read-only Gemini investigator]
  Gemini --> Escalate
```

## Development

Use Python 3.13, Terraform 1.10 or newer, AWS CLI v2, Git and Docker.

```powershell
python -m pip install pytest
python -m compileall -q app/api infra/modules/workflow/lambda
python -m pytest -q infra/modules/workflow/lambda
terraform fmt -check -recursive infra
terraform -chdir=infra/envs/dev init -backend=false
terraform -chdir=infra/envs/dev validate
```

For deployment, initialize the configured S3 backend normally and verify the AWS
account before planning. Never reuse a saved plan from a different commit/account.
The existing backend is specific to account 211902758103. A new account needs its
own bootstrap bucket, backend configuration, ECR image and GitHub credentials.
The bootstrap image in dev currently references `v4`: publish that tag before a
fresh installation, or update that reference to an existing immutable image.

## Delivery

Pull requests run syntax checks, unit tests, Terraform formatting/validation and,
for trusted same-repository PRs, an AWS infrastructure plan. Main builds an image,
applies infrastructure, then deploys API and worker using the same resolved digest.
Each service verifies the requested task revision after stabilization so rollback
does not masquerade as successful deployment. The two services deploy sequentially,
not atomically. Runtime task configuration is cloned from the current service.
Terraform ignores service task-definition drift; task environment/role changes
therefore require an explicit release of the updated definition.

Secrets: AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY (image/deployment),
AWS_PLAN_ACCESS_KEY_ID/AWS_PLAN_SECRET_ACCESS_KEY (planning), and
AWS_TERRAFORM_ACCESS_KEY_ID/AWS_TERRAFORM_SECRET_ACCESS_KEY (infrastructure).
Static keys are an account-plan workaround; rotate them and migrate to OIDC when
available. Never commit keys, state, saved plans or raw incident evidence.

## Verification and remaining work

See [failure catalogue](docs/failure-catalogue.md), [operator runbook](runbooks/operations.md)
and [completion status](docs/completion-status.md). Passing unit tests does not
prove that deployment or live fault recovery succeeded. This is a dev environment;
production readiness is not claimed.
