# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""A record's folder follows the record's access (issue #309, survey T5).

`dms` grants access to folders and files kept in the database or the
filestore through its access groups only. A folder made for a record (a
contact, an invoice, a project) would then show the record's files to a
member of the group who cannot open the record itself. Here every DMS
permission (read, create, write, delete) also needs read access to the
record a folder or one of its parent folders is linked to.

A folder whose record was deleted stays, with its files: no one can open
that record any more, so only DMS managers in the folder's access groups
still see it (implementer's choice, asked on the issue).
"""

from odoo import api, models
from odoo.fields import Domain

# Set while checking access to the linked records, so that a folder linked to
# a DMS record does not check its own access again.
_GUARD = "dms_field_record_check"


class DmsSecurityMixin(models.AbstractModel):
    _inherit = "dms.security.mixin"

    @api.model
    def _get_permission_domain(self, operator, value, operation):
        result = super()._get_permission_domain(operator, value, operation)
        _self = self.sudo(False) if self.env.su else self
        if _self.env.su or _self.env.context.get(_GUARD):
            return result
        hidden = _self._get_directories_of_hidden_records()
        if not hidden:
            return result
        field = "id" if self._name == "dms.directory" else self._directory_field
        visible = Domain(field, "not in", hidden)
        return result & visible if operator == "in" else result | ~visible

    @api.model
    def _get_directories_of_hidden_records(self):
        """Ids of the folders, and their subfolders, linked to a record the
        current user cannot open."""
        user_env = self.env(context=dict(self.env.context, **{_GUARD: True}))
        directories = (
            self.env["dms.directory"].sudo().with_context(active_test=False)
        )
        linked = directories._read_group(
            [("res_model", "!=", False), ("res_id", "!=", False)],
            ["res_model"],
            ["res_id:array_agg"],
        )
        is_manager = user_env.user.has_group("dms.group_dms_manager")
        hidden_domains = []
        for res_model, res_ids in linked:
            ids = {res_id for res_id in res_ids if res_id}
            hidden = ids
            if res_model in user_env:
                model = user_env[res_model]
                if model.has_access("read"):
                    existing = model.browse(ids).exists()
                    hidden = ids - set(existing._filtered_access("read").ids)
                    if is_manager:
                        hidden -= ids - set(existing.ids)
            elif is_manager:
                hidden = set()
            if hidden:
                hidden_domains.append(
                    Domain("res_model", "=", res_model)
                    & Domain("res_id", "in", list(hidden))
                )
        if not hidden_domains:
            return []
        roots = directories.search(Domain.OR(hidden_domains))
        return directories.search([("id", "child_of", roots.ids)]).ids
