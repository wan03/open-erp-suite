from .const import FISCAL_RECEIPT_ROUTE


def post_init_hook(env):
    """R10, R15, R27: set up the websites that exist when the module is installed."""
    websites = env["website"].search([])
    do_websites = websites.filtered(lambda w: w._l10n_do_ecf_ws_is_do())
    # R10: DO websites show prices with ITBIS.
    do_websites.write({"show_line_subtotals_tax_selection": "tax_included"})
    # R27: and ask for the terms at the payment step.
    do_websites._l10n_do_ecf_ws_activate_terms()
    # R15: every website gets its copy of the step, as Community does for new
    # websites. It only shows on e-CF websites (website._get_allowed_steps_domain).
    step = env.ref("l10n_do_ecf_website_sale.checkout_step_fiscal_receipt")
    for website in websites:
        if not website._get_checkout_step(FISCAL_RECEIPT_ROUTE):
            step.copy({"website_id": website.id, "is_published": True})


def uninstall_hook(env):
    env["website.checkout.step"].sudo().search(
        [("step_href", "=", FISCAL_RECEIPT_ROUTE)]
    ).unlink()
