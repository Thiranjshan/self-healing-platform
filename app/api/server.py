import json
import os
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import boto3

QUEUE_URL = os.environ["QUEUE_URL"]
sqs = boto3.client("sqs", region_name="ap-southeast-2")


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def do_GET(self):
        if self.path in ("/", "/health"):
            self.reply(200, {"status": "healthy"})
        else:
            self.reply(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/orders":
            return self.reply(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length", 0))
            order = json.loads(self.rfile.read(length))
            if "item" not in order:
                return self.reply(400, {"error": "item is required"})
        except ValueError:
            return self.reply(400, {"error": "invalid JSON"})

        order["orderId"] = str(uuid.uuid4())
        try:
            sqs.send_message(QueueUrl=QUEUE_URL, MessageBody=json.dumps(order))
        except Exception as e:
            print(f"ERROR sending order: {e}", flush=True)
            return self.reply(500, {"error": "could not queue order"})

        print(f"queued order {order['orderId']}", flush=True)
        self.reply(202, {"orderId": order["orderId"], "status": "queued"})


ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()