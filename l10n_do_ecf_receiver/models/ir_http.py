import logging

import werkzeug.exceptions

from odoo import models

from odoo.addons.l10n_do_ecf.const import INBOUND_PATH_RECEPTION
from odoo.addons.l10n_do_ecf.models.ir_http import CASE_INSENSITIVE_PATHS

from ..const import ERROR_MESSAGES, RECEPTION_PATH_ACCENTED
from ..tools import inbound

_logger = logging.getLogger(__name__)


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    @classmethod
    def _match(cls, path_info):
        # EXTENDS l10n_do_ecf (R4): the accented spelling of the reception path is
        # the same path; any other path under /fe/ reaches the JSON 404 of R26.
        key = (path_info or "").rstrip("/").lower()
        if key == RECEPTION_PATH_ACCENTED:
            path_info = INBOUND_PATH_RECEPTION
        elif key.startswith("/fe/") and key not in CASE_INSENSITIVE_PATHS:
            path_info = "/fe/" + path_info[4:]
        return super()._match(path_info)

    @classmethod
    def _pre_dispatch(cls, rule, args):
        # EXTENDS base (R8 steps 1-2, R4, R25): rate limits, method and size are
        # checked before Odoo reads the request body.
        super()._pre_dispatch(rule, args)
        service = rule.endpoint.routing.get("l10n_do_ecf_service")
        if not service:
            return
        info = inbound.start(service)
        response = inbound.check_before_body(info)
        if response is not None:
            werkzeug.exceptions.abort(response)

    @classmethod
    def _handle_error(cls, exception):
        # EXTENDS base (R26): an inbound service never answers with Odoo's error
        # pages; a body over the route's limit is a 413, anything unexpected 503.
        info = inbound.current()
        if not info:
            return super()._handle_error(exception)
        if isinstance(exception, werkzeug.exceptions.RequestEntityTooLarge):
            status = 413
        elif (
            isinstance(exception, werkzeug.exceptions.HTTPException)
            and exception.code in ERROR_MESSAGES
        ):
            status = exception.code
        else:
            status = 503
            _logger.exception(
                "Inbound e-CF request %s failed", info["reference"], exc_info=exception
            )
        return inbound.answer(
            info, status, internal_reason=f"{type(exception).__name__}"
        )
