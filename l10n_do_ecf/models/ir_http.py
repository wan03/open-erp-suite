from odoo import models

from ..const import (
    INBOUND_PATH_APPROVAL,
    INBOUND_PATH_RECEPTION,
    INBOUND_PATH_SEED,
    INBOUND_PATH_VALIDATE,
)

CASE_INSENSITIVE_PATHS = {
    path.lower(): path
    for path in (
        INBOUND_PATH_SEED,
        INBOUND_PATH_VALIDATE,
        INBOUND_PATH_APPROVAL,
        INBOUND_PATH_RECEPTION,
    )
}


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    @classmethod
    def _match(cls, path_info):
        # EXTENDS base (R68): DGII requires the service paths to match in any case.
        canonical = CASE_INSENSITIVE_PATHS.get((path_info or "").rstrip("/").lower())
        if canonical:
            path_info = canonical
        return super()._match(path_info)
