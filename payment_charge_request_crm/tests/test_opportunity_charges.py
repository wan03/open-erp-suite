# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Step 3 of specs/payment_charge_request.md (section I): charges from
opportunities. Acceptance tests 6, 63, 64, 65 and 91, and requirements R1.4,
R3, R4, R6, R71, R76, R90, R91 and R92."""

from lxml import etree

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, tagged
from odoo.tools.safe_eval import safe_eval

from odoo.addons.payment_charge_request.tests.common import text

from .common import CrmChargeCommon


@tagged("post_install", "-at_install")
class TestOpportunityWizard(CrmChargeCommon):
    def test_01_button_visibility(self):
        """R1.4: "Cobrar" on active opportunities that are not won or lost;
        never on leads."""
        self.set_policy("manual")
        lead = self.create_lead(partner=self.juan)
        self.assertTrue(lead.can_charge)
        plain = self.create_lead(name="Prospecto", partner=self.juan, type="lead")
        self.assertFalse(plain.can_charge)
        with self.assertRaises(UserError):
            self.wizard(plain)
        won = self.create_lead(name="Ganada", partner=self.juan)
        won.action_set_won()
        self.assertFalse(won.can_charge)
        lost = self.create_lead(name="Perdida", partner=self.juan)
        lost.action_set_lost()
        self.assertFalse(lost.can_charge)
        leads = self.env["crm.lead"].with_user(self.rosa)
        arch = leads.get_views([(False, "form")])["views"]["form"]["arch"]
        self.assertIn('name="action_open_charge_wizard"', arch)

    def test_03_defaults(self):
        """R3: customer, concept, company and currency of an opportunity;
        no default amount."""
        self.set_policy("manual")
        lead = self.create_lead(partner=self.juan)
        wizard = self.wizard(lead)
        self.assertEqual(wizard.lead_id, lead)
        self.assertEqual(wizard.partner_id, self.juan)
        self.assertEqual(wizard.description, "Muebles para lobby")
        self.assertEqual(wizard.company_id, self.company)
        self.assertEqual(wizard.currency_id, self.dop)
        self.assertFalse(wizard.amount)
        self.assertFalse(wizard.sale_order_id)
        self.assertFalse(wizard.partner_readonly)
        self.assertFalse(wizard.has_max_amount)

    def test_06_contact_from_opportunity(self):
        """R6 (test 6): an opportunity without customer gets a contact made
        from it when the link is created."""
        self.set_policy("manual")
        lead = self.create_lead(
            contact_name="Pedro Ruiz", email_from="pedro@lobby.test"
        )
        self.assertFalse(lead.partner_id)
        wizard = self.wizard(lead)
        self.assertFalse(wizard.partner_id)
        self.assertTrue(wizard.partner_readonly)
        self.assertIn(
            "Se creará un contacto a partir de esta oportunidad.",
            text(wizard.info_html),
        )
        self.assertFalse(wizard.blocking_message)
        wizard.write({"amount": 5900.0})
        wizard.action_preview()
        self.assertIn("RD$ 5,900.00", text(wizard.preview_html))
        self.assertIn("P-Tarjeta", wizard.method_names)
        wizard.action_create_link()
        charge = wizard.charge_id
        pedro = self.env["res.partner"].search([("name", "=", "Pedro Ruiz")])
        self.assertEqual(len(pedro), 1)
        self.assertEqual(lead.partner_id, pedro)
        self.assertEqual(charge.partner_id, pedro)
        self.assertEqual(charge.lead_id, lead)
        self.assertEqual(charge.source_model, "crm.lead")
        self.assertIn(
            f"Cobro {charge.name} creado por RD$ 5,900.00.", self.bodies(lead)
        )

    def test_06_no_name(self):
        """R6: an opportunity with neither a contact name, a company name nor
        an email blocks the wizard."""
        self.set_policy("manual")
        lead = self.create_lead(name="Sin datos")
        wizard = self.wizard(lead)
        self.assertIn(
            "Indique el nombre del cliente en la oportunidad antes de cobrar.",
            wizard.blocking_message,
        )
        wizard.amount = 100.0
        with self.assertRaises(UserError):
            wizard.action_preview()
        with self.assertRaises(UserError):
            wizard.action_create_link()
        self.assertFalse(lead.partner_id)

    def test_06_order_of_the_opportunity(self):
        """R3, R4 (test 6): an opportunity linked to one quotation proposes
        it, with the quotation's concept (maintainer's answer 2 on #270);
        clearing it restores the opportunity's defaults."""
        self.set_policy("manual")
        lead = self.create_lead(partner=self.brisa)
        order = self.create_order()
        order.opportunity_id = lead
        quotation = f"Cotización {order.name}"
        wizard = self.wizard(lead)
        self.assertEqual(wizard.sale_order_id, order)
        self.assertEqual(wizard.amount, 11800.0)
        self.assertEqual(wizard.partner_id, self.brisa)
        self.assertEqual(wizard.currency_id, self.dop)
        self.assertEqual(wizard.description, quotation)
        self.assertTrue(wizard.partner_readonly)
        self.assertTrue(wizard.currency_readonly)
        with Form(wizard) as form:
            form.sale_order_id = self.env["sale.order"]
            self.assertFalse(form.amount)
            self.assertEqual(form.description, "Muebles para lobby")
            self.assertEqual(form.partner_id, self.brisa)
            form.sale_order_id = order
            self.assertEqual(form.amount, 11800.0)
            self.assertEqual(form.currency_id, self.dop)
            self.assertEqual(form.description, quotation)
            form.sale_order_id = self.env["sale.order"]
            self.assertEqual(form.description, "Muebles para lobby")
        # Two orders: no default.
        second = self.create_order()
        second.opportunity_id = lead
        wizard = self.wizard(lead)
        self.assertFalse(wizard.sale_order_id)
        self.assertFalse(wizard.amount)
        self.assertEqual(wizard.description, "Muebles para lobby")

    def test_06_order_concept_unless_typed(self):
        """R4 (maintainer's answer 2 on #270): picking one of the
        opportunity's orders gives its concept, "Cotización S000xx" or
        "Pedido S000xx", unless the user already typed another."""
        self.set_policy("manual")
        lead = self.create_lead(partner=self.brisa)
        quotation = self.create_order()
        quotation.opportunity_id = lead
        order = self.create_order()
        order.opportunity_id = lead
        order.action_confirm()
        wizard = self.wizard(lead)
        with Form(wizard) as form:
            self.assertEqual(form.description, "Muebles para lobby")
            form.sale_order_id = order
            self.assertEqual(form.description, f"Pedido {order.name}")
            # Another order replaces the concept the first one gave.
            form.sale_order_id = quotation
            self.assertEqual(form.description, f"Cotización {quotation.name}")
            # A concept the user typed stays.
            form.description = "Otro concepto"
            form.sale_order_id = order
            self.assertEqual(form.description, "Otro concepto")
            self.assertEqual(form.amount, order.amount_total)
            form.amount = 1000.0
        charge = wizard.with_user(self.rosa)
        charge.action_preview()
        charge.action_create_link()
        self.assertEqual(charge.charge_id.description, "Otro concepto")
        self.assertEqual(charge.charge_id.sale_order_id, order)
        # Cleared, then empty: the next order gives its concept.
        wizard = self.wizard(lead)
        with Form(wizard) as form:
            form.description = False
            form.sale_order_id = quotation
            self.assertEqual(form.description, f"Cotización {quotation.name}")

    def test_06_charge_with_order(self):
        """R3, R46, R90: with "Pedido" chosen, the charge is an order charge
        that stays linked to the opportunity."""
        self.set_policy("manual")
        lead = self.create_lead(partner=self.brisa)
        order = self.create_order()
        order.opportunity_id = lead
        charge = self.lead_charge(lead, amount=11800.0)
        self.assertEqual(charge.sale_order_id, order)
        self.assertEqual(charge.lead_id, lead)
        tx = self.pay(charge)
        self.assertEqual(tx.sale_order_ids, order)
        self.assertEqual(order.state, "sale")
        self.assertEqual(lead.charge_amount_collected, 11800.0)

    def test_91_rights(self):
        """R100a (test 91): Luis cannot read Rosa's opportunity, so he cannot
        charge it; Marta can, and her charge is hers."""
        self.set_policy("manual")
        lead = self.create_lead(partner=self.juan, user=self.rosa)
        with self.assertRaises(AccessError):
            self.wizard(lead, self.luis)
        charge = self.lead_charge(lead, user=self.marta)
        self.assertEqual(charge.user_id, self.marta)
        self.assertEqual(charge.lead_id, lead)


@tagged("post_install", "-at_install")
class TestOpportunityCollected(CrmChargeCommon):
    def test_63_collected(self):
        """R90, R91 (test 63): two paid charges, 5,900.00 DOP and 100.00 USD
        at 60.00, make RD$ 11,900.00 collected; a refund of 1,000.00 DOP
        makes it RD$ 10,900.00."""
        self.set_policy("manual")
        lead = self.create_lead(partner=self.juan)
        dop_charge = self.lead_charge(lead)
        usd_charge = self.lead_charge(
            lead,
            amount=100.0,
            currency_id=self.usd.id,
            provider_ids=[(6, 0, self.p_cripto.ids)],
        )
        self.assertEqual(lead.charge_count, 2)
        tx = self.pay(dop_charge)
        self.pay(usd_charge, self.p_cripto)
        self.assertEqual(lead.charge_amount_collected, 11900.0)
        self.assertEqual(lead.charge_count, 2)
        action = lead.action_view_charge_requests()
        self.assertEqual(
            self.env["payment.charge.request"].search(action["domain"]),
            dop_charge + usd_charge,
        )
        refund = tx._refund(1000.0)
        self.set_tx_state(refund, "done")
        self.assertEqual(lead.charge_amount_collected, 10900.0)
        # R90.2, R90.3 and the list: the amount is shown where the spec says.
        leads = self.env["crm.lead"].with_user(self.rosa)
        views = leads.with_context(lang="es_DO").get_views(
            [(False, "form"), (False, "kanban"), (False, "list"), (False, "search")]
        )["views"]
        self.assertIn('name="charge_amount_collected"', views["form"]["arch"])
        self.assertIn('name="action_view_charge_requests"', views["form"]["arch"])
        self.assertIn("Cobrado", views["kanban"]["arch"])
        self.assertIn('name="charge_amount_collected"', views["kanban"]["arch"])
        self.assertIn('name="charge_amount_collected"', views["list"]["arch"])
        self.assertIn("Con cobros abiertos", views["search"]["arch"])

    def test_90_open_charges_filter(self):
        """R90: the filter "Con cobros abiertos"."""
        self.set_policy("manual")
        with_open = self.create_lead(partner=self.juan)
        self.lead_charge(with_open)
        paid = self.create_lead(name="Pagada", partner=self.juan)
        self.pay(self.lead_charge(paid))
        self.create_lead(name="Sin cobros", partner=self.juan)
        leads = self.env["crm.lead"].with_user(self.rosa)
        arch = leads.get_views([(False, "search")])["views"]["search"]["arch"]
        node = etree.fromstring(arch).xpath("//filter[@name='with_open_charges']")
        self.assertEqual(len(node), 1)
        domain = safe_eval(node[0].get("domain"))
        found = leads.search(domain + [("partner_id", "=", self.juan.id)])
        self.assertEqual(found, with_open)

    def test_65_charge_from_order_of_opportunity(self):
        """R90 (test 65): a charge from a quotation of the opportunity counts
        in the opportunity's collected amount."""
        self.set_policy("manual")
        lead = self.create_lead(partner=self.brisa)
        order = self.create_order()
        order.opportunity_id = lead
        charge = self.order_charge(order)
        self.assertEqual(charge.lead_id, lead)
        self.pay(charge)
        self.assertEqual(lead.charge_amount_collected, 11800.0)
        self.assertEqual(lead.charge_count, 1)

    def test_71_76_notes_and_task(self):
        """R71, R76, R90.4: the opportunity gets the notes and the follow-up
        task of its charges."""
        self.set_policy("manual")
        lead = self.create_lead(partner=self.juan)
        charge = self.lead_charge(lead)
        self.pay(charge)
        self.assertTrue(
            [b for b in self.bodies(lead) if f"{charge.name} — Cobro pagado:" in b]
        )
        self.assertIn(
            f"Cobro {charge.name} pagado: dar seguimiento.",
            self.activity_summaries(lead, self.rosa),
        )
        self.assertNotIn(
            f"Cobro {charge.name} pagado: dar seguimiento.",
            self.activity_summaries(charge, self.rosa),
        )

    def test_102_templates_on_opportunity_charge(self):
        """R102 (#242): the request, reminder and receipt templates render on
        an opportunity charge whose optional fields are empty: a contact made
        from the opportunity with only a name, no expiry, nothing paid."""
        self.set_policy("manual")
        lead = self.create_lead(contact_name="Pedro Ruiz")
        charge = self.lead_charge(lead, expiry_date=False)
        self.assertEqual(charge.lead_id, lead)
        self.assertFalse(charge.expiry_date)
        self.assertFalse(charge.partner_id.email)
        for xmlid in (
            "mail_template_charge_request",
            "mail_template_charge_reminder",
            "mail_template_charge_receipt",
        ):
            template = self.env.ref(f"payment_charge_request.{xmlid}")
            for field in ("subject", "body_html", "partner_to", "lang"):
                with self.subTest(template=xmlid, field=field):
                    rendered = template._render_field(field, charge.ids)
                    self.assertIn(charge.id, rendered)
            body = text(template._render_field("body_html", charge.ids)[charge.id])
            self.assertIn(charge.name, body)


@tagged("post_install", "-at_install")
class TestStageOnPayment(CrmChargeCommon):
    def _paid_lead(self, stage, amount=5900.0, paid=None):
        lead = self.create_lead(partner=self.juan, stage=stage)
        charge = self.lead_charge(lead, amount=amount, allow_partial=bool(paid))
        self.pay(charge, amount=paid)
        return lead, charge

    def test_64_stage_on_payment(self):
        """R92 (test 64): a paid charge moves the opportunity forward to the
        team's stage, never backwards."""
        self.set_policy("manual")
        self.team.with_user(self.marta).charge_paid_stage_id = self.stages[
            "Anticipo recibido"
        ]
        lead, charge = self._paid_lead("Propuesta")
        self.assertEqual(lead.stage_id, self.stages["Anticipo recibido"])
        self.assertIn(
            f"Etapa cambiada a Anticipo recibido por el cobro {charge.name}.",
            self.bodies(lead),
        )
        lead, _charge = self._paid_lead("Negociación")
        self.assertEqual(lead.stage_id, self.stages["Negociación"])
        # A partial payment moves nothing.
        lead, charge = self._paid_lead("Propuesta", amount=3000.0, paid=1000.0)
        self.assertEqual(charge.state, "partial")
        self.assertEqual(lead.stage_id, self.stages["Propuesta"])

    def test_64_won(self):
        """R92.2 (test 64): a won stage is reached through Community's won
        logic."""
        self.set_policy("manual")
        self.team.with_user(self.marta).charge_paid_stage_id = self.stages["Ganada"]
        lead, _charge = self._paid_lead("Negociación")
        self.assertEqual(lead.stage_id, self.stages["Ganada"])
        self.assertEqual(lead.won_status, "won")
        self.assertEqual(lead.probability, 100)

    def test_64_off(self):
        """R92 (test 64): with the setting empty, nothing moves."""
        self.set_policy("manual")
        self.assertFalse(self.team.charge_paid_stage_id)
        lead, _charge = self._paid_lead("Propuesta")
        self.assertEqual(lead.stage_id, self.stages["Propuesta"])

    def test_92_setting_rights(self):
        """R92: only sales administrators set the stage on payment; the
        stage must be one of the team or of no team."""
        with self.assertRaises(AccessError):
            self.team.with_user(self.rosa).charge_paid_stage_id = self.stages[
                "Propuesta"
            ]
        other_team = self.env["crm.team"].sudo().create({"name": "Otro equipo"})
        foreign = (
            self.env["crm.stage"]
            .sudo()
            .create({"name": "Ajena", "team_ids": [(6, 0, other_team.ids)]})
        )
        with self.assertRaises(ValidationError):
            self.team.with_user(self.marta).charge_paid_stage_id = foreign
        teams = self.env["crm.team"].with_context(lang="es_DO")
        arch = teams.with_user(self.marta).get_views([(False, "form")])
        self.assertIn('name="charge_paid_stage_id"', arch["views"]["form"]["arch"])
        arch = teams.with_user(self.rosa).get_views([(False, "form")])
        self.assertNotIn('name="charge_paid_stage_id"', arch["views"]["form"]["arch"])
