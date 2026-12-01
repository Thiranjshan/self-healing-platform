import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        ok = self.path in ("/", "/health")
        self.send_response(200 if ok else 404)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"status": "healthy" if ok else "not found"}).encode())


ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()