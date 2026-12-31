# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""specs/payment_btcpay_coins.md section 1: every user-visible string of the
module has a Spanish translation, and the texts the spec quotes are shipped
as written."""

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import LANG, ContractLinkCommon


@tagged("post_install", "-at_install")
class TestTranslations(ContractLinkCommon):
    def test_es_po_complete(self):
        """Every term of the POT has a Spanish translation in es.po, none
        fuzzy, and both files have the same terms."""
        po = PoFileReader(file_path("contract_payment_link/i18n/es.po")).pofile
        pot = PoFileReader(
            file_path("contract_payment_link/i18n/contract_payment_link.pot")
        ).pofile
        self.assertTrue(len(pot))
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual({entry.msgid for entry in po}, {entry.msgid for entry in pot})

    def test_spec_texts(self):
        """R120, R122, R125, R126: the Spanish texts the spec quotes."""
        env = self.env(context=dict(self.env.context, lang=LANG))

        def label(model, field):
            return env[model]._fields[field].get_description(env)["string"]

        def selection(model, field):
            return dict(env[model]._fields[field]._description_selection(env))

        self.assertEqual(
            label("contract.template", "charge_by_link"),
            "Enviar enlace de pago con cada factura",
        )
        self.assertEqual(
            label("contract.contract", "charge_by_link"),
            "Enviar enlace de pago con cada factura",
        )
        outcomes = selection("contract.charge.attempt", "outcome")
        self.assertEqual(outcomes["link_sent"], "Enlace enviado")
        self.assertEqual(outcomes["unpaid"], "Sin pagar")
        self.assertEqual(
            label("res.config.settings", "contract_link_unpaid_days"),
            "Considerar impaga la factura después de (días)",
        )
        for xmlid, subject in (
            ("mail_template_link_sent", "Su factura"),
            ("mail_template_link_reminder", "Recordatorio: su factura"),
        ):
            template = self.env.ref(f"contract_payment_link.{xmlid}")
            self.assertTrue(
                template.with_context(lang=LANG).subject.startswith(subject)
            )
            self.assertNotEqual(
                template.with_context(lang="en_US").body_html,
                template.with_context(lang=LANG).body_html,
            )
        view = env["res.config.settings"].get_view(
            self.env.ref("account.res_config_settings_view_form").id
        )["arch"]
        self.assertIn(
            "Recordatorios del enlace de pago (días después del envío)", view
        )
        view = env["contract.contract"].get_view(
            self.env.ref("contract.contract_contract_form_view").id
        )["arch"]
        self.assertIn('string="Enviar enlace de pago"', view)
