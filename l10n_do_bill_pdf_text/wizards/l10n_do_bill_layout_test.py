"""R29: the layout's Test dialog."""

from markupsafe import Markup

from odoo import api, fields, models

from ..const import KEY_TYPES
from ..tools import layouts, texts, values


class L10nDoBillLayoutTest(models.TransientModel):
    _name = "l10n_do_bill.layout.test"
    _description = "Test of a supplier layout"

    layout_id = fields.Many2one("l10n_do_bill.layout", required=True)
    reading_id = fields.Many2one(
        "l10n_do_bill.reading",
        string="Read document",
        domain="[('page_count', '>', 0)]",
    )
    result_html = fields.Html(
        string="Result", compute="_compute_result_html", sanitize=False
    )

    def _l10n_do_bill_results(self):
        """Per rule: key, value found (canonical), the line it is on, and the
        error when the rule failed."""
        self.ensure_one()
        reading = self.reading_id.sudo()
        if not reading:
            return []
        self.layout_id.check_access("read")
        self.reading_id.check_access("read")
        pages = reading._l10n_do_bill_pages()
        rules = self.layout_id._l10n_do_bill_rules()
        kinds = {rule["key"]: values.key_type(rule["key"], KEY_TYPES) for rule in rules}
        found, errors = layouts.apply_rules(rules, pages, kinds)
        failed = {key: (captured, error) for key, captured, error in errors}
        rows = []
        for rule in rules:
            key = rule["key"]
            value, _confidence, line = found.get(key, (None, None, None))
            rows.append(
                {
                    "key": key,
                    "value": value,
                    "line": line[2] if line else None,
                    "error": failed.get(key),
                }
            )
        return rows

    @api.depends("layout_id", "reading_id")
    @api.depends_context("lang")
    def _compute_result_html(self):
        for wizard in self:
            rows = wizard._l10n_do_bill_results()
            if not wizard.reading_id:
                wizard.result_html = False
                continue
            env = wizard.env
            body = Markup()
            for row in rows:
                kind = values.key_type(row["key"], KEY_TYPES)
                if row["error"]:
                    captured, error = row["error"]
                    found = texts.layout_error(env, captured, error)
                else:
                    found = (
                        values.display(kind, row["value"])
                        if row["value"]
                        else env._("Nothing found")
                    )
                body += Markup("<tr><td>%s</td><td>%s</td><td>%s</td></tr>") % (
                    texts.value_label(env, row["key"]),
                    found,
                    row["line"] or "",
                )
            head = Markup("<tr><th>%s</th><th>%s</th><th>%s</th></tr>") % (
                env._("Value"),
                env._("Found"),
                env._("Line"),
            )
            wizard.result_html = Markup(
                '<table class="table table-sm"><thead>%s</thead><tbody>%s</tbody>'
                "</table>"
            ) % (head, body)
