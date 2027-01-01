# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section 1 and R3: every string of the day screen is in Spanish."""

import json
import re

from odoo.tests import TransactionCase, tagged

from ..controllers.day_screen import day_screen_catalogue
from .day_screen_catalogue import (
    FIXTURE_PATH,
    FIXTURE_START,
    PO_PATH,
    POT_PATH,
    javascript_catalogue,
    read_catalog,
    source_terms,
)

FIXTURE_ENTRY = re.compile(r'(?:"((?:[^"\\]|\\.)*)"|(\w+)):\s*"((?:[^"\\]|\\.)*)"')

# The Spanish texts the spec writes for the day screen (sections J-P and R),
# with the placeholders the implementation uses. Oracle for es.po.
SPEC_TEXTS = [
    "Hoy",
    "Atrasadas",
    "Completadas hoy",
    "Apoyo",
    "Cómo llegar",
    "Llamar",
    "Por iniciar",
    "En curso",
    "Completada — por enviar",
    "Completada",
    "Con cambios no aplicados",
    "Instrucciones",
    "Tiempo",
    "Hoja de trabajo",
    "Materiales",
    "Notas de cierre",
    "Firma del cliente",
    "Completar",
    "Iniciar",
    "Pausar",
    "Reanudar",
    "Completar orden",
    "Sí",
    "No",
    "Tomar foto",
    "Elegir de la galería",
    "Quitar",
    "Borrar respuesta",
    "Obligatoria",
    "%(r)s de %(t)s obligatorias respondidas",
    "Agregar material",
    "Otro material",
    "Unidades",
    "Nombre de quien firma",
    "Cédula o pasaporte",
    "Aceptar firma",
    "Borrar",
    "Se detendrá el tiempo de %(order)s. ¿Continuar?",
    "¿Completar %(order)s? Después no podrá cambiar las respuestas.",
    "La firma ya no corresponde porque hubo cambios después de firmar. "
    "Pida al cliente que firme de nuevo.",
    "No se pudo guardar en el teléfono. No cierre esta pantalla y libere espacio.",
    "Su sesión terminó. Entre de nuevo para enviar %(n)s cambios.",
    "En este teléfono hay %(n)s cambios sin enviar de otro usuario.",
    "Tiene %(n)s cambios sin enviar. Quedarán guardados en este teléfono hasta "
    "que vuelva a entrar. ¿Salir?",
    "Sin conexión. Datos del %(date)s a las %(time)s.",
    "Necesita conexión la primera vez que abre su jornada en este teléfono.",
    "Todo enviado",
    "%(n)s por enviar",
    "Enviando…",
    "Sin conexión — %(n)s por enviar",
    "%(n)s no aplicados",
    "Sin enviar",
    "Foto dañada en el teléfono; tómela de nuevo.",
    "Firma dañada en el teléfono; pida al cliente que firme de nuevo.",
    "La foto es demasiado grande.",
    "Queda poco espacio en el teléfono para fotos (%(mb)s MB).",
    "Esta orden no está asignada a usted.",
    "Entendido",
    "La empresa guarda la ubicación de este teléfono al iniciar y al completar "
    "cada orden. No se registra su ubicación en ningún otro momento.",
    "Salir",
    "Enviar ahora",
    "Falta responder: %(question)s",
    "%(question)s: tiene %(n)s de %(min)s fotos obligatorias.",
    "Falta la firma del cliente.",
    "El valor debe estar entre %(min)s y %(max)s %(unit)s.",
    "El valor debe ser al menos %(min)s %(unit)s.",
    "El valor debe ser como máximo %(max)s %(unit)s.",
    "El texto tiene %(n)s caracteres; el máximo es %(max)s.",
    "La opción elegida no pertenece a esta pregunta.",
    "Solo se aceptan fotos JPEG, PNG o WebP.",
    "Esta pregunta admite como máximo %(max)s fotos.",
    "La cantidad debe ser mayor que cero.",
    "Con mi firma confirmo que se realizó el servicio descrito arriba.",
    "Fotografíe solo el equipo y el trabajo realizado. Evite que aparezcan "
    "personas o documentos personales.",
]


@tagged("post_install", "-at_install")
class TestDayScreenTranslations(TransactionCase):
    """R3, section 1: the day screen's strings have their Spanish text."""

    def test_r3_es_po_complete(self):
        """Every term of the module's own POT is translated in es.po, none
        fuzzy, and both files have the same terms."""
        po = read_catalog(PO_PATH)
        pot = read_catalog(POT_PATH)
        po_ids = {m.id for m in po if m.id}
        self.assertEqual(po_ids, {m.id for m in pot if m.id})
        self.assertFalse([m.id for m in po if m.id and not m.string])
        self.assertFalse([m.id for m in po if m.id and m.fuzzy])
        self.assertGreater(len(po_ids), 90)

    def test_r3_every_javascript_string_is_in_the_pot(self):
        """The POT is not stale: each _t() of the day screen is in it."""
        pot_ids = {m.id for m in read_catalog(POT_PATH) if m.id}
        self.assertFalse(sorted(source_terms() - pot_ids))

    def test_r3_spec_texts_are_shipped(self):
        """The Spanish texts of the spec are the ones in es.po."""
        shipped = {m.string for m in read_catalog(PO_PATH) if m.id}
        self.assertFalse([text for text in SPEC_TEXTS if text not in shipped])

    def test_r3_page_catalogue_is_es_po(self):
        """The page carries the Spanish of es.po for every term of its code,
        whatever the user's language (section 1)."""
        self.assertEqual(day_screen_catalogue(), javascript_catalogue())
        self.assertEqual(
            day_screen_catalogue()["This order is not assigned to you."],
            "Esta orden no está asignada a usted.",
        )

    def test_catalogue_fixture_matches_es_po(self):
        """The unit tests' Spanish fixture is generated from es.po."""
        # The entries, not their layout: prettier wraps the long ones and takes
        # the quotes off single words.
        text = FIXTURE_PATH.read_text(encoding="utf-8")
        body = text[text.index(FIXTURE_START) + len(FIXTURE_START) :]
        entries = {
            json.loads(f'"{quoted or bare}"'): json.loads(f'"{spanish}"')
            for quoted, bare, spanish in FIXTURE_ENTRY.findall(body)
        }
        self.assertEqual(
            entries,
            javascript_catalogue(),
            "Run: python3 fieldservice_worker_day/tests/day_screen_catalogue.py",
        )
