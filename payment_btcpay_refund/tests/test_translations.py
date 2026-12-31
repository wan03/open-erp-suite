# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Every user-visible string of the module has a Spanish translation (spec
section 1). es.po is compared with the module's own .pot: other installed
modules add fields to the models this module inherits."""

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader


@tagged("post_install", "-at_install")
class TestTranslations(TransactionCase):
    def _msgids(self, name, translated=False):
        po = PoFileReader(file_path(f"payment_btcpay_refund/i18n/{name}")).pofile
        return {
            entry.msgid
            for entry in po
            if entry.msgid
            and (
                not translated
                or (entry.msgstr.strip() and "fuzzy" not in entry.flags)
            )
        }

    def test_every_term_in_spanish(self):
        """Every term of the module's .pot has a non-empty, non-fuzzy Spanish
        translation."""
        pot = self._msgids("payment_btcpay_refund.pot")
        self.assertGreater(len(pot), 50)
        self.assertFalse(sorted(pot - self._msgids("es.po", translated=True)))

    def test_spanish_labels(self):
        """R84: task states, and the menu, read in Spanish."""
        self.env["res.lang"]._activate_lang("es_DO")
        self.env["ir.module.module"]._load_module_terms(
            ["payment_btcpay_refund"], ["es_DO"], overwrite=True
        )
        env = self.env(context=dict(self.env.context, lang="es_DO"))
        Task = env["payment.btcpay.refund.task"]
        self.assertEqual(
            dict(Task._fields["state"]._description_selection(env)),
            {
                "waiting_address": "Esperando dirección",
                "ready": "Lista para enviar",
                "done": "Enviada",
                "cancelled": "Cancelada",
            },
        )
        menu = env.ref("payment_btcpay_refund.menu_payment_btcpay_refund_task")
        self.assertEqual(menu.name, "Reembolsos en cripto")
