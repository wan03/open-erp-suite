# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).


def uninstall_hook(env):
    """Give voip_oca back its own access line on calls."""
    access = env.ref("voip_oca.access_voip_call", raise_if_not_found=False)
    if access:
        access.sudo().active = True
