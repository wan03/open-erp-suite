from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from odoo.addons.l10n_do_ecf_receiver.tests import fixtures

from . import import_fixtures as imp
from .common import F31_NAME, ImportCommon

F32_NAME = "199009029E320000000201.xml"
SETTINGS = "l10n_do_ecf.import.settings"
LOG = "l10n_do_ecf.import.setting_log"


@tagged("post_install_l10n", "post_install", "-at_install")
class TestSettings(ImportCommon):
    """Acceptance tests 16, 17 and 24; R2, R4, R35-R39."""

    def choose(self, user=None, **values):
        wizard = self.env[SETTINGS].with_user(user or self.marta).create(values)
        wizard.action_save()
        self.env.invalidate_all()
        return wizard

    def history(self, setting):
        return self.env[LOG].search(
            [("company_id", "=", self.company.id), ("setting", "=", setting)],
            order="id",
        )

    def purchase_tax(self, xmlid):
        return (
            self.env["account.chart.template"]
            .with_company(self.company)
            .ref(xmlid, raise_if_not_found=False)
        )

    def choice_activities(self):
        return self.env["mail.activity"].search(
            [("summary", "=", "Choose the e-CF import settings")]
        )

    # ------------------------------------------------------------------
    # R2, R4, R36.2, R39, test 24
    # ------------------------------------------------------------------

    def test_r2_switch_requirements(self):
        """R2: issuing on and a usable certificate, listed in one message; the
        reception switch is not needed."""
        self.company.l10n_do_ecf_rcv_enabled = False
        self.company.l10n_do_ecf_imp_enabled = False
        self.company.l10n_do_ecf_imp_enabled = True
        self.assertTrue(self.company.l10n_do_ecf_imp_enabled)
        other = self.setup_other_company(name="Sin Emision SRL")["company"]
        with self.assertRaises(ValidationError) as caught:
            other.l10n_do_ecf_imp_enabled = True
        message = str(caught.exception)
        self.assertIn("e-CF issuing", message)
        self.assertIn("certificate", message)

    def test_r39_preset_and_r4_rights(self):
        """R39: S3 preset to no_bill by the module; R4, test 24: Luis can read
        but not change the switch, S1-S3 or the limit."""
        self.assertEqual(self.company.l10n_do_ecf_imp_dgii_rejected, "no_bill")
        self.assertFalse(self.company.l10n_do_ecf_imp_dgii_rejected_by_id)
        self.assertTrue(self.company.l10n_do_ecf_imp_dgii_rejected_at)
        self.assertFalse(self.company.l10n_do_ecf_imp_type32)
        self.assertFalse(self.company.l10n_do_ecf_imp_currency_rate)
        wizard = self.env[SETTINGS].with_user(self.luis).create({})
        self.assertFalse(wizard.can_edit)
        self.assertIn("Ley 32-23, Art. 20", wizard.dgii_rejected_info)
        self.assertEqual(wizard.type32_info, "Not chosen yet")
        company = self.company.with_user(self.luis)
        self.assertTrue(company.l10n_do_ecf_imp_enabled)
        for values in (
            {"l10n_do_ecf_imp_enabled": False},
            {"l10n_do_ecf_imp_daily_limit": 5},
            {"l10n_do_ecf_imp_type32": "cost"},
            {"l10n_do_ecf_imp_currency_rate": "document"},
            {"l10n_do_ecf_imp_dgii_rejected": "flag"},
        ):
            with self.assertRaises(AccessError):
                company.write(values)
            with self.assertRaises(AccessError):
                company._l10n_do_ecf_imp_set(values)
        with self.assertRaises(AccessError):
            self.choose(user=self.luis, type32="cost")
        self.assertFalse(self.company.l10n_do_ecf_imp_type32)
        self.assertFalse(self.env[LOG].search([]))

    def test_r36_history(self):
        """R36.2: who and when; one history line per change that nobody can
        edit or delete; a chosen setting cannot be cleared."""
        wizard = self.choose(type32="cost")
        self.assertEqual(self.company.l10n_do_ecf_imp_type32, "cost")
        self.assertEqual(self.company.l10n_do_ecf_imp_type32_by_id, self.marta)
        self.assertTrue(self.company.l10n_do_ecf_imp_type32_at)
        wizard = self.env[SETTINGS].with_user(self.marta).create({})
        self.assertTrue(wizard.type32_info.startswith("Chosen by Marta Gerente on "))
        self.assertTrue(wizard.history_ids)
        self.choose(type32="credit")
        lines = self.history("type32")
        self.assertEqual(
            [(r.old_value or False, r.new_value) for r in lines],
            [(False, "cost"), ("cost", "credit")],
        )
        self.assertEqual(lines.user_id, self.marta)
        for user in (self.marta, self.env.user):
            with self.assertRaises(UserError):
                lines[0].with_user(user).write({"new_value": "refuse"})
            with self.assertRaises(UserError):
                lines[0].with_user(user).unlink()
        with self.assertRaises(AccessError):
            lines.with_user(self.luis).read(["new_value"])
        with self.assertRaises(UserError):
            self.company.l10n_do_ecf_imp_type32 = False

    def test_24_other_company_and_rights(self):
        """Test 24: a user of another company only cannot read the batches; a
        user without invoicing rights cannot upload."""
        _action, batch = self.upload([(F31_NAME, self.f31())])
        other = self.setup_second_company()["company"]
        stranger = self._make_user(
            "Otro Usuario",
            "otro.usuario",
            [
                self.env.ref("account.group_account_manager"),
                self.env.ref("base.group_user"),
            ],
            companies=other,
        )
        self.assertFalse(self.Batch.with_user(stranger).search([("id", "=", batch.id)]))
        with self.assertRaises(AccessError):
            batch.with_user(stranger).read(["name"])
        with self.assertRaises(AccessError):
            batch.line_ids[:1].with_user(stranger).read(["name"])
        employee = self._make_user(
            "Empleado Ficticio", "empleado", [self.env.ref("base.group_user")]
        )
        with self.assertRaises(AccessError):
            self.upload([(F31_NAME, self.f31())], user=employee)

    # ------------------------------------------------------------------
    # 16: type 32
    # ------------------------------------------------------------------

    def test_16a_waiting(self):
        """R36.3: S1 not chosen: waiting, no record, no bill, one activity a
        day per company and setting."""
        _action, batch = self.upload([(F32_NAME, self.ecf(imp.f32()))])
        line = batch.line_ids
        self.assertEqual(line.state, "waiting_setting")
        self.assertEqual(line.waiting_setting, "type32")
        self.assertEqual(
            self.es(line).reason_message,
            "En espera de configuración: Facturas de consumo (tipo 32) de proveedores",
        )
        self.assertFalse(self.received_record("E320000000201"))
        self.assertFalse(line.bill_id)
        activities = self.choice_activities()
        self.assertIn(self.marta, activities.user_id)
        self.assertTrue(
            all(
                u.has_group("account.group_account_manager") for u in activities.user_id
            )
        )
        count = len(activities)
        values = imp.with_values(imp.f32(), Encabezado__IdDoc__eNCF="E320000000202")
        _action, batch2 = self.upload([("otra.xml", self.ecf(values))])
        self.assertEqual(batch2.line_ids.state, "waiting_setting")
        self.assertEqual(len(self.choice_activities()), count)

    def _type32_bill(self, choice):
        _action, batch = self.upload([(F32_NAME, self.ecf(imp.f32()))])
        self.choose(type32=choice)
        self.run_import_cron()
        return batch.line_ids

    def test_16b_cost(self):
        """R37 cost: the cost tax; 606 field 14 = 180.00, field 15 = 0.00; a
        later change of S1 leaves the bill alone."""
        line = self._type32_bill("cost")
        self.assertEqual(line.state, "imported")
        bill = line.bill_id
        cost_tax = self.purchase_tax("tax_18_property_cost")
        self.assertEqual(self.product_lines(bill).tax_ids, cost_tax)
        self.assertAlmostEqual(bill.amount_total, 1180.0)
        record = line.received_id
        self.assertNotIn("totals_mismatch", record.reason_ids.mapped("code"))
        self.assertEqual(record.dgii_state, "accepted")
        bill.action_post()
        fields_606 = self._606_fields(bill)
        self.assertEqual(fields_606[13], "180.00", "606 field 14")
        self.assertIn(fields_606[14], ("", "0.00"), "606 field 15")
        self.choose(type32="credit")
        self.assertEqual(self.product_lines(bill).tax_ids, cost_tax, "R36.5")

    def _606_fields(self, bill):
        report = self.env["l10n_do_dgii.report"].create(
            {"company_id": self.company.id, "format": "606", "period": "202611"}
        )
        report.action_generate()
        rows = report.line_ids.filtered(lambda r: r.move_id == bill)
        self.assertEqual(len(rows), 1, report.finding_ids.mapped("message"))
        fields_606 = rows.line_text.split("|")
        self.assertEqual(fields_606[3], "E320000000201")
        return fields_606

    def test_16c_credit(self):
        """R37 credit: the mapped ITBIS; 606 field 15 = 180.00."""
        line = self._type32_bill("credit")
        bill = line.bill_id
        self.assertEqual(self.product_lines(bill).tax_ids, self.tax_18_purch)
        bill.action_post()
        fields_606 = self._606_fields(bill)
        self.assertEqual(fields_606[14], "180.00", "606 field 15")
        self.assertIn(fields_606[13], ("", "0.00"), "606 field 14")

    def test_16d_refuse(self):
        """R37 refuse"""
        line = self._type32_bill("refuse")
        self.assertEqual((line.state, line.reason_code), ("refused", "type32_refused"))
        self.assertFalse(line.bill_id)

    def test_16e_note_on_type32(self):
        """R37: a type-34 note on a type-32 e-CF follows S1."""
        values = fixtures.note("34", "E340000000210", "E320000000201", "3", "1180.00")
        values["Encabezado"]["Totales"] = imp.f32()["Encabezado"]["Totales"]
        values["DetallesItems"] = imp.f32()["DetallesItems"]
        _action, batch = self.upload([("nota.xml", self.ecf(values))])
        self.assertEqual(batch.line_ids.state, "waiting_setting")
        self.choose(type32="cost")
        self.run_import_cron()
        line = batch.line_ids
        self.assertEqual(line.state, "imported")
        self.assertEqual(
            self.product_lines(line.bill_id).tax_ids,
            self.purchase_tax("tax_18_property_cost"),
        )

    # ------------------------------------------------------------------
    # 17: other currency
    # ------------------------------------------------------------------

    def _company_rate(self):
        usd = self.env.ref("base.USD")
        self.env["res.currency.rate"].create(
            {
                "name": "2026-11-10",
                "currency_id": usd.id,
                "company_id": self.company.id,
                "inverse_company_rate": 59.0,
            }
        )
        return usd

    def test_17a_waiting(self):
        _action, batch = self.upload([("usd.xml", self.ecf(imp.usd()))])
        self.assertEqual(batch.line_ids.state, "waiting_setting")
        self.assertEqual(batch.line_ids.waiting_setting, "currency_rate")

    def test_17b_document_rate(self):
        usd = self._company_rate()
        self.choose(currency_rate="document")
        _action, batch = self.upload([("usd.xml", self.ecf(imp.usd()))])
        bill = batch.line_ids.bill_id
        self.assertEqual(bill.currency_id, usd)
        self.assertAlmostEqual(bill.amount_total, 118.0)
        self.assertAlmostEqual(bill.invoice_currency_rate, 1 / 60.5, places=6)
        self.assertAlmostEqual(bill.amount_total_signed, -7139.0, places=2)

    def test_17c_company_rate(self):
        usd = self._company_rate()
        self.choose(currency_rate="company")
        _action, batch = self.upload([("usd.xml", self.ecf(imp.usd()))])
        line = batch.line_ids
        bill = line.bill_id
        self.assertEqual(bill.currency_id, usd)
        self.assertAlmostEqual(bill.amount_total, 118.0)
        self.assertAlmostEqual(bill.invoice_currency_rate, 1 / 59.0, places=6)
        self.assertAlmostEqual(bill.amount_total_signed, -6962.0, places=2)
        self.assertNotIn("totals_mismatch", line.received_id.reason_ids.mapped("code"))

    def test_17d_inactive_currency(self):
        """R38: no active currency: no waiting; the receiver's DOP fallback."""
        self.env.ref("base.HTG").active = False
        _action, batch = self.upload([("htg.xml", self.ecf(imp.usd("HTG")))])
        line = batch.line_ids
        self.assertEqual(line.state, "imported")
        bill = line.bill_id
        self.assertEqual(bill.currency_id, self.company.currency_id)
        self.assertIn("currency_unknown", line.received_id.reason_ids.mapped("code"))
