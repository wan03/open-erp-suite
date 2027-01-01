# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R7: a filed document's file is served only while its SHA-256 matches."""

from werkzeug.exceptions import Forbidden, NotFound

from odoo import http
from odoo.http import content_disposition, request


class FilingDownload(http.Controller):
    @http.route(
        "/l10n_do_payroll_tss/download/<int:output_id>",
        type="http",
        auth="user",
        methods=["GET"],
    )
    def download(self, output_id):
        output = request.env["l10n_do.payroll.filing.output"].browse(output_id)
        if not output.exists():
            raise NotFound()
        output.check_access("read")
        if not output._l10n_do_intact():
            raise Forbidden()
        content = output._l10n_do_bytes()
        return request.make_response(
            content,
            headers=[
                ("Content-Type", "application/octet-stream"),
                ("Content-Length", str(len(content))),
                ("Content-Disposition", content_disposition(output.name)),
            ],
        )
