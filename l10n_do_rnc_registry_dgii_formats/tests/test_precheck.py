from unittest.mock import patch

from freezegun import freeze_time

from odoo.sql_db import Cursor
from odoo.tests import tagged

from odoo.addons.l10n_do_dgii_formats.tests.common import DgiiCommon
from odoo.addons.l10n_do_rnc_registry.tests.common import RncCommon
from odoo.addons.l10n_do_rnc_registry.tests.fixtures import L1, L2, csv_zip

NUMBERS = ("199000005", "199000013", "199000021", "199000064", "99900000037")


@freeze_time("2026-11-30 12:00:00")
@tagged("post_install_l10n", "post_install", "-at_install")
class TestPrecheck(RncCommon, DgiiCommon):
    """Section J of specs/l10n_do_rnc_registry.md; company and set-up as in
    l10n_do_dgii_formats' tests, with this spec's fictional numbers (R80)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.with_context(no_vat_validation=True).write(
            {"name": "Compradora Ficticia SRL", "vat": "199000099"}
        )
        Partner = cls.env["res.partner"].with_context(no_vat_validation=True)
        cls.suppliers = {
            number: Partner.create(
                {
                    "name": f"Suplidor {number}",
                    "vat": number,
                    "country_id": cls.do.id,
                    "is_company": len(number) == 9,
                }
            )
            for number in NUMBERS + ("99900000012",)
        }
        cls.moves = {}
        for index, number in enumerate(NUMBERS, start=1):
            cls.moves[number] = cls.make_bill(
                cls.suppliers[number], f"B01000000{index:02d}"
            )
        cls.moves["type11"] = cls.make_bill(cls.suppliers["99900000012"], "B1100000001")
        cls.moves["type13"] = cls.make_bill(cls.suppliers["199000021"], "B1300000001")

    @classmethod
    def make_bill(cls, partner, ncf, when="2026-11-20"):
        return DgiiCommon.make_move(
            cls, partner, ncf, when, [(cls.consulting, 1000.0, False)]
        )

    def load(self, records=L1, when=(2026, 11, 28, 5, 0, 0)):
        run = self.upload(csv_zip(records, when=when))
        self.assertEqual(run.state, "done", run.message)
        self.env.invalidate_all()

    def registry_messages(self, report, key):
        return [
            m
            for m in self.messages(report, self.moves[key], "warning")
            if "DGII's" in m and "supplier" in m
        ]

    def test_at29_row_warnings(self):
        """AT-29 (R69-R73): warnings on the supplier rows, never errors, and
        the file is unchanged."""
        before = self.report("606", "202611")
        errors_before = sorted(self.messages(before, severity="error"))
        file_before = before.attachment_id.raw
        # Warnings of the formats module itself (without R78's "never
        # imported" warning, which goes once the list is loaded).
        warnings_before = len(
            before.finding_ids.filtered(
                lambda f: f.severity == "warning"
                and "DGII taxpayer list" not in f.message
            )
        )
        before.unlink()
        self.load()
        report = self.report("606", "202611")
        self.assertEqual(sorted(self.messages(report, severity="error")), errors_before)
        self.assertEqual(report.attachment_id.raw, file_before)
        self.assertEqual(
            self.registry_messages(report, "199000013"),
            ["supplier is SUSPENDIDO in DGII's taxpayer list of 28/11/2026"],
        )
        gamma = self.registry_messages(report, "199000021")
        self.assertEqual(len(gamma), 1)
        self.assertIn(
            "supplier is DADO DE BAJA in DGII's taxpayer list of 28/11/2026", gamma[0]
        )
        self.assertIn("may not issue NCF", gamma[0])
        self.assertEqual(
            self.registry_messages(report, "199000064"),
            ["supplier RNC not in DGII's taxpayer list of 28/11/2026"],
        )
        cedula = self.registry_messages(report, "99900000037")
        self.assertEqual(len(cedula), 1)
        self.assertIn(
            "supplier cédula not in DGII's taxpayer list of 28/11/2026", cedula[0]
        )
        self.assertIn("NCF type 01", cedula[0])
        for key in ("199000005", "type11", "type13"):
            self.assertFalse(self.registry_messages(report, key), key)
        findings = report.finding_ids.filtered(
            lambda f: "DGII's taxpayer list" in f.message and f.line_id
        )
        self.assertEqual(len(findings), 4)
        self.assertEqual(set(findings.mapped("severity")), {"warning"})
        self.assertEqual(set(findings.mapped("field_name")), {"f606_01"})
        self.assertEqual(
            findings.filtered(lambda f: "SUSPENDIDO" in f.message).record_ref,
            self.moves["199000013"],
        )
        # R72: counted with the other warnings.
        self.assertEqual(report.warning_count, warnings_before + 4)

    def test_at30_regenerate_after_new_list(self):
        """AT-30 (R71.3, R74): regenerating uses the registry as it is then."""
        self.load()
        report = self.report("606", "202611")
        with freeze_time("2026-12-07 12:00:00"):
            self.load(L2, when=(2026, 12, 5, 5, 0, 0))
            report.action_generate()
        self.assertEqual(
            self.registry_messages(report, "199000021"),
            [
                "supplier no longer in DGII's list since 05/12/2026 "
                "(last status DADO DE BAJA)"
            ],
        )
        self.assertFalse(self.registry_messages(report, "199000013"))

    def test_at31_sent_report_unchanged(self):
        """AT-31 (R75): an import never changes a sent report."""
        self.load()
        report = self.report("606", "202611")
        self.assertFalse(report.error_count, report.finding_ids.mapped("message"))
        report.action_mark_sent()
        findings = report.finding_ids.read(["message", "severity"])
        self.load(L2, when=(2026, 12, 5, 5, 0, 0))
        self.load(L1, when=(2026, 12, 12, 5, 0, 0))
        report.invalidate_recordset()
        self.assertEqual(report.finding_ids.read(["message", "severity"]), findings)

    def test_at32_one_registry_query(self):
        """AT-32 (R76): one registry query per report."""
        self.load()
        for index in range(300):
            number = str(199100000 + index * 10)
            partner = (
                self.env["res.partner"]
                .with_context(no_vat_validation=True)
                .create(
                    {"name": f"Masivo {index}", "vat": number, "country_id": self.do.id}
                )
            )
            self.make_bill(partner, f"B01{index + 100:08d}")
        report = self.report("606", "202611")
        self.assertGreaterEqual(len(report.line_ids), 300)
        queries = []
        original = Cursor.execute

        def spy(cr, query, params=None, log_exceptions=True):
            queries.append(str(query))
            return original(cr, query, params, log_exceptions)

        report.finding_ids.unlink()
        with patch.object(Cursor, "execute", spy):
            report._l10n_do_rnc_precheck()
        registry_queries = [q for q in queries if "l10n_do_rnc_entry" in q]
        self.assertEqual(len(registry_queries), 1, registry_queries)

    def test_at33_not_loaded_and_stale(self):
        """AT-33 (R78): report-level warnings."""
        report = self.report("606", "202611")
        report_level = report.finding_ids.filtered(lambda f: not f.line_id).mapped(
            "message"
        )
        self.assertIn(
            "supplier status not checked: the DGII taxpayer list has never been "
            "imported",
            report_level,
        )
        for key in NUMBERS:
            self.assertFalse(self.registry_messages(report, key))
        report.unlink()
        self.load()
        self.icp.set_param("l10n_do_rnc_registry.stale_days", "1")
        report = self.report("606", "202611")
        report_level = report.finding_ids.filtered(lambda f: not f.line_id).mapped(
            "message"
        )
        self.assertIn(
            "supplier status checked against the DGII list of 28/11/2026, older than "
            "1 days",
            report_level,
        )
        self.assertTrue(self.registry_messages(report, "199000013"))

    def test_at34_607_not_checked(self):
        """AT-34 (R77): 607 reports get no registry warning."""
        self.load()
        cliente = self.suppliers["199000021"]
        self.make_move(
            cliente,
            "B0100000777",
            "2026-11-20",
            [(self.consulting, 1000.0, False)],
            move_type="out_invoice",
        )
        report = self.report("607", "202611")
        self.assertFalse(
            [
                m
                for m in report.finding_ids.mapped("message")
                if "DGII's taxpayer list" in m
            ]
        )
