# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixtures of specs/voip_oca_crm.md, "Acceptance tests", with the leads."""

from odoo.addons.voip_oca_call_log.tests.common import VoipCallLogCommon


class VoipCrmCommon(VoipCallLogCommon):
    seller_groups = "sales_team.group_sale_salesman"
    manager_groups = "sales_team.group_sale_manager"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env_c1 = cls.env(context=dict(cls.env.context, allowed_company_ids=[cls.c1.id]))
        cls.team = env_c1["crm.team"].create(
            {"name": "Equipo Ejemplo", "company_id": cls.c1.id}
        )
        cls.stage_new = cls.env.ref("crm.stage_lead1")
        Lead = env_c1["crm.lead"]
        common = {
            "user_id": cls.sam.id,
            "team_id": cls.team.id,
            "stage_id": cls.stage_new.id,
            "company_id": cls.c1.id,
            "country_id": cls.country_do.id,
        }
        cls.l1 = Lead.create(
            dict(
                common,
                name="20 sillas de oficina",
                type="opportunity",
                phone="(809) 555-0101",
                contact_name="Carla Gómez",
            )
        )
        cls.l2 = Lead.create(
            dict(
                common,
                name="Mesa de reuniones",
                type="opportunity",
                partner_id=cls.ana.id,
            )
        )
        cls.l3 = Lead.create(dict(common, name="Archivo viejo", phone="809-555-0101"))
        cls.l3.action_set_lost()
