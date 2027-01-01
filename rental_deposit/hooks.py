# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).


def post_init_hook(env):
    """R89, R97: the deposit sequence and the deposit product of each
    company."""
    env["res.company"].search([])._rental_deposit_setup()
