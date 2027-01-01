# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models

MARK = "X-Sign-Workflow"
STATUS = "X-Sign-Workflow-Status"


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    @classmethod
    def _post_dispatch(cls, response):
        """R100, R94, R95: headers and status of the signer routes and the check
        page, applied once the route ran so that what it recorded is kept."""
        super()._post_dispatch(response)
        if not response.headers.get(MARK):
            return
        status = response.headers.get(STATUS)
        response.headers.remove(MARK)
        if status:
            response.headers.remove(STATUS)
            response.status_code = int(status)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
