# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 54-58, 59 (second half), 60, 61 and the CRM parts of 66
of specs/website_resource_booking.md, for bookings made in the back office.

The bookings made on the public pages are in test_website.py.
"""

from unittest.mock import patch

from lxml import etree
from lxml import html as lxml_html

from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import Form, freeze_time, tagged

from .common import SALESMAN, T0, CrmBookingCase, local

LOGGER = "odoo.addons.resource_booking_crm_lead.models.resource_booking"


@freeze_time(T0)
@tagged("post_install", "-at_install")
class TestLead(CrmBookingCase):
    def _form_fields(self, model, user):
        arch = self.env[model].with_user(user).get_views([(False, "form")])
        arch = arch["views"]["form"]["arch"]
        return set(etree.fromstring(arch).xpath("//field/@name"))

    def test_54_opportunity(self):
        """R67, R68, R69, R71, R73 (test 54, back office booking): one
        opportunity named after the type and the requester, with the
        requester's contact data, the type's team and tags, the first person
        booked as salesperson, the type's company, and the time and answers;
        the booking and its meeting point to it; it counts one booking."""
        booking = self._book()
        lead = booking.lead_id
        self.assertEqual(self._leads(), lead)
        self.assertEqual(lead.name, "Product demo \u2013 María Rodríguez")
        self.assertEqual(lead.type, "opportunity")
        self.assertEqual(lead.partner_id, self.maria)
        self.assertEqual(lead.contact_name, "María Rodríguez")
        self.assertEqual(lead.email_from, "maria@example.com")
        self.assertEqual(lead.phone, "+1 809 555 0101")
        self.assertEqual(lead.team_id, self.team)
        self.assertEqual(lead.tag_ids, self.tag)
        self.assertEqual(lead.user_id, self.ana)
        self.assertEqual(lead.company_id, self.company)
        description = str(lead.description)
        self.assertIn("Company name: Ejemplo Muebles SRL", description)
        self.assertIn("Team size: 11-50", description)
        self.assertIn("10:00 (America/Santo_Domingo)", description)
        self.assertIn("30 min", description)
        self.assertNotIn("Seats", description)
        self.assertEqual(booking.meeting_id.opportunity_id, lead)
        self.assertEqual(lead.resource_booking_ids, booking)
        self.assertEqual(lead.resource_booking_count, 1)
        xpath = f"//a[@data-oe-model='resource.booking'][@data-oe-id='{booking.id}']"
        self.assertTrue(
            self._notes(lead).filtered(
                lambda message: lxml_html.fragment_fromstring(
                    str(message.body), create_parent="div"
                ).xpath(xpath)
            ),
            "the new lead has a note linking to the booking",
        )

    def test_54_answers_escaped(self):
        """R69, R84: answers go into the description as text, escaped."""
        booking = self._book(
            answer_ids=self._answer_commands(company="<script>alert(1)</script>")
        )
        description = str(booking.lead_id.description)
        self.assertNotIn("<script>", description)
        self.assertIn("Company name:", description)

    def test_67_defaults(self):
        """R67: a type creates no lead unless asked; then an opportunity,
        reusing an open lead."""
        booking_type = self._booking_type(
            "Call back", self.c_luis, resource_calendar_id=self.office_hours.id
        )
        self.assertFalse(booking_type.create_lead)
        self.assertEqual(booking_type.lead_type, "opportunity")
        self.assertTrue(booking_type.lead_reuse)
        self.assertFalse(booking_type.lead_team_id)
        self.assertFalse(booking_type.lead_user_id)
        self.assertFalse(booking_type.lead_tag_ids)

    def test_67_team_company(self):
        """R67: the sales team is one of the type's company."""
        other_team = self.env["crm.team"].create(
            {"name": "Ventas Otra", "company_id": self.other_company.id}
        )
        with self.assertRaises(ValidationError):
            self.demo.lead_team_id = other_team
        shared_team = self.env["crm.team"].create(
            {"name": "Shared", "company_id": False}
        )
        self.demo.lead_team_id = shared_team
        self.assertEqual(self.demo.lead_team_id, shared_team)

    def test_68_when(self):
        """R68: no lead while the booking has no time, one when it gets its
        meeting, and no other when it is moved."""
        booking = self._book(start=False)
        self.assertFalse(booking.meeting_id)
        self.assertFalse(booking.lead_id)
        self.assertFalse(self._leads())
        booking.start = local(2027, 3, 10, 10)
        self.assertTrue(booking.meeting_id)
        lead = booking.lead_id
        self.assertTrue(lead)
        booking.start = local(2027, 3, 11, 10)
        self.assertEqual(booking.lead_id, lead)
        self.assertEqual(self._leads(), lead)
        # A lead deleted afterwards is not made again by a move.
        lead.unlink()
        booking.start = local(2027, 3, 12, 10)
        self.assertFalse(booking.lead_id)
        self.assertFalse(self._leads())

    def test_68_scheduled_from_calendar(self):
        """R68, R77: a booking scheduled by creating its meeting in the
        calendar, by a booking user who does not sell, gets its lead."""
        booking = self._book(
            start=False,
            user=self.bruno,
            partner=self.bruno.partner_id,
            combination_auto_assign=False,
            combination_id=self.c_ana.id,
        )
        self.assertFalse(booking.meeting_id)
        start = local(2027, 3, 10, 10)
        meeting = (
            self.env["calendar.event"]
            .with_user(self.bruno)
            .with_context(default_res_model_id=False, default_res_id=False)
            .create(
                {
                    "name": "Product demo",
                    "start": start,
                    "stop": local(2027, 3, 10, 10, 30),
                    "duration": 0.5,
                    "user_id": self.bruno.id,
                    "partner_ids": [Command.set(self.bruno.partner_id.ids)],
                    "resource_booking_ids": [Command.set(booking.ids)],
                }
            )
        )
        self.assertEqual(booking.meeting_id, meeting)
        lead = booking.sudo().lead_id
        self.assertTrue(lead)
        self.assertEqual(meeting.sudo().opportunity_id, lead)

    def test_68_type_without_lead(self):
        """R67, R68: types without "create a lead" make none."""
        booking = self._book(booking_type=self.room_hire)
        self.assertTrue(booking.meeting_id)
        self.assertFalse(booking.lead_id)
        self.assertFalse(self._leads())

    def test_70_lead_or_opportunity(self):
        """R70 (test 55): "lead" gives a lead only when leads are in use."""
        use_lead = self.env.ref("crm.group_use_lead")
        internal = self.env.ref("base.group_user")
        internal.implied_ids = [Command.unlink(use_lead.id)]
        self.demo.lead_type = "lead"
        first = self._book().lead_id
        self.assertEqual(first.type, "opportunity")
        internal.implied_ids = [Command.link(use_lead.id)]
        self.demo.lead_reuse = False
        second = self._book(start=local(2027, 3, 11, 10)).lead_id
        self.assertEqual(second.type, "lead")
        self.demo.lead_type = "opportunity"
        third = self._book(start=local(2027, 3, 12, 10)).lead_id
        self.assertEqual(third.type, "opportunity")

    def test_71_salesperson(self):
        """R71 (test 56): the type's salesperson first; without one and with
        nobody booked who sells, nobody."""
        self.demo.lead_user_id = self.luis
        booking = self._book()
        self.assertEqual(booking.combination_id, self.c_ana)
        self.assertEqual(booking.lead_id.user_id, self.luis)
        self.workshop.create_lead = True
        alice = self.env["res.partner"].create(
            {"name": "Alice Test", "email": "alice@example.com"}
        )
        workshop_booking = self._book(
            start=local(2027, 3, 9, 14), partner=alice, booking_type=self.workshop
        )
        self.assertTrue(workshop_booking.lead_id)
        self.assertFalse(workshop_booking.lead_id.user_id)

    def test_71_first_salesperson_booked(self):
        """R71: the first person booked (lowest id) who is an internal
        salesperson."""
        both = self.env["resource.booking.combination"].create(
            {"resource_ids": [Command.set((self.res_ana + self.res_luis).ids)]}
        )
        joint = self._booking_type(
            "Joint demo",
            both,
            duration=0.5,
            slot_duration=0.5,
            resource_calendar_id=self.office_hours.id,
            create_lead=True,
            lead_reuse=False,
        )
        first = self._book(booking_type=joint)
        self.assertEqual(first.lead_id.user_id, self.ana)
        self.ana.group_ids = [Command.unlink(self.env.ref(SALESMAN).id)]
        second = self._book(start=local(2027, 3, 11, 10), booking_type=joint)
        self.assertEqual(second.lead_id.user_id, self.luis)

    def _set_create_date(self, record, value):
        self.env.flush_all()
        self.env.cr.execute(
            f"UPDATE {record._table} SET create_date = %s WHERE id = %s",
            (value, record.id),
        )
        record.invalidate_recordset(["create_date"])

    def test_72_reuse(self):
        """R72 (test 57): the newest open lead of the customer's company is
        linked and told; a won one is not reused; without reuse, always a
        new one."""
        Lead = self.env["crm.lead"]
        won_stage = self.env["crm.stage"].create({"name": "Won", "is_won": True})
        older = Lead.create(
            {
                "name": "Older interest",
                "type": "opportunity",
                "partner_id": self.muebles.id,
                "company_id": self.company.id,
            }
        )
        open_opp = Lead.create(
            {
                "name": "Office furniture",
                "type": "opportunity",
                "partner_id": self.muebles.id,
                "company_id": self.company.id,
            }
        )
        won_opp = Lead.create(
            {
                "name": "Chairs",
                "type": "opportunity",
                "partner_id": self.maria.id,
                "company_id": self.company.id,
                "stage_id": won_stage.id,
            }
        )
        self._set_create_date(older, "2027-02-20 12:00:00")
        self._set_create_date(open_opp, "2027-03-01 12:00:00")
        self._set_create_date(won_opp, "2027-03-05 12:00:00")
        before = self._leads()
        booking = self._book()
        self.assertEqual(booking.lead_id, open_opp)
        self.assertEqual(self._leads(), before)
        self.assertEqual(booking.meeting_id.opportunity_id, open_opp)
        self.assertTrue(
            self._notes(open_opp).filtered(
                lambda message: "New booking: Product demo, " in str(message.body)
            )
        )
        self.assertFalse(
            self._notes(older).filtered(
                lambda message: "New booking" in str(message.body)
            )
        )
        # Only won (and archived) leads left: a new opportunity.
        (older + open_opp).action_archive()
        second = self._book(start=local(2027, 3, 11, 10))
        self.assertNotIn(second.lead_id, before)
        self.assertEqual(second.lead_id.type, "opportunity")
        # Without reuse, always a new one.
        (older + open_opp).action_unarchive()
        self.demo.lead_reuse = False
        third = self._book(start=local(2027, 3, 12, 10))
        self.assertNotIn(third.lead_id, before + second.lead_id)

    def test_72_other_company_not_reused(self):
        """R72: an open lead of another company is not reused."""
        elsewhere = self.env["crm.lead"].create(
            {
                "name": "Elsewhere",
                "type": "opportunity",
                "partner_id": self.maria.id,
                "company_id": self.other_company.id,
            }
        )
        booking = self._book()
        self.assertTrue(booking.lead_id)
        self.assertNotEqual(booking.lead_id, elsewhere)

    def test_74_later_changes(self):
        """R74 (test 58): moving and then cancelling the booking each post a
        note on the lead, which stays active in its stage."""
        booking = self._book()
        lead = booking.lead_id
        stage = lead.stage_id
        notes_before = self._notes(lead)
        booking.start = local(2027, 3, 11, 11)
        moved = self._notes(lead) - notes_before
        self.assertEqual(len(moved), 1)
        self.assertIn("was moved to", str(moved.body))
        self.assertIn("11:00 (America/Santo_Domingo)", str(moved.body))
        booking.action_cancel()
        cancelled = self._notes(lead) - notes_before - moved
        self.assertEqual(len(cancelled), 1)
        self.assertIn("was cancelled", str(cancelled.body))
        self.assertTrue(lead.active)
        self.assertEqual(lead.stage_id, stage)
        self.assertEqual(self._leads(), lead)

    def test_75_no_origin_without_request(self):
        """R75 (test 59, second half): a booking made in Python as Ana, with
        no request, has no origin, nor has its opportunity."""
        booking = self._book(user=self.ana)
        self.assertTrue(booking.lead_id)
        for record in (booking, booking.sudo().lead_id):
            self.assertFalse(record.campaign_id)
            self.assertFalse(record.source_id)
            self.assertFalse(record.medium_id)

    def test_75_origin_given(self):
        """R69, R75: an origin given to the booking goes to its lead."""
        campaign = self.env["utm.campaign"].create({"name": "Spring demo"})
        source = self.env["utm.source"].create({"name": "Newsletter"})
        medium = self.env["utm.medium"].create({"name": "Email"})
        booking = self._book(
            campaign_id=campaign.id, source_id=source.id, medium_id=medium.id
        )
        lead = booking.lead_id
        self.assertEqual(lead.campaign_id, campaign)
        self.assertEqual(lead.source_id, source)
        self.assertEqual(lead.medium_id, medium)

    def test_75a_no_consent(self):
        """R75a: a lead from a booking carries no marketing consent and puts
        nobody on a mailing list."""
        lead = self._book().lead_id
        self.assertTrue(lead)
        if "marketing_consent" in lead._fields:
            self.assertFalse(lead.marketing_consent)
        if "mailing.contact" in self.env:
            self.assertFalse(
                self.env["mailing.contact"].search(
                    [("email", "ilike", "maria@example.com")]
                )
            )

    def test_76_failure(self):
        """R76 (test 60, back office): when the lead cannot be created, the
        booking and its meeting stay, a note on the booking gives the reason,
        and a warning is logged."""
        Lead = self.env.registry["crm.lead"]
        with (
            patch.object(Lead, "create", side_effect=ValidationError("boom")),
            self.assertLogs(LOGGER, "WARNING") as logs,
        ):
            booking = self._book()
        self.assertIn("boom", "\n".join(logs.output))
        self.assertTrue(booking.exists())
        self.assertTrue(booking.meeting_id)
        self.assertFalse(booking.lead_id)
        self.assertFalse(self._leads())
        self.assertTrue(
            self._notes(booking).filtered(lambda message: "boom" in str(message.body))
        )

    def test_77_access(self):
        """R77 (test 61): salespeople see the booking's lead; a booking user
        who does not sell does not; only booking users see the lead's
        bookings count."""
        booking = self._book()
        self.assertIn("lead_id", self._form_fields("resource.booking", self.ana))
        self.assertEqual(booking.with_user(self.ana).lead_id, booking.lead_id)
        booking.message_subscribe(partner_ids=self.bruno.partner_id.ids)
        as_bruno = booking.with_user(self.bruno)
        self.assertTrue(as_bruno.read(["start"]))
        self.assertNotIn("lead_id", self._form_fields("resource.booking", self.bruno))
        with self.assertRaises(AccessError):
            as_bruno.read(["lead_id"])
        lead = booking.lead_id
        self.assertEqual(lead.with_user(self.ana).resource_booking_count, 1)
        self.assertIn("resource_booking_count", self._form_fields("crm.lead", self.ana))
        self.assertNotIn(
            "resource_booking_count", self._form_fields("crm.lead", self.sara)
        )
        self.assertFalse(
            self.env["crm.lead"]
            .with_user(self.sara)
            .fields_get(["resource_booking_count", "resource_booking_ids"])
        )

    def test_77_public_lead_as_superuser(self):
        """R77: the lead is made even when the booking is made by a user who
        cannot create leads."""
        booking = self._book(user=self.bruno, partner=self.bruno.partner_id)
        self.assertTrue(booking.sudo().lead_id)

    def test_85_type_form(self):
        """R85 (test 66, CRM part): a booking manager sets the CRM fields of a
        type in its form."""
        with Form(self.env["resource.booking.type"].with_user(self.marta)) as form:
            form.name = "Consultation"
            form.resource_calendar_id = self.office_hours
            form.create_lead = True
            form.lead_type = "lead"
            form.lead_team_id = self.team
            form.lead_user_id = self.luis
            form.lead_tag_ids.add(self.tag)
            form.lead_reuse = False
        booking_type = form.record
        self.assertTrue(booking_type.create_lead)
        self.assertEqual(booking_type.lead_type, "lead")
        self.assertEqual(booking_type.lead_team_id, self.team)
        self.assertEqual(booking_type.lead_user_id, self.luis)
        self.assertEqual(booking_type.lead_tag_ids, self.tag)
        self.assertFalse(booking_type.lead_reuse)
