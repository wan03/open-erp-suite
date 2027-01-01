# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The dated figures of profit sharing (R54, R55, R59 of
specs/l10n_do_payroll_filings.md), shipped with no company and loaded as the
payroll loads its own (H3 R17): a figure or version that exists is never
changed."""

import logging

from odoo import api, fields, models

from odoo.addons.l10n_do_payroll.models.figure import LOADING

_logger = logging.getLogger(__name__)

LABOUR_CODE = "CT art. 223"
# code -> (name, type, [(start, value, source)])
FIGURES = {
    "DO_BONIF_PORCENTAJE": (
        "Participación en los beneficios: porcentaje del beneficio neto",
        "float",
        [("1992-05-29", 10.0, LABOUR_CODE)],
    ),
    "DO_BONIF_DIAS_MENOS_3": (
        "Participación en los beneficios: días con menos de 3 años de servicio",
        "float",
        [("1992-05-29", 45.0, LABOUR_CODE)],
    ),
    "DO_BONIF_DIAS_3_O_MAS": (
        "Participación en los beneficios: días con 3 años o más de servicio",
        "float",
        [("1992-05-29", 60.0, LABOUR_CODE)],
    ),
    "DO_INFOTEP_BONIF": (
        "INFOTEP, retención al trabajador sobre bonificaciones (%)",
        "float",
        [("1980-01-01", 0.50, "Ley 116-80 art. 24 b")],
    ),
}


class BaseTimeParameter(models.Model):
    _inherit = "base.time.parameter"

    @api.model
    def _l10n_do_profit_sharing_load_figures(self):
        """Add the figures of R54, R55 and R59 that are missing."""
        Version = self.env["base.time.parameter.version"].with_context(
            **{LOADING: True}
        )
        country = self.env.ref("base.do")
        for code, (name, value_type, versions) in FIGURES.items():
            parameter = self.with_context(active_test=False).search(
                [("code", "=", code), ("company_id", "=", False)], limit=1
            )
            if not parameter:
                parameter = self.create(
                    {
                        "name": name,
                        "code": code,
                        "type": value_type,
                        "company_id": False,
                        "country_id": country.id,
                        "l10n_do_figure": True,
                    }
                )
            for start, value, source in versions:
                existing = parameter.version_ids.filtered(
                    lambda v, start=start: v.date_from == fields.Date.to_date(start)
                )
                if existing:
                    if not existing.l10n_do_shipped:
                        _logger.warning(
                            "Figure %s: a version from %s entered by a user is kept; "
                            "the shipped one was not loaded.",
                            code,
                            start,
                        )
                    continue
                Version.create(
                    {
                        "parameter_id": parameter.id,
                        "date_from": start,
                        "value": parameter._l10n_do_format_value(value),
                        "l10n_do_state": "oficial",
                        "l10n_do_source": source,
                        "l10n_do_shipped": True,
                    }
                )
