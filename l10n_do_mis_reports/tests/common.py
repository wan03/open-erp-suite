# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
"""Fixtures of specs/l10n_do_mis_reports.md (acceptance tests, fixture DO-1).

All companies, RNCs (199... range) and amounts are fictional (R52).
"""

from odoo import Command, fields
from odoo.tests import TransactionCase

from odoo.addons.mis_builder.models.accounting_none import AccountingNone


class L10nDoMisReportsCommon(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.ref("base.DOP").active = True

    # ------------------------------------------------------------------
    # companies and entries
    # ------------------------------------------------------------------
    @classmethod
    def _create_do_company(cls, name, vat, fy_month=12, fy_day=31):
        company = cls.env["res.company"].create(
            {
                "name": name,
                "vat": vat,
                "country_id": cls.env.ref("base.do").id,
                "currency_id": cls.env.ref("base.DOP").id,
                "fiscalyear_last_month": str(fy_month),
                "fiscalyear_last_day": fy_day,
            }
        )
        cls.env.user.company_ids |= company
        # R51: the selectors are checked against Community's real chart
        cls.env["account.chart.template"].try_loading(
            "do", company=company, install_demo=False
        )
        return company

    @classmethod
    def _account(cls, company, code):
        account = (
            cls.env["account.account"]
            .with_company(company)
            .search([("code", "=", code), ("company_ids", "in", company.ids)])
        )
        assert len(account) == 1, f"account {code} not found"
        return account

    @classmethod
    def _bank_journal(cls, company):
        return cls.env["account.journal"].search(
            [("company_id", "=", company.id), ("type", "=", "bank")], limit=1
        )

    @classmethod
    def _general_journal(cls, company, name="Operaciones varias", code="OPV"):
        return cls.env["account.journal"].create(
            {"name": name, "code": code, "type": "general", "company_id": company.id}
        )

    @classmethod
    def _entry(cls, company, journal, date, lines, post=True, ref=None):
        """lines: [(account or code, debit, credit)]"""
        commands = []
        for account, debit, credit in lines:
            if isinstance(account, str):
                account = cls._account(company, account)
            commands.append(
                Command.create(
                    {
                        "account_id": account.id,
                        "name": ref or "/",
                        "debit": debit,
                        "credit": credit,
                    }
                )
            )
        move = (
            cls.env["account.move"]
            .with_company(company)
            .create(
                {
                    "move_type": "entry",
                    "journal_id": journal.id,
                    "date": fields.Date.to_date(date),
                    "ref": ref,
                    "line_ids": commands,
                }
            )
        )
        if post:
            move.action_post()
        return move

    @classmethod
    def _setup_do1(cls):
        """Fixture DO-1 and the second company of the spec."""
        cls.company = cls._create_do_company(
            "Comercial Ficticia del Caribe, SRL", "199000005"
        )
        c = cls.company
        cls.bank_journal = cls._bank_journal(c)
        cls.bank = cls.bank_journal.default_account_id
        cls.misc = cls._general_journal(c)
        bank = cls.bank
        e = cls._entry
        m = cls.misc
        e(c, m, "2025-01-02", [(bank, 1000000, 0), ("31010300", 0, 1000000)], ref="J1")
        e(c, m, "2025-01-10", [("12010201", 200000, 0), (bank, 0, 200000)], ref="J2")
        e(
            c,
            m,
            "2025-02-01",
            [("11050100", 400000, 0), ("11080101", 72000, 0), ("21010200", 0, 472000)],
            ref="J3",
        )
        e(
            c,
            m,
            "2025-03-15",
            [("11030201", 590000, 0), ("41010100", 0, 500000), ("21030102", 0, 90000)],
            ref="J4",
        )
        e(c, m, "2025-03-15", [("51010100", 300000, 0), ("11050100", 0, 300000)])
        e(c, m, "2025-06-30", [("61010100", 100000, 0), (bank, 0, 100000)], ref="J6")
        e(c, m, "2025-12-31", [("61040200", 20000, 0), ("12020200", 0, 20000)])
        e(c, m, "2025-12-31", [("71020200", 21600, 0), ("21030501", 0, 21600)])
        e(
            c,
            m,
            "2026-01-20",
            [("11050100", 150000, 0), ("11080101", 27000, 0), ("21010200", 0, 177000)],
            ref="K1",
        )
        e(c, m, "2026-02-10", [(bank, 590000, 0), ("11030201", 0, 590000)], ref="K2")
        e(c, m, "2026-03-01", [("21010200", 472000, 0), (bank, 0, 472000)], ref="K3")
        e(c, m, "2026-04-15", [("11030201", 150000, 0), ("41020200", 0, 150000)])
        e(c, m, "2026-04-28", [("21030501", 21600, 0), (bank, 0, 21600)], ref="K5")
        e(
            c,
            m,
            "2026-05-05",
            [("11030201", 236000, 0), ("41010100", 0, 200000), ("21030102", 0, 36000)],
            ref="K6",
        )
        e(c, m, "2026-05-05", [("51010100", 120000, 0), ("11050100", 0, 120000)])
        e(
            c,
            m,
            "2026-05-20",
            [("41030100", 10000, 0), ("21030102", 1800, 0), ("11030201", 0, 11800)],
            ref="K8",
        )
        e(c, m, "2026-05-20", [("11050100", 6000, 0), ("51010100", 0, 6000)], ref="K9")
        e(c, m, "2026-06-30", [("61010100", 120000, 0), (bank, 0, 120000)], ref="K10")
        e(c, m, "2026-07-01", [(bank, 300000, 0), ("22010100", 0, 300000)], ref="K11")
        e(c, m, "2026-09-30", [("61070300", 15000, 0), (bank, 0, 15000)], ref="K12")
        e(c, m, "2026-12-31", [("61040200", 40000, 0), ("12020200", 0, 40000)])
        e(c, m, "2026-12-31", [("71020200", 13770, 0), ("21030501", 0, 13770)])
        # D1, left in draft (R14)
        e(
            c,
            m,
            "2026-12-15",
            [("61020100", 9999, 0), (bank, 0, 9999)],
            post=False,
            ref="D1",
        )
        # Company 2 must never appear in company 1's reports (R44)
        cls.company2 = cls._create_do_company("Otra Empresa Ficticia, SRL", "199000013")
        c2 = cls.company2
        m2 = cls._general_journal(c2)
        bank2 = cls._bank_journal(c2).default_account_id
        e(c2, m2, "2026-03-01", [(bank2, 50000, 0), ("31010300", 0, 50000)])

    # ------------------------------------------------------------------
    # wizard and results
    # ------------------------------------------------------------------
    def _wizard(self, company=None, **vals):
        company = company or self.company
        wizard_model = self.env["l10n_do.financial.statement.wizard"].with_context(
            allowed_company_ids=(company | self.env.companies).ids
        )
        vals.setdefault("company_id", company.id)
        return wizard_model.create(vals)

    def _instance(self, statement, date_to, company=None, **vals):
        wizard = self._wizard(
            company=company, statement=statement, date_to=date_to, **vals
        )
        action = wizard.action_show()
        return wizard.env["mis.report.instance"].browse(action["res_id"])

    @staticmethod
    def _val(cell):
        if cell is None or cell.val is AccountingNone:
            return None
        return cell.val

    def _values(self, instance):
        """{kpi name: [value per column]} of the KPI rows (None = empty)."""
        matrix = instance._compute_matrix()
        res = {}
        for row in matrix.iter_rows():
            if row.account_id:
                continue
            res[row.kpi.name] = [self._val(c) for c in row.iter_cells()]
        return res

    def _details(self, instance):
        """{(kpi name, account code): [value per column]} of detail rows."""
        matrix = instance._compute_matrix()
        res = {}
        for row in matrix.iter_rows():
            if not row.account_id:
                continue
            account = (
                self.env["account.account"]
                .browse(row.account_id)
                .with_company(instance.company_id)
            )
            res[(row.kpi.name, account.code)] = [self._val(c) for c in row.iter_cells()]
        return res

    def _displayed_labels(self, instance):
        matrix = instance._compute_matrix()
        return [row["label"] for row in matrix.as_dict()["body"]]

    def assertAmounts(self, values, expected):
        """expected: {kpi: [col values]}; None = empty; "0e" = 0.00 or empty."""
        for kpi, cols in expected.items():
            self.assertIn(kpi, values, f"{kpi} is not a line of the template")
            for i, exp in enumerate(cols):
                got = values[kpi][i]
                msg = f"{kpi} column {i + 1}: got {got!r}, expected {exp!r}"
                if exp is None:
                    self.assertIsNone(got, msg)
                elif exp == "0e":
                    self.assertTrue(got is None or round(got, 2) == 0, msg)
                else:
                    self.assertIsNotNone(got, msg)
                    self.assertAlmostEqual(got, exp, places=2, msg=msg)
