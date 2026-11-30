from datetime import timedelta

from odoo import api, fields, models

from ..const import ENVIRONMENTS, INBOUND_SEED_MINUTES
from .l10n_do_ecf_client import DgiiError, extract_message

DIRECTORY_CACHE_HOURS = 24


class L10nDoEcfToken(models.Model):
    """R46, R64: cached bearer tokens per company, environment and service."""

    _name = "l10n_do_ecf.token"
    _description = "e-CF service token (server side only)"

    company_id = fields.Many2one("res.company", required=True, ondelete="cascade")
    environment = fields.Selection(ENVIRONMENTS, required=True)
    service_url = fields.Char(
        help="Empty for DGII; the authentication URL of the buyer otherwise."
    )
    token = fields.Char(required=True)
    expires_at = fields.Datetime(required=True)
    issued_at = fields.Datetime()


class L10nDoEcfDirectory(models.Model):
    """R63: DGII's directory of electronic receivers, cached for 24 hours."""

    _name = "l10n_do_ecf.directory"
    _description = "e-CF receiver directory cache"

    environment = fields.Selection(ENVIRONMENTS, required=True)
    rnc = fields.Char(required=True, index=True)
    listed = fields.Boolean()
    name = fields.Char()
    url_reception = fields.Char()
    url_approval = fields.Char()
    url_auth = fields.Char()
    fetched_at = fields.Datetime(required=True)

    @api.model
    def _lookup(self, company, environment, rnc, log=None):
        """R63: the directory entry of `rnc`, from the cache when it is younger
        than 24 hours, else from DGII with the company's token.

        :param log: optional callable(operation, url, status, body) that records
            the exchange (the e-CF document's exchange log, for instance).
        :raises DgiiError: for transport problems and unexpected answers.
        """
        Directory = self.sudo()
        now = fields.Datetime.now()
        cached = Directory.search(
            [("environment", "=", environment), ("rnc", "=", rnc)], limit=1
        )
        if cached and now - cached.fetched_at < timedelta(hours=DIRECTORY_CACHE_HOURS):
            return cached
        url = company._l10n_do_ecf_dgii_url(
            "consultadirectorio/api/consultas/obtenerdirectorioporrnc",
            environment=environment,
        )
        response = self.env["l10n_do_ecf.client"]._call(
            company, "GET", url, params={"RNC": rnc}, environment=environment
        )
        if log:
            log("directory", url, response.status_code, response.content)
        entry = None
        if response.status_code == 200:
            try:
                data = response.json()
            except ValueError as error:
                raise DgiiError(
                    self.env._("The directory answer is not JSON.")
                ) from error
            if isinstance(data, list):
                data = data[0] if data else None
            entry = (
                data if isinstance(data, dict) and data.get("urlRecepcion") else None
            )
        elif response.status_code != 404:
            raise DgiiError(
                self.env._(
                    "The directory query failed: %s", extract_message(response.content)
                ),
                status=response.status_code,
            )
        values = {
            "listed": bool(entry),
            "name": entry and entry.get("nombre"),
            "url_reception": entry and entry.get("urlRecepcion"),
            "url_approval": entry and entry.get("urlAceptacion"),
            "url_auth": entry and entry.get("urlOpcional"),
            "fetched_at": now,
        }
        if cached:
            cached.write(values)
            return cached
        return Directory.create({**values, "environment": environment, "rnc": rnc})


class L10nDoEcfSeed(models.Model):
    """R70: seeds issued by the inbound authentication service, and their tokens."""

    _name = "l10n_do_ecf.seed"
    _description = "e-CF inbound authentication seed"

    company_id = fields.Many2one("res.company", ondelete="cascade")
    value = fields.Char(required=True, index=True)
    issued_at = fields.Datetime(required=True, index=True)
    xml = fields.Text()
    used = fields.Boolean()
    token = fields.Char(index=True)
    token_expires_at = fields.Datetime()
    # Issue #11: seeds per client IP and minute are capped.
    client_ip = fields.Char(index=True)
    # R70a: the token only posts documents signed by this certificate.
    certificate_fingerprint = fields.Char(string="Certificate SHA-256")

    @api.model
    def _cron_delete_expired(self):
        """Issue #11: delete seeds that can no longer be validated (older than
        R70's 5 minutes, no token) and tokens past their expiry."""
        now = fields.Datetime.now()
        self.search(
            [
                "|",
                "&",
                ("token", "=", False),
                ("issued_at", "<", now - timedelta(minutes=INBOUND_SEED_MINUTES)),
                "&",
                ("token", "!=", False),
                ("token_expires_at", "<", now),
            ]
        ).unlink()
