"""Loopback-only, dependency-free HTTP frontend for the local PyTorch model."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
import json
import threading
import webbrowser
from .analysis import AnalysisService

STATIC = Path(__file__).with_name("static")
ASSETS = {"/": ("index.html", "text/html; charset=utf-8"),
          "/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/node.js": ("node.js", "text/javascript; charset=utf-8"),
          "/player.js": ("player.js", "text/javascript; charset=utf-8"),
          "/history.js": ("history.js", "text/javascript; charset=utf-8"),
          "/styles.css": ("styles.css", "text/css; charset=utf-8"),
          "/supernit-academy-logo.jpg": ("supernit-academy-logo.jpg", "image/jpeg")}


def make_handler(service, lock):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, message, *args):
            if len(args) < 2 or str(args[1]) not in ("200", "304"):
                super().log_message(message, *args)

        def send(self, status, data, content_type="application/json; charset=utf-8"):
            body = json.dumps(data, allow_nan=False).encode() if isinstance(data, dict) else data
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(body)

        def valid_origin(self):
            port = self.server.server_port
            allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}
            origin = self.headers.get("Origin")
            return self.headers.get("Host") in allowed and (origin is None or origin in {f"http://{host}" for host in allowed})

        def do_GET(self):
            if not self.valid_origin():
                return self.send(403, {"error": "Use the local SUPERNIT Academy address"})
            path = urlsplit(self.path).path
            if path == "/api/health":
                return self.send(200, {"ready": True, "name": "SUPERNIT Academy", "version": "0.3.0",
                                       "model": service.checkpoint.name, "trained_stack_bb": service.trained_stack_bb,
                                       "starts_preflop": service.starts_preflop,
                                       "training_coverage": service.training_coverage})
            if path not in ASSETS:
                return self.send(404, {"error": "Not found"})
            filename, mime = ASSETS[path]
            self.send(200, (STATIC / filename).read_bytes(), mime)

        def do_POST(self):
            if not self.valid_origin():
                return self.send(403, {"error": "Use the local SUPERNIT Academy address"})
            path = urlsplit(self.path).path
            if path not in ("/api/analyze", "/api/compare"):
                return self.send(404, {"error": "Not found"})
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                return self.send(415, {"error": "Send the spot as application/json"})
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 16384:
                    return self.send(413, {"error": "Invalid request size"})
                payload = json.loads(self.rfile.read(length))
            except (ValueError, UnicodeDecodeError, RecursionError):
                return self.send(400, {"error": "Invalid JSON request"})
            if not lock.acquire(blocking=False):
                return self.send(409, {"error": "An analysis is already running; try again shortly"})
            try:
                result = (service.compare if path == "/api/compare" else service.analyze)(payload)
                self.send(200, result)
            except ValueError as error:
                self.send(400, {"error": str(error)})
            except Exception:
                self.send(500, {"error": "Analysis failed. Check the server terminal for details"})
                import traceback
                traceback.print_exc()
            finally:
                lock.release()
    return Handler


def serve(port=8765, open_browser=True):
    if not 1 <= port <= 65535:
        raise ValueError("Port must be between 1 and 65535")
    service = AnalysisService()
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(service, threading.Lock()))
    server.daemon_threads = True
    url = f"http://127.0.0.1:{server.server_port}"
    print(f"SUPERNIT Academy: {url}\nModel loaded. Press Ctrl+C to stop.", flush=True)
    if open_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
