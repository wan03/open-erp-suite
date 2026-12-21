# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).


def post_init_hook(env):
    """R31: compute the check of every posted vendor bill, silently."""
    moves = (
        env["account.move"]
        .sudo()
        .with_context(active_test=False)
        .search([("move_type", "=", "in_invoice"), ("state", "=", "posted")])
    )
    moves._receipt_recheck(notify=False)
