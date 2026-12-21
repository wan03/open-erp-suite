# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
import re

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from ..bank_directory import BANK_DIRECTORY
from ..const import BANESCO_BIC_PREFIX, BANESCO_ROUTING, MODULE

ROUTING_RE = re.compile(r"^[0-9]{9}$")
LBTR_RE = re.compile(r"^[A-Z0-9]{1,12}$")
ROUTING_WEIGHTS = (3, 7, 1, 3, 7, 1, 3, 7, 1)


def is_valid_routing(value):
    """R6: 9 digits whose weighted sum (3, 7, 1, repeated) is a multiple of 10."""
    if not value or not ROUTING_RE.match(value):
        return False
    total = sum(w * int(d) for w, d in zip(ROUTING_WEIGHTS, value, strict=True))
    return total % 10 == 0


class ResBank(models.Model):
    _inherit = "res.bank"

    l10n_do_ach_routing = fields.Char(
        string="ACH Routing Number",
        index=True,
        help="Nine-digit code of the bank in the Dominican ACH network; the last "
        "digit is a check digit.",
    )
    l10n_do_lbtr_code = fields.Char(
        string="LBTR Code",
        index=True,
        help="Code of the institution for instant payments through the central "
        "bank's LBTR system (up to 12 letters and digits).",
    )

    @api.model
    def _l10n_do_upper_vals(self, vals):
        if vals.get("l10n_do_lbtr_code"):
            vals["l10n_do_lbtr_code"] = vals["l10n_do_lbtr_code"].upper()
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._l10n_do_upper_vals(vals)
        return super().create(vals_list)

    def write(self, vals):
        return super().write(self._l10n_do_upper_vals(vals))

    @api.constrains("l10n_do_ach_routing")
    def _check_l10n_do_ach_routing(self):
        for bank in self:
            routing = bank.l10n_do_ach_routing
            if routing and not is_valid_routing(routing):
                raise ValidationError(
                    self.env._(
                        "The ACH routing number %(routing)s of bank %(bank)s is not "
                        "valid: it must be 9 digits and its last digit must match "
                        "the check digit.",
                        routing=routing,
                        bank=bank.name,
                    )
                )

    @api.constrains("l10n_do_lbtr_code")
    def _check_l10n_do_lbtr_code(self):
        for bank in self:
            code = bank.l10n_do_lbtr_code
            if code and not LBTR_RE.match(code):
                raise ValidationError(
                    self.env._(
                        "The LBTR code %(code)s of bank %(bank)s is not valid: it "
                        "must be 1 to 12 letters (A-Z) and digits.",
                        code=code,
                        bank=bank.name,
                    )
                )

    def _l10n_do_is_banesco(self):
        """R10: Banesco Banco Múltiple (Dominican Republic), by routing number or
        BIC. False for an empty recordset."""
        if not self:
            return False
        self.ensure_one()
        return self.l10n_do_ach_routing == BANESCO_ROUTING or (
            (self.bic or "").upper().startswith(BANESCO_BIC_PREFIX)
        )

    @api.model
    def _l10n_do_load_bank_directory(self):
        """R8, R9: load the directory of Appendix A without duplicates.

        Each row is the bank of XML id ``bank_<key>``. When that bank does not
        exist yet, a Dominican (or country-less) bank whose BIC starts with the
        row's first 8 BIC characters is used. Empty fields of the bank are
        filled from the row; values already set are kept. Without a match a new
        bank is created. Running it again changes nothing.

        TODO (.fleet/questions.md, uninstall): a bank adopted here carries this
        module's XML id, so uninstalling the module deletes it like the banks
        the module created.
        """
        country = self.env.ref("base.do")
        Data = self.env["ir.model.data"].sudo()
        Bank = self.sudo().with_context(active_test=False)
        names = [f"bank_{row['key']}" for row in BANK_DIRECTORY]
        data_by_name = {
            data.name: data
            for data in Data.search([("module", "=", MODULE), ("name", "in", names)])
        }
        taken = Bank.browse(
            [d.res_id for d in data_by_name.values() if d.model == "res.bank"]
        ).exists()
        for row in BANK_DIRECTORY:
            name = f"bank_{row['key']}"
            data = data_by_name.get(name)
            bank = Bank.browse()
            if data and data.model == "res.bank":
                bank = Bank.browse(data.res_id).exists()
            if not bank and row["bic"]:
                bank = Bank.search(
                    [
                        ("bic", "=ilike", row["bic"][:8] + "%"),
                        ("country", "in", [country.id, False]),
                        ("id", "not in", taken.ids),
                    ],
                    order="id",
                    limit=1,
                )
            if bank:
                vals = {}
                for field_name, value in (
                    ("bic", row["bic"]),
                    ("l10n_do_ach_routing", row["routing"]),
                    ("l10n_do_lbtr_code", row["lbtr"]),
                    ("country", country.id),
                ):
                    if value and not bank[field_name]:
                        vals[field_name] = value
                if vals:
                    bank.write(vals)
            else:
                bank = Bank.create(
                    {
                        "name": row["name"],
                        "bic": row["bic"],
                        "l10n_do_ach_routing": row["routing"],
                        "l10n_do_lbtr_code": row["lbtr"],
                        "country": country.id,
                    }
                )
            taken |= bank
            if not data:
                Data.create(
                    {
                        "module": MODULE,
                        "name": name,
                        "model": "res.bank",
                        "res_id": bank.id,
                        "noupdate": True,
                    }
                )
            elif data.model != "res.bank" or data.res_id != bank.id:
                data.write({"model": "res.bank", "res_id": bank.id})
        return True
