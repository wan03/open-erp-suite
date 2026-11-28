"""A fake DGII and a fake supplier for the receiver's tests (spec R62).

It extends the issuer module's fake with DGII's status query of received e-CF
(`consultaestado`), DGII's commercial-approval reception and a supplier's
commercial-approval service, following the shapes of the spec's Integrations
section. Like the issuer's fake, it receives the real `requests.PreparedRequest`.
"""

from collections import deque
from urllib.parse import urlsplit

from odoo.addons.l10n_do_ecf.tests.fake_dgii import (
    BUYER_HOST,
    FakeDgii,
    make_response,
    parse_multipart,
)

SUPPLIER_HOST = BUYER_HOST  # the issuer fake's "other taxpayer"


class FakeReceiverServices(FakeDgii):
    def reset(self):
        result = super().reset()
        self.status_answers = deque()  # consultaestado answers, in order
        self.status_default = {"codigo": 1, "estado": "Aceptado"}
        self.dgii_approval_answers = deque()
        self.dgii_approvals = []  # (filename, bytes, headers)
        self.supplier_approvals = []  # (filename, bytes, headers)
        self.supplier_answer = (200, "OK")
        return result

    def _operation(self, host, path):
        if host == SUPPLIER_HOST and path.endswith("/fe/aprobacioncomercial/api/ecf"):
            return "buyer_approval"
        if path.endswith("/consultaestado/api/consultas/estado"):
            return "received_status"
        if path.endswith("/aprobacioncomercial/api/aprobacioncomercial"):
            return "dgii_approval"
        return super()._operation(host, path)

    def _received_status(self, request):
        answer = (
            self.status_answers.popleft()
            if self.status_answers
            else self.status_default
        )
        if isinstance(answer, tuple):
            return make_response(request, *answer)
        return make_response(request, 200, answer)

    def _dgii_approval(self, request):
        filename, _content_type, data = parse_multipart(request)["xml"]
        self.dgii_approvals.append((filename, data, dict(request.headers)))
        answer = (
            self.dgii_approval_answers.popleft()
            if self.dgii_approval_answers
            else {
                "mensaje": [],
                "estado": "Aprobacion comercial registrada",
                "codigo": "01",
            }
        )
        if isinstance(answer, tuple):
            return make_response(request, *answer)
        return make_response(request, 200, answer)

    def _buyer_approval(self, request):
        if self.buyer_requires_auth:
            header = request.headers.get("Authorization", "")
            if header[7:] not in self.buyer_tokens:
                return make_response(request, 401, b"", "text/plain")
        filename, _content_type, data = parse_multipart(request)["xml"]
        self.supplier_approvals.append((filename, data, dict(request.headers)))
        status, body = self.supplier_answer
        return make_response(request, status, body, "text/plain")

    def query_of(self, operation):
        """The raw query strings of the calls of an operation."""
        return [
            urlsplit(call["url"]).query
            for call in self.calls
            if call["operation"] == operation
        ]
