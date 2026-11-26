from . import models


def _post_init_hook(env):
    """Appendix C: preset the DGII fields of the taxes of existing Dominican
    companies (new charts get them from the chart template)."""
    for company in env["res.company"].search([("chart_template", "=", "do")]):
        env["account.tax"]._l10n_do_dgii_apply_presets(company)
