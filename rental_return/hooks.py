# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).


def post_init_hook(env):
    """R16, R26: reminder steps, charge products and rental zone for each
    company; then record the installation moment, so that rentals already
    overdue get no reminder email."""
    env["res.company"].search([])._rental_return_setup()
    env["sale.rental"]._rental_return_mark_installation()
