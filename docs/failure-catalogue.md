# Failure catalogue

| Failure | Detection / diagnosis | Response | Validation |
|---|---|---|---|
| Worker scaled to zero | Backlog alarm; desired=0 and visible messages | Approval, fresh recheck, desired=1 | Diagnosis unit test; live approval previously demonstrated |
| Slow worker | Queue-age alarm; age>120s and backlog | Approve 1→2 only when rollout completed and errors absent; otherwise escalate | Diagnosis and recovery unit tests; new scale-to-two live test pending |
| Bad release | ECS startup failure and circuit breaker | ECS rolls back; CI detects unexpected serving revision | Missing-image and Python syntax fault previously demonstrated |
| Database connection exhaustion | Worker log metric filter and explicit PostgreSQL connection-limit errors | Escalate; inspect sessions/pooling, do not add DB clients by scaling workers | Three error variants and scale-suppression tests; live alarm test pending |
| Poison message | DLQ alarm; visible DLQ message | Investigate payload/consumer; controlled redrive after fix | Diagnosis unit test |
| Access denied | Collected application error | Repair least-privilege permission after investigation | Diagnosis unit test |
| Missing evidence | Collection-error markers | Never treat missing queue counts as healthy | Recovery tests |
| Workflow failure | Failed/timed-out/aborted execution alarms | Email operator; no recursive incident trigger | Terraform plan; live notification pending |
| Unknown | No deterministic rule matches | Export evidence to local investigator; human review | Local guardrail tests; real-model evaluation pending |

Recovery means two consecutive observations, 60 seconds apart, with the approved
worker count, completed rollout, and zero visible/in-flight messages in both queues.
Ten observations is the limit. This conservative criterion can escalate during
continuous traffic; it proves a drained demo workload, not an availability SLO.

For database exhaustion, inspect `pg_stat_activity` with an authorized database
operator. Identify connection leaks and long-lived idle transactions, fix the
client lifecycle/pooling, and only terminate a session after verifying its owner
and impact. Raising max_connections or restarting RDS is not an automatic fix.
See [AWS PostgreSQL troubleshooting](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/PostgreSQL.InitialTroubleshooting.html).
