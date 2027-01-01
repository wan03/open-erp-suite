# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models

from .figure_data import MIN_WAGE_BY_SIZE

SECTORS = [
    ("privado_no_sectorizado", "Private, non-sectorised"),
    ("otro_sector", "Other sector (own minimum wage)"),
]
SIZES = [
    ("grande", "Large"),
    ("mediana", "Medium"),
    ("pequena", "Small"),
    ("micro", "Micro"),
]
POSTING_MODES = [
    ("payslip", "One entry per payslip"),
    ("run", "One entry per pay run"),
]


class ResCompany(models.Model):
    _inherit = "res.company"  # pylint: disable=consider-merging-classes-inherited

    l10n_do_payroll_sector = fields.Selection(
        SECTORS,
        string="Salary sector",
        default="privado_no_sectorizado",
        required=True,
    )
    l10n_do_tss_partner_id = fields.Many2one(
        "res.partner", string="TSS partner", help="Stands for the TSS in entries."
    )
    l10n_do_dgii_partner_id = fields.Many2one(
        "res.partner", string="DGII partner", help="Stands for the DGII in entries."
    )
    l10n_do_payroll_journal_id = fields.Many2one(
        "account.journal", string="Payroll journal"
    )
    l10n_do_payroll_posting = fields.Selection(
        POSTING_MODES, string="Posting mode", default="payslip", required=True
    )

    def l10n_do_payroll_structure(self, kind="monthly"):
        """The company's Dominican structure of this kind (R6): the shipped one,
        or a copy of it for this company, made when missing. Structures belong to
        a company in OCA payroll."""
        self.ensure_one()
        Structure = self.env["hr.payroll.structure"].sudo()
        template = self.env.ref(f"l10n_do_payroll.structure_{kind}").sudo()
        # Several off-cycle structures can exist (the Christmas, vacation and
        # termination modules add theirs): the kind of their payslips tells
        # them apart.
        structure = Structure.search(
            [
                ("company_id", "=", self.id),
                ("l10n_do_kind", "=", kind),
                ("l10n_do_payslip_kind", "=", template.l10n_do_payslip_kind),
            ],
            order="id",
            limit=1,
        )
        if structure:
            return structure
        structure = template.copy({"company_id": self.id, "code": template.code})
        # The company starts using the Dominican payroll: it numbers its
        # payslips with its own sequence.
        self._l10n_do_payroll_ensure_sequence()
        return structure

    def l10n_do_min_wage(self, date, collector):
        """The company's minimum wage on ``date`` (R30): the minimum of its size
        tier in the private non-sectorised sector, or its own sector figure.
        Missing figures go to ``collector``; the result is then None."""
        self.ensure_one()
        Parameter = self.env["base.time.parameter"]
        if self.l10n_do_payroll_sector == "otro_sector":
            return Parameter.l10n_do_get_figure(
                "DO_MIN_WAGE_COMPANY", date, self, collector=collector
            )
        size = Parameter.l10n_do_get_figure(
            "DO_COMPANY_SIZE", date, self, collector=collector
        )
        if size is None:
            return None
        code = MIN_WAGE_BY_SIZE.get(size)
        if not code:
            collector.error(
                self.env._(
                    "The company size «%(size)s» is not one of: large, medium, "
                    "small, micro.",
                    size=size,
                )
            )
            return None
        return Parameter.l10n_do_get_figure(code, date, self, collector=collector)

    def l10n_do_min_wage_label(self, date):
        """What the minimum wage is for, in messages (D-C5)."""
        self.ensure_one()
        if self.l10n_do_payroll_sector == "otro_sector":
            sectors = self._fields["l10n_do_payroll_sector"]
            return dict(sectors._description_selection(self.env))["otro_sector"]
        size = self.env["base.time.parameter"].l10n_do_lookup(
            "DO_COMPANY_SIZE", date, self
        )["value"]
        sizes = self.env["l10n_do.payroll.setup"]._fields["size"]
        label = dict(sizes._description_selection(self.env)).get(size, size or "")
        return self.env._("company size: %(size)s", size=label)
