"""HTTP client for DGII's e-CF services and electronic buyers (spec R45-R52, R61-R64,
R72, R102). No test may reach DGII (R103): tests replace the transport."""

import json
import logging
import socket
import ssl
import threading
from datetime import datetime, timedelta

import requests
from requests.adapters import HTTPAdapter
from urllib3.exceptions import ConnectTimeoutError, MaxRetryError, NewConnectionError

from odoo import api, fields, models

from ..const import INBOUND_PATH_SEED, INBOUND_PATH_VALIDATE
from ..tools import xmldsig, xmltools

_logger = logging.getLogger(__name__)

TIMEOUT = 30  # R102
TOKEN_MARGIN = timedelta(minutes=5)  # R46

_SESSIONS = {}
_SESSIONS_LOCK = threading.Lock()


class DgiiError(Exception):
    """A DGII or buyer call that did not produce a usable answer.

    kind: 'unreachable' (the connection could not be opened, so nothing was sent),
    'timeout' (the request may have reached the service and the outcome is unknown:
    read timeout, dropped connection, HTTP 5xx, any other transport error after
    connecting; R52 applies), 'auth' (authentication refused) or 'error'.
    """

    def __init__(self, message, kind="error", status=None, body=None):
        super().__init__(message)
        self.message = message
        self.kind = kind
        self.status = status
        self.body = body


class _Tls12Adapter(HTTPAdapter):
    """R102: TLS 1.2 or later, with certificate verification."""

    def init_poolmanager(self, *args, **kwargs):
        context = ssl.create_default_context()
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        kwargs["ssl_context"] = context
        return super().init_poolmanager(*args, **kwargs)


# Errors requests raises before anything is sent (bad URL or headers).
_NOT_SENT_ERRORS = (
    requests.exceptions.InvalidURL,
    requests.exceptions.InvalidSchema,
    requests.exceptions.MissingSchema,
    requests.exceptions.InvalidHeader,
    requests.exceptions.URLRequired,
)


def is_connect_failure(error):
    """True only when the TCP connection could not be opened (issue #11 §4): name
    resolution, refused connection, or a timeout while connecting. Everything
    else may have happened after the request went out."""
    if isinstance(error, requests.exceptions.ConnectTimeout):
        return True
    seen = set()
    stack = [error]
    while stack:
        current = stack.pop()
        if current is None or id(current) in seen:
            continue
        seen.add(id(current))
        if isinstance(
            current,
            NewConnectionError
            | ConnectTimeoutError
            | socket.gaierror
            | ConnectionRefusedError,
        ):
            return True
        if isinstance(current, MaxRetryError):
            stack.append(current.reason)
        stack.extend(arg for arg in current.args if isinstance(arg, BaseException))
        stack.extend((current.__cause__, current.__context__))
    return False


def extract_message(body):
    """R49: DGII error bodies come as text, JSON or HTML; return a readable text."""
    if body is None:
        return ""
    text = body.decode("utf-8", "replace") if isinstance(body, bytes) else str(body)
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if isinstance(data, dict):
        messages = parse_messages(data)
        if messages:
            return "; ".join(messages)
        for key in ("mensaje", "message", "error", "estado", "title"):
            if data.get(key):
                return str(data[key])
    if "<html" in text.lower():
        try:
            from lxml import html

            return " ".join(html.fromstring(text).text_content().split())[:500]
        except Exception:  # pylint: disable=broad-except
            return text[:500]
    return text.strip()[:500]


def parse_messages(data):
    """Return DGII's `mensajes` (or `mensaje`) as 'code: text' strings."""
    if not isinstance(data, dict):
        return []
    raw = data.get("mensajes") or data.get("Mensajes") or data.get("mensaje") or []
    if isinstance(raw, str):
        return [raw]
    if isinstance(raw, dict):
        raw = [raw]
    messages = []
    for item in raw:
        if isinstance(item, dict):
            code = item.get("codigo", item.get("Codigo"))
            text = item.get("valor", item.get("Valor", item.get("mensaje", "")))
            messages.append(f"{code}: {text}" if code not in (None, "") else str(text))
        else:
            messages.append(str(item))
    return messages


def parse_dgii_datetime(value):
    """Parse DGII's UTC timestamps (yyyy-MM-ddTHH:mm:ssZ, optional fraction)."""
    if not value:
        return None
    text = str(value).strip().replace("Z", "").split(".")[0]
    text = text.split("+")[0]
    for pattern in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text, pattern)
        except ValueError:
            continue
    return None


class L10nDoEcfClient(models.AbstractModel):
    _name = "l10n_do_ecf.client"
    _description = "DGII e-CF web service client"

    # ------------------------------------------------------------------
    # Transport
    # ------------------------------------------------------------------

    @api.model
    def _get_session(self, company, environment):
        """R102: one persistent session per company and environment."""
        key = (self.env.cr.dbname, company.id, environment)
        with _SESSIONS_LOCK:
            session = _SESSIONS.get(key)
            if session is None:
                session = requests.Session()
                session.mount("https://", _Tls12Adapter())
                _SESSIONS[key] = session
        return session

    @api.model
    def _http(
        self, company, environment, method, url, token=None, files=None, params=None
    ):
        """Send one request; raise DgiiError for transport problems and HTTP 5xx.

        Only a failure to connect is 'unreachable' (nothing was sent). A timeout
        after connecting, a dropped connection, an HTTP 5xx or any other transport
        error is 'timeout': the service may have processed the request (R52).
        """
        if not url.lower().startswith("https://"):
            raise DgiiError(self.env._("Only HTTPS URLs are allowed: %s", url))
        headers = {"Accept": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        session = self._get_session(company, environment)
        try:
            response = session.request(
                method,
                url,
                headers=headers,
                files=files,
                params=params,
                timeout=TIMEOUT,
                allow_redirects=False,
            )
        except _NOT_SENT_ERRORS as error:
            raise DgiiError(
                self.env._(
                    "The call to %(url)s could not be made: %(error)s",
                    url=url,
                    error=error,
                ),
                "error",
            ) from error
        except requests.exceptions.RequestException as error:
            if is_connect_failure(error):
                raise DgiiError(
                    self.env._("DGII cannot be reached: %s", url), "unreachable"
                ) from error
            if isinstance(error, requests.exceptions.Timeout):
                message = self.env._("No answer from %s before the timeout.", url)
            elif isinstance(error, requests.exceptions.ConnectionError):
                message = self.env._(
                    "The connection to %s dropped before an answer.", url
                )
            else:
                message = self.env._(
                    "The call to %(url)s failed after it was sent: %(error)s",
                    url=url,
                    error=type(error).__name__,
                )
            raise DgiiError(message, "timeout") from error
        if response.status_code >= 500:
            # The service received the request; whether it processed it is unknown.
            raise DgiiError(
                self.env._(
                    "The service at %(url)s answered HTTP %(status)s: %(text)s",
                    url=url,
                    status=response.status_code,
                    text=extract_message(response.content),
                ),
                "timeout",
                response.status_code,
                response.content,
            )
        return response

    @api.model
    def _call(
        self, company, method, url, files=None, params=None, environment=None, auth=None
    ):
        """Authenticated call with one token renewal on HTTP 401 (R47).

        :param auth: None for DGII, or (seed URL, validation URL) of a buyer.
        """
        environment = environment or company.l10n_do_ecf_environment
        token = self._get_token_before_call(company, environment, auth=auth)
        response = self._http(company, environment, method, url, token, files, params)
        if response.status_code == 401:
            # The call was refused, not processed: renewing the token is safe.
            token = self._get_token_before_call(
                company, environment, auth=auth, force=True
            )
            response = self._http(
                company, environment, method, url, token, files, params
            )
            if response.status_code == 401:
                raise DgiiError(
                    self.env._("The service refused the authentication twice: %s", url),
                    "auth",
                    401,
                    response.content,
                )
        return response

    # ------------------------------------------------------------------
    # Authentication (R45, R46, R64)
    # ------------------------------------------------------------------

    @api.model
    def _auth_urls(self, company, environment, auth=None):
        if auth:
            return auth
        return (
            company._l10n_do_ecf_dgii_url(
                "autenticacion/api/autenticacion/semilla", environment=environment
            ),
            company._l10n_do_ecf_dgii_url(
                "autenticacion/api/autenticacion/validarsemilla",
                environment=environment,
            ),
        )

    @api.model
    def _get_token_before_call(self, company, environment, auth=None, force=False):
        """A token for a call that has not been made yet.

        Whatever goes wrong while authenticating, the call itself was not sent,
        so a transport problem here is 'unreachable' for the caller (no R52
        lookup is needed: DGII cannot have the document)."""
        try:
            return self._get_token(company, environment, auth=auth, force=force)
        except DgiiError as error:
            if error.kind == "timeout":
                error.kind = "unreachable"
            raise

    @api.model
    def _get_token(self, company, environment, auth=None, force=False):
        Token = self.env["l10n_do_ecf.token"].sudo()
        service_url = auth[0] if auth else False
        cached = Token.search(
            [
                ("company_id", "=", company.id),
                ("environment", "=", environment),
                ("service_url", "=", service_url),
            ],
            limit=1,
        )
        now = fields.Datetime.now()
        if cached and not force and cached.expires_at - TOKEN_MARGIN > now:
            return cached.token
        token, expires_at, issued_at = self._authenticate(company, environment, auth)
        values = {"token": token, "expires_at": expires_at, "issued_at": issued_at}
        if cached:
            cached.write(values)
        else:
            Token.create(
                {
                    **values,
                    "company_id": company.id,
                    "environment": environment,
                    "service_url": service_url,
                }
            )
        return token

    @api.model
    def _authenticate(self, company, environment, auth=None):
        seed_url, validate_url = self._auth_urls(company, environment, auth)
        response = self._http(company, environment, "GET", seed_url)
        if response.status_code != 200:
            raise DgiiError(
                self.env._(
                    "The seed could not be obtained: %s",
                    extract_message(response.content),
                ),
                "auth",
                response.status_code,
                response.content,
            )
        try:
            seed = xmltools.parse(response.content)
        except Exception as error:
            raise DgiiError(
                self.env._("The seed is not valid XML."), "error"
            ) from error
        signed, _value = self._sign_xml(company, seed)
        files = {"xml": ("semilla.xml", signed, "text/xml")}
        response = self._http(company, environment, "POST", validate_url, files=files)
        if response.status_code == 400:
            raise DgiiError(
                self.env._(
                    "DGII refused the signed seed: %s\nCheck in DGII's Oficina Virtual "
                    "that the certificate holder is delegated for this RNC.",
                    extract_message(response.content),
                ),
                "auth",
                400,
                response.content,
            )
        try:
            data = response.json()
        except ValueError:
            data = {}
        if response.status_code != 200 or not data.get("token"):
            raise DgiiError(
                self.env._(
                    "No token was issued: %s", extract_message(response.content)
                ),
                "auth",
                response.status_code,
                response.content,
            )
        now = fields.Datetime.now()
        expires_at = parse_dgii_datetime(data.get("expira")) or now + timedelta(hours=1)
        issued_at = parse_dgii_datetime(data.get("expedido")) or now
        return data["token"], expires_at, issued_at

    @api.model
    def _sign_xml(self, company, root, before_digest=None):
        """Sign any DGII document with the company certificate (R44).

        Returns (signed bytes, SignatureValue text)."""
        # Invoicing users sign without reading the certificate themselves (R100).
        certificate = company.sudo()._l10n_do_ecf_check_certificate()
        return xmldsig.sign(
            root,
            lambda message: certificate._sign(message, formatting="base64"),
            certificate._get_der_certificate_bytes(formatting="base64"),
            before_digest=before_digest,
        )

    # ------------------------------------------------------------------
    # Buyer services (R64)
    # ------------------------------------------------------------------

    @api.model
    def _join_url(self, base, path):
        """R64: join with exactly one slash."""
        return f"{(base or '').rstrip('/')}/{path.lstrip('/')}"

    @api.model
    def _buyer_auth(self, url_auth):
        if not url_auth:
            return None
        return (
            self._join_url(url_auth, INBOUND_PATH_SEED),
            self._join_url(url_auth, INBOUND_PATH_VALIDATE),
        )
