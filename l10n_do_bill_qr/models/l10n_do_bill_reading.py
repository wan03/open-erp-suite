"""The QR code in the reading (spec R6.4, R31-R35, R65)."""

import os
import sys

from odoo import api, fields, models

from odoo.addons.l10n_do_bill_pdf_text.tools import isolate

from ..tools import qr

QR_CHILD = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "qr_child.py"
)
PDF_TEXT_TOOLS = os.path.dirname(os.path.abspath(isolate.__file__))
# R34: the values compared between the QR code and the printed text.
COMPARED_KEYS = ("supplier_rnc", "buyer_rnc", "fiscal_number", "invoice_date", "total")
# What the reading keeps of the child's answer (R14: it is untrusted).
MAX_CODES = 64
PERSON_STATES = ("confirmed", "edited")


def _valid_qr(found):
    """R14: the shape the finder returns, or False."""
    if not isinstance(found, dict):
        return False
    codes, info = found.get("codes"), found.get("info")
    if not isinstance(codes, list) or not isinstance(info, list):
        return False
    return all(
        isinstance(code, dict)
        and isinstance(code.get("text"), str)
        and (
            code.get("page") is None
            or (isinstance(code["page"], int) and not isinstance(code["page"], bool))
        )
        for code in codes
    ) and all(isinstance(item, str) for item in info)


class L10nDoBillReading(models.Model):
    _inherit = "l10n_do_bill.reading"

    # R32, R68: the decoded texts that are not DGII's code, escaped and cut.
    qr_ignored = fields.Text(
        string="QR codes not recognised", compute="_compute_qr_ignored"
    )

    @api.depends("read_notes")
    def _compute_qr_ignored(self):
        for reading in self:
            _found, ignored = reading._l10n_do_bill_qr_codes()
            reading.qr_ignored = "\n".join(ignored) or False

    # ------------------------------------------------------------------
    # R6.4, R31: images as input, the search in the child process
    # ------------------------------------------------------------------

    @api.model
    def _l10n_do_bill_file_kind(self, company, raw):
        kind = super()._l10n_do_bill_file_kind(company, raw)
        if not kind and company._l10n_do_bill_qr_active() and qr.image_kind(raw):
            return "image"
        return kind

    def _l10n_do_bill_qr_searched(self):
        """R31: the QR code is searched in images, and in PDF files of a
        company with switch 2 on."""
        self.ensure_one()
        return self.kind == "image" or self.company_id._l10n_do_bill_qr_active()

    def _l10n_do_bill_run_child(self, raw, max_pages, max_chars):
        if not self._l10n_do_bill_qr_searched():
            return super()._l10n_do_bill_run_child(raw, max_pages, max_chars)
        cpu = self._l10n_do_bill_param("child_cpu_seconds")
        memory = self._l10n_do_bill_param("child_memory_mib")
        command = [
            sys.executable,
            "-I",
            QR_CHILD,
            PDF_TEXT_TOOLS,
            self.kind,
            str(int(cpu)),
            str(int(memory)),
            str(int(max_pages)),
            str(int(max_chars)),
            str(int(self._l10n_do_bill_param("max_image_megapixels"))),
        ]
        answer = isolate.run(raw, cpu, memory, max_pages, max_chars, command=command)
        if "error" not in answer and not _valid_qr(answer.get("qr")):
            return {"error": "unreadable_file"}
        return answer

    def _l10n_do_bill_fail_params(self, answer):
        params = super()._l10n_do_bill_fail_params(answer)
        if answer.get("error") == "too_large" and self.kind == "image":
            # R15: the pixel limit of a photo.
            megapixels = self._l10n_do_bill_param("max_image_megapixels")
            params["limit"] = int(megapixels) * 1000000
        return params

    def _l10n_do_bill_answer_notes(self, answer):
        notes = super()._l10n_do_bill_answer_notes(answer)
        found = answer.get("qr")
        if not found:
            return notes
        notes["qr_codes"] = [
            {"page": code.get("page"), "text": code["text"][: qr.MAX_TEXT_LENGTH]}
            for code in found["codes"][:MAX_CODES]
        ]
        if "qr_drawn_not_searched" in found["info"]:
            notes["info"] = [*notes.get("info", []), ["qr_drawn_not_searched", {}]]
        return notes

    # ------------------------------------------------------------------
    # R32, R33: the recognised codes and their values
    # ------------------------------------------------------------------

    def _l10n_do_bill_qr_codes(self):
        """([(page, DgiiQr)], [shown text]): the recognised codes in page
        order, and the others as they are listed (R32, R68)."""
        self.ensure_one()
        found, ignored = [], []
        for code in (self.read_notes or {}).get("qr_codes") or []:
            text = code.get("text") or ""
            parsed = qr.parse_dgii_qr(text)
            if parsed:
                found.append((code.get("page"), parsed))
            else:
                ignored.append(qr.shown_text(text))
        return found, ignored

    def _l10n_do_bill_first_qr(self):
        found, _ignored = self._l10n_do_bill_qr_codes()
        return found[0] if found else (None, None)

    def _l10n_do_bill_has_other_values(self):
        # R35: a photo (or a PDF without text) with a recognised QR code.
        return super()._l10n_do_bill_has_other_values() or bool(
            self._l10n_do_bill_first_qr()[1]
        )

    @api.model
    def _l10n_do_bill_qr_values(self, page, code):
        """R33: {key: value} of a recognised code, canonical as the text rules
        give them."""
        values = {
            "supplier_rnc": code.supplier_rnc,
            "fiscal_number": code.fiscal_number,
            "total": f"{code.total:.2f}",
            "security_code": code.security_code,
        }
        if code.buyer_rnc:
            values["buyer_rnc"] = code.buyer_rnc
        if code.invoice_date:
            values["invoice_date"] = code.invoice_date.isoformat()
        if code.signature_time:
            values["signature_time"] = code.signature_time.strftime("%d-%m-%Y %H:%M:%S")
        return values

    def _l10n_do_bill_candidates(self, pages):
        by_source, notes = super()._l10n_do_bill_candidates(pages)
        page, code = self._l10n_do_bill_first_qr()
        if code:
            detail_code, params = (
                ("qr_photo", {}) if page is None else ("qr_page", {"page": page})
            )
            by_source["qr"] = {
                key: {
                    "key": key,
                    "value": value,
                    "source": "qr",
                    "confidence": "high",
                    "detail_code": detail_code,
                    "detail_params": params,
                }
                for key, value in self._l10n_do_bill_qr_values(page, code).items()
            }
        return by_source, notes

    # ------------------------------------------------------------------
    # R33.3: test environments
    # ------------------------------------------------------------------

    def _l10n_do_bill_refusal(self):
        _page, code = self._l10n_do_bill_first_qr()
        if code and code.is_test_environment:
            return "qr_test_environment"
        return super()._l10n_do_bill_refusal()

    def _l10n_do_bill_refuse(self, reason):
        result = super()._l10n_do_bill_refuse(reason)
        if reason == "qr_test_environment":
            _page, code = self._l10n_do_bill_first_qr()
            self.sudo().reason_params = {"env": code.environment if code else ""}
        return result

    # ------------------------------------------------------------------
    # R33.1, R33.2, R34: the checks
    # ------------------------------------------------------------------

    def _l10n_do_bill_value_checks(self, add):
        result = super()._l10n_do_bill_value_checks(add)
        found, ignored = self._l10n_do_bill_qr_codes()
        records = self._l10n_do_bill_value_records()

        def by_person(key):
            record = records.get(key)
            return bool(record and record.state in PERSON_STATES)

        numbers = list(dict.fromkeys(code.fiscal_number for _page, code in found))
        if len(numbers) > 1 and not by_person("fiscal_number"):
            add("several_qr", "error", {"numbers": numbers})
        if ignored and not found:
            add("qr_not_dgii", "warning", {"texts": ignored})
        if found:
            self._l10n_do_bill_qr_text_checks(add, found[0], records, by_person)
        return result

    def _l10n_do_bill_qr_text_checks(self, add, first, records, by_person):
        """R34: a text or layout value that differs from the QR code's."""
        qr_values = self._l10n_do_bill_qr_values(*first)
        rows = []
        for key in COMPARED_KEYS:
            qr_value = qr_values.get(key)
            record = records.get(key)
            if not qr_value or not record or by_person(key):
                continue
            printed = [
                other.get("value")
                for other in [
                    {"value": record.value, "source": record.source},
                    *(record.alternatives or []),
                ]
                if other.get("source") in ("text", "layout")
                and other.get("value")
                and other.get("value") != qr_value
            ]
            if printed:
                rows.append([key, qr_value, printed[0]])
        if rows:
            add("qr_text_mismatch", "error", {"fields": rows})
