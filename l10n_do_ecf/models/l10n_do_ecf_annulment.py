import re
from datetime import timezone

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..const import ECF_TYPES, ENVIRONMENTS
from ..tools import xmltools
from .account_move import DO_TZ
from .l10n_do_ecf_client import DgiiError, extract_message, parse_messages
from .l10n_do_ecf_range import NUMBER_DIGITS, format_encf

ENCF_TOKEN_RE = re.compile(r"E\d{12}")
BLOCKING_STATES = ("sent", "accepted", "accepted_conditional")


class L10nDoEcfAnnulment(models.Model):
    """R72-R74: a request to void unused e-NCF numbers (ANECF)."""

    _name = "l10n_do_ecf.annulment"
    _description = "e-NCF voiding request (ANECF)"
    _inherit = ["mail.thread"]
    _order = "id desc"
    _check_company_auto = True

    name = fields.Char(compute="_compute_name", store=True)
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        readonly=True,
    )
    environment = fields.Selection(
        ENVIRONMENTS,
        required=True,
        default=lambda self: self.env.company.l10n_do_ecf_environment or "testecf",
        readonly=True,
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("sent", "Sent"),
            ("done", "Done"),
            ("partial", "Partly done"),
            ("failed", "Failed"),
        ],
        default="draft",
        required=True,
        readonly=True,
        tracking=True,
    )
    line_ids = fields.One2many("l10n_do_ecf.annulment.line", "annulment_id")
    total_count = fields.Integer(compute="_compute_total_count", string="Numbers")
    attachment_id = fields.Many2one(
        "ir.attachment", string="Signed ANECF", readonly=True
    )
    generated_at = fields.Char(string="Generated at (DGII time)", readonly=True)
    response_body = fields.Text(readonly=True)
    messages = fields.Text(string="DGII messages", readonly=True)
    excluded_numbers = fields.Text(string="Numbers DGII did not void", readonly=True)
    exchange_ids = fields.One2many(
        "l10n_do_ecf.exchange", "annulment_id", readonly=True
    )

    @api.depends("line_ids")
    def _compute_name(self):
        for record in self:
            record.name = self.env._("ANECF %s", record.id or "")

    @api.depends("line_ids.count")
    def _compute_total_count(self):
        for record in self:
            record.total_count = sum(record.line_ids.mapped("count"))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_sent(self):
        if any(record.state != "draft" for record in self):
            raise UserError(self.env._("Only draft voiding requests can be deleted."))

    # ------------------------------------------------------------------
    # Checks (R74)
    # ------------------------------------------------------------------

    def _check_lines(self):
        self.ensure_one()
        if not self.env.user.has_group("account.group_account_manager"):
            raise UserError(
                self.env._("Only accounting managers can void e-NCF numbers.")
            )
        if not self.line_ids:
            raise UserError(self.env._("Add the numbers to void."))
        types = set(self.line_ids.mapped("ecf_type"))
        if len(types) > 10:
            raise UserError(self.env._("An ANECF holds at most ten types."))
        for line in self.line_ids:
            line._check_numbers()

    # ------------------------------------------------------------------
    # XML (R72, Appendix A.9)
    # ------------------------------------------------------------------

    def _build_values(self):
        self.ensure_one()
        groups = {}
        lines = self.line_ids.sorted(lambda line: (line.ecf_type, line.first_number))
        for line in lines:
            groups.setdefault(line.ecf_type, []).append(line)
        details = []
        for index, (type_code, lines) in enumerate(sorted(groups.items()), start=1):
            if len(lines) > 10000:
                raise UserError(self.env._("At most 10,000 ranges per type."))
            details.append(
                {
                    "NoLinea": str(index),
                    "TipoeCF": type_code,
                    "TablaRangoSecuenciasAnuladaseNCF": {
                        "Secuencias": [
                            {
                                "SecuenciaeNCFDesde": format_encf(
                                    type_code, line.first_number
                                ),
                                "SecuenciaeNCFHasta": format_encf(
                                    type_code, line.last_number
                                ),
                            }
                            for line in lines
                        ]
                    },
                    "CantidadeNCFAnulados": str(sum(line.count for line in lines)),
                }
            )
        now = fields.Datetime.now().replace(tzinfo=timezone.utc).astimezone(DO_TZ)
        self.generated_at = xmltools.fmt_datetime(now)
        return {
            "Encabezado": {
                "Version": "1.0",
                "RncEmisor": self.company_id._l10n_do_ecf_rnc(),
                "CantidadeNCFAnulados": str(self.total_count),
                "FechaHoraAnulacioneNCF": self.generated_at,
            },
            "DetalleAnulacion": {"Anulacion": details},
        }

    def _build_signed(self):
        self.ensure_one()
        root = xmltools.build_document("ANECF", self._build_values())
        self.env["account.move"]._l10n_do_ecf_validate(root, "ANECF")
        signed, _value = self.env["l10n_do_ecf.client"]._sign_xml(self.company_id, root)
        return signed

    # ------------------------------------------------------------------
    # Sending (R72, R73)
    # ------------------------------------------------------------------

    def action_send(self):
        for record in self:
            if record.state not in ("draft", "failed"):
                raise UserError(self.env._("This request was already sent."))
            record._check_lines()
            record._send()
        return True

    def _send(self):
        self.ensure_one()
        company = self.company_id
        signed = self._build_signed()
        filename = "ANECF-{}-{}.xml".format(
            company._l10n_do_ecf_rnc(), re.sub(r"\D", "", self.generated_at)
        )
        attachment = (
            self.env["ir.attachment"]
            .sudo()
            .create(
                {
                    "name": filename,
                    "raw": signed,
                    "mimetype": "application/xml",
                    "res_model": self._name,
                    "res_id": self.id,
                    "company_id": company.id,
                }
            )
        )
        self.attachment_id = attachment
        url = company._l10n_do_ecf_dgii_url(
            "anulacionrangos/api/operaciones/anularrango", environment=self.environment
        )
        Exchange = self.env["l10n_do_ecf.exchange"].sudo()
        try:
            response = self.env["l10n_do_ecf.client"]._call(
                company,
                "POST",
                url,
                files={"xml": (filename, signed, "text/xml")},
                environment=self.environment,
            )
        except DgiiError as error:
            Exchange.create(
                {
                    "annulment_id": self.id,
                    "operation": "anecf",
                    "url": url,
                    "status_code": error.status,
                    "error": error.message,
                }
            )
            self.write({"state": "failed", "messages": error.message})
            return
        body = response.content.decode("utf-8", "replace")
        Exchange.create(
            {
                "annulment_id": self.id,
                "operation": "anecf",
                "url": url,
                "status_code": response.status_code,
                "body": body,
            }
        )
        self.response_body = body
        self._apply_answer(response)

    def _apply_answer(self, response):
        """R73: success, partial success (numbers listed are excluded) or failure.

        The exact shape of DGII's partial answer is not published in the sources the
        spec used; the module treats every e-NCF quoted in an HTTP 200 answer as a
        number DGII did not void (see the PR's open questions).
        """
        # TODO: confirm the shape of DGII's partial answer (question 3 on issue #6).
        try:
            data = response.json()
        except ValueError:
            data = {}
        messages = parse_messages(data) or [extract_message(response.content)]
        self.messages = "\n".join(m for m in messages if m)
        if response.status_code != 200:
            self.state = "failed"
            self.message_post(
                body=self.env._("DGII refused the voiding request: %s", self.messages)
            )
            return
        excluded = set(
            ENCF_TOKEN_RE.findall(response.content.decode("utf-8", "replace"))
        )
        requested = {
            format_encf(line.ecf_type, number)
            for line in self.line_ids
            for number in range(int(line.first_number), int(line.last_number) + 1)
        }
        excluded &= requested
        self.excluded_numbers = "\n".join(sorted(excluded)) or False
        for line in self.line_ids:
            line._apply_void(excluded)
        self.state = "partial" if excluded else "done"
        self.message_post(
            body=self.env._("DGII voided %s numbers.", self.total_count - len(excluded))
        )


class L10nDoEcfAnnulmentLine(models.Model):
    _name = "l10n_do_ecf.annulment.line"
    _description = "Numbers to void"

    annulment_id = fields.Many2one(
        "l10n_do_ecf.annulment", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(related="annulment_id.company_id")
    document_type_id = fields.Many2one(
        "l10n_latam.document.type",
        string="e-CF type",
        required=True,
        domain=[("country_id.code", "=", "DO"), ("code", "in", ECF_TYPES)],
    )
    ecf_type = fields.Char(related="document_type_id.code", store=True)
    first_number = fields.Float(digits=NUMBER_DIGITS, required=True)
    last_number = fields.Float(digits=NUMBER_DIGITS)
    void_to_end = fields.Boolean(
        string="Void to the end of the range",
        help="Void every number from the first one to the end of its range.",
    )
    range_id = fields.Many2one("l10n_do_ecf.range", compute="_compute_range_id")
    count = fields.Integer(compute="_compute_count", store=True)

    @api.depends("first_number", "ecf_type", "annulment_id.environment")
    def _compute_range_id(self):
        Range = self.env["l10n_do_ecf.range"]
        for line in self:
            line.range_id = Range.search(
                [
                    ("company_id", "=", line.annulment_id.company_id.id),
                    ("environment", "=", line.annulment_id.environment),
                    ("ecf_type", "=", line.ecf_type),
                    ("first_number", "<=", line.first_number),
                    ("last_number", ">=", line.first_number),
                ],
                limit=1,
            )

    @api.onchange("void_to_end", "first_number", "document_type_id")
    def _onchange_void_to_end(self):
        if self.void_to_end and self.range_id:
            self.last_number = self.range_id.last_number

    @api.depends("first_number", "last_number")
    def _compute_count(self):
        for line in self:
            last = line.last_number or line.first_number
            line.count = max(int(last) - int(line.first_number) + 1, 0)

    def _encf_range(self):
        self.ensure_one()
        first = int(self.first_number)
        last = int(self.last_number or self.first_number)
        return first, last

    def _check_numbers(self):
        """R74: only numbers of one range that were never transmitted."""
        # TODO: R74 and acceptance test 19 disagree on numbers beyond the next one;
        # this follows the acceptance test (question 1 on issue #6).
        self.ensure_one()
        if self.void_to_end and self.range_id:
            self.last_number = self.range_id.last_number
        if not self.last_number:
            self.last_number = self.first_number
        first, last = self._encf_range()
        number_range = self.range_id
        if first > last:
            raise UserError(
                self.env._("The first number must not exceed the last one.")
            )
        if not number_range or last > number_range.last_number:
            raise UserError(
                self.env._(
                    "%(first)s-%(last)s is not inside one e-NCF range of type "
                    "%(type)s.",
                    first=format_encf(self.ecf_type, first),
                    last=format_encf(self.ecf_type, last),
                    type=self.ecf_type,
                )
            )
        for void in number_range.void_ids:
            if void.first_number <= last and void.last_number >= first:
                raise UserError(self.env._("Some of these numbers are already voided."))
        documents = (
            self.env["l10n_do_ecf.document"]
            .sudo()
            .search(
                [
                    ("company_id", "=", self.annulment_id.company_id.id),
                    ("environment", "=", self.annulment_id.environment),
                    ("ecf_type", "=", self.ecf_type),
                    ("encf", ">=", format_encf(self.ecf_type, first)),
                    ("encf", "<=", format_encf(self.ecf_type, last)),
                ]
            )
        )
        blocked = documents.filtered(
            lambda d: d.state in BLOCKING_STATES
            or (d.state == "rejected" and d.sequence_used)
            or d.sent_at
            or d.track_id
            or d.state == "send_failed"
        )
        if blocked:
            raise UserError(
                self.env._(
                    "These numbers were already sent to DGII and cannot be voided: %s",
                    ", ".join(blocked.mapped("encf")),
                )
            )

    def _apply_void(self, excluded):
        """R73: mark the voided numbers and annul the moves that carried them."""
        self.ensure_one()
        first, last = self._encf_range()
        Void = self.env["l10n_do_ecf.range.void"].sudo()
        start = None
        for number in range(first, last + 2):
            voided = (
                number <= last and format_encf(self.ecf_type, number) not in excluded
            )
            if voided and start is None:
                start = number
            elif not voided and start is not None:
                Void.create(
                    {
                        "range_id": self.range_id.id,
                        "first_number": start,
                        "last_number": number - 1,
                        "annulment_id": self.annulment_id.id,
                    }
                )
                start = None
        documents = (
            self.env["l10n_do_ecf.document"]
            .sudo()
            .search(
                [
                    ("company_id", "=", self.annulment_id.company_id.id),
                    ("environment", "=", self.annulment_id.environment),
                    ("ecf_type", "=", self.ecf_type),
                    ("encf", ">=", format_encf(self.ecf_type, first)),
                    ("encf", "<=", format_encf(self.ecf_type, last)),
                    ("state", "=", "to_send"),
                ]
            )
        )
        for document in documents.filtered(lambda d: d.encf not in excluded):
            document._set_state("annulled", self.env._("Voided through ANECF."))
            move = document.move_id.with_context(l10n_do_ecf_annulment=True)
            if move.state == "posted":
                move.button_cancel()
