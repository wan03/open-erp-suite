# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.base.tests.common import BaseCommon


@tagged("post_install", "-at_install")
class TestStorageModels(BaseCommon):
    """Issue #309: the check of a storage's models only concerns storages
    limited to some models. Before, a storage without models could not
    change its save type or its models once it had an ordinary folder, which
    broke the DMS migration of files between storages."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.storage = cls.env["dms.storage"].create(
            {"name": "Archivo general", "save_type": "database"}
        )
        cls.env["dms.directory"].create(
            {
                "name": "Carpeta general",
                "storage_id": cls.storage.id,
                "is_root_directory": True,
            }
        )

    def test_change_save_type(self):
        """A storage with ordinary folders moves to the filestore."""
        self.storage.save_type = "file"
        self.assertEqual(self.storage.save_type, "file")

    def test_limited_storage_still_checked(self):
        """A storage limited to contacts still refuses a folder of another
        model, and ordinary folders."""
        storage = self.env["dms.storage"].create(
            {
                "name": "Solo contactos",
                "save_type": "database",
                "model_ids": [(6, 0, self.env.ref("base.model_res_partner").ids)],
            }
        )
        user = self.env.ref("base.user_admin")
        self.env["dms.directory"].create(
            {
                "name": "Usuario",
                "storage_id": storage.id,
                "is_root_directory": True,
                "res_model": "res.users",
                "res_id": user.id,
            }
        )
        with self.assertRaises(ValidationError):
            storage.save_type = "file"
        with self.assertRaises(ValidationError):
            self.storage.model_ids = self.env.ref("base.model_res_partner")
