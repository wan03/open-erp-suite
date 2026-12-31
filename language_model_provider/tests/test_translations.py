# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from ..tools.request import ERROR_KINDS, LanguageModelError

MODULE = "language_model_provider"

# R17: the messages shown, in Spanish.
ES_MESSAGES = {
    "timeout": "El modelo no respondió en 120 segundos. Inténtelo de nuevo más tarde.",
    "unreachable": "No se pudo conectar con el servicio del modelo (Prueba).",
    "auth": "El servicio rechazó la clave de acceso. Avise a un administrador.",
    "busy": "El servicio del modelo está ocupado o limita las solicitudes. "
    "Inténtelo de nuevo en unos minutos.",
    "server": "El servicio del modelo devolvió un error (502).",
    "config": "La configuración del proveedor no es válida: el servicio no "
    "encontró el modelo.",
    "bad_response": "La respuesta del modelo no se pudo leer.",
    "truncated": "La respuesta del modelo quedó incompleta. Pida a un "
    "administrador que aumente el máximo de tokens.",
    "tool_call": "La respuesta del modelo pedía ejecutar una acción y se descartó.",
    "refused": "El modelo no quiso responder a esta solicitud.",
    "filtered": "El servicio bloqueó la respuesta con su filtro de contenido.",
    "paused": "El proveedor Prueba falló varias veces seguidas. Se volverá a "
    "intentar a partir de las 10:05.",
    "budget": "Se alcanzó el límite mensual de solicitudes de Comercial Ejemplo SRL.",
    "not_allowed": "Este proveedor no se puede usar para Comercial Ejemplo SRL.",
}

# R10, R30, R31, R33, R34, R52, R56: labels in Spanish.
ES_FIELDS = {
    "language.model.provider": {
        "name": "Nombre",
        "kind": "Tipo",
        "active": "Activo",
        "company_ids": "Empresas",
        "base_url": "Dirección del servicio",
        "model_name": "Modelo",
        "api_key": "Clave de acceso",
        "location": "Ubicación del servicio",
        "timeout": "Tiempo máximo de espera (s)",
        "max_output_tokens": "Máximo de tokens de respuesta",
        "send_temperature": "Enviar temperatura",
        "temperature": "Temperatura",
        "currency_id": "Moneda",
        "price_input": "Precio por millón de tokens de entrada",
        "price_output": "Precio por millón de tokens de salida",
        "failure_threshold": "Fallos seguidos antes de pausar",
        "pause_minutes": "Minutos de pausa",
    },
    "res.company": {
        "language_model_enabled": "Permitir el uso de modelos de lenguaje",
        "language_model_personal_data_basis": "Base para enviar datos personales "
        "al modelo",
        "language_model_transfer_basis": "Envío de datos a servicios en otro país",
        "language_model_monthly_requests": "Solicitudes al mes (empresa)",
        "language_model_user_monthly_requests": "Solicitudes al mes por usuario",
        "language_model_monthly_cost": "Gasto máximo al mes",
        "language_model_log_retention_days": "Conservar el registro (días)",
    },
    "res.partner": {
        "language_model_excluded": "Excluir del procesamiento con modelos de lenguaje",
    },
}

ES_SELECTIONS = {
    ("language.model.provider", "location"): {
        "on_premises": "En nuestros servidores",
        "in_country": "Servicio en el país de la empresa",
        "abroad": "Servicio en otro país",
    },
    ("language.model.provider", "kind"): {"fake": "Prueba (sin conexión)"},
    ("res.company", "language_model_personal_data_basis"): {
        "relationship": "Relación comercial o contractual con el contacto",
        "consent": "Consentimiento registrado del contacto",
        "dissociated": "Solo datos disociados (enmascarados)",
    },
    ("res.company", "language_model_transfer_basis"): {
        "precontractual": "Necesario para medidas precontractuales o para el contrato",
        "consent": "Solo con autorización registrada del contacto",
        "none": "No enviar datos fuera del país",
    },
}


@tagged("post_install", "-at_install")
class TestTranslations(TransactionCase):
    """Section 1: every user-visible string has a Spanish translation."""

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
        self.assertGreater(len(pot), 100)

    def test_r10_r31_labels(self):
        """R10, R30, R31, R33, R52, R56: field labels and choices in Spanish."""
        for model, labels in ES_FIELDS.items():
            descriptions = self.es[model].fields_get(list(labels), ["string"])
            for name, label in labels.items():
                self.assertEqual(descriptions[name]["string"], label, name)
        for (model, field), labels in ES_SELECTIONS.items():
            selection = dict(
                self.es[model]._fields[field]._description_selection(self.es)
            )
            # Other modules add provider kinds (R10): only ours are checked here.
            ours = {value: selection.get(value) for value in labels}
            self.assertEqual(ours, labels, field)
        help_text = self.es["res.company"].fields_get(
            ["language_model_personal_data_basis"], ["help"]
        )["language_model_personal_data_basis"]["help"]
        self.assertEqual(
            help_text,
            "Elija según el criterio de su asesor legal. La aplicación no decide "
            "por usted y guarda quién eligió y cuándo.",
        )

    def test_r17_messages(self):
        """R17: every error message in Spanish."""
        from datetime import datetime

        params = {
            "seconds": 120,
            "provider": "Prueba",
            "company": "Comercial Ejemplo SRL",
            "until": datetime(2026, 12, 15, 10, 5),
        }
        self.env.user.tz = "UTC"
        details = {"config": "model_not_found", "budget": "requests"}
        statuses = {"server": 502}
        for kind in ERROR_KINDS:
            error = LanguageModelError(
                kind,
                detail=details.get(kind),
                http_status=statuses.get(kind),
                **params,
            )
            self.assertEqual(error.user_message(self.es), ES_MESSAGES[kind], kind)
        texts = {
            "bad_request": "la solicitud no es válida",
            "too_large": "la solicitud es demasiado grande",
            "redirect": "el servicio respondió con una redirección",
            "kind_unavailable": "tipo de proveedor no disponible",
        }
        for detail, text in texts.items():
            message = LanguageModelError("config", detail=detail).user_message(self.es)
            self.assertEqual(
                message, f"La configuración del proveedor no es válida: {text}."
            )
        message = LanguageModelError(
            "budget", detail="cost", company="Comercial Ejemplo SRL"
        ).user_message(self.es)
        self.assertEqual(
            message, "Se alcanzó el límite mensual de gasto de Comercial Ejemplo SRL."
        )

    def test_r11_r30_messages(self):
        """R11, R30: validation messages in Spanish."""
        provider = self.es["language.model.provider"].new(
            {"name": "x", "kind": "fake", "model_name": "m", "base_url": "ftp://x"}
        )
        self.assertEqual(
            provider._address_problem(),
            "La dirección del servicio debe empezar por http:// o https://.",
        )
        provider.base_url = "https://u:p@x.test"
        self.assertEqual(
            provider._address_problem(),
            "La dirección del servicio no puede incluir usuario, contraseña, "
            "parámetros ni fragmentos.",
        )
        provider.base_url = "http://x.test"
        provider.api_key = "k"
        self.assertEqual(
            provider._address_problem(),
            "Una clave de acceso solo se envía por https:// (o a este mismo equipo).",
        )
