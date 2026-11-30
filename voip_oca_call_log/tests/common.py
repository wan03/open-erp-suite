# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Fixtures of specs/voip_oca_crm.md, "Acceptance tests", common part.

All data is fictional: numbers are in the 555-01xx range and the companies,
people and PBX do not exist.
"""

import re

from odoo.tests import TransactionCase, new_test_user


class VoipCallLogCommon(TransactionCase):
    # Groups of the two salespeople and of the manager. voip_oca_crm's tests use
    # the sales groups named by the spec; without CRM, plain internal users and
    # our "Calls: All" group play those roles.
    seller_groups = "base.group_user,base.group_partner_manager"
    manager_groups = "base.group_user,voip_oca_call_log.group_call_all"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.country_do = cls.env.ref("base.do")
        cls.country_es = cls.env.ref("base.es")
        cls.c1 = cls.env["res.company"].create(
            {
                "name": "Ventas Ejemplo SRL",
                "country_id": cls.country_do.id,
                "call_match_digits": 8,
            }
        )
        cls.c2 = cls.env["res.company"].create(
            {"name": "Ejemplo Iberia SL", "country_id": cls.country_es.id}
        )
        cls.p1 = cls.env["voip.pbx"].create(
            {
                "name": "Test PBX",
                "mode": "test",
                "domain": "pbx.example.test",
                "ws_server": "wss://pbx.example.test:8089/ws",
                "dial_format": "e164_digits",
                "company_id": cls.c1.id,
            }
        )
        cls.sam = cls._make_user("sam", "Sam Seller", cls.seller_groups, "201")
        cls.otto = cls._make_user("otto", "Otto Other", cls.seller_groups, "202")
        cls.mia = cls._make_user(
            "mia", "Mia Manager", cls.manager_groups, False, companies=cls.c1 | cls.c2
        )
        # The contacts of C1 are Dominican: their sanitized numbers must not
        # depend on the company that happens to flush them.
        env_c1 = cls.env(context=dict(cls.env.context, allowed_company_ids=[cls.c1.id]))
        Partner = env_c1["res.partner"].with_context(
            default_country_id=cls.country_do.id
        )
        cls.ana = Partner.create(
            {"name": "Ana Pérez", "phone": "809-555-0100", "company_id": cls.c1.id}
        )
        cls.acme = Partner.create(
            {
                "name": "Acme Muebles SRL",
                "is_company": True,
                "phone": "+1 829-555-0102",
                "company_id": cls.c1.id,
            }
        )
        cls.bruno = Partner.create(
            {
                "name": "Bruno Díaz",
                "parent_id": cls.acme.id,
                "phone": "(829) 555-0102",
                "company_id": cls.c1.id,
            }
        )
        cls.diego = cls.env["res.partner"].create(
            {
                "name": "Diego Ruiz",
                "phone": "600 00 01 02",
                "country_id": cls.country_es.id,
                "company_id": cls.c2.id,
            }
        )

    @classmethod
    def _make_user(cls, login, name, groups, sip_user, companies=None):
        companies = companies or cls.c1
        user = new_test_user(
            cls.env,
            login=login,
            name=name,
            groups=groups,
            email=f"{login}@example.test",
            company_id=cls.c1.id,
            company_ids=[(6, 0, companies.ids)],
            tz="UTC",
        )
        if sip_user:
            user.write(
                {
                    "voip_pbx_id": cls.p1.id,
                    "voip_username": sip_user,
                    "voip_password": "test-only",
                }
            )
        return user

    def _call(self, user, values, companies=None):
        """Create a call through the softphone's RPC as `user` (with
        `companies` active, if given); return it and the RPC's answer."""
        Call = self.env["voip.call"].with_user(user)
        if companies:
            Call = Call.with_context(allowed_company_ids=companies.ids)
        data = Call.create_call(dict(values))
        return self.env["voip.call"].browse(data["id"]), data

    def _note_body(self, message):
        """Body of a call note, without Community's "edited" marker that
        `_message_update_content` adds when the wrap-up replaces it (R19)."""
        return re.sub(
            r"\s*<span class=['\"]o-mail-Message-edited['\"]\s*(/>|></span>)",
            "",
            str(message.body),
        )

    def _notes(self, record):
        """Internal notes logged by calls on `record`."""
        return self.env["mail.message"].search(
            [
                ("model", "=", record._name),
                ("res_id", "=", record.id),
                ("subtype_id", "=", self.env.ref("mail.mt_note").id),
                ("message_type", "=", "comment"),
            ]
        )
