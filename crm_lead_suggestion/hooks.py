# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).


def post_init_hook(env):
    """R120: the companies that exist at installation get the default fields to
    send and the default notice text, as new companies do."""
    companies = env["res.company"].with_context(active_test=False).search([])
    companies._lead_suggestion_set_defaults()
