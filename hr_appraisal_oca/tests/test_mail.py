# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Issue #315: the appraisal's emails and activities.

Issue #242: Odoo renders each mail template on the first record of its model
when the module is installed or updated, so each template must render on an
appraisal whose optional fields are all empty.
"""

from odoo.tests import TransactionCase, tagged

from .common import AppraisalPeopleMixin

TEMPLATES = (
    "hr_appraisal_oca.mail_template_appraisal_request",
    "hr_appraisal_oca.mail_template_appraisal_request_from_employee",
    "hr_appraisal_oca.mail_template_appraisal_confirmation",
    "hr_appraisal_oca.mail_template_appraisal_completed",
)


@tagged("post_install", "-at_install")
class TestAppraisalMail(AppraisalPeopleMixin, TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_people()
        cls.templates = cls.env["mail.template"].browse(
            [cls.env.ref(xmlid).id for xmlid in TEMPLATES]
        )
        # No user, no email, no manager, no job, no department, no template,
        # no date on anything optional: the barest appraisal there can be.
        cls.bare_employee = cls.env["hr.employee"].create({"name": "Sin Datos"})
        cls.bare = cls.env["hr.appraisal"].create(
            {
                "employee_id": cls.bare_employee.id,
                "manager_ids": [(5, 0, 0)],
                "date_close": "2027-12-31",
            }
        )

    def test_templates_render_on_bare_appraisal(self):
        """Issue #242: every dynamic field of every template renders on an
        appraisal with its optional fields empty, without printing False."""
        self.assertFalse(self.bare.manager_ids)
        self.assertFalse(self.bare.employee_user_id)
        for template in self.templates:
            for fname in sorted(template._get_dynamic_field_names()):
                rendered = template._render_field(
                    fname, self.bare.ids, compute_lang=True
                )[self.bare.id]
                self.assertNotIn("False", str(rendered), (template.name, fname))

    def test_install_check(self):
        """Issue #242: the check Odoo runs when loading the templates passes,
        with the bare appraisal first in the model's order."""
        self.templates._check_can_be_rendered()
        for template in self.templates:
            template.write({"body_html": template.body_html})

    def test_confirm_sends_and_schedules(self):
        """Confirming emails the employee and the manager and gives each of
        them an activity to fill the appraisal."""
        Mail = self.env["mail.mail"].sudo()
        last = Mail.search([], order="id desc", limit=1).id or 0
        self.appraisal.with_user(self.manager_user).action_confirm()
        self.assertEqual(
            self.appraisal.activity_ids.user_id, self.employee_user | self.manager_user
        )
        mails = Mail.search([("id", ">", last)])
        self.assertEqual(
            set(mails.mapped("email_to")),
            {"empleada_inv@example.com", "gerente_inv@example.com"},
        )

    def test_activities_of_other_records(self):
        """Bug fixed: the appraisal redefined its activities without the
        model, so it listed the activities of any other record that happened
        to have the same id."""
        Partner = self.env["res.partner"]
        appraisal = self.appraisal
        for _i in range(100):
            if Partner.browse(appraisal.id).exists():
                break
            appraisal = appraisal.copy({"date_close": "2027-06-30"})
        partner = Partner.browse(appraisal.id)
        self.assertTrue(partner.exists())
        activity = partner.activity_schedule(
            "mail.mail_activity_data_todo", user_id=self.manager_user.id
        )
        self.assertEqual(activity.res_id, appraisal.id)
        self.assertNotIn(activity, appraisal.activity_ids)
        appraisal.with_user(self.manager_user).action_confirm()
        appraisal.with_user(self.manager_user).action_done()
        self.assertTrue(activity.exists())
        self.assertTrue(activity.active)
