# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from pytz import timezone, utc

from odoo import api, fields, models


def own_person_domain(user):
    """R37: an active worker whose partner has ``user`` among its users."""
    return [("active", "=", True), ("partner_id.user_ids", "in", user.ids)]


class FsmOrder(models.Model):
    _inherit = "fsm.order"

    fsm_day_interval_ids = fields.One2many(
        "fsm.day.interval", "order_id", string="Technician Time"
    )
    fsm_day_material_ids = fields.One2many(
        "fsm.day.material", "order_id", string="Materials Used"
    )
    fsm_day_signature_ids = fields.One2many(
        "fsm.day.signature", "order_id", string="On-site Signatures"
    )
    fsm_day_unapplied_change_ids = fields.One2many(
        "fsm.day.change",
        "order_id",
        string="Phone Changes Not Applied",
        domain=[("state", "=", "rejected"), ("resolved", "=", False)],
    )
    fsm_day_checkpoint_ids = fields.One2many(
        "fsm.day.checkpoint", "order_id", string="Location at Start and Completion"
    )
    fsm_day_pending_ids = fields.One2many(
        "fsm.day.order.pending", "order_id", string="Unsent Phone Changes"
    )
    fsm_day_has_unapplied = fields.Boolean(
        string="Has phone changes not applied",
        compute="_compute_fsm_day_flags",
        search="_search_fsm_day_has_unapplied",
    )
    fsm_day_has_review = fields.Boolean(
        string="Has time to review",
        compute="_compute_fsm_day_flags",
        search="_search_fsm_day_has_review",
    )
    fsm_day_show_checkpoints = fields.Boolean(
        string="Keeps Technician Location", compute="_compute_fsm_day_flags"
    )
    fsm_day_completed_at = fields.Datetime(
        string="Completed on", readonly=True, copy=False
    )
    fsm_day_notes_from_phone = fields.Boolean(
        string="Closing Notes from the Phone", readonly=True, copy=False
    )

    # Who the order belongs to (R37) ----------------------------------------------

    @api.model
    def _fsm_day_own_domain(self, user):
        """R37, R38: the orders of ``user``, by assignee or support."""
        person = own_person_domain(user)
        return ["|", ("person_id", "any", person), ("person_ids", "any", person)]

    @api.model
    def _fsm_day_worker(self, user):
        """The active worker of ``user`` (F6), or an empty record."""
        return (
            self.env["fsm.person"]
            .sudo()
            .search([("partner_id", "=", user.partner_id.id)], order="id", limit=1)
        )

    def _fsm_day_role(self, user):
        """R37: ``assigned`` through ``person_id``, ``support`` through
        ``person_ids``, ``False`` when the order is not the user's own."""
        self.ensure_one()
        order = self.sudo()

        def mine(persons):
            return persons.filtered(
                lambda person: person.active and user in person.partner_id.user_ids
            )

        if mine(order.person_id):
            return "assigned"
        if mine(order.person_ids):
            return "support"
        return False

    # Flags and filters (R102, R103) ---------------------------------------------

    @api.depends("fsm_day_unapplied_change_ids", "fsm_day_interval_ids.state")
    def _compute_fsm_day_flags(self):
        for order in self:
            sudo_order = order.sudo()
            order.fsm_day_has_unapplied = bool(sudo_order.fsm_day_unapplied_change_ids)
            order.fsm_day_has_review = (
                "to_review" in sudo_order.fsm_day_interval_ids.mapped("state")
            )
            order.fsm_day_show_checkpoints = (
                sudo_order.company_id.fsm_day_location_mode == "events"
                or bool(sudo_order.fsm_day_checkpoint_ids)
            )

    @api.model
    def _fsm_day_bool_domain(self, operator, value, order_ids):
        if operator not in ("in", "not in"):
            return NotImplemented
        positive = (True in value) == (operator == "in")
        return [("id", "in" if positive else "not in", order_ids)]

    def _search_fsm_day_has_unapplied(self, operator, value):
        changes = self.env["fsm.day.change"].sudo()
        groups = changes._read_group(
            [
                ("state", "=", "rejected"),
                ("resolved", "=", False),
                ("order_id", "!=", False),
            ],
            ["order_id"],
        )
        return self._fsm_day_bool_domain(
            operator, value, [order.id for (order,) in groups]
        )

    def _search_fsm_day_has_review(self, operator, value):
        groups = (
            self.env["fsm.day.interval"]
            .sudo()
            ._read_group([("state", "=", "to_review")], ["order_id"])
        )
        return self._fsm_day_bool_domain(
            operator, value, [order.id for (order,) in groups]
        )

    # Blockers and the «Pendiente para completar» box (R75, R95) -----------------

    def _fsm_completion_blockers(self):
        """R75: the conditions of ``fieldservice_sign`` (F9), shown in
        advance."""
        blockers = super()._fsm_completion_blockers()
        order = self.sudo()
        company = order.company_id
        if (
            company.fsm_signature_capture
            and company.fsm_require_signature_to_complete
            and not order.signature
        ):
            blockers.append(
                (
                    "signature_missing",
                    self.env._("The customer's signature is missing."),
                )
            )
        if (
            company.fsm_document_signing
            and company.fsm_require_document_signed_to_complete
            and not order.sign_request_ids.filtered(lambda r: r.state == "2_signed")
        ):
            blockers.append(
                (
                    "document_missing",
                    self.env._("The document signed by the customer is missing."),
                )
            )
        return blockers

    @api.depends(
        "stage_id",
        "signature",
        "signed_by",
        "sign_request_ids.state",
        "worksheet_ids.line_ids.visible",
        "worksheet_ids.line_ids.required",
        "worksheet_ids.line_ids.is_answered",
        "worksheet_ids.line_ids.photo_count",
    )
    def _compute_fsm_blocker_count(self):
        return super()._compute_fsm_blocker_count()

    def _fsm_day_local_time(self, value, today):
        """R95: a time in the reader's time zone, «HH:MM», with the date
        «DD/MM/AAAA» first when it is not today."""
        tz = timezone(self.env.context.get("tz") or self.env.user.tz or "UTC")
        local = utc.localize(value).astimezone(tz)
        if local.date() == today:
            return local.strftime("%H:%M")
        return local.strftime("%d/%m/%Y %H:%M")

    def _fsm_completion_info_lines(self):
        """R95: what the office knows of each phone's unsent changes."""
        lines = super()._fsm_completion_info_lines()
        tz = timezone(self.env.context.get("tz") or self.env.user.tz or "UTC")
        today = utc.localize(fields.Datetime.now()).astimezone(tz).date()
        for pending in self.sudo().fsm_day_pending_ids.sorted("id"):
            if pending.pending_count <= 0:
                continue
            values = {
                "technician": pending.user_id.name,
                "time": self._fsm_day_local_time(
                    pending.oldest_pending_at or pending.reported_at, today
                ),
                "last": self._fsm_day_local_time(
                    pending.device_id.last_seen or pending.reported_at, today
                ),
            }
            if pending.pending_count == 1:
                lines.append(
                    self.env._(
                        "Phone of %(technician)s: 1 unsent change since %(time)s "
                        "(last connection %(last)s).",
                        **values,
                    )
                )
            else:
                lines.append(
                    self.env._(
                        "Phone of %(technician)s: %(count)s unsent changes since "
                        "%(time)s (last connection %(last)s).",
                        count=pending.pending_count,
                        **values,
                    )
                )
        return lines

    def action_complete(self):
        """R24: the full list of blockers, with this module's, is checked
        first, whatever the load order of the modules that also check."""
        self._fsm_check_completion()
        return super().action_complete()

    # Signature voided by later changes (R73) ------------------------------------

    def _fsm_day_supersede_signature(self, signatures=None):
        """R73: the valid signature of each order (or ``signatures``) no
        longer applies; the order's signature fields are cleared and the
        chatter says so."""
        for order in self.sudo():
            valid = (signatures or order.fsm_day_signature_ids).filtered(
                lambda s, order=order: s.state == "valid" and s.order_id == order
            )
            if not valid:
                continue
            valid.write(
                {
                    "state": "superseded",
                    "superseded_reason": self.env._("Changes after the signature"),
                }
            )
            order.with_context(fsm_day_phone_change=True).write(
                {"signature": False, "signed_by": False, "signed_on": False}
            )
            order.message_post(
                body=self.env._(
                    "The signature of %(name)s no longer applies because there "
                    "were changes after signing.",
                    name=", ".join(valid.mapped("signer_name")),
                ),
                message_type="comment",
                subtype_xmlid="mail.mt_note",
            )
        return True

    def _fsm_day_supersede_after_phone(self, device_id, device_seq):
        """R73: a change from a phone voids the signature unless the phone
        that took the signature had queued it before signing (a lower device
        sequence number: the signed summary already showed it). A change
        from any other phone, another technician's included, voids it
        whatever its number: what the customer signed is no longer what the
        order says (issue #335)."""
        for order in self.sudo():
            voided = order.fsm_day_signature_ids.filtered(
                lambda s: s.state == "valid"
                and not (
                    device_id and s.device_id == device_id and s.device_seq > device_seq
                )
            )
            if voided:
                order._fsm_day_supersede_signature(voided)
        return True

    def _fsm_worksheet_answers_changed(self, lines, origin):
        """R73: answers changed in the office void the signature; from a
        phone too, unless the signing phone had queued them before."""
        result = super()._fsm_worksheet_answers_changed(lines, origin)
        change = self.env.context.get("fsm_day_phone_change")
        if origin == "phone" and isinstance(change, dict):
            self._fsm_day_supersede_after_phone(
                change.get("device_id"), change.get("device_seq", 0)
            )
        elif origin != "phone":
            self._fsm_day_supersede_signature()
        return result

    def write(self, vals):
        completed = self.env.ref("fieldservice.fsm_stage_completed")
        completing = self.browse()
        if vals.get("stage_id") == completed.id:
            completing = self.filtered(lambda order: order.stage_id != completed)
        office_notes = self.browse()
        if "resolution" in vals and not self.env.context.get("fsm_day_phone_change"):
            office_notes = self.filtered(
                lambda order: (order.resolution or "") != (vals["resolution"] or "")
            )
        result = super().write(vals)
        if completing:
            completing.sudo().write({"fsm_day_completed_at": fields.Datetime.now()})
        if office_notes:
            office_notes.sudo().write({"fsm_day_notes_from_phone": False})
            office_notes._fsm_day_supersede_signature()
        return result
