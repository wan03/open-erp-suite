"""When the XML arrives: one bill, and the XML wins (spec section L, R61-R66).

The receiver builds the bill of a received e-CF in `_build_bill`, through its
reception service (receiver R33) and through the import (import R28). Before
it builds, under the lock of R57, a read bill with the same document key is
looked for: a draft is rebuilt from the XML (R62), a posted bill is linked
(R63). Files read before the record had a bill are attached when it gets one
(R61).
"""

from markupsafe import Markup

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from ..const import READ_BILL_STATES
from ..tools import texts


class L10nDoEcfReceived(models.Model):
    _inherit = "l10n_do_ecf.received"

    # R56.2, R61: files read before the record had a bill.
    l10n_do_bill_attachment_ids = fields.Many2many(
        "ir.attachment",
        "l10n_do_bill_received_attachment_rel",
        "received_id",
        "attachment_id",
        string="Read files waiting for the bill",
        readonly=True,
    )

    # ------------------------------------------------------------------
    # R57: the lock, before the receiver's own savepoint
    # ------------------------------------------------------------------

    def _create_bill(self):
        # EXTENDS l10n_do_ecf_receiver (R57, R64): the key is locked before the
        # receiver's savepoint, so that a serialization failure (another
        # transaction handled the key after this one's snapshot began) is not
        # taken for a failed bill: the record stays as it was and is tried
        # again.
        self.ensure_one()
        if not self.bill_id and self.bill_state != "not_applicable":
            self._l10n_do_bill_lock_key()
        return super()._create_bill()

    def _l10n_do_bill_lock_key(self):
        self.ensure_one()
        if self.supplier_rnc and self.encf:
            self.env["l10n_do_bill.reading"]._l10n_do_bill_lock(
                self.company_id, self.supplier_rnc, self.encf, self.environment
            )

    # ------------------------------------------------------------------
    # R62, R63: the read bill of the same key
    # ------------------------------------------------------------------

    def _l10n_do_bill_read_reading(self):
        """R62: the reading of the company to review or confirmed that holds
        this record's key, whose bill is not cancelled."""
        self.ensure_one()
        readings = (
            self.env["l10n_do_bill.reading"]
            .sudo()
            .search(
                [
                    ("company_id", "=", self.company_id.id),
                    ("key_rnc", "=", self.supplier_rnc),
                    ("key_fiscal", "=", self.encf),
                    ("state", "in", READ_BILL_STATES),
                    ("bill_id", "!=", False),
                ],
                order="id",
            )
        )
        return readings.filtered(
            lambda r: r.bill_id.state in ("draft", "posted")
            and not r.bill_id.l10n_do_ecf_rcv_received_id
        )[:1]

    def _build_bill(self):
        # EXTENDS l10n_do_ecf_receiver and l10n_do_ecf_receiver_import (R61-R63)
        self.ensure_one()
        if not self.env.context.get("l10n_do_bill_into_move_id"):
            self._l10n_do_bill_lock_key()
            reading = self._l10n_do_bill_read_reading()
            if reading and reading.bill_id.state == "draft":
                return self._l10n_do_bill_build_into(reading)
            if reading:
                return self._l10n_do_bill_link_posted(reading)
        move = super()._build_bill()
        if move:
            self._l10n_do_bill_attach_waiting(move)
        return move

    def _l10n_do_bill_attach_waiting(self, move):
        """R61: the files read before the bill existed: attached, the first as
        the bill's main attachment, and the differences noted."""
        self.ensure_one()
        readings = (
            self.env["l10n_do_bill.reading"]
            .sudo()
            .search(
                [("received_id", "=", self.id), ("state", "=", "attached")],
                order="id",
            )
        )
        for index, reading in enumerate(readings):
            if reading.attachment_id:
                reading._l10n_do_bill_attach(move, main=index == 0)
            reading.existing_bill_ids = [Command.set(move.ids)]
            reading._l10n_do_bill_xml_note(self, move)
        self.sudo().l10n_do_bill_attachment_ids = [Command.clear()]

    def _l10n_do_bill_build_into(self, reading, move=None):
        """R62.1-R62.3: the receiver builds into the read draft instead of a new
        bill; the read file stays its main attachment."""
        self.ensure_one()
        move = move or reading.bill_id
        snapshot = reading._l10n_do_bill_person_changes(self, move)
        reading.sudo().write({"state": "superseded"})
        built = super(
            L10nDoEcfReceived,
            self.with_context(
                l10n_do_bill_into_move_id=move.id,
                l10n_do_ecf_imp_target_move_id=False,
            ),
        )._build_bill()
        if built != move:
            raise UserError(
                self.env._("The bill of e-CF %s could not be rebuilt.", self.encf)
            )
        self._l10n_do_bill_after_xml(reading, move, snapshot)
        return move

    def _l10n_do_bill_after_xml(self, reading, move, snapshot):
        """R62.1-R62.3: main attachment, values replaced by the XML's, the note
        rebuilt_from_xml."""
        if reading.attachment_id:
            reading._l10n_do_bill_attach(move, main=True)
        self._l10n_do_bill_dedupe_xml(move)
        reading._l10n_do_bill_replace_by_xml(self)
        reading.sudo().write({"received_id": self.id})
        env = reading._l10n_do_bill_env()
        values, lines = snapshot
        none = env._("none")
        body = env._(
            "The bill was rebuilt from the XML of e-CF %(encf)s. Values a person "
            "had confirmed that differ from the XML: %(values)s. Lines changed "
            "by a person: %(lines)s",
            encf=self.encf,
            values="; ".join(
                env._(
                    "%(field)s: %(value)s (XML %(xml)s)",
                    field=texts.value_label(env, key),
                    value=texts.shown_value(key, value),
                    xml=texts.shown_value(key, xml),
                )
                for key, value, xml in values
            )
            or none,
            lines="; ".join(
                env._(
                    "%(label)s (%(account)s, %(amount)s)",
                    label=label,
                    account=account,
                    amount=texts.amount(amount),
                )
                for label, account, amount in lines
            )
            or none,
        )
        move.sudo()._message_log(body=Markup("<p>%s</p>") % body)

    def _l10n_do_bill_dedupe_xml(self, move):
        """The XML once on the bill (a rebuild attaches it again)."""
        Attachment = self.env["ir.attachment"].sudo()
        files = Attachment.search(
            [
                ("res_model", "=", "account.move"),
                ("res_id", "=", move.id),
                ("name", "=", self.filename),
            ],
            order="id",
        )
        raw = self._xml_bytes()
        same = files.filtered(lambda a: a.raw == raw)
        (same[1:]).unlink()

    def _l10n_do_bill_link_posted(self, reading):
        """R63.1-R63.2: the posted read bill becomes the record's bill, as
        import R21's "Link to the existing bill" does; nothing on it changes.
        The receiver's totals check gives totals_mismatch and its activity."""
        self.ensure_one()
        move = reading.bill_id.sudo()
        root = self._xml_root()
        self.write(
            {
                "bill_id": move.id,
                "bill_state": "created",
                "bill_error": False,
                **self._reference_fields(root),
            }
        )
        move.with_context(
            l10n_do_ecf_rcv_no_recheck=True, l10n_do_bill_building=True
        ).write({"l10n_do_ecf_rcv_received_id": self.id})
        self._attach_to_bill(move, main=False)
        self.reason_ids.filtered(lambda r: not r.bill_id).sudo().write(
            {"bill_id": move.id}
        )
        totals = self._totals_message(move, root)
        if totals:
            self._add_reason("totals_mismatch", totals, 0, move)
            self._schedule_review(
                self.env._("The bill of e-CF %s needs review.", self.encf)
            )
        reading.sudo().write({"state": "superseded", "received_id": self.id})
        reading._l10n_do_bill_replace_by_xml(self)
        return move

    @api.model
    def _l10n_do_bill_rebuild(self, move):
        """R63.3: "Rebuild from the XML" on a posted bill linked by R63."""
        record = move.l10n_do_ecf_rcv_received_id.sudo()
        reading = move.l10n_do_bill_reading_id.sudo()
        if not record or reading.state != "superseded":
            raise UserError(
                self.env._("This bill was not linked to its XML after being read.")
            )
        if move.state == "posted":
            if move.payment_state not in ("not_paid", "invoicing_legacy"):
                raise UserError(
                    self.env._(
                        "Remove the payments of %s before rebuilding it from the XML.",
                        move.display_name,
                    )
                )
            # Community's rules: lock dates, hashes.
            move.button_draft()
        snapshot = reading._l10n_do_bill_person_changes(record, move)
        record._l10n_do_bill_lock_key()
        built = record.with_context(
            l10n_do_bill_into_move_id=move.id, l10n_do_ecf_imp_target_move_id=False
        )._build_bill()
        if built != move:
            raise UserError(
                self.env._("The bill of e-CF %s could not be rebuilt.", record.encf)
            )
        record._l10n_do_bill_after_xml(reading, move, snapshot)
        move._l10n_do_ecf_rcv_recheck()
        return move
