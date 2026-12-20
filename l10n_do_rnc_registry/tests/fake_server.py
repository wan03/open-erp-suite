"""R82: a fake DGII download server on 127.0.0.1, started by the tests.

It serves fixture ZIPs with ETag and Last-Modified, answers 304 to matching
conditional requests, and can answer an error status, a redirect, a slow
body or an oversized body."""

import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

_logger = logging.getLogger(__name__)


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):  # keep the test log quiet
        pass

    def do_GET(self):  # noqa: N802 (http.server's name)
        server = self.server.fake
        server.requests.append({"path": self.path, "headers": dict(self.headers)})
        route = server.routes.get(self.path)
        if route is None:
            self._reply(404, b"")
            return
        status = route.get("status", 200)
        headers = {}
        if route.get("etag"):
            headers["ETag"] = route["etag"]
        if route.get("last_modified"):
            headers["Last-Modified"] = route["last_modified"]
        if status in (301, 302, 303, 307, 308):
            headers["Location"] = route["location"]
            self._reply(status, b"", headers)
            return
        if status == 200 and not route.get("ignore_conditional"):
            inm = self.headers.get("If-None-Match")
            ims = self.headers.get("If-Modified-Since")
            if (inm and inm == route.get("etag")) or (
                ims and not inm and ims == route.get("last_modified")
            ):
                self._reply(304, b"", headers)
                return
        body = route.get("body", b"")
        if route.get("size"):
            # An oversized body, sent in chunks without building it whole.
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(route["size"]))
            self.end_headers()
            sent, block = 0, b"\0" * 65536
            try:
                while sent < route["size"]:
                    piece = block[: route["size"] - sent]
                    self.wfile.write(piece)
                    sent += len(piece)
            except OSError as error:
                _logger.info("fake DGII server: client went away (%s)", error)
            return
        if route.get("delay"):
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body[:10])
                self.wfile.flush()
                time.sleep(route["delay"])
                self.wfile.write(body[10:])
            except OSError as error:
                _logger.info("fake DGII server: client went away (%s)", error)
            return
        self._reply(status, body, headers)

    def _reply(self, status, body, headers=None):
        self.send_response(status)
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            try:
                self.wfile.write(body)
            except OSError as error:
                _logger.info("fake DGII server: client went away (%s)", error)


class FakeDgiiServer:
    def __init__(self):
        self.routes = {}
        self.requests = []
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.httpd.daemon_threads = True
        self.httpd.fake = self
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def port(self):
        return self.httpd.server_address[1]

    def url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def start(self):
        self.thread.start()

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(5)

    def serve(self, path, body=b"", **route):
        self.routes[path] = dict(route, body=body)
