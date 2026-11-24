from odoo import api, fields, models
from odoo.exceptions import ValidationError


class UomUom(models.Model):
    _inherit = "uom.uom"

    l10n_do_ecf_unit_code = fields.Integer(
        string="DGII unit code",
        help="Code of DGII's unit table (1-62) written as UnidadMedida on e-CF lines.",
    )

    @api.constrains("l10n_do_ecf_unit_code")
    def _check_l10n_do_ecf_unit_code(self):
        for uom in self:
            if uom.l10n_do_ecf_unit_code and not 1 <= uom.l10n_do_ecf_unit_code <= 62:
                raise ValidationError(self.env._("DGII unit codes go from 1 to 62."))
