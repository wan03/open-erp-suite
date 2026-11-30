"""Protection of the public inbound services (spec R23-R29).

Every request to one of the four services goes through here: the checks made before
the body is read (rate limits, method, size), the answers (R26: fixed JSON texts for
every non-200 answer) and the request log line (R29). The rate-limit counts and the
log line use a cursor of their own, so that a refused request leaves no lock behind
and its log line survives a rollback of the request (R28).
"""

import io
import json
import logging
import secrets
import string
import time

from odoo import SUPERUSER_ID, api, fields
from odoo.http import Response, request

from ..const import ERROR_MESSAGES, SERVICE_METHODS, SIZE_LIMITS

_logger = logging.getLogger(__name__)

ENVIRON_KEY = "l10n_do_ecf_receiver.inbound"
REFERENCE_ALPHABET = string.ascii_uppercase + string.digits
REFERENCE_LENGTH = 12
READ_CHUNK = 64 * 1024


def new_reference():
    """R26: a random 12-character reference, also written to the log."""
    return "".join(secrets.choice(REFERENCE_ALPHABET) for _i in range(REFERENCE_LENGTH))


def start(service):
    """Remember the service, the start time and the reference of this request."""
    info = {
        "service": service,
        "started": time.monotonic(),
        "reference": new_reference(),
        "client_ip": request.httprequest.remote_addr or "",
        "logged": False,
    }
    request.httprequest.environ[ENVIRON_KEY] = info
    return info


def current():
    """The inbound information of the current request, or None."""
    if not request:
        return None
    return request.httprequest.environ.get(ENVIRON_KEY)


def with_own_cursor(function):
    """Run function(env) as superuser in a short transaction of its own (R28)."""
    with request.env.registry.cursor() as cr:
        return function(api.Environment(cr, SUPERUSER_ID, {}))


def check_before_body(info):
    """R23, R4, R25: the checks made before the body is read (steps 1 and 2 of R8).

    :returns: a refusal Response, or None when the request may go on.
    """
    service = info["service"]
    now = fields.Datetime.now()
    retry_after = with_own_cursor(
        lambda env: env["l10n_do_ecf.inbound_log"]._retry_after(
            service, info["client_ip"], now
        )
    )
    if retry_after:
        return answer(
            info,
            429,
            headers=[("Retry-After", str(retry_after))],
            internal_reason="rate limit",
        )
    method = SERVICE_METHODS.get(service)
    if method and request.httprequest.method != method:
        return answer(
            info,
            405,
            headers=[("Allow", method)],
            internal_reason=f"method {request.httprequest.method}",
        )
    limit = SIZE_LIMITS[service]
    length = request.httprequest.content_length
    if length and length > limit:
        return answer(info, 413, internal_reason=f"body of {length} bytes")
    if length is None and not read_unsized_body(limit):
        return answer(
            info, 413, internal_reason=f"body without length over {limit} bytes"
        )
    return None


def read_unsized_body(limit):
    """R25: a body without Content-Length (Transfer-Encoding: chunked) is read
    here, before Odoo or werkzeug parse anything, through a counter that stops
    at limit + 1 byte; werkzeug's own limit only applies to declared lengths.
    When the body fits, it is put back for the normal parsing.

    :returns: False when the body is over the limit.
    """
    # The WSGI environ itself (Odoo's request only exposes a filtered copy);
    # Community's own websocket code reaches it the same way.
    environ = request.httprequest._HTTPRequest__environ
    if not environ.get("wsgi.input_terminated"):
        # Without a length and without a terminated stream werkzeug reads
        # nothing at all.
        return True
    stream = environ["wsgi.input"]
    buffer = io.BytesIO()
    size = 0
    while size <= limit:
        data = stream.read(min(READ_CHUNK, limit + 1 - size))
        if not data:
            break
        buffer.write(data)
        size += len(data)
    if size > limit:
        return False
    buffer.seek(0)
    environ["wsgi.input"] = buffer
    return True


def error_body(status, reference):
    """R26: {"mensaje": "<fixed text>", "referencia": "<reference>"}."""
    return json.dumps(
        {"mensaje": ERROR_MESSAGES[status], "referencia": reference},
        ensure_ascii=False,
    ).encode("utf-8")


def answer(
    info,
    status,
    body=None,
    content_type=None,
    headers=None,
    **log_values,
):
    """Build the answer of an inbound request and write its log line (R29).

    Every non-200 answer gets the fixed JSON body of R26, whatever `body` says.
    """
    headers = list(headers or [])
    if status != 200:
        body = error_body(status, info["reference"])
        content_type = "application/json"
    headers.append(("Content-Type", content_type or "text/plain; charset=utf-8"))
    response = Response(body, status=status, headers=headers)
    finish(info, status, **log_values)
    return response


def finish(
    info,
    status,
    verdict=None,
    reason_code=None,
    company_id=None,
    encf=None,
    internal_reason=None,
):
    """R29: one log line per request, written once. Never the token, the
    Authorization header or the body."""
    if info["logged"]:
        return
    info["logged"] = True
    values = {
        "request_time": fields.Datetime.now(),
        "service": info["service"],
        "client_ip": info["client_ip"],
        "http_status": status,
        "verdict": verdict or False,
        "reason_code": reason_code or False,
        "company_id": company_id or False,
        "encf": encf or False,
        "duration_ms": int((time.monotonic() - info["started"]) * 1000),
        "reference": info["reference"],
        "internal_reason": internal_reason or False,
    }
    try:
        with_own_cursor(lambda env: env["l10n_do_ecf.inbound_log"].create(values))
    except Exception:
        # The answer matters more than its log line; the reference is in the
        # server log so that support can still find the request.
        _logger.exception(
            "Inbound e-CF request %s could not be logged", info["reference"]
        )
