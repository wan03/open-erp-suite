# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Shared data of specs/contract_recurring_revenue.md, acceptance tests 10-23,
without a payment provider.

`payment_demo` is not a dependency of this module, so the provider "Demo", the
token T-ok and the charges that use them are added by the test-only addon
`contract_payment_token_demo_test`. Here contract CA has no payment method.

All names, RNCs and emails are fictional (RNCs in the 199... range).
"""

from contextlib import contextmanager

from freezegun import freeze_time

from odoo import Command, fields
from odoo.tests import Form, new_test_user

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.mail.tests.common import MockEmail

ATTEMPT = "contract.charge.attempt"


class ContractChargeCommon(AccountTestInvoicingCommon, MockEmail):
    @classmethod
    def setup_independent_company(cls, **kwargs):
        # The company of the shared data works in Dominican pesos. Its country
        # is left to the generic chart, as l10n_do is not a dependency.
        dop = cls.env.ref("base.DOP")
        dop.active = True
        return super().setup_independent_company(currency_id=dop.id, **kwargs)

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.company = cls.company_data["company"]
        cls.company.write(
            {
                "name": "Nube Caribe SRL",
                "vat": "199000013",
                "contract_charge_retries": 2,
                "contract_charge_retry_days": 3,
                "contract_charge_stop_days": 0,
                "contract_charge_send_invoice": True,
            }
        )
        cls.dop = cls.company.currency_id
        cls.itbis = cls.env["account.tax"].create(
            {
                "name": "ITBIS 18%",
                "amount": 18.0,
                "amount_type": "percent",
                "type_tax_use": "sale",
                "price_include_override": "tax_excluded",
                "company_id": cls.company.id,
            }
        )

        partner_model = cls.env["res.partner"]
        cls.alfa = partner_model.create(
            {
                "name": "Ferretería Alfa SRL",
                "vat": "199000021",
                "email": "compras@alfa.test",
                "is_company": True,
                "lang": "en_US",
            }
        )
        cls.pedro = partner_model.create(
            {
                "name": "Pedro Alfa",
                "email": "pedro@alfa.test",
                "parent_id": cls.alfa.id,
            }
        )
        cls.beta = partner_model.create(
            {
                "name": "Clínica Beta SRL",
                "vat": "199000031",
                "email": "pagos@beta.test",
                "is_company": True,
            }
        )
        cls.epsilon = partner_model.create(
            {
                "name": "Hotel Épsilon SRL",
                "vat": "199000064",
                "email": "admin@epsilon.test",
                "is_company": True,
            }
        )
        cls.plan_basico = cls._create_product(
            name="Plan Básico",
            type="service",
            lst_price=1500.0,
            taxes_id=cls.itbis,
        )
        company_vals = {
            "company_id": cls.company.id,
            "company_ids": [Command.set(cls.company.ids)],
        }
        cls.laura = new_test_user(
            cls.env,
            login="laura.cobros",
            name="Laura Cobros",
            email="laura@nube.test",
            groups="account.group_account_invoice",
            **company_vals,
        )
        cls.manager = new_test_user(
            cls.env,
            login="gerente.cuentas",
            name="Gerente Cuentas",
            groups="account.group_account_manager",
            **company_vals,
        )
        cls.template = cls.env["contract.template"].create(
            {
                "name": "Mensual con cargo automático",
                "contract_type": "sale",
                "charge_automatically": True,
                "company_id": cls.company.id,
            }
        )
        cls.ca = cls._create_contract("CA", cls.alfa)

    # ------------------------------------------------------------------ helpers

    @classmethod
    def _create_contract(
        cls,
        name,
        partner,
        token=None,
        template=None,
        price=1500.0,
        quantity=2,
        currency=None,
        date_start="2026-05-01",
    ):
        """A customer contract made by choosing the template in the form (R19)."""
        form = Form(
            cls.env["contract.contract"].with_context(default_contract_type="sale"),
            view="contract.contract_contract_customer_form_view",
        )
        form.name = name
        form.partner_id = partner
        form.contract_template_id = template or cls.template
        contract = form.save()
        vals = {
            "user_id": cls.laura.id,
            "line_recurrence": True,
            "contract_line_ids": [
                Command.create(
                    {
                        "product_id": cls.plan_basico.id,
                        "name": "Plan Básico",
                        "quantity": quantity,
                        "uom_id": cls.plan_basico.uom_id.id,
                        "price_unit": price,
                        "recurring_rule_type": "monthly",
                        "recurring_interval": 1,
                        "recurring_invoicing_type": "pre-paid",
                        "date_start": date_start,
                        "recurring_next_date": date_start,
                    }
                )
            ],
        }
        if currency:
            vals["currency_id"] = currency.id
        contract.write(vals)
        if token:
            contract.payment_token_id = token
        return contract

    @contextmanager
    def at(self, moment):
        with freeze_time(moment):
            yield

    def invoice_job(self, moment):
        with self.at(moment):
            self.env["contract.contract"].cron_recurring_create_invoice()

    def charge_job(self, moment, user=None):
        model = self.env[ATTEMPT]
        if user:
            model = model.with_user(user)
        with self.at(moment), self.mock_mail_gateway():
            model._cron_charge()
        return self._new_mails

    def attempts(self, contract=None, invoice=None):
        domain = [("contract_id", "=", (contract or self.ca).id)]
        if invoice:
            domain.append(("invoice_id", "=", invoice.id))
        return self.env[ATTEMPT].search(domain, order="id")

    def _may_invoice(self):
        self.invoice_job("2026-05-01 06:00:00")
        invoice = self.invoices()
        self.assertEqual(len(invoice), 1)
        return invoice

    def _transactions(self, invoice):
        return self.env["payment.transaction"].search(
            [("invoice_ids", "in", invoice.ids)]
        )

    def invoices(self, contract=None):
        return (contract or self.ca)._get_related_invoices().sorted("id")

    def mails_to(self, mails, email):
        return mails.filtered(lambda m: email in (m.email_to or "")) | mails.filtered(
            lambda m: any(p.email == email for p in m.recipient_ids)
        )

    def activities(self, contract=None, user=None):
        contract = contract or self.ca
        return contract.activity_ids.filtered(
            lambda a: a.user_id == (user or self.laura)
        )

    def messages(self, contract=None):
        contract = contract or self.ca
        return " ".join(str(m.body) for m in contract.message_ids if m.body) + " ".join(
            str(m.subject or "") for m in contract.message_ids
        )

    @staticmethod
    def dt(value):
        return fields.Datetime.to_datetime(value)
