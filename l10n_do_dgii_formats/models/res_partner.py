from odoo import fields, models
from odoo.exceptions import AccessError

from ..const import EXPENSE_TYPES, SERVICE_DETAILS, SERVICE_TYPES

# R92: fields only accounting managers may change.
PARTNER_MANAGER_FIELDS = [
    "l10n_do_dgii_expense_type",
    "l10n_do_dgii_related_party",
    "l10n_do_dgii_service_type",
    "l10n_do_dgii_service_detail",
    "l10n_do_dgii_electronic_since",
]


def _as_record_value(record, name, value):
    field = record._fields[name]
    return field.convert_to_record(field.convert_to_cache(value, record), record)


def check_manager_fields(records, vals, field_names):
    """R92: refuse changes to the DGII defaults unless the user is an accounting
    manager. Writing the value a record already has is not a change."""
    env = records.env
    names = [name for name in field_names if name in vals]
    if env.su or not names or env.user.has_group("account.group_account_manager"):
        return
    changed = any(
        record[name] != _as_record_value(record, name, vals[name])
        for record in records
        for name in names
    )
    if changed:
        raise AccessError(
            env._("Only accounting managers may change the DGII default settings.")
        )


class ResPartner(models.Model):
    _inherit = "res.partner"

    # R23
    l10n_do_dgii_expense_type = fields.Selection(
        EXPENSE_TYPES,
        string="DGII expense type",
        help="Default 606 expense type of this supplier's bills.",
    )
    # R88
    l10n_do_dgii_related_party = fields.Boolean(
        string="Related party (DGII)",
        help="Related party in the sense of the Tax Code, Art. 281; reported in 609.",
    )
    # R87
    l10n_do_dgii_service_type = fields.Selection(
        SERVICE_TYPES,
        string="Service type (609)",
        help="Default type of service bought from this supplier abroad.",
    )
    l10n_do_dgii_service_detail = fields.Selection(
        SERVICE_DETAILS,
        string="Service detail (609)",
        help="Default detail of the service bought from this supplier abroad.",
    )
    # R69
    l10n_do_dgii_electronic_since = fields.Date(
        string="Electronic issuer since",
        help="Day from which this supplier issues electronic fiscal documents (e-CF). "
        "Bills with a series B fiscal number from this day on get a warning in 606.",
    )

    def write(self, vals):
        check_manager_fields(self, vals, PARTNER_MANAGER_FIELDS)
        return super().write(vals)
