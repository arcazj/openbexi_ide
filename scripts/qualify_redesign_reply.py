"""One-shot HTTP reply loss on an isolated test DSS network. No real target support."""

import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading

lost = threading.Event()
lock = threading.Lock()


class Relay(BaseHTTPRequestHandler):
    def forward(self):
        size = int(self.headers.get("Content-Length", "0"))
        peer = http.client.HTTPConnection("test-origin", 8085, timeout=2)
        try:
            peer.request(
                self.command,
                self.path,
                self.rfile.read(size) if size else None,
                {"Content-Type": "application/json"},
            )
            response = peer.getresponse()
            raw = response.read()
            if self.path == "/api/v1/commands" and response.status == 200:
                result = json.loads(raw)
                with lock:
                    if not lost.is_set() and result.get("outcome") == "SUCCEEDED":
                        lost.set()
                        print(
                            "Dropped after application",
                            result["operation_id"],
                            flush=True,
                        )
                        self.close_connection = True
                        return
            self.send_response(response.status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        finally:
            peer.close()

    do_GET = do_POST = forward

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8085), Relay).serve_forever()
