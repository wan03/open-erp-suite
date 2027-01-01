"""The lock of a document key (spec R57), made safe for Odoo's REPEATABLE READ
transactions.

An advisory lock serialises the transactions that handle one key, but a
transaction that waited for it still reads the database as it was when its
snapshot began, and would not see the bill the other one just made. So every
transaction that decides about a key also updates that key's row here: when
another transaction updated it and committed after this one's snapshot began,
PostgreSQL refuses the update with a serialization failure, which Odoo retries
with a fresh snapshot (our design).
"""

import hashlib

from odoo import fields, models
from odoo.tools import SQL

NAMESPACE = "l10n_do_bill_pdf_text"
TABLE = "l10n_do_bill_document_key"


def lock_number(company_id, supplier_rnc, fiscal_number):
    """R57: this module's advisory lock number for a key whose fiscal number
    is not an e-NCF."""
    key = f"{NAMESPACE}|{company_id}|{supplier_rnc}|{fiscal_number}"
    return int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "big", signed=True)


def touch_key(cr, company_id, supplier_rnc, fiscal_number):
    """Update the key's row, creating it when needed. Raises
    SerializationFailure when another transaction updated it after this
    transaction's snapshot began."""
    cr.execute(
        SQL(
            "INSERT INTO l10n_do_bill_document_key"
            " (company_id, supplier_rnc, fiscal_number, touches)"
            " VALUES (%s, %s, %s, 1)"
            " ON CONFLICT (company_id, supplier_rnc, fiscal_number)"
            " DO UPDATE SET touches = l10n_do_bill_document_key.touches + 1",
            company_id,
            supplier_rnc,
            fiscal_number,
        )
    )


class L10nDoBillDocumentKey(models.Model):
    _name = "l10n_do_bill.document_key"
    _description = "Document key of a bill (lock row)"
    _log_access = False

    company_id = fields.Many2one(
        "res.company", required=True, readonly=True, ondelete="cascade"
    )
    supplier_rnc = fields.Char(string="Supplier RNC", required=True, readonly=True)
    fiscal_number = fields.Char(required=True, readonly=True)
    touches = fields.Integer(string="Updates", readonly=True)

    _key_unique = models.Constraint(
        "unique(company_id, supplier_rnc, fiscal_number)",
        "One row per document key.",
    )
