# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The server side of the day screen's API (spec section R): what the
controllers of ``controllers/main.py`` run, as the technician, with every
company of the technician active."""

import base64
import hashlib
import json
import logging
import math
import re
from datetime import datetime, time, timedelta
from urllib.parse import quote_plus

from lxml import html as lxml_html
from markupsafe import Markup
from psycopg2 import IntegrityError
from pytz import timezone, utc

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_round
from odoo.tools.mail import is_html_empty
from odoo.tools.mimetypes import guess_mimetype

_logger = logging.getLogger(__name__)

TECHNICIAN_GROUP = "fieldservice_worker_day.group_fsm_technician"
DAY_LANG = "es_DO"
# R60: offsets up to this many seconds either way are not corrected.
CLOCK_TOLERANCE = 120
# R44
MAX_LATE = 20
# R65
MAX_PRODUCTS = 2000
# R83 sends at most 20 changes per request; a request with more than this is
# refused as a whole, so that nothing in it is lost.
MAX_CHANGES = 100
# R87: maximum size of a blob request.
MAX_BLOB_BYTES = 10 * 1024 * 1024
# R56, R66, R70
NOTES_MAX = 5000
DESCRIPTION_MAX = 200
SIGNER_NAME_MIN, SIGNER_NAME_MAX = 2, 100
SIGNER_ID_RE = re.compile(r"[A-Za-z0-9-]{5,20}")
CLIENT_ID_MAX = 64
SYNC_KINDS = {
    "answer",
    "photo_remove",
    "timer_start",
    "timer_stop",
    "material_add",
    "material_remove",
    "notes",
    "complete",
}
BLOB_KINDS = {"photo", "signature"}
BLOCK_TAGS = ("p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol")


class Rejection(Exception):
    """A change the server does not apply (R86, R87)."""

    def __init__(self, code, message=None):
        super().__init__(code, message)
        self.code = code
        self.message = message


def iso(value):
    """Section R: times are ISO 8601 UTC strings."""
    return value.strftime("%Y-%m-%dT%H:%M:%SZ") if value else None


def parse_time(value):
    """An ISO 8601 string as a naive UTC datetime, or None."""
    if not isinstance(value, str) or not value or len(value) > 40:
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo:
        parsed = parsed.astimezone(utc).replace(tzinfo=None)
    return parsed.replace(microsecond=0)


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def is_number(value):
    return isinstance(value, int | float) and not isinstance(value, bool)


def html_to_text(value):
    """R50: HTML as text: tags removed, line breaks kept."""
    if is_html_empty(value):
        return ""
    root = lxml_html.fragment_fromstring(str(value), create_parent="div")
    for element in root.iter():
        if element.tag == "br":
            element.tail = "\n" + (element.tail or "")
        elif element.tag in BLOCK_TAGS:
            element.tail = "\n" + (element.tail or "")
    lines = [line.strip() for line in root.text_content().split("\n")]
    text = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def format_coordinate(value):
    """R48: at most six decimals, no trailing zeros."""
    text = f"{value:.6f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


class FsmDayApi(models.AbstractModel):
    _name = "fsm.day.api"
    _description = "Technician Day Screen API"

    @api.model
    def fsm_day_day(self, device_id=None, user_agent=None):
        return {}

    @api.model
    def fsm_day_products(self):
        return []

    @api.model
    def fsm_day_sync(self, params, user_agent=None):
        return {}

    @api.model
    def fsm_day_blob(self, form, raw, content_length=None, user_agent=None):
        return {}
