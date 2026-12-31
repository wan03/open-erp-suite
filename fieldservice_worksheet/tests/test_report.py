# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import re

from odoo.tests import tagged

from .common import WorksheetCase


@tagged("post_install", "-at_install")
class TestReport(WorksheetCase):
    """Section F: the worksheet on OCA's order report."""

    def _html(self, order):
        html, _kind = (
            self.env["ir.actions.report"]
            .with_context(lang="es_DO")
            ._render_qweb_html("fieldservice.report_fsm_order", order.ids)
        )
        return html.decode()

    def _section(self, html):
        match = re.search(
            r'<div[^>]*id="fsm_worksheet_report"[^>]*>(.*?)id="fsm_worksheet_report_end"',
            html,
            re.S,
        )
        self.assertTrue(match, "the worksheet section is in the report")
        return match.group(1)

    def test_15_r27_report(self):
        """Test 15 (R27): the visible lines and their answers; a photo; «Sin
        respuesta»; a hidden question is not printed."""
        self.answer_o1(q1="yes", q2=245.5, q3="Dañado")
        self.add_photo()
        section = self._section(self._html(self.o1))
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", section))
        self.assertIn("Hoja de trabajo: Mantenimiento de aire acondicionado", text)
        self.assertIn("Inspección", text)
        self.assertRegex(text, r"¿El equipo enciende\? Sí")
        self.assertIn("245.5 psi", text)
        self.assertIn("Dañado", text)
        self.assertEqual(section.count("<img"), 1)
        self.assertRegex(text, r"Observaciones Sin respuesta")
        self.assertNotIn("Respondida por", text)
        self.assertNotIn(self.env.user.name, text)
        q3 = self.line(self.o1, "Estado del filtro")
        q3.value_option_id = self.option(q3, "Limpio")
        section = self._section(self._html(self.o1))
        self.assertNotIn("Foto del filtro dañado", section)
        self.assertNotIn("<img", section)

    def test_r27_order_without_worksheet(self):
        """R27: an order without a worksheet prints as before."""
        order = self.env["fsm.order"].create(
            {"name": "OS-0777", "location_id": self.loc_rosa.id}
        )
        html = self._html(order)
        self.assertIn("OS-0777", html)
        self.assertNotIn('id="fsm_worksheet_report"', html)
