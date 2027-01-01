# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Survey V2 (feature H3) and issue #298: tickets from the public website
form, never revealing internal teams, behind Community's captcha hook and a
per-visitor limit."""

import json
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import LIMIT_PARAM, PublicFormCase


@tagged("post_install", "-at_install")
class TestPublicForm(PublicFormCase):
    def test_01_visitor_opens_ticket(self):
        """H3: a visitor who is not signed in sends the form and a ticket
        exists, in the chosen public team and the website's company."""
        response = self._post_form(team_id=self.public_team.id)
        self.assertEqual(response.status_code, 200)
        ticket_id = json.loads(response.text).get("id")
        ticket = self._tickets()
        self.assertEqual(len(ticket), 1)
        self.assertEqual(ticket.id, ticket_id)
        self.assertEqual(ticket.name, "Impresora no imprime")
        self.assertEqual(ticket.partner_name, "Ana Ficticia")
        self.assertIn("La impresora de la oficina no imprime.", ticket.description)
        self.assertEqual(ticket.team_id, self.public_team)
        self.assertEqual(ticket.company_id, self.company)

    def test_02_internal_team_never_used(self):
        """Issue #298: a team not open to the public form is not used, even
        when its id is sent by hand; the ticket gets no team."""
        self._post_form(team_id=self.internal_team.id)
        ticket = self._tickets()
        self.assertEqual(len(ticket), 1)
        self.assertFalse(ticket.team_id)

    def test_03_public_user_cannot_read_teams(self):
        """Issue #298: the public user has no read access to teams, so no
        route can list internal teams to a visitor."""
        public = self.env.ref("base.public_user")
        Team = self.env["helpdesk.ticket.team"].with_user(public)
        with self.assertRaises(AccessError):
            Team.search([("id", "=", self.internal_team.id)]).read(["name"])

    def test_04_internal_or_foreign_category_dropped(self):
        """Issue #298: only categories customers may choose (shown in the
        portal, of the website's company or of none) are kept."""
        self._post_form(category_id=self.internal_category.id)
        self.assertFalse(self._tickets().category_id)
        self._tickets().unlink()
        self._post_form(category_id=self.public_category.id)
        self.assertEqual(self._tickets().category_id, self.public_category)

    def test_05_other_company_team(self):
        """Issue #298: a team of another company is never used by a website
        of this company, and the ticket belongs to the website's company."""
        other = self.env["res.company"].create({"name": "Otra Empresa Ficticia"})
        other_team = self.env["helpdesk.ticket.team"].create(
            {
                "name": "Soporte Otra",
                "company_id": other.id,
                "show_in_website_form": True,
            }
        )
        Ticket = self.env["helpdesk.ticket"]
        values = Ticket.website_form_input_filter(
            self._fake_request(), {"name": "x", "team_id": other_team.id}
        )
        self.assertNotIn("team_id", values)
        self.assertEqual(values["company_id"], self.company.id)
        no_company_team = self.env["helpdesk.ticket.team"].create(
            {"name": "Soporte Común", "company_id": False, "show_in_website_form": True}
        )
        values = Ticket.website_form_input_filter(
            self._fake_request(address="192.0.2.11"),
            {"name": "x", "team_id": no_company_team.id},
        )
        self.assertEqual(values["team_id"], no_company_team.id)
        self.public_team.active = False
        values = Ticket.website_form_input_filter(
            self._fake_request(address="192.0.2.12"),
            {"name": "x", "team_id": self.public_team.id},
        )
        self.assertNotIn("team_id", values)

    @mute_logger("odoo.http")
    def test_06_captcha(self):
        """V2: the form goes through Community's captcha hook (which
        google_recaptcha and website_cf_turnstile implement) with the
        'website_form' action; a refused captcha creates no ticket."""
        actions = []

        def verify(model, action):
            actions.append(action)
            raise UserError(model.env._("Captcha refused"))

        with patch.object(
            self.env.registry["ir.http"], "_verify_request_recaptcha_token", verify
        ):
            response = self._post_form()
        self.assertEqual(actions, ["website_form"])
        self.assertNotEqual(response.status_code, 200)
        self.assertFalse(self._tickets())

        def accept(model, action):
            actions.append(action)

        with patch.object(
            self.env.registry["ir.http"], "_verify_request_recaptcha_token", accept
        ):
            self._post_form()
        self.assertEqual(len(self._tickets()), 1)

    def test_07_limit_per_visitor(self):
        """Issue #298: one visitor may send a limited number of tickets per
        hour; over it, the form answers an error and creates nothing."""
        self.env["ir.config_parameter"].sudo().set_param(LIMIT_PARAM, "2")
        for _i in range(2):
            self.assertIn('"id"', self._post_form().text)
        response = self._post_form()
        self.assertEqual(
            json.loads(response.text).get("error"),
            "You have sent too many requests in a short time. Please try again later.",
        )
        self.assertEqual(len(self._tickets()), 2)

    def test_08_limit_is_per_visitor_and_hourly(self):
        """Issue #298: the limit counts each visitor apart, the last hour
        only, keeps no address in clear, and 0 turns it off."""
        self.env["ir.config_parameter"].sudo().set_param(LIMIT_PARAM, "1")
        Ticket = self.env["helpdesk.ticket"]

        def first():
            return self._fake_request(address="198.51.100.7")

        Ticket.website_form_input_filter(first(), {"name": "x"})
        with self.assertRaises(UserError):
            Ticket.website_form_input_filter(first(), {"name": "x"})
        Ticket.website_form_input_filter(
            self._fake_request(address="198.51.100.8"), {"name": "x"}
        )
        Submission = self.env["website.helpdesk.submission"]
        self.assertFalse(Submission.search([("visitor_key", "ilike", "198.51")]))
        Submission.search([("visitor_key", "!=", False)]).write(
            {"submitted_at": fields.Datetime.now() - timedelta(minutes=61)}
        )
        Ticket.website_form_input_filter(first(), {"name": "x"})
        self.env["ir.config_parameter"].sudo().set_param(LIMIT_PARAM, "0")
        for _i in range(3):
            Ticket.website_form_input_filter(first(), {"name": "x"})

    def test_10_form_prepared_twice_counts_once(self):
        """website_crm prepares every form twice in one request: the visitor
        sent one ticket, not two."""
        self.env["ir.config_parameter"].sudo().set_param(LIMIT_PARAM, "1")
        Ticket = self.env["helpdesk.ticket"]
        request = self._fake_request(address="198.51.100.9")
        Ticket.website_form_input_filter(request, {"name": "x"})
        Ticket.website_form_input_filter(request, {"name": "x"})
        with self.assertRaises(UserError):
            Ticket.website_form_input_filter(
                self._fake_request(address="198.51.100.9"), {"name": "x"}
            )

    def test_09_old_submissions_removed(self):
        """Issue #298: the visitors' traces are kept one day."""
        Submission = self.env["website.helpdesk.submission"]
        old = Submission.create({"visitor_key": "old"})
        old.submitted_at = fields.Datetime.now() - timedelta(days=2)
        recent = Submission.create({"visitor_key": "recent"})
        Submission._gc_old_submissions()
        self.assertFalse(old.exists())
        self.assertTrue(recent.exists())
