from odoo.tests import tagged

from . import fixtures
from .common import ReceiverCommon

F31_ROW = (
    "131000029|1|02|E310000000101||20261110||1000.00|2500.00|3500.00|450.00"
    "||||450.00||||||||04"
)
NOTE_ROW = (
    "131000029|1|02|E340000000005|E310000000101|20261110|||100.00|100.00|18.00"
    "||||18.00||||||||06"
)


@tagged("post_install_l10n", "post_install", "-at_install")
class TestPurchaseReport(ReceiverCommon):
    """Acceptance test 30: bills of received e-CF in DGII's 606 (R65, R66)."""

    def accepted_bill(self, values=None):
        record = self.bill_of(self.signed(values))
        self.fake.status_default = {"codigo": 1, "estado": "Aceptado"}
        record.action_check_dgii_status()
        self.assertEqual(record.dgii_state, "accepted")
        return record.bill_id

    def report_606(self):
        report = self.env["l10n_do_dgii.report"].create(
            {"company_id": self.company.id, "format": "606", "period": "202611"}
        )
        report.action_generate()
        return report

    @staticmethod
    def errors(report, move):
        return report.finding_ids.filtered(
            lambda f: f.line_id.move_id == move and f.severity == "error"
        ).mapped("message")

    def test_30a_606_row(self):
        """R65, R66 (test 30a): the bill, posted unchanged, is a 606 row with
        goods and services split, expense type 02 and no error."""
        bill = self.accepted_bill()
        bill.action_post()
        report = self.report_606()
        self.assertEqual(report.file_name, "DGII_F_606_131000012_202611.TXT")
        content = report.attachment_id.raw.decode()
        self.assertTrue(content.startswith("606|131000012|202611|1"), content)
        self.assertIn(F31_ROW, content.splitlines())
        self.assertFalse(self.errors(report, bill))

    def test_30b_partner_expense_type(self):
        """R65.2 (test 30b): the 606 computation comes first; the company
        default only when it gives nothing."""
        self.supplier.l10n_do_dgii_expense_type = "09"
        bill = self.accepted_bill()
        self.assertEqual(bill.l10n_do_dgii_expense_type, "09")
        bill.action_post()
        rows = self.report_606().line_ids.filtered(lambda line: line.move_id == bill)
        self.assertEqual(rows.mapped("line_text"), [F31_ROW.replace("|02|", "|09|")])

    def _note_values(self, reference):
        values = fixtures.note("34", "E340000000005", reference, "3", total="118.00")
        values["DetallesItems"]["Item"] = [
            fixtures.item(1, "1", "Resma de papel", "1", "1", "100.00", "100.00")
        ]
        values["Encabezado"]["Totales"] = {
            "MontoGravadoTotal": "100.00",
            "MontoGravadoI1": "100.00",
            "ITBIS1": "18",
            "TotalITBIS": "18.00",
            "TotalITBIS1": "18.00",
            "MontoTotal": "118.00",
        }
        return values

    def test_30c_credit_note(self):
        """R65.1 (test 30c): the note's modified fiscal number is the e-NCF it
        modifies; reconciled with the bill it is a 606 row with method 06."""
        bill = self.accepted_bill()
        bill.action_post()
        note = self.accepted_bill(self._note_values(fixtures.F31_ENCF))
        self.assertEqual(note.move_type, "in_refund")
        self.assertEqual(note.l10n_do_dgii_fiscal_number, "E340000000005")
        self.assertEqual(note.l10n_do_dgii_modified_fiscal_number, fixtures.F31_ENCF)
        note.action_post()
        (bill | note).line_ids.filtered(
            lambda line: line.account_id.account_type == "liability_payable"
        ).reconcile()
        report = self.report_606()
        self.assertIn(NOTE_ROW, report.attachment_id.raw.decode().splitlines())
        self.assertFalse(self.errors(report, note))

    def test_30d_note_without_referenced_bill(self):
        """R65.1 (test 30d): the modified fiscal number is set also when R44
        finds no referenced bill."""
        record = self.bill_of(self.signed(self._note_values("E310000000999")))
        self.assertIn(
            "reference_not_found", record.reason_ids.filtered("is_open").mapped("code")
        )
        self.assertEqual(
            record.bill_id.l10n_do_dgii_modified_fiscal_number, "E310000000999"
        )
