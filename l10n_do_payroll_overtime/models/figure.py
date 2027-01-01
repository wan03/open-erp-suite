# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The numbers of the law that the hours sheets use, as dated figures of
``l10n_do_payroll`` (R39 of specs/l10n_do_payroll_statutory_pay.md): a change
in the law is a new version of a figure, with its source, and not a new
program."""

import logging

from odoo import api, fields, models

from odoo.addons.l10n_do_payroll.models.figure import LOADING

_logger = logging.getLogger(__name__)

CT = "Código de Trabajo (Ley 16-92)"


def _official(value, source):
    return {
        "date_from": "2025-01-01",
        "value": value,
        "state": "oficial",
        "source": source,
        "review": False,
    }


# R39: code -> (name, type, versions), as l10n_do_payroll's own figures.
FIGURES = {
    "DO_HEX_RECARGO": (
        "Aumento por horas extraordinarias (%)",
        "float",
        [_official(35.0, CT + ", art. 203, ordinal 1")],
    ),
    "DO_HEX_RECARGO_ALTO": (
        "Aumento por horas extraordinarias sobre el umbral (%)",
        "float",
        [_official(100.0, CT + ", art. 203, ordinal 2")],
    ),
    "DO_HEX_UMBRAL_ALTO": (
        "Horas semanales desde las que rige el aumento mayor",
        "float",
        [_official(68.0, CT + ", art. 203, ordinal 2")],
    ),
    "DO_NOCT_RECARGO": (
        "Aumento por trabajo nocturno (%)",
        "float",
        [_official(15.0, CT + ", art. 204")],
    ),
    "DO_NOCHE_INICIO": (
        "Inicio del período nocturno (hora del día)",
        "float",
        [_official(21.0, CT + ", art. 149")],
    ),
    "DO_NOCHE_FIN": (
        "Fin del período nocturno (hora del día)",
        "float",
        [_official(7.0, CT + ", art. 149")],
    ),
    "DO_NOCT_JORNADA_HORAS": (
        "Horas nocturnas que hacen nocturna una jornada (D15)",
        "float",
        [_official(3.0, CT + ", art. 149")],
    ),
    "DO_DESCANSO_SEMANAL_HORAS": (
        "Duración del descanso semanal (horas)",
        "float",
        [_official(36.0, CT + ", arts. 163 y 164")],
    ),
    "DO_HEX_TOPE_TRIMESTRE": (
        "Tope de horas extraordinarias por trimestre",
        "float",
        [_official(80.0, CT + ", art. 155")],
    ),
}
# The figures a week is classified with (engine.Rules), read on its Monday.
WEEK_FIGURES = {
    "night_from": "DO_NOCHE_INICIO",
    "night_to": "DO_NOCHE_FIN",
    "night_shift": "DO_NOCT_JORNADA_HORAS",
    "weekly_rest": "DO_DESCANSO_SEMANAL_HORAS",
    "high_tier_from": "DO_HEX_UMBRAL_ALTO",
}


class BaseTimeParameter(models.Model):
    _inherit = "base.time.parameter"

    @api.model
    def _l10n_do_load_overtime_figures(self):
        """Add the figures of R39 that are missing, as l10n_do_payroll adds its
        own: a version that exists on a shipped start date is never changed."""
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
            for data in versions:
                existing = parameter.version_ids.filtered(
                    lambda v, data=data: v.date_from
                    == fields.Date.to_date(data["date_from"])
                )
                if existing:
                    if not existing.l10n_do_shipped:
                        _logger.warning(
                            "Figure %s: a version from %s entered by a user is kept; "
                            "the shipped one was not loaded.",
                            code,
                            data["date_from"],
                        )
                    continue
                Version.create(
                    {
                        "parameter_id": parameter.id,
                        "date_from": data["date_from"],
                        "value": parameter._l10n_do_format_value(data["value"]),
                        "l10n_do_state": data["state"],
                        "l10n_do_source": data["source"],
                        "l10n_do_review_date": data["review"],
                        "l10n_do_shipped": True,
                    }
                )
