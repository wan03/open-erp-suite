# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_compare, float_repr, format_datetime

from .account_move_line import RELEASE_WRITE_KEY

RELEASER_GROUP = "account_bill_receipt_match.group_receipt_hold_release"
ACTIVITY_TYPE = "account_bill_receipt_match.mail_activity_receipt_mismatch"
PROTECTED_MOVE_FIELDS = {
    "receipt_release_reason",
    "receipt_release_user_id",
    "receipt_release_date",
}
# Keys of ``cr.precommit.data``.
OLD_STATES_KEY = "account_bill_receipt_match.old_states"
HINTS_KEY = "account_bill_receipt_match.hints"

CHECK_STATES = [
    ("none", "Not checked"),
    ("matched", "Matched"),
    ("hold", "On hold"),
    ("released", "Released"),
]


class AccountMove(models.Model):
    _inherit = "account.move"

    receipt_check_state = fields.Selection(
        selection=CHECK_STATES,
        string="Receipt check",
        compute="_compute_receipt_check_state",
        store=True,
        index=True,
        default="none",
        copy=False,
        help="Comparison of the billed quantities with what was received on the "
        "purchase order lines. A bill on hold cannot be paid until the goods "
        "arrive, a credit is posted or the hold is released.",
    )
    receipt_release_reason = fields.Text(
        string="Hold release reason", readonly=True, copy=False
    )
    receipt_release_user_id = fields.Many2one(
        comodel_name="res.users",
        string="Hold released by",
        readonly=True,
        copy=False,
    )
    receipt_release_date = fields.Datetime(
        string="Hold released on", readonly=True, copy=False
    )
    receipt_check_line_ids = fields.One2many(
        comodel_name="account.move.line",
        inverse_name="move_id",
        string="Receipt check lines",
        domain=[("receipt_checked", "=", True)],
        readonly=True,
    )
    receipt_release_banner = fields.Char(
        compute="_compute_receipt_release_banner",
    )

    # ------------------------------------------------------------------
    # Check state (R11)
    # ------------------------------------------------------------------

    @api.depends(
        "state",
        "move_type",
        "line_ids.receipt_checked",
        "line_ids.receipt_excess_qty",
        "line_ids.receipt_released_qty",
    )
    def _compute_receipt_check_state(self):
        self._receipt_remember_old_states()
        digits = self.env["decimal.precision"].precision_get("Product Unit")
        for move in self:
            move.receipt_check_state = move._receipt_state_from_lines(digits)

    def _receipt_state_from_lines(self, digits):
        self.ensure_one()
        if self.move_type != "in_invoice" or self.state != "posted":
            return "none"
        lines = self.line_ids.filtered("receipt_checked")
        if not lines:
            return "none"
        if any(
            float_compare(
                line.receipt_excess_qty,
                line.receipt_released_qty,
                precision_digits=digits,
            )
            > 0
            for line in lines
        ):
            return "hold"
        if any(
            float_compare(line.receipt_excess_qty, 0.0, precision_digits=digits) > 0
            for line in lines
        ):
            return "released"
        return "matched"

    @api.depends(
        "receipt_check_state",
        "receipt_release_user_id",
        "receipt_release_date",
        "receipt_release_reason",
    )
    def _compute_receipt_release_banner(self):
        for move in self:
            if move.receipt_check_state != "released":
                move.receipt_release_banner = False
                continue
            move.receipt_release_banner = self.env._(
                "Hold released by %(user)s on %(date)s: %(reason)s",
                user=move.receipt_release_user_id.name or "",
                date=format_datetime(self.env, move.receipt_release_date)
                if move.receipt_release_date
                else "",
                reason=move.receipt_release_reason or "",
            )

    # ------------------------------------------------------------------
    # Change detection: notes and activities at the end of the transaction
    # (R13, R17, R18, R21-R24)
    # ------------------------------------------------------------------

    def _receipt_remember_old_states(self):
        """Keep the state each bill had in the database before this change.

        The comparison happens in a pre-commit hook, after every pending
        recomputation, so that notes and activities are never produced from
        inside a compute method. Nothing is recorded while modules are being
        installed or upgraded (R31).
        """
        if not self.env.registry.ready:
            return
        ids = [move_id for move_id in self._ids if isinstance(move_id, int)]
        if not ids:
            return
        precommit = self.env.cr.precommit
        old_states = precommit.data.get(OLD_STATES_KEY)
        if old_states is None:
            old_states = precommit.data[OLD_STATES_KEY] = {}
            precommit.add(self.env["account.move"]._receipt_process_state_changes)
        todo = tuple(move_id for move_id in ids if move_id not in old_states)
        if not todo:
            return
        self.env.cr.execute(
            "SELECT id, receipt_check_state FROM account_move WHERE id IN %s",
            [todo],
        )
        stored = dict(self.env.cr.fetchall())
        for move_id in todo:
            old_states[move_id] = stored.get(move_id) or "none"

    def _receipt_forget_old_states(self):
        """Drop the remembered states of these bills: no notes for them."""
        old_states = self.env.cr.precommit.data.get(OLD_STATES_KEY)
        if old_states:
            for move_id in self.ids:
                old_states.pop(move_id, None)

    def _receipt_set_hint(self, hint):
        """Tell the end-of-transaction hook which action changed the state."""
        hints = self.env.cr.precommit.data.setdefault(HINTS_KEY, {})
        for move in self:
            hints[move.id] = (hint, self.env.uid)

    def _receipt_notify_env(self):
        """Superuser environment for messages (R24), without leaking context."""
        context = {
            key: self.env.context[key]
            for key in ("lang", "tz")
            if key in self.env.context
        }
        context["mail_create_nosubscribe"] = True
        return self.env(context=context, su=True)

    @api.model
    def _receipt_process_state_changes(self):
        data = self.env.cr.precommit.data
        old_states = data.pop(OLD_STATES_KEY, None) or {}
        hints = data.pop(HINTS_KEY, None) or {}
        if not old_states:
            return
        env = self._receipt_notify_env()
        moves = env["account.move"].browse(list(old_states)).exists()
        for move in moves:
            old = old_states[move.id]
            new = move.receipt_check_state
            if old == new:
                continue
            hint, uid = hints.get(move.id, (None, None))
            if uid:
                # Notes of an action are written in the name of its user.
                move = move.with_user(uid).sudo()
            move._receipt_on_state_change(old, new, hint)

    def _receipt_on_state_change(self, old, new, hint=None):
        self.ensure_one()
        if new != "released" and self._receipt_has_release_data():
            # R17, R18, R19: a release only lives while the bill is released.
            self._receipt_clear_release()
        if new == "hold":
            intro = False
            if old == "released":
                if hint == "hold_again":
                    intro = self.env._("The hold was put back by %s.", self.env.user.name)
                else:
                    intro = self.env._(
                        "The release of this hold was withdrawn because the excess "
                        "grew beyond the released quantity."
                    )
            self._receipt_post_hold_note(intro)
            self._receipt_schedule_activity()
            return
        if old == "hold":
            if new == "released":
                self._receipt_post_note(
                    Markup("<p>%s</p>")
                    % self.env._(
                        "Payment hold released by %(user)s. Reason: %(reason)s",
                        user=self.receipt_release_user_id.name or "",
                        reason=self.receipt_release_reason or "",
                    )
                )
            else:
                self._receipt_post_note(
                    Markup("<p>%s</p>")
                    % self.env._(
                        "This bill is no longer on payment hold. Receipt check: "
                        "%(state)s.",
                        state=self._receipt_state_label(new),
                    )
                )
            self._receipt_close_activities(new)
        elif old == "released" and hint == "hold_again":
            # R19, R21: put back, but the excess has meanwhile disappeared.
            self._receipt_post_note(
                Markup("<p>%s</p>")
                % self.env._(
                    "The hold was put back by %(user)s. Receipt check: %(state)s.",
                    user=self.env.user.name,
                    state=self._receipt_state_label(new),
                )
            )

    def _receipt_state_label(self, state):
        return dict(
            self._fields["receipt_check_state"]._description_selection(self.env)
        ).get(state, state)

    def _receipt_post_note(self, body):
        self.message_post(
            body=body,
            message_type="comment",
            subtype_xmlid="mail.mt_note",
        )

    def _receipt_hold_lines(self):
        """Checked lines that bill more than was received, in line order."""
        digits = self.env["decimal.precision"].precision_get("Product Unit")
        return self.line_ids.filtered(
            lambda line: line.receipt_checked
            and float_compare(line.receipt_excess_qty, 0.0, precision_digits=digits)
            > 0
        ).sorted(lambda line: (line.sequence, line.id))

    def _receipt_post_hold_note(self, intro=False):
        """R21: list each over-billed line; R50 adds payment orders."""
        digits = self.env["decimal.precision"].precision_get("Product Unit")

        def qty(value, unit):
            return f"{float_repr(value, digits)} {unit.name or ''}".strip()

        items = Markup()
        for line in self._receipt_hold_lines():
            po_line = line.purchase_line_id
            unit = po_line.product_uom_id
            items += Markup("<li>%s</li>") % self.env._(
                "%(product)s, %(order)s: received %(received)s, allowed %(allowed)s, "
                "billed to date %(billed)s, excess %(excess)s",
                product=line.product_id.display_name or line.name or "",
                order=po_line.order_id.name,
                received=qty(line.receipt_received_qty, unit),
                allowed=qty(line.receipt_allowed_qty, unit),
                billed=qty(line.receipt_billed_to_date_qty, unit),
                excess=qty(line.receipt_excess_qty, unit),
            )
        body = Markup()
        if intro:
            body += Markup("<p>%s</p>") % intro
        body += Markup("<p>%s</p>") % self.env._(
            "Payment on hold: this bill charges more than has been received."
        )
        body += Markup("<ul>%s</ul>") % items
        for extra in self._receipt_hold_note_extra():
            body += Markup("<p>%s</p>") % extra
        self._receipt_post_note(body)

    def _receipt_hold_note_extra(self):
        """Hook for other modules: more paragraphs for the hold note (R50)."""
        self.ensure_one()
        return []

    def _receipt_activity_user(self):
        """R22: the buyer of the first over-billed line, else the bill's user."""
        self.ensure_one()
        digits = self.env["decimal.precision"].precision_get("Product Unit")
        lines = self.line_ids.filtered(
            lambda line: line.receipt_checked
            and float_compare(
                line.receipt_excess_qty,
                line.receipt_released_qty,
                precision_digits=digits,
            )
            > 0
        ).sorted(lambda line: (line.sequence, line.id))
        user = lines[:1].purchase_line_id.order_id.user_id
        return user or self.invoice_user_id

    def _receipt_open_activities(self):
        activity_type = self.env.ref(ACTIVITY_TYPE, raise_if_not_found=False)
        if not activity_type:
            return self.env["mail.activity"]
        return self.env["mail.activity"].search(
            [
                ("res_model", "=", "account.move"),
                ("res_id", "in", self.ids),
                ("activity_type_id", "=", activity_type.id),
            ]
        )

    def _receipt_schedule_activity(self):
        self.ensure_one()
        if self._receipt_open_activities():
            return
        user = self._receipt_activity_user()
        if not user:
            return
        self.activity_schedule(
            ACTIVITY_TYPE,
            date_deadline=fields.Date.context_today(self),
            user_id=user.id,
            note=self.env._(
                "This bill charges more than has been received. Ask the vendor "
                "to deliver the rest or to send a credit note."
            ),
        )

    def _receipt_close_activities(self, new_state):
        activities = self._receipt_open_activities()
        if activities:
            activities.action_feedback(
                feedback=self.env._(
                    "Receipt check is now: %s.", self._receipt_state_label(new_state)
                )
            )

    # ------------------------------------------------------------------
    # Release (R15-R20)
    # ------------------------------------------------------------------

    def _receipt_has_release_data(self):
        self.ensure_one()
        return bool(
            self.receipt_release_reason
            or self.receipt_release_user_id
            or self.receipt_release_date
            or any(self.line_ids.mapped("receipt_released_qty"))
        )

    def _receipt_release_env(self, records):
        return records.sudo().with_context(**{RELEASE_WRITE_KEY: True})

    def _receipt_clear_release(self):
        moves = self._receipt_release_env(self)
        moves.write(
            {
                "receipt_release_reason": False,
                "receipt_release_user_id": False,
                "receipt_release_date": False,
            }
        )
        lines = moves.line_ids.filtered("receipt_released_qty")
        if lines:
            lines.write({"receipt_released_qty": 0.0})

    def _receipt_check_releaser(self):
        if not self.env.user.has_group(RELEASER_GROUP):
            raise AccessError(
                self.env._(
                    "Only members of the group “Release receipt holds” can release "
                    "a receipt hold or put it back."
                )
            )

    def action_receipt_release_open(self):
        """R15, R16: open the release dialog for one bill."""
        self.ensure_one()
        self._receipt_check_releaser()
        if self.receipt_check_state != "hold":
            raise UserError(
                self.env._("%s is not on receipt hold.", self.display_name)
            )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Release hold"),
            "res_model": "account.bill.receipt.release",
            "view_mode": "form",
            "target": "new",
            "context": {"default_move_id": self.id},
        }

    def _receipt_release(self, reason):
        """R15: release the current excess of a held bill, with a reason."""
        self.ensure_one()
        self._receipt_check_releaser()
        reason = (reason or "").strip()
        if not reason:
            raise UserError(self.env._("Please give a reason to release the hold."))
        if self.receipt_check_state != "hold":
            raise UserError(
                self.env._("%s is not on receipt hold.", self.display_name)
            )
        for line in self._receipt_release_env(
            self.line_ids.filtered("receipt_checked")
        ):
            line.receipt_released_qty = line.receipt_excess_qty
        self._receipt_release_env(self).write(
            {
                "receipt_release_reason": reason,
                "receipt_release_user_id": self.env.user.id,
                "receipt_release_date": fields.Datetime.now(),
            }
        )
        self._receipt_set_hint("release")
        return True

    def action_receipt_hold_again(self):
        """R19: withdraw a release."""
        self._receipt_check_releaser()
        for move in self:
            if move.receipt_check_state != "released":
                raise UserError(
                    self.env._("%s has no released receipt hold.", move.display_name)
                )
        self._receipt_set_hint("hold_again")
        for move in self:
            move._receipt_clear_release()
        return True

    # ------------------------------------------------------------------
    # Recheck (R31, R37, R39)
    # ------------------------------------------------------------------

    def action_receipt_recheck(self):
        """R37: recompute the check of the selected bills."""
        if not self.env.user.has_group("account.group_account_manager"):
            raise AccessError(
                self.env._("Only accounting administrators can recheck receipts.")
            )
        self.sudo()._receipt_recheck()
        return True

    def _receipt_recheck(self, notify=True):
        moves = self.filtered(lambda move: move.move_type == "in_invoice")
        if not moves:
            return
        # Data may have been changed outside the ORM: read it again.
        moves.invalidate_recordset(["receipt_check_state"])
        moves.line_ids.invalidate_recordset(
            ["receipt_checked", "receipt_excess_qty", "receipt_released_qty"]
        )
        aml_fields = self.env["account.move.line"]._fields
        lines = moves.line_ids
        self.env.add_to_compute(aml_fields["receipt_checked"], lines)
        self.env.add_to_compute(aml_fields["receipt_excess_qty"], lines)
        self.env.add_to_compute(self._fields["receipt_check_state"], moves)
        if not notify:
            # R31: compute now, and forget the previous states so that no
            # note or activity is produced.
            self.env.flush_all()
            moves._receipt_forget_old_states()

    # ------------------------------------------------------------------
    # Payment registration (R25-R30)
    # ------------------------------------------------------------------

    def _receipt_check_payable(self):
        """Refuse when any of these bills is on receipt hold (R25)."""
        held = self.filtered(lambda move: move.receipt_check_state == "hold")
        if held:
            raise UserError(
                self.env._(
                    "These vendor bills charge more than has been received and are "
                    "on payment hold: %s. Wait for the goods or a credit note, or "
                    "ask an accounting manager to release the hold.",
                    ", ".join(held.mapped("display_name")),
                )
            )

    def action_force_register_payment(self):
        # action_register_payment calls this method too (R25, R30).
        self._receipt_check_payable()
        return super().action_force_register_payment()

    # ------------------------------------------------------------------
    # Protection (R20)
    # ------------------------------------------------------------------

    def write(self, vals):
        self.env["account.move.line"]._receipt_check_protected_write(
            vals, PROTECTED_MOVE_FIELDS
        )
        return super().write(vals)
