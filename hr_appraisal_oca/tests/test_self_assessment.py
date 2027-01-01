# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Issue #327: an unpublished self-assessment stays private, by direct calls.

Until the employee publishes what they wrote, only they and the appraisal HR
officers read it; a search on it finds nothing for anyone else; publishing
cannot be undone by a manager. Upstream hid the draft in the form view only,
and from the assigned manager only.

The screens are checked by test_tour_self_assessment.py.
"""

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

from .common import AppraisalPeopleMixin

DRAFT_TEXT = "<p>Borrador secreto de la empleada</p>"
DRAFT_WORDS = "Borrador secreto"


@tagged("post_install", "-at_install")
class TestSelfAssessmentPrivate(AppraisalPeopleMixin, TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_people()
        export = cls.env.ref("base.group_allow_export")
        for user in (
            cls.employee_user,
            cls.manager_user,
            cls.boss_user,
            cls.colleague_user,
            cls.officer_user,
        ):
            user.group_ids |= export
        cls.appraisal.with_user(cls.manager_user).action_confirm()
        cls.appraisal.with_user(cls.employee_user).write(
            {"employee_feedback": DRAFT_TEXT}
        )
        # assigned manager, manager above, another employee
        cls.outsiders = (cls.manager_user, cls.boss_user, cls.colleague_user)

    def _reads(self, user, record=None):
        """What `user` gets for the self-assessment by every way a client can
        read a field; a refusal counts as nothing read."""
        self.env.invalidate_all()
        record = (record or self.appraisal).with_user(user)
        fname = "employee_feedback"
        calls = [
            lambda: record.read([fname])[0][fname],
            lambda: record.web_read({fname: {}})[0][fname],
            lambda: record.search_read([("id", "=", record.id)], [fname])[0][fname],
            lambda: record.export_data([fname])["datas"][0][0],
            lambda: record[fname],
        ]
        values = []
        for call in calls:
            try:
                values.append(str(call() or ""))
            except (AccessError, IndexError):
                values.append("")
        return values

    def _finds(self, user, operator="ilike", words=DRAFT_WORDS):
        """True if a search by `user` on the self-assessment finds the
        appraisal; a refused search finds nothing."""
        self.env.invalidate_all()
        Appraisal = self.env["hr.appraisal"].with_user(user)
        domain = [
            ("id", "=", self.appraisal.id),
            ("employee_feedback", operator, words),
        ]
        try:
            return bool(Appraisal.search(domain)) or bool(
                Appraisal.search_count(domain)
            )
        except (AccessError, ValueError):
            return False

    def _stored(self, record=None):
        """The text as stored, read as the system."""
        self.env.invalidate_all()
        record = (record or self.appraisal).with_env(self.env)
        return str(record.employee_feedback or "")

    def test_r327_draft_hidden_by_direct_calls(self):
        """#327: the draft is read by the employee and an appraisal HR officer
        only; the assigned manager, a manager above and another employee get
        nothing by read, web_read, search_read, export or field access."""
        self.assertFalse(self.appraisal.employee_feedback_published)
        for user in (self.employee_user, self.officer_user):
            for value in self._reads(user):
                self.assertIn(DRAFT_WORDS, value, user.login)
        for user in self.outsiders:
            for value in self._reads(user):
                self.assertNotIn(DRAFT_WORDS, value, user.login)

    def test_r327_search_refused(self):
        """#327: a search on the draft's text, or on its absence, finds
        nothing for the assigned manager, a manager above or another
        employee; the employee and an officer find it."""
        for user in (self.employee_user, self.officer_user):
            self.assertTrue(self._finds(user), user.login)
            self.assertFalse(self._finds(user, "not ilike"), user.login)
        for user in self.outsiders:
            self.assertFalse(self._finds(user), user.login)
            self.assertFalse(self._finds(user, "not ilike"), user.login)
            self.assertFalse(self._finds(user, "=", False), user.login)
            self.assertFalse(self._finds(user, "!=", False), user.login)

    def test_r327_published_read_and_final(self):
        """#327: once the employee publishes, the managers read it; no manager
        can withdraw it, by the button, by writing the flag, by closing,
        reopening or confirming again. The employee still can."""
        as_employee = self.appraisal.with_user(self.employee_user)
        as_employee.action_publish_employee_feedback()
        self.assertTrue(self.appraisal.employee_feedback_published)
        for user in (self.manager_user, self.boss_user):
            for value in self._reads(user):
                self.assertIn(DRAFT_WORDS, value, user.login)
            record = self.appraisal.with_user(user)
            with self.assertRaises(AccessError):
                record.action_publish_employee_feedback()
            with self.assertRaises(AccessError):
                record.write({"employee_feedback_published": False})
            self.assertTrue(self.appraisal.employee_feedback_published)
        as_manager = self.appraisal.with_user(self.manager_user)
        as_manager.action_done()
        as_manager.action_back()
        as_manager.action_confirm()
        self.assertTrue(self.appraisal.employee_feedback_published)
        for value in self._reads(self.manager_user):
            self.assertIn(DRAFT_WORDS, value)
        as_employee.action_publish_employee_feedback()
        self.assertFalse(self.appraisal.employee_feedback_published)

    def test_r327_managers_cannot_publish(self):
        """#327: a manager cannot publish the draft without the employee, by
        the button, the confirmation dialog or writing the flag; an appraisal
        HR officer can, through the dialog, and it is logged."""
        for user in (self.manager_user, self.boss_user):
            record = self.appraisal.with_user(user)
            with self.assertRaises(AccessError):
                record.action_publish_employee_feedback()
            with self.assertRaises(AccessError):
                record.write({"employee_feedback_published": True})
            wizard = (
                self.env["hr.appraisal.wizard"]
                .with_user(user)
                .create({"res_model": "hr.appraisal", "res_id": self.appraisal.id})
            )
            with self.assertRaises(AccessError):
                wizard.ok_button()
            self.env.invalidate_all()
            self.assertFalse(self.appraisal.employee_feedback_published)
        action = self.appraisal.with_user(
            self.officer_user
        ).action_publish_employee_feedback()
        self.assertEqual(action["res_model"], "hr.appraisal.wizard")
        self.env["hr.appraisal.wizard"].with_user(self.officer_user).create(
            {"res_model": "hr.appraisal", "res_id": self.appraisal.id}
        ).ok_button()
        self.assertTrue(self.appraisal.employee_feedback_published)
        self.assertIn(
            "decided, as Appraisal Officer",
            " ".join(str(b) for b in self.appraisal.message_ids.mapped("body")),
        )

    def test_r327_manager_cannot_create_published(self):
        """#327: a manager cannot start an appraisal whose self-assessment is
        already published, which would open what the employee then writes."""
        Appraisal = self.env["hr.appraisal"].with_user(self.manager_user)
        with self.assertRaises(AccessError):
            Appraisal.create(
                {
                    "employee_id": self.colleague.id,
                    "date_close": "2027-09-30",
                    "employee_feedback_published": True,
                }
            )

    def test_r327_done_keeps_draft_private(self):
        """#327: a manager marking the appraisal done does not publish the
        employee's draft (upstream did, and so read it)."""
        self.appraisal.with_user(self.manager_user).action_done()
        self.assertEqual(self.appraisal.state, "3_done")
        self.assertFalse(self.appraisal.employee_feedback_published)
        for user in self.outsiders:
            for value in self._reads(user):
                self.assertNotIn(DRAFT_WORDS, value, user.login)

    def test_r327_managers_cannot_overwrite(self):
        """#327: a manager cannot overwrite a draft they cannot read."""
        for user in (self.manager_user, self.boss_user):
            with self.assertRaises(AccessError):
                self.appraisal.with_user(user).write(
                    {"employee_feedback": "<p>Reescrito</p>"}
                )
        self.assertIn(DRAFT_WORDS, self._stored())

    def test_r327_managers_cannot_write_empty(self):
        """#327: nor write in a self-assessment still empty, which the
        employee would then take for their own: whoever starts the appraisal
        sets its starting text, the template's; after that, only those who
        read the draft change it."""
        record = self.colleague_appraisal
        record.employee_feedback = False
        self.assertFalse(self._stored(record))
        for user in (self.manager_user, self.boss_user):
            with self.assertRaises(AccessError):
                record.with_user(user).write({"employee_feedback": "<p>Puesto</p>"})
        self.assertNotIn("Puesto", self._stored(record))
        started = (
            self.env["hr.appraisal"]
            .with_user(self.manager_user)
            .create(
                {
                    "employee_id": self.colleague.id,
                    "date_close": "2027-09-30",
                    "employee_feedback": "<p>Pregunta inicial</p>",
                }
            )
        )
        self.assertIn("Pregunta inicial", self._stored(started))
        self.assertFalse(started.with_user(self.manager_user).employee_feedback)

    def test_r327_new_appraisal_starts_private(self):
        """#327: a new appraisal starts with the self-assessment unpublished
        (upstream started it published until confirmation): what the employee
        writes before confirmation is not the managers' to read either."""
        record = self.colleague_appraisal
        self.assertEqual(record.state, "1_new")
        self.assertFalse(record.employee_feedback_published)
        record.with_user(self.colleague_user).write({"employee_feedback": DRAFT_TEXT})
        for user in (self.manager_user, self.boss_user, self.employee_user):
            for value in self._reads(user, record):
                self.assertNotIn(DRAFT_WORDS, value, user.login)
        for value in self._reads(self.colleague_user, record):
            self.assertIn(DRAFT_WORDS, value)

    def test_r327_template_change_keeps_draft(self):
        """#327: a manager changing the template of a new appraisal on the
        form does not replace the employee's draft with the template's text."""
        record = self.colleague_appraisal
        record.with_user(self.colleague_user).write({"employee_feedback": DRAFT_TEXT})
        other = self.env["hr.appraisal.template"].create(
            {
                "description": "Otra plantilla inventada",
                "appraisal_employee_feedback_template": "<p>Otra pregunta</p>",
                "appraisal_manager_feedback_template": "<p>Otra guía</p>",
            }
        )
        # What the form does: ask the server for the onchange, then save the
        # template with the values it returned. (odoo.tests.Form cannot
        # evaluate this view's modifiers, which use `uid`.)
        as_manager = record.with_user(self.manager_user)
        spec = {
            fname: {}
            for fname in (
                "appraisal_template_id",
                "employee_feedback",
                "manager_feedback",
                "state",
            )
        }
        result = as_manager.onchange(
            {"appraisal_template_id": other.id}, ["appraisal_template_id"], spec
        )
        vals = {
            fname: value
            for fname, value in result.get("value", {}).items()
            if fname in ("employee_feedback", "manager_feedback")
        }
        as_manager.write(dict(vals, appraisal_template_id=other.id))
        self.assertIn(DRAFT_WORDS, self._stored(record))
        self.assertEqual(record.appraisal_template_id, other)
