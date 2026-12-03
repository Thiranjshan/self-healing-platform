import os
import time

import boto3

ecs = boto3.client("ecs")
sqs = boto3.client("sqs")
logs = boto3.client("logs")

CLUSTER = os.environ["CLUSTER"]
LOG_GROUPS = {
    "api_errors": os.environ["API_LOG_GROUP"],
    "worker_errors": os.environ["WORKER_LOG_GROUP"],
}
QUEUES = {"orders": os.environ["QUEUE_URL"], "dlq": os.environ["DLQ_URL"]}


def services():
    resp = ecs.describe_services(cluster=CLUSTER, services=["api", "worker"])
    return {
        s["serviceName"]: {
            "running": s["runningCount"],
            "desired": s["desiredCount"],
            "rollout": s["deployments"][0].get("rolloutState"),
            "events": [e["message"][:200] for e in s["events"][:3]],
        }
        for s in resp["services"]
    }


def queues():
    out = {}
    for name, url in QUEUES.items():
        attrs = sqs.get_queue_attributes(
            QueueUrl=url,
            AttributeNames=[
                "ApproximateNumberOfMessages",
                "ApproximateNumberOfMessagesNotVisible",
            ],
        )["Attributes"]
        out[name] = {
            "visible": int(attrs["ApproximateNumberOfMessages"]),
            "in_flight": int(attrs["ApproximateNumberOfMessagesNotVisible"]),
        }
    return out


def errors(group):
    resp = logs.filter_log_events(
        logGroupName=group,
        startTime=int((time.time() - 900) * 1000),  # last 15 minutes
        filterPattern="?ERROR ?Exception ?AccessDenied",
        limit=10,
    )
    return [e["message"].strip()[:300] for e in resp["events"]]


def handler(event, context):
    result = {"alarm": event.get("alarm")}
    checks = {"services": services, "queues": queues}
    for key, group in LOG_GROUPS.items():
        checks[key] = lambda g=group: errors(g)

    for key, check in checks.items():
        try:
            result[key] = check()
        except Exception as e:  # one failed check must not stop the others
            result[key] = {"collect_error": str(e)[:200]}
    return result