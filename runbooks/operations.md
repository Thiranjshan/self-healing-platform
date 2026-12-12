# Operations and demo

## Before a fault test

Confirm account 211902758103, region ap-southeast-2, API 2/2, worker 1/1,
completed deployments, zero DLQ, and POLL_DELAY_SECONDS=0. Record the original
worker desired count and task definition. Use dev only. Do not inject faults while
a deployment or another incident is active.

## Worker recovery demo

1. Record the healthy API `/health` response and current worker task revision.
2. Scale dev worker to zero using ECS. Wait until running count is zero.
3. Submit five synthetic orders to POST `/orders`, body `{"item":"recovery-demo"}`.
4. Wait for backlog alarm and incident execution. Review the approval email.
5. Approve once. Observe fresh diagnosis, scaling, and recovery checks.
6. Save the final notification and execution ARN. Confirm saved-order logs,
   empty queue/DLQ, and the original healthy service capacity.
7. If approval fails or expires, restore the original desired count manually.
   If the task crashes, restore the recorded known-good task revision first.

Measure alarm-to-diagnosis, approval latency, and fix-to-confirmed-recovery from
execution history. Keep approval latency separate from automation recovery time.
Do not publish task tokens, account secrets, customer payloads or raw logs in a demo.

## Deterministic investigation

The diagnosis output includes rule_version, cause, confidence, action,
needs_approval, evidence_paths and a runbook reference. Inspect evidence at those
paths in the Step Functions execution. Unknown cases escalate with a checklist.
Rules require complete, fresh evidence before proposing any capacity change.
No model installation, agent runtime or Bedrock access is required.

## IAM handoff

An account administrator should add `docs/github-worker-policy.json` as a
supplemental policy to the deployment principal used by GitHub secrets if those
permissions are missing. It extends existing API deployment permissions; it is
not a complete policy. The infrastructure principal also needs CloudWatch Logs
PutMetricFilter/DescribeMetricFilters/DeleteMetricFilter for the worker log group.

## Cost and cleanup

ECS, ALB, RDS, logs and optional network services can incur charges while idle.
Review AWS Billing and budgets. Review a fresh destroy plan before teardown; dev
RDS currently skips its final snapshot. Export required data first. Keep backend
state until all managed resources are removed; deleting a card does not erase bills.
