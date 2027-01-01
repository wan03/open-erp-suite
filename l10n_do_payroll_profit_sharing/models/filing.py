# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R70-R72 of specs/l10n_do_payroll_filings.md: the INFOTEP bonus file (BO), a
filed document of the TSS files' module. Its lines are the month's profit
sharing, and the incentives when DP4 says so, of every payslip in force
(R21), former workers included; its layout is Appendix A.4."""

from odoo import Command, fields, models

from odoo.addons.l10n_do_payroll_tss.models import tss_format as fmt

BO = "BO"
# R67: the items subject to the INFOTEP 0.5 %.
BONUS = "DO_BONIF"
INCENTIVES = "DO_INC"
DP4_BOTH = "participacion_e_incentivos"


class PayrollFiling(models.Model):
    _inherit = "l10n_do.payroll.filing"

    kind = fields.Selection(
        selection_add=[(BO, "BO: INFOTEP bonus report")],
        ondelete={BO: "cascade"},
    )

    def _l10n_do_compute_lines(self):
        self.ensure_one()
        if self.kind != BO:
            return super()._l10n_do_compute_lines()
        return self._l10n_do_bo_lines()

    def _l10n_do_outputs(self, answers):
        self.ensure_one()
        if self.kind != BO:
            return super()._l10n_do_outputs(answers)
        return [(self._l10n_do_bo_file_name(), self._l10n_do_bo_bytes(), "text/plain")]

    def _l10n_do_checks(self):
        self.ensure_one()
        if self.kind != BO:
            return super()._l10n_do_checks()
        checks, answers, collector = super()._l10n_do_checks()
        self._l10n_do_bo_checks(checks)
        return checks, answers, collector

    # Lines (R70, R71) --------------------------------------------------------------

    @staticmethod
    def _l10n_do_bo_amount(payslip):
        """R67, R70: the payslip's amounts subject to the 0.5 %: DO_BONIF, and
        DO_INC when the payslip resolved DP4 as participacion_e_incentivos."""
        codes = {BONUS}
        dp4 = payslip.l10n_do_decision_ids.filtered(lambda d: d.code == "DP4")
        if dp4[:1].option_code == DP4_BOTH:
            codes.add(INCENTIVES)
        return sum(
            (
                fmt.money(line.total)
                for line in payslip.line_ids
                if line.code in codes
            ),
            fmt.ZERO,
        )

    def _l10n_do_bo_lines(self):
        """R70: one line per employee whose payslips in force add up to more
        than zero, ordered by document type and number."""
        payslips = self._l10n_do_payslips_in_force()
        values = []
        for employee in payslips.employee_id:
            own = payslips.filtered(lambda p, employee=employee: p.employee_id == employee)
            total = sum((self._l10n_do_bo_amount(p) for p in own), fmt.ZERO)
            if total <= fmt.ZERO:
                continue
            values.append(self._l10n_do_bo_line_values(employee, own, total))
        values.sort(key=lambda v: (v["id_type"] or "", v["id_number"] or ""))
        for sequence, line in enumerate(values, start=1):
            line["sequence"] = sequence
        return values

    def _l10n_do_bo_line_values(self, employee, payslips, total):
        """R71: identity and names as R24, from the latest payslip."""
        employee = employee.sudo()
        latest = payslips.sorted(lambda p: (p.date_from, p.id))[-1]
        version = latest.contract_id.sudo()
        id_type, number = self._l10n_do_identity(latest, version)
        values = {
            "employee_id": employee.id,
            "version_id": version.id,
            "payslip_ids": [Command.set(payslips.ids)],
            "id_type": id_type,
            "id_number": number,
            "bonus_amount": float(total),
        }
        if id_type == "P":
            values.update(
                first_names=employee.l10n_do_tss_first_names or False,
                last_name1=employee.l10n_do_tss_last_name1 or False,
                last_name2=employee.l10n_do_tss_last_name2 or False,
                sex={"male": "M", "female": "F"}.get(version.sex, False),
                birthday=employee.birthday,
            )
        return values

    # Checks (R47 for BO) -----------------------------------------------------------

    def _l10n_do_bo_checks(self, checks):
        """T-E1, T-E2, T-E3, T-E10 and the checks of each line."""
        rnc = self._l10n_do_company_rnc()
        if len(rnc) not in (9, 11):
            checks.add(
                "error",
                "T-E1",
                self.env._(
                    "The RNC or cédula of the company must have 9 or 11 digits; it "
                    "has «%(value)s».",
                    value=self.company_id.vat or "",
                ),
            )
        unconfirmed = self._l10n_do_unconfirmed_payslips()
        if unconfirmed:
            checks.add("error", "T-E2", self._l10n_do_unconfirmed_message(unconfirmed))
        if not self.line_ids:
            checks.add("error", "T-E3", self.env._("The document has no line."))
        seen = {}
        for line in self.line_ids:
            line._l10n_do_bo_checks(checks)
            key = (line.id_type, line.id_number)
            if line.id_type and key in seen:
                checks.add(
                    "error",
                    "T-E10",
                    self.env._(
                        "%(employee)s appears more than once in the document "
                        "(document %(type)s %(number)s, also on the line of "
                        "%(other)s).",
                        employee=line._l10n_do_name(),
                        type=line.id_type,
                        number=line.id_number or "",
                        other=seen[key]._l10n_do_name(),
                    ),
                    line.employee_id,
                )
            seen.setdefault(key, line)

    # The file (R72, Appendix A.4) --------------------------------------------------

    def _l10n_do_bo_file_name(self):
        """R72: ``<RNC>_<MMAAAA>_BO.txt``."""
        return f"{self._l10n_do_company_rnc()}_{self.period_code}_{BO}.txt"

    def _l10n_do_bo_records(self):
        header = (
            "E"
            + BO
            + fmt.right(self._l10n_do_company_rnc(), 11)
            + fmt.period(self.date_from)
        )
        details = [
            line._l10n_do_bo_record()
            for line in self.line_ids.sorted(lambda x: (x.sequence, x.id))
        ]
        summary = "S" + str(len(details) + 2).zfill(6)
        return [header, *details, summary]

    def _l10n_do_bo_bytes(self):
        company = self.company_id
        return fmt.write_records(
            self._l10n_do_bo_records(),
            company.l10n_do_tss_encoding,
            company.l10n_do_tss_line_end,
        )


class TssLine(models.Model):
    _inherit = "l10n_do.payroll.tss.line"

    bonus_amount = fields.Float(string="Bonus amount", digits=(16, 2))

    def _l10n_do_bo_checks(self, checks):
        """The line checks of R47 marked for BO: T-E4 to T-E9, T-E11 to
        T-E13 and T-E17."""
        self.ensure_one()
        name = self._l10n_do_name()
        employee = self.employee_id
        self._l10n_do_check_identity(checks, name, employee)
        self._l10n_do_check_names(checks, name, employee)
        self._l10n_do_check_amounts(checks, name, employee, {})
        self._l10n_do_check_encoding(checks, name, employee)

    def _l10n_do_file_amounts(self, written):
        if self.filing_id.kind != BO:
            return super()._l10n_do_file_amounts(written)
        return [(self._l10n_do_label("bonus_amount"), fmt.money(self.bonus_amount))]

    def _l10n_do_bo_record(self):
        """Appendix A.4: the document type in position 2 (R20.2), the person,
        and the amount."""
        self.ensure_one()
        return "D" + self._l10n_do_person() + fmt.amount(self.bonus_amount)
