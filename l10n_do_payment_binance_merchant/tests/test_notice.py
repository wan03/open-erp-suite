# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from lxml import html

from odoo.tests import tagged

from .common import SOURCE_MARKERS, TEMPLATE, DominicanBinanceCommon


def source_items(notice):
    """The source items of the notice, in order."""
    tree = html.fromstring(str(notice))
    return tree.xpath("//li[contains(concat(' ', @class, ' '), ' o_l10n_do_source ')]")


@tagged("post_install", "-at_install")
class TestDominicanNotice(DominicanBinanceCommon):
    def test_36_notice_with_six_sources(self):
        """Test 36 (R112): a DO company's provider shows the notice with its six
        sources, the facts they support, and the business's own
        responsibility."""
        self.assertTrue(self.provider_do.l10n_do_binance_is_do)
        notice = self.provider_do.l10n_do_binance_notice
        items = source_items(notice)
        self.assertEqual(len(items), 6)
        for item, marker in zip(items, SOURCE_MARKERS, strict=True):
            self.assertIn(marker, item.text_content())
        text = html.fromstring(str(notice)).text_content()
        for fact in (
            "Dominican peso",
            "only legal tender",
            "not regulated",
            "foreign currency",
            "taxable income",
            "responsible",
        ):
            self.assertIn(fact, text)
        self.assertIn("30 September 2021", items[2].text_content())
        self.assertIn("16 September 2024", items[5].text_content())

    def test_36_absent_for_us_company(self):
        """Test 36 (R112): the notice is not shown for a US company."""
        self.assertFalse(self.provider_us.l10n_do_binance_is_do)
        arch = self.env["payment.provider"].get_views([(False, "form")])["views"][
            "form"
        ]["arch"]
        tree = html.fromstring(arch)
        (field,) = tree.xpath("//field[@name='l10n_do_binance_notice']/..")
        self.assertIn("l10n_do_binance_is_do", field.get("invisible"))

    def test_r112_every_provider_gets_it(self):
        """R112: providers copied for later companies, providers made from
        scratch and providers that existed at install all get the notice."""
        template = self.env.ref(TEMPLATE)
        self.assertEqual(len(source_items(template.l10n_do_binance_notice)), 6)
        company = self.env["res.company"].create(
            {"name": "Ferretería Ficticia", "country_id": self.env.ref("base.do").id}
        )
        copied = self.env["payment.provider"].search(
            [("code", "=", "binance_merchant"), ("company_id", "=", company.id)]
        ) or template.copy({"company_id": company.id})
        self.assertEqual(len(source_items(copied.l10n_do_binance_notice)), 6)
        self.assertTrue(copied.l10n_do_binance_is_do)

        new = self.env["payment.provider"].create(
            {"name": "Binance Pay 2", "code": "binance_merchant"}
        )
        self.assertEqual(len(source_items(new.l10n_do_binance_notice)), 6)
        other = self.env["payment.provider"].create({"name": "Otro", "code": "none"})
        self.assertFalse(other.l10n_do_binance_notice)

        from ..hooks import post_init_hook

        self.env.cr.execute(
            "UPDATE payment_provider SET l10n_do_binance_notice = NULL WHERE id = %s",
            (copied.id,),
        )
        copied.invalidate_recordset(["l10n_do_binance_notice"])
        self.assertFalse(copied.l10n_do_binance_notice)
        post_init_hook(self.env)
        self.assertEqual(len(source_items(copied.l10n_do_binance_notice)), 6)
        self.assertFalse(other.l10n_do_binance_notice)

    def test_r112_editable(self):
        """R112: administrators edit the notice; an edited notice is kept, and
        it blocks nothing."""
        field = self.env["payment.provider"]._fields["l10n_do_binance_notice"]
        self.assertFalse(field.readonly)
        self.assertTrue(field.translate)
        self.provider_do.with_user(
            self.admin
        ).l10n_do_binance_notice = "<p>Nota propia de la empresa.</p>"
        self.assertIn("Nota propia", self.provider_do.l10n_do_binance_notice)
        from ..hooks import post_init_hook

        post_init_hook(self.env)
        self.assertIn("Nota propia", self.provider_do.l10n_do_binance_notice)
