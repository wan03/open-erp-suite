# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from freezegun import freeze_time

from odoo.tests import tagged

from .common import (
    LanguageModelCommon,
    catch_language_model_error,
    fake_language_model,
    make_request,
)


@tagged("post_install", "-at_install")
class TestMonthlyLimits(LanguageModelCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["language_model_provider"], ["es_ES"], overwrite=True
        )

    def _call(self, user=None, request=None):
        return self.pf.with_user(user or self.u1)._generate(request or make_request())

    def _refused(self, fake, user=None, request=None):
        received = len(fake.requests)
        error = catch_language_model_error(self, self._call, user, request)
        self.assertEqual(len(fake.requests), received, "nothing must be sent")
        self.assertEqual(error.kind, "budget")
        log = error.log.sudo()
        self.assertEqual((log.status, log.error_kind), ("refused", "budget"))
        self.assertFalse(log.sent)
        return error

    @freeze_time("2026-12-01 00:00:01")
    def test_07_company_requests(self):
        """Test 7 (R52): the company's request limit counts sent rows of the
        current UTC month only."""
        self.c1.language_model_monthly_requests = 2
        self.make_log("2026-11-30 23:59:59", user=self.u2)
        self.make_log("2026-12-01 00:00:00", user=self.u2)
        self.make_log("2026-12-01 00:00:00", user=self.u2)
        # Rows that do not count: not sent, connection tests, other company.
        self.make_log("2026-12-01 00:00:00", sent=False, status="refused")
        self.make_log("2026-12-01 00:00:00", purpose="connection_test")
        self.make_log("2026-12-01 00:00:00", company=self.c2)
        with fake_language_model() as fake:
            error = self._refused(fake)
            self.assertEqual(error.detail, "requests")
            self.assertEqual(
                error.user_message(self.env(context={"lang": "en_US"})),
                "The monthly limit of requests of Comercial Ejemplo SRL was reached.",
            )
            self.c1.language_model_monthly_requests = 3
            fake.answer("Enviado")
            self._call()
        self.assertEqual(len(fake.requests), 1)

    @freeze_time("2026-12-15 12:00:00")
    def test_08_user_requests(self):
        """Test 8 (R52): the per-user limit."""
        self.c1.language_model_user_monthly_requests = 1
        self.make_log("2026-12-02 09:00:00", user=self.u1)
        with fake_language_model() as fake:
            error = self._refused(fake, user=self.u1)
            self.assertEqual(error.detail, "user_requests")
            self.assertIn(
                "solicitudes de Ana Prueba",
                error.user_message(self.env(context={"lang": "es_ES"})),
            )
            fake.answer("Enviado")
            self._call(user=self.u2)
        self.assertEqual(len(fake.requests), 1)

    @freeze_time("2026-12-15 12:00:00")
    def test_09_cost(self):
        """Test 9 (R52, R53): the cost limit with the estimate of the request;
        reaching the limit exactly is allowed."""
        self.c1.language_model_monthly_cost = 1.0
        request = make_request(system_text="S" * 1000, user_text="U" * 3000)
        spent = self.make_log("2026-12-03 09:00:00", cost_company=0.50)
        with fake_language_model() as fake:
            error = self._refused(fake, request=request)
            self.assertEqual(error.detail, "cost")
            self.assertEqual(
                error.user_message(self.env(context={"lang": "es_ES"})),
                "Se alcanzó el límite mensual de gasto de Comercial Ejemplo SRL.",
            )
            spent.sudo().write({"cost_company": 0.40})
            fake.answer("Enviado", input_tokens=10, output_tokens=10)
            self._call(request=request)
        self.assertEqual(len(fake.requests), 1)

    def test_52_zero_means_no_limit(self):
        """R52: 0 means no limit."""
        self.c1.write(
            {
                "language_model_monthly_requests": 0,
                "language_model_user_monthly_requests": 0,
                "language_model_monthly_cost": 0.0,
            }
        )
        for _i in range(3):
            self.make_log(self.env.cr.now(), cost_company=100.0)
        with fake_language_model() as fake:
            fake.answer("Enviado")
            self._call()
        self.assertEqual(len(fake.requests), 1)
