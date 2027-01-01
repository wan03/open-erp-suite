from odoo import models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    def action_l10n_do_bill_settings(self):
        """R3: the settings of vendor bill reading."""
        return self.env["ir.actions.act_window"]._for_xml_id(
            "l10n_do_bill_pdf_text.action_l10n_do_bill_settings"
        )
