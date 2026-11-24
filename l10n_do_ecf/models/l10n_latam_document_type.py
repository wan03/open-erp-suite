from odoo import models
from odoo.exceptions import UserError

from ..const import ECF_TYPES, ENCF_RE


class L10nLatamDocumentType(models.Model):
    _inherit = "l10n_latam.document.type"

    def _l10n_do_ecf_is_ecf(self):
        self.ensure_one()
        return self.country_id.code == "DO" and self.code in ECF_TYPES

    def _format_document_number(self, document_number):
        # EXTENDS l10n_latam_invoice_document (R16)
        self.ensure_one()
        if not self._l10n_do_ecf_is_ecf() or not document_number:
            return super()._format_document_number(document_number)
        number = document_number.strip().upper()
        if not ENCF_RE.match(number) or number[1:3] != self.code:
            raise UserError(
                self.env._(
                    "%(number)s is not a valid e-NCF of type %(type)s.",
                    number=document_number,
                    type=self.code,
                )
            )
        return number
