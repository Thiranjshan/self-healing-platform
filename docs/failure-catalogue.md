# Failure catalogue

| Failure | Detection / diagnosis | Response | Validation |
|---|---|---|---|
| Worker scaled to zero | Backlog alarm; desired=0 and visible messages | Approval, fresh recheck, desired=1 | Unit tests and live recovery confirmed 2026-12-17; see verification report |
| Slow worker | Queue-age alarm; age>120s and backlog | Approve 1→2 only when rollout completed and errors absent; otherwise escalate | Live recovery and cleanup confirmed 2026-12-17; diagnosis/recovery unit tests |
| Bad release | ECS startup failure and circuit breaker | ECS rolls back; CI detects unexpected serving revision | Missing-image and Python syntax fault previously demonstrated |
| Database connection exhaustion | Worker log metric filter and explicit PostgreSQL connection-limit errors | Escalate; inspect sessions/pooling, do not add DB clients by scaling workers | Three error variants and scale-suppression tests; synthetic live alarm/diagnosis passed on Dec 17 |
| Poison message | DLQ alarm; visible DLQ message | Investigate payload/consumer; controlled redrive after fix | Diagnosis unit test |
| Access denied | Collected application error | Repair least-privilege permission after investigation | Diagnosis unit test |
| Missing evidence | Collection-error markers | Never treat missing queue counts as healthy | Recovery tests |
| Workflow failure | Failed/timed-out/aborted execution alarms | Email operator; no recursive incident trigger | Synthetic failed-execution alarm and email receipt passed Dec 17; timeout/abort variants not live-tested |
| Unknown | No deterministic rule matches | Optional Gemini advice with citations; otherwise structured escalation and runbook; no remediation | Sanitization, citation validation, failure fallback and precedence tests; live Gemini and full workflow-to-SNS passed Dec 17 |

Recovery means two consecutive observations, 60 seconds apart, with the approved
worker count, completed rollout, and zero visible/in-flight messages in both queues.
Ten observations is the limit. This conservative criterion can escalate during
continuous traffic; it proves a drained demo workload, not an availability SLO.

For database exhaustion, inspect `pg_stat_activity` with an authorized database
operator. Identify connection leaks and long-lived idle transactions, fix the
client lifecycle/pooling, and only terminate a session after verifying its owner
and impact. Raising max_connections or restarting RDS is not an automatic fix.
See [AWS PostgreSQL troubleshooting](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/PostgreSQL.InitialTroubleshooting.html).

## Worker scaled to zero
Check collected_at, rollout, desired/running counts and both queues. Approve only
when the proposed count is 1 and the worker is intentionally stopped for the test.

## Worker processing delayed
Check the fresh queue-age datapoint and downstream errors. Only a stable single
worker with clean evidence can propose 2; no repeated unbounded scaling is allowed.

## Database connections exhausted
Inspect PostgreSQL sessions and pooling; correct connection leaks before scaling.

## Access denied
Identify the exact denied API in original logs and repair only its required IAM scope.

## Poison messages
Inspect DLQ payload and consumer error. Fix and test the consumer before redrive.

## Deployment failed
Check ECS events and stopped-task reasons. Confirm circuit-breaker rollback to
an existing healthy image. Do not label an ECS rollback as the requested release succeeding.

## Worker crashing
Inspect task exit code, container logs, startup configuration and DB connectivity.

## Insufficient evidence
Retry collection; check collector permissions and service availability. Never approve
a change from missing, malformed or stale evidence.

## Unknown
Check ECS desired/running/rollout, queue visible/in-flight/age, application errors,
and database connectivity in that order. Escalate to the operator with the collected
facts. Add a regression fixture before introducing a new rule. No guessed fix.
