"""The checks of section C and the steps of sections D and E for one e-CF file
(spec R17-R25, R28, R31). Used by the import lines (uploads and e-mails) and by
the decoder of files posted on an existing bill (R15), which has no line.
"""

import hashlib
import time

from markupsafe import Markup

from odoo.addons.l10n_do_ecf_receiver.const import RECEIVED_TYPES
from odoo.addons.l10n_do_ecf_receiver.models.l10n_do_ecf_received_bill import (
    DGII_TO_ISO_CURRENCY,
)
from odoo.addons.l10n_do_ecf_receiver.tools import xmlcheck
from odoo.addons.l10n_do_ecf_receiver.tools.xmlcheck import CheckError, text

from ..const import DGII_TIMEOUT, MAX_XML_BYTES
from ..tools import files
from .bill_builder import type32_applies


class Run:
    """The limits of one run of lines (R25, R30): inline for an upload, without
    limits in the background."""

    def __init__(self, inline=False, files_left=None, seconds=None):
        self.inline = inline
        self.files_left = files_left
        self.deadline = time.monotonic() + seconds if seconds is not None else None
        self.dgii_down = False
        self.timeout = DGII_TIMEOUT

    def may_finish(self):
        """R30: section D and E inline while the upload's limits last."""
        if not self.inline:
            return True
        if self.files_left is not None and self.files_left <= 0:
            return False
        return not (self.deadline is not None and time.monotonic() >= self.deadline)

    def consume(self):
        if self.files_left is not None:
            self.files_left -= 1


class Item:
    """One e-CF file and what the checks found."""

    def __init__(self, raw, name, line=None):
        self.raw = raw or b""
        self.name = name
        self.line = line
        self.sha256 = hashlib.sha256(self.raw).hexdigest()
        self.values = {}
        self.state = None
        self.reason = None
        self.params = {}
        self.record = None
        self.bill = None
        self.existing_bills = None
        self.first_line = None
        self.error = None
        self.pdf = None  # (name, bytes) of the paired PDF (R11)
        self.target = None  # the existing draft to build into (R14.3, R15)

    def refuse(self, code, **params):
        self.state = "refused"
        self.reason = code
        self.params = params
        return self


class Importer:
    """Runs one e-CF file of an entry through the module.

    :param env: an environment with elevated rights (R49): the caller has
        checked the user's right to create a bill in the journal.
    :param user: the uploading user (R18.3, R22), or None for e-mail.
    """

    def __init__(
        self,
        env,
        company,
        journal,
        channel,
        batch=None,
        user=None,
        sender=None,
        subject=None,
    ):
        self.env = env
        self.company = company
        self.journal = journal
        self.channel = channel
        self.batch = batch
        self.user = user
        self.sender = sender
        self.subject = subject
        self.Received = env["l10n_do_ecf.received"]

    # ------------------------------------------------------------------
    # Section C (R17-R22)
    # ------------------------------------------------------------------

    def check(self, item):
        """R17 steps 1-13, then R22. Sets item.state to "checked" when a record
        was created, else to the result of the first failing step."""
        if len(item.raw) > MAX_XML_BYTES:  # step 1
            return item.refuse("too_large", limit=MAX_XML_BYTES)
        root, problem = files.parse_xml(item.raw)  # step 2
        if problem == "unsafe_xml":
            return item.refuse("unsafe_xml")
        if root is None or root.tag != "ECF":
            return item.refuse("unreadable")
        values = files.root_values(root)
        item.values = values
        rnc, encf = values["supplier_rnc"], values["encf"]
        if not xmlcheck.RNC_RE.match(rnc) or not xmlcheck.ENCF_SHAPE_RE.match(encf):
            return item.refuse("unreadable")  # step 3
        company_rnc = self.company._l10n_do_ecf_rnc()
        if rnc == company_rnc:  # step 4
            return item.refuse("own_document")
        if values["ecf_type"] not in RECEIVED_TYPES:  # step 5
            return item.refuse("type_not_received", type=values["ecf_type"])
        if self._check_buyer(item, values["buyer_rnc"], company_rnc):  # step 6
            return item
        if self._check_repeated(item):  # step 7
            return item
        # R20: the receiver's per-document lock, held until the transaction
        # ends, around the duplicate checks and the record's creation.
        environment = self.company.l10n_do_ecf_environment
        self.Received._lock_document(self.company, environment, rnc, encf)
        if self._check_received_duplicates(item, environment):  # step 8
            return item
        if self._check_manual_bills(item):  # step 9
            return item
        try:  # step 10
            xmlcheck.check_specification(root)
        except CheckError as error:
            return item.refuse("specification", detail=str(error))
        try:  # step 11
            xmlcheck.check_signature_structure(root)
            certificate, indentation_removed = xmlcheck.verify_signature(root)
        except CheckError as error:
            return item.refuse("signature", detail=str(error))
        setting = self._missing_setting(root, values)  # step 12
        if setting:
            item.state = "waiting_setting"
            item.reason = "waiting_setting"
            item.params = {"setting": setting}
            return item
        if self._type32(root, values) and (  # step 13
            self.company.l10n_do_ecf_imp_type32 == "refuse"
        ):
            return item.refuse("type32_refused")
        item.record = self._create_record(item, root, certificate, indentation_removed)
        item.state = "checked"
        return item

    def _check_buyer(self, item, buyer_rnc, company_rnc):
        """R18"""
        if not buyer_rnc:
            item.refuse("buyer_missing")
            return True
        if buyer_rnc == company_rnc:
            return False
        other = (
            self.env["res.company"]
            .sudo()
            .search([("id", "!=", self.company.id)])
            .filtered(lambda c: c.vat and c._l10n_do_ecf_rnc() == buyer_rnc)[:1]
        )
        if other:
            # R18.3: the name only for an uploader who may see that company;
            # never for e-mail.
            item.refuse(
                "buyer_other_company",
                rnc=buyer_rnc,
                company_id=other.id,
                show_company=bool(
                    self.channel == "upload"
                    and self.user
                    and other in self.user.company_ids
                ),
            )
        else:
            item.refuse("buyer_unknown", rnc=buyer_rnc)
        return True

    def _check_repeated(self, item):
        """R17 step 7: an earlier line of the same batch with the same bytes."""
        line = item.line
        if not line:
            return False
        first = line.search(
            [
                ("batch_id", "=", line.batch_id.id),
                ("sha256", "=", item.sha256),
                ("kind", "=", "ecf"),
                ("sequence", "<", line.sequence),
            ],
            order="sequence",
            limit=1,
        )
        if not first:
            return False
        item.state = "repeated"
        item.reason = "repeated"
        item.first_line = first
        return True

    def _check_received_duplicates(self, item, environment):
        """R19"""
        values = item.values
        key = [
            ("company_id", "=", self.company.id),
            ("environment", "=", environment),
            ("supplier_rnc", "=", values["supplier_rnc"]),
            ("encf", "=", values["encf"]),
        ]
        same = self.Received.search(
            [*key, ("xml_sha256", "=", item.sha256)], order="id"
        )
        for record in same:
            if record.receipt_state in ("received", "imported"):
                item.state = "already_received"
                item.reason = "already_received"
                item.record = record
                item.bill = record.bill_id
                return True
        if same:
            record = same[:1]
            item.record = record
            if record.receipt_state == "unanswered":
                item.refuse("waiting_receipt")
            else:
                item.refuse("refused_before", reason=record.reason_code or "")
            return True
        other = self.Received.search(
            [
                *key,
                ("xml_sha256", "!=", item.sha256),
                ("receipt_state", "in", ("received", "imported", "unanswered")),
            ],
            order="id",
            limit=1,
        )
        if other:
            item.record = other
            item.refuse("duplicate_other_file", encf=values["encf"])
            return True
        return False

    def _check_manual_bills(self, item):
        """R21"""
        bills = self.env["account.move"]._l10n_do_ecf_imp_manual_bills(
            self.company,
            item.values["supplier_rnc"],
            item.values["encf"],
            states=("draft", "posted"),
        )
        if not bills:
            return False
        item.existing_bills = bills
        item.refuse(
            "duplicate_manual_bill",
            encf=item.values["encf"],
            bills=", ".join(bills.mapped("display_name")),
        )
        return True

    @staticmethod
    def _type32(root, values):
        return type32_applies(
            values["ecf_type"], text(root, "InformacionReferencia/NCFModificado")
        )

    def _currency_applies(self, root):
        """R38: OtraMoneda whose currency maps to an active currency (receiver
        R37); otherwise the receiver's DOP fallback needs no choice."""
        code = text(root, "Encabezado/OtraMoneda/TipoMoneda")
        if not code or not text(root, "Encabezado/OtraMoneda/TipoCambio"):
            return False
        iso = DGII_TO_ISO_CURRENCY.get(code, code)
        return bool(
            self.env["res.currency"].search_count([("name", "=", iso)], limit=1)
        )

    def _missing_setting(self, root, values):
        """R36.3, R17 step 12"""
        if self._type32(root, values) and not self.company.l10n_do_ecf_imp_type32:
            return "type32"
        if (
            self._currency_applies(root)
            and not self.company.l10n_do_ecf_imp_currency_rate
        ):
            return "currency_rate"
        return None

    def _create_record(self, item, root, certificate, indentation_removed):
        """R22: the imported record, with the file's exact bytes."""
        Received = self.Received.sudo()
        record = Received._create_from_inbound(
            self.company, root, item.raw, item.sha256, False
        )
        valid_from, valid_to = xmlcheck.certificate_validity(certificate)
        xmldsig = xmlcheck.xmldsig
        record.write(
            {
                "receipt_state": "imported",
                "l10n_do_ecf_imp_channel": self.channel,
                "l10n_do_ecf_imp_line_id": item.line.id if item.line else False,
                "l10n_do_ecf_imp_user_id": self.user.id if self.user else False,
                "l10n_do_ecf_imp_sender": self.sender or False,
                "l10n_do_ecf_imp_subject": self.subject or False,
                "l10n_do_ecf_imp_filename": item.name,
                "indentation_removed": indentation_removed,
                "signer_subject": xmldsig.certificate_subject(certificate),
                "signer_serial": xmldsig.certificate_serial(certificate),
                "signer_valid_from": valid_from,
                "signer_valid_to": valid_to,
                "signer_fingerprint": xmldsig.certificate_fingerprint(certificate),
                # Sections D and E come next, inline or in the background.
                "dgii_state": "pending",
                "dgii_next_check_at": False,
            }
        )
        return record

    # ------------------------------------------------------------------
    # Sections D and E (R24-R34)
    # ------------------------------------------------------------------

    def finish(self, item, run):
        """R24: DGII's status first, then the bill unless DGII rejected the
        document and S3 says not to build it."""
        record = item.record.sudo()
        record._l10n_do_ecf_imp_first_check(run)
        if record.dgii_state == "rejected" and (
            self.company.l10n_do_ecf_imp_dgii_rejected != "flag"
        ):
            record.write({"bill_state": "not_applicable"})
            return item.refuse(
                "dgii_rejected", answer=record.dgii_last_answer or record.dgii_state
            )
        record.with_context(
            l10n_do_ecf_imp_journal_id=self.journal.id,
            l10n_do_ecf_imp_target_move_id=item.target.id if item.target else False,
        )._create_bill()
        if record.bill_state == "failed":
            item.state = "failed"
            item.error = record.bill_error
            return item
        item.state = "imported"
        item.bill = record.bill_id
        if item.bill:
            self.after_bill(item)
        return item

    def after_bill(self, item):
        """R31, R16: the paired PDF, the chatter note and the auto-post rule."""
        bill = item.bill.sudo()
        if item.pdf:
            attachment = self.attach_pdf(bill, *item.pdf)
            if attachment:
                bill.message_main_attachment_id = attachment
        bill._message_log(body=self.note(item))
        bill._autopost_bill()

    def attach_pdf(self, bill, name, data):
        """R11, R19.1: the supplier's PDF on the bill, once."""
        digest = hashlib.sha256(data).hexdigest()
        Attachment = self.env["ir.attachment"].sudo()
        existing = Attachment.search(
            [("res_model", "=", "account.move"), ("res_id", "=", bill.id)]
        )
        if any(hashlib.sha256(a.raw or b"").hexdigest() == digest for a in existing):
            return Attachment
        return Attachment.create(
            {
                "name": name,
                "raw": data,
                "mimetype": "application/pdf",
                "res_model": "account.move",
                "res_id": bill.id,
                "company_id": bill.company_id.id,
            }
        )

    def note(self, item):
        """R31.2: imported_upload or imported_email, linking the batch."""
        batch = self.batch
        env = self.env
        if batch:
            env = env(context=dict(env.context, lang=batch._l10n_do_ecf_imp_lang()))
        link = batch._get_html_link() if batch else "-"
        # The file name, the sender and the subject come from strangers: they
        # are escaped by Markup's formatting.
        if self.channel == "email":
            return Markup(
                env._(
                    'Received by e-mail from %(sender)s, subject "%(subject)s" '
                    "(import %(batch)s)."
                )
            ) % {
                "sender": self.sender or "",
                "subject": self.subject or "",
                "batch": link,
            }
        return Markup(
            env._("Imported from %(file)s by %(user)s (import %(batch)s).")
        ) % {
            "file": item.name,
            "user": (self.user or env.user).name,
            "batch": link,
        }

    # ------------------------------------------------------------------
    # R21: "Link to the existing bill"
    # ------------------------------------------------------------------

    def link_existing(self, item, bill):
        """Steps 10-11 again on the stored file, then the imported record with
        the bill entered by hand as its bill. Nothing else on the bill changes."""
        root, problem = files.parse_xml(item.raw)
        if root is None:
            return item.refuse(problem or "unreadable")
        item.values = values = files.root_values(root)
        environment = self.company.l10n_do_ecf_environment
        self.Received._lock_document(
            self.company, environment, values["supplier_rnc"], values["encf"]
        )
        if self._check_received_duplicates(item, environment):
            return item
        try:
            xmlcheck.check_specification(root)
        except CheckError as error:
            return item.refuse("specification", detail=str(error))
        try:
            xmlcheck.check_signature_structure(root)
            certificate, indentation_removed = xmlcheck.verify_signature(root)
        except CheckError as error:
            return item.refuse("signature", detail=str(error))
        record = self._create_record(item, root, certificate, indentation_removed)
        bill = bill.sudo()
        record.write({"bill_id": bill.id, "bill_state": "created"})
        bill.with_context(l10n_do_ecf_rcv_no_recheck=True).write(
            {"l10n_do_ecf_rcv_received_id": record.id}
        )
        record._attach_to_bill(bill, main=not bill.message_main_attachment_id)
        totals = record._totals_message(bill, root)
        if totals:
            record._add_reason("totals_mismatch", totals, 0, bill)
        record._l10n_do_ecf_imp_first_check(Run())
        record.reason_ids.filtered(lambda r: not r.bill_id).sudo().write(
            {"bill_id": bill.id}
        )
        item.record = record
        item.bill = bill
        item.state = "imported"
        item.reason = None
        item.params = {}
        return item
