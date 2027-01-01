# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.tests import HttpCase, tagged

from .common import ContentSearchCase


@tagged("post_install", "-at_install")
class TestContentSearchTour(HttpCase, ContentSearchCase):
    """Issue #300 and survey T6, in a real browser: the search view."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["web", "dms", "dms_file_search"], ["es_DO"], overwrite=True
        )
        cls.ana.lang = "es_DO"

    def test_search_view(self):
        """Ana finds her contract by its text, sees the unread files listed
        as not indexed, filters them out, and never sees the management
        files."""
        self.start_tour(
            "/odoo/action-dms.action_dms_file?view_type=list",
            "dms_file_search_tour",
            login="ana_prueba",
        )
