"""specs/l10n_do_ecf_revocation.md RV27: on upgrade, the trusted roots added before
the revocation checks get the sources of their own distribution points (RV5.1),
with a download requested. Responses received before the upgrade are not
re-checked: they have no revocation results, so RV17 never selects them."""

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    roots = env["l10n_do_ecf.trusted.root"].with_context(active_test=False).search([])
    roots._l10n_do_ecf_create_root_sources()
