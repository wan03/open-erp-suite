# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R90 (H3 section L) and test A8 for terminations: who may read a
termination, and that its chatter, its activities and its certificate tell
nobody else anything about it."""

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged
from odoo.tools import mute_logger

from .common import TERMINATION, D, DoTerminationCase

PAYEE = "l10n_do.payroll.termination.payee"
REPORT = "l10n_do_payroll_termination.report_certificado_trabajo"


@tagged("post_install", "-at_install")
class TestAccess(DoTerminationCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.lucia = cls.env["res.partner"].create({"name": "Lucía Vidal Ejemplo"})

    def setUp(self):
        super().setUp()
        self.record = self.termination(self.ana, D(2026, 9, 30))
        self.choose(self.record, "desahucio_empleador")
        self.record.with_user(self.officer).action_confirm()
        self.flush_tracking()
        self.message = self.record.message_ids.filtered("tracking_value_ids")[:1]
        self.assertTrue(self.message)

    def outsiders(self):
        return (self.hr_user, self.accountant, self.ana_user)

    def test_a8_outsiders_read_nothing(self):
        """A8, R90: an HR user, an accountant and Ana's own user get an access
        error reading, searching or printing Ana's termination, its payees or
        its chatter; no menu leads to it."""
        menu = self.env.ref("l10n_do_payroll_termination.menu_terminations")
        for user in self.outsiders():
            with self.subTest(user=user.login):
                for model in (TERMINATION, PAYEE):
                    with self.assertRaises(AccessError), mute_logger("odoo.models"):
                        self.env[model].with_user(user).search_read([], ["id"], limit=1)
                with self.assertRaises(AccessError), mute_logger("odoo.models"):
                    self.record.with_user(user).read(["reason"])
                with self.assertRaises(AccessError), mute_logger("odoo.models"):
                    self.env["ir.actions.report"].with_user(user)._render_qweb_html(
                        REPORT, self.record.ids
                    )
                messages = self.env["mail.message"].with_user(user)
                self.assertFalse(
                    messages.search([("model", "=", TERMINATION)]),
                    "the chatter of a termination is not theirs to read",
                )
                with self.assertRaises(AccessError), mute_logger("odoo.models"):
                    self.message.with_user(user).read(["body", "tracking_value_ids"])
                menus = self.env["ir.ui.menu"].with_user(user).load_menus(debug=False)
                self.assertNotIn(menu.id, menus)

    def test_a8_officer_reads_and_confirms(self):
        """A8, R90: the payroll officer reads Ana's termination (Ventas, the
        department they manage) and Tomás's (no department) and confirms
        them; not Bruno's (Administración). The manager reads all three."""
        tomas = self.termination(self.tomas, D(2026, 9, 30))
        self.choose(tomas, "mutuo_consentimiento")
        tomas.with_user(self.officer).action_confirm()
        bruno = self.termination(self.bruno, D(2026, 9, 30), user=self.manager)
        Termination = self.env[TERMINATION].with_user(self.officer)
        self.assertEqual(Termination.search([]), self.record | tomas)
        self.assertEqual(
            self.record.with_user(self.officer).reason, "desahucio_empleador"
        )
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            bruno.with_user(self.officer).read(["employee_id"])
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            self.termination(self.bruno, D(2026, 10, 31))
        self.assertEqual(
            self.env[TERMINATION].with_user(self.manager).search([]),
            self.record | tomas | bruno,
        )

    def test_r90_other_company(self):
        """R90 (H3 R93): a termination belongs to its company; a payroll
        manager of another company does not see it."""
        other = self.env["res.company"].create(
            {
                "name": "Otra Empresa de Prueba",
                "country_id": self.env.ref("base.do").id,
                "currency_id": self.env.ref("base.DOP").id,
            }
        )
        # account_payment_base_oca refuses a payment provider of a company
        # without a bank journal.
        self.env["account.journal"].create(
            {"name": "Banco", "code": "BNO", "type": "bank", "company_id": other.id}
        )
        manager = new_test_user(
            self.env,
            login="otra_admin",
            name="Administradora de otra empresa",
            groups="base.group_user,payroll.group_payroll_manager",
            company_id=other.id,
            company_ids=[Command.set(other.ids)],
        )
        Termination = (
            self.env[TERMINATION]
            .with_user(manager)
            .with_context(allowed_company_ids=other.ids)
        )
        self.assertFalse(Termination.search([]))
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            self.record.with_env(Termination.env).read(["reason"])

    def test_r90_activities_only_for_readers(self):
        """R90: an activity on a termination can be assigned only to someone
        who may read it (the activity shows the record's name to its
        assignee and makes them a follower)."""
        todo = self.env.ref("mail.mail_activity_data_todo")
        Activity = self.env["mail.activity"].with_user(self.officer)
        model_id = self.env["ir.model"]._get_id(TERMINATION)
        for user in self.outsiders():
            with self.subTest(user=user.login):
                with self.assertRaises(UserError):
                    Activity.create(
                        {
                            "res_model_id": model_id,
                            "res_id": self.record.id,
                            "activity_type_id": todo.id,
                            "summary": "Preparar la liquidación",
                            "user_id": user.id,
                        }
                    )
                self.assertFalse(
                    self.env["mail.activity"]
                    .with_user(user)
                    .search([("res_model", "=", TERMINATION)])
                )
        activity = Activity.create(
            {
                "res_model_id": model_id,
                "res_id": self.record.id,
                "activity_type_id": todo.id,
                "summary": "Preparar la liquidación",
                "user_id": self.manager.id,
            }
        )
        self.assertEqual(activity.user_id, self.manager)
        with self.assertRaises(UserError):
            activity.write({"user_id": self.hr_user.id})
        self.record.with_user(self.officer).activity_schedule(
            "mail.mail_activity_data_todo", user_id=self.officer.id
        )
        with self.assertRaises(UserError):
            self.record.with_user(self.officer).activity_schedule(
                "mail.mail_activity_data_todo", user_id=self.hr_user.id
            )

    def test_r90_followers_and_recipients_only_readers(self):
        """R90: only people who may read the termination follow it or receive
        its messages; a contact without a user (the payee, the employee's own
        contact) neither."""
        Record = self.record.with_user(self.officer)
        for partner in (
            self.hr_user.partner_id,
            self.ana_user.partner_id,
            self.lucia,
            self.ana.work_contact_id,
        ):
            with self.subTest(partner=partner.name):
                with self.assertRaises(UserError):
                    Record.message_subscribe(partner_ids=partner.ids)
                with self.assertRaises(UserError):
                    Record.message_post(body="Aviso", partner_ids=partner.ids)
        self.assertNotIn(self.hr_user.partner_id, self.record.message_partner_ids)
        Record.message_subscribe(partner_ids=self.manager.partner_id.ids)
        self.assertIn(self.manager.partner_id, self.record.message_partner_ids)
        Record.message_post(body="Aviso", partner_ids=self.manager.partner_id.ids)

    def test_r90_chatter_says_only_the_choice(self):
        """R71, R90: the chatter logs the reason's changes and the state; it
        posts nothing on the employee."""
        tracked = self.record.message_ids.tracking_value_ids.field_id.mapped("name")
        self.assertIn("reason", tracked)
        self.assertIn("state", tracked)
        self.assertFalse(
            self.env["mail.message"]
            .search([("model", "=", "hr.employee"), ("res_id", "=", self.ana.id)])
            .filtered(lambda m: "Desahucio" in (m.body or "")),
        )
