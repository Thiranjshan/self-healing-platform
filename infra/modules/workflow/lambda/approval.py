import base64
import html
import json
import os
import secrets
import time
from urllib.parse import parse_qs

import boto3
from botocore.exceptions import ClientError


table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
sns = boto3.client("sns")
sfn = boto3.client("stepfunctions")


def page(status, body):
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "text/html; charset=utf-8",
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": (
                "default-src 'none'; form-action 'self'; "
                "frame-ancestors 'none'; base-uri 'none'"
            ),
        },
        "body": "<!doctype html><title>Incident approval</title>" + body,
    }


def request_approval(event):
    review_id = secrets.token_urlsafe(32)
    table.put_item(Item={
        "id": review_id,
        "token": event["token"],
        "alarm": event["alarm"],
        "cause": event["cause"],
        "action": event["action"],
        "expires_at": int(time.time()) + 900,
    })

    link = f"{event['review_url']}?id={review_id}"
    sns.publish(
        TopicArn=os.environ["TOPIC_ARN"],
        Subject="Approval needed for " + event["alarm"][:70],
        Message=(
            f"Alarm: {event['alarm']}\nCause: {event['cause']}\n"
            f"Proposed action: {event['action']}\n\nReview incident:\n{link}"
        ),
    )


def review(event):
    method = event["requestContext"]["http"]["method"]
    if method not in ("GET", "POST"):
        return page(405, "Use the link in the incident email.")

    review_id = (event.get("queryStringParameters") or {}).get("id", "")
    if len(review_id) != 43:
        return page(404, "Review link not found.")

    item = table.get_item(Key={"id": review_id}, ConsistentRead=True).get("Item")
    if not item or int(item["expires_at"]) <= time.time():
        return page(410, "This review link has expired or was already used.")

    if method == "GET":
        return page(200, (
            "<h1>Review incident</h1>"
            f"<p>Alarm: {html.escape(item['alarm'])}</p>"
            f"<p>Cause: {html.escape(item['cause'])}</p>"
            f"<p>Proposed action: {html.escape(item['action'])}</p>"
            '<form method="post">'
            '<button name="decision" value="approve">Approve</button> '
            '<button name="decision" value="reject">Reject</button>'
            "</form>"
        ))

    body = event.get("body") or ""
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body).decode("utf-8")
    decision = parse_qs(body).get("decision")
    if decision not in (["approve"], ["reject"]):
        return page(400, "Choose Approve or Reject.")

    approved = decision == ["approve"]
    try:
        sfn.send_task_success(
            taskToken=item["token"],
            output=json.dumps({"approved": approved}),
        )
    except ClientError as error:
        if error.response["Error"]["Code"] in (
            "InvalidToken", "TaskTimedOut", "TaskDoesNotExist"
        ):
            return page(410, "This execution is no longer waiting for a decision.")
        raise

    table.delete_item(Key={"id": review_id})
    return page(200, "Decision recorded: " + ("approved." if approved else "rejected."))


def handler(event, context):
    if "requestContext" in event:
        return review(event)
    request_approval(event)