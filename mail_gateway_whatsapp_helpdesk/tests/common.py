# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section 10.1 of specs/mail_gateway_whatsapp_helpdesk.md: the base spec's data
(companies, users, gateway G1, contacts P1 and P2, consent K1, fake Meta) with the
support team, the users and the clock of this module."""

from datetime import datetime

from lxml import etree, html

from odoo.tests import freeze_time, new_test_user
from odoo.tools import html2plaintext

from odoo.addons.mail_gateway_whatsapp_document.tests.common import (
    BSUID_P1,
    PHONE_P1,
    WhatsAppCommon,
)

NOW = "2027-01-04 14:00:00"  # Monday, 10:00 in America/Santo_Domingo
CHOSEN = "2027-01-01 12:00:00"  # when the admin made G1's legal choices
# Section 10.1: G1's legal choices (R70, R72, R73); a support gateway needs
# them (R5)
LEGAL = {
    "whatsapp_update_consent_basis": "service_relationship",
    "whatsapp_privacy_notice_mode": "elsewhere",
    "whatsapp_complaint_notice_mode": "not_in_ack",
}
TS = "1799070900"  # 2027-01-04 13:55:00 UTC
TS_DATE = datetime(2027, 1, 4, 13, 55)


def text_of(message):
    """The text a user reads; links count by their text (html2plaintext would
    add footnotes for them)."""
    body = message.body or ""
    if "<a" in body:
        tree = html.fromstring(f"<div>{body}</div>")
        for link in tree.iter("a"):
            link.drop_tag()
        body = etree.tostring(tree, encoding="unicode")
    return html2plaintext(body).strip()


class WhatsAppHelpdeskCommon(WhatsAppCommon):
    @classmethod
    def _agent_groups(cls):
        return (
            "base.group_user,base.group_partner_manager,mail_gateway.gateway_user,"
            "helpdesk_mgmt.group_helpdesk_user"
        )

    @classmethod
    def _hook_groups(cls):
        return (
            "base.group_user,base.group_partner_manager,mail_gateway.gateway_user,"
            "helpdesk_mgmt.group_helpdesk_user"
        )

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.agent2 = new_test_user(
            cls.env,
            login="wa_agent2",
            name="Marta Díaz",
            groups=cls._agent_groups(),
            company_id=cls.c1.id,
            company_ids=[(6, 0, cls.c1.ids)],
            tz="America/Santo_Domingo",
        )
        cls.manager = new_test_user(
            cls.env,
            login="wa_manager",
            name="Manager",
            groups=cls._agent_groups() + ",helpdesk_mgmt.group_helpdesk_manager",
            company_id=cls.c1.id,
            company_ids=[(6, 0, cls.c1.ids)],
            tz="America/Santo_Domingo",
        )
        cls.admin2 = new_test_user(
            cls.env,
            login="wa_admin2",
            name="Admin Dos",
            groups="base.group_user,base.group_system",
            company_id=cls.c1.id,
            company_ids=[(6, 0, cls.c1.ids)],
            tz="America/Santo_Domingo",
        )
        Team = cls.env["helpdesk.ticket.team"]
        cls.ts = Team.create(
            {
                "name": "Soporte técnico",
                "company_id": cls.c1.id,
                "user_ids": [(6, 0, (cls.agent | cls.agent2 | cls.hook).ids)],
            }
        )
        cls.tv = Team.create(
            {
                "name": "Ventas postventa",
                "company_id": cls.c1.id,
                "user_ids": [(6, 0, cls.agent.ids)],
            }
        )
        with freeze_time(CHOSEN):
            cls.g1.with_user(cls.env.ref("base.user_admin")).write(
                {
                    "name": "Soporte",
                    "whatsapp_route": "support",
                    "whatsapp_ticket_team_id": cls.ts.id,
                    "whatsapp_reopen_days": 7,
                    # section 10.1: no acknowledgement and no out-of-hours
                    # reply unless a test sets them
                    "whatsapp_ack_text": False,
                    "whatsapp_closed_hours_text": False,
                    **LEGAL,
                }
            )
        ref = cls.env.ref
        cls.stage_new = ref("helpdesk_mgmt.helpdesk_ticket_stage_new")
        cls.stage_progress = ref("helpdesk_mgmt.helpdesk_ticket_stage_in_progress")
        cls.stage_awaiting = ref("helpdesk_mgmt.helpdesk_ticket_stage_awaiting")
        cls.stage_done = ref("helpdesk_mgmt.helpdesk_ticket_stage_done")
        cls.stage_cancelled = ref("helpdesk_mgmt.helpdesk_ticket_stage_cancelled")
        cls.channel_whatsapp = ref(
            "mail_gateway_whatsapp_helpdesk.helpdesk_ticket_channel_whatsapp"
        )
        cls.Ticket = cls.env["helpdesk.ticket"].with_context(active_test=False)
        cls.ta = cls._template(
            "Ticket asignado",
            "utility",
            "Hola {{1}}, su caso {{2}} está a cargo de {{3}}.",
            "300000000000011",
            model="helpdesk.ticket",
            fields={
                "{{1}}": "partner_id.name",
                "{{2}}": "number",
                "{{3}}": "user_id.name",
            },
            template_name="ticket_assigned",
        )

    # the incoming message of section 10.1, at 13:55 UTC on 2027-01-04
    def M(self, from_=PHONE_P1, id_="wamid.IN1", ts=TS, text="Hola", **kw):
        return super().M(from_=from_, id_=id_, ts=ts, text=text, **kw)

    def tickets_of(self, partner):
        return self.Ticket.search([("partner_id", "=", partner.id)], order="id")

    def ticket(self, partner=None, **values):
        """A ticket of P1 (or ``partner``) in team TS."""
        vals = {
            "name": "Caso",
            "description": "<p>Caso</p>",
            "team_id": self.ts.id,
            "partner_id": (partner or self.p1).id,
            "company_id": self.c1.id,
            "user_id": False,
        }
        vals.update(values)
        return self.env["helpdesk.ticket"].create(vals)

    def close(self, ticket, closed_date, stage=None):
        ticket.stage_id = stage or self.stage_done
        ticket.closed_date = closed_date
        return ticket

    def notes(self, record):
        return record.message_ids.filtered(
            lambda m: m.subtype_id == self.env.ref("mail.mt_note")
        ).sorted("id")


__all__ = [
    "BSUID_P1",
    "CHOSEN",
    "LEGAL",
    "NOW",
    "PHONE_P1",
    "TS",
    "TS_DATE",
    "WhatsAppHelpdeskCommon",
]
