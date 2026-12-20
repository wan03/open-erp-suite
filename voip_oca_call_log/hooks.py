# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).


def uninstall_hook(env):
    """Give voip_oca back its own access line on calls."""
    access = env.ref("voip_oca.access_voip_call", raise_if_not_found=False)
    if access:
        access.sudo().active = True
