# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R70, R71, R72 and acceptance test E15: the termination record, and the
reason only a person chooses. Nothing suggests, orders by likelihood,
preselects or remembers a reason: not in the form, not in an import, not in a
direct call."""

from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, tagged
from odoo.tools import mute_logger

from .common import TERMINATION, D, DoTerminationCase

# R72, in the order of the Labour Code (the first article each row cites).
CODE_ORDER = [
    "mutuo_consentimiento",
    "fin_contrato",
    "fuerza_mayor",
    "desahucio_empleador",
    "desahucio_trabajador",
    "art82",
    "jubilacion",
    "despido",
    "despido_injustificado",
    "dimision",
    "dimision_justificada",
]

R72_NAMES = {
    "desahucio_empleador": "Desahucio ejercido por el empleador",
    "desahucio_trabajador": "Desahucio ejercido por el trabajador (renuncia)",
    "despido": "Despido (art. 88)",
    "despido_injustificado": "Despido declarado injustificado",
    "dimision": "Dimisión",
    "dimision_justificada": "Dimisión declarada justificada",
    "mutuo_consentimiento": "Mutuo consentimiento",
    "fin_contrato": "Fin del contrato por tiempo o por obra",
    "art82": "Terminación del art. 82",
    "fuerza_mayor": "Caso fortuito o fuerza mayor",
    "jubilacion": "Jubilación o retiro",
}

T_E1 = "Elija el motivo de la terminación."


@tagged("post_install", "-at_install")
class TestRecord(DoTerminationCase):
    """R70: the record and its fields."""

    def test_r70_fields_and_notice_days(self):
        """R70: notice days given are T minus the communication date, at
        least 0; a new record is a draft."""
        record = self.termination(self.ana, D(2026, 9, 30), D(2026, 9, 10))
        self.assertEqual(record.state, "borrador")
        self.assertEqual(record.notice_days_given, 20)
        record.date_communicated = D(2026, 10, 2)
        self.assertEqual(record.notice_days_given, 0)
        states = dict(
            self.env[TERMINATION]
            .with_context(lang="es_DO")
            ._fields["state"]
            ._description_selection(self.env(context={"lang": "es_DO"}))
        )
        self.assertEqual(
            list(states.values()), ["Borrador", "Confirmada", "Liquidada", "Pagada"]
        )

    def test_r70_one_record_per_contract_end(self):
        """R70: one record per contract end."""
        self.termination(self.ana, D(2026, 9, 30))
        with self.assertRaises(ValidationError), mute_logger("odoo.sql_db"):
            self.termination(self.ana, D(2026, 9, 30), D(2026, 9, 1))

    def test_r70_only_drafts_are_deleted(self):
        """A confirmed record stays; a draft can be deleted."""
        draft = self.termination(self.tomas, D(2026, 9, 30))
        confirmed = self.termination(self.ana, D(2026, 9, 30))
        self.choose(confirmed, "mutuo_consentimiento")
        confirmed.action_confirm()
        with self.assertRaises(UserError):
            confirmed.unlink()
        draft.unlink()
        self.assertFalse(draft.exists())

    def test_r70_display_name_without_reason(self):
        """The record's name, which activities and notifications show, is the
        employee and T, never the reason."""
        record = self.termination(self.ana, D(2026, 9, 30))
        self.choose(record, "despido")
        name = self.spanish(record).display_name
        self.assertIn("Ana Ficticia Pérez", name)
        self.assertNotIn("Despido", name)


@tagged("post_install", "-at_install")
class TestReasonInTheForm(DoTerminationCase):
    """R71 and E15 in the form."""

    def test_e15_form_opens_empty(self):
        """E15: the form opens with an empty reason, ordinal and pension
        answer."""
        with self.form() as form:
            self.assertFalse(form.reason)
            self.assertFalse(form.art82_ordinal)
            self.assertFalse(form.contributory_pension)
            form.employee_id = self.ana
            form.date_communicated = D(2026, 9, 30)
            form.date_end = D(2026, 9, 30)
        record = form.record
        self.assertFalse(record.reason)
        self.assertFalse(record.reason_user_id)
        self.assertFalse(record.reason_date)

    def test_r71_nothing_preselects_in_the_form(self):
        """R71: a default in the action's context or a remembered default
        (a user's or everyone's "set default") does not preselect a reason."""
        self.env["ir.default"].set(TERMINATION, "reason", "despido")
        self.env["ir.default"].set(
            TERMINATION, "reason", "dimision", user_id=self.officer.id
        )
        self.env["ir.default"].set(TERMINATION, "art82_ordinal", "2")
        self.env["ir.default"].set(TERMINATION, "contributory_pension", "si")
        Termination = (
            self.env[TERMINATION]
            .with_user(self.officer)
            .with_context(
                default_reason="desahucio_empleador",
                default_art82_ordinal="5",
                default_contributory_pension="no",
                default_reason_user_id=self.manager.id,
            )
        )
        defaults = Termination.default_get(list(Termination._fields))
        for name in (
            "reason",
            "art82_ordinal",
            "contributory_pension",
            "reason_user_id",
            "reason_date",
        ):
            with self.subTest(field=name):
                self.assertNotIn(name, defaults)
        form = Form(Termination)
        self.assertFalse(form.reason)
        self.assertFalse(form.art82_ordinal)
        self.assertFalse(form.contributory_pension)
        self.assertFalse(form.reason_user_id)

    def test_r71_no_default_no_suggestion(self):
        """R71: the field has no default; the list offers every reason, in the
        order of the Labour Code, with the names of table R72; nothing in the
        form's description orders or suggests one."""
        Termination = self.env[TERMINATION].with_context(lang="es_DO")
        field = Termination._fields["reason"]
        self.assertFalse(field.default)
        self.assertFalse(field.required, "a draft waits for the person's choice")
        description = Termination.fields_get(["reason"])["reason"]
        self.assertEqual([key for key, _label in description["selection"]], CODE_ORDER)
        self.assertEqual(dict(description["selection"]), R72_NAMES)
        self.assertNotIn("default", description)
        # The same order whoever asks and however many records use a reason.
        for month, reason in ((1, "despido"), (2, "despido"), (3, "dimision")):
            record = self.termination(self.tomas, D(2026, month, 10))
            self.choose(record, reason)
        description = (
            self.env[TERMINATION]
            .with_user(self.officer)
            .fields_get(["reason"])["reason"]
        )
        self.assertEqual([key for key, _label in description["selection"]], CODE_ORDER)

    def test_e15_other_fields_and_attachments_do_not_set_it(self):
        """E15: attaching a dismissal letter or filling every other field does
        not set a reason."""
        with self.form() as form:
            form.employee_id = self.ana
            form.date_communicated = D(2026, 9, 28)
            form.date_end = D(2026, 9, 30)
            form.date_ministry = D(2026, 9, 29)
            form.document_reference = "Carta de despido de prueba"
            form.resolution_reference = "Sentencia de prueba 001"
        record = form.record
        self.assertFalse(record.reason)
        letter = self.env["ir.attachment"].create(
            {
                "name": "carta_de_despido.pdf",
                "raw": b"%PDF-1.4 carta de prueba",
                "res_model": TERMINATION,
                "res_id": record.id,
            }
        )
        record.with_user(self.officer).message_post(
            body="Carta recibida", attachment_ids=letter.ids
        )
        self.assertFalse(record.reason)
        with self.form(record) as form:
            form.date_ministry = D(2026, 9, 30)
        self.assertFalse(record.reason)
        self.assertFalse(record.reason_user_id)

    def test_e15_who_chose_and_when(self):
        """E15, R71: the record shows the user and moment of the choice; each
        change in draft is logged in the chatter and keeps who made it."""
        record = self.termination(self.ana, D(2026, 9, 30))
        self.choose(record, "despido")
        self.assertEqual(record.reason, "despido")
        self.assertEqual(record.reason_user_id, self.officer)
        self.assertTrue(record.reason_date)
        self.choose(record, "desahucio_empleador", user=self.manager)
        self.assertEqual(record.reason_user_id, self.manager)
        tracked = record.message_ids.tracking_value_ids.filtered(
            lambda t: t.field_id.name == "reason"
        )
        self.assertEqual(len(tracked), 2)
        authors = record.message_ids.filtered(
            lambda m: m.tracking_value_ids & tracked
        ).author_id
        self.assertEqual(authors, self.officer.partner_id | self.manager.partner_id)
        self.assertEqual(
            set(tracked.mapped("new_value_char")),
            {"Despido (art. 88)", "Desahucio ejercido por el empleador"},
        )

    def test_r71_choice_on_creation_is_logged(self):
        """R71: a reason chosen in the form of a new record is kept with who
        chose it and logged in the chatter."""
        with self.form() as form:
            form.employee_id = self.ana
            form.date_communicated = D(2026, 9, 30)
            form.date_end = D(2026, 9, 30)
            form.reason = "fin_contrato"
        self.flush_tracking()
        record = form.record.with_env(self.env)
        self.assertEqual(record.reason, "fin_contrato")
        self.assertEqual(record.reason_user_id, self.officer)
        tracked = record.message_ids.tracking_value_ids.filtered(
            lambda t: t.field_id.name == "reason"
        )
        self.assertEqual(
            tracked.mapped("new_value_char"), ["Fin del contrato por tiempo o por obra"]
        )

    def test_e15_confirm_without_reason(self):
        """E15: confirming (saving a confirmed record) without a reason fails
        with T-E1."""
        record = self.termination(self.ana, D(2026, 9, 30))
        with self.assertRaises(UserError) as error:
            self.spanish(record.with_user(self.officer)).action_confirm()
        self.assertIn(T_E1, str(error.exception))
        self.assertEqual(record.state, "borrador")
        with self.assertRaises(UserError) as error:
            self.spanish(record).write({"state": "confirmada"})
        self.assertIn(T_E1, str(error.exception))
        self.assertEqual(record.state, "borrador")

    def test_e15_reason_locked_after_confirmation(self):
        """E15, R71: after confirmation writing the reason fails, in the form
        and by a direct call, for the officer and the manager."""
        record = self.termination(self.ana, D(2026, 9, 30))
        self.choose(record, "desahucio_empleador")
        record.with_user(self.officer).action_confirm()
        self.assertEqual(record.state, "confirmada")
        for user in (self.officer, self.manager):
            with self.subTest(user=user.login):
                # The form shows the reason read-only...
                with self.assertRaises(AssertionError):
                    self.choose(record, "mutuo_consentimiento", user=user)
                # ... and a save that sends it anyway is refused.
                with self.assertRaises(UserError):
                    record.with_user(user).web_save(
                        {"reason": "mutuo_consentimiento"}, {}
                    )
                with self.assertRaises(UserError):
                    record.with_user(user).write({"reason": "despido"})
                with self.assertRaises(UserError):
                    record.with_user(user).write({"reason": False})
        with self.assertRaises(UserError):
            record.with_user(self.manager).write({"date_end": D(2026, 10, 31)})
        # It does not go back to draft, where the reason could change.
        for user in (self.officer, self.manager):
            with self.subTest(user=user.login):
                with self.assertRaises(UserError):
                    record.with_user(user).write({"state": "borrador"})
        self.assertEqual(record.state, "confirmada")
        self.assertEqual(record.reason, "desahucio_empleador")


@tagged("post_install", "-at_install")
class TestReasonOutsideTheForm(DoTerminationCase):
    """R71: imports, direct calls, automated actions and copies neither set
    nor change the reason."""

    def test_r71_direct_call_sets_nothing(self):
        """R71: a direct create has no reason, even with a default in the
        context or a remembered default; a direct call that sets or changes
        the reason, or who chose it, is refused."""
        self.env["ir.default"].set(TERMINATION, "reason", "despido")
        Termination = (
            self.env[TERMINATION]
            .with_user(self.officer)
            .with_context(default_reason="desahucio_empleador")
        )
        record = Termination.create(
            {
                "employee_id": self.ana.id,
                "date_communicated": D(2026, 9, 30),
                "date_end": D(2026, 9, 30),
            }
        )
        self.assertFalse(record.reason)
        attempts = {
            "create": lambda: Termination.create(
                {
                    "employee_id": self.tomas.id,
                    "date_communicated": D(2026, 9, 30),
                    "date_end": D(2026, 9, 30),
                    "reason": "despido",
                }
            ),
            "create ordinal": lambda: Termination.create(
                {
                    "employee_id": self.tomas.id,
                    "date_communicated": D(2026, 9, 30),
                    "date_end": D(2026, 9, 30),
                    "art82_ordinal": "2",
                }
            ),
            "write": lambda: record.write({"reason": "despido"}),
            "write ordinal": lambda: record.write({"art82_ordinal": "5"}),
            "write pension": lambda: record.write({"contributory_pension": "si"}),
            "write chooser": lambda: record.write({"reason_user_id": self.manager.id}),
            "superuser": lambda: record.sudo().write({"reason": "despido"}),
            "copy": lambda: record.copy({"reason": "despido"}),
        }
        for name, attempt in attempts.items():
            with self.subTest(attempt=name), self.assertRaises(UserError):
                attempt()
        self.assertFalse(record.reason)

    def test_r71_direct_call_changes_nothing(self):
        """R71: a reason chosen in the form is not changed or cleared by a
        direct call; a copy does not carry it."""
        record = self.termination(self.ana, D(2026, 9, 30))
        self.choose(record, "despido")
        for vals in ({"reason": "dimision"}, {"reason": False}):
            with self.subTest(vals=vals), self.assertRaises(UserError):
                record.with_user(self.officer).write(vals)
        self.assertEqual(record.reason, "despido")
        # Writing the value it already has changes nothing and is accepted.
        record.with_user(self.officer).write({"reason": "despido"})
        copy = record.copy({"date_end": D(2026, 10, 31)})
        self.assertFalse(copy.reason)
        self.assertFalse(copy.reason_user_id)

    def test_r71_import(self):
        """R71: an import does not set a reason, and a file that has one is
        refused; an import without one gets no default."""
        self.env["ir.default"].set(TERMINATION, "reason", "despido")
        Termination = (
            self.env[TERMINATION]
            .with_user(self.officer)
            .with_context(default_reason="desahucio_empleador")
        )
        header = ["employee_id/.id", "date_communicated", "date_end", "reason"]
        with mute_logger("odoo.sql_db", "odoo.models"):
            result = Termination.load(
                header,
                [[str(self.ana.id), "2026-09-30", "2026-09-30", "despido"]],
            )
        self.assertFalse(result["ids"])
        self.assertTrue(result["messages"])
        self.assertFalse(Termination.search([("employee_id", "=", self.ana.id)]))
        result = Termination.load(
            header[:3], [[str(self.ana.id), "2026-09-30", "2026-09-30"]]
        )
        self.assertFalse(result["messages"])
        record = Termination.browse(result["ids"])
        self.assertEqual(len(record), 1)
        self.assertFalse(record.reason)
        with mute_logger("odoo.sql_db", "odoo.models"):
            result = Termination.load(
                [".id", "reason"], [[str(record.id), "desahucio_empleador"]]
            )
        self.assertTrue(result["messages"])
        self.assertFalse(record.reason)

    def test_r71_automated_action(self):
        """R71: an automated action (a server action, as a scheduled job or an
        automation rule runs it) cannot set the reason."""
        record = self.termination(self.ana, D(2026, 9, 30))
        action = self.env["ir.actions.server"].create(
            {
                "name": "Poner motivo",
                "model_id": self.env["ir.model"]._get_id(TERMINATION),
                "state": "object_write",
                "update_path": "reason",
                "evaluation_type": "value",
                "value": "despido",
                "selection_value": self.env["ir.model.fields.selection"]
                .search(
                    [
                        ("field_id.model", "=", TERMINATION),
                        ("field_id.name", "=", "reason"),
                        ("value", "=", "despido"),
                    ]
                )
                .id,
            }
        )
        with self.assertRaises(UserError):
            action.with_context(
                active_model=TERMINATION, active_id=record.id, active_ids=record.ids
            ).run()
        self.assertFalse(record.reason)
