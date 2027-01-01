# Copyright 2025 Fundacion Esment - Estefanía Bauzá
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import datetime

from odoo import api, fields, models, tools
from odoo.exceptions import AccessError


def _same_html(value, other):
    """True if two HTML values hold the same sanitized content."""
    if tools.is_html_empty(value) and tools.is_html_empty(other):
        return True
    return tools.html_sanitize(str(value or "")) == tools.html_sanitize(
        str(other or "")
    )


class HrAppraisal(models.Model):
    _name = "hr.appraisal"
    # hr.mixin: since 19.0, linking employees needs read access to hr.employee,
    # which employees and managers without an HR group do not have.
    _inherit = ["mail.thread", "mail.activity.mixin", "hr.mixin"]
    _rec_name = "employee_id"
    _description = "Employee Appraisal"
    _order = "state desc, date_close, id desc"

    employee_id = fields.Many2one(
        "hr.employee",
        required=True,
        default=lambda self: self._default_employee_id(),
        readonly=True,
        domain="[('id', 'in', employee_domain_ids)]",
    )
    employee_domain_ids = fields.Many2many(
        "hr.employee",
        compute="_compute_employee_domain_ids",
        # 19.0: assigning employees needs read access to hr.employee
        compute_sudo=True,
    )
    manager_ids = fields.Many2many(
        "hr.employee",
        "hr_appraisal_managers_rel",
        "hr_appraisal_id",
        compute="_compute_manager_ids",
        inverse="_inverse_manager_ids",
        domain="[('id', '!=', employee_id)]",
        check_company=True,
        required=True,
        store=True,
    )
    date_close = fields.Date(
        string="Appraisal Date",
        required=True,
        help="Closing date of the current appraisal",
    )
    job_id = fields.Many2one(
        "hr.job", string="Job Position", related="employee_id.job_id"
    )
    department_id = fields.Many2one(
        "hr.department", string="Department", related="employee_id.department_id"
    )
    company_id = fields.Many2one(
        "res.company",
        related="employee_id.company_id",
        store=True,
    )
    appraisal_template_id = fields.Many2one(
        "hr.appraisal.template",
        check_company=True,
    )
    state = fields.Selection(
        [("1_new", "To Confirm"), ("2_pending", "Confirmed"), ("3_done", "Done")],
        string="Status",
        default="1_new",
        index=True,
        required=True,
        tracking=True,
    )
    employee_feedback = fields.Html(readonly=False, copy=False)
    # What the managers write is kept in fields only the system reads directly;
    # the fields of the screen show it to the employee once it is shared (the
    # feedback) or never (the note). Upstream hid them in the form view only.
    manager_feedback = fields.Html(
        compute="_compute_manager_feedback",
        inverse="_inverse_manager_feedback",
        copy=False,
    )
    manager_feedback_stored = fields.Html(
        string="Stored Manager Feedback", copy=False, groups="base.group_system"
    )
    employee_feedback_published = fields.Boolean(default=True, tracking=True)
    # Upstream started shared: what a manager wrote before confirming was open
    # to the employee.
    manager_feedback_published = fields.Boolean(default=False, tracking=True)
    can_see_employee_publish = fields.Boolean(
        default=False,
        compute="_compute_can_see_employee_manager_publish",
    )
    can_see_manager_publish = fields.Boolean(
        default=False,
        compute="_compute_can_see_employee_manager_publish",
    )
    employee_appraisal_count = fields.Integer(
        string="Appraisal Count", related="employee_id.appraisal_count"
    )
    color = fields.Integer(string="Color Index")
    created_by = fields.Many2one("res.users", default=lambda self: self.env.uid)
    employee_user_id = fields.Many2one(
        "res.users",
        related="employee_id.user_id",
        string="Employee User",
    )
    manager_user_ids = fields.Many2many(
        "res.users",
        string="Manager Users",
        compute="_compute_manager_user",
    )
    is_manager = fields.Boolean(compute="_compute_is_manager")
    activity_ids = fields.One2many("mail.activity", "res_id", "Activities")
    note = fields.Html(
        string="Private Note",
        help="The content of this note is not visible by the Employee.",
        compute="_compute_note",
        inverse="_inverse_note",
    )
    note_stored = fields.Html(
        string="Stored Private Note", copy=False, groups="base.group_system"
    )
    tag_ids = fields.Many2many("hr.appraisal.tag", string="Tags")
    active = fields.Boolean(default=True)

    visibility = fields.Selection(
        selection=[
            ("all", "Visible to all"),
            ("manager", "Visible to managers"),
        ],
        default="all",
        required=True,
        help=(
            "If set to 'Visible to managers', the appraisal is only visible "
            "to managers and HR officers."
        ),
    )

    def _is_visible_to_employee(self):
        self.ensure_one()
        return self.visibility == "all"

    def _is_reviewer(self, user=None):
        """True if `user` (the current user by default) reviews this appraisal:
        an appraisal HR officer, a manager above the employee or a manager
        named on it; never the appraised employee themselves."""
        self.ensure_one()
        user = user or self.env.user
        record = self.sudo()
        if record.employee_id.user_id == user:
            return False
        if user.has_group("hr_appraisal_oca.group_appraisal_hr_officer"):
            return True
        return (
            user in record.employee_id.allowed_user_ids
            or user in record.manager_ids.user_id
        )

    def _check_reviewer(self):
        """Refuse the current user unless they review every appraisal."""
        if self.env.su:
            return
        for record in self:
            if not record._is_reviewer():
                raise AccessError(
                    self.env._(
                        "Only the managers of the appraisal of %(employee)s can "
                        "do this.",
                        employee=record.sudo().employee_id.name,
                    )
                )

    @api.depends_context("uid")
    @api.depends("manager_feedback_stored", "manager_feedback_published")
    def _compute_manager_feedback(self):
        for record in self:
            stored = record.sudo().manager_feedback_stored
            if (
                self.env.su
                or record.manager_feedback_published
                or not record.employee_id
                or record._is_reviewer()
            ):
                record.manager_feedback = stored
            else:
                record.manager_feedback = False

    def _inverse_manager_feedback(self):
        for record in self:
            value = record.manager_feedback
            stored = record.sudo().manager_feedback_stored
            if not (self.env.su or record._is_reviewer()):
                template = record.sudo().appraisal_template_id
                template_text = template.appraisal_manager_feedback_template
                # The form sends the template's text when the employee starts
                # their own appraisal; anything else is the managers' to write.
                if not (
                    _same_html(value, stored)
                    or (record.state == "1_new" and _same_html(value, template_text))
                ):
                    record._check_reviewer()
                if _same_html(value, stored):
                    continue
            record.sudo().manager_feedback_stored = value
        # Read it again through the compute: what was just written may not be
        # the writer's to see (an employee starting their own appraisal).
        self.invalidate_recordset(["manager_feedback"])

    @api.depends_context("uid")
    @api.depends("note_stored")
    def _compute_note(self):
        for record in self:
            if self.env.su or not record.employee_id or record._is_reviewer():
                record.note = record.sudo().note_stored
            else:
                record.note = False

    def _inverse_note(self):
        for record in self:
            stored = record.sudo().note_stored
            if _same_html(record.note, stored):
                continue
            record._check_reviewer()
            record.sudo().note_stored = record.note
        self.invalidate_recordset(["note"])

    @api.model
    def default_get(self, fields_list):
        """Set default template and initialize feedback fields.

        - If user already provided values, preserve them.
        - If no template is provided, use the default from config.
        - If no feedback is provided, populate from the selected template.
        """
        res = super().default_get(fields_list)
        if not res.get("appraisal_template_id"):
            default_template_id = int(
                self.env["ir.config_parameter"]
                .sudo()
                .get_param("hr_appraisal_oca.default_appraisal_template_id", 0)
            )
            if default_template_id:
                res["appraisal_template_id"] = default_template_id
        tmpl_id = res.get("appraisal_template_id")
        if tmpl_id:
            data = (
                self.env["hr.appraisal.template"]
                .browse(tmpl_id)
                .read(
                    [
                        "appraisal_employee_feedback_template",
                        "appraisal_manager_feedback_template",
                    ]
                )
            )
            vals = data[0] if data else {}
            if not res.get("employee_feedback"):
                res["employee_feedback"] = (
                    vals.get("appraisal_employee_feedback_template") or ""
                )
            if not res.get("manager_feedback"):
                res["manager_feedback"] = (
                    vals.get("appraisal_manager_feedback_template") or ""
                )
        return res

    @api.model
    def _default_employee_id(self):
        """
        Return the default employee for the appraisal.

        - None if the user is an HR Officer or has subordinates.
        - Otherwise, the current user's employee.

        :return: Employee ID or False.
        :rtype: int | bool
        """
        employee, subordinates = self._get_current_employee_and_subordinates()
        if not employee or self.env.user.has_group(
            "hr_appraisal_oca.group_appraisal_hr_officer"
        ):
            return False
        if subordinates.filtered(lambda e: e.id != employee.id):
            return False
        return employee.id

    def _get_current_employee_and_subordinates(self):
        """
        Get the current user's employee and their subordinates
        (direct or indirect).

        :return: Tuple (employee, subordinates recordset).
                Employee is None if not found or user is HR Officer.
        :rtype: tuple(hr.employee | None, recordset(hr.employee))
        """
        user = self.env.user
        Employee = self.env["hr.employee"]
        if user.has_group("hr_appraisal_oca.group_appraisal_hr_officer"):
            return None, Employee
        employee = user.employee_ids[:1]
        if not employee:
            return None, Employee
        subordinates = Employee.search([("id", "child_of", employee.id)])
        return employee, subordinates

    @api.depends_context("uid")
    @api.depends("state")
    def _compute_employee_domain_ids(self):
        Employee = self.env["hr.employee"]
        user = self.env.user
        if user.has_group("hr_appraisal_oca.group_appraisal_hr_officer"):
            allowed = Employee.search([("company_id", "in", self.env.companies.ids)])
        else:
            employee, subordinates = self._get_current_employee_and_subordinates()
            if employee:
                ids = subordinates.ids if subordinates else []
                if employee.id not in ids:
                    ids.append(employee.id)
                allowed = Employee.browse(ids)
            else:
                allowed = Employee.browse()
        for rec in self:
            rec.employee_domain_ids = allowed

    @api.depends("employee_id", "manager_ids")
    def _compute_manager_user(self):
        for record in self:
            record.manager_user_ids = record.manager_ids.user_id

    @api.depends("employee_id")
    def _compute_manager_ids(self):
        for record in self:
            if record.employee_id.parent_id:
                record.manager_ids = record.employee_id.parent_id
            else:
                record.manager_ids = False

    def _inverse_manager_ids(self):
        pass

    @api.ondelete(at_uninstall=False)
    def _unlink_only_by_reviewers(self):
        """An employee cannot delete their appraisal, and with it what the
        managers wrote (upstream let them)."""
        self._check_reviewer()

    def write(self, vals):
        if not self.env.su and (
            "manager_ids" in vals
            or vals.get("manager_feedback_published")
            or "state" in vals
            and (
                vals["state"] == "3_done"
                or any(record.state == "3_done" for record in self)
            )
        ):
            self._check_reviewer()
        close_appraisal = vals.get("state") == "3_done"
        appraisal_activity_ref = None
        if close_appraisal:
            vals["date_close"] = datetime.date.today()
            appraisal_activity_ref = self.env.ref(
                "hr_appraisal_oca.mail_act_hr_appraisal_cfr"
            )
        if close_appraisal and appraisal_activity_ref:
            # Check and mark activities as "done"
            for appraisal in self:
                activities = appraisal.activity_ids.filtered(
                    lambda act: act.activity_type_id == appraisal_activity_ref
                )
                if activities:
                    activities.action_feedback()
        return super().write(vals)

    @api.onchange("appraisal_template_id")
    def _onchange_appraisal_template_id(self):
        for rec in self:
            if rec.state != "1_new":
                continue
            tmpl = rec.appraisal_template_id
            if not tmpl:
                continue
            rec.employee_feedback = tmpl.appraisal_employee_feedback_template or ""
            rec.manager_feedback = tmpl.appraisal_manager_feedback_template or ""

    @api.depends_context("uid")
    @api.depends("state", "employee_id", "manager_ids")
    def _compute_is_manager(self):
        """Compute if the current user is a manager for this record.

        Upstream counted anyone with a subordinate as a manager of every
        appraisal; only the reviewers of this one are.
        """
        for record in self:
            record.is_manager = bool(record.employee_id) and record._is_reviewer()

    def _visibility_role(self, rec, user_emp, uid):
        if user_emp and rec.employee_id == user_emp:
            return "user_employee"
        user_is_assigned_manager = uid in rec.manager_ids.mapped("user_id").ids
        if rec.is_manager and user_is_assigned_manager:
            return "user_manager"
        if rec.is_manager:
            return "record_manager"
        return "other"

    @api.depends_context("uid")
    @api.depends("state", "employee_id", "manager_ids")
    def _compute_can_see_employee_manager_publish(self):
        MAPPING = {
            ("1_new", "user_employee"): (True, False),
            ("1_new", "user_manager"): (True, True),
            ("2_pending", "user_employee"): (True, False),
            ("2_pending", "user_manager"): (False, True),
            ("2_pending", "record_manager"): (True, True),
            ("3_done", "user_employee"): (True, False),
            ("3_done", "user_manager"): (False, True),
            ("3_done", "record_manager"): (False, True),
        }
        user_employee = self.env.user.employee_ids[:1]
        user_id = self.env.user.id
        for rec in self:
            role = self._visibility_role(rec, user_employee, user_id)
            rec.can_see_employee_publish, rec.can_see_manager_publish = MAPPING.get(
                (rec.state, role), (False, False)
            )

    @api.onchange("employee_id", "manager_ids", "state")
    def _onchange_visibility_flags(self):
        # FIXME: review how to execute the method without using this onchange
        # in the context of user = employee without subordinates.
        self._compute_can_see_employee_manager_publish()

    def action_confirm(self):
        """
        Confirm the appraisal by setting its state to 'pending'
        and resetting feedback flags.

        - Sends confirmation emails to the employee and managers.
        - Creates CFR activities for the employee and managers
            if they have associated users.
        - If the appraisal is only visible to managers, the employee
            is not notified and no employee activity is created.
        """
        template = "hr_appraisal_oca.mail_template_appraisal_confirmation"
        for record in self:
            record.write(
                {
                    "state": "2_pending",
                    "employee_feedback_published": False,
                    "manager_feedback_published": False,
                }
            )
            if record._is_visible_to_employee():
                if record.employee_id.work_email:
                    record._send_email(
                        record.employee_id.user_id,
                        template,
                        record.employee_id.work_email,
                    )
                if record.employee_user_id:
                    record._create_activity_cfr(record.employee_user_id.id)
            for manager in record.manager_ids:
                if manager.work_email:
                    record._send_email(manager.user_id, template, manager.work_email)
                if manager.user_id:
                    record._create_activity_cfr(manager.user_id.id)

    def action_done(self):
        """
        Mark the appraisal as done, publish feedback flags, send completion emails,
        and log the status change.

        - Sends completion email to employee only if visible.
        - Managers are always notified.
        """
        self._check_reviewer()
        template = "hr_appraisal_oca.mail_template_appraisal_completed"
        for record in self:
            record.write(
                {
                    "state": "3_done",
                    "employee_feedback_published": True,
                    "manager_feedback_published": True,
                }
            )
            if record._is_visible_to_employee() and record.employee_id.work_email:
                record._send_email(
                    record.employee_id.user_id, template, record.employee_id.work_email
                )
            for manager in record.manager_ids:
                if manager.work_email:
                    record._send_email(manager.user_id, template, manager.work_email)

    def action_back(self):
        self._check_reviewer()
        self.state = "1_new"

    def _send_email(self, recipient_users, template, email):
        if not email or not recipient_users:
            return
        ctx = {"recipient_users": recipient_users}
        self.env["send.email.with.template"].send_email_with_template(
            template,
            self.id,
            email,
            ctx,
        )

    def _create_activity_cfr(self, user_id):
        activity_type = (
            self.env.ref(
                "hr_appraisal_oca.mail_act_hr_appraisal_cfr",
                raise_if_not_found=False,
            )
            or self.env["mail.activity.type"]
        )
        if activity_type:
            self.activity_schedule(
                "hr_appraisal_oca.mail_act_hr_appraisal_cfr",
                date_deadline=self.date_close,
                summary=self.env._("Appraisal Form to Fill"),
                note=self.env._(
                    "Fill appraisal for %(employee)s ", employee=self.employee_id.name
                ),
                user_id=user_id,
            )

    def action_open_employee_appraisals(self):
        return {
            "name": self.env._("Previous Appraisals"),
            "type": "ir.actions.act_window",
            "view_mode": "list,form",
            "res_model": "hr.appraisal",
            "domain": [("employee_id", "=", self.employee_id.id)],
            "context": dict(
                self.env.context,
                group_by=["date_close:month"],
                search_default_group_by=False,
            ),
        }

    def action_publish_employee_feedback(self):
        if (
            not self.employee_feedback_published
            and self.employee_id.user_id.id != self.env.user.id
        ):
            view_id = self.env.ref("hr_appraisal_oca.hr_appraisal_wizard_form_view").id
            view_item = [(view_id, "form")]
            return {
                "name": self.env._("Confirmation"),
                "view_mode": "form",
                "view_id": view_id,
                "res_model": "hr.appraisal.wizard",
                "views": view_item,
                "type": "ir.actions.act_window",
                "target": "new",
                "context": {
                    "default_res_model": "hr.appraisal",
                    "default_res_id": self.id,
                },
            }
        else:
            self.employee_feedback_published = not self.employee_feedback_published

    def action_publish_manager_feedback(self):
        self._check_reviewer()
        self.manager_feedback_published = not self.manager_feedback_published

    def action_send_appraisal_request(self):
        if self.employee_id:
            return {
                "type": "ir.actions.act_window",
                "view_mode": "form",
                "res_model": "hr.appraisal.request.wizard",
                "target": "new",
                "name": self.env._("Appraisal Request"),
                "context": {"default_appraisal_id": self.id},
            }
