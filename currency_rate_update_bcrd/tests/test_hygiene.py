# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance test 17 of specs/currency_rate_update_bcrd.md ("Hygiene"), and
the settings and screen requirements that need no download."""

import os
from unittest import mock

import requests
from lxml import etree

from odoo import Command
from odoo.modules.module import get_module_path
from odoo.tests import Form, tagged
from odoo.tools import convert_file

from .common import BcrdCommon


def forbid_requests(session, request, **kwargs):
    raise AssertionError(f"unexpected HTTP request: {request.method} {request.url}")


@tagged("post_install", "-at_install")
class TestHygiene(BcrdCommon):
    def test_17_no_request_without_a_run(self):
        """R3, R44, R47 (test 17): loading the module's data, opening the
        provider form and computing its currencies make no HTTP request."""
        with mock.patch.object(requests.sessions.Session, "send", forbid_requests):
            for path in (
                "data/ir_config_parameter.xml",
                "data/ir_cron.xml",
                "views/res_currency_rate_provider_views.xml",
            ):
                convert_file(
                    self.env,
                    "currency_rate_update_bcrd",
                    path,
                    {},
                    mode="update",
                )
            self.Provider.get_views([(False, "form"), (False, "list")])
            with Form(self.Provider) as form:
                form.service = "bcrd"
                form.currency_ids.add(self.usd)
            self.assertEqual(form.record.service, "bcrd")
            self.assertTrue(form.record.available_currency_ids)
            self.provider.invalidate_recordset()
            self.assertIn(self.usd, self.provider.available_currency_ids)

    def test_17_no_bcrd_files_shipped(self):
        """R4, R45, R54 (test 17): the module ships no workbook and no PDF."""
        root = get_module_path("currency_rate_update_bcrd")
        shipped = [
            name
            for _dir, _subdirs, names in os.walk(root)
            for name in names
            if name.lower().endswith((".xlsx", ".xls", ".pdf"))
        ]
        self.assertEqual(shipped, [])

    def test_service_value(self):
        """R3, R56: the service value, its label, and "set default" on
        uninstall, as OCA's ECB provider does."""
        field = self.Provider._fields["service"]
        self.assertIn(
            ("bcrd", "Banco Central de la República Dominicana"), field.selection
        )
        self.assertEqual(field.ondelete.get("bcrd"), "set default")
        self.assertEqual(self.provider.name, "Banco Central de la República Dominicana")

    def test_settings_defaults(self):
        """R24, R29, R57: "day it is used" and "Buy" by default, stored on the
        provider and required."""
        self.assertEqual(self.provider.bcrd_date_rule, "applicable")
        self.assertEqual(self.provider.bcrd_usd_side, "buy")
        for name in ("bcrd_date_rule", "bcrd_usd_side"):
            field = self.Provider._fields[name]
            self.assertTrue(field.store)
            self.assertTrue(field.required)
            self.assertTrue(field.help)
        self.assertEqual(
            dict(self.Provider._fields["bcrd_date_rule"].selection),
            {"applicable": "Day it is used", "market": "BCRD market date"},
        )
        self.assertEqual(
            dict(self.Provider._fields["bcrd_usd_side"].selection),
            {"buy": "Buy", "sell": "Sell"},
        )

    def test_form_view(self):
        """R40, R41, R42: the two settings and the source note are on OCA's
        provider form, shown for BCRD only, with the link to BCRD's page."""
        arch = self.Provider.get_view(view_type="form")["arch"]
        tree = etree.fromstring(arch)
        for name in ("bcrd_date_rule", "bcrd_usd_side"):
            nodes = tree.xpath(f"//field[@name='{name}']")
            self.assertEqual(len(nodes), 1, name)
        group = tree.xpath("//group[@name='bcrd_settings']")[0]
        self.assertEqual(group.get("invisible"), "service != 'bcrd'")
        # Below the currencies.
        currencies = tree.xpath("//field[@name='currency_ids']")[0]
        self.assertTrue(
            currencies.getparent().getnext() is not None
            and group in list(currencies.getparent().itersiblings())
        )
        note = tree.xpath("//div[@name='bcrd_source']")[0]
        self.assertEqual(note.get("invisible"), "service != 'bcrd'")
        link = note.xpath(".//a")[0]
        self.assertEqual(
            link.get("href"), "https://www.bancentral.gov.do/a/d/2538-mercado-cambiario"
        )
        text = " ".join(note.itertext())
        self.assertIn("7:00 p.m.", text)
        self.assertIn("terms of use", text)

    def test_other_service_unaffected(self):
        """R42: another service's provider has its own name and currencies."""
        ecb = self.Provider.create(
            {
                "service": "ECB",
                "company_id": self.company.id,
                "currency_ids": [Command.set(self.usd.ids)],
            }
        )
        self.assertIn("MXN", ecb._get_supported_currencies())
        self.assertNotIn("DOP", ecb._get_supported_currencies())
