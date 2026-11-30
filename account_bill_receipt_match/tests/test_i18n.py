# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from pathlib import Path

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSpanish(TransactionCase):
    def test_22_spanish(self):
        """Test 22 (R44): Spanish labels, and no tax-withholding words."""
        self.env["res.lang"]._activate_lang("es_DO")
        self.env["ir.module.module"].search(
            [("name", "=", "account_bill_receipt_match")]
        )._update_translations(["es_DO"], overwrite=True)
        selection = dict(
            self.env["account.move"]
            .with_context(lang="es_DO")
            ._fields["receipt_check_state"]
            ._description_selection(self.env(context={"lang": "es_DO"}))
        )
        self.assertEqual(
            selection,
            {
                "none": "Sin control",
                "matched": "Conforme",
                "hold": "Pago detenido",
                "released": "Detención liberada",
            },
        )
        po_file = Path(__file__).parent.parent / "i18n" / "es.po"
        msgstrs, section = [], None
        for line in po_file.read_text(encoding="utf-8").splitlines():
            if line.startswith("msgstr"):
                section = "msgstr"
                msgstrs.append(line[len("msgstr") :].strip().strip('"'))
            elif line.startswith(("msgid", "#")) or not line.strip():
                section = None
            elif section == "msgstr":
                msgstrs[-1] += line.strip().strip('"')
        self.assertTrue(any(msgstrs))
        for msgstr in msgstrs:
            self.assertNotRegex(msgstr.lower(), "retenc|retenid")
