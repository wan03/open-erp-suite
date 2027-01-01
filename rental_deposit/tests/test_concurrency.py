# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Two payments of the same deposit at once, and a settlement confirmed
twice at once, in two real database transactions.

As Community's own concurrency tests do (account's sequence tests), the data
is committed in a separate cursor and removed afterwards."""

from psycopg2 import errors as pg_errors

from odoo import SUPERUSER_ID, Command, api
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestConcurrency(TransactionCase):
    def setUp(self):
        super().setUp()
        with self.env.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            company = env.ref("base.main_company")
            self.saved = {
                fname: company[fname]
                for fname in (
                    "rental_deposit_account_id",
                    "rental_deposit_send_receipt",
                    "rental_deposit_send_settlement",
                    "rental_tax_treatment_deposit",
                )
            }
            account = (
                env["account.account"]
                .with_company(company)
                .create(
                    {
                        "code": "DPCT01",
                        "name": "Depósitos (prueba de concurrencia)",
                        "account_type": "liability_current",
                        "reconcile": True,
                        "company_ids": [Command.set(company.ids)],
                    }
                )
            )
            outstanding = (
                env["account.account"]
                .with_company(company)
                .create(
                    {
                        "code": "DPCT02",
                        "name": "Caja (prueba de concurrencia)",
                        "account_type": "asset_cash",
                        "company_ids": [Command.set(company.ids)],
                    }
                )
            )
            journal = env["account.journal"].create(
                {
                    "name": "Caja de prueba de concurrencia",
                    "code": "DPCT",
                    "type": "cash",
                    "company_id": company.id,
                    "default_account_id": outstanding.id,
                }
            )
            for line in (
                journal.inbound_payment_method_line_ids
                | journal.outbound_payment_method_line_ids
            ):
                line.payment_account_id = outstanding
            company.sudo().write(
                {
                    "rental_deposit_account_id": account.id,
                    "rental_deposit_send_receipt": False,
                    "rental_deposit_send_settlement": False,
                    "rental_tax_treatment_deposit": "guarantee",
                }
            )
            partner = env["res.partner"].create({"name": "Cliente Concurrente"})
            order = env["sale.order"].create(
                {"partner_id": partner.id, "company_id": company.id}
            )
            deposit = env["rental.deposit"].create({"order_id": order.id})
            deposit.write({"requested_at": "2027-02-25 10:00:00"})
            env.cr.commit()
            self.data = {
                "company": company.id,
                "account": account.id,
                "outstanding": outstanding.id,
                "journal": journal.id,
                "partner": partner.id,
                "order": order.id,
                "deposit": deposit.id,
            }
        self.envs = [
            api.Environment(self.env.registry.cursor(), SUPERUSER_ID, {})
            for _i in range(3)
        ]
        self.addCleanup(self._clean_up)

    def _clean_up(self):
        for env in self.envs:
            env.cr.rollback()
            env.cr.close()
        with self.env.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            deposit = env["rental.deposit"].browse(self.data["deposit"])
            payments = deposit.payment_ids
            moves = payments.move_id | deposit.move_ids
            moves.line_ids.remove_move_reconcile()
            moves.filtered(lambda m: m.state == "posted").button_draft()
            attachments = env["ir.attachment"].search(
                [("res_model", "=", "rental.deposit"), ("res_id", "=", deposit.id)]
            )
            payments.write({"state": "draft"})
            payments.unlink()
            moves.exists().unlink()
            attachments.unlink()
            deposit.application_ids.unlink()
            env.cr.execute("DELETE FROM rental_deposit WHERE id = %s", [deposit.id])
            env["sale.order"].browse(self.data["order"]).unlink()
            env["res.partner"].browse(self.data["partner"]).unlink()
            env["account.journal"].browse(self.data["journal"]).unlink()
            company = env["res.company"].browse(self.data["company"])
            company.sudo().write(
                {
                    fname: value.id if hasattr(value, "id") else value
                    for fname, value in self.saved.items()
                }
            )
            env["account.account"].browse(
                [self.data["account"], self.data["outstanding"]]
            ).unlink()
            env.cr.commit()

    def _register(self, env, amount):
        deposit = env["rental.deposit"].browse(self.data["deposit"])
        journal = env["account.journal"].browse(self.data["journal"])
        return deposit._rental_deposit_register_payment(
            journal,
            journal.inbound_payment_method_line_ids[:1],
            amount,
            "2027-02-28",
        )

    def _settle(self, env):
        deposit = env["rental.deposit"].browse(self.data["deposit"])
        journal = env["account.journal"].browse(self.data["journal"])
        return deposit._rental_deposit_settle(
            "2027-03-05",
            [],
            journal,
            journal.outbound_payment_method_line_ids[:1],
        )

    def test_two_payments_at_once(self):
        """Two payments of the same deposit registered at the same time: the
        second transaction does not work on the amounts it read before the
        first committed. It fails with a serialisation error (Odoo retries
        the request); retried, both are counted, with receipts -1 and -2, and
        the deposit account holds both."""
        env0, env1, env2 = self.envs
        env1.cr.execute("SELECT 1")  # start the second transaction first
        self._register(env2, 6000.0)
        env2.cr.commit()
        with (
            mute_logger("odoo.sql_db"),
            self.assertRaises(pg_errors.SerializationFailure),
        ):
            self._register(env1, 6000.0)
        env1.cr.rollback()
        env1.invalidate_all()
        self._register(env1, 6000.0)
        env1.cr.commit()
        deposit = env0["rental.deposit"].browse(self.data["deposit"])
        self.assertEqual(deposit.amount_received, 12000.0)
        self.assertEqual(deposit.amount_held, 12000.0)
        self.assertEqual(
            sorted(deposit.payment_ids.mapped("rental_deposit_receipt_number")),
            [f"{deposit.name}-1", f"{deposit.name}-2"],
        )
        lines = env0["account.move.line"].search(
            [("account_id", "=", self.data["account"]), ("parent_state", "=", "posted")]
        )
        self.assertEqual(-sum(lines.mapped("balance")), deposit.amount_held)

    def test_settlement_confirmed_twice_at_once(self):
        """A settlement confirmed twice at the same time is done once: the
        second fails, and retried, it is refused because nothing is held."""
        env0, env1, env2 = self.envs
        self._register(env2, 10000.0)
        env2.cr.commit()
        env1.cr.execute("SELECT 1")
        self._settle(env2)
        env2.cr.commit()
        with (
            mute_logger("odoo.sql_db"),
            self.assertRaises(pg_errors.SerializationFailure),
        ):
            self._settle(env1)
        env1.cr.rollback()
        env1.invalidate_all()
        with self.assertRaises(Exception) as error:
            self._settle(env1)
        self.assertIn("holds nothing to settle", str(error.exception))
        env1.cr.rollback()
        deposit = env0["rental.deposit"].browse(self.data["deposit"])
        self.assertEqual(deposit.state, "settled")
        self.assertEqual(deposit.amount_refunded, 10000.0)
        self.assertEqual(
            len(deposit.payment_ids.filtered(lambda p: p.payment_type == "outbound")),
            1,
        )
        lines = env0["account.move.line"].search(
            [("account_id", "=", self.data["account"]), ("parent_state", "=", "posted")]
        )
        self.assertEqual(sum(lines.mapped("balance")), 0.0)
