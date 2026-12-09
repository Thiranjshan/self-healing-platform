import json
import os
import time

import boto3
import psycopg2

QUEUE_URL = os.environ["QUEUE_URL"]
sqs = boto3.client("sqs", region_name="ap-southeast-2")
POLL_DELAY_SECONDS = int(os.environ.get("POLL_DELAY_SECONDS", "0"))


def connect():
    return psycopg2.connect(
        host=os.environ["DB_HOST"],
        dbname=os.environ["DB_NAME"],
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        connect_timeout=5,
    )


db = connect()
with db, db.cursor() as cur:
    cur.execute(
        "CREATE TABLE IF NOT EXISTS orders "
        "(id TEXT PRIMARY KEY, item TEXT, created_at TIMESTAMPTZ DEFAULT now())"
    )
print("worker started", flush=True)

while True:
    while True:
    time.sleep(POLL_DELAY_SECONDS)

    resp = sqs.receive_message(
        QueueUrl=QUEUE_URL,
        MaxNumberOfMessages=5,
        WaitTimeSeconds=20,
    )
    resp = sqs.receive_message(
        QueueUrl=QUEUE_URL, MaxNumberOfMessages=5, WaitTimeSeconds=20
    )
    for msg in resp.get("Messages", []):
        try:
            order = json.loads(msg["Body"])
            with db, db.cursor() as cur:
                cur.execute(
                    "INSERT INTO orders (id, item) VALUES (%s, %s) "
                    "ON CONFLICT (id) DO NOTHING",
                    (order["orderId"], order["item"]),
                )
            sqs.delete_message(QueueUrl=QUEUE_URL, ReceiptHandle=msg["ReceiptHandle"])
            print(f"saved order {order['orderId']}", flush=True)
        except Exception as e:
            print(f"ERROR processing message: {e}", flush=True)
            try:
                db.close()
                db = connect()
            except Exception as e2:
                print(f"ERROR reconnecting: {e2}", flush=True)
                time.sleep(5)