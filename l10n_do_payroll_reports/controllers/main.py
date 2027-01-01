# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section C: a report downloaded as a spreadsheet, by the person who ran it."""

from werkzeug.exceptions import NotFound

from odoo import http
from odoo.http import content_disposition, request

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class PayrollReportDownload(http.Controller):
    @http.route(
        "/l10n_do_payroll_reports/xlsx/<int:report_id>",
        type="http",
        auth="user",
        methods=["GET"],
    )
    def xlsx(self, report_id):
        report = request.env["l10n_do.payroll.report"].browse(report_id)
        if not report.exists():
            raise NotFound()
        report.check_access("read")
        content = report._l10n_do_xlsx()
        return request.make_response(
            content,
            headers=[
                ("Content-Type", XLSX),
                ("Content-Length", str(len(content))),
                (
                    "Content-Disposition",
                    content_disposition(report._l10n_do_file_name("xlsx")),
                ),
            ],
        )
