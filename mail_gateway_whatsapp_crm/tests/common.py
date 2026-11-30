# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Spec 10.1 and 10.6: CRM data on top of the common data."""

from odoo.addons.mail_gateway_whatsapp_document.tests.common import WhatsAppCommon


class WhatsAppCrmCommon(WhatsAppCommon):
    @classmethod
    def _agent_groups(cls):
        # Spec 10.1, plus invoicing so that the agent can open customer
        # invoices (test 36)
        return (
            "base.group_user,mail_gateway.gateway_user,"
            "sales_team.group_sale_salesman_all_leads,crm.group_use_lead,"
            "account.group_account_invoice"
        )

    @classmethod
    def _hook_groups(cls):
        return (
            "base.group_user,mail_gateway.gateway_user,"
            "sales_team.group_sale_manager,crm.group_use_lead"
        )

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.t_lead = cls._template(
            "Seguimiento",
            "utility",
            "Hola {{1}}, gracias por su interés. ¿Le podemos llamar hoy?",
            "300000000000003",
            model="crm.lead",
            fields={"{{1}}": "partner_id.name"},
            template_name="lead_followup",
        )
        cls.t3 = cls._template(
            "Cotización",
            "utility",
            "Hola {{1}}, su cotización {{2}} está disponible: {{3}}",
            "300000000000004",
            model="sale.order",
            fields={
                "{{1}}": "partner_id.name",
                "{{2}}": "name",
                "{{3}}": "document_link",
            },
            template_name="quotation_ready",
        )
        cls.l1 = cls.env["crm.lead"].create(
            {
                "name": "Mesa de comedor",
                "type": "opportunity",
                "partner_id": cls.p1.id,
                "user_id": cls.agent.id,
                "company_id": cls.c1.id,
            }
        )
        cls.s1 = cls.env["sale.order"].create(
            {"name": "S00042", "partner_id": cls.p1.id, "company_id": cls.c1.id}
        )

    def lead_comments(self, lead):
        return self.comments(lead)
