# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Shared data of specs/contract_recurring_revenue.md, acceptance tests 10-23.

All names, RNCs and emails are fictional (RNCs in the 199... range). Charges use
Community's demo provider (`payment_demo`) only; no test reaches the network.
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
        cls.bank_journal = cls.env["account.journal"].create(
            {
                "name": "Banco Demo",
                "code": "BDEMO",
                "type": "bank",
                "company_id": cls.company.id,
            }
        )
        cls.provider = cls._demo_provider(cls.company, cls.bank_journal)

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
        cls.t_ok = cls._token(cls.alfa, "4242", "done")
        cls.ca = cls._create_contract("CA", cls.alfa, token=cls.t_ok)

    # ------------------------------------------------------------------ helpers

    @classmethod
    def _demo_provider(cls, company, journal, **values):
        provider = (
            cls.env["payment.provider"]
            .sudo()
            .search([("code", "=", "demo"), ("company_id", "=", company.id)], limit=1)
        )
        if not provider:
            provider = (
                cls.env.ref("payment.payment_provider_demo")
                .sudo()
                .copy({"company_id": company.id})
            )
        provider.write(
            {
                "state": "test",
                "allow_tokenization": True,
                "capture_manually": False,
                "available_currency_ids": [Command.clear()],
                **values,
            }
        )
        provider.journal_id = journal
        return provider

    @classmethod
    def _token(cls, partner, details, state, provider=None, **values):
        provider = provider or cls.provider
        return (
            cls.env["payment.token"]
            .sudo()
            .create(
                {
                    "provider_id": provider.id,
                    "payment_method_id": cls.env.ref(
                        "payment_demo.payment_method_demo"
                    ).id,
                    "payment_details": details,
                    "partner_id": partner.id,
                    "provider_ref": f"demo-{details}",
                    "demo_simulated_state": state,
                    **values,
                }
            )
        )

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
