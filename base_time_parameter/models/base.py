# Author Copyright (C) 2022 Nimarosa (Nicolas Rodriguez) (<nicolasrsande@gmail.com>).
# Author Copyright (C) 2022 Appstogrow (Henrik Norlin) (henrik@appstogrow.co).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

import datetime

from odoo import models


class Base(models.AbstractModel):
    _inherit = "base"

    def get_time_parameter(self, code, date=None, raise_if_not_found=True, get="value"):
        if type(date) is str:
            # Get the date/datetime from a field on the record
            date = getattr(self, date)
        if type(date) is datetime.datetime:
            date = date.date()
        assert type(date) is datetime.date or date is None, "Wrong date"

        # The record's own company decides which company's value applies.
        company = self.env.company
        company_field = self._fields.get("company_id")
        if (
            len(self) == 1
            and company_field
            and company_field.comodel_name == "res.company"
            and self.company_id
        ):
            company = self.company_id
        return self.env["base.time.parameter"]._get_from_model_code_date(
            self._name,
            code,
            date,
            raise_if_not_found=raise_if_not_found,
            get=get,
            company=company,
        )
