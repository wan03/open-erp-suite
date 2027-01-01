# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Issue #315: who sees which appraisal, by a direct call.

R1: an employee sees only their own appraisals.
R2: a manager sees only the appraisals of their own people (direct and
    indirect reports, and those where they are named as a manager).
The screens are checked by the tours in test_tour.py.
"""

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

from .common import AppraisalPeopleMixin


@tagged("post_install", "-at_install")
class TestAppraisalAccess(AppraisalPeopleMixin, TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_people()

    def _visible(self, user):
        return (
            self.env["hr.appraisal"]
            .with_user(user)
            .search([("id", "in", self.all_appraisals.ids)])
        )

    def test_r1_employee_sees_own_only(self):
        """R1: an employee with the appraisal User group finds and reads only
        their own appraisal; reading a colleague's is refused."""
        self.assertEqual(self._visible(self.employee_user), self.appraisal)
        Appraisal = self.env["hr.appraisal"].with_user(self.employee_user)
        self.assertEqual(
            Appraisal.search_count([("id", "in", self.all_appraisals.ids)]), 1
        )
        with self.assertRaises(AccessError):
            Appraisal.browse(self.colleague_appraisal.id).read(["employee_id"])
        with self.assertRaises(AccessError):
            Appraisal.browse(self.manager_appraisal.id).read(["employee_id"])

    def test_r1_plain_employee_sees_own_only(self):
        """R1, bug fixed: an internal user with no appraisal group was under no
        record rule at all, so a direct call listed and read every appraisal
        of the company. Now they see their own only."""
        self.assertEqual(self._visible(self.plain_user), self.plain_appraisal)
        Appraisal = self.env["hr.appraisal"].with_user(self.plain_user)
        with self.assertRaises(AccessError):
            Appraisal.browse(self.appraisal.id).read(["employee_id"])
        groups = Appraisal.formatted_read_group(
            [("id", "in", self.all_appraisals.ids)], ["employee_id"], ["__count"]
        )
        self.assertEqual([g["employee_id"][0] for g in groups], [self.plain.id])

    def test_r2_manager_sees_own_people(self):
        """R2: a manager sees the appraisals of the two people who report to
        them and their own, not those of another manager's people."""
        self.assertEqual(
            self._visible(self.manager_user),
            self.appraisal | self.colleague_appraisal | self.manager_appraisal,
        )
        with self.assertRaises(AccessError):
            self.stranger_appraisal.with_user(self.manager_user).read(["employee_id"])

    def test_r2_indirect_manager(self):
        """R2: the manager's own manager sees the whole branch below her."""
        self.assertEqual(
            self._visible(self.boss_user),
            self.appraisal | self.colleague_appraisal | self.manager_appraisal,
        )

    def test_r2_other_manager(self):
        """R2: another manager sees only the appraisals of her own people."""
        self.assertEqual(
            self._visible(self.other_user),
            self.stranger_appraisal | self.plain_appraisal,
        )

    def test_r2_named_manager_outside_hierarchy(self):
        """R2: a person named as a manager of an appraisal sees it, even when
        the employee does not report to them; the others stay hidden."""
        self.stranger_appraisal.manager_ids = [(4, self.manager.id)]
        self.assertIn(self.stranger_appraisal, self._visible(self.manager_user))
        self.assertNotIn(self.plain_appraisal, self._visible(self.manager_user))

    def test_r2_managers_only_visibility(self):
        """R2: an appraisal marked for managers only is hidden from the
        employee, by a direct call too."""
        self.appraisal.visibility = "manager"
        self.assertFalse(self._visible(self.employee_user))
        self.assertIn(self.appraisal, self._visible(self.manager_user))

    def test_officer_sees_all(self):
        """An appraisal HR officer sees every appraisal."""
        self.assertEqual(self._visible(self.officer_user), self.all_appraisals)

    def test_employee_cannot_delete(self):
        """Bug fixed: an employee could delete their own appraisal, and with it
        what the manager wrote. Only a manager of it or an officer can."""
        with self.assertRaises(AccessError):
            self.appraisal.with_user(self.employee_user).unlink()
        with self.assertRaises(AccessError):
            self.plain_appraisal.with_user(self.plain_user).unlink()
        self.colleague_appraisal.with_user(self.manager_user).unlink()
        self.assertFalse(self.colleague_appraisal.exists())

    def test_employee_cannot_change_templates(self):
        """Bug fixed: every internal user could edit or delete the appraisal
        templates and tags; now only HR officers change templates."""
        template = self.template.with_user(self.employee_user)
        self.assertTrue(template.description)
        with self.assertRaises(AccessError):
            template.write({"description": "Cambiada"})
        with self.assertRaises(AccessError):
            template.unlink()
        self.template.with_user(self.officer_user).write(
            {"description": "Cambiada por RR. HH."}
        )
        tag = self.env["hr.appraisal.tag"].create({"name": "Etiqueta inventada"})
        with self.assertRaises(AccessError):
            tag.with_user(self.plain_user).unlink()

    def test_manager_users_per_appraisal(self):
        """Bug fixed: the managers' users were computed as one union for all
        the appraisals read together, so each showed the others' managers."""
        both = (self.appraisal | self.stranger_appraisal).with_user(self.officer_user)
        self.assertEqual(
            {a.id: a.manager_user_ids for a in both},
            {
                self.appraisal.id: self.manager_user,
                self.stranger_appraisal.id: self.other_user,
            },
        )
