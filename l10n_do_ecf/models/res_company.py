import base64
import csv
import logging
from datetime import timedelta
from urllib.parse import urlsplit

from cryptography import x509
from cryptography.x509.oid import NameOID

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import file_open

from ..const import (
    DEDUCTION_MODES,
    DEDUCTION_WITHHOLDINGS,
    DEPOSIT_LINE_KINDS,
    DEPOSIT_TYPE_CHECKS,
    DGII_ECF_HOST,
    DGII_FC_HOST,
    DOWN_PAYMENT_SETTINGS,
    ENVIRONMENTS,
    INBOUND_PATH_APPROVAL,
    INBOUND_PATH_RECEPTION,
    INBOUND_PATH_SEED,
    INBOUND_PATH_VALIDATE,
)
from ..tools import xmltools

_logger = logging.getLogger(__name__)

CERTIFICATE_WARNING_DAYS = 30


class ResCompany(models.Model):
    _inherit = "res.company"

    l10n_do_ecf_enabled = fields.Boolean(
        string="Issue e-CF",
        help="Number, sign and send invoices, notes and bills to DGII as e-CF.",
    )
    l10n_do_ecf_environment = fields.Selection(
        selection=ENVIRONMENTS,
        string="DGII environment",
        default="testecf",
        help="New companies start in pre-certification. Use the change button to "
        "switch environment.",
    )
    l10n_do_ecf_certificate_id = fields.Many2one(
        comodel_name="certificate.certificate",
        string="e-CF signing certificate",
        domain="[('company_id', '=', id)]",
    )
    l10n_do_ecf_start_date = fields.Date(
        string="Electronic issuer since",
        help="No e-CF may carry an issue date before this date.",
    )
    l10n_do_ecf_trade_name = fields.Char(string="Trade name")
    l10n_do_ecf_branch = fields.Char(string="Branch")
    l10n_do_ecf_municipality_code = fields.Char(
        string="Municipality code (DGII)",
        size=6,
        help="Six-digit code from DGII's territorial table.",
    )
    l10n_do_ecf_economic_activity = fields.Char(string="Economic activity")
    l10n_do_ecf_offline = fields.Boolean(
        string="DGII offline mode",
        help="Skip every call to DGII when posting, for planned maintenance windows. "
        "Documents are sent by the scheduled action once this is switched off.",
    )
    l10n_do_ecf_send_rate = fields.Integer(
        string="Documents sent per minute",
        default=30,
        help="Maximum number of documents the scheduled action sends per minute.",
    )
    l10n_do_ecf_low_range_threshold = fields.Integer(
        string="Warn when fewer numbers remain",
        default=100,
    )
    l10n_do_ecf_public_base_url = fields.Char(
        string="Public base URL",
        help="Base URL that DGII and buyers use to reach this database. Defaults to "
        "the database's web.base.url.",
    )
    l10n_do_ecf_inbound_auth = fields.Boolean(
        string="Require authentication on inbound services",
    )
    l10n_do_ecf_environment_log_ids = fields.One2many(
        comodel_name="l10n_do_ecf.environment.log",
        inverse_name="company_id",
        string="Environment changes",
    )
    l10n_do_ecf_certificate_subject = fields.Char(
        compute="_compute_l10n_do_ecf_certificate_info", string="Certificate subject"
    )
    l10n_do_ecf_certificate_serial = fields.Char(
        compute="_compute_l10n_do_ecf_certificate_info",
        string="Certificate serial number (SN)",
    )
    l10n_do_ecf_certificate_expiry = fields.Datetime(
        compute="_compute_l10n_do_ecf_certificate_info", string="Certificate expiry"
    )
    l10n_do_ecf_certificate_warning = fields.Char(
        compute="_compute_l10n_do_ecf_certificate_info", string="Certificate warning"
    )
    l10n_do_ecf_service_urls = fields.Text(
        compute="_compute_l10n_do_ecf_service_urls", string="URLs to register with DGII"
    )
    l10n_do_ecf_service_url_warning = fields.Char(
        compute="_compute_l10n_do_ecf_service_urls"
    )
    # R139: down payments (section D4). The defaults are section D3's behaviour.
    l10n_do_ecf_deduction_mode = fields.Selection(
        DEDUCTION_MODES,
        string="Deduction mode",
        default="discount",
        required=True,
        help="How the e-CF of an invoice shows the down payments it deducts: as a "
        "discount entry per billing indicator, or as an advance payment "
        "(MontoAvancePago and ValorPagar).",
    )
    l10n_do_ecf_deposit_type_check = fields.Selection(
        DEPOSIT_TYPE_CHECKS,
        string="Deposit and balance types",
        default="none",
        required=True,
        help="What happens when a balance invoice of type 31 or 32 deducts a "
        "down-payment invoice issued with the other of these two types.",
    )
    l10n_do_ecf_deposit_line_kind = fields.Selection(
        DEPOSIT_LINE_KINDS,
        string="Deposit line without product",
        default="goods",
        required=True,
        help="Whether a down-payment line without product is written as goods, or "
        "as a service when every line of its sales order is a service.",
    )
    l10n_do_ecf_deduction_withholding = fields.Selection(
        DEDUCTION_WITHHOLDINGS,
        string="Withholding on a deduction",
        default="refuse",
        required=True,
        help="What happens to a withholding tax on a down-payment deduction: posting "
        "is refused, or the withheld amount is spread over the items of the same "
        "billing indicator that carry the same kind of withholding.",
    )

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------

    @api.depends(
        "l10n_do_ecf_certificate_id",
        "l10n_do_ecf_certificate_id.pem_certificate",
        "l10n_do_ecf_certificate_id.date_end",
    )
    def _compute_l10n_do_ecf_certificate_info(self):
        for company in self:
            cert = company._l10n_do_ecf_x509()
            certificate = company.l10n_do_ecf_certificate_id
            company.l10n_do_ecf_certificate_subject = (
                cert and cert.subject.rfc4514_string()
            )
            company.l10n_do_ecf_certificate_serial = (
                cert and company._l10n_do_ecf_subject_sn(cert)
            )
            company.l10n_do_ecf_certificate_expiry = certificate.date_end
            company.l10n_do_ecf_certificate_warning = (
                company._l10n_do_ecf_certificate_warning()
            )

    @api.depends("l10n_do_ecf_public_base_url", "l10n_do_ecf_environment")
    def _compute_l10n_do_ecf_service_urls(self):
        for company in self:
            base = company._l10n_do_ecf_public_url()
            lines = [
                self.env._("Authentication (seed): %s", base + INBOUND_PATH_SEED),
                self.env._(
                    "Authentication (validation): %s", base + INBOUND_PATH_VALIDATE
                ),
                self.env._("Commercial approval: %s", base + INBOUND_PATH_APPROVAL),
            ]
            if "l10n_do_ecf_receiver" in self.env.registry._init_modules:
                lines.append(self.env._("Reception: %s", base + INBOUND_PATH_RECEPTION))
            company.l10n_do_ecf_service_urls = "\n".join(lines)
            parts = urlsplit(base)
            company.l10n_do_ecf_service_url_warning = (
                self.env._(
                    "DGII requires HTTPS on the standard port (443) for these services."
                )
                if parts.scheme != "https" or parts.port not in (None, 443)
                else False
            )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _l10n_do_ecf_rnc(self):
        self.ensure_one()
        return xmltools.only_digits(self.vat)

    def _l10n_do_ecf_manager(self):
        """The user who gets the company's e-CF activities (R19, R51, R96).

        An accounting manager of the company; failing that, the first system
        administrator allowed in the company, then any internal user of it
        (issue #124). Only active internal users count: never a public or portal
        user, so never the caller of a buyer's HTTP post (ACECF/ARECF). With no
        such user, a warning is logged and the result is empty, which leaves the
        activity unassigned.
        """
        self.ensure_one()
        users = self.env["res.users"].sudo()
        domain = [
            ("active", "=", True),
            ("share", "=", False),
            ("company_ids", "in", self.ids),
        ]
        for xmlid in ("account.group_account_manager", "base.group_system", None):
            extra = []
            if xmlid:
                extra = [("all_group_ids", "in", self.env.ref(xmlid).ids)]
            user = users.search(domain + extra, order="id", limit=1)
            if user:
                return user.sudo(False)
        _logger.warning(
            "Company %s (id %s) has no active internal user; its e-CF activity is "
            "left unassigned.",
            self.name,
            self.id,
        )
        return users.sudo(False)

    def _l10n_do_ecf_is_active(self):
        """R1: the module applies only to Dominican companies with e-CF switched on."""
        self.ensure_one()
        return bool(self.l10n_do_ecf_enabled and self.country_code == "DO")

    def _localization_use_documents(self):
        # EXTENDS l10n_latam_invoice_document (R6)
        self.ensure_one()
        return super()._localization_use_documents() or self._l10n_do_ecf_is_active()

    def _l10n_do_ecf_public_url(self):
        self.ensure_one()
        base = self.l10n_do_ecf_public_base_url or self.get_base_url()
        return (base or "").rstrip("/")

    def _l10n_do_ecf_dgii_url(self, path, host=DGII_ECF_HOST, environment=None):
        """R89: insert the environment's path segment into a DGII URL."""
        self.ensure_one()
        environment = environment or self.l10n_do_ecf_environment
        return f"{host}/{environment}/{path.lstrip('/')}"

    def _l10n_do_ecf_fc_url(self, path, environment=None):
        return self._l10n_do_ecf_dgii_url(
            path, host=DGII_FC_HOST, environment=environment
        )

    def _l10n_do_ecf_x509(self):
        self.ensure_one()
        pem = self.l10n_do_ecf_certificate_id.with_context(
            bin_size=False
        ).pem_certificate
        if not pem:
            return None
        try:
            return x509.load_pem_x509_certificate(base64.b64decode(pem))
        except ValueError:
            return None

    @api.model
    def _l10n_do_ecf_subject_sn(self, cert):
        attributes = cert.subject.get_attributes_for_oid(NameOID.SERIAL_NUMBER)
        return attributes[0].value if attributes else False

    def _l10n_do_ecf_certificate_problems(self, at=None):
        """R4, R5: reasons why the certificate cannot sign, as a list of texts."""
        self.ensure_one()
        certificate = self.l10n_do_ecf_certificate_id
        if not certificate:
            return [self.env._("No signing certificate is selected.")]
        cert = self._l10n_do_ecf_x509()
        if not cert or certificate.loading_error:
            return [
                self.env._(
                    "The certificate %(name)s cannot be loaded.",
                    name=certificate.display_name,
                )
            ]
        problems = []
        if not certificate.private_key_id:
            problems.append(
                self.env._(
                    "The certificate %(name)s has no private key.",
                    name=certificate.display_name,
                )
            )
        if not self._l10n_do_ecf_subject_sn(cert):
            problems.append(
                self.env._(
                    "The certificate %(name)s has no serialNumber attribute in its "
                    "subject (DGII requires the holder's RNC, cédula or passport "
                    "there).",
                    name=certificate.display_name,
                )
            )
        now = at or fields.Datetime.now()
        if (
            not certificate.date_start
            or not certificate.date_end
            or not (certificate.date_start <= now <= certificate.date_end)
        ):
            problems.append(
                self.env._(
                    "The certificate %(name)s is not valid now: it is valid from "
                    "%(start)s to %(end)s.",
                    name=certificate.display_name,
                    start=certificate.date_start,
                    end=certificate.date_end,
                )
            )
        return problems

    def _l10n_do_ecf_certificate_warning(self):
        """R5: a warning when the certificate expires within 30 days."""
        self.ensure_one()
        certificate = self.l10n_do_ecf_certificate_id
        if not certificate or not certificate.date_end:
            return False
        now = fields.Datetime.now()
        if certificate.date_end < now:
            return self.env._(
                "The signing certificate expired on %s.", certificate.date_end
            )
        if certificate.date_end < now + timedelta(days=CERTIFICATE_WARNING_DAYS):
            return self.env._(
                "The signing certificate expires on %s.", certificate.date_end
            )
        return False

    def _l10n_do_ecf_check_certificate(self):
        """R5: refuse signing with an expired or unusable certificate."""
        problems = self._l10n_do_ecf_certificate_problems()
        if problems:
            raise UserError("\n".join(problems))
        return self.l10n_do_ecf_certificate_id

    # ------------------------------------------------------------------
    # Constraints (R2, R91)
    # ------------------------------------------------------------------

    def _l10n_do_ecf_missing_requirements(self):
        self.ensure_one()
        missing = []
        rnc = self._l10n_do_ecf_rnc()
        if len(rnc) not in (9, 11):
            missing.append(
                self.env._("the company's RNC (9 digits) or cédula (11 digits)")
            )
        if not self.l10n_do_ecf_environment:
            missing.append(self.env._("a DGII environment"))
        problems = self._l10n_do_ecf_certificate_problems()
        if problems:
            missing.append(
                self.env._("a valid signing certificate (%s)", " ".join(problems))
            )
        if not self.name:
            missing.append(self.env._("the legal name"))
        if not self.street:
            missing.append(self.env._("the street address"))
        return missing

    @api.constrains(
        "l10n_do_ecf_enabled",
        "vat",
        "l10n_do_ecf_environment",
        "l10n_do_ecf_certificate_id",
        "street",
        "name",
    )
    def _check_l10n_do_ecf_requirements(self):
        for company in self.filtered("l10n_do_ecf_enabled"):
            if company.country_code != "DO":
                raise ValidationError(
                    self.env._(
                        "e-CF issuing is only available for Dominican companies."
                    )
                )
            missing = company._l10n_do_ecf_missing_requirements()
            if missing:
                raise ValidationError(
                    self.env._(
                        "e-CF issuing cannot be switched on. Missing: %s",
                        "; ".join(missing),
                    )
                )

    @api.constrains("l10n_do_ecf_municipality_code")
    def _check_l10n_do_ecf_municipality_code(self):
        codes = xmltools.get_enumeration("31", "ProvinciaMunicipioType")
        for company in self.filtered("l10n_do_ecf_municipality_code"):
            if company.l10n_do_ecf_municipality_code not in codes:
                raise ValidationError(
                    self.env._(
                        "%s is not a code of DGII's territorial table.",
                        company.l10n_do_ecf_municipality_code,
                    )
                )

    def write(self, vals):
        # R100, R139: only accounting managers change the down-payment settings.
        changed = [
            name
            for name in DOWN_PAYMENT_SETTINGS
            if name in vals and any(company[name] != vals[name] for company in self)
        ]
        if (
            changed
            and not self.env.su
            and not self.env.user.has_group("account.group_account_manager")
        ):
            raise AccessError(
                self.env._(
                    "Only accounting managers can change the down-payment settings "
                    "of e-CF."
                )
            )
        if "l10n_do_ecf_environment" in vals and not self.env.context.get(
            "l10n_do_ecf_environment_change"
        ):
            for company in self:
                if (
                    company.l10n_do_ecf_environment
                    and company.l10n_do_ecf_environment
                    != vals["l10n_do_ecf_environment"]
                    and company._l10n_do_ecf_has_documents()
                ):
                    raise UserError(
                        self.env._(
                            "Use the 'Change environment' button to change the DGII "
                            "environment."
                        )
                    )
        res = super().write(vals)
        if vals.get("l10n_do_ecf_enabled"):
            self._l10n_do_ecf_enable_journals()
        return res

    def _l10n_do_ecf_has_documents(self):
        self.ensure_one()
        return bool(
            self.env["l10n_do_ecf.document"]
            .sudo()
            .search_count([("company_id", "=", self.id)], limit=1)
        )

    def _l10n_do_ecf_enable_journals(self):
        """R6: sale journals without posted entries start using document types."""
        journals = self.env["account.journal"].search(
            [
                ("company_id", "in", self.ids),
                ("type", "=", "sale"),
                ("l10n_latam_use_documents", "=", False),
            ]
        )
        Move = self.env["account.move"]
        for journal in journals:
            if not Move.search_count(
                [("journal_id", "=", journal.id), ("posted_before", "=", True)], limit=1
            ):
                journal.l10n_latam_use_documents = True

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    @api.model
    def _l10n_do_ecf_precertification_range_values(self):
        """R93: DGII's pre-certification ranges, read from a data file."""
        rows = []
        with file_open("l10n_do_ecf/data/precertification_ranges.csv") as csv_file:
            for row in csv.DictReader(csv_file):
                rows.append(row)
        return rows

    def l10n_do_ecf_action_create_precertification_ranges(self):
        """R93: create DGII's pre-certification ranges for the company."""
        self.ensure_one()
        Range = self.env["l10n_do_ecf.range"]
        DocType = self.env["l10n_latam.document.type"]
        created = Range
        for row in self._l10n_do_ecf_precertification_range_values():
            doc_type = DocType.search(
                [("country_id.code", "=", "DO"), ("code", "=", row["type"])], limit=1
            )
            first, last = float(row["first"]), float(row["last"])
            exists = Range.search_count(
                [
                    ("company_id", "=", self.id),
                    ("environment", "=", "testecf"),
                    ("document_type_id", "=", doc_type.id),
                    ("first_number", "<=", last),
                    ("last_number", ">=", first),
                ],
                limit=1,
            )
            if exists:
                continue
            created |= Range.create(
                {
                    "company_id": self.id,
                    "environment": "testecf",
                    "document_type_id": doc_type.id,
                    "first_number": first,
                    "last_number": last,
                    "expiry_date": row["expiry"] or False,
                    "authorization_date": fields.Date.context_today(self),
                }
            )
        return created

    def l10n_do_ecf_action_change_environment(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Change DGII environment"),
            "res_model": "l10n_do_ecf.environment.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_company_id": self.id},
        }
