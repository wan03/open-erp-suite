# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Acceptance tests 36 and 37 of specs/payroll_payment_batch.md (section I,
R66-R73): how long former employees keep their payslips in the portal."""

from unittest.mock import patch

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, TransactionCase, freeze_time, tagged

from .common import ELENA, D, PayrollPortalData, PortalPageMixin

ADVISER = "Abogada laboral (ficticia)"
P_M1 = (
    "Tus volantes de pago no están disponibles en este momento. Consulta con "
    "Recursos Humanos de Prueba Pagos SRL."
)


def p_m2(day):
    return (
        "Tu acceso a los volantes de pago de Prueba Pagos SRL terminó el "
        f"{day}. Puedes pedir copias a Recursos Humanos."
    )


class FormerCase(PayrollPortalData):
    @classmethod
    def _choose(cls, code, date_from, days=0, company=None, user=None, **extra):
        """A choice recorded by the payroll manager (R70)."""
        Policy = cls.env["payroll.portal.former.policy"].with_user(user or cls.manager)
        values = {
            "option_id": cls._option(code).id,
            "days": days,
            "date_from": date_from,
            "adviser": ADVISER,
            "company_id": (company or cls.company).id,
        }
        values.update(extra)
        return Policy.with_company(company or cls.company).create(values)

    @classmethod
    def _option(cls, code):
        return cls.env["payroll.portal.former.option"].search(
            [("code", "=", code)], limit=1
        )

    def _elena_sees_all(self, day):
        self.assertEqual(self._visible(self.elena_user, day), self.s131 | self.s121)

    def _visible(self, user, day):
        return self.env["hr.payslip"]._payroll_portal_visible(user, today=day)

    def _notices(self, user, day):
        es = self.env(context=dict(self.env.context, lang="es_DO"))
        return es["hr.payslip"]._payroll_portal_scope(user, today=day)[1]


@tagged("post_install", "-at_install")
class TestFormerEmployees(FormerCase, TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_portal()

    def test_36a_undecided(self):
        """Test 36 (a) (R68): while nothing is decided, Elena sees none of her
        payslips and reads P-M1; the settings page shows P-I2 with 1. Ana, a
        current employee, is unaffected."""
        day = D(2026, 7, 15)
        self.assertFalse(self._visible(self.elena_user, day))
        self.assertEqual(self._notices(self.elena_user, day), [P_M1])
        self.assertEqual(self._visible(self.ana_user, day), self.s101 | self.s091)
        self.assertEqual(self._notices(self.ana_user, day), [])
        # Before her departure she was a current employee.
        self._elena_sees_all(D(2026, 6, 30))
        with freeze_time("2026-07-15 12:00:00"):
            page = (
                self.env["payroll.portal.settings"]
                .with_user(self.manager)
                .with_company(self.company)
                .with_context(lang="es_DO")
                .create({})
            )
            self.assertEqual(page.former_count, 1)
            self.assertEqual(page.policy_in_force, "Sin decidir")
            self.assertEqual(
                page.policy_warning,
                "Aún no se ha decidido si los ex empleados pueden ver sus volantes. "
                "Mientras tanto no los ven. Ex empleados con acceso al portal: 1.",
            )

    def test_36b_to_e_choices(self):
        """Test 36 (b)-(e) (R67, R70, R71): a period of 90 days from
        2026-07-01, then "ends on leaving" from 2026-07-15, then "no limit"
        from 2026-07-16; the history keeps the three choices."""
        self._choose("plazo", D(2026, 7, 1), days=90)
        self._elena_sees_all(D(2026, 7, 15))
        self._elena_sees_all(D(2026, 9, 28))
        self.assertFalse(self._visible(self.elena_user, D(2026, 9, 29)))
        self.assertEqual(
            self._notices(self.elena_user, D(2026, 9, 29)), [p_m2("28/09/2026")]
        )
        self._choose("al_terminar", D(2026, 7, 15))
        self.assertFalse(self._visible(self.elena_user, D(2026, 7, 15)))
        self.assertEqual(
            self._notices(self.elena_user, D(2026, 7, 15)), [p_m2("30/06/2026")]
        )
        # The earlier choice still applies before the later one starts.
        self._elena_sees_all(D(2026, 7, 14))
        self._choose("sin_limite", D(2026, 7, 16))
        self._elena_sees_all(D(2030, 1, 1))
        # (e) The history, to the payroll manager.
        with freeze_time("2026-07-16 12:00:00"):
            page = (
                self.env["payroll.portal.settings"]
                .with_user(self.manager)
                .with_company(self.company)
                .with_context(lang="es_DO")
                .create({})
            )
            self.assertEqual(page.policy_in_force, "Sin límite")
            self.assertFalse(page.policy_warning)
        history = page.policy_ids
        self.assertEqual(
            history.mapped("option_id.code"), ["sin_limite", "al_terminar", "plazo"]
        )
        for choice in history:
            self.assertEqual(choice.user_id, self.manager)
            self.assertEqual(choice.adviser, ADVISER)
            self.assertTrue(choice.decided_at)
        plazo = history.filtered(lambda choice: choice.option_id.code == "plazo")
        self.assertEqual(plazo.days, 90)

    def test_36e_never_edited(self):
        """Test 36 (e) (R67, R70): a choice is never edited or deleted; a
        choice needs an adviser; "Sin decidir" cannot be chosen."""
        choice = self._choose("plazo", D(2026, 7, 1), days=90)
        with self.assertRaises(UserError):
            choice.with_user(self.manager).write({"days": 30})
        with self.assertRaises(UserError):
            choice.sudo().write({"adviser": "Otra persona"})
        with self.assertRaises(AccessError):
            choice.with_user(self.manager).unlink()
        with self.assertRaises(UserError):
            choice.sudo().unlink()
        for adviser in ("", "   "):
            with self.assertRaises(ValidationError):
                self._choose("al_terminar", D(2026, 8, 1), adviser=adviser)
        with self.assertRaises(ValidationError):
            self.env["payroll.portal.former.policy"].with_user(self.manager).create(
                {
                    "option_id": self._option("al_terminar").id,
                    "date_from": D(2026, 8, 1),
                    "company_id": self.company.id,
                }
            )
        for days in (0, 3651):
            with self.assertRaises(ValidationError):
                self._choose("plazo", D(2026, 8, 1), days=days)
        self.assertEqual(
            set(
                self.env["payroll.portal.former.option"]
                .search([("code", "!=", False)])
                .mapped("code")
            ),
            {"al_terminar", "plazo", "sin_limite"},
        )
        # Only payroll managers choose.
        with self.assertRaises(AccessError):
            self._choose("sin_limite", D(2026, 8, 1), user=self.officer)

    def test_66_options_with_basis(self):
        """R66, R67, Q8: the options ship with their basis, in Spanish, and
        none is chosen for the company."""
        es = self.env(context=dict(self.env.context, lang="es_DO"))
        Option = es["payroll.portal.former.option"]
        names = {
            option.code: (option.name, option.basis)
            for option in Option.search([("code", "!=", False)])
        }
        self.assertEqual(names["al_terminar"][0], "Termina al salir de la empresa")
        self.assertEqual(names["plazo"][0], "Sigue durante un plazo")
        self.assertEqual(names["sin_limite"][0], "Sin límite")
        self.assertIn("Ley 172-13, arts. 5.5 y 13", names["al_terminar"][1])
        self.assertIn("arts. 701 a 704", names["plazo"][1])
        self.assertIn("arts. 5.2 d y 10", names["sin_limite"][1])
        self.assertFalse(
            self.env["payroll.portal.former.policy"].search(
                [("company_id", "=", self.company.id)]
            )
        )

    def test_36_policy_per_company(self):
        """R70: a choice applies to its company only."""
        other = self._company("Prueba Otra SRL", code="O")
        self.manager.company_ids |= other
        self._choose("sin_limite", D(2026, 7, 1), company=other)
        self.assertFalse(self._visible(self.elena_user, D(2026, 7, 15)))

    def test_37_archived(self):
        """Test 37 (R69, R72): Felipe, with no departure date, is archived on
        2026-07-10; with "ends on leaving" his payslip is hidden on
        2026-07-11. Unarchived, he sees it again."""
        felipe_user = self._user(
            "felipe.portal@prueba.example", "Felipe Ejemplo Núñez", "base.group_portal"
        )
        felipe = self._employee("Felipe Ejemplo Núñez", 35000.0, felipe_user)
        slip = self._payslip(felipe, "SLIP/181", 2026, 6)
        self._choose("al_terminar", D(2026, 7, 1))
        with freeze_time("2026-07-10 15:00:00"):
            felipe.action_archive()
        self.assertEqual(felipe.payroll_portal_archive_date, D(2026, 7, 10))
        self.assertEqual(self._visible(felipe_user, D(2026, 7, 10)), slip)
        self.assertFalse(self._visible(felipe_user, D(2026, 7, 11)))
        self.assertEqual(
            self._notices(felipe_user, D(2026, 7, 11)), [p_m2("10/07/2026")]
        )
        felipe.action_unarchive()
        self.assertFalse(felipe.payroll_portal_archive_date)
        self.assertEqual(self._visible(felipe_user, D(2026, 7, 11)), slip)

    def test_72_departure_cleared(self):
        """R72: clearing Elena's departure date makes her current again."""
        self.elena.departure_date = False
        self._elena_sees_all(D(2026, 7, 15))

    def test_64_no_email_while_hidden(self):
        """R64: no email for a payslip the former-employee policy hides."""
        self.company.payroll_portal_notify = True
        with freeze_time("2026-07-15 12:00:00"):
            slip = self._payslip(self.elena, "SLIP/191", 2026, 6)
        self.assertFalse(
            self.env["mail.mail"].search(
                [("model", "=", "hr.payslip"), ("res_id", "=", slip.id)]
            )
        )


@tagged("post_install", "-at_install")
class TestFormerPages(FormerCase, PortalPageMixin, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_portal()

    def _on(self, day):
        """Pages requested on ``day`` (R71: the policy applies on each
        request, with that day's date)."""
        Payslip = type(self.env["hr.payslip"])
        return patch.object(Payslip, "_payroll_portal_today", return_value=day)

    def _page_text(self, response):
        return " ".join(self._tree(response).text_content().split())

    def test_36_pages(self):
        """Test 36 (R68, R71): Elena's list shows P-M1 while nothing is
        decided and her payslip pages answer 404; with 90 days, her list
        shows both payslips until 2026-09-28 and P-M2 from 2026-09-29."""
        self.authenticate(ELENA, ELENA)
        with self._on(D(2026, 7, 15)):
            page = self.url_open("/my/payslips")
            self.assertEqual(self._numbers(page), [])
            self.assertIn(P_M1, self._page_text(page))
            self.assertNotIn("Todavía no tienes", page.text)
            for slip in self.s121 | self.s131:
                self.assertEqual(
                    self.url_open(f"/my/payslips/{slip.id}").status_code, 404
                )
                self.assertEqual(
                    self.url_open(f"/my/payslips/{slip.id}/pdf").status_code, 404
                )
            card = self._links(self.url_open("/my"), "/my/payslips")
            self.assertTrue(" ".join(card[0].text_content().split()).startswith("0 "))
        self._choose("plazo", D(2026, 7, 1), days=90)
        with self._on(D(2026, 9, 28)):
            page = self.url_open("/my/payslips")
            self.assertEqual(self._numbers(page), ["SLIP/131", "SLIP/121"])
            self.assertEqual(
                self.url_open(f"/my/payslips/{self.s131.id}").status_code, 200
            )
        with self._on(D(2026, 9, 29)):
            page = self.url_open("/my/payslips")
            self.assertEqual(self._numbers(page), [])
            self.assertIn(p_m2("28/09/2026"), self._page_text(page))
            self.assertEqual(
                self.url_open(f"/my/payslips/{self.s131.id}/pdf").status_code, 404
            )
