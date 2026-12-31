# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section 10.12 for the strings of step 2 (R74 and section 11): what users see
is in Spanish with es_DO loaded."""

from datetime import datetime

import polib
from lxml import etree

from odoo.exceptions import UserError, ValidationError
from odoo.tests import freeze_time, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import TranslationModuleReader

from .common import NOW, WhatsAppHelpdeskCommon, text_of

LANG = "es_DO"


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestTranslations(WhatsAppHelpdeskCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang(LANG)
        cls.env["ir.module.module"]._load_module_terms(
            ["mail_gateway_whatsapp_helpdesk"], [LANG], overwrite=True
        )
        cls.env_es = cls.env(context=dict(cls.env.context, lang=LANG))
        (cls.hook | cls.agent).write({"lang": LANG})

    def test_every_term(self):
        """Every term the module shows (labels, views, messages, help texts)
        has a Spanish translation in i18n/es.po."""
        catalogue = {
            entry.msgid: entry.msgstr
            for entry in polib.pofile(
                file_path("mail_gateway_whatsapp_helpdesk/i18n/es.po")
            )
            if not entry.obsolete
        }
        reader = TranslationModuleReader(
            self.env.cr, modules=["mail_gateway_whatsapp_helpdesk"]
        )
        terms = {
            source
            for module, _type, _name, _id, source, _value, _comments in reader
            if module == "mail_gateway_whatsapp_helpdesk" and source
        }
        self.assertTrue(terms)
        missing = sorted(term for term in terms if not catalogue.get(term))
        self.assertFalse(missing, "terms without Spanish translation")

    def label(self, model, name):
        return self.env_es[model]._fields[name]._description_string(self.env_es)

    def test_labels(self):
        """Section 11: gateway, ticket and contact labels."""
        route = self.env_es["mail.gateway"]._fields["whatsapp_route"]
        values = dict(route._description_selection(self.env_es))
        self.assertEqual(values["support"], "Crear o continuar un ticket")
        self.assertEqual(
            self.label("mail.gateway", "whatsapp_ticket_team_id"), "Equipo de soporte"
        )
        self.assertEqual(
            self.label("mail.gateway", "whatsapp_reopen_days"),
            "Reabrir tickets cerrados hace menos de (días)",
        )
        self.assertEqual(
            self.label("mail.gateway", "whatsapp_reopen_stage_id"), "Etapa al reabrir"
        )
        self.assertEqual(
            self.label("helpdesk.ticket", "whatsapp_channel_id"),
            "Conversación de WhatsApp",
        )
        self.assertEqual(
            self.label("helpdesk.ticket", "whatsapp_last_message_date"),
            "Último WhatsApp",
        )
        self.assertEqual(
            self.label("res.partner", "whatsapp_auto_created"), "Creado por WhatsApp"
        )
        Ticket = self.env_es["helpdesk.ticket"]
        search = Ticket.get_view(
            self.env.ref("helpdesk_mgmt.helpdesk_ticket_view_search").id, "search"
        )["arch"]
        node = etree.fromstring(search).xpath("//filter[@name='whatsapp']")[0]
        self.assertEqual(node.get("string"), "Por WhatsApp")
        form = Ticket.with_user(self.agent).get_view(
            self.env.ref("helpdesk_mgmt.ticket_view_form").id, "form"
        )["arch"]
        node = etree.fromstring(form).xpath(
            "//button[@name='action_whatsapp_open_conversation']"
        )[0]
        self.assertEqual(node.get("string"), "Conversación de WhatsApp")
        partner_search = self.env_es["res.partner"].get_view(
            self.env.ref("base.view_res_partner_filter").id, "search"
        )["arch"]
        node = etree.fromstring(partner_search).xpath(
            "//filter[@name='whatsapp_auto_created']"
        )[0]
        self.assertEqual(node.get("string"), "Creado por WhatsApp")
        self.assertEqual(self.channel_whatsapp.with_env(self.env_es).name, "WhatsApp")

    def test_errors(self):
        """R2, R3, R26: errors in Spanish."""
        gateway = self.g1.with_env(self.env_es)
        with self.assertRaises(ValidationError) as error:
            gateway.whatsapp_ticket_team_id = False
        self.assertEqual(
            str(error.exception),
            "Elija el equipo de soporte que recibe los tickets de este número.",
        )
        team_c2 = self.env["helpdesk.ticket.team"].create(
            {"name": "Soporte C2", "company_id": self.c2.id}
        )
        with self.assertRaises(ValidationError) as error:
            gateway.whatsapp_ticket_team_id = team_c2
        self.assertEqual(
            str(error.exception),
            "El equipo de soporte debe ser de la misma empresa que el número de "
            "WhatsApp.",
        )
        self.post_webhook(self.M())
        # as the web client calls it: in the language of the user
        channel = self.conversation().with_user(self.agent).with_context(lang=LANG)
        with self.assertRaises(UserError) as error:
            channel.execute_command_soporte(body="/soporte HT99999")
        self.assertEqual(str(error.exception), "No se encontró el ticket HT99999.")
        self.g1.write({"whatsapp_route": "none", "whatsapp_ticket_team_id": False})
        with self.assertRaises(UserError) as error:
            channel.execute_command_soporte(body="/soporte")
        self.assertEqual(
            str(error.exception),
            "Este número no tiene un equipo de soporte para traspasos.",
        )

    def test_notes(self):
        """R23, R25, R26: notes in Spanish, for a Spanish-speaking webhook user
        and agent."""
        old = self.close(self.ticket(), datetime(2026, 12, 1))
        x = self.close(self.ticket(), datetime(2027, 1, 1, 14))
        self.post_webhook(self.M())
        self.assertEqual(
            text_of(self.notes(x)[-1]),
            "Reabierto por un mensaje de WhatsApp del cliente.",
        )
        x.stage_id = self.stage_done
        x.closed_date = datetime(2026, 12, 2)
        self.conversation().sudo().whatsapp_document_model = False
        self.post_webhook(self.M(id_="wamid.IN2"))
        y = self.tickets_of(self.p1) - x - old
        self.assertEqual(text_of(self.notes(y)[-1]), f"Continúa del ticket {x.number}.")
        self.assertEqual(
            text_of(self.notes(x)[-1]),
            f"El cliente volvió a escribir por WhatsApp; se abrió el ticket "
            f"{y.number}.",
        )
        self.send_template(self.p1, self.t1)
        # as the web client calls it: in the language of the user
        channel = self.conversation().with_user(self.agent).with_context(lang=LANG)
        channel.execute_command_soporte(body=f"/soporte {old.number}")
        self.assertEqual(
            text_of(channel.message_ids.sorted("id")[-1]),
            f"Conversación enlazada al ticket {old.number}.",
        )
        self.assertEqual(
            text_of(self.p1.message_ids.sorted("id")[-1]),
            f"La conversación de WhatsApp pasó al ticket {old.number}.",
        )

    def test_window(self):
        """R12: the window line in Spanish."""
        self.post_webhook(self.M())
        ticket = self.tickets_of(self.p1).with_user(self.agent).with_context(lang=LANG)
        self.assertEqual(
            ticket.whatsapp_window_summary, "Mensajes libres hasta 05/01/2027 09:55"
        )
        with freeze_time("2027-01-05 14:00:00"):
            ticket.invalidate_recordset(["whatsapp_window_summary"])
            self.assertEqual(
                ticket.whatsapp_window_summary,
                "Solo plantillas (ventana de 24 horas cerrada)",
            )
