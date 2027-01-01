from odoo import fields

from . import models
from . import wizard


def _post_init_hook(env):
    """R39: S3 is preset to "no_bill" at installation, recorded as the
    module's default with the installation time (no history line)."""
    companies = env["res.company"].search([])
    companies.filtered(lambda c: not c.l10n_do_ecf_imp_dgii_rejected_at).write(
        {"l10n_do_ecf_imp_dgii_rejected_at": fields.Datetime.now()}
    )
