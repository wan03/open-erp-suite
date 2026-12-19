# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""End-to-end checks of the journal entries a start/end-date cut-off generates.

specs/oca-replacements.md, feature A9 (deferred revenue and expense, spread an
invoice line over months), rank P3 and R15: the port must generate the deferral
entries, not only the cut-off lines.
"""

from odoo import Command, fields

from odoo.addons.account_cutoff_base.tests.common import AccountCutoffCommon


class TestDeferralEntry(AccountCutoffCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.purchase_journal = cls.company_data["default_journal_purchase"]
        cls.sale_journal = cls.company_data["default_journal_sale"]
        # An expense account with no cut-off mapping, as a real chart has.
        cls.account_rent = cls.env["account.account"].create(
            {
                "name": "Rent (test)",
                "code": "613900",
                "account_type": "expense",
            }
        )

    def _post_invoice(self, move_type, journal, account, date, amount, start, end):
        invoice = self.env["account.move"].create(
            {
                "move_type": move_type,
                "partner_id": self.partner.id,
                "journal_id": journal.id,
                "invoice_date": date,
                "date": date,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Service over several months",
                            "quantity": 1,
                            "price_unit": amount,
                            "account_id": account.id,
                            "start_date": start,
                            "end_date": end,
                            "tax_ids": [],
                        }
                    )
                ],
            }
        )
        invoice.action_post()
        return invoice

    def _lines_by_account(self, move):
        return {
            line.account_id: (line.debit, line.credit, line.partner_id)
            for line in move.line_ids
        }

    def test_prepaid_revenue_entry_and_reversal(self):
        """A9: revenue invoiced in advance is deferred at the cut-off date.

        Invoice of 90.00 dated 2026-01-15 for a service from 2026-04-01 to
        2026-06-29 (90 days). At the 2026-04-30 cut-off, 60 days are still to
        come: the entry dated 2026-04-30 debits the revenue account 60.00 and
        credits the prepaid revenue account 60.00, and with automatic reversal
        it is reversed on 2026-05-01.
        """
        self._post_invoice(
            "out_invoice",
            self.sale_journal,
            self.account_revenue,
            "2026-01-15",
            90.0,
            "2026-04-01",
            "2026-06-29",
        )
        cutoff = self.env["account.cutoff"].create(
            {
                "company_id": self.company.id,
                "cutoff_type": "prepaid_revenue",
                "cutoff_date": "2026-04-30",
                "auto_reverse": True,
            }
        )
        cutoff.get_lines()
        self.assertEqual(cutoff.line_ids.total_days, 90)
        self.assertEqual(cutoff.line_ids.cutoff_days, 60)
        cutoff.create_move()

        self.assertEqual(cutoff.state, "done")
        move = cutoff.move_id
        self.assertEqual(move.state, "posted")
        self.assertEqual(move.date, fields.Date.to_date("2026-04-30"))
        self.assertEqual(move.journal_id, self.cutoff_journal)
        lines = self._lines_by_account(move)
        self.assertEqual(len(move.line_ids), 2)
        self.assertEqual(lines[self.account_revenue][:2], (60.0, 0.0))
        self.assertEqual(lines[self.account_revenue][2], self.partner)
        self.assertEqual(lines[self.account_prepaid_revenue][:2], (0.0, 60.0))

        reversal = cutoff.move_reversal_id
        self.assertEqual(reversal.state, "posted")
        self.assertEqual(reversal.date, fields.Date.to_date("2026-05-01"))
        rev_lines = self._lines_by_account(reversal)
        self.assertEqual(rev_lines[self.account_revenue][:2], (0.0, 60.0))
        self.assertEqual(rev_lines[self.account_prepaid_revenue][:2], (60.0, 0.0))

    def test_prepaid_expense_entry(self):
        """A9: an expense billed in advance is deferred at the cut-off date.

        Bill of 120.00 dated 2026-03-10 for rent from 2026-03-01 to 2026-04-29
        (60 days). At the 2026-03-31 cut-off, 29 days are still to come:
        120.00 x 29 / 60 = 58.00 moves from the rent account to the prepaid
        expense account.
        """
        self._post_invoice(
            "in_invoice",
            self.purchase_journal,
            self.account_rent,
            "2026-03-10",
            120.0,
            "2026-03-01",
            "2026-04-29",
        )
        cutoff = self.env["account.cutoff"].create(
            {
                "company_id": self.company.id,
                "cutoff_type": "prepaid_expense",
                "cutoff_date": "2026-03-31",
            }
        )
        cutoff.get_lines()
        self.assertEqual(cutoff.line_ids.cutoff_amount, 58.0)
        cutoff.create_move()

        move = cutoff.move_id
        self.assertEqual(move.state, "posted")
        self.assertEqual(move.date, fields.Date.to_date("2026-03-31"))
        lines = self._lines_by_account(move)
        self.assertEqual(len(move.line_ids), 2)
        self.assertEqual(lines[self.account_rent][:2], (0.0, 58.0))
        self.assertEqual(lines[self.account_prepaid_expense][:2], (58.0, 0.0))
        self.assertFalse(cutoff.move_reversal_id)

    def test_accrued_expense_entry(self):
        """A9: an expense of the period billed after the cut-off is accrued.

        Bill of 90.00 dated 2026-05-15 for rent from 2026-04-01 to 2026-06-29
        (90 days). At the 2026-04-30 cut-off, 30 days have passed: the entry
        debits the rent account 30.00 against the accrued expense account.
        """
        self._post_invoice(
            "in_invoice",
            self.purchase_journal,
            self.account_rent,
            "2026-05-15",
            90.0,
            "2026-04-01",
            "2026-06-29",
        )
        cutoff = self.env["account.cutoff"].create(
            {
                "company_id": self.company.id,
                "cutoff_type": "accrued_expense",
                "cutoff_date": "2026-04-30",
            }
        )
        cutoff.get_lines()
        self.assertEqual(cutoff.line_ids.cutoff_days, 30)
        cutoff.create_move()

        move = cutoff.move_id
        lines = self._lines_by_account(move)
        self.assertEqual(len(move.line_ids), 2)
        self.assertEqual(lines[self.account_rent][:2], (30.0, 0.0))
        self.assertEqual(lines[cutoff.cutoff_account_id][:2], (0.0, 30.0))
