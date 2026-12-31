# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.tests import BaseCase, tagged

from ..models.secret_box import seal, unseal


@tagged("post_install", "-at_install")
class TestSecretBox(BaseCase):
    """Data, change requests: a waiting secret is encrypted."""

    VALUES = {"api_key": "clave-ficticia", "api_secret": "ñ-secreto-ficticio"}

    def test_round_trip(self):
        sealed = seal("database-secret", self.VALUES)
        self.assertNotIn("clave", sealed)
        self.assertEqual(unseal("database-secret", sealed), self.VALUES)
        self.assertNotEqual(sealed, seal("database-secret", self.VALUES))

    def test_altered_or_other_database(self):
        sealed = seal("database-secret", self.VALUES)
        middle = len(sealed) // 2
        other = "A" if sealed[middle] != "A" else "B"
        with self.assertRaises(ValueError):
            unseal("database-secret", sealed[:middle] + other + sealed[middle + 1 :])
        with self.assertRaises(ValueError):
            unseal("another-secret", sealed)
