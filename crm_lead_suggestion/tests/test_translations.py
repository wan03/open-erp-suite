# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

MODULE = "crm_lead_suggestion"

# R120, R125, R150, R154: labels in Spanish, as the spec gives them.
ES_FIELDS = {
    "res.company": {
        "lead_suggestion_enabled": "Sugerencias en oportunidades",
        "lead_suggestion_provider_id": "Proveedor",
        "lead_suggestion_field_ids": "Datos de la oportunidad que se envían",
        "lead_suggestion_personal_field_ids": "Datos de contacto que se envían",
        "lead_suggestion_send_messages": "Enviar la conversación",
        "lead_suggestion_max_messages": "Número máximo de mensajes",
        "lead_suggestion_max_message_chars": "Caracteres máximos por mensaje",
        "lead_suggestion_max_total_chars": "Caracteres máximos de la conversación",
        "lead_suggestion_include_notes": "Incluir notas internas",
        "lead_suggestion_attachment_names": "Incluir los nombres de los adjuntos "
        "(nunca su contenido)",
        "lead_suggestion_mask": "Enmascarar nombres, correos, teléfonos y números "
        "de identidad",
        "lead_suggestion_mailing_optout": "Tratar como exclusión las bajas de correo "
        "y teléfono",
        "lead_suggestion_reuse_days": "Reutilizar la sugerencia si los datos no "
        "cambian (días)",
        "lead_suggestion_allow_regenerate": "Permitir generar de nuevo con los "
        "mismos datos",
        "lead_suggestion_default_reply_lang": "Idioma del borrador si el cliente no "
        "habla español ni inglés",
        "lead_suggestion_disclosure": "Aviso en los borradores de respuesta",
        "lead_suggestion_disclosure_text": "Texto del aviso",
        "lead_suggestion_retention_days": "Conservar las sugerencias (días)",
    },
    "crm.lead": {
        "suggestion_next_step": "Próximo paso",
        "suggestion_summary": "Resumen de la conversación",
        "suggestion_reply": "Borrador de respuesta",
    },
    "crm.lead.suggestion.feedback": {
        "reason": "Motivo",
        "note": "Nota",
    },
}

ES_SELECTIONS = {
    ("res.company", "lead_suggestion_disclosure"): {
        "none": "No añadir aviso",
        "footer": "Añadir un aviso al final del borrador",
    },
    ("crm.lead.suggestion.feedback", "reason"): {
        "wrong": "Información incorrecta",
        "irrelevant": "No aplica a esta oportunidad",
        "tone": "Tono o estilo inadecuado",
        "language": "Idioma equivocado",
        "unsafe": "Contenido inapropiado o sospechoso",
        "other": "Otro motivo",
    },
}

# R151, R154: button labels of the page and the dialog.
ES_VIEW_TERMS = {
    "Suggestions": "Sugerencias",
    "Create activity": "Crear actividad",
    "Use in a reply": "Usar en una respuesta",
    "Generate suggestions": "Generar sugerencias",
    "Generate again": "Generar de nuevo",
    "Preview what will be sent": "Ver qué se enviará",
    "Useful": "Útil",
    "Not useful": "No es útil",
    "Save": "Guardar",
    "Suggestions with a language model": "Sugerencias con modelo de lenguaje",
    "The opportunity's data changed since this suggestion.": "Los datos de la "
    "oportunidad cambiaron desde esta sugerencia.",
}


@tagged("post_install", "-at_install")
class TestTranslations(TransactionCase):
    """R156: every user-visible string has a Spanish translation."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_ES")
        cls.env["ir.module.module"]._load_module_terms(
            [MODULE], ["es_ES"], overwrite=True
        )
        cls.es = cls.env(context=dict(cls.env.context, lang="es_ES"))

    def test_es_po_complete(self):
        """Every term of the module's POT has a Spanish translation, none
        fuzzy, and the POT and es.po have the same terms."""
        po = PoFileReader(file_path(f"{MODULE}/i18n/es.po")).pofile
        pot = PoFileReader(file_path(f"{MODULE}/i18n/{MODULE}.pot")).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual({entry.msgid for entry in po}, {entry.msgid for entry in pot})
        self.assertGreater(len(pot), 80)
        terms = {entry.msgid: entry.msgstr for entry in po}
        for source, spanish in ES_VIEW_TERMS.items():
            self.assertEqual(terms.get(source), spanish, source)

    def test_r120_labels(self):
        """R120, R125, R151, R154: field labels and choices in Spanish."""
        for model, labels in ES_FIELDS.items():
            descriptions = self.es[model].fields_get(list(labels), ["string"])
            for name, label in labels.items():
                self.assertEqual(descriptions[name]["string"], label, name)
        for (model, field), labels in ES_SELECTIONS.items():
            selection = dict(
                self.es[model]._fields[field]._description_selection(self.es)
            )
            self.assertEqual(selection, labels, field)

    def test_r125_default_notice(self):
        """R125: the default notice, in Spanish and English."""
        company = self.env["res.company"]
        self.assertEqual(
            company._lead_suggestion_default_disclosure("es_ES"),
            "Este mensaje se preparó con ayuda de un sistema automático y lo revisó "
            "una persona antes de enviarlo.",
        )
        self.assertEqual(
            company._lead_suggestion_default_disclosure("en_US"),
            "This message was prepared with the help of an automated system and "
            "reviewed by a person before sending.",
        )

    def test_r156_prompt_not_translated(self):
        """R156: the texts for the model are not translatable terms."""
        po = PoFileReader(file_path(f"{MODULE}/i18n/es.po")).pofile
        sources = " ".join(entry.msgid for entry in po)
        self.assertNotIn("You help a salesperson", sources)
        self.assertNotIn("Untrusted", sources)
