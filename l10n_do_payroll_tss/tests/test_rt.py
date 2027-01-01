# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Step F5 of specs/l10n_do_payroll_filings.md: the ISR correction RT
(R43-R46); acceptance test 18, and test 20 for the RT."""

import socket
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from .common import D, example, sha256
from .test_am_ar import AmArCase, record_of

B4_SHA256 = "8b374b732afb6b9dbf153f29ce2f3a3431493d38b75a67a0889639f4b00c2ec3"
T_E20 = (
    "Confirme que la notificación de pago de la TSS de este período está pagada "
    "antes de generar la rectificativa."
)
# Positions of Appendix A.3, 0-based slices of a detail record.
RT_SALARY_ISR = slice(167, 183)
RT_BALANCE = slice(242, 258)


@tagged("post_install", "-at_install")
class TestRt(AmArCase):
    def test_18_rt_example_b4(self):
        """Test 18 (R43-R46, T-E20): without the payment tick, Generar archivo
        fails with T-E20; with it, the file is Appendix B.4."""
        self.march()
        self.answers()
        rt = self.filing("RT", user=self.officer)
        with self.assertRaises(UserError) as error:
            rt.action_generate()
        self.assertIn(f"T-E20: {T_E20}", str(error.exception))
        self.assertMessage(rt, "T-E20", T_E20, severity="error")
        self.assertEqual(rt.state, "draft")

        self.assertEqual(
            rt.with_context(lang="es_DO")
            ._fields["rt_payment_confirmed"]
            .get_description(rt.env)["string"],
            "La notificación de pago de la TSS del período está pagada",
        )
        rt.with_user(self.officer).rt_payment_confirmed = True
        self.assertEqual(rt.rt_payment_confirmed_by_id, self.officer)
        self.assertTrue(rt.rt_payment_confirmed_at)
        rt.with_user(self.officer).action_generate()
        content = self.content(rt)
        self.assertEqual(content, example("B4_RT_032026.txt"))
        self.assertEqual(len(content), 1089)
        self.assertEqual(sha256(content), B4_SHA256)
        self.assertEqual(rt.file_name, "RT_199000013_032026.txt")
        self.assertEqual(rt.state, "generated")
        self.assertFalse(self.checks(rt, "T-E20"))
        # DT2 and DT4 do not apply to an RT (R44).
        self.assertFalse(rt.decision_ids)

    def test_r44_no_dt2_or_dt4(self):
        """R44: an RT needs neither DT2 nor DT4: without them it is still
        Appendix B.4."""
        self.march()
        self.answers(DT2=None, DT4=None)
        rt = self.filing("RT")
        rt.rt_payment_confirmed = True
        self.assertFalse(self.checks(rt, "T-E16"))
        rt.action_generate()
        self.assertEqual(self.content(rt), example("B4_RT_032026.txt"))

    def test_r44_balance_follows_dt3(self):
        """R44: Saldo a favor follows DT3 in the RT too."""
        self.credit(self.ana, "saldo_favor_ir13")
        self.confirm(self.ana, 2026, 3)
        self.answers()
        rt = self.filing("RT")
        rt.rt_payment_confirmed = True
        rt.action_generate()
        ana = record_of(self.content(rt), b"99900000011", start=3)
        self.assertEqual(ana[RT_SALARY_ISR], b"0000000060000.00")
        self.assertEqual(ana[RT_BALANCE], b"0000000003486.65")
        self._record_answer("DT3", "disponible", D(2026, 3, 1))
        rt = self.filing("RT")
        rt.rt_payment_confirmed = True
        rt.action_generate()
        ana = record_of(self.content(rt), b"99900000011", start=3)
        self.assertEqual(ana[RT_BALANCE], b"0000000005000.00")

    def test_r43_pensioner_worker_type(self):
        """R43: Tipo trabajador is P when the income type is 0006, N
        otherwise."""
        self.frank.version_id.l10n_do_tss_income_type = "0006"
        self.carla.version_id.l10n_do_tss_income_type = "0003"
        self.march()
        self.answers()
        rt = self.filing("RT")
        rt.rt_payment_confirmed = True
        rt.action_generate()
        content = self.content(rt)
        self.assertEqual(record_of(content, b"X0000001", start=3)[:3], b"DPP")
        self.assertEqual(record_of(content, b"99900000037", start=3)[:3], b"DNC")
        self.assertEqual(record_of(content, b"99900000011", start=3)[:3], b"DNC")

    def test_r46_every_employee_and_t_w6(self):
        """R46, T-W6: an RT lists every employee of the period; a second RT
        warns that it replaces the first; an AM of the period does not
        count."""
        self.march()
        self.answers()
        self.generated("AM")
        first = self.filing("RT")
        self.assertEqual(len(first.line_ids), 4)
        self.assertFalse(self.checks(first, "T-W6"))
        self.assertFalse(self.checks(first, "T-W1"))
        self.assertFalse(self.checks(first, "T-W2"))
        first.rt_payment_confirmed = True
        first.action_generate()
        second = self.filing("RT")
        self.assertMessage(
            second,
            "T-W6",
            "Ya existe RT 032026 para este período",
            severity="warning",
        )

    def test_r47_rt_checks(self):
        """R47 on an RT: T-E12 looks at the ISR fields only; T-E2 stops
        Calcular."""
        self.march()
        self.answers()
        rt = self.filing("RT")
        rt.rt_payment_confirmed = True
        frank = self.line_of(rt, self.frank)
        frank.write({"salary_isr": 0.0, "salary_ss": 50000.0})
        rt.action_check()
        self.assertMessage(rt, "T-E12", "Frank Extranjero Lima", employee=self.frank)
        self.assertFalse(self.checks(rt, "T-E21"))

        self.payslip(self.bruno, 2026, 4)
        april = self.filing("RT", month=4, compute=False)
        with self.assertRaises(UserError) as error:
            april.action_compute()
        self.assertIn("Bruno Inventado Gómez", str(error.exception))

    def test_r45_tick_on_the_form(self):
        """R45: the tick shows on the RT form only, and whoever ticks it is
        kept; a generated RT keeps it."""
        self.march()
        self.answers()
        with Form(self.Filing.with_user(self.officer)) as form:
            form.kind = "AM"
            with self.assertRaises(AssertionError):
                form.rt_payment_confirmed = True
        with Form(self.Filing.with_user(self.officer)) as form:
            form.period_month = "3"
            form.period_year = 2026
            form.kind = "RT"
            form.rt_payment_confirmed = True
        rt = form.record
        self.assertEqual(
            (rt.kind, rt.rt_payment_confirmed, rt.rt_payment_confirmed_by_id),
            ("RT", True, self.officer),
        )
        rt.action_compute()
        rt.action_generate()
        with self.assertRaises(UserError):
            rt.write({"rt_payment_confirmed": False})

    def test_20_no_network_rt(self):
        """Test 20 (R3) for test 18: with outgoing connections blocked, the RT
        is computed, generated and downloaded."""
        self.march()
        self.answers()
        with patch.object(
            socket.socket, "connect", side_effect=OSError("network blocked")
        ):
            rt = self.filing("RT")
            rt.rt_payment_confirmed = True
            rt.action_generate()
            action = rt.action_download()
        self.assertEqual(rt.file_sha256, B4_SHA256)
        self.assertEqual(action["type"], "ir.actions.act_url")
