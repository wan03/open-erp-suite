from datetime import datetime

from odoo import models

from odoo.addons.l10n_do_dgii_formats.const import OWN_ID_TYPES_606
from odoo.addons.l10n_do_rnc_registry.models.l10n_do_rnc_registry import format_date
from odoo.addons.l10n_do_rnc_registry.tools.numbers import normalize

# R70: purchases from people who are not registered taxpayers.
UNREGISTERED_NCF_TYPES = ("11", "41")


class L10nDoDgiiReport(models.Model):
    _inherit = "l10n_do_dgii.report"

    def _generate(self):
        result = super()._generate()
        if self.format == "606":
            self._l10n_do_rnc_precheck()
        return result

    def _l10n_do_rnc_precheck(self):
        """R69-R78: supplier-status warnings from DGII's taxpayer list. Only
        warnings: the rows and the file are never changed (R69)."""
        self.ensure_one()
        Registry = self.env["l10n_do_rnc.registry"]
        state = Registry._get_state()
        findings = []
        if not state["loaded"]:
            findings.append(
                self._l10n_do_rnc_finding(
                    self.env._(
                        "supplier status not checked: the DGII taxpayer list has "
                        "never been imported"
                    )
                )
            )
            self.env["l10n_do_dgii.report.finding"].create(findings)
            return
        list_date = format_date(state["list_date"])
        if state["stale"]:
            findings.append(
                self._l10n_do_rnc_finding(
                    self.env._(
                        "supplier status checked against the DGII list of %(date)s, "
                        "older than %(days)s days",
                        date=list_date,
                        days=state["stale_days"],
                    )
                )
            )
        own = normalize(self.company_id.vat)
        rows = []
        for line in self.line_ids:
            ident = normalize(line.f606_01)
            ncf_type = (line.f606_04 or "")[1:3]
            if (
                line.kind not in ("first", "withholding")
                or line.f606_02 not in ("1", "2")
                or not ident
                or ident == own
                or ncf_type in UNREGISTERED_NCF_TYPES
                or ncf_type in OWN_ID_TYPES_606
            ):
                continue
            rows.append((line, ident, ncf_type))
        entries = Registry._lookup([ident for _line, ident, _type in rows])  # R76
        for line, ident, ncf_type in rows:
            message = self._l10n_do_rnc_row_message(
                Registry.check(ident, state=state, entries=entries),
                ncf_type,
                line.f606_06,
                list_date,
            )
            if message:
                findings.append(self._l10n_do_rnc_finding(message, line))
        if findings:
            self.env["l10n_do_dgii.report.finding"].create(findings)

    def _l10n_do_rnc_finding(self, message, line=None):
        move = line.move_id if line else False
        return {
            "report_id": self.id,
            "line_id": line.id if line else False,
            "severity": "warning",
            "field_name": "f606_01" if line else False,
            "message": message,
            "record_ref": f"account.move,{move.id}" if move else False,
        }

    def _l10n_do_rnc_row_message(self, check, ncf_type, document_date, list_date):
        """R71: the first warning that applies, or None."""
        entry = check["entry"]
        if not entry:
            if check["kind"] == "rnc":
                return self.env._(
                    "supplier RNC not in DGII's taxpayer list of %s", list_date
                )
            if check["kind"] == "cedula":
                return self.env._(
                    "supplier cédula not in DGII's taxpayer list of %(date)s; with "
                    "NCF type %(type)s the supplier should be a registered taxpayer",
                    date=list_date,
                    type=ncf_type,
                )
            return None
        if not entry.listed:
            return self.env._(
                "supplier no longer in DGII's list since %(date)s (last status "
                "%(status)s)",
                date=format_date(entry.unlisted_on),
                status=entry.status or "",
            )
        if entry.status_group == "active":
            return None
        message = self.env._(
            "supplier is %(status)s in DGII's taxpayer list of %(date)s",
            status=entry.status,
            date=list_date,
        )
        if entry.status == "CESE TEMPORAL":
            message += "; " + self.env._(
                "a taxpayer in temporary cessation may not issue NCF"
            )
        elif entry.status == "DADO DE BAJA":
            message += "; " + self.env._("a deregistered taxpayer may not issue NCF")
        try:
            doc_date = datetime.strptime(document_date or "", "%Y%m%d").date()
        except ValueError:
            doc_date = None
        if entry.status_since and doc_date and entry.status_since > doc_date:  # R68
            message += "; " + self.env._(
                "this status appeared in the list of %s, after the document's date",
                format_date(entry.status_since),
            )
        return message
