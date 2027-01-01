# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Common data of specs/payment_charge_request.md ("Acceptance tests").

All data is fictional: RNCs in the 199... range, `.test` email domains and
555 phone numbers. Providers are Community's dummy provider (code `none`),
so no network is used. Time is frozen at 2027-01-04 10:00
America/Santo_Domingo (14:00 UTC) unless a test moves it.

Users and customers speak `es_DO`: the spec names `es_419`, but its expected
texts ("RD$ 5,900.00") use the decimal point and thousands comma of `es_DO`,
while `es_419` writes "RD$ 5.900,00". The module's `es.po` serves both.
"""

import json
import re
from contextlib import contextmanager
from unittest.mock import patch

from freezegun import freeze_time

from odoo import Command, api, fields
from odoo.tests import HttpCase, new_test_user
from odoo.tools import html2plaintext

from odoo.addons.account.models.account_move import AccountMove
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.mail.tests.common import MockEmail
from odoo.addons.payment.models.payment_provider import PaymentProvider

NOW = "2027-01-04 14:00:00"
TZ = "America/Santo_Domingo"
LANG = "es_DO"
NBSP = "\N{NO-BREAK SPACE}"
CSRF_RE = re.compile(r'csrf_token: "([^"]+)"')
CHARGE = "payment.charge.request"

_original_compute_features = PaymentProvider._compute_feature_support_fields


def _compute_features_with_refund(self):
    """P-Tarjeta refunds partially (the spec sets it in the test)."""
    _original_compute_features(self)
    for provider in self:
        if provider.name == "P-Tarjeta":
            provider.support_refund = "partial"


def text(value):
    """Compare amounts written with no-break spaces."""
    return (
        str(value or "")
        .replace(NBSP, " ")
        .replace("&nbsp;", " ")
        .replace("\N{ZERO WIDTH NO-BREAK SPACE}", "")
    )


class ChargeCommon(AccountTestInvoicingCommon, MockEmail, HttpCase):
    @classmethod
    def setup_independent_company(cls, **kwargs):
        dop = cls.env.ref("base.DOP")
        dop.active = True
        # The country is set after the chart: `l10n_do` is not a dependency.
        return super().setup_independent_company(currency_id=dop.id, **kwargs)

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.startClassPatcher(
            patch.object(
                PaymentProvider,
                "_compute_feature_support_fields",
                _compute_features_with_refund,
            )
        )
        cls.env["res.lang"]._activate_lang(LANG)
        cls.env["res.lang"]._activate_lang("en_US")
        cls.env["ir.module.module"]._load_module_terms(
            ["base", "payment_charge_request"], [LANG], overwrite=True
        )
        # Every user of the tests works in Spanish (Common data).
        cls.env = cls.env(context=dict(cls.env.context, lang=LANG, tz=TZ))
        cls.company = cls.company_data["company"]
        cls.dop = cls.env.ref("base.DOP")
        cls.usd = cls.env.ref("base.USD")
        cls.usd.active = True
        cls.company.write(
            {
                "name": "Muebles Coral SRL",
                "vat": "199000072",
                "email": "ventas@coral.test",
                "phone": "+1 809 555 0100",
                "country_id": cls.env.ref("base.do").id,
            }
        )
        cls.env["res.currency.rate"].create(
            {
                "name": "2027-01-04",
                "currency_id": cls.usd.id,
                "company_id": cls.company.id,
                "rate": 1 / 60.0,
            }
        )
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
        cls.bank_journal = cls.company_data["default_journal_bank"]
        cls.bank_journal.name = "Banco Coral"
        cls.charge_product = cls.env.ref(
            "payment_charge_request.product_charge_advance"
        )
        cls.charge_product.taxes_id = [Command.set(cls.itbis.ids)]
        cls.company.charge_product_id = cls.charge_product
        cls.mesa = cls._create_product(
            name="Mesa de comedor",
            lst_price=10000.0,
            taxes_id=cls.itbis,
        )

        # Company B.
        cls.company_b_data = cls.setup_other_company(
            name="Coral Export LLC", currency_id=cls.usd.id
        )
        cls.company_b = cls.company_b_data["company"]
        cls.company_b.country_id = cls.env.ref("base.us")

        # Users.
        common = {"tz": TZ, "lang": LANG}
        company_a = {
            "company_id": cls.company.id,
            "company_ids": [Command.set(cls.company.ids)],
        }
        cls.rosa = new_test_user(
            cls.env,
            login="rosa.ventas",
            name="Rosa Ventas",
            email="rosa@coral.test",
            groups="sales_team.group_sale_salesman",
            **common,
            **company_a,
        )
        cls.luis = new_test_user(
            cls.env,
            login="luis.ventas",
            name="Luis Ventas",
            email="luis@coral.test",
            groups="sales_team.group_sale_salesman",
            **common,
            **company_a,
        )
        cls.marta = new_test_user(
            cls.env,
            login="marta.jefa",
            name="Marta Jefa",
            email="marta@coral.test",
            groups="sales_team.group_sale_manager",
            **common,
            **company_a,
        )
        cls.carlos = new_test_user(
            cls.env,
            login="carlos.conta",
            name="Carlos Conta",
            email="carlos@coral.test",
            groups="account.group_account_invoice",
            **common,
            **company_a,
        )
        cls.ana = new_test_user(
            cls.env,
            login="ana.admin",
            name="Ana Admin",
            email="ana@coral.test",
            groups="account.group_account_manager,base.group_system,"
            "sales_team.group_sale_manager",
            company_id=cls.company.id,
            company_ids=[Command.set((cls.company + cls.company_b).ids)],
            **common,
        )

        # Customers. The spec's RNCs are made up: when `base_vat` is installed
        # (not a dependency), its check-digit validation must not apply.
        partners = cls.env["res.partner"].with_context(no_vat_validation=True)
        do = cls.env.ref("base.do")
        cls.brisa = partners.create(
            {
                "name": "Hotel Brisa SRL",
                "vat": "199000082",
                "email": "pagos@brisa.test",
                "phone": "+1 809 555 0101",
                "country_id": do.id,
                "is_company": True,
                "lang": LANG,
            }
        )
        cls.client_inc = partners.create(
            {
                "name": "Coral Client Inc",
                "email": "ap@client.test",
                "country_id": cls.env.ref("base.us").id,
                "is_company": True,
                "lang": LANG,
            }
        )
        cls.juan = partners.create(
            {
                "name": "Juan Pérez",
                "email": "juan@cliente.test",
                "phone": "+1 829 555 0102",
                "country_id": do.id,
                "lang": LANG,
            }
        )
        cls.lucia = partners.create(
            {"name": "Lucía Gómez", "country_id": do.id, "lang": LANG}
        )
        for name in ("brisa", "client_inc", "juan", "lucia"):
            setattr(cls, name, getattr(cls, name).with_env(cls.env))

        # Providers (Community's dummy provider; no network).
        with cls.mocked_get_payment_method_information(cls, "none"):
            cls.env["account.payment.method"].sudo().create(
                {"name": "Dummy method", "code": "none", "payment_type": "inbound"}
            )
            cls.p_tarjeta = cls._create_provider("P-Tarjeta")
            cls.p_transfer = cls._create_provider("P-Transfer")
            cls.p_cripto = cls._create_provider(
                "P-Cripto", available_currency_ids=[Command.set(cls.usd.ids)]
            )
            cls.p_prueba = cls._create_provider(
                "P-Prueba", state="test", is_published=False
            )
            cls.p_b = cls._create_provider(
                "P-B",
                company=cls.company_b,
                journal=cls.company_b_data["default_journal_bank"],
            )
        # Activated once a provider uses them, as Community's own tests do.
        cls.env["payment.method"].sudo().search(
            [("code", "=like", "pcr_%"), ("active", "=", False)]
        ).active = True
        outstanding = cls.inbound_payment_method_line.payment_account_id
        lines = cls.env["account.payment.method.line"].search(
            [
                (
                    "payment_provider_id",
                    "in",
                    (cls.p_tarjeta + cls.p_transfer + cls.p_cripto + cls.p_prueba).ids,
                )
            ]
        )
        lines.payment_account_id = outstanding

    @classmethod
    def _create_method(cls, provider_name):
        """One method per provider: Community's form lists each method once,
        under the first provider that offers it."""
        return (
            cls.env["payment.method"]
            .sudo()
            .create(
                {
                    "name": f"Método {provider_name}",
                    "code": f"pcr_{provider_name.lower().replace('-', '_')}",
                    "active": False,
                    "support_refund": "partial",
                    "support_tokenization": False,
                }
            )
        )

    @classmethod
    def _create_provider(cls, name, company=None, journal=None, **values):
        company = company or cls.company
        provider = (
            cls.env["payment.provider"]
            .with_company(company)
            .create(
                {
                    "name": name,
                    "code": "none",
                    "state": "enabled",
                    "is_published": True,
                    "company_id": company.id,
                    "payment_method_ids": [Command.set(cls._create_method(name).ids)],
                    **values,
                }
            )
        )
        provider.journal_id = journal or cls.bank_journal
        return provider

    def setUp(self):
        super().setUp()
        self.freezer = freeze_time(NOW)
        self.freezer.start()
        self.addCleanup(self._stop_freezer)

    def _stop_freezer(self):
        if self.freezer:
            self.freezer.stop()
            self.freezer = None

    def move_to(self, moment):
        """Move the frozen time to `moment` (UTC)."""
        self._stop_freezer()
        self.freezer = freeze_time(moment)
        self.freezer.start()

    # ------------------------------------------------------------------ helpers

    def set_policy(self, policy):
        self.set_settings(charge_invoice_policy=policy)

    def set_settings(self, **values):
        """Change company settings as Ana, who holds both managers' rights
        (R100)."""
        self.company.with_user(self.ana).sudo(False).write(values)

    def wizard(self, source, user=None):
        """Open the wizard on `source` as `user` (Rosa by default)."""
        user = user or self.rosa
        model = source.with_user(user)
        action = model.action_open_charge_wizard()
        return (
            self.env["payment.charge.request.wizard"]
            .with_user(user)
            .browse(action["res_id"])
        )

    def create_charge(
        self,
        partner=None,
        amount=5900.0,
        description="Juego de sillas (anticipo)",
        user=None,
        **values,
    ):
        """A charge made through the wizard, from a contact."""
        partner = partner or self.juan
        if not self.company.charge_invoice_policy:
            self.set_policy("manual")
        wizard = self.wizard(partner, user)
        wizard.write({"amount": amount, "description": description, **values})
        wizard.action_preview()
        wizard.action_create_link()
        return wizard.charge_id.sudo(False).with_user(self.env.user)

    def create_invoice(self, partner=None, quantity=1, post=True):
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": (partner or self.juan).id,
                "invoice_date": "2027-01-04",
                "company_id": self.company.id,
                "currency_id": self.dop.id,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "product_id": self.mesa.id,
                            "quantity": quantity,
                            "price_unit": 10000.0,
                            "tax_ids": [Command.set(self.itbis.ids)],
                        }
                    )
                ],
            }
        )
        if post:
            invoice.action_post()
        return invoice

    # ------------------------------------------------------------------ HTTP

    def page(self, key, headers=None):
        return self.url_open(f"/cobro/{key}", headers=headers, allow_redirects=False)

    def csrf(self, charge):
        response = self.page(charge.sudo().access_key)
        match = CSRF_RE.search(response.text)
        self.assertTrue(match, "the page carries a CSRF token")
        return match.group(1)

    def post_pay(self, charge, provider, amount=None, extra=None, csrf=None):
        """`POST /cobro/<key>/pagar` as Community's payment form does."""
        charge = charge.sudo()
        params = {
            "provider_id": provider.id,
            "payment_method_id": provider.payment_method_ids[:1].id,
            "token_id": None,
            "flow": "redirect",
            "tokenization_requested": False,
            "landing_route": f"/cobro/{charge.access_key}",
            "is_validation": False,
            "access_token": "",
            "csrf_token": csrf or self.csrf(charge),
        }
        if amount is not None:
            params["amount"] = amount
        params.update(extra or {})
        body = {"jsonrpc": "2.0", "method": "call", "id": 1, "params": params}
        return self.url_open(
            f"/cobro/{charge.access_key}/pagar",
            data=json.dumps(body),
            headers={"Content-Type": "application/json"},
        )

    def start_payment(self, charge, provider, amount=None):
        response = self.post_pay(charge, provider, amount=amount)
        self.assertEqual(response.status_code, 200, response.text)
        return charge.sudo().transaction_ids.sorted("id")[-1]

    def pay(self, charge, provider=None, amount=None, state="done"):
        """ "Pay with P": the page's route, then `_set_done` and post-processing."""
        tx = self.start_payment(charge, provider or self.p_tarjeta, amount)
        self.set_tx_state(tx, state)
        return tx

    def set_tx_state(self, tx, state):
        tx = tx.sudo()
        if state == "done":
            tx._set_done()
        elif state == "pending":
            tx._set_pending()
        elif state == "cancel":
            tx._set_canceled()
        elif state == "error":
            tx._set_error("Rechazado por el banco")
        tx._post_process()
        return tx

    def pay_unattended(self, charge, provider=None, amount=None):
        """ "Pay with P" as a provider's notification or Community's
        scheduled action does it: as superuser, in a context with no
        language at all."""
        tx = self.start_payment(charge, provider or self.p_tarjeta, amount)
        tx = tx.sudo()
        tx = tx.with_env(tx.env(context={}))
        self.assertFalse(tx.env.context.get("lang"))
        tx._set_done()
        tx._post_process()
        return tx

    @contextmanager
    def invoice_languages(self):
        """Record the language in which customer invoices are created and
        posted: what Community and localisations write on the invoice
        (product names, down-payment labels, fiscal items) is read in it."""
        languages = {"created": [], "posted": []}
        original_create = AccountMove.create
        original_post = AccountMove._post

        @api.model_create_multi
        def recording_create(model, vals_list):
            moves = original_create(model, vals_list)
            if moves.filtered(lambda move: move.move_type == "out_invoice"):
                languages["created"].append(model.env.lang)
            return moves

        def recording_post(moves, soft=True):
            if moves.filtered(lambda move: move.move_type == "out_invoice"):
                languages["posted"].append(moves.env.lang)
            return original_post(moves, soft=soft)

        with (
            patch.object(AccountMove, "create", recording_create),
            patch.object(AccountMove, "_post", recording_post),
        ):
            yield languages

    def seen(self, charge, agent=None):
        headers = {"User-Agent": agent} if agent else {}
        return self.url_open(
            f"/cobro/{charge.sudo().access_key}/visto",
            data=b"",
            headers=headers,
            method="POST",
        )

    # ------------------------------------------------------------------ reading

    def activities(self, record, user):
        return record.sudo().activity_ids.filtered(lambda a: a.user_id == user)

    def activity_summaries(self, record, user):
        return [text(a.summary) for a in self.activities(record, user)]

    def bodies(self, record):
        """The messages of `record`, as plain text."""
        return [
            text(html2plaintext(str(m.body or ""))).strip()
            for m in record.sudo().message_ids
        ]

    def mails_to(self, email):
        """Mails created inside `mock_mail_gateway()`."""
        return self._new_mails.filtered(
            lambda m: email in (m.email_to or "")
            or any(p.email == email for p in m.recipient_ids)
        )

    @staticmethod
    def utc(value):
        return fields.Datetime.to_datetime(value)
