from . import controllers
from . import models
from . import wizard


def _post_init_hook(env):
    """R36: fill the tax mapping of the companies that have l10n_do taxes."""
    companies = env["res.company"].search([("chart_template", "=", "do")])
    env["l10n_do_ecf.received.tax_map"]._fill_defaults(companies)
