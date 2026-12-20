"""Issue #163: on upgrade, the bank and cash payment method lines of Dominican
companies that name no outstanding account get the company's Outstanding Receipts
or Outstanding Payments account, so that their payments are booked when they are
made (R36), also once OCA's account_payment_batch_oca is installed."""

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    companies = env["res.company"].search([("chart_template", "=", "do")])
    env["account.journal"]._l10n_do_dgii_set_outstanding_accounts(companies)
