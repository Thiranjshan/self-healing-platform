# Live verification — 2026-12-17

Evidence supplied by the operator from GitHub Actions, AWS CLI and SNS emails.
Account: 211902758103. Region: ap-southeast-2. Environment: dev.

## Deployment and replay

The operator confirmed infrastructure apply, API deployment and worker deployment
jobs were green, both services were running, and `/health` returned healthy.
The SQS redrive task completed with 33 of 33 messages moved and no failure reason.
The worker logs contained 33 `saved order` entries between 01:05:02 and 01:05:27 UTC.
Both the source queue and DLQ subsequently reported zero visible and in-flight
messages. This verifies replay and consumer processing; database contents were not
independently queried.

## Approved recovery from zero workers

- Five test orders triggered `shp-dev-queue-backlog`, transitioning OK → ALARM
  at 01:20:55 UTC. The triggering metric datapoint was 5 at 01:18:00 UTC.
- The final SNS result was `RECOVERY CHECK PASSED`, action `scale_worker`.
- Final evidence collection: 01:24:26.981379 UTC.
- API: desired 2, running 2, rollout COMPLETED.
- Worker: desired 1, running 1, rollout COMPLETED.
- Orders queue and DLQ: visible 0, in-flight 0.
- Queue age: 0 seconds, datapoint timestamp 01:23:00 UTC.
- API and worker error lists: empty.
- The workflow reported two consecutive healthy observations.

Elapsed time from alarm transition to final evidence collection was approximately
3 minutes 32 seconds. This includes approval and startup/check delays; it is not a
measurement of autonomous remediation time alone. Execution ARN and intermediate
state timestamps were not supplied.

## Separate queue-age notification

`shp-dev-queue-age` produced cause `unknown`, confidence `low`, action `escalate`.
The deterministic fallback performed no automatic action. Its collected evidence
was not supplied, so the exact reason no specific rule matched is unverified.
This notification does not invalidate the successful backlog execution.

## Approved slow-worker recovery and cleanup

The operator deployed worker revision 7 with POLL_DELAY_SECONDS=10 and submitted
the slow-worker test workload. The queue-age workflow proposed scale_worker_to_two
and the operator approved. SNS reported RECOVERY CHECK PASSED with final evidence
collected at 03:54:36.548970 UTC: API 2/2, worker 2/2, both rollouts COMPLETED,
both queues empty (visible and in-flight), queue age zero, and no application errors.
The workflow confirmed two consecutive healthy checks.

The operator restored original worker revision 6 and desired count 1. The final
service response confirmed one PRIMARY deployment with rollout COMPLETED, running
1, desired 1, and steady-state event. ECS deployment ecs-svc/5920909245509087685
completed. Cleanup is confirmed. The CLI services-stable waiter returned earlier
than rollout completion because it checks deployment count and task counts;
rolloutState was explicitly checked afterward.

## Synthetic database alarm routing

A synthetic PostgreSQL connection-limit error was written to a dedicated worker
log stream. The database-connections alarm observed value 1 at 04:16:00 UTC and
entered ALARM at 04:17:37 UTC. Execution
`b9a0c047-d982-b931-42c6-4329beb55e75_66128594-f0a6-6463-453a-77098e8833fb`
completed SUCCEEDED. Its Notify input contained cause
`database_connections_exhausted`, confidence high, action escalate and
needs_approval false, with evidence paths worker_errors and api_errors.
The rule instructed inspection of sessions/pooling and did not add workers.
This proves log-filter, alarm, workflow and diagnosis routing; it does not prove
recovery from real database exhaustion. No real connection exhaustion was induced.

## Still to verify

External Gemini advice, workflow-failure notification,
and approval rejection/timeout paths for this release remain unverified. Production
configuration is not deployed, and production readiness is not claimed.
