# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Two-person rule: changes of protected settings wait for a second person
(spec R13, R62)."""

from datetime import timedelta

from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError

from .secret_box import seal, unseal

ADMIN_GROUP = "account_crypto_conversion.group_crypto_admin"
MASK = "••••"
EXPIRY_DAYS = 7


class AccountCryptoChangeRequest(models.Model):
    _name = "account.crypto.change.request"
    _description = "Change request"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "requested_at desc, id desc"
    _check_company_auto = True

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    res_model = fields.Char(string="Model", required=True, readonly=True)
    res_id = fields.Many2oneReference(
        string="Record", model_field="res_model", required=True, readonly=True
    )
    record_name = fields.Char(string="Record name", readonly=True)
    operation = fields.Selection(
        [
            ("write", "Change of settings"),
            ("confirm_policy", "Confirmation of a policy version"),
        ],
        required=True,
        default="write",
        readonly=True,
    )
    changes = fields.Json(
        string="New values",
        readonly=True,
        help="New values; secrets appear as dots and are kept apart.",
    )
    old_values = fields.Json(string="Values before", readonly=True)
    changes_display = fields.Text(
        string="Changes", compute="_compute_changes_display", readonly=True
    )
    secret_payload = fields.Char(
        readonly=True,
        copy=False,
        exportable=False,
        groups="base.group_system",
        help="Secrets of the change, encrypted with the database secret until the "
        "request is applied; erased afterwards.",
    )
    requester_id = fields.Many2one(
        "res.users",
        string="Requested by",
        required=True,
        readonly=True,
        default=lambda self: self.env.user,
    )
    requested_at = fields.Datetime(
        required=True, readonly=True, default=fields.Datetime.now
    )
    expires_at = fields.Datetime(compute="_compute_expires_at")
    approver_id = fields.Many2one("res.users", string="Decided by", readonly=True)
    decided_at = fields.Datetime(readonly=True)
    state = fields.Selection(
        [
            ("pending", "Pending"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
            ("expired", "Expired"),
            ("cancelled", "Cancelled"),
        ],
        required=True,
        default="pending",
        readonly=True,
        tracking=True,
    )

    # ------------------------------------------------------------------
    @api.depends("res_model", "res_id", "record_name")
    def _compute_display_name(self):
        for request in self:
            request.display_name = self.env._(
                "Change request %(id)s: %(name)s",
                id=request.id or "",
                name=request.record_name or "",
            )

    @api.depends("requested_at")
    def _compute_expires_at(self):
        for request in self:
            request.expires_at = (
                request.requested_at + timedelta(days=EXPIRY_DAYS)
                if request.requested_at
                else False
            )

    @api.depends("changes", "old_values", "operation", "res_model")
    def _compute_changes_display(self):
        for request in self:
            if request.operation == "confirm_policy":
                request.changes_display = self.env._("Confirm the policy version.")
                continue
            if not request.res_model or request.res_model not in self.env:
                request.changes_display = False
                continue
            record = self.env[request.res_model].browse(request.res_id)
            lines = []
            old = request.old_values or {}
            for name, new in (request.changes or {}).items():
                if name not in record._fields:
                    continue
                label = record._fields[name].get_description(self.env)["string"]
                shown = self._crypto_display(record, name, new)
                lines.append(f"{label}: {old.get(name, '')} → {shown}")
            request.changes_display = "\n".join(lines)

    # ------------------------------------------------------------------
    # the guard every protected model calls from write()
    @api.model
    def _crypto_is_admin(self, user=None):
        user = user or self.env.user
        return user._is_superuser() or user.has_group(ADMIN_GROUP)

    @api.model
    def _crypto_guard(self, record, vals):
        """Split ``vals`` for one record: protected changes become a change
        request when they must wait (R62) and are left out of the values
        returned, which the caller writes at once."""
        if self.env.context.get("crypto_change_apply") or not record or not vals:
            return vals
        record.ensure_one()
        diff = self._crypto_diff(record, vals, record._crypto_protected_fields())
        diff = record._crypto_filter_protected(diff)
        if not diff:
            return vals
        company = record._crypto_change_company()
        if company.crypto_two_person or not self._crypto_is_admin():
            self._crypto_request(record, diff)
            rest = {key: value for key, value in vals.items() if key not in diff}
            for name in diff:
                field = record._fields[name]
                if field.type in ("one2many", "many2many") and isinstance(
                    vals[name], list | tuple
                ):
                    updates = [
                        command
                        for command in vals[name]
                        if isinstance(command, list | tuple) and command[0] == 1
                    ]
                    if updates:
                        rest[name] = updates
            return rest
        self._crypto_log_change(record, diff)
        return vals

    @api.model
    def _crypto_x2many_ids(self, current, commands):
        ids = list(current)
        for command in commands or []:
            if not isinstance(command, list | tuple):
                continue
            op = command[0]
            if op == Command.SET:
                ids = list(command[2] or [])
            elif op == Command.CLEAR:
                ids = []
            elif op == Command.LINK and command[1] not in ids:
                ids.append(command[1])
            elif op in (Command.UNLINK, Command.DELETE) and command[1] in ids:
                ids.remove(command[1])
            elif op == Command.CREATE:
                raise UserError(
                    self.env._(
                        "Create the record first, then add it: this list is a "
                        "protected setting."
                    )
                )
        return ids

    @api.model
    def _crypto_diff(self, record, vals, names):
        """Protected fields of ``vals`` whose value really changes, with the
        new value as it can be written again later."""
        diff = {}
        for name in names:
            if name not in vals:
                continue
            field = record._fields[name]
            new = vals[name]
            if field.type in ("one2many", "many2many"):
                current = record[name].ids
                ids = self._crypto_x2many_ids(current, new)
                if set(ids) != set(current):
                    diff[name] = [Command.set(ids)]
                continue
            if field.type == "many2one":
                old_value = record[name].id or False
                new_value = (new.id if isinstance(new, models.BaseModel) else new) or (
                    False
                )
            elif field.type == "boolean":
                old_value, new_value = bool(record[name]), bool(new)
            elif field.type in ("float", "monetary", "integer"):
                old_value = record[name] or 0
                new_value = field.convert_to_cache(new or 0, record)
            else:
                old_value = record[name] or False
                new_value = field.convert_to_cache(new, record) or False
            if old_value != new_value:
                if field.type == "date":
                    new_value = fields.Date.to_string(new_value)
                elif field.type == "datetime":
                    new_value = fields.Datetime.to_string(new_value)
                diff[name] = new_value
        return diff

    @api.model
    def _crypto_display(self, record, name, value):
        """A value as a person reads it; secrets are dots (R62, R63)."""
        if name in record._crypto_secret_fields():
            return MASK
        field = record._fields[name]
        if field.type == "many2one":
            return self.env[field.comodel_name].browse(value).display_name or ""
        if field.type in ("one2many", "many2many"):
            ids = value[0][2] if value and isinstance(value[0], list | tuple) else []
            records = self.env[field.comodel_name].browse(ids)
            return ", ".join(records.mapped("display_name"))
        if field.type == "boolean":
            return self.env._("Yes") if value else self.env._("No")
        if field.type == "selection":
            return dict(field._description_selection(self.env)).get(value, value or "")
        return "" if value is False or value is None else str(value)

    @api.model
    def _crypto_displays(self, record, diff):
        new = {name: self._crypto_display(record, name, diff[name]) for name in diff}
        old = {}
        for name in diff:
            field = record._fields[name]
            if field.type in ("one2many", "many2many"):
                old_value = [Command.set(record[name].ids)]
            elif field.type == "many2one":
                old_value = record[name].id
            else:
                old_value = record[name]
            old[name] = self._crypto_display(record, name, old_value)
        return old, new

    @api.model
    def _crypto_request(self, record, diff, operation="write"):
        secrets = {
            name: diff[name]
            for name in record._crypto_secret_fields()
            if name in diff and diff[name]
        }
        old, new = self._crypto_displays(record, diff) if diff else ({}, {})
        changes = {}
        for name, value in diff.items():
            if name in record._crypto_secret_fields():
                changes[name] = MASK
            else:
                changes[name] = value
        company = record._crypto_change_company()
        request = self.sudo().create(
            {
                "company_id": company.id,
                "res_model": record._name,
                "res_id": record.id,
                "record_name": record.display_name,
                "operation": operation,
                "changes": changes,
                "old_values": old,
                "requester_id": self.env.user.id,
            }
        )
        if secrets:
            request.secret_payload = seal(self._crypto_db_secret(), secrets)
        request._crypto_notify_approvers()
        self.env["account.crypto.log"]._crypto_log(
            "change_request",
            self.env._(
                "%(user)s requested a change of %(record)s: %(changes)s",
                user=self.env.user.name,
                record=record.display_name,
                changes="; ".join(f"{key}: {value}" for key, value in new.items())
                or request.changes_display,
            ),
            record=request,
            company=company,
            details={"old": old, "new": new, "requester": self.env.user.name},
        )
        return request

    @api.model
    def _crypto_log_change(self, record, diff, requester=None, approver=None):
        old, new = self._crypto_displays(record, diff)
        details = {"old": old, "new": new}
        if requester:
            details["requester"] = requester.name
        if approver:
            details["approver"] = approver.name
        summary = self.env._(
            "%(user)s changed %(record)s: %(changes)s",
            user=(requester or self.env.user).name,
            record=record.display_name,
            changes="; ".join(
                f"{record._fields[key].get_description(self.env)['string']}: "
                f"{old[key]} → {new[key]}"
                for key in new
            ),
        )
        if approver:
            summary = self.env._(
                "%(summary)s Approved by %(approver)s.",
                summary=summary,
                approver=approver.name,
            )
        self.env["account.crypto.log"]._crypto_log(
            "setting_change",
            summary,
            record=record,
            company=record._crypto_change_company(),
            details=details,
        )

    def _crypto_pending_notification(self):
        """A notification for the requester; the form reloads (R62)."""
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": self.env._("Change request created"),
                "message": self.env._(
                    "The change waits for the approval of another crypto treasury "
                    "administrator."
                ),
                "type": "warning",
                "sticky": False,
                "next": {"type": "ir.actions.client", "tag": "soft_reload"},
            },
        }

    @api.model
    def _crypto_db_secret(self):
        return self.env["ir.config_parameter"].sudo().get_param("database.secret") or ""

    def _crypto_notify_approvers(self):
        self.ensure_one()
        admins = (
            self.env.ref(ADMIN_GROUP)
            .sudo()
            .all_user_ids.filtered(
                lambda user: self.company_id in user.company_ids
                and user != self.requester_id
                and user.active
            )
        )
        for user in admins:
            self.sudo().activity_schedule(
                "mail.mail_activity_data_todo",
                summary=self.env._("Change request to approve"),
                note=self.changes_display,
                user_id=user.id,
            )

    # ------------------------------------------------------------------
    def _crypto_expired_now(self):
        self.ensure_one()
        return fields.Datetime.now() >= self.expires_at

    def _crypto_check_decider(self):
        if not self.env.user.has_group(ADMIN_GROUP):
            raise AccessError(
                self.env._(
                    "Only crypto treasury administrators decide on change requests."
                )
            )

    def action_approve(self):
        for request in self:
            request._crypto_check_decider()
            if request.state != "pending":
                raise UserError(self.env._("Only a pending request can be approved."))
            if request._crypto_expired_now():
                raise UserError(
                    self.env._(
                        "This request is more than %s days old and has expired.",
                        EXPIRY_DAYS,
                    )
                )
            if request.requester_id == self.env.user:
                raise UserError(self.env._("You cannot approve your own request."))
            request._crypto_apply()
            request.sudo().write(
                {
                    "state": "approved",
                    "approver_id": self.env.user.id,
                    "decided_at": fields.Datetime.now(),
                    "secret_payload": False,
                }
            )
            request.sudo().activity_ids.unlink()
        return True

    def _crypto_apply(self):
        self.ensure_one()
        record = self.env[self.res_model].sudo().browse(self.res_id).exists()
        if not record:
            raise UserError(self.env._("The record of this request no longer exists."))
        record = record.with_context(
            crypto_change_apply=True, crypto_requester_id=self.requester_id.id
        )
        if self.operation == "confirm_policy":
            if record.state != "draft":
                raise UserError(self.env._("Only a draft version can be confirmed."))
            record._crypto_check_complete()
            record._crypto_do_confirm()
            self.env["account.crypto.log"]._crypto_log(
                "setting_change",
                self.env._(
                    "Policy version %(name)s confirmed: requested by %(requester)s, "
                    "approved by %(approver)s.",
                    name=record.display_name,
                    requester=self.requester_id.name,
                    approver=self.env.user.name,
                ),
                record=record,
                company=self.company_id,
                details={
                    "requester": self.requester_id.name,
                    "approver": self.env.user.name,
                },
            )
            return
        values = dict(self.changes or {})
        for name in record._crypto_secret_fields():
            values.pop(name, None)
        payload = self.sudo().secret_payload
        if payload:
            values.update(unseal(self._crypto_db_secret(), payload))
        diff = self._crypto_diff(record, values, list(values))
        if diff:
            self.with_user(self.env.user)._crypto_log_change(
                record, diff, requester=self.requester_id, approver=self.env.user
            )
        record.write(values)

    def action_reject(self):
        for request in self:
            request._crypto_check_decider()
            if request.state != "pending":
                raise UserError(self.env._("Only a pending request can be rejected."))
            request._crypto_close("rejected")
        return True

    def action_cancel(self):
        for request in self:
            if request.requester_id != self.env.user:
                request._crypto_check_decider()
            if request.state != "pending":
                raise UserError(self.env._("Only a pending request can be cancelled."))
            request._crypto_close("cancelled")
        return True

    def _crypto_close(self, state):
        self.sudo().write(
            {
                "state": state,
                "approver_id": self.env.user.id if state != "expired" else False,
                "decided_at": fields.Datetime.now(),
                "secret_payload": False,
            }
        )
        self.sudo().activity_ids.unlink()
        for request in self:
            self.env["account.crypto.log"]._crypto_log(
                "change_request",
                self.env._(
                    "%(request)s: %(state)s.",
                    request=request.display_name,
                    state=dict(self._fields["state"]._description_selection(self.env))[
                        state
                    ],
                ),
                record=request,
                company=request.company_id,
            )

    @api.model
    def _cron_expire(self):
        """Requests expire after seven days (R62)."""
        limit = fields.Datetime.now() - timedelta(days=EXPIRY_DAYS)
        self.sudo().search(
            [("state", "=", "pending"), ("requested_at", "<=", limit)]
        )._crypto_close("expired")

    def action_open_record(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": self.res_model,
            "res_id": self.res_id,
            "view_mode": "form",
        }


class AccountCryptoProtectedMixin(models.AbstractModel):
    """Hooks of a model with protected settings (R62)."""

    _name = "account.crypto.protected.mixin"
    _description = "Crypto protected settings"

    pending_request_count = fields.Integer(
        string="Pending change requests", compute="_compute_pending_request_count"
    )

    def _compute_pending_request_count(self):
        Request = self.env["account.crypto.change.request"].sudo()
        for record in self:
            record.pending_request_count = (
                Request.search_count(
                    [
                        ("res_model", "=", record._name),
                        ("res_id", "=", record.id),
                        ("state", "=", "pending"),
                    ]
                )
                if isinstance(record.id, int)
                else 0
            )

    def _crypto_protected_fields(self):
        return []

    def _crypto_secret_fields(self):
        return []

    def _crypto_filter_protected(self, diff):
        return diff

    def _crypto_change_company(self):
        self.ensure_one()
        return self.company_id

    def _crypto_guarded_write(self, vals):
        """Values to write at once; protected ones may have become change
        requests."""
        return self.env["account.crypto.change.request"]._crypto_guard(self, vals)

    def action_open_change_requests(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Change requests"),
            "res_model": "account.crypto.change.request",
            "view_mode": "list,form",
            "domain": [("res_model", "=", self._name), ("res_id", "=", self.id)],
        }
