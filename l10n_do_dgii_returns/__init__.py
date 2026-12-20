from . import models


def _post_init_hook(env):
    """R70: preset the taxes of existing Dominican companies (charts loaded later
    get the presets from the chart template)."""
    for company in env["res.company"].search([("chart_template", "=", "do")]):
        env["account.tax"]._l10n_do_dgii_returns_apply_presets(company)
