# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import TOPIC, DominicanBinanceCommon

M21 = "Choose how this journal is reported to DGII before you enable Binance Pay."
M22 = "The new choice applies from now on. Reports already filed are not changed."


@tagged("post_install", "-at_install")
class TestDgiiDecision(DominicanBinanceCommon):
    def test_r110_topic_and_options(self):
        """R110, R16: a Dominican provider has the topic do_dgii_payment_method
        with the three options in the spec's order, each with its sources."""
        topic = self.provider_do._get_decision_topics()[TOPIC]
        self.assertTrue(topic["title"])
        options = topic["options"]
        self.assertEqual(
            [key for key, _label, _src in options], ["other", "barter", "bank"]
        )
        labels = {key: label for key, label, _src in options}
        self.assertEqual(labels["other"], "Other forms of sale")
        self.assertEqual(labels["barter"], "Barter")
        self.assertEqual(labels["bank"], "Cheque/transfer/deposit")
        sources = {key: src for key, _label, src in options}
        for text in (
            "607",
            "field 23",
            "Appendix B",
            "10 October 2023",
            "16 September 2024",
        ):
            self.assertIn(text, sources["other"])
        for text in ("field 22", "10 October 2023", "16 September 2024"):
            self.assertIn(text, sources["barter"])
        self.assertIn("field 18", sources["bank"])
        self.assertIn("R41", sources["bank"])
        self.assertIn("not an official rule", sources["bank"])

    def test_35_form_lists_three_options_none_chosen(self):
        """Test 35 (R110, R16): the form shows the three options with their
        sources; opening it chooses nothing and leaves the journal as it was."""
        self.assertEqual(self.journal_do.l10n_do_dgii_payment_method, "bank")
        wizard = self.open_form(self.provider_do)
        self.assertEqual(wizard.topic, TOPIC)
        self.assertEqual(wizard.line_ids.mapped("option"), ["other", "barter", "bank"])
        self.assertTrue(all(wizard.line_ids.mapped("sources")))
        self.assertFalse(self.dgii_decisions(self.provider_do))
        self.assertEqual(self.journal_do.l10n_do_dgii_payment_method, "bank")
        self.assertFalse(self.provider_do.l10n_do_binance_dgii_decided)

    def test_35_enable_refused_until_chosen(self):
        """Test 35 (R110, R111): in a DO company enabling is refused with M21;
        choosing "Otras formas de venta" sets the journal to `other`, records the
        decision with user, time and journal, and then enabling works."""
        provider = self.provider_do.with_user(self.admin)
        with self.assertRaises(UserError) as caught:
            provider.state = "enabled"
        self.assertEqual(str(caught.exception), M21)
        self.assertEqual(self.provider_do.state, "test")

        before = fields.Datetime.now().replace(microsecond=0)
        result = self.choose(self.provider_do, "other")
        self.assertEqual(result, {"type": "ir.actions.act_window_close"})
        self.assertEqual(self.journal_do.l10n_do_dgii_payment_method, "other")
        decision = self.dgii_decisions(self.provider_do)
        self.assertEqual(len(decision), 1)
        self.assertEqual(decision.option, "other")
        self.assertEqual(decision.option_label, "Other forms of sale")
        self.assertEqual(decision.journal_id, self.journal_do)
        self.assertEqual(decision.company_id, self.company_do)
        self.assertEqual(decision.user_id, self.admin)
        self.assertGreaterEqual(decision.decided_at, before)
        self.assertIn("field 23", decision.sources)
        self.assertTrue(self.provider_do.l10n_do_binance_dgii_decided)
        self.assertEqual(
            self.provider_do.l10n_do_binance_dgii_choice, "Other forms of sale"
        )

        provider.state = "enabled"
        self.assertEqual(self.provider_do.state, "enabled")

    def test_35_change_shows_m22(self):
        """Test 35 (R111): choosing "Permuta" later sets `barter`, shows M22 and
        marks the first decision replaced. The provider stays enabled."""
        self.choose(self.provider_do, "other")
        self.provider_do.with_user(self.admin).state = "enabled"
        first = self.dgii_decisions(self.provider_do)

        result = self.choose(self.provider_do, "barter")
        self.assertEqual(result["type"], "ir.actions.client")
        self.assertEqual(result["tag"], "display_notification")
        self.assertEqual(result["params"]["message"], M22)
        self.assertEqual(
            result["params"]["next"], {"type": "ir.actions.act_window_close"}
        )
        self.assertEqual(self.journal_do.l10n_do_dgii_payment_method, "barter")
        decisions = self.dgii_decisions(self.provider_do)
        self.assertEqual(len(decisions), 2)
        newest = decisions - first
        self.assertEqual(newest.option, "barter")
        self.assertEqual(first.superseded_by_id, newest)
        self.assertTrue(first.is_superseded)
        self.assertFalse(newest.superseded_by_id)
        self.assertEqual(self.provider_do.state, "enabled")
        self.assertEqual(self.provider_do.l10n_do_binance_dgii_choice, "Barter")

    def test_r111_new_journal_asks_again(self):
        """R111: the decision is per journal. With another journal, enabling is
        refused again; its decision does not replace the first journal's one.
        An enabled provider cannot be moved to an undecided journal (our
        design)."""
        journal_b = self.env["account.journal"].create(
            {
                "name": "Binance Ficticio",
                "code": "BNCF",
                "type": "bank",
                "company_id": self.company_do.id,
            }
        )
        self.choose(self.provider_do, "other")
        provider = self.provider_do.with_user(self.admin)
        provider.state = "enabled"
        with self.assertRaises(UserError) as caught:
            provider.journal_id = journal_b
        self.assertEqual(str(caught.exception), M21)

        provider.state = "test"
        provider.journal_id = journal_b
        self.assertFalse(self.provider_do.l10n_do_binance_dgii_decided)
        with self.assertRaises(UserError) as caught:
            provider.state = "enabled"
        self.assertEqual(str(caught.exception), M21)

        self.choose(self.provider_do, "bank")
        self.assertEqual(journal_b.l10n_do_dgii_payment_method, "bank")
        self.assertEqual(self.journal_do.l10n_do_dgii_payment_method, "other")
        decisions = self.dgii_decisions(self.provider_do)
        self.assertEqual(len(decisions), 2)
        self.assertFalse(decisions.superseded_by_id)
        self.assertEqual(decisions.journal_id, self.journal_do | journal_b)
        provider.state = "enabled"
        self.assertEqual(self.provider_do.state, "enabled")

        # Back to the first journal: its decision is still in force.
        provider.journal_id = self.journal_do
        self.assertEqual(self.provider_do.journal_id, self.journal_do)
        self.assertTrue(self.provider_do.l10n_do_binance_dgii_decided)

    def test_r111_journal_and_state_in_one_save(self):
        """R111: a new journal and the move to enabled saved together are
        checked against the new journal."""
        journal_b = self.env["account.journal"].create(
            {
                "name": "Binance Ficticio",
                "code": "BNCF",
                "type": "bank",
                "company_id": self.company_do.id,
            }
        )
        provider = self.provider_do.with_user(self.admin)
        provider.journal_id = journal_b
        self.choose(self.provider_do, "other")
        provider.journal_id = self.journal_do
        provider.write({"journal_id": journal_b.id, "state": "enabled"})
        self.assertEqual(self.provider_do.state, "enabled")
        provider.write({"state": "test"})
        with self.assertRaises(UserError) as caught:
            provider.write({"journal_id": self.journal_do.id, "state": "enabled"})
        self.assertEqual(str(caught.exception), M21)

    def test_r111_test_state_not_blocked(self):
        """R111: only the move to enabled is blocked; test state is not."""
        provider = self.provider_do.with_user(self.admin)
        provider.state = "disabled"
        provider.state = "test"
        self.assertEqual(self.provider_do.state, "test")
        self.assertFalse(self.dgii_decisions(self.provider_do))

    def test_r111_no_journal(self):
        """R110, R111: without a journal there is nothing to report: the choice
        is refused and so is enabling."""
        provider = self.provider_do.with_user(self.admin)
        provider.state = "disabled"
        provider.journal_id = False
        self.assertFalse(self.provider_do.journal_id)
        with self.assertRaises(UserError) as caught:
            self.choose(self.provider_do, "other")
        self.assertIn("journal", str(caught.exception))
        self.assertFalse(self.dgii_decisions(self.provider_do))
        self.assertEqual(self.journal_do.l10n_do_dgii_payment_method, "bank")
        # Community gives the provider the company's first bank journal again
        # when it leaves the disabled state; that journal is not decided.
        with self.assertRaises(UserError) as caught:
            provider.state = "enabled"
        self.assertEqual(str(caught.exception), M21)

    def test_35_us_company_not_asked(self):
        """Test 35 (R111): a company with country US is not asked: no topic, no
        notice, and enabling works with the eligibility acknowledgement only."""
        self.assertNotIn(TOPIC, self.provider_us._get_decision_topics())
        with self.assertRaises(UserError):
            self.open_form(self.provider_us)
        self.assertFalse(self.provider_us.l10n_do_binance_is_do)
        self.provider_us.with_user(self.admin).state = "enabled"
        self.assertEqual(self.provider_us.state, "enabled")
        self.assertFalse(self.dgii_decisions(self.provider_us))

    def test_r110_only_administrators(self):
        """R15, R110: only administrators choose; the decision cannot be edited
        afterwards, its journal included."""
        user = self.env["res.users"].create(
            {
                "name": "Contable Ficticia",
                "login": "contable_ficticia_s5",
                "company_id": self.company_do.id,
                "company_ids": [(6, 0, self.company_do.ids)],
                "group_ids": [(4, self.env.ref("account.group_account_manager").id)],
            }
        )
        with self.assertRaises(AccessError):
            self.open_form(self.provider_do, user=user)
        with self.assertRaises(AccessError):
            self.env["payment.provider.decision"].with_user(user)._record(
                self.provider_do, TOPIC, "other"
            )
        self.assertEqual(self.journal_do.l10n_do_dgii_payment_method, "bank")
        self.choose(self.provider_do, "other")
        decision = self.dgii_decisions(self.provider_do)
        other_journal = self.env["account.journal"].search(
            [("company_id", "=", self.company_do.id), ("id", "!=", self.journal_do.id)],
            limit=1,
        )
        with self.assertRaises(UserError):
            decision.sudo().write({"journal_id": other_journal.id})
        with self.assertRaises(UserError):
            decision.sudo().unlink()

    def test_r110_other_topics_not_scoped_by_journal(self):
        """R15: the eligibility acknowledgement still replaces the earlier one
        whatever the journal."""
        first = self.provider_do.binance_decision_ids.filtered(
            lambda d: d.topic == "binance_eligibility"
        )
        self.env["payment.provider.decision"].with_user(self.admin)._record(
            self.provider_do, "binance_eligibility", "confirmed"
        )
        self.assertTrue(first.superseded_by_id)
        self.assertFalse(first.superseded_by_id.journal_id)

    def test_r111_administrator_without_accounting_rights(self):
        """R111: an administrator without accounting rights gets M21, not an
        access error, and can still enable a US provider."""
        sysadmin = self.env["res.users"].create(
            {
                "name": "Sistemas Ficticio",
                "login": "sistemas_ficticio_s5",
                "company_id": self.company_do.id,
                "company_ids": [(6, 0, (self.company_do | self.company_us).ids)],
                "group_ids": [(6, 0, self.env.ref("base.group_system").ids)],
            }
        )
        self.assertFalse(sysadmin.has_group("account.group_account_invoice"))
        provider = self.provider_do.with_user(sysadmin)
        self.assertFalse(provider.l10n_do_binance_dgii_decided)
        with self.assertRaises(UserError) as caught:
            provider.state = "enabled"
        self.assertEqual(str(caught.exception), M21)
        # Without a journal yet, Community looks for the company's bank journal,
        # which this user cannot read.
        self.provider_do.state = "disabled"
        self.provider_do.journal_id = False
        with self.assertRaises(UserError) as caught:
            provider.state = "enabled"
        self.assertEqual(str(caught.exception), M21)
        self.provider_do.write({"journal_id": self.journal_do.id, "state": "test"})
        self.choose(self.provider_do, "other", user=sysadmin)
        self.assertEqual(self.journal_do.l10n_do_dgii_payment_method, "other")
        provider.state = "enabled"
        self.assertEqual(self.provider_do.state, "enabled")
        self.provider_us.with_user(sysadmin).state = "enabled"
        self.assertEqual(self.provider_us.state, "enabled")
