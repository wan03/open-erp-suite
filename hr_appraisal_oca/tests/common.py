# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Made-up people for the access tests of issue #315.

    Jefa Inventada (boss)
    └── Mario Gerente (manager)
        ├── Elena Empleada (employee)
        └── Carlos Colega (colleague)
    Olga Otra (another manager)
    └── Pedro Ajeno (her report)

Rita Recursos is an appraisal HR officer. Nadia Normal is an employee whose user
has no appraisal group at all, only "internal user".
"""

from odoo.tests import new_test_user

APPRAISAL_USER = "base.group_user,hr_appraisal_oca.group_appraisal_user"
APPRAISAL_OFFICER = "base.group_user,hr_appraisal_oca.group_appraisal_hr_officer"

MANAGER_TEXT = "<p>Texto privado del gerente</p>"
NOTE_TEXT = "<p>Nota privada de los gerentes</p>"


class AppraisalPeopleMixin:
    @classmethod
    def _setup_people(cls):
        env = cls.env
        company = env.company
        Employee = env["hr.employee"]

        def person(login, name, groups, parent=False):
            user = new_test_user(
                env,
                login=login,
                name=name,
                email=f"{login}@example.com",
                groups=groups,
                company_id=company.id,
                company_ids=[(6, 0, company.ids)],
            )
            employee = Employee.create(
                {
                    "name": name,
                    "user_id": user.id,
                    "work_email": f"{login}@example.com",
                    "parent_id": parent and parent.id,
                    "company_id": company.id,
                }
            )
            return user, employee

        cls.boss_user, cls.boss = person("jefa_inv", "Jefa Inventada", APPRAISAL_USER)
        cls.manager_user, cls.manager = person(
            "gerente_inv", "Mario Gerente", APPRAISAL_USER, cls.boss
        )
        cls.employee_user, cls.employee = person(
            "empleada_inv", "Elena Empleada", APPRAISAL_USER, cls.manager
        )
        cls.colleague_user, cls.colleague = person(
            "colega_inv", "Carlos Colega", APPRAISAL_USER, cls.manager
        )
        cls.other_user, cls.other_manager = person(
            "otra_inv", "Olga Otra", APPRAISAL_USER
        )
        cls.stranger_user, cls.stranger = person(
            "ajeno_inv", "Pedro Ajeno", APPRAISAL_USER, cls.other_manager
        )
        cls.plain_user, cls.plain = person(
            "normal_inv", "Nadia Normal", "base.group_user", cls.other_manager
        )
        cls.officer_user, cls.officer = person(
            "recursos_inv", "Rita Recursos", APPRAISAL_OFFICER
        )
        cls.template = env["hr.appraisal.template"].create(
            {
                "description": "Evaluación anual inventada",
                "appraisal_employee_feedback_template": "<p>Mi autoevaluación</p>",
                "appraisal_manager_feedback_template": "<p>Opinión del gerente</p>",
            }
        )
        Appraisal = env["hr.appraisal"]

        def appraisal(employee, managers):
            return Appraisal.create(
                {
                    "employee_id": employee.id,
                    "manager_ids": [(6, 0, managers.ids)],
                    "date_close": "2027-06-30",
                    "appraisal_template_id": cls.template.id,
                }
            )

        cls.appraisal = appraisal(cls.employee, cls.manager)
        cls.colleague_appraisal = appraisal(cls.colleague, cls.manager)
        cls.manager_appraisal = appraisal(cls.manager, cls.boss)
        cls.stranger_appraisal = appraisal(cls.stranger, cls.other_manager)
        cls.plain_appraisal = appraisal(cls.plain, cls.other_manager)
        cls.all_appraisals = (
            cls.appraisal
            | cls.colleague_appraisal
            | cls.manager_appraisal
            | cls.stranger_appraisal
            | cls.plain_appraisal
        )
