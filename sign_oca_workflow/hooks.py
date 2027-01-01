# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).


def post_init_hook(env):
    """R30, R110, R91: texts for every company, and the completion e-mail of R91
    on. Requests already sent keep workflow_enabled False (R2)."""
    companies = env["res.company"].with_context(active_test=False).search([])
    companies._sign_workflow_install_texts()
    companies.write({"sign_oca_send_sign_request_copy": True})
