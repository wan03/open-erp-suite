# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""R54-R62: the employee's own payslips in the portal.

Every page reads through `hr.payslip._payroll_portal_visible`, the one place
that decides what a user may see; anything else answers 404 (R59). Payslips
have no access tokens and no share links (R60): the routes need a logged-in
user and ignore any token they are given."""

from datetime import date

from odoo.http import content_disposition, request, route

from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.addons.portal.controllers.portal import pager as portal_pager

PER_PAGE = 20
# Ids of PostgreSQL's integer columns; anything else is no payslip.
MAX_ID = 2**31 - 1


class PayrollPortal(CustomerPortal):
    def _prepare_home_portal_values(self, counters):
        """R55: the home card, for users linked to an employee record, with
        the number of payslips they can see."""
        values = super()._prepare_home_portal_values(counters)
        if not counters:
            Payslip = request.env["hr.payslip"]
            user = request.env.user
            if Payslip._payroll_portal_employees(user):
                values["payroll_portal_card"] = True
                values["payroll_portal_count"] = Payslip.sudo().search_count(
                    Payslip._payroll_portal_scope(user)[0]
                )
        return values

    # Helpers ------------------------------------------------------------

    @staticmethod
    def _payroll_portal_period(slip):
        """R55: `dd/mm/aaaa – dd/mm/aaaa`."""
        start = slip.date_from.strftime("%d/%m/%Y")
        end = slip.date_to.strftime("%d/%m/%Y")
        return f"{start} – {end}"

    def _payroll_portal_row(self, slip):
        """What a page shows of a payslip: never an amount (R55)."""
        if slip.credit_note:
            kind = request.env._("Refund")
        else:
            kind = request.env._("Payslip")
        return {
            "id": slip.id,
            "number": slip.number or slip.name or "",
            "period": self._payroll_portal_period(slip),
            "company": slip.company_id.name or "",
            "kind": kind,
            "paid": slip.paid,
            "url": f"/my/payslips/{slip.id}",
        }

    def _payroll_portal_get(self, payslip_id):
        """R59: the payslip, when the user may see it; else the same 404,
        whether it exists or not."""
        if not 0 < payslip_id <= MAX_ID:
            raise request.not_found()
        slip = request.env["hr.payslip"]._payroll_portal_visible(
            request.env.user, [("id", "=", payslip_id)], limit=1
        )
        if not slip:
            raise request.not_found()
        return slip

    @staticmethod
    def _payroll_portal_year(year):
        try:
            year = int(year)
        except (TypeError, ValueError):
            return None
        return year if 1900 <= year <= 9999 else None

    # Pages --------------------------------------------------------------

    @route(
        ["/my/payslips", "/my/payslips/page/<int:page>"],
        type="http",
        auth="user",
        website=True,
    )
    def portal_my_payslips(self, page=1, year=None, **kw):
        """R55, R68, R71: the list, newest period first, 20 per page,
        filterable by year; the notices of hidden former-employee records."""
        Payslip = request.env["hr.payslip"]
        user = request.env.user
        scope, notices = Payslip._payroll_portal_scope(user)
        Sudo = Payslip.sudo()
        years = sorted(
            {
                group[0].year
                for group in Sudo._read_group(scope, ["date_from:year"])
                if group[0]
            },
            reverse=True,
        )
        companies = Sudo._read_group(scope, ["company_id"])
        year = self._payroll_portal_year(year)
        domain = list(scope)
        if year:
            domain += [
                ("date_from", ">=", date(year, 1, 1)),
                ("date_from", "<=", date(year, 12, 31)),
            ]
        total = Sudo.search_count(domain)
        pager = portal_pager(
            url="/my/payslips",
            url_args={"year": year} if year else {},
            total=total,
            page=page,
            step=PER_PAGE,
        )
        slips = Sudo.search(
            domain,
            order="date_from desc, id desc",
            limit=PER_PAGE,
            offset=pager["offset"],
        )
        values = self._prepare_portal_layout_values()
        values.update(
            {
                "page_name": "payslips",
                "default_url": "/my/payslips",
                "pager": pager,
                "rows": [self._payroll_portal_row(slip) for slip in slips],
                "years": years,
                "year": year,
                "show_company": len(companies) > 1,
                "notices": notices,
            }
        )
        return request.render("payroll_portal.portal_my_payslips", values)

    @route("/my/payslips/<int:payslip_id>", type="http", auth="user", website=True)
    def portal_my_payslip(self, payslip_id, **kw):
        """R57: the payslip, the link to its refund or to the payslip it
        refunds, and its PDF with a download button."""
        slip = self._payroll_portal_get(payslip_id)
        Payslip = request.env["hr.payslip"]
        user = request.env.user
        related = None
        if slip.credit_note:
            original = Payslip._payroll_portal_visible(
                user, [("refunded_id", "=", slip.id)], limit=1
            )
            if original:
                related = ("refund_of", self._payroll_portal_row(original))
        elif slip.refunded_id:
            refund = Payslip._payroll_portal_visible(
                user, [("id", "=", slip.refunded_id.id)], limit=1
            )
            if refund:
                related = ("refunded_by", self._payroll_portal_row(refund))
        companies = Payslip.sudo()._read_group(
            Payslip._payroll_portal_scope(user)[0], ["company_id"]
        )
        values = self._prepare_portal_layout_values()
        values.update(
            {
                "page_name": "payslip",
                "row": self._payroll_portal_row(slip),
                "related": related,
                "show_company": len(companies) > 1,
                "pdf_url": f"/my/payslips/{slip.id}/pdf",
            }
        )
        return request.render("payroll_portal.portal_my_payslip", values)

    @route(
        "/my/payslips/<int:payslip_id>/pdf", type="http", auth="user", website=True
    )
    def portal_my_payslip_pdf(self, payslip_id, download=None, **kw):
        """R58, R63: the company's report for this one payslip, rendered with
        elevated rights, never stored, never cached."""
        slip = self._payroll_portal_get(payslip_id)
        report = slip.company_id._payroll_portal_report()
        content, _kind = (
            request.env["ir.actions.report"]
            .sudo()
            .with_company(slip.company_id)
            .with_context(report_pdf_no_attachment=True)
            ._render_qweb_pdf(report, [slip.id])
        )
        if isinstance(content, str):
            content = content.encode()
        slip._payroll_portal_mark_viewed()
        number = (slip.number or str(slip.id)).replace("/", "-")
        filename = request.env._("Payslip %(number)s.pdf", number=number)
        disposition = "attachment" if download else "inline"
        headers = [
            ("Content-Type", "application/pdf"),
            ("Content-Length", len(content)),
            ("Content-Disposition", content_disposition(filename, disposition)),
            ("Cache-Control", "no-store"),
            ("X-Content-Type-Options", "nosniff"),
        ]
        return request.make_response(content, headers=headers)
