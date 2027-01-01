# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Common data of the contract tests (specs/sign_oca_workflow.md, "Common data"
and test 69): the signing workflow's C, U1-U4 and P1-P5, and the OCA contract K1
«Mantenimiento anual». Everything is fictional."""

import json
from datetime import date

from odoo import Command

from odoo.addons.sign_oca_workflow.tests.common import LANG
from odoo.addons.sign_oca_workflow.tests.test_completion import CompletionCommon


class ContractSignCommon(CompletionCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["contract", "contract_sign_oca_workflow"], [LANG], overwrite=True
        )
        if not cls.env["account.journal"].search_count(
            [("type", "=", "sale"), ("company_id", "=", cls.company.id)], limit=1
        ):
            # OCA's contract invoices through a sales journal of its company.
            cls.env["account.journal"].create(
                {"name": "Ventas de prueba", "type": "sale", "code": "VPRB"}
            )
        # U1 «Ana Prueba» manages contracts (OCA's contract lets accounting
        # managers write them).
        cls.u1.write(
            {
                "group_ids": [
                    Command.link(cls.env.ref("account.group_account_manager").id)
                ]
            }
        )
        cls.maintenance = cls.env["product.product"].create(
            {
                "name": "Mantenimiento de prueba",
                "type": "service",
                "list_price": 12000.0,
                "taxes_id": [Command.clear()],
            }
        )
        # The report of the contract is printed for real (R117): its page fetches
        # its styles from this test server, not from the fictional web.base.url.
        cls.env["ir.config_parameter"].sudo().set_param("report.url", cls.base_url())

    def make_k1(self, **values):
        """K1 «Mantenimiento anual» for P1, responsible U1, one yearly line from
        2027-03-01 to 2028-02-29."""
        vals = {
            "name": "Mantenimiento anual",
            "partner_id": self.p1.id,
            "user_id": self.u1.id,
            "date": date(2027, 3, 1),
            "line_recurrence": True,
            "contract_line_ids": [
                Command.create(
                    {
                        "product_id": self.maintenance.id,
                        "name": "Mantenimiento anual de equipos",
                        "quantity": 1,
                        "uom_id": self.maintenance.uom_id.id,
                        "price_unit": 12000.0,
                        "recurring_rule_type": "yearly",
                        "recurring_interval": 1,
                        "date_start": date(2027, 3, 1),
                        "date_end": date(2028, 2, 29),
                    }
                )
            ],
        }
        vals.update(values)
        return self.env["contract.contract"].with_user(self.u1).create(vals).sudo()

    def wizard_for(self, contract, user=None):
        user = user or self.u1
        action = contract.with_user(user).action_sign_workflow_send()
        return (
            self.env[action["res_model"]]
            .with_user(user)
            .with_context(**action["context"])
            .create({})
        )

    def send_contract(self, contract, user=None, **values):
        wizard = self.wizard_for(contract, user=user)
        if values:
            wizard.write(values)
        with self.mock_mail_gateway():
            action = wizard.action_send()
            self.env["mail.mail"].sudo().process_email_queue()
            self.sent_mails = list(self._mails)
        return self.env["sign.oca.request"].browse(action["res_id"]).sudo()

    def source_data(self, request):
        return json.loads(self.events(request, "source_updated").data)

    def signed_notes(self, contract):
        return contract.message_ids.filtered(
            lambda m: "Contrato firmado electrónicamente" in (m.body or "")
        )
