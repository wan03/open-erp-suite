# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Common data of specs/payment_charge_request.md for step 3
(opportunities): the data of step 2's tests, plus team "Ventas Tienda" and its
stages of acceptance test 64."""

from odoo import Command

from odoo.addons.payment_charge_request_sale.tests.common import SaleChargeCommon

LANG = "es_DO"


class CrmChargeCommon(SaleChargeCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["crm", "payment_charge_request_crm"], [LANG], overwrite=True
        )
        # The framework's default user has no Sales rights: CRM set-up is made
        # as superuser.
        cls.team = (
            cls.env["crm.team"]
            .sudo()
            .create(
                {
                    "name": "Ventas Tienda",
                    "company_id": cls.company.id,
                    "use_opportunities": True,
                    "member_ids": [Command.set((cls.rosa + cls.luis + cls.marta).ids)],
                }
            )
        )
        stages = {}
        for sequence, name, won in (
            (1, "Nueva", False),
            (2, "Propuesta", False),
            (3, "Anticipo recibido", False),
            (4, "Negociación", False),
            (5, "Ganada", True),
        ):
            stages[name] = (
                cls.env["crm.stage"]
                .sudo()
                .create(
                    {
                        "name": name,
                        "sequence": sequence,
                        "is_won": won,
                        "team_ids": [Command.set(cls.team.ids)],
                    }
                )
            )
        cls.stages = stages

    def create_lead(
        self,
        name="Muebles para lobby",
        partner=None,
        stage="Propuesta",
        user=None,
        **values,
    ):
        user = user or self.rosa
        vals = {
            "name": name,
            "type": "opportunity",
            "team_id": self.team.id,
            "user_id": user.id,
            "company_id": self.company.id,
            "stage_id": self.stages[stage].id,
            **values,
        }
        if partner is not None:
            vals["partner_id"] = partner.id
        # The salesperson makes the opportunity; tests read it as superuser.
        return self.env["crm.lead"].with_user(user).create(vals).sudo()

    def lead_charge(self, lead, amount=5900.0, user=None, **values):
        """A charge made through the wizard from `lead`."""
        if not self.company.charge_invoice_policy:
            self.set_policy("manual")
        wizard = self.wizard(lead, user)
        wizard.write({"amount": amount, **values})
        wizard.action_preview()
        wizard.action_create_link()
        return wizard.charge_id.sudo(False).with_user(self.env.user)
