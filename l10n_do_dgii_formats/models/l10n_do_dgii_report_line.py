from odoo import api, fields, models
from odoo.exceptions import UserError

from ..const import ROW_KINDS, SEVERITIES, VOID_REASONS, normalize_ncf


class L10nDoDgiiReportLine(models.Model):
    _name = "l10n_do_dgii.report.line"
    _description = "DGII report row"
    _order = "report_id, sequence, id"

    report_id = fields.Many2one(
        "l10n_do_dgii.report", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(
        related="report_id.company_id", store=True, string="Company"
    )
    format = fields.Selection(related="report_id.format", string="Format")
    report_state = fields.Selection(related="report_id.state", string="Report state")
    currency_id = fields.Many2one(related="company_id.currency_id", string="Currency")
    sequence = fields.Integer(default=10)
    kind = fields.Selection(
        ROW_KINDS, string="Row kind", required=True, default="manual"
    )
    move_id = fields.Many2one(
        "account.move", string="Document", readonly=True, index="btree_not_null"
    )
    ncf = fields.Char(string="Reported NCF", readonly=True, index=True)
    identification = fields.Char(readonly=True)
    line_text = fields.Char(string="Line in the file", readonly=True)
    finding_ids = fields.One2many(
        "l10n_do_dgii.report.finding", "line_id", string="Findings"
    )
    severity = fields.Selection(
        SEVERITIES,
        compute="_compute_severity",
        store=True,
    )
    messages = fields.Text(compute="_compute_severity", store=True)
    # R82: manual 608 entries
    manual_ncf = fields.Char(string="Voided fiscal number")
    manual_date = fields.Date(string="Void date")
    manual_reason = fields.Selection(VOID_REASONS, string="Void reason")

    # Amounts of the row, as written in the file, for totals (R48).
    amount_services = fields.Monetary(string="Invoiced in services", readonly=True)
    amount_goods = fields.Monetary(string="Invoiced in goods", readonly=True)
    amount_invoiced = fields.Monetary(string="Invoiced amount", readonly=True)
    amount_itbis = fields.Monetary(string="ITBIS invoiced", readonly=True)
    amount_itbis_withheld = fields.Monetary(string="ITBIS withheld", readonly=True)
    amount_itbis_proportional = fields.Monetary(
        string="ITBIS subject to proportionality", readonly=True
    )
    amount_itbis_cost = fields.Monetary(string="ITBIS carried to cost", readonly=True)
    amount_itbis_advance = fields.Monetary(string="ITBIS to credit", readonly=True)
    amount_isr_withheld = fields.Monetary(string="ISR withheld", readonly=True)
    amount_isc = fields.Monetary(string="Selective consumption tax", readonly=True)
    amount_other = fields.Monetary(string="Other taxes and fees", readonly=True)
    amount_tip = fields.Monetary(string="Legal tip", readonly=True)
    amount_presumed = fields.Monetary(string="Presumed income", readonly=True)
    pay_cash = fields.Monetary(string="Cash", readonly=True)
    pay_bank = fields.Monetary(string="Cheque, transfer or deposit", readonly=True)
    pay_card = fields.Monetary(string="Card", readonly=True)
    pay_credit = fields.Monetary(string="Sale on credit", readonly=True)
    pay_gift = fields.Monetary(string="Gift certificates", readonly=True)
    pay_barter = fields.Monetary(string="Barter", readonly=True)
    pay_other = fields.Monetary(string="Other forms of sale", readonly=True)

    # Appendix A, format 606
    f606_01 = fields.Char(
        string="RNC o Cédula (606)", help="Supplier's RNC or cédula", readonly=True
    )
    f606_02 = fields.Char(
        string="Tipo Id (606)",
        help="Identification type: 1 RNC, 2 cédula",
        readonly=True,
    )
    f606_03 = fields.Char(
        string="Tipo Bienes y Servicios Comprados (606)",
        help="Expense type",
        readonly=True,
    )
    f606_04 = fields.Char(string="NCF (606)", help="Fiscal number", readonly=True)
    f606_05 = fields.Char(
        string="NCF o Documento Modificado (606)",
        help="Modified fiscal number",
        readonly=True,
    )
    f606_06 = fields.Char(
        string="Fecha Comprobante (606)", help="Document date", readonly=True
    )
    f606_07 = fields.Char(string="Fecha Pago (606)", help="Payment date", readonly=True)
    f606_08 = fields.Char(
        string="Monto Facturado en Servicios (606)",
        help="Invoiced amount, services",
        readonly=True,
    )
    f606_09 = fields.Char(
        string="Monto Facturado en Bienes (606)",
        help="Invoiced amount, goods",
        readonly=True,
    )
    f606_10 = fields.Char(
        string="Total Monto Facturado (606)",
        help="Total invoiced amount",
        readonly=True,
    )
    f606_11 = fields.Char(
        string="ITBIS Facturado (606)", help="ITBIS invoiced", readonly=True
    )
    f606_12 = fields.Char(
        string="ITBIS Retenido (606)", help="ITBIS withheld", readonly=True
    )
    f606_13 = fields.Char(
        string="ITBIS sujeto a Proporcionalidad (Art. 349) (606)",
        help="ITBIS subject to proportionality",
        readonly=True,
    )
    f606_14 = fields.Char(
        string="ITBIS llevado al Costo (606)",
        help="ITBIS carried to cost",
        readonly=True,
    )
    f606_15 = fields.Char(
        string="ITBIS por Adelantar (606)", help="ITBIS to credit", readonly=True
    )
    f606_16 = fields.Char(
        string="ITBIS percibido en compras (606)",
        help="ITBIS perceived (always empty)",
        readonly=True,
    )
    f606_17 = fields.Char(
        string="Tipo de Retención en ISR (606)",
        help="ISR withholding type",
        readonly=True,
    )
    f606_18 = fields.Char(
        string="Monto Retención Renta (606)", help="ISR withheld", readonly=True
    )
    f606_19 = fields.Char(
        string="ISR Percibido en compras (606)",
        help="ISR perceived (always empty)",
        readonly=True,
    )
    f606_20 = fields.Char(
        string="Impuesto Selectivo al Consumo (606)",
        help="Selective consumption tax",
        readonly=True,
    )
    f606_21 = fields.Char(
        string="Otros Impuestos/Tasas (606)", help="Other taxes and fees", readonly=True
    )
    f606_22 = fields.Char(
        string="Monto Propina Legal (606)", help="Legal tip", readonly=True
    )
    f606_23 = fields.Char(
        string="Forma de Pago (606)", help="Payment method", readonly=True
    )
    # Appendix A, format 607
    f607_01 = fields.Char(
        string="RNC, Cédula o Pasaporte (607)",
        help="Customer's identification",
        readonly=True,
    )
    f607_02 = fields.Char(
        string="Tipo Identificación (607)",
        help="Identification type: 1 RNC, 2 cédula, 3 foreign",
        readonly=True,
    )
    f607_03 = fields.Char(
        string="Número Comprobante Fiscal (607)", help="Fiscal number", readonly=True
    )
    f607_04 = fields.Char(
        string="Número Comprobante Fiscal Modificado (607)",
        help="Modified fiscal number",
        readonly=True,
    )
    f607_05 = fields.Char(
        string="Tipo de Ingreso (607)", help="Income type", readonly=True
    )
    f607_06 = fields.Char(
        string="Fecha Comprobante (607)", help="Document date", readonly=True
    )
    f607_07 = fields.Char(
        string="Fecha de Retención (607)", help="Withholding date", readonly=True
    )
    f607_08 = fields.Char(
        string="Monto Facturado (607)", help="Invoiced amount", readonly=True
    )
    f607_09 = fields.Char(
        string="ITBIS Facturado (607)", help="ITBIS invoiced", readonly=True
    )
    f607_10 = fields.Char(
        string="ITBIS Retenido por Terceros (607)",
        help="ITBIS withheld by the customer",
        readonly=True,
    )
    f607_11 = fields.Char(
        string="ITBIS Percibido (607)",
        help="ITBIS perceived (always empty)",
        readonly=True,
    )
    f607_12 = fields.Char(
        string="Retención Renta por Terceros (607)",
        help="ISR withheld by the customer",
        readonly=True,
    )
    f607_13 = fields.Char(
        string="ISR Percibido (607)", help="ISR perceived (always empty)", readonly=True
    )
    f607_14 = fields.Char(
        string="Impuesto Selectivo al Consumo (607)",
        help="Selective consumption tax",
        readonly=True,
    )
    f607_15 = fields.Char(
        string="Otros Impuestos/Tasas (607)", help="Other taxes and fees", readonly=True
    )
    f607_16 = fields.Char(
        string="Monto Propina Legal (607)", help="Legal tip", readonly=True
    )
    f607_17 = fields.Char(string="Efectivo (607)", help="Paid in cash", readonly=True)
    f607_18 = fields.Char(
        string="Cheque/Transferencia/Depósito (607)",
        help="Paid by cheque, transfer",
        readonly=True,
    )
    f607_19 = fields.Char(
        string="Tarjeta Débito/Crédito (607)", help="Paid by card", readonly=True
    )
    f607_20 = fields.Char(
        string="Venta a Crédito (607)", help="Sale on credit", readonly=True
    )
    f607_21 = fields.Char(
        string="Bonos o Certificados de Regalo (607)",
        help="Gift certificates",
        readonly=True,
    )
    f607_22 = fields.Char(string="Permuta (607)", help="Barter", readonly=True)
    f607_23 = fields.Char(
        string="Otras Formas de Ventas (607)", help="Other forms of sale", readonly=True
    )
    # Appendix A, format 608
    f608_01 = fields.Char(
        string="Número Comprobante Fiscal (608)",
        help="Voided fiscal number",
        readonly=True,
    )
    f608_02 = fields.Char(
        string="Fecha Comprobante (608)", help="Void date", readonly=True
    )
    f608_03 = fields.Char(
        string="Tipo Anulación (608)", help="Void reason", readonly=True
    )
    # Appendix A, format 609
    f609_01 = fields.Char(
        string="Razón Social (609)", help="Supplier name", readonly=True
    )
    f609_02 = fields.Char(
        string="Tipo Id Tributaria (609)",
        help="Tax ID type: 1 individual, 2 company",
        readonly=True,
    )
    f609_03 = fields.Char(string="Id Tributaria (609)", help="Tax ID", readonly=True)
    f609_04 = fields.Char(
        string="País Destino (609)",
        help="Destination country (ISO 3166-1 numeric)",
        readonly=True,
    )
    f609_05 = fields.Char(
        string="Tipo Servicio Adquirido (609)", help="Service type", readonly=True
    )
    f609_06 = fields.Char(
        string="Detalle del Servicio Adquirido (609)",
        help="Service detail",
        readonly=True,
    )
    f609_07 = fields.Char(
        string="Parte Relacionada (609)",
        help="Related party: 0 no, 1 yes",
        readonly=True,
    )
    f609_08 = fields.Char(
        string="Número de Documento (609)", help="Document number", readonly=True
    )
    f609_09 = fields.Char(
        string="Fecha Documento (609)", help="Document date", readonly=True
    )
    f609_10 = fields.Char(
        string="Monto Facturado (609)", help="Invoiced amount", readonly=True
    )
    f609_11 = fields.Char(
        string="Fecha Retención ISR (609)", help="ISR withholding date", readonly=True
    )
    f609_12 = fields.Char(
        string="Renta Presunta (609)", help="Presumed income", readonly=True
    )
    f609_13 = fields.Char(
        string="ISR Retenido (609)", help="ISR withheld", readonly=True
    )

    @api.depends("finding_ids.severity", "finding_ids.message")
    def _compute_severity(self):
        for line in self:
            severities = set(line.finding_ids.mapped("severity"))
            line.severity = (
                "error"
                if "error" in severities
                else "warning"
                if "warning" in severities
                else "none"
            )
            line.messages = "\n".join(line.finding_ids.mapped("message")) or False

    # R51, R52, R82: rows of a sent report are read-only; only manual 608 rows
    # are edited by hand, while the report is a draft or generated.
    def _check_editable(self):
        if self.env.context.get("l10n_do_dgii_generating"):
            return
        for line in self:
            if line.report_id.state == "sent":
                raise UserError(self.env._("A sent DGII report cannot be changed."))
            if line.kind != "manual" or line.report_id.format != "608":
                raise UserError(
                    self.env._("Only manual entries of a 608 report can be edited.")
                )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("manual_ncf"):
                vals["manual_ncf"] = normalize_ncf(vals["manual_ncf"])
        lines = super().create(vals_list)
        lines._check_editable()
        return lines

    def write(self, vals):
        if vals.get("manual_ncf"):
            vals["manual_ncf"] = normalize_ncf(vals["manual_ncf"])
        self._check_editable()
        return super().write(vals)

    def unlink(self):
        self._check_editable()
        return super().unlink()

    def action_open_move(self):
        """R47: open the source document."""
        self.ensure_one()
        if not self.move_id:
            return False
        return self.move_id._get_records_action()
