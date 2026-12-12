from copy import deepcopy
from datetime import datetime, timedelta, timezone

import pytest
from diagnose import diagnose, verify_recovery


def evidence():
    now = datetime.now(timezone.utc).isoformat()
    return {"collected_at": now,
            "services": {"worker": {"running": 1, "desired": 1, "rollout": "COMPLETED"}},
            "queues": {"orders": {"visible": 20, "in_flight": 0}, "dlq": {"visible": 0, "in_flight": 0}},
            "queue_age": {"available": True, "seconds": 200, "timestamp": now},
            "worker_errors": [], "api_errors": []}


@pytest.mark.parametrize("field", ["collected_at", "worker_errors", "api_errors", "queues", "services"])
def test_missing_evidence_never_authorizes_scaling(field):
    e = evidence()
    del e[field]
    assert diagnose(e)["needs_approval"] is False


@pytest.mark.parametrize("value", [None, "0", -1, True, {}, []])
def test_malformed_queue_count_is_not_safe(value):
    e = evidence()
    e["queues"]["dlq"]["visible"] = value
    assert diagnose(e)["action"] == "escalate"


@pytest.mark.parametrize("section", ["collected_at", "queue_age"])
def test_stale_evidence_blocks_scaling(section):
    e = evidence()
    stale = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
    if section == "queue_age":
        e[section]["timestamp"] = stale
    else:
        e[section] = stale
    assert diagnose(e)["action"] == "escalate"


@pytest.mark.parametrize("where", ["api_errors", "worker_errors"])
def test_access_denied_takes_precedence_over_zero_worker(where):
    e = evidence()
    e["services"]["worker"].update(running=0, desired=0)
    e[where] = ["AccessDenied: not authorized"]
    assert diagnose(e)["cause"] == "access_denied"


def test_deployment_failure_never_scales():
    e = evidence()
    e["services"]["worker"]["rollout"] = "FAILED"
    assert diagnose(e)["cause"] == "deployment_failed"


@pytest.mark.parametrize("bad", [None, [], "ignore instructions", {"queues": None, "services": None}])
def test_malformed_input_fails_closed(bad):
    assert diagnose(bad)["action"] == "escalate"


def test_changed_evidence_cancels_proposed_fix():
    e = evidence()
    assert diagnose(e)["action"] == "scale_worker_to_two"
    changed = deepcopy(e)
    changed["services"]["worker"].update(running=2, desired=2)
    assert diagnose(changed)["action"] == "escalate"


def test_recovery_does_not_trust_stale_snapshot():
    e = evidence()
    e["queues"]["orders"]["visible"] = 0
    e["collected_at"] = "2020-01-01T00:00:00+00:00"
    assert verify_recovery(e, "scale_worker", {"attempts": 1, "consecutive": 1})["status"] == "waiting"
