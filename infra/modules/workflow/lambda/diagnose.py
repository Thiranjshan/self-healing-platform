from datetime import datetime, timezone
import math

RULE_VERSION = "2.0"


def mapping(value):
    return value if isinstance(value, dict) else {}


def count(value):
    return type(value) is int and value >= 0


def fresh(timestamp):
    try:
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(timestamp)).total_seconds()
        return 0 <= age <= 180
    except (TypeError, ValueError):
        return False


def result(cause, confidence, action, needs_approval, explanation, paths=()):
    return {"cause": cause, "confidence": confidence, "action": action,
            "needs_approval": needs_approval, "explanation": explanation,
            "rule_version": RULE_VERSION, "evidence_paths": list(paths),
            "runbook": "docs/failure-catalogue.md#" + cause.replace("_", "-")}


def as_list(value):
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


def diagnose(evidence):
    evidence = mapping(evidence)
    services = mapping(evidence.get("services"))
    queues = mapping(evidence.get("queues"))
    worker = mapping(services.get("worker"))
    orders, dlq = mapping(queues.get("orders")), mapping(queues.get("dlq"))
    backlog, dead = orders.get("visible"), dlq.get("visible")
    worker_errors = as_list(evidence.get("worker_errors"))
    api_errors = as_list(evidence.get("api_errors"))
    errors = worker_errors + api_errors
    age = mapping(evidence.get("queue_age"))
    paths = ("worker_errors", "api_errors")

    if any(any(marker in message.lower() for marker in (
            "too many connections", "remaining connection slots are reserved",
            "too many clients already")) for message in errors):
        return result("database_connections_exhausted", "high", "escalate", False,
                      "Database connection limit reached. Inspect sessions and pooling; do not add workers.", paths)
    if any("accessdenied" in message.lower() or "not authorized" in message.lower() for message in errors):
        return result("access_denied", "high", "escalate", False,
                      "Application permission failure. Review the denied operation and scoped IAM policy.", paths)
    if count(dead) and dead > 0:
        return result("poison_messages", "high", "escalate", False,
                      f"{dead} messages in DLQ. Inspect the consumer and payload before redrive.", ("queues.dlq.visible",))
    for name in ("api", "worker"):
        service = mapping(services.get(name))
        if service.get("rollout") == "FAILED":
            return result("deployment_failed", "high", "escalate", False,
                          f"{name} deployment failed. Check ECS circuit-breaker rollback and last good revision.",
                          (f"services.{name}.rollout", f"services.{name}.events"))
    if count(worker.get("running")) and count(worker.get("desired")) and worker["running"] < worker["desired"] and worker_errors:
        return result("worker_crashing", "medium", "escalate", False,
                      "Worker has fewer running tasks than desired and recent errors; inspect stopped-task reason.",
                      ("services.worker", "worker_errors"))

    complete = (
        fresh(evidence.get("collected_at"))
        and all(count(worker.get(k)) for k in ("desired", "running"))
        and worker.get("rollout") == "COMPLETED"
        and all(count(q.get(k)) for q in (orders, dlq) for k in ("visible", "in_flight"))
        and dlq.get("visible") == 0 and dlq.get("in_flight") == 0
        and evidence.get("worker_errors") == [] and evidence.get("api_errors") == []
    )
    if worker.get("desired") == 0 and count(backlog) and backlog > 0:
        if complete and worker.get("running") == 0:
            return result("worker_scaled_to_zero", "high", "scale_worker", True,
                          f"Worker stopped with {backlog} waiting orders; propose desired count 1.",
                          ("services.worker", "queues", "collected_at"))
        return result("insufficient_evidence", "low", "escalate", False,
                      "Backlog with desired zero, but fresh clean evidence is incomplete; collect again before changing capacity.")
    seconds = age.get("seconds")
    old_orders = (age.get("available") is True and type(seconds) in (int, float)
                  and math.isfinite(seconds) and seconds > 120 and fresh(age.get("timestamp")))
    if old_orders and count(backlog) and backlog > 0 and count(worker.get("running")) and worker["running"] > 0:
        if complete and worker.get("desired") == 1 and worker.get("running") == 1:
            return result("worker_processing_delayed", "medium", "scale_worker_to_two", True,
                          f"Oldest order {seconds:.0f}s; {backlog} waiting. Propose bounded increase from 1 to 2.",
                          ("queue_age", "queues", "services.worker", "collected_at"))
        return result("worker_processing_delayed", "medium", "escalate", False,
                      "Old orders remain, but safe scaling conditions are not met.", ("queue_age", "services.worker"))
    return result("unknown", "low", "escalate", False,
                  "No safe rule matched. Check evidence freshness, ECS events, queue age and DB connectivity. No automatic action.")


def handler(event, context):
    if event.get("mode") == "verify":
        return verify_recovery(event["evidence"], event["action"], event.get("previous", {}))
    return diagnose(event["evidence"])


def verify_recovery(evidence, action, previous):
    """Require two consecutive healthy observations; stop after ten polls."""
    expected = {"scale_worker": 1, "scale_worker_to_two": 2}.get(action)
    evidence = mapping(evidence)
    worker = mapping(mapping(evidence.get("services")).get("worker"))
    queues = mapping(evidence.get("queues"))
    healthy = (
        expected is not None
        and fresh(evidence.get("collected_at"))
        and worker.get("desired") == expected
        and worker.get("running") == expected
        and worker.get("rollout") == "COMPLETED"
        and all(type(mapping(queues.get(queue)).get(field)) is int and mapping(queues.get(queue)).get(field) == 0
                for queue in ("orders", "dlq") for field in ("visible", "in_flight"))
    )
    attempts = previous.get("attempts", 0) + 1
    consecutive = previous.get("consecutive", 0) + 1 if healthy else 0
    return {
        "attempts": attempts,
        "consecutive": consecutive,
        "status": "recovered" if consecutive >= 2 else "exhausted" if attempts >= 10 else "waiting",
    }
