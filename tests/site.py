"""Small loopback-only HTTP fixture for Chromium integration checks."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from core import ROOT


class FixtureHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/slow":
            from time import sleep
            self.send_response(200)
            self.send_header("Content-Type","application/octet-stream")
            self.send_header("Content-Length",str(65536*120))
            self.end_headers()
            try:
                for _ in range(120):
                    self.wfile.write(bytes(65536))
                    sleep(.05)
            except ConnectionError:
                pass
            return
        if self.path == "/favicon.ico":
            body = (ROOT / "assets/logos/gx.png").read_bytes()
            mime = "image/png"
        else:
            title = "First" if self.path == "/" else "Second"
            body = f"""<!doctype html><title>{title}</title>
            <link rel="icon" href="/favicon.ico">
            <a href="/second">Next</a>
            <a target="_blank" href="/">Popup</a>
            <script>document.title += ' page'</script>""".encode()
            mime = "text/html"
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except ConnectionError:
            # Navigating away cancels outstanding favicon requests.
            return

    def log_message(self, *args):
        pass


@contextmanager
def site():
    with ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/"
        finally:
            server.shutdown()
            worker.join()
