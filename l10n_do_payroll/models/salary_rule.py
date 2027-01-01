# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Pay items and their flags (section E of specs/l10n_do_payroll.md, R37-R41),
and the Dominican salary structures (R6, R56)."""

from odoo import api, fields, models
from odoo.exceptions import ValidationError

# The category of the rules that pay something (R37); a company's own category
# under it counts too.
EARNINGS = "DO_DEV"
YES_NO = [("yes", "Yes"), ("no", "No")]
# R8 of specs/l10n_do_payroll_statutory_pay.md: the kinds of payslips.
PAYSLIP_KINDS = [
    ("regular", "Regular"),
    ("vacation", "Vacation pay"),
    ("christmas", "Christmas salary"),
    ("settlement", "Settlement"),
    ("complement", "Complement"),
]
FLAGS = (
    "l10n_do_tss_base",
    "l10n_do_infotep_base",
    "l10n_do_isr",
    "l10n_do_irregular",
    "l10n_do_ordinary",
    "l10n_do_tss_field",
)


class HrSalaryRuleCategory(models.Model):
    _inherit = "hr.salary.rule.category"

    def _l10n_do_is_earnings(self):
        """Whether this category or one of its parents is the earnings one."""
        category = self
        while category:
            if category.code == EARNINGS:
                return True
            category = category.parent_id
        return False


class HrSalaryRule(models.Model):
    _inherit = "hr.salary.rule"  # pylint: disable=consider-merging-classes-inherited

    l10n_do_tss_base = fields.Selection(
        YES_NO + [("d7", "As decision D7 says")],
        string="Counts for the TSS base",
    )
    l10n_do_infotep_base = fields.Selection(
        YES_NO, string="Counts for the INFOTEP base"
    )
    l10n_do_isr = fields.Selection(
        [
            ("taxable", "Taxable"),
            ("exempt", "Exempt"),
            ("outside", "Outside the ISR base"),
        ],
        string="ISR",
    )
    l10n_do_irregular = fields.Selection(
        YES_NO,
        string="Irregular pay",
        help="Incentives, bonuses, overtime and other pay that is not paid every "
        "month: decision D6 says how its ISR is withheld.",
    )
    l10n_do_ordinary = fields.Selection(
        YES_NO,
        string="Ordinary salary",
        help="Counts as ordinary salary for the Christmas salary and severance.",
    )
    l10n_do_tss_field = fields.Selection(
        [
            ("salary", "Contributory salary"),
            ("other", "Other remuneration"),
            ("exempt", "Exempt income"),
            ("d7", "As decision D7 says"),
            ("none", "None"),
        ],
        string="Field of the TSS file",
    )
    l10n_do_exempt_code = fields.Char(
        string="Exempt income code",
        help="The code of the exempt income in the TSS file, for example 02.",
    )

    def _l10n_do_is_pay_item(self):
        self.ensure_one()
        return self.category_id._l10n_do_is_earnings()

    def _l10n_do_missing_flags(self):
        """The labels of the flags of R37 that this pay item still lacks."""
        self.ensure_one()
        if not self._l10n_do_is_pay_item():
            return []
        missing = [
            self._fields[name].get_description(self.env)["string"]
            for name in FLAGS
            if not self[name]
        ]
        if self.l10n_do_tss_field == "exempt" and not self.l10n_do_exempt_code:
            missing.append(
                self._fields["l10n_do_exempt_code"].get_description(self.env)["string"]
            )
        return missing

    def _l10n_do_flags_error(self):
        """The message of R41 for this rule, or None when its flags are set."""
        self.ensure_one()
        missing = self._l10n_do_missing_flags()
        if not missing:
            return None
        return self.env._(
            "The pay item «%(name)s» (%(code)s) cannot be used in a Dominican "
            "structure until these are set: %(flags)s.",
            name=self.name,
            code=self.code or "",
            flags=", ".join(missing),
        )

    @api.constrains(*FLAGS, "l10n_do_exempt_code", "category_id")
    def _check_l10n_do_flags(self):
        if self._name != "hr.salary.rule":
            return  # payslip lines inherit the rules' fields
        Structure = self.env["hr.payroll.structure"].sudo()
        for rule in self:
            linked = rule
            while linked.parent_rule_id:
                linked = linked.parent_rule_id
            if not Structure.search_count(
                [("l10n_do_kind", "!=", False), ("rule_ids", "in", linked.ids)]
            ):
                continue
            message = rule._l10n_do_flags_error()
            if message:
                raise ValidationError(message)


class HrPayrollStructure(models.Model):
    _inherit = "hr.payroll.structure"

    l10n_do_kind = fields.Selection(
        [
            ("monthly", "Monthly"),
            ("fortnightly", "Fortnightly"),
            ("offcycle", "Off-cycle"),
        ],
        string="Dominican payroll",
        help="The structure computes Dominican payslips: monthly, twice a month, "
        "or off-cycle (paid between regular payslips).",
    )

    @api.constrains("rule_ids", "l10n_do_kind")
    def _check_l10n_do_rules(self):
        for structure in self.filtered("l10n_do_kind"):
            for rule in structure.get_all_rules():
                message = rule._l10n_do_flags_error()
                if message:
                    raise ValidationError(message)

    def _l10n_do_kind(self):
        """The Dominican kind of this structure or of one of its parents."""
        self.ensure_one()
        for structure in reversed(self.get_structure_with_parents()):
            if structure.l10n_do_kind:
                return structure.l10n_do_kind
        return False
