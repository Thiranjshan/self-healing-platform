from diagnose import diagnose
from datetime import datetime, timezone

def now():
    return datetime.now(timezone.utc).isoformat()

OK = {
    "services": {"worker": {"running": 1, "desired": 1}},
    "queues": {"orders": {"visible": 0, "in_flight": 0}, "dlq": {"visible": 0, "in_flight": 0}},
    "api_errors": [],
    "worker_errors": [],
}


def ev(**changes):
    return {**OK, "collected_at": now(), **changes}


def test_dlq():
    e = ev(queues={"orders": {"visible": 0, "in_flight": 0}, "dlq": {"visible": 2}})
    assert diagnose(e)["cause"] == "poison_messages"


def test_worker_zero_with_backlog():
    e = ev(services={"worker": {"running": 0, "desired": 0, "rollout": "COMPLETED"}},
           queues={"orders": {"visible": 5, "in_flight": 0}, "dlq": {"visible": 0, "in_flight": 0}})
    assert diagnose(e)["cause"] == "worker_scaled_to_zero"


def test_worker_zero_without_backlog_is_unknown():
    e = ev(services={"worker": {"running": 0, "desired": 0, "rollout": "COMPLETED"}})
    assert diagnose(e)["cause"] == "unknown"


def test_worker_crashing_escalates():
    e = ev(services={"worker": {"running": 0, "desired": 1}},
           worker_errors=["ERROR boom"])
    r = diagnose(e)
    assert r["cause"] == "worker_crashing" and r["action"] == "escalate"


def test_access_denied():
    e = ev(api_errors=["ERROR AccessDenied sqs:SendMessage"])
    assert diagnose(e)["cause"] == "access_denied"


def test_failed_collection_is_not_evidence():
    e = ev(services={"worker": {"running": 0, "desired": 1}},
           worker_errors={"collect_error": "timeout"})
    assert diagnose(e)["cause"] == "unknown"

def delayed_orders(age):
    return ev(
        queues={"orders": {"visible": 5, "in_flight": 0}, "dlq": {"visible": 0, "in_flight": 0}},
        queue_age={**age, "timestamp": now()},
    )


def test_running_worker_with_old_orders_escalates():
    result = diagnose(delayed_orders({"available": True, "seconds": 180}))
    assert result["cause"] == "worker_processing_delayed"
    assert result["action"] == "escalate"
    assert result["needs_approval"] is False


def test_young_orders_do_not_trigger_delay_rule():
    result = diagnose(delayed_orders({"available": True, "seconds": 30}))
    assert result["cause"] == "unknown"


def test_unavailable_queue_age_is_not_delay_evidence():
    for age in (
        {"available": False, "reason": "no recent datapoints"},
        {"available": False, "reason": "latest datapoint is stale"},
        {"collect_error": "AccessDenied"},
    ):
        assert diagnose(delayed_orders(age))["cause"] == "unknown"

def slow_worker_evidence(count):
    return ev(
        services={
            "worker": {
                "running": count,
                "desired": count,
                "rollout": "COMPLETED",
            }
        },
        queues={"orders": {"visible": 50, "in_flight": 0}, "dlq": {"visible": 0, "in_flight": 0}},
        queue_age={"available": True, "seconds": 180, "timestamp": now()},
    )


def test_delayed_worker_proposes_two_with_approval():
    result = diagnose(slow_worker_evidence(1))
    assert result["action"] == "scale_worker_to_two"
    assert result["needs_approval"] is True


def test_delayed_worker_already_at_two_escalates():
    result = diagnose(slow_worker_evidence(2))
    assert result["action"] == "escalate"
    assert result["needs_approval"] is False