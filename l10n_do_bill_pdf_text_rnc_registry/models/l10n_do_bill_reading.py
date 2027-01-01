from odoo import models

from odoo.addons.l10n_do_bill_pdf_text.const import SOURCE_ORDER


class L10nDoBillReading(models.Model):
    _inherit = "l10n_do_bill.reading"

    def _l10n_do_bill_registry_check(self, rnc):
        """Registry R12 for one number of the document."""
        return self.env["l10n_do_rnc.registry"].check(rnc)

    def _l10n_do_bill_merge(self, by_source, rates):
        """R30.1: a listed entry for the supplier RNC gives `supplier_name`
        its legal name, source `registry`, `medium`, with the list date. The
        RNC is the one the merge will choose: the first source that gives
        one (R17).

        TODO(.fleet/questions.md, question 3): by R17's order the printed
        name (`text`) stays current and the registry's is an alternative;
        test 33 reads as if the registry's were current."""
        rnc = next(
            (
                item["value"]
                for source in SOURCE_ORDER
                if source != "registry"
                for key, item in (by_source.get(source) or {}).items()
                if key == "supplier_rnc" and item.get("value")
            ),
            None,
        )
        check = self._l10n_do_bill_registry_check(rnc) if rnc else None
        if check and check["listed"] and check["entry"].legal_name:
            by_source = dict(by_source)
            by_source["registry"] = {
                **(by_source.get("registry") or {}),
                "supplier_name": {
                    "key": "supplier_name",
                    "value": check["entry"].legal_name,
                    "source": "registry",
                    "confidence": "medium",
                    "detail_code": "registry",
                    "detail_params": {
                        "date": check["list_date"].isoformat()
                        if check["list_date"]
                        else False
                    },
                },
            }
        return super()._l10n_do_bill_merge(by_source, rates)

    def _l10n_do_bill_rnc_passes(self, rnc):
        """R30.2: a number the registry lists passes the check digit
        (registry R11)."""
        return (
            super()._l10n_do_bill_rnc_passes(rnc)
            or self._l10n_do_bill_registry_check(rnc)["check_digit"] == "pass"
        )

    def _l10n_do_bill_registry_entry(self):
        """The listed registry entry of the document's supplier RNC, or an
        empty record."""
        self.ensure_one()
        rnc = self._l10n_do_bill_get("supplier_rnc")
        if not rnc:
            return self.env["l10n_do_rnc.entry"]
        check = self._l10n_do_bill_registry_check(rnc)
        return check["entry"] if check["listed"] else self.env["l10n_do_rnc.entry"]
