# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 4 and 5 of "A and B: goals" (related goals, amounts and
currencies), and the other rules of R10 to R13 and R32."""

from datetime import date, datetime

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import DAY, HOUR, T0, GoalCase


@tagged("post_install", "-at_install")
class TestGoalRelated(GoalCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Fixture F2's contacts and template MT2 (without the sales team).
        cls.partner_1, cls.partner_2 = cls.env["res.partner"].create(
            [
                {"name": "Eva Soto", "email": "eva@example.com"},
                {"name": "Fede Cruz", "email": "fede@example.com"},
            ]
        )
        cls.model_partner = cls.env["ir.model"]._get("res.partner")
        cls.mail_template_2 = cls.env["mail.template"].create(
            {
                "name": "MT2",
                "model_id": cls.model_partner.id,
                "subject": "Hello from our team",
                "body_html": cls.mail_template.body_html,
            }
        )

    def _related_goal(self, **values):
        goal = {
            "goal_kind": "related",
            "goal_model_id": self.model_lead.id,
            "goal_related_domain": "[('won_status', '=', 'won')]",
            "goal_link_field_id": self.field("crm.lead", "partner_id").id,
            "goal_date_field_id": self.field("crm.lead", "date_closed").id,
            "goal_amount_field_id": self.field("crm.lead", "expected_revenue").id,
            "goal_stop": True,
            "attribution_days": 7,
            "attribution_basis": "sent",
        }
        goal.update(values)
        return goal

    def _create_g3(self):
        """Automation G3 "Contacts to deals" on contacts, step C1."""
        g3 = self._create_configuration(
            "Contacts to deals",
            domain="[('email', 'in', ['eva@example.com', 'fede@example.com'])]",
            model=self.model_partner,
        )
        g3.write(self._related_goal())
        c1 = self._create_step(
            g3, "Hello", "mail", mail_template_id=self.mail_template_2.id
        )
        return g3, c1

    def _won_lead(self, name, partner, amount, moment, **values):
        with self.at(moment):
            lead = self.env["crm.lead"].create(
                {
                    "name": name,
                    "partner_id": partner.id,
                    "expected_revenue": amount,
                    **values,
                }
            )
            lead.action_set_won()
        self.assertEqual(lead.won_status, "won")
        return lead

    def test_ag04_related_goal(self):
        """AG-4 (R10 related, R11, R13, R32): won leads of the contacts."""
        n0 = self._won_lead("Deal N0", self.partner_2, 700, T0 - DAY)
        g3, c1 = self._create_g3()
        with self.mock_mail_gateway(), self.mockSMSGateway():
            self.enrol(g3, T0)
            self.run_steps_at(T0)
            n1 = self._won_lead("Deal N1", self.partner_1, 400, T0 + 3 * HOUR)
            n2 = self._won_lead("Deal N2", self.partner_1, 800, T0 + DAY)
            self.run_goal_job(T0 + DAY + HOUR)
        trace = self.traces(c1, self.partner_1)
        self.assertRecordValues(
            self.hits(g3, self.partner_1),
            [
                {
                    "res_model": "crm.lead",
                    "res_id": n1.id,
                    "goal_date": T0 + 3 * HOUR,
                    "amount": 400.0,
                    "attributed": True,
                    "trace_id": trace.id,
                    "configuration_step_id": c1.id,
                },
                {
                    "res_model": "crm.lead",
                    "res_id": n2.id,
                    "goal_date": T0 + DAY,
                    "amount": 800.0,
                    "attributed": True,
                    "trace_id": trace.id,
                    "configuration_step_id": c1.id,
                },
            ],
        )
        self.assertFalse(self.hits(g3, self.partner_2), f"{n0.name} predates P2")
        g3.invalidate_recordset()
        self.assertRecordValues(
            g3,
            [
                {
                    "goal_enrolled_count": 2,
                    "goal_reached_count": 1,
                    "goal_attributed_count": 1,
                    "goal_revenue": 1200.0,
                    "goal_attributed_revenue": 1200.0,
                }
            ],
        )

    def test_ag04_link_field_refused(self):
        """AG-4 (R10): a link field that targets neither the automation's
        model nor contacts is refused."""
        g3, _c1 = self._create_g3()
        with self.assertRaises(ValidationError):
            g3.goal_link_field_id = self.field("crm.lead", "team_id")
        # A goal on another model must name a link and a date field.
        with self.assertRaises(ValidationError):
            g3.goal_date_field_id = False

    def test_r10_link_field_targets(self):
        """R10: on an automation over leads, a link to leads or to contacts
        is accepted; on contacts, a link to contacts points at the
        participant itself."""
        g1, _e1, _e2, _e3 = self._create_g1()
        g1.write(
            self._related_goal(
                goal_link_field_id=self.field("crm.lead", "partner_id").id
            )
        )
        self.assertEqual(g1.goal_kind, "related")
        self.assertEqual(g1._goal_link_target(), "partner")
        g3, _c1 = self._create_g3()
        self.assertEqual(g3._goal_link_target(), "document")
        with self.assertRaises(ValidationError):
            g3.goal_amount_field_id = self.field("crm.lead", "name")
        with self.assertRaises(ValidationError):
            g3.attribution_days = 366
        with self.assertRaises(ValidationError):
            g3.attribution_days = -1

    def test_ag05_currency(self):
        """AG-5 (R13 currency): an amount in EUR is converted to the main
        company's USD at the goal date."""
        self.assertEqual(self.company_1.currency_id, self.usd)
        eur = self.env.ref("base.EUR")
        eur.active = True
        company_2 = self.env["res.company"].create(
            {"name": "Second Example Co", "currency_id": eur.id}
        )
        self.env.user.company_ids += company_2
        self.env["res.currency.rate"].create(
            {
                "currency_id": eur.id,
                "name": date(2026, 3, 1),
                "rate": 0.9,
                "company_id": self.company_1.id,
            }
        )
        g4, _e1, _e2, _e3 = self._create_g1(
            name="Lead to win (all companies)",
            domain="[('type', '=', 'lead'), ('email_from', '=', 'uma@example.com')]",
        )
        self.assertFalse(g4.company_id)
        self.assertEqual(g4.reporting_currency_id, self.usd)
        lead_6 = self.env["crm.lead"].create(
            {
                "name": "Uma Gil",
                "type": "lead",
                "email_from": "uma@example.com",
                "company_id": company_2.id,
                "expected_revenue": 900,
            }
        )
        self.assertEqual(lead_6.company_currency, eur)
        with self.mock_mail_gateway(), self.mockSMSGateway():
            self.enrol(g4, T0)
            self.run_steps_at(T0)
            self.set_won(lead_6, T0 + DAY)
            self.run_goal_job(T0 + DAY + HOUR)
        self.assertRecordValues(
            self.hits(g4, lead_6),
            [{"amount": 1000.0, "currency_id": self.usd.id, "attributed": True}],
        )

    def test_r13_float_amount(self):
        """R13: an integer or float field is taken as it is; no amount field
        gives 0."""
        g1, _e1, _e2, _e3 = self._create_g1(
            goal_amount_field_id=self.field("crm.lead", "probability").id
        )
        g1_no_amount, _e1, _e2, _e3 = self._create_g1(
            name="Lead to win (no amount)", goal_amount_field_id=False
        )
        with self.mock_mail_gateway(), self.mockSMSGateway():
            self.enrol(g1, T0)
            self.enrol(g1_no_amount, T0)
            self.set_won(self.lead_1, T0 + DAY)
            self.run_goal_job(T0 + DAY + HOUR)
        self.assertRecordValues(self.hits(g1, self.lead_1), [{"amount": 100.0}])
        self.assertRecordValues(
            self.hits(g1_no_amount, self.lead_1), [{"amount": 0.0}]
        )

    def test_r12_date_field(self):
        """R12: a date field's day counts until 23:59:59 UTC, so a goal dated
        on the enrolment day counts; an empty date field gives no hit; a goal
        without date field has the time of the check."""
        date_field = self.field("crm.lead", "date_deadline")
        g1, _e1, _e2, _e3 = self._create_g1(
            goal_domain="[('priority', '=', '3')]",
            goal_date_field_id=date_field.id,
        )
        g1_no_date, _e1, _e2, _e3 = self._create_g1(
            name="Lead to win (no date)",
            goal_domain="[('priority', '=', '3')]",
            goal_date_field_id=False,
        )
        with self.mock_mail_gateway(), self.mockSMSGateway():
            self.enrol(g1, T0)
            self.enrol(g1_no_date, T0)
            with self.at(T0 + HOUR):
                (self.lead_1 | self.lead_2).priority = "3"
                self.lead_1.date_deadline = T0.date()
            # Before the end of the day, the goal time is still to come.
            self.run_goal_job(T0 + 2 * HOUR)
            self.assertFalse(self.hits(g1))
            self.assertRecordValues(
                self.hits(g1_no_date),
                [{"goal_date": T0 + 2 * HOUR}, {"goal_date": T0 + 2 * HOUR}],
            )
            self.run_goal_job(T0 + DAY)
        self.assertRecordValues(
            self.hits(g1), [{"goal_date": datetime(2026, 3, 2, 23, 59, 59)}]
        )
        self.assertFalse(self.hits(g1, self.lead_2), "no date, no hit")

    def test_r32_goal_record_counted_once(self):
        """R32: one goal record of two participants counts once in revenue,
        with the amount of its earliest hit."""
        # A contact with no email, so that the leads keep their own addresses
        # (two leads with one address would get one email between them).
        household = self.env["res.partner"].create({"name": "Soto household"})
        (self.lead_1 | self.lead_2).partner_id = household
        self.assertEqual(self.lead_2.email_from, "ben@example.com")
        g7 = self._create_configuration(
            "Leads to deals",
            domain=f"[('type', '=', 'lead'), ('id', 'in', {self.leads[:2].ids})]",
        )
        g7.write(
            self._related_goal(
                goal_related_domain="[('type', '=', 'opportunity'), "
                "('won_status', '=', 'won')]"
            )
        )
        e1 = self._create_step(g7, "First note", "mail")
        with self.mock_mail_gateway(), self.mockSMSGateway():
            self.enrol(g7, T0)
            self.run_steps_at(T0)
            deal = self._won_lead(
                "Deal for the Sotos", household, 900, T0 + DAY, type="opportunity"
            )
            self.run_goal_job(T0 + DAY + HOUR)
        hits = self.hits(g7)
        self.assertEqual(len(hits), 2)
        self.assertEqual(set(hits.mapped("res_id")), {deal.id})
        self.assertEqual(set(hits.mapped("configuration_step_id")), {e1})
        g7.invalidate_recordset()
        e1.invalidate_recordset()
        self.assertRecordValues(
            g7,
            [
                {
                    "goal_reached_count": 2,
                    "goal_attributed_count": 2,
                    "goal_revenue": 900.0,
                    "goal_attributed_revenue": 900.0,
                }
            ],
        )
        self.assertEqual((e1.goal_conversion_count, e1.goal_revenue), (2, 900.0))
