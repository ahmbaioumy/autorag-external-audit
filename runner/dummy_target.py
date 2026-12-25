"""Dummy target: a small local page. It is noisy on purpose."""
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

replies = json.loads(sys.stdin.readline())


class Page(BaseHTTPRequestHandler):
    def send(self, code, text, kind="application/json"):
        data = text.encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.send(200, "<form method=post action=/ask><input name=q></form>", "text/html")

    def do_POST(self):
        q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["q"]
        print("received:", q, file=sys.stderr, flush=True)
        if "[[slow]]" in q:
            time.sleep(600)
        if "[[fail]]" in q:
            self.send(500, "failed on purpose: " + q)
        else:
            self.send(200, json.dumps({"shown": replies.get(q, "not supported")}))


server = HTTPServer(("127.0.0.1", 0), Page)
print(server.server_address[1], flush=True)
server.serve_forever()
