"""A small HTTPS and JSON-RPC client for the CI scripts (smoke-test, backup-probe).

It sends the host name of the URL (SNI and Host header) to a chosen address, as
`curl --resolve` does, and keeps Odoo's session cookie.
"""

import http.client
import json
import socket
import ssl
from urllib.parse import urlsplit

TIMEOUT = 60


class Client:
    """HTTP(S) to one host name at one address."""

    def __init__(self, url, resolve, cacert):
        parts = urlsplit(url)
        self.host = parts.hostname
        self.address = resolve
        self.context = ssl.create_default_context(cafile=cacert)
        self.cookie = None

    def _connection(self, https=True):
        if not https:
            return http.client.HTTPConnection(self.address, 80, timeout=TIMEOUT)
        connection = http.client.HTTPSConnection(
            self.address, 443, timeout=TIMEOUT, context=self.context
        )
        host, context = self.host, self.context

        def connect():
            sock = socket.create_connection((connection.host, connection.port), TIMEOUT)
            connection.sock = context.wrap_socket(sock, server_hostname=host)

        connection.connect = connect
        return connection

    def request(self, method, path, body=None, headers=None, https=True):
        connection = self._connection(https)
        headers = dict(headers or {})
        headers["Host"] = self.host
        if self.cookie:
            headers["Cookie"] = f"session_id={self.cookie}"
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        data = b"" if response.status == 101 else response.read()
        for name, value in response.getheaders():
            if name.lower() == "set-cookie" and value.startswith("session_id="):
                self.cookie = value.split(";", 1)[0].split("=", 1)[1]
        connection.close()
        return response.status, dict(response.getheaders()), data

    def json(self, path):
        status, _headers, data = self.request("GET", path)
        try:
            return status, json.loads(data)
        except ValueError:
            return status, None

    def rpc(self, path, params):
        body = json.dumps(
            {"jsonrpc": "2.0", "method": "call", "params": params, "id": 1}
        )
        status, _headers, data = self.request(
            "POST", path, body=body, headers={"Content-Type": "application/json"}
        )
        try:
            return status, json.loads(data)
        except ValueError:
            return status, None
