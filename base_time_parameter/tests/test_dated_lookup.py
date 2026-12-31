# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Dated values on 19.0 (specs/hr-payroll-survey.md §6 H2 and §2.10; issue #239,
part 1.3): the value is the version in force on the date asked for, a company's own
parameter wins over a shared one, a missing value is an error and never a silent
zero, and the access rights hold."""

from datetime import date

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestDatedLookup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Parameter = cls.env["base.time.parameter"]
        cls.company_a = cls.env["res.company"].create({"name": "Prueba Uno SRL"})
        cls.company_b = cls.env["res.company"].create({"name": "Prueba Dos SRL"})
        cls.partner_model = cls.env["ir.model"]._get("res.partner")
        # A figure that changes on 2026-02-01, shared by every company.
        cls.cap = cls.Parameter.create(
            {
                "name": "Tope de prueba",
                "code": "TEST_CAP",
                "type": "float",
                "company_id": False,
                "version_ids": [
                    Command.create({"date_from": date(2025, 1, 1), "value": "100.0"}),
                    Command.create({"date_from": date(2026, 2, 1), "value": "200.0"}),
                ],
            }
        )

    def _get(self, code, on, **kwargs):
        return self.Parameter._get_from_model_code_date(
            "res.partner", code, on, **kwargs
        )

    def test_h2_day_before_of_after_change(self):
        """H2: the day before a change gives the old value, the day of the change
        and the day after give the new one."""
        self.assertEqual(self._get("TEST_CAP", date(2026, 1, 31)), 100.0)
        self.assertEqual(self._get("TEST_CAP", date(2026, 2, 1)), 200.0)
        self.assertEqual(self._get("TEST_CAP", date(2026, 2, 2)), 200.0)
        self.assertEqual(
            self._get("TEST_CAP", date(2026, 2, 2), get="date"), date(2026, 2, 1)
        )

    def test_h2_missing_parameter_is_an_error(self):
        """H2: asking for a parameter that does not exist raises a clear error
        naming the code and the date."""
        with self.assertRaisesRegex(UserError, "NO_SUCH_CODE.*2026-03-01"):
            self._get("NO_SUCH_CODE", date(2026, 3, 1))
        with self.assertRaisesRegex(UserError, "NO_SUCH_CODE"):
            self.env["res.partner"].get_time_parameter("NO_SUCH_CODE", date(2026, 3, 1))

    def test_h2_no_version_yet_is_an_error(self):
        """H2: a date before the first version has no value: an error, not
        zero."""
        with self.assertRaisesRegex(UserError, "TEST_CAP.*2024-12-31"):
            self.env["res.partner"].get_time_parameter("TEST_CAP", date(2024, 12, 31))

    def test_h2_missing_without_raising(self):
        """H2: a caller that asks not to raise gets None, never zero."""
        self.assertIsNone(
            self.env["res.partner"].get_time_parameter(
                "NO_SUCH_CODE", date(2026, 3, 1), raise_if_not_found=False
            )
        )

    def test_h2_zero_and_false_are_values(self):
        """H2: a version whose value is zero or false is a value, not a missing
        parameter."""
        self.Parameter.create(
            {
                "code": "TEST_ZERO",
                "type": "float",
                "company_id": False,
                "version_ids": [
                    Command.create({"date_from": date(2026, 1, 1), "value": "0.0"})
                ],
            }
        )
        self.Parameter.create(
            {
                "code": "TEST_FLAG",
                "type": "boolean",
                "company_id": False,
                "version_ids": [
                    Command.create({"date_from": date(2026, 1, 1), "value": "False"})
                ],
            }
        )
        self.assertEqual(self._get("TEST_ZERO", date(2026, 6, 1)), 0.0)
        self.assertIs(self._get("TEST_FLAG", date(2026, 6, 1)), False)
        self.assertEqual(
            self.env["res.partner"].get_time_parameter("TEST_ZERO", date(2026, 6, 1)),
            0.0,
        )

    def test_h2_company_value_wins_over_shared(self):
        """H2, several companies: a company's own parameter is used for that
        company; another company keeps the shared one."""
        self.Parameter.create(
            {
                "code": "TEST_CAP",
                "type": "float",
                "company_id": self.company_a.id,
                "version_ids": [
                    Command.create({"date_from": date(2026, 1, 1), "value": "150.0"})
                ],
            }
        )
        on = date(2026, 6, 1)
        Parameter = self.Parameter.with_context(
            allowed_company_ids=(self.company_a | self.company_b).ids
        )
        self.assertEqual(
            Parameter.with_company(self.company_a)._get_from_model_code_date(
                "res.partner", "TEST_CAP", on
            ),
            150.0,
        )
        self.assertEqual(
            Parameter.with_company(self.company_b)._get_from_model_code_date(
                "res.partner", "TEST_CAP", on
            ),
            200.0,
        )

    def test_h2_each_company_its_own_value(self):
        """H2, several companies: two companies with the same code each get their
        own value, and the record's company decides, not the user's current
        company."""
        for company, value in ((self.company_a, "1.1"), (self.company_b, "1.3")):
            self.Parameter.create(
                {
                    "code": "TEST_RATE",
                    "type": "float",
                    "company_id": company.id,
                    "version_ids": [
                        Command.create({"date_from": date(2026, 1, 1), "value": value})
                    ],
                }
            )
        partner_b = self.env["res.partner"].create(
            {"name": "Socio de prueba", "company_id": self.company_b.id}
        )
        env_a = partner_b.with_context(
            allowed_company_ids=[self.company_a.id, self.company_b.id]
        )
        self.assertEqual(env_a.env.company, self.company_a)
        self.assertEqual(env_a.get_time_parameter("TEST_RATE", date(2026, 6, 1)), 1.3)
        self.assertEqual(
            env_a.env["res.partner"].get_time_parameter("TEST_RATE", date(2026, 6, 1)),
            1.1,
        )

    def test_h2_value_of_another_company_is_not_used(self):
        """H2, several companies: a company with no parameter of its own and no
        shared one gets an error, not another company's value."""
        self.Parameter.create(
            {
                "code": "TEST_ONLY_A",
                "type": "float",
                "company_id": self.company_a.id,
                "version_ids": [
                    Command.create({"date_from": date(2026, 1, 1), "value": "5.0"})
                ],
            }
        )
        with self.assertRaises(UserError):
            self.Parameter.with_company(self.company_b)._get_from_model_code_date(
                "res.partner", "TEST_ONLY_A", date(2026, 6, 1)
            )

    def test_h2_access_rights(self):
        """H2, access rights: only managers of time parameters change them; a
        plain internal user cannot read them; a manager sees the shared
        parameters and those of their companies, not another company's."""
        manager = new_test_user(
            self.env,
            login="tp_manager",
            groups="base.group_user,base_time_parameter.group_time_parameter",
            company_id=self.company_a.id,
            company_ids=[Command.set(self.company_a.ids)],
        )
        plain = new_test_user(self.env, login="tp_plain", groups="base.group_user")
        own_b = self.Parameter.create(
            {"code": "TEST_B", "type": "float", "company_id": self.company_b.id}
        )
        with self.assertRaises(AccessError):
            self.Parameter.with_user(plain).search([]).read(["code"])
        with self.assertRaises(AccessError):
            self.Parameter.with_user(plain).create({"code": "TEST_X"})
        visible = self.Parameter.with_user(manager).search([])
        self.assertIn(self.cap, visible)
        self.assertNotIn(own_b, visible)
        created = self.Parameter.with_user(manager).create(
            {
                "code": "TEST_NEW",
                "version_ids": [
                    Command.create({"date_from": date(2026, 1, 1), "value": "3"})
                ],
            }
        )
        self.assertEqual(created.company_id, self.company_a)
        self.assertEqual(
            self.Parameter.with_user(manager)._get_from_model_code_date(
                "res.partner", "TEST_CAP", date(2026, 6, 1)
            ),
            200.0,
        )
