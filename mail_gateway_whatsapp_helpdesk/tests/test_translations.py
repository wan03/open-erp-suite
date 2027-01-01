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
        # Models of this module also get fields and labels from other installed
        # modules: only the terms of its own template count.
        template = {
            entry.msgid
            for entry in polib.pofile(
                file_path(
                    "mail_gateway_whatsapp_helpdesk/i18n/"
                    "mail_gateway_whatsapp_helpdesk.pot"
                )
            )
        }
        self.assertGreater(len(terms & template), len(template) * 0.9)
        missing = sorted(term for term in template if term and not catalogue.get(term))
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

    # ------------------------------------------------------------------
    # Step 6: legal choices (R70-R73, R5, R71; test 43)
    # ------------------------------------------------------------------
    def selection(self, model, name):
        field = self.env_es[model]._fields[name]
        return dict(field._description_selection(self.env_es))

    def test_43_legal_labels(self):
        """Test 43 (R70, R72, R73): the legal choices and their options read
        as in the spec, with their sources."""
        Gateway = "mail.gateway"
        self.assertEqual(
            self.label(Gateway, "whatsapp_update_consent_basis"),
            "Base para enviar avisos de tickets",
        )
        self.assertEqual(
            self.selection(Gateway, "whatsapp_update_consent_basis"),
            {
                "recorded_opt_in": "Solo con aceptación registrada",
                "service_relationship": "El cliente escribió sobre este caso",
            },
        )
        self.assertEqual(
            self.label(Gateway, "whatsapp_privacy_notice_mode"), "Aviso de privacidad"
        )
        self.assertEqual(
            self.selection(Gateway, "whatsapp_privacy_notice_mode"),
            {
                "first_contact": "Enviar aviso al primer mensaje",
                "elsewhere": "No enviar: el aviso se da por otro medio",
            },
        )
        self.assertEqual(
            self.label(Gateway, "whatsapp_complaint_notice_mode"),
            "Plazo de reclamación",
        )
        self.assertEqual(
            self.selection(Gateway, "whatsapp_complaint_notice_mode"),
            {
                "in_ack": "Indicar el plazo en el acuse de recibo",
                "not_in_ack": "No indicarlo en WhatsApp",
            },
        )
        self.assertEqual(
            self.label("mail.whatsapp.consent", "privacy_notice_date"),
            "Aviso de privacidad enviado",
        )
        gateway = self.g1.with_env(self.env_es)
        self.assertEqual(
            gateway._whatsapp_legal_options("update_consent_basis"),
            [
                (
                    "recorded_opt_in",
                    "Solo con aceptación registrada",
                    "Ley 172-13, art. 5, numeral 4 (consentimiento expreso); política "
                    "de Meta sobre aceptación previa.",
                ),
                (
                    "service_relationship",
                    "El cliente escribió sobre este caso",
                    "Ley 172-13, art. 27, numeral 4 (datos de una relación comercial o "
                    "contractual, necesarios para cumplirla); política de Meta: la "
                    "aceptación puede ser general si cumple la ley local.",
                ),
            ],
        )
        self.assertEqual(
            [
                source
                for _v, _l, source in gateway._whatsapp_legal_options(
                    "privacy_notice_mode"
                )
            ],
            [
                "Ley 172-13, art. 5, numeral 3.",
                "Ley 172-13, art. 27, numeral 4; aviso propio de la empresa.",
            ],
        )
        self.assertEqual(
            [
                source
                for _v, _l, source in gateway._whatsapp_legal_options(
                    "complaint_notice_mode"
                )
            ],
            [
                "Ley 358-05, art. 62, literal d).",
                "Ley 358-05, art. 62 (ventas a distancia; el plazo puede informarse "
                "en otro documento de la venta).",
            ],
        )
        form = self.env_es["mail.gateway"].get_view(
            self.env.ref("mail_gateway_whatsapp_document.mail_gateway_form_view").id,
            "form",
        )["arch"]
        tree = etree.fromstring(form)
        group = tree.xpath("//group[@name='whatsapp_legal']")[0]
        self.assertEqual(group.get("string"), "Decisiones legales")
        self.assertEqual(
            tree.xpath("//button[@name='action_whatsapp_legal_history']")[0].get(
                "string"
            ),
            "Historial",
        )
        warning = tree.xpath("//div[@name='whatsapp_legal_missing']")[0]
        self.assertEqual(
            " ".join(warning.itertext()).strip(),
            "Faltan decisiones legales: este número no enviará avisos hasta que se "
            "elijan.",
        )

    def test_26_legal_record_in_spanish(self):
        """Test 26 (R71) in Spanish: who chose, and the log keeps the Spanish
        label and source of the choice."""
        self.admin2.lang = LANG
        gateway = self.g1.with_user(self.admin2).with_context(lang=LANG)
        gateway.whatsapp_privacy_notice_mode = "first_contact"
        self.assertEqual(
            gateway.whatsapp_privacy_notice_mode_chosen,
            "Elegido por Admin Dos el 04/01/2027 10:00",
        )
        line = self.env["mail.gateway.legal.choice"].search(
            [("gateway_id", "=", self.g1.id)], order="id desc", limit=1
        )
        self.assertEqual(line.value_label, "Enviar aviso al primer mensaje")
        self.assertEqual(line.source, "Ley 172-13, art. 5, numeral 3.")
        # even when the administrator works in English
        self.admin2.lang = "en_US"
        self.g1.with_user(self.admin2).with_context(
            lang="en_US"
        ).whatsapp_privacy_notice_mode = "elsewhere"
        line = self.env["mail.gateway.legal.choice"].search(
            [("gateway_id", "=", self.g1.id)], order="id desc", limit=1
        )
        self.assertEqual(line.value_label, "No enviar: el aviso se da por otro medio")

    def test_05_legal_errors(self):
        """R5, R73: errors in Spanish, naming the missing choice."""
        values = {
            "name": "Soporte 2",
            "gateway_type": "whatsapp",
            "token": "OTHER",
            "company_id": self.c1.id,
            "whatsapp_route": "support",
            "whatsapp_ticket_team_id": self.ts.id,
            "whatsapp_privacy_notice_mode": "elsewhere",
            "whatsapp_complaint_notice_mode": "not_in_ack",
        }
        with self.assertRaises(ValidationError) as error:
            self.env_es["mail.gateway"].create(values)
        self.assertEqual(
            str(error.exception),
            "Elija las decisiones legales antes de que este número atienda soporte: "
            "Base para enviar avisos de tickets.",
        )
        with self.assertRaises(ValidationError) as error:
            self.g1.with_env(self.env_es).whatsapp_complaint_notice_mode = "in_ack"
        self.assertEqual(
            str(error.exception),
            "Indique los días que tienen los clientes para reclamar.",
        )

    # ------------------------------------------------------------------
    # Step 3: updates (R40, R44, R45; test 43)
    # ------------------------------------------------------------------
    def test_43_update_labels(self):
        """Test 43 and section 11: the update settings, the rating link and
        the default acknowledgement."""
        expected = {
            "whatsapp_ack_text": "Acuse de recibo",
            "whatsapp_update_assigned_template_id": "Aviso de asignación",
            "whatsapp_update_solved_template_id": "Aviso de resolución",
            "whatsapp_solved_stage_ids": "Etapas de resolución",
            "whatsapp_update_reopened_template_id": "Aviso de reapertura",
            "whatsapp_update_rating_template_id": "Solicitud de valoración",
        }
        for name, label in expected.items():
            self.assertEqual(self.label("mail.gateway", name), label)
        kinds = self.selection("mail.whatsapp.template.variable", "value_kind")
        self.assertEqual(kinds["rating_link"], "Enlace de valoración")
        form = self.env_es["mail.gateway"].get_view(
            self.env.ref("mail_gateway_whatsapp_document.mail_gateway_form_view").id,
            "form",
        )["arch"]
        group = etree.fromstring(form).xpath("//group[@name='whatsapp_updates']")[0]
        self.assertEqual(group.get("string"), "Avisos al cliente")
        gateway = self.env_es["mail.gateway"].create(
            {"name": "Nuevo", "gateway_type": "whatsapp", "token": "NEW"}
        )
        self.assertEqual(
            gateway.whatsapp_ack_text,
            "Recibimos su mensaje. Su número de caso es {numero}. Le responderemos "
            "por esta vía.",
        )

    # ------------------------------------------------------------------
    # Step 4: unknown numbers, limits, blocking (R53-R56; test 43)
    # ------------------------------------------------------------------
    def test_43_spam_labels(self):
        """Test 43 and section 11: the unknown-number policy, the limits and
        the blocking fields."""
        self.assertEqual(
            self.label("mail.gateway", "whatsapp_unknown_policy"),
            "Números desconocidos",
        )
        self.assertEqual(
            self.selection("mail.gateway", "whatsapp_unknown_policy"),
            {
                "create_contact": "Crear contacto y ticket",
                "conversation_only": "Solo conversación; un agente decide",
            },
        )
        self.assertEqual(
            self.label("mail.gateway", "whatsapp_ticket_limit_per_day"),
            "Tickets por número en 24 horas",
        )
        self.assertEqual(
            self.label("mail.gateway", "whatsapp_unknown_limit_per_hour"),
            "Contactos nuevos por hora",
        )
        self.assertEqual(
            self.label("mail.whatsapp.consent", "support_blocked"),
            "Bloqueado para soporte",
        )
        self.assertEqual(self.label("whatsapp.support.block", "reason"), "Motivo")
        action = self.env.ref(
            "mail_gateway_whatsapp_helpdesk.helpdesk_ticket_action_whatsapp_block"
        )
        self.assertEqual(action.with_env(self.env_es).name, "Bloquear número")
        form = self.env_es["mail.whatsapp.consent"].get_view(
            self.env.ref(
                "mail_gateway_whatsapp_document.mail_whatsapp_consent_view_form"
            ).id,
            "form",
        )["arch"]
        button = etree.fromstring(form).xpath(
            "//button[@name='action_whatsapp_support_unblock']"
        )[0]
        self.assertEqual(button.get("string"), "Desbloquear número")

    def test_54_limit_note(self):
        """R54: the note of the ticket limit, in the webhook user's language."""
        self.g1.whatsapp_reopen_days = 0
        channel = self.env["mail.gateway.whatsapp"]._whatsapp_conversation(
            self.g1, "18095550101", self.p1
        )
        for hour in (15, 18, 21):
            ticket = self.ticket()
            ticket.sudo().write(
                {
                    "whatsapp_channel_id": channel.id,
                    "whatsapp_created_by_route": True,
                    "whatsapp_route_date": datetime(2027, 1, 3, hour),
                }
            )
            self.close(ticket, datetime(2027, 1, 3, hour))
        self.post_webhook(self.M())
        self.assertEqual(
            text_of(channel.message_ids.sorted("id")[-1]),
            "No se creó un ticket: este número ya abrió 3 tickets en 24 horas.",
        )

    def test_43_hours_labels(self):
        """Test 43 and R50-R52: the opening hours fields and their error."""
        self.assertEqual(
            self.label("mail.gateway", "whatsapp_support_calendar_id"),
            "Horario de atención",
        )
        self.assertEqual(
            self.label("mail.gateway", "whatsapp_closed_hours_text"),
            "Respuesta fuera de horario",
        )
        form = self.env_es["mail.gateway"].get_view(
            self.env.ref("mail_gateway_whatsapp_document.mail_gateway_form_view").id,
            "form",
        )["arch"]
        group = etree.fromstring(form).xpath("//group[@name='whatsapp_hours']")[0]
        self.assertEqual(group.get("string"), "Horario")
        calendar = self.env["resource.calendar"].create(
            {"name": "Otra empresa", "company_id": self.c2.id}
        )
        with self.assertRaises(ValidationError) as error:
            self.g1.with_env(self.env_es).whatsapp_support_calendar_id = calendar
        self.assertEqual(
            str(error.exception),
            "El horario de atención debe ser de la misma empresa que el número de "
            "WhatsApp.",
        )
