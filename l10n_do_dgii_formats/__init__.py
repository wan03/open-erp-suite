from . import models


def _post_init_hook(env):
    """Appendix C: preset the DGII fields of the taxes of existing Dominican
    companies (new charts get them from the chart template). Issue #163: their
    bank and cash payment method lines name an outstanding account."""
    companies = env["res.company"].search([("chart_template", "=", "do")])
    for company in companies:
        env["account.tax"]._l10n_do_dgii_apply_presets(company)
    env["account.journal"]._l10n_do_dgii_set_outstanding_accounts(companies)
