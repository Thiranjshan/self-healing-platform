from diagnose import diagnose

OK = {
    "services": {"worker": {"running": 1, "desired": 1}},
    "queues": {"orders": {"visible": 0}, "dlq": {"visible": 0}},
    "api_errors": [],
    "worker_errors": [],
}


def ev(**changes):
    return {**OK, **changes}


def test_dlq():
    e = ev(queues={"orders": {"visible": 0}, "dlq": {"visible": 2}})
    assert diagnose(e)["cause"] == "poison_messages"


def test_worker_zero_with_backlog():
    e = ev(services={"worker": {"running": 0, "desired": 0}},
           queues={"orders": {"visible": 5}, "dlq": {"visible": 0}})
    assert diagnose(e)["cause"] == "worker_scaled_to_zero"


def test_worker_zero_without_backlog_is_unknown():
    e = ev(services={"worker": {"running": 0, "desired": 0}})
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