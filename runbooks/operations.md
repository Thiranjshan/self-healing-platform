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

## Local investigator

Install Ollama on the operator PC and install a local model appropriate for its
memory. Run `ollama list` and choose an installed model name. Keep Ollama bound to
loopback. Export Step Functions output to an ignored local JSON file:

```powershell
python agents/investigate.py incident.local.json --model YOUR_INSTALLED_MODEL
```

The client sends only allowlisted counts/rollout values to 127.0.0.1:11434. It has
no AWS client, shell tools or ability to remediate. Raw logs/tokens are excluded.
Invalid output, unknown citations, unavailable model or timeout returns escalation.
Valid citations establish that a fact exists, not that the model's reasoning is
correct. A human must review the result. It is not yet an automatic Step Functions
or AgentCore integration. API format: [Ollama](https://github.com/ollama/ollama/blob/main/docs/api.md).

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
