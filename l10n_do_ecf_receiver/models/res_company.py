import ipaddress
from urllib.parse import urlsplit

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import config

from odoo.addons.l10n_do_dgii_formats.const import EXPENSE_TYPES

from ..const import DEFAULT_EXPENSE_TYPE


class ResCompany(models.Model):
    _inherit = "res.company"

    # R1, R2 (our design)
    l10n_do_ecf_rcv_enabled = fields.Boolean(
        string="Receive e-CF from suppliers",
        help="Publish the reception service, answer suppliers with a signed "
        "receipt and turn each received e-CF into a draft vendor bill.",
    )
    l10n_do_ecf_rcv_journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Journal for received e-CF",
        domain="[('company_id', '=', id), ('type', '=', 'purchase')]",
        help="Purchase journal in which the draft bills of received e-CF are created.",
    )
    l10n_do_ecf_rcv_responsible_id = fields.Many2one(
        comodel_name="res.users",
        string="Responsible for received e-CF",
        help="Gets the review activities of received e-CF bills.",
    )
    # R2, R65.2 (our design): the expense type a bill of a received e-CF
    # proposes when the 606 computation gives none.
    l10n_do_ecf_rcv_expense_type = fields.Selection(
        EXPENSE_TYPES,
        string="Default expense type for received e-CF",
        default=DEFAULT_EXPENSE_TYPE,
        help="Proposed on bills of received e-CF when no product, product "
        "category, account or supplier gives an expense type for the 606.",
    )
    l10n_do_ecf_rcv_tax_map_ids = fields.One2many(
        "l10n_do_ecf.received.tax_map", "company_id", string="Received e-CF taxes"
    )
    l10n_do_ecf_rcv_proxy_warning = fields.Char(
        compute="_compute_l10n_do_ecf_rcv_proxy_warning"
    )

    @api.depends("l10n_do_ecf_rcv_enabled", "l10n_do_ecf_public_base_url")
    def _compute_l10n_do_ecf_rcv_proxy_warning(self):
        """R24 (our design): rate limits count the address Odoo sees. Without
        proxy_mode, behind a reverse proxy, that is the proxy's address. A base
        URL that is not an address of this server itself (an IP or localhost over
        plain HTTP) means a proxy is in front."""
        proxy_mode = config.get("proxy_mode")
        for company in self:
            company.l10n_do_ecf_rcv_proxy_warning = (
                company.l10n_do_ecf_rcv_enabled
                and not proxy_mode
                and not company._l10n_do_ecf_rcv_is_direct_url()
                and self.env._(
                    "Odoo does not run with proxy_mode: behind a reverse proxy every "
                    "request seems to come from the proxy, and the rate limits of "
                    "the inbound services apply to all callers together."
                )
            )

    def _l10n_do_ecf_rcv_is_direct_url(self):
        self.ensure_one()
        parts = urlsplit(self._l10n_do_ecf_public_url())
        host = parts.hostname or ""
        if parts.scheme != "http":
            # DGII requires HTTPS; Odoo itself does not terminate TLS.
            return False
        if host == "localhost":
            return True
        try:
            ipaddress.ip_address(host)
        except ValueError:
            return False
        return True

    def _l10n_do_ecf_rcv_default_journal(self):
        """R2: the company's first purchase journal by sequence."""
        self.ensure_one()
        return self.env["account.journal"].search(
            [("company_id", "=", self.id), ("type", "=", "purchase")],
            order="sequence, id",
            limit=1,
        )

    def _l10n_do_ecf_rcv_missing(self):
        """R1: what reception still needs, as texts."""
        self.ensure_one()
        missing = []
        if not self.l10n_do_ecf_enabled:
            missing.append(
                self.env._(
                    "e-CF issuing switched on (DGII only lets taxpayers authorised "
                    "to issue e-CF act as electronic receivers)"
                )
            )
        problems = self._l10n_do_ecf_certificate_problems()
        if problems:
            missing.append(
                self.env._("a usable signing certificate (%s)", " ".join(problems))
            )
        if not self.l10n_do_ecf_rcv_journal_id:
            missing.append(self.env._("a purchase journal for the bills"))
        return missing

    @api.constrains(
        "l10n_do_ecf_rcv_enabled",
        "l10n_do_ecf_enabled",
        "l10n_do_ecf_certificate_id",
        "l10n_do_ecf_rcv_journal_id",
    )
    def _check_l10n_do_ecf_rcv_requirements(self):
        for company in self.filtered("l10n_do_ecf_rcv_enabled"):
            missing = company._l10n_do_ecf_rcv_missing()
            if missing:
                raise ValidationError(
                    self.env._(
                        "Reception of e-CF cannot be switched on. Missing: %s",
                        "; ".join(missing),
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        companies = super().create(vals_list)
        companies.filtered("l10n_do_ecf_rcv_enabled")._l10n_do_ecf_rcv_on_enable()
        return companies

    def write(self, vals):
        if vals.get("l10n_do_ecf_rcv_enabled"):
            for company in self:
                if not (
                    vals.get("l10n_do_ecf_rcv_journal_id")
                    or company.l10n_do_ecf_rcv_journal_id
                ):
                    journal = company._l10n_do_ecf_rcv_default_journal()
                    if journal:
                        super(ResCompany, company).write(
                            {"l10n_do_ecf_rcv_journal_id": journal.id}
                        )
        res = super().write(vals)
        if vals.get("l10n_do_ecf_rcv_enabled"):
            self._l10n_do_ecf_rcv_on_enable()
        return res

    def _l10n_do_ecf_rcv_on_enable(self):
        """R36: the tax mapping is filled when reception is switched on."""
        self.env["l10n_do_ecf.received.tax_map"]._fill_defaults(self)
