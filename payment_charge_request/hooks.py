# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).


def post_init_hook(env):
    """R60: the module's product is the charge product of every company."""
    product = env.ref("payment_charge_request.product_charge_advance")
    env["res.company"].with_context(active_test=False).search(
        [("charge_product_id", "=", False)]
    ).sudo().write({"charge_product_id": product.id})
