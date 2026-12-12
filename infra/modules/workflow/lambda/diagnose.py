def result(cause, confidence, action, needs_approval, explanation):
    return {
        "cause": cause,
        "confidence": confidence,
        "action": action,
        "needs_approval": needs_approval,
        "explanation": explanation,
    }


def as_list(value):
    """A failed check returns a dict, not a list: treat that as 'no data'."""
    return value if isinstance(value, list) else []


def diagnose(evidence):
    services = evidence.get("services", {})
    queues = evidence.get("queues", {})
    worker = services.get("worker", {})
    dlq_visible = queues.get("dlq", {}).get("visible", 0)
    backlog = queues.get("orders", {}).get("visible", 0)
    worker_errors = as_list(evidence.get("worker_errors"))
    denied = [l for l in as_list(evidence.get("api_errors")) if "AccessDenied" in l]
    age = evidence.get("queue_age", {})

    database_errors = [
        message for message in worker_errors + as_list(evidence.get("api_errors"))
        if any(marker in message.lower() for marker in (
            "too many connections", "remaining connection slots are reserved",
            "too many clients already",
        ))
    ]
    if database_errors:
        return result("database_connections_exhausted", "high", "escalate", False,
                      "Database connection limit reached; inspect sessions and connection "
                      "pooling before scaling workers. Evidence: " + database_errors[0])


    if dlq_visible > 0:
        return result("poison_messages", "high", "escalate", False,
                      f"{dlq_visible} message(s) in the DLQ")

    if worker.get("desired") == 0 and backlog > 0:
        return result("worker_scaled_to_zero", "high", "scale_worker", True,
                      f"worker desired is 0 and {backlog} orders are waiting")

    if worker.get("running", 0) < worker.get("desired", 0) and worker_errors:
        return result("worker_crashing", "medium", "escalate", False,
                      f"worker running {worker.get('running', 0)} < desired "
                      f"{worker.get('desired', 0)}; last error: {worker_errors[0]}")

    if denied:
        return result("access_denied", "high", "escalate", False,
                      f"permission problem: {denied[0]}")

    if (
        age.get("available") is True
        and age["seconds"] > 120
        and backlog > 0
        and worker.get("desired", 0) > 0
        and worker.get("running", 0) >= worker.get("desired", 0)
    ):
        explanation = (
            f"oldest queued order is {age['seconds']:.0f}s old, "
            f"{backlog} orders are waiting, and "
            f"{worker['running']} worker task(s) are running"
        )

        can_scale = (
            worker.get("desired") == 1
            and worker.get("running") == 1
            and worker.get("rollout") == "COMPLETED"
            and evidence.get("worker_errors") == []
            and evidence.get("api_errors") == []
            and queues.get("dlq", {}).get("visible") == 0
        )

        if can_scale:
            return result(
                "worker_processing_delayed",
                "medium",
                "scale_worker_to_two",
                True,
                explanation + "; propose increasing worker desired count to 2",
            )

        return result(
            "worker_processing_delayed",
            "medium",
            "escalate",
            False,
            explanation + "; scaling conditions are not met",
        )
    return result("unknown", "low", "escalate", False, "no rule matched")


def handler(event, context):
    if event.get("mode") == "verify":
        return verify_recovery(event["evidence"], event["action"], event.get("previous", {}))
    return diagnose(event["evidence"])


def verify_recovery(evidence, action, previous):
    """Require two consecutive healthy observations; stop after ten polls."""
    expected = {"scale_worker": 1, "scale_worker_to_two": 2}.get(action)
    worker = evidence.get("services", {}).get("worker", {})
    queues = evidence.get("queues", {})
    healthy = (
        expected is not None
        and worker.get("desired") == expected
        and worker.get("running") == expected
        and worker.get("rollout") == "COMPLETED"
        and all(queues.get(queue, {}).get(field) == 0
                for queue in ("orders", "dlq") for field in ("visible", "in_flight"))
    )
    attempts = previous.get("attempts", 0) + 1
    consecutive = previous.get("consecutive", 0) + 1 if healthy else 0
    return {
        "attempts": attempts,
        "consecutive": consecutive,
        "status": "recovered" if consecutive >= 2 else "exhausted" if attempts >= 10 else "waiting",
    }
