# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).


def post_init_hook(env):
    """R15: existing types keep listing the same slots after install, so their
    minimum notice starts as their change deadline."""
    env.cr.execute(
        "UPDATE resource_booking_type SET booking_notice = modifications_deadline"
    )
    env["resource.booking.type"].invalidate_model(["booking_notice"])
