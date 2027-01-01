from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ResCompany(models.Model):
    _inherit = "res.company"

    # R2.2 (our design)
    l10n_do_bill_qr_enabled = fields.Boolean(
        string="Read the QR code of printed e-CF",
        help="The QR code of e-CF printouts, in PDF files and in photos, is searched "
        "on this server; DGII's own code gives the values it holds.",
    )

    @api.constrains("l10n_do_bill_qr_enabled", "l10n_do_bill_enabled")
    def _check_l10n_do_bill_qr_needs_pdf(self):
        """R2.2: switch 2 requires switch 1."""
        for company in self:
            if company.l10n_do_bill_qr_enabled and not company.l10n_do_bill_enabled:
                raise ValidationError(
                    self.env._("Turn on reading vendor bills from PDF files first.")
                )

    def write(self, vals):
        # R2.2: turning switch 1 off turns switch 2 off with it.
        if "l10n_do_bill_enabled" in vals and not vals["l10n_do_bill_enabled"]:
            vals = dict(vals, l10n_do_bill_qr_enabled=False)
        return super().write(vals)

    def _l10n_do_bill_manager_fields(self):
        return (*super()._l10n_do_bill_manager_fields(), "l10n_do_bill_qr_enabled")

    def _l10n_do_bill_qr_active(self):
        """R2.2: switch 2 of the company (switch 1 is on, by the constraint)."""
        self.ensure_one()
        return bool(self._l10n_do_bill_active() and self.l10n_do_bill_qr_enabled)
