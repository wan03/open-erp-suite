# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Issue #315, R3: what a manager writes stays hidden from the employee until
it is shared, by a direct call. The screen is checked by test_tour.py.

Upstream only hid the manager's feedback and the private note in the form
view: any direct call (read, search_read, export, a search on the text) showed
them to the employee, and the employee could share the feedback, or mark the
appraisal done, which shares it.
"""

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

from .common import MANAGER_TEXT, NOTE_TEXT, AppraisalPeopleMixin


@tagged("post_install", "-at_install")
class TestManagerFeedbackConfidential(AppraisalPeopleMixin, TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_people()
        # Exporting is a way to read too, where the company allows it.
        cls.employee_user.group_ids |= cls.env.ref("base.group_allow_export")
        cls.as_manager = cls.appraisal.with_user(cls.manager_user)
        cls.as_employee = cls.appraisal.with_user(cls.employee_user)

    def _write_as_manager(self):
        self.as_manager.write({"manager_feedback": MANAGER_TEXT, "note": NOTE_TEXT})
        self.env.invalidate_all()

    def _employee_reads(self, fname):
        """Every way a client can read a field, as the employee."""
        self.env.invalidate_all()
        record = self.as_employee
        values = [
            record.read([fname])[0][fname],
            record.web_read({fname: {}})[0][fname],
            record.search_read([("id", "=", record.id)], [fname])[0][fname],
            record.export_data([fname])["datas"][0][0],
            record[fname],
        ]
        return [str(v or "") for v in values]

    def _employee_finds_by_text(self, fname, text):
        """True if a search on the hidden text finds the appraisal."""
        Appraisal = self.env["hr.appraisal"].with_user(self.employee_user)
        try:
            return bool(
                Appraisal.search(
                    [("id", "=", self.appraisal.id), (fname, "ilike", text)]
                )
            )
        except (AccessError, ValueError):
            return False

    def test_r3_hidden_while_confirmed(self):
        """R3: after confirmation the manager writes feedback and a private
        note; the employee cannot read either by any direct call, nor find the
        appraisal by searching their text. The manager reads both."""
        self.as_manager.action_confirm()
        self._write_as_manager()
        for fname in ("manager_feedback", "note"):
            for value in self._employee_reads(fname):
                self.assertNotIn("privad", value, fname)
        self.assertFalse(self._employee_finds_by_text("manager_feedback", "privado"))
        self.assertFalse(self._employee_finds_by_text("note", "privada"))
        self.assertIn("Texto privado", str(self.as_manager.manager_feedback))
        self.assertIn("Nota privada", str(self.as_manager.note))
        self.assertIn("Texto privado", str(self.appraisal.manager_feedback))

    def test_r3_hidden_before_confirmation(self):
        """R3, bug fixed: a new appraisal started with the manager's feedback
        already shared, so what a manager wrote before confirming was open to
        the employee. It starts unshared now."""
        self.assertEqual(self.appraisal.state, "1_new")
        self.assertFalse(self.appraisal.manager_feedback_published)
        self._write_as_manager()
        for value in self._employee_reads("manager_feedback"):
            self.assertNotIn("privad", value)

    def test_r3_shared_by_manager(self):
        """R3: once the manager shares the feedback, the employee reads it;
        the private note stays hidden, even when the appraisal is done."""
        self.as_manager.action_confirm()
        self._write_as_manager()
        self.as_manager.action_publish_manager_feedback()
        self.assertTrue(self.appraisal.manager_feedback_published)
        for value in self._employee_reads("manager_feedback"):
            self.assertIn("Texto privado", value)
        self.as_manager.action_done()
        for value in self._employee_reads("note"):
            self.assertNotIn("privada", value)

    def test_r3_done_shares(self):
        """R3: marking the appraisal done shares the manager's feedback."""
        self.as_manager.action_confirm()
        self._write_as_manager()
        self.as_manager.action_done()
        for value in self._employee_reads("manager_feedback"):
            self.assertIn("Texto privado", value)

    def test_r3_employee_cannot_share(self):
        """R3: the employee cannot share the manager's feedback themselves, by
        the button's method, by writing the flag or by marking the appraisal
        done; nor overwrite the manager's text or note."""
        self.as_manager.action_confirm()
        self._write_as_manager()
        with self.assertRaises(AccessError):
            self.as_employee.action_publish_manager_feedback()
        with self.assertRaises(AccessError):
            self.as_employee.write({"manager_feedback_published": True})
        with self.assertRaises(AccessError):
            self.as_employee.action_done()
        with self.assertRaises(AccessError):
            self.as_employee.write({"state": "3_done"})
        with self.assertRaises(AccessError):
            self.as_employee.write({"manager_feedback": "<p>Reescrito</p>"})
        with self.assertRaises(AccessError):
            self.as_employee.write({"note": "<p>Reescrita</p>"})
        self.env.invalidate_all()
        self.assertFalse(self.appraisal.manager_feedback_published)
        self.assertEqual(self.appraisal.state, "2_pending")
        self.assertIn("Texto privado", str(self.appraisal.manager_feedback))

    def test_r3_employee_cannot_add_readers(self):
        """R3, bug fixed: the employee could name a colleague as a manager of
        their appraisal, and the colleague then read what the managers wrote.
        Only the reviewers change the managers now."""
        self._write_as_manager()
        with self.assertRaises(AccessError):
            self.as_employee.write({"manager_ids": [(4, self.colleague.id)]})
        self.env.invalidate_all()
        self.assertEqual(self.appraisal.manager_ids, self.manager)
        with self.assertRaises(AccessError):
            self.appraisal.with_user(self.colleague_user).read(["note"])
        self.as_manager.write({"manager_ids": [(4, self.boss.id)]})
        self.assertEqual(self.appraisal.manager_ids, self.manager | self.boss)

    def test_r3_employee_writes_own_feedback(self):
        """R3: the employee still writes and shares their own feedback."""
        self.as_manager.action_confirm()
        self.as_employee.write({"employee_feedback": "<p>Lo que pienso</p>"})
        self.as_employee.action_publish_employee_feedback()
        self.env.invalidate_all()
        self.assertTrue(self.appraisal.employee_feedback_published)
        self.assertIn(
            "Lo que pienso",
            str(self.appraisal.with_user(self.manager_user).employee_feedback),
        )

    def test_r3_employee_creates_own_appraisal(self):
        """R3: an employee can still start their own appraisal from the form,
        whose defaults carry the template's text for the manager; that text
        stays hidden from them."""
        Appraisal = self.env["hr.appraisal"].with_user(self.colleague_user)
        defaults = Appraisal.default_get(list(Appraisal._fields))
        defaults.update(
            {
                "employee_id": self.colleague.id,
                "date_close": "2027-07-31",
                "appraisal_template_id": self.template.id,
                "manager_feedback": self.template.appraisal_manager_feedback_template,
            }
        )
        defaults = {
            k: v
            for k, v in defaults.items()
            if not Appraisal._fields[k].compute or Appraisal._fields[k].inverse
        }
        own = Appraisal.create(defaults)
        self.assertEqual(own.manager_ids, self.manager)
        self.assertIn(
            "Opinión del gerente",
            str(own.with_user(self.manager_user).manager_feedback),
        )
        self.assertNotIn("Opinión del gerente", str(own.manager_feedback or ""))

    def test_r3_other_manager_reads(self):
        """R3: the managers above the employee and HR officers read the
        manager's feedback and note before they are shared."""
        self.as_manager.action_confirm()
        self._write_as_manager()
        for user in (self.boss_user, self.officer_user):
            record = self.appraisal.with_user(user)
            self.assertIn("Texto privado", str(record.manager_feedback))
            self.assertIn("Nota privada", str(record.note))
