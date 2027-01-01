# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Charges of opportunities (specs/payment_charge_request.md, section I:
R71, R76, R90, R91, R92)."""

from odoo import fields, models


class PaymentChargeRequest(models.Model):
    _inherit = "payment.charge.request"

    lead_id = fields.Many2one(
        "crm.lead",
        string="Opportunity",
        readonly=True,
        index="btree_not_null",
    )

    def _get_note_records(self):
        """R71, R90.4: the opportunity gets the notes of its charges."""
        records = super()._get_note_records()
        lead = self.lead_id.sudo()
        if lead and not any(
            record._name == lead._name and record.id == lead.id for record in records
        ):
            records.append(lead)
        return records

    def _get_paid_activity_record(self):
        """R76: the follow-up task goes on the opportunity."""
        self.ensure_one()
        if self.lead_id:
            return self.lead_id.sudo()
        return super()._get_paid_activity_record()

    def _charge_after_payment_hooks(self, tx, became_paid):
        """R91 is a stored computed field; R92 runs here."""
        res = super()._charge_after_payment_hooks(tx, became_paid)
        if became_paid and self.lead_id:
            self._charge_move_lead_stage()
        return res

    def _charge_move_lead_stage(self):
        """R92: move the opportunity forward to its team's stage on payment,
        never backwards; a won stage through Community's won logic."""
        self.ensure_one()
        lead = self.lead_id.sudo()
        if (
            not lead.active
            or lead.type != "opportunity"
            or lead.won_status == "lost"
            or not lead.team_id
        ):
            return
        stage = lead.team_id.charge_paid_stage_id
        if not stage:
            return
        if lead.stage_id and stage.sequence <= lead.stage_id.sequence:
            return
        if stage.is_won:
            lead.action_set_won()
        else:
            lead.stage_id = stage
        lead.message_post(
            body=self._in_internal_lang().env._(
                "Stage changed to %(stage)s by charge %(ref)s.",
                stage=lead.stage_id.with_context(lang=self._internal_lang()).name,
                ref=self.name,
            ),
            subtype_xmlid="mail.mt_note",
        )
