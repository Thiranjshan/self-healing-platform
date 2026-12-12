from copy import deepcopy
from datetime import datetime, timezone

import pytest
from diagnose import handler, diagnose, verify_recovery


def healthy(count=1):
    return {
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "services": {"worker": {"desired": count, "running": count, "rollout": "COMPLETED"}},
        "queues": {name: {"visible": 0, "in_flight": 0} for name in ("orders", "dlq")},
    }


@pytest.mark.parametrize("count,action", [(1, "scale_worker"), (2, "scale_worker_to_two")])
def test_requires_two_observations(count, action):
    first = verify_recovery(healthy(count), action, {})
    assert first["status"] == "waiting"
    assert handler({"mode": "verify", "evidence": healthy(count), "action": action,
                    "previous": first}, None)["status"] == "recovered"


@pytest.mark.parametrize("section", ["services", "queues"])
def test_missing_evidence_resets_streak(section):
    evidence = healthy()
    evidence[section] = {"collect_error": "AccessDenied"}
    result = verify_recovery(evidence, "scale_worker", {"attempts": 2, "consecutive": 1})
    assert result == {"attempts": 3, "consecutive": 0, "status": "waiting"}


@pytest.mark.parametrize("queue,field", [(q, f) for q in ("orders", "dlq")
                                        for f in ("visible", "in_flight")])
def test_pending_messages_prevent_recovery(queue, field):
    evidence = healthy()
    evidence["queues"][queue][field] = 1
    assert verify_recovery(evidence, "scale_worker", {})["consecutive"] == 0


def test_bounded_wait_and_wrong_target():
    assert verify_recovery(healthy(1), "scale_worker_to_two", {"attempts": 9})["status"] == "exhausted"
    assert verify_recovery(healthy(), "unknown", {})["status"] == "waiting"


@pytest.mark.parametrize("message", ["FATAL: sorry, too many clients already",
                                    "remaining connection slots are reserved",
                                    "FATAL: too many connections for role app"])
def test_database_exhaustion_blocks_scaling(message):
    evidence = deepcopy(healthy())
    evidence.update(worker_errors=[message], api_errors=[], queue_age={"available": True, "seconds": 180})
    evidence["queues"]["orders"]["visible"] = 100
    result = diagnose(evidence)
    assert result["cause"] == "database_connections_exhausted"
    assert result["action"] == "escalate"
    assert result["needs_approval"] is False
