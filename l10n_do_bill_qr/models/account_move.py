from odoo import models

from ..tools import qr

IMAGE_FILE_TYPE = "l10n_do_image"


class AccountMove(models.Model):
    _inherit = "account.move"

    def _get_import_file_type(self, file_data):
        # EXTENDS account (R7.3): photos of printed e-CF are a file type of
        # their own, decoded on an existing bill by the reading decoder.
        file_type = super()._get_import_file_type(file_data)
        if not file_type and qr.image_kind(file_data.get("raw") or b""):
            return IMAGE_FILE_TYPE
        return file_type

    def _get_edi_decoder(self, file_data, new=False):
        # EXTENDS l10n_do_bill_pdf_text (R7.3): priority 25, as for PDF files.
        if (
            not new
            and file_data.get("import_file_type") == IMAGE_FILE_TYPE
            and self.move_type in ("in_invoice", "in_refund", "in_receipt")
            and self.company_id._l10n_do_bill_qr_active()
            and file_data.get("attachment")
        ):
            return {"priority": 25, "decoder": self._l10n_do_bill_decode}
        return super()._get_edi_decoder(file_data, new)
