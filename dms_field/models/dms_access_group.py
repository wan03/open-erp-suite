# Copyright 2024 Tecnativa - Víctor Martínez
# Copyright 2025 Simone Rubino - PyTech
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl).

from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools import SQL


class DmsAccessGroups(models.Model):
    _inherit = "dms.access.group"

    dms_field_ref = fields.Reference(
        selection="_selection_reference_value",
        string="DMS field reference",
    )
    company_id = fields.Many2one(
        compute="_compute_company_id",
        comodel_name="res.company",
        store=True,
    )

    # A group made for a record is named after it and counts its folders:
    # the rule `rule_dms_access_group_record` shows it only to the users who
    # may see the record's folder (issue #323).
    dms_field_record_readable = fields.Boolean(
        string="Linked record readable",
        compute="_compute_dms_field_record_readable",
        search="_search_dms_field_record_readable",
        help="The current user may open the record this group was made for, "
        "or the group was made for no record.",
    )

    def _compute_dms_field_record_readable(self):
        hidden = set(self._get_groups_of_hidden_records())
        for item in self:
            item.dms_field_record_readable = item.id not in hidden

    @api.model
    def _search_dms_field_record_readable(self, operator, value):
        if operator not in ("=", "!="):
            return NotImplemented
        hidden = self._get_groups_of_hidden_records()
        if (operator == "=") == bool(value):
            return Domain("id", "not in", hidden)
        return Domain("id", "in", hidden)

    @api.model
    def _get_groups_of_hidden_records(self):
        """Ids of the groups made for a record the current user cannot
        open. The same records hide their folders (see
        `dms.security.mixin._get_directories_of_hidden_records`): a group
        whose record was deleted is left to DMS managers.

        Record rules resolve this field on a superuser copy of the model,
        so the check is made for the user of the environment, as `dms`
        does for its permission fields."""
        user_groups = self.sudo(False) if self.env.su else self
        user_groups.flush_model(["dms_field_ref"])
        rows = user_groups.env.execute_query(
            SQL(
                "SELECT id, dms_field_ref FROM %s WHERE dms_field_ref IS NOT NULL",
                SQL.identifier(user_groups._table),
            )
        )
        groups_by_model = defaultdict(dict)
        for group_id, reference in rows:
            res_model, __, res_id = reference.partition(",")
            if res_id.isdigit():
                groups_by_model[res_model][int(res_id)] = group_id
        is_manager = user_groups.env.user.has_group("dms.group_dms_manager")
        hidden = []
        for res_model, group_of_record in groups_by_model.items():
            ids = set(group_of_record)
            hidden_ids = ids
            if res_model in user_groups.env:
                model = user_groups.env[res_model]
                if model.has_access("read"):
                    existing = model.browse(ids).exists()
                    hidden_ids = ids - set(existing._filtered_access("read").ids)
                    if is_manager:
                        hidden_ids -= ids - set(existing.ids)
            elif is_manager:
                hidden_ids = set()
            hidden += [group_of_record[res_id] for res_id in hidden_ids]
        return hidden

    @api.model
    def _selection_reference_value(self):
        models = (
            self.env["ir.model"]
            .sudo()
            .search([("transient", "=", False)], order="name asc")
        )
        return [(model.model, model.name) for model in models]

    @api.depends("dms_field_ref")
    def _compute_company_id(self):
        self.company_id = False
        for item in self.filtered("dms_field_ref"):
            item.company_id = (
                item.dms_field_ref.company_id
                if "company_id" in item.dms_field_ref._fields
                else False
            )

    def _get_domain_for_item_from_dms_field_ref(self, record):
        return [
            ("dms_field_ref", "=", f"{record._name},{record.id}"),
        ]

    def _get_item_from_dms_field_ref(self, record):
        return self.env["dms.access.group"].search(
            self._get_domain_for_item_from_dms_field_ref(record)
        )

    @api.constrains("dms_field_ref")
    def _check_dms_field_ref(self):
        for item in self.filtered("dms_field_ref"):
            domain = Domain.AND(
                [
                    item._get_domain_for_item_from_dms_field_ref(item.dms_field_ref),
                    [("id", "!=", item.id)],
                ]
            )
            if self.search(domain):
                raise UserError(
                    self.env._(
                        "There is already an access group created for this record."
                    )
                )
