# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R3, R19, R54, R66, R70, R87 (issue #335): for the same case, the phone
and the server say the same thing in Spanish; and the Spanish terms that
differ between the phone and the office are each in their place."""

from odoo.tests import tagged
from odoo.tools.translate import code_translations

from ..controllers.day_screen import day_screen_catalogue
from .common import LANG, DayCase, pdf_bytes
from .day_screen_catalogue import MODULE_DIR, source_terms


@tagged("post_install", "-at_install")
class TestSameTexts(DayCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.catalogue = day_screen_catalogue()
        cls.javascript_terms = source_terms()
        templates = (MODULE_DIR / "static" / "src").rglob("*.xml")
        cls.template_texts = "".join(
            path.read_text(encoding="utf-8") for path in templates
        )

    def phone(self, msgid, **values):
        """What the phone shows: its Spanish text for ``msgid``, filled as
        its ``sprintf`` does. The text is either passed to ``_t()`` in the
        phone's code or written in one of its templates."""
        if msgid not in self.javascript_terms:
            self.assertIn(msgid, self.template_texts, "the phone uses this text")
        return self.catalogue[msgid] % values if values else self.catalogue[msgid]

    def rejected(self, change, **kwargs):
        result = self.sync_one(change, **kwargs)
        self.assertEqual(result["state"], "rejected", result)
        return result["message"]

    def test_r19_r54_answers(self):
        """R19 checked on the phone (R54) and on the server (R87
        ``invalid_value``)."""
        q2, q3, q5 = self.q(2), self.q(3), self.q(5)
        self.assertEqual(
            self.rejected(self.answer(self.o1, q2, 700)),
            self.phone(
                "The value must be between %(min)s and %(max)s %(unit)s.",
                min="0",
                max="600",
                unit="psi",
            ),
        )
        self.assertEqual(
            self.rejected(self.answer(self.o1, q5, "x" * 501)),
            self.phone(
                "The text has %(n)s characters; the maximum is %(max)s.", n=501, max=500
            ),
        )
        other_option = self.option(self.q(3, self.o2), "Limpio")
        self.assertEqual(
            self.rejected(self.answer(self.o1, q3, other_option.id)),
            self.phone("The chosen option does not belong to this question."),
        )
        self.assertEqual(
            self.rejected(self.answer(self.o1, self.q(1), "quizás")),
            self.phone("The chosen option does not belong to this question."),
        )
        self.assertEqual(
            self.rejected(self.answer(self.o1, q2, "doce")),
            self.phone("Enter a number; use a dot for decimals."),
        )
        # The forms with one limit, with and without a unit (the worksheet's
        # own texts; the unit comes with its space).
        worksheet = code_translations.get_python_translations(
            "fieldservice_worksheet", LANG
        )
        for worksheet_id, phone_id, values in (
            (
                "The value must be at least %(min)s%(unit)s.",
                "The value must be at least %(min)s %(unit)s.",
                {"min": "0", "unit": "psi"},
            ),
            (
                "The value must be at most %(max)s%(unit)s.",
                "The value must be at most %(max)s %(unit)s.",
                {"max": "600", "unit": "psi"},
            ),
            (
                "The value must be at least %(min)s%(unit)s.",
                "The value must be at least %(min)s.",
                {"min": "0", "unit": ""},
            ),
            (
                "The value must be at most %(max)s%(unit)s.",
                "The value must be at most %(max)s.",
                {"max": "10", "unit": ""},
            ),
        ):
            unit = f" {values['unit']}" if values["unit"] else ""
            server_values = dict(values, unit=unit)
            self.assertEqual(
                worksheet[worksheet_id] % server_values,
                self.phone(phone_id, **values),
            )

    def test_r19_photos(self):
        """R19 for photos: the same texts for a file that is not a photo and
        for one photo too many."""
        damaged = self.option(self.q(3), "Dañado").id
        self.sync_one(self.answer(self.o1, self.q(3), damaged))
        raw = pdf_bytes()
        result = self.blob(
            self.photo_fields(self.o1, self.q(4), raw), raw, "filtro.jpg"
        )
        self.assertEqual(
            result["message"],
            self.phone("Only JPEG, PNG or WebP photos are accepted."),
        )
        worksheet = code_translations.get_python_translations(
            "fieldservice_worksheet", LANG
        )
        self.assertEqual(
            worksheet["This question accepts at most %(max)s photos."] % {"max": 3},
            self.phone("This question accepts at most %(max)s photos.", max=3),
        )

    def test_r66_r56_materials_and_notes(self):
        """R66 and R56: materials and closing notes."""
        self.assertEqual(
            self.rejected(
                self.change(
                    "material_add",
                    self.o1,
                    {"material": "q0", "product_id": self.m2.id, "quantity": 0},
                )
            ),
            self.phone("The quantity must be greater than zero."),
        )
        self.assertEqual(
            self.rejected(
                self.change(
                    "material_add",
                    self.o1,
                    {"material": "d201", "description": "x" * 201, "quantity": 1},
                )
            ),
            self.phone("Describe the material in at most %(max)s characters.", max=200),
        )
        self.assertEqual(
            self.rejected(self.change("notes", self.o1, {"text": "x" * 5001})),
            self.phone(
                "The closing notes have %(count)s characters; the maximum is %(max)s.",
                count=5001,
                max=5000,
            ),
        )

    def test_r70_signer(self):
        """R70, R106: the signer's name and number."""
        self.assertEqual(
            self.sign(self.o1, name="P")["message"],
            self.phone(
                "Write the name of the person who signs "
                "(%(min)s to %(max)s characters).",
                min=2,
                max=100,
            ),
        )
        self.company.fsm_day_signer_id_mode = "name_id"
        self.assertEqual(
            self.sign(self.o1)["message"],
            self.phone(
                "The identity card or passport number of the signer is missing."
            ),
        )
        self.assertEqual(
            self.sign(self.o1, signer_id_number="12")["message"],
            self.phone(
                "Write the identity card or passport number (%(min)s to %(max)s "
                "letters, digits or dashes).",
                min=5,
                max=20,
            ),
        )

    def test_r87_r23_r75_server_answers(self):
        """R87 and the blockers (R23, R75): what the phone says itself for
        a case the server also reports."""
        api = self.env["fsm.day.api"].with_context(lang=LANG)
        for code, msgid in (
            ("not_own_order", "This order is not assigned to you."),
            ("too_large", "The file is too large."),
        ):
            self.assertEqual(api._fsm_day_message(code), self.phone(msgid))
        damaged = self.option(self.q(3), "Dañado").id
        self.sync_one(self.answer(self.o1, self.q(3), damaged))
        order = self.order_of(self.day(), self.o1)
        blockers = [b["message"] for b in order["blockers"]]
        self.assertEqual(
            blockers,
            [
                self.phone(
                    "Missing answer: %(question)s", question="¿El equipo enciende?"
                ),
                self.phone(
                    "Missing answer: %(question)s", question="Presión de refrigerante"
                ),
                self.phone(
                    "%(question)s: has %(n)s of %(min)s required photos.",
                    question="Foto del filtro dañado",
                    n=0,
                    min=1,
                ),
                self.phone("The customer's signature is missing."),
            ],
        )

    def test_r51_r63_r88_terms_in_their_place(self):
        """«Iniciar», «Tiempo» and «No aplicados» on the phone (R51, R88);
        «Inicio», «Hora» and «No aplicado» in the office, for the same
        English words."""
        # Texts of the phone's templates (not _t() calls in its code).
        self.assertEqual(self.catalogue["Start work"], "Iniciar")
        self.assertEqual(self.catalogue["Time worked"], "Tiempo")
        self.assertEqual(self.catalogue["Unapplied changes"], "No aplicados")
        self.assertEqual(self.phone("Not applied (%(n)s)", n=1), "No aplicados (1)")
        env = self.env(context=dict(self.env.context, lang=LANG))

        def label(model, field):
            return env[model].fields_get([field])[field]["string"]

        def selection(model, field):
            return dict(env[model]._fields[field]._description_selection(env))

        self.assertEqual(label("fsm.day.interval", "start"), "Inicio")
        self.assertEqual(label("fsm.day.checkpoint", "device_time"), "Hora")
        self.assertEqual(selection("fsm.day.checkpoint", "event")["start"], "Inicio")
        self.assertEqual(
            selection("fsm.day.change", "state")["rejected"], "No aplicado"
        )
        self.assertEqual(
            label("fsm.order", "fsm_day_interval_ids"), "Tiempo del técnico"
        )
