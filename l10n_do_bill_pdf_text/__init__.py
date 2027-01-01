from . import models
from . import wizards


def _post_init_hook(env):
    """R43.1: the preset ITBIS rates for the companies that exist."""
    env["res.company"].search([])._l10n_do_bill_preset_rates()
