# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from lxml import etree
from markupsafe import Markup

from odoo import api, models

from ..const import HONEYPOT_CLASS, HONEYPOT_FIELD, HONEYPOT_STYLE


def add_form_honeypot(html_fragment):
    """R78: give every website builder form a honeypot input.

    Like Community's form signature, it is added when the form is rendered, so
    it is in the HTML that bots read. A copy saved by the editor is replaced.
    """
    for form in html_fragment.iter("form"):
        if "/website/form/" not in form.attrib.get("action", ""):
            continue
        for old in form.xpath(f'.//*[contains(@class, "{HONEYPOT_CLASS}")]'):
            old.getparent().remove(old)
        wrapper = etree.Element(
            "div",
            {
                "class": HONEYPOT_CLASS,
                "style": HONEYPOT_STYLE,
                "aria-hidden": "true",
            },
        )
        etree.SubElement(
            wrapper,
            "input",
            {
                "type": "text",
                "name": HONEYPOT_FIELD,
                "value": "",
                "tabindex": "-1",
                "autocomplete": "off",
            },
        )
        form.append(wrapper)


class IrQweb(models.AbstractModel):
    _inherit = "ir.qweb"

    def _get_template(self, template):
        element, document, ref = super()._get_template(template)
        if self.env.context.get("website_id"):
            add_form_honeypot(element)
        return element, document, ref


class IrQwebFieldHtml(models.AbstractModel):
    _inherit = "ir.qweb.field.html"

    @api.model
    def value_to_html(self, value, options):
        res = super().value_to_html(value, options)
        if res and "<form" in res and "/website/form/" in res:
            # Parsed and serialised the way website's own override does it.
            body = etree.fromstring(f"<body>{res}</body>", etree.HTMLParser())[0]
            add_form_honeypot(body)
            res = Markup(etree.tostring(body, encoding="unicode", method="html")[6:-7])
        return res
