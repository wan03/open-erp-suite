from odoo import fields, models

from ..const import ENVIRONMENTS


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


class L10nDoEcfSeed(models.Model):
    """R70: seeds issued by the inbound authentication service, and their tokens."""

    _name = "l10n_do_ecf.seed"
    _description = "e-CF inbound authentication seed"

    company_id = fields.Many2one("res.company", required=True, ondelete="cascade")
    value = fields.Char(required=True, index=True)
    issued_at = fields.Datetime(required=True)
    xml = fields.Text()
    used = fields.Boolean()
    token = fields.Char(index=True)
    token_expires_at = fields.Datetime()
