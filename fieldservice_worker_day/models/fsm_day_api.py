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

TECHNICIAN_GROUP = "fieldservice_worker_day.group_fsm_day_technician"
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
SIGNER_ID_MIN, SIGNER_ID_MAX = 5, 20
SIGNER_ID_RE = re.compile(rf"[A-Za-z0-9-]{{{SIGNER_ID_MIN},{SIGNER_ID_MAX}}}")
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

    # Environment and gate (R36, R39-R43) --------------------------------------

    @api.model
    def _fsm_day_lang(self):
        """Section 1: the day screen is shown in Spanish. The user's own
        Spanish, else the screen's, else any active Spanish. With no Spanish
        active the API answers in the user's language rather than not at
        all (the phone's own texts stay Spanish)."""
        user = self.env.user
        active = {code for code, _name in self.env["res.lang"].get_installed()}
        spanish = sorted(code for code in active if code.startswith("es_"))
        if user.lang in spanish:
            return user.lang
        if DAY_LANG in spanish:
            return DAY_LANG
        if spanish:
            return spanish[0]
        return user.lang if user.lang in active else None

    @api.model
    def _fsm_day_env(self):
        """The API runs as the user, with all the user's companies active
        (R41), in Spanish (section 1, see ``_fsm_day_lang``)."""
        user = self.env.user
        lang = self._fsm_day_lang()
        companies = user.company_id.ids + (user.company_ids - user.company_id).ids
        return self.with_context(
            allowed_company_ids=companies, lang=lang, tz=user.tz or "UTC"
        )

    def _fsm_day_message(self, code):
        messages = {
            "not_own_order": self.env._("This order is not assigned to you."),
            "order_closed": self.env._("The order is already closed or cancelled."),
            "unknown_line": self.env._(
                "The worksheet of this order changed; this answer no longer has "
                "a question."
            ),
            "too_large": self.env._("The file is too large."),
            "corrupt": self.env._("The file arrived damaged; it will be sent again."),
            "setup_incomplete": self.env._(
                "The company has not finished setting up the technician's day "
                "yet. Tell your supervisor."
            ),
            "not_linked": self.env._(
                "Your user is not linked to a field service worker. Ask the "
                "office to link it."
            ),
        }
        return messages.get(code, "")

    def _fsm_day_error(self, code):
        return {"error": {"code": code, "message": self._fsm_day_message(code)}}

    def _fsm_day_is_technician(self):
        user = self.env.user
        return user.has_group(TECHNICIAN_GROUP) and bool(
            self.env["fsm.order"]._fsm_day_worker(user)
        )

    def _fsm_day_gate(self):
        """R40, R43: an error for the whole call, or None."""
        if not self._fsm_day_is_technician():
            return self._fsm_day_error("not_linked")
        if not self.env.user.company_id._fsm_day_setup_complete():
            return self._fsm_day_error("setup_incomplete")
        return None

    # The day (R1, R41, R44-R50) ---------------------------------------------------

    @api.model
    def fsm_day_day(self, device_id=None, user_agent=None):
        """``/mi-dia/api/day``."""
        self = self._fsm_day_env()
        error = self._fsm_day_gate()
        if error:
            return error
        user = self.env.user
        Order = self.env["fsm.order"]
        now = fields.Datetime.now()
        if isinstance(device_id, str) and device_id:
            self._fsm_day_touch_device(device_id, now, user_agent=user_agent)
        tz_name = Order._tz_name_for_route_day(person=Order._fsm_day_worker(user))
        day_start, day_end = self._fsm_day_bounds(tz_name, now)
        own = Order._fsm_day_own_domain(user)
        opened = [("is_closed", "=", False), ("scheduled_date_start", "!=", False)]
        today = Order.search(
            own
            + opened
            + [
                ("scheduled_date_start", ">=", day_start),
                ("scheduled_date_start", "<", day_end),
            ],
            order="scheduled_date_start, sequence, name, id",
        )
        late = Order.search(
            own + opened + [("scheduled_date_start", "<", day_start)],
            order="scheduled_date_start, id",
            limit=MAX_LATE,
        )
        done = Order.search(
            own
            + [
                ("stage_id", "=", self.env.ref("fieldservice.fsm_stage_completed").id),
                ("fsm_day_completed_at", ">=", day_start),
                ("fsm_day_completed_at", "<", day_end),
            ],
            order="fsm_day_completed_at, id",
        )
        company = user.company_id
        orders = []
        for section, records in (("today", today), ("late", late), ("done", done)):
            for order in records:
                orders.append(self._fsm_day_order_json(order, section))
        return {
            "server_time": iso(now),
            "user": {"id": user.id, "name": user.name, "tz": tz_name},
            "settings": {
                "location_mode": company.fsm_day_location_mode,
                "signer_id_mode": company.fsm_day_signer_id_mode,
                "photo_notice": company._fsm_photo_notice_text(),
                "signature_statement": company._fsm_signature_statement_text(),
            },
            "orders": orders,
        }

    @api.model
    def _fsm_day_bounds(self, tz_name, now):
        """R1: the UTC bounds of the technician's local today."""
        tz = timezone(tz_name)
        local_today = utc.localize(now).astimezone(tz).date()

        def start_of(day):
            local = tz.localize(datetime.combine(day, time.min))
            return local.astimezone(utc).replace(tzinfo=None)

        return start_of(local_today), start_of(local_today + timedelta(days=1))

    def _fsm_day_directions_url(self, order):
        """R48: a directions link, built as text; nothing is requested."""
        location = order.location_id
        latitude = location.partner_latitude
        longitude = location.partner_longitude
        if latitude and longitude:
            point = f"{format_coordinate(latitude)},{format_coordinate(longitude)}"
            if order.company_id.fsm_day_directions_app == "geo":
                return f"geo:{point}"
            return f"https://www.google.com/maps/dir/?api=1&destination={point}"
        address = ", ".join(part for part in (location.street, location.city) if part)
        if not address:
            return None
        return (
            f"https://www.google.com/maps/dir/?api=1&destination={quote_plus(address)}"
        )

    @api.model
    def _fsm_day_call_url(self, phone):
        """R49: ``tel:`` with digits and a leading ``+`` only."""
        phone = (phone or "").strip()
        digits = re.sub(r"\D", "", phone)
        if not digits:
            return None
        return f"tel:{'+' if phone.startswith('+') else ''}{digits}"

    def _fsm_day_line_json(self, line):
        """Section R: one worksheet line."""
        condition = None
        if line.condition_line_id:
            condition = {"line_id": line.condition_line_id.id}
            if line.condition_line_id.kind == "yes_no":
                condition["yes_no"] = line.condition_yes_no or None
            else:
                condition["option_id"] = line.condition_option_id.id or None
        answer = None
        kind = line.kind
        if kind == "yes_no" and line.value_yes_no:
            answer = {"yes_no": line.value_yes_no}
        elif kind == "number" and line.value_number_set:
            answer = {"number": line.value_number}
        elif kind == "text" and line.value_text:
            answer = {"text": line.value_text}
        elif kind == "choice" and line.value_option_id:
            answer = {"option_id": line.value_option_id.id}
        elif kind == "photo" and line.photo_ids:
            answer = {
                "photos": [
                    {"id": photo.id, "url": f"/web/image/{photo.id}"}
                    for photo in line.photo_ids.sorted("id")
                ]
            }
        return {
            "id": line.id,
            "sequence": line.sequence,
            "kind": kind,
            "label": line.label or "",
            "help": line.help or "",
            "required": line.required,
            "min": line.number_min if line.number_min_set else None,
            "max": line.number_max if line.number_max_set else None,
            "digits": line.number_digits,
            "unit": line.unit or "",
            "max_length": line.text_max,
            "options": [
                {"id": option.id, "label": option.label} for option in line.option_ids
            ],
            "photo_min": line.photo_min,
            "photo_max": line.photo_max,
            "condition": condition,
            "answer": answer,
            "version": line.version,
        }

    def _fsm_day_order_json(self, order, section):
        """Section R: one order of the day."""
        user = self.env.user
        location = order.location_id
        instructions = html_to_text(order.todo)
        directions = html_to_text(location.direction)
        if directions:
            instructions = "\n\n".join(
                part for part in (instructions, directions) if part
            )
        worksheet = order.worksheet_id
        company = order.company_id
        signature = order.sudo().fsm_day_signature_ids.sorted(
            lambda s: (s.received_at or datetime.min, s.id), reverse=True
        )[:1]
        rejected = (
            self.env["fsm.day.change"]
            .sudo()
            .search(
                [
                    ("user_id", "=", user.id),
                    ("order_id", "=", order.id),
                    ("state", "=", "rejected"),
                    ("resolved", "=", False),
                ],
                order="received_at, id",
                limit=200,
            )
        )
        return {
            "id": order.id,
            "name": order.name,
            "company": company.name,
            "section": section,
            "role": order._fsm_day_role(user) or None,
            "scheduled_start": iso(order.scheduled_date_start),
            "type": order.type.name or "",
            "location": {
                "name": location.name or "",
                "street": location.street or "",
                "city": location.city or "",
                "directions_url": self._fsm_day_directions_url(order),
                "call_url": self._fsm_day_call_url(location.phone),
            },
            "instructions": instructions,
            "notes": html_to_text(order.resolution),
            "worksheet": worksheet
            and {
                "template": worksheet.template_name or "",
                "lines": [
                    self._fsm_day_line_json(line)
                    for line in worksheet.line_ids.sorted(lambda r: (r.sequence, r.id))
                ],
            }
            or None,
            # Section R (issue #335): a material by the reference the phone
            # gave it, the one ``material_remove`` names.
            "materials": [
                {
                    "id": material.client_id or f"server-{material.id}",
                    "product_id": material.product_id.id or None,
                    "name": material.name or "",
                    "code": material.product_id.default_code or "",
                    "quantity": material.quantity,
                    "uom": material.uom_id.name or "",
                    "mine": material.user_id == user,
                }
                for material in order.fsm_day_material_ids
            ],
            # R58: only the user's own time, so that another technician's
            # running interval is not taken for the user's.
            "intervals": [
                {
                    "id": interval.id,
                    "start": iso(interval.start),
                    "stop": iso(interval.stop),
                    "state": interval.state,
                }
                for interval in order.sudo()
                .fsm_day_interval_ids.filtered(lambda i: i.user_id == user)
                .sorted("start")
            ],
            "signature_capture": company.fsm_signature_capture,
            "signature_required": bool(
                company.fsm_signature_capture
                and company.fsm_require_signature_to_complete
            ),
            "signature": signature
            and {
                "id": signature.id,
                "state": signature.state,
                "signer_name": signature.signer_name,
                "captured_at": iso(signature.captured_at),
                "summary_sha256": signature.summary_sha256,
                "superseded_reason": signature.superseded_reason or None,
            }
            or None,
            "blockers": [
                {"code": code, "message": message}
                for code, message in order._fsm_completion_blockers()
            ],
            "rejected": [
                {
                    "id": change.client_id,
                    "kind": change.kind,
                    "code": change.code,
                    "message": change.message,
                    "received_at": iso(change.received_at),
                }
                for change in rejected
            ],
        }

    # Products (R65) ---------------------------------------------------------------

    @api.model
    def fsm_day_products(self):
        """``/mi-dia/api/products``."""
        self = self._fsm_day_env()
        error = self._fsm_day_gate()
        if error:
            return error
        products = self.env["product.product"].search(
            self._fsm_day_product_domain(), order="name, id", limit=MAX_PRODUCTS
        )
        return [
            {
                "id": product.id,
                "name": product.name,
                "code": product.default_code or "",
                "uom": product.uom_id.name or "",
            }
            for product in products
        ]

    @api.model
    def _fsm_day_product_domain(self):
        return [("fsm_day_material_ok", "=", True), ("type", "=", "consu")]

    # Phones (R95) -------------------------------------------------------------

    def _fsm_day_touch_device(
        self, device_id, now, app_version=None, total=None, offset=None, user_agent=None
    ):
        if not isinstance(device_id, str) or not 0 < len(device_id) <= CLIENT_ID_MAX:
            return self.env["fsm.day.device"]
        Device = self.env["fsm.day.device"].sudo()
        device = Device.search(
            [("user_id", "=", self.env.uid), ("device_id", "=", device_id)], limit=1
        )
        values = {"last_seen": now}
        if isinstance(app_version, str):
            values["app_version"] = app_version[:64]
        if is_int(total) and total >= 0:
            values["pending_count"] = total
        if offset is not None:
            values["offset_seconds"] = offset
        if isinstance(user_agent, str):
            values["user_agent"] = user_agent[:256]
        if device:
            device.write(values)
        else:
            device = Device.create(
                dict(values, user_id=self.env.uid, device_id=device_id)
            )
        return device

    def _fsm_day_record_pending(self, device, pending, ctx):
        """R95: the unsent changes the phone reported, per order."""
        if not device or not isinstance(pending, dict):
            return
        reported = {}
        entries = pending.get("orders")
        for entry in entries if isinstance(entries, list) else []:
            if not isinstance(entry, dict) or not is_int(entry.get("order_id")):
                continue
            count = entry.get("count")
            if not is_int(count) or count < 0:
                continue
            reported[entry["order_id"]] = (count, parse_time(entry.get("oldest")))
        companies = self.env.user.company_ids
        orders = (
            self.env["fsm.order"]
            .sudo()
            .browse(list(reported))
            .exists()
            .filtered(lambda order: order.company_id in companies)
        )
        Pending = self.env["fsm.day.order.pending"].sudo()
        existing = {line.order_id.id: line for line in device.pending_order_ids}
        for order in orders:
            count, oldest = reported[order.id]
            values = {
                "pending_count": count,
                "oldest_pending_device_time": oldest,
                "oldest_pending_at": self._fsm_day_correct(oldest, ctx),
                "reported_at": ctx["received"],
            }
            if order.id in existing:
                existing.pop(order.id).write(values)
            else:
                Pending.create(dict(values, device_id=device.id, order_id=order.id))
        for line in existing.values():
            if line.pending_count:
                line.write({"pending_count": 0, "reported_at": ctx["received"]})

    # Sending (R60, R85-R88) -------------------------------------------------------

    @api.model
    def _fsm_day_correct(self, value, ctx):
        """R60: a phone time corrected by the offset when it is more than
        two minutes; never later than the moment it was received."""
        if not value:
            return None
        corrected = value + timedelta(seconds=ctx["correction"])
        return min(corrected, ctx["received"])

    @api.model
    def _fsm_day_clock(self, sent, received):
        """R60: the offset of this sending and the correction it implies."""
        offset = round((received - sent).total_seconds()) if sent else 0
        correction = offset if abs(offset) > CLOCK_TOLERANCE else 0
        return offset, correction

    @api.model
    def fsm_day_sync(self, params, user_agent=None):
        """``/mi-dia/api/sync``."""
        self = self._fsm_day_env()
        if not self._fsm_day_is_technician():
            return self._fsm_day_error("not_linked")
        params = params if isinstance(params, dict) else {}
        changes = params.get("changes") or []
        if not isinstance(changes, list):
            changes = []
        if len(changes) > MAX_CHANGES:
            raise ValidationError(
                self.env._(
                    "Too many changes in one sending (at most %(max)s).",
                    max=MAX_CHANGES,
                )
            )
        received = fields.Datetime.now()
        sent = parse_time(params.get("device_time"))
        offset, correction = self._fsm_day_clock(sent, received)
        ctx = {
            "device_id": params.get("device_id")
            if isinstance(params.get("device_id"), str)
            else "",
            "received": received,
            "sent": sent,
            "offset": offset,
            "correction": correction,
        }
        pending = params.get("pending")
        device = self._fsm_day_touch_device(
            ctx["device_id"],
            received,
            app_version=params.get("app_version"),
            total=pending.get("total") if isinstance(pending, dict) else None,
            offset=offset if sent else None,
            user_agent=user_agent,
        )
        self._fsm_day_record_pending(device, pending, ctx)
        if not self.env.user.company_id._fsm_day_setup_complete():
            return self._fsm_day_error("setup_incomplete")
        results = [self._fsm_day_receive(change, ctx) for change in changes]
        return {
            "server_time": iso(received),
            "offset_seconds": offset,
            "results": results,
        }

    def _fsm_day_result(self, change, state=None):
        try:
            data = json.loads(change.result or "null")
        except ValueError:
            data = None
        return {
            "id": change.client_id,
            "state": state or change.state,
            "code": change.code or None,
            "message": change.message or None,
            "data": data,
        }

    def _fsm_day_existing(self, client_id):
        return (
            self.env["fsm.day.change"]
            .sudo()
            .search(
                [("user_id", "=", self.env.uid), ("client_id", "=", client_id)],
                limit=1,
            )
        )

    def _fsm_day_receive(self, raw, ctx, blob=None):
        """R85, R86: apply one change once, in its own savepoint, and keep
        it with its result."""
        if not isinstance(raw, dict):
            raw = {}
        client_id = raw.get("id")
        if not isinstance(client_id, str) or not 0 < len(client_id) <= CLIENT_ID_MAX:
            return {
                "id": client_id if isinstance(client_id, str | int) else None,
                "state": "rejected",
                "code": "invalid_value",
                "message": self.env._("The change has no valid id."),
                "data": None,
            }
        existing = self._fsm_day_existing(client_id)
        if existing:
            return self._fsm_day_result(existing, "duplicate")
        kind = raw.get("kind")
        payload = raw.get("payload") if isinstance(raw.get("payload"), dict) else {}
        device_time = (
            parse_time(raw.get("device_time")) or ctx["sent"] or ctx["received"]
        )
        order_ref = raw.get("order_id") if is_int(raw.get("order_id")) else 0
        seq = raw.get("seq") if is_int(raw.get("seq")) else 0
        change = {
            "client_id": client_id,
            "kind": kind,
            "seq": seq,
            "order_ref": order_ref,
            "payload": payload,
            "device_time": device_time,
            "at": self._fsm_day_correct(device_time, ctx),
            "base_version": raw.get("base_version"),
        }
        order = self.env["fsm.order"].sudo().browse(order_ref).exists()
        values = {
            "user_id": self.env.uid,
            "device_id": ctx["device_id"][:CLIENT_ID_MAX],
            "client_id": client_id,
            "device_seq": seq,
            "order_id": order.id,
            "order_ref": order_ref,
            "company_id": (order.company_id or self.env.user.company_id).id,
            "kind": kind if kind in SYNC_KINDS | BLOB_KINDS else False,
            "device_time": device_time,
            "received_at": ctx["received"],
            "offset_seconds": ctx["offset"],
        }
        try:
            with self.env.cr.savepoint():
                if kind not in (BLOB_KINDS if blob else SYNC_KINDS):
                    raise Rejection(
                        "invalid_value", self.env._("Unknown kind of change.")
                    )
                data = self._fsm_day_apply(change, ctx, blob)
                values["payload"] = self._fsm_day_payload_text(change, blob)
                row = (
                    self.env["fsm.day.change"]
                    .sudo()
                    .create(
                        dict(
                            values,
                            state="applied",
                            result=json.dumps(data, sort_keys=True),
                        )
                    )
                )
                row.flush_recordset()
            return self._fsm_day_result(row)
        except Rejection as rejection:
            code = rejection.code
            message = rejection.message or self._fsm_day_message(code)
        except IntegrityError:
            # The same change, received at the same time by another request.
            self.env.invalidate_all()
            existing = self._fsm_day_existing(client_id)
            if existing:
                return self._fsm_day_result(existing, "duplicate")
            raise
        except UserError as error:
            code = "blocked" if kind == "complete" else "invalid_value"
            message = str(error.args[0]) if error.args else str(error)
        # R88: a rejected change is kept, with its payload and file.
        row = (
            self.env["fsm.day.change"]
            .sudo()
            .create(
                dict(
                    values,
                    payload=self._fsm_day_payload_text(change, blob),
                    state="rejected",
                    code=code,
                    message=message,
                    result="null",
                )
            )
        )
        if blob and blob.get("raw") and code != "too_large":
            # Whatever the file holds, it is never served as a page: HTML,
            # SVG and other XML are kept as plain text.
            self.env["ir.attachment"].sudo().with_context(
                attachments_mime_plainxml=True
            ).create(
                {
                    "name": blob.get("filename") or f"{kind}-{client_id}",
                    "raw": blob["raw"],
                    "mimetype": guess_mimetype(blob["raw"]),
                    "res_model": "fsm.day.change",
                    "res_id": row.id,
                }
            )
        return self._fsm_day_result(row)

    def _fsm_day_payload_text(self, change, blob=None):
        """R88, R105, R106: the payload as kept: without a position when the
        order's company does not keep it, and without the signer's number
        when it is not asked."""
        payload = dict(change["payload"])
        order = self.env["fsm.order"].sudo().browse(change["order_ref"]).exists()
        company = order.company_id or self.env.user.company_id
        if company.fsm_day_location_mode != "events":
            payload.pop("location", None)
        if blob:
            payload.update(
                {
                    key: value
                    for key, value in blob.items()
                    if key not in ("raw", "location") and value not in (None, "")
                }
            )
            if company.fsm_day_signer_id_mode != "name_id":
                payload.pop("signer_id_number", None)
        return json.dumps(payload, sort_keys=True, default=str)

    def _fsm_day_check_order(self, order_ref):
        """R39: the order is the technician's own, of a company whose
        setup is complete, and open. Read as the technician."""
        Order = self.env["fsm.order"]
        order = Order.browse()
        if order_ref:
            order = Order.search(
                [("id", "=", order_ref)] + Order._fsm_day_own_domain(self.env.user),
                limit=1,
            )
        if not order:
            raise Rejection("not_own_order")
        if not order.company_id._fsm_day_setup_complete():
            raise Rejection("setup_incomplete")
        if order.is_closed:
            raise Rejection("order_closed")
        return order

    def _fsm_day_apply(self, change, ctx, blob):
        order = self._fsm_day_check_order(change["order_ref"])
        if blob is not None:
            return self._fsm_day_apply_blob(change["kind"], order, change, ctx, blob)
        method = getattr(self, f"_fsm_day_apply_{change['kind']}")
        return method(order, change, ctx, blob)

    def _fsm_day_phone_context(self, change, ctx):
        return {
            "fsm_answer_origin": "phone",
            "fsm_day_phone_change": {
                "device_id": ctx["device_id"],
                "device_seq": change["seq"],
            },
        }

    def _fsm_day_after_phone(self, order, change, ctx):
        """R73: a change from the phone that signed, made after signing,
        voids the signature."""
        order._fsm_day_supersede_after_phone(ctx["device_id"], change["seq"])

    def _fsm_day_line(self, order, line_id):
        """The line of the order's current worksheet, or ``unknown_line``."""
        line = self.env["fsm.worksheet.line"]
        if is_int(line_id):
            line = order.worksheet_id.line_ids.filtered(lambda r: r.id == line_id)
        if not line:
            raise Rejection("unknown_line")
        return line

    # Answers and photos (R19, R52, R101) ----------------------------------------

    def _fsm_day_answer_value(self, line, value):
        """The checks of the value's type; R19's checks follow in the
        worksheet."""
        kind = line.kind
        if value is None:
            if kind == "section":
                raise ValidationError(self.env._("This question takes no such answer."))
            return None
        # The phone's texts for the same cases (R54).
        if kind == "yes_no":
            if value in ("yes", "no"):
                return value
            raise ValidationError(
                self.env._("The chosen option does not belong to this question.")
            )
        if kind == "number":
            if not is_number(value) or not math.isfinite(value):
                raise ValidationError(
                    self.env._("Enter a number; use a dot for decimals.")
                )
            return value
        if kind == "text" and isinstance(value, str):
            return value
        if kind == "choice" and is_int(value):
            return value
        raise ValidationError(self.env._("This question takes no such answer."))

    def _fsm_day_apply_answer(self, order, change, ctx, blob):
        payload = change["payload"]
        line = self._fsm_day_line(order, payload.get("line_id"))
        value = self._fsm_day_answer_value(line, payload.get("value"))
        newer = self._fsm_day_later_changes(order, "answer", change, ctx).filtered(
            lambda row: row._fsm_day_payload().get("line_id") == line.id
        )
        if newer:
            raise ValidationError(
                self.env._("This phone already sent a newer answer to this question.")
            )
        old_text = line._fsm_answer_text()
        base_version = change["base_version"]
        office_changed = (
            line.answer_origin == "office"
            and line.is_answered
            and (not is_int(base_version) or line.version > base_version)
        )
        line.with_context(**self._fsm_day_phone_context(change, ctx))._fsm_set_answer(
            value
        )
        new_text = line._fsm_answer_text()
        if office_changed and new_text != old_text:
            order.sudo().message_post(
                body=self.env._(
                    "The answer to %(question)s was changed from the phone; "
                    "before, the office had set: %(value)s.",
                    question=line.label,
                    value=old_text,
                ),
                message_type="comment",
                subtype_xmlid="mail.mt_note",
            )
        return {"line_id": line.id, "version": line.version}

    def _fsm_day_apply_photo_remove(self, order, change, ctx, blob):
        payload = change["payload"]
        line = self._fsm_day_line(order, payload.get("line_id"))
        photo = payload.get("photo")
        attachment_id = photo if is_int(photo) else None
        if isinstance(photo, str) and photo:
            added = self._fsm_day_existing(photo)
            if added.state == "applied" and added.kind == "photo":
                attachment_id = (json.loads(added.result or "{}") or {}).get(
                    "attachment_id"
                )
        attachment = line.photo_ids.filtered(lambda a: a.id == attachment_id)
        if attachment:
            line.with_context(
                **self._fsm_day_phone_context(change, ctx)
            )._fsm_remove_photo(attachment)
        return {"line_id": line.id, "removed": bool(attachment)}

    def _fsm_day_apply_photo(self, order, change, ctx, blob):
        line = self._fsm_day_line(order, change["payload"].get("line_id"))
        if line.kind != "photo":
            raise ValidationError(self.env._("This question takes no such answer."))
        attachment = line.with_context(
            **self._fsm_day_phone_context(change, ctx)
        )._fsm_add_photo(blob.get("filename") or "foto.jpg", blob["raw"])
        return {
            "line_id": line.id,
            "attachment_id": attachment.id,
            "url": f"/web/image/{attachment.id}",
            "version": line.version,
        }

    # Time (R57-R64) ---------------------------------------------------------------

    def _fsm_day_later_changes(self, order, kind, change, ctx):
        """Applied changes of ``kind`` on ``order`` that the same phone made
        after ``change`` (higher device sequence) and the server already
        received: ``change`` arrived out of order."""
        if not ctx["device_id"]:
            return self.env["fsm.day.change"]
        return (
            self.env["fsm.day.change"]
            .sudo()
            .search(
                [
                    ("user_id", "=", self.env.uid),
                    ("device_id", "=", ctx["device_id"][:CLIENT_ID_MAX]),
                    ("order_id", "=", order.id),
                    ("kind", "=", kind),
                    ("state", "=", "applied"),
                    ("device_seq", ">", change["seq"]),
                ],
                order="device_seq, id",
                limit=100,
            )
        )

    def _fsm_day_running(self):
        return (
            self.env["fsm.day.interval"]
            .sudo()
            .search([("user_id", "=", self.env.uid), ("state", "=", "running")])
        )

    def _fsm_day_checkpoint(self, order, event, change, ctx):
        """R105: the position at start and completion, only with L2 =
        «events»; a missing or refused position is kept as not available."""
        if order.company_id.fsm_day_location_mode != "events":
            return
        location = change["payload"].get("location")
        values = {
            "order_id": order.id,
            "user_id": self.env.uid,
            "event": event,
            "device_time": change["at"],
            "received_at": ctx["received"],
            "available": False,
        }
        if isinstance(location, dict):
            latitude = location.get("latitude")
            longitude = location.get("longitude")
            accuracy = location.get("accuracy")
            if (
                is_number(latitude)
                and is_number(longitude)
                and math.isfinite(latitude)
                and math.isfinite(longitude)
                and -90 <= latitude <= 90
                and -180 <= longitude <= 180
            ):
                values.update(
                    available=True,
                    latitude=latitude,
                    longitude=longitude,
                    accuracy_m=accuracy
                    if is_number(accuracy) and math.isfinite(accuracy) and accuracy >= 0
                    else 0.0,
                )
        self.env["fsm.day.checkpoint"].sudo().create(values)

    def _fsm_day_apply_timer_start(self, order, change, ctx, blob):
        running = self._fsm_day_running()
        same = running.filtered(lambda interval: interval.order_id == order)
        if same:
            return {"interval_id": same[:1].id, "started": False}
        # R58: the running interval of another order stops at this instant.
        for interval in running:
            interval._fsm_day_stop(change["at"], change["device_time"])
            self._fsm_day_after_phone(interval.order_id, change, ctx)
        interval = (
            self.env["fsm.day.interval"]
            .sudo()
            .create(
                {
                    "order_id": order.id,
                    "user_id": self.env.uid,
                    "device_id": ctx["device_id"][:CLIENT_ID_MAX],
                    "start": change["at"],
                    "start_device": change["device_time"],
                }
            )
        )
        # A stop of this order sent later by the same phone but received
        # first (out of order) closes the interval at once.
        later_stop = self._fsm_day_later_changes(order, "timer_stop", change, ctx)[:1]
        if later_stop:
            stopped = json.loads(later_stop.result or "{}") or {}
            if not stopped.get("interval_id"):
                stop_at = parse_time(stopped.get("at")) or change["at"]
                interval._fsm_day_stop(
                    max(stop_at, change["at"]), later_stop.device_time
                )
        if not order.date_start:
            order.write({"date_start": change["at"]})
        self._fsm_day_checkpoint(order, "start", change, ctx)
        self._fsm_day_after_phone(order, change, ctx)
        return {"interval_id": interval.id, "started": True}

    def _fsm_day_apply_timer_stop(self, order, change, ctx, blob):
        running = self._fsm_day_running().filtered(
            lambda interval: interval.order_id == order
        )
        running._fsm_day_stop(change["at"], change["device_time"])
        if running:
            self._fsm_day_after_phone(order, change, ctx)
        return {
            "interval_id": running[:1].id or None,
            "state": running[:1].state or None,
            "at": iso(change["at"]),
        }

    def _fsm_day_apply_complete(self, order, change, ctx, blob):
        """R64, R77: stop the running interval, then complete through
        ``action_complete()`` so that every module's checks run."""
        running = self._fsm_day_running().filtered(
            lambda interval: interval.order_id == order
        )
        running._fsm_day_stop(change["at"], change["device_time"])
        self._fsm_day_checkpoint(order, "complete", change, ctx)
        try:
            order.action_complete()
        except UserError as error:
            raise Rejection(
                "blocked", str(error.args[0]) if error.args else str(error)
            ) from error
        order.write({"date_end": change["at"]})
        return {"stage": "completed", "date_end": iso(change["at"])}

    # Notes (R56, R101) --------------------------------------------------------------

    def _fsm_day_apply_notes(self, order, change, ctx, blob):
        text = change["payload"].get("text")
        if text is None:
            text = ""
        if not isinstance(text, str):
            raise ValidationError(self.env._("The closing notes must be text."))
        text = text.replace("\r\n", "\n").strip()
        if len(text) > NOTES_MAX:
            raise ValidationError(
                self.env._(
                    "The closing notes have %(count)s characters; the maximum "
                    "is %(max)s.",
                    count=len(text),
                    max=NOTES_MAX,
                )
            )
        old_text = html_to_text(order.resolution)
        if old_text == text:
            return {"changed": False}
        if old_text and not order.fsm_day_notes_from_phone:
            order.sudo().message_post(
                body=self.env._(
                    "The closing notes were replaced from the phone; before, the "
                    "office had written: %(notes)s",
                    notes=old_text,
                ),
                message_type="comment",
                subtype_xmlid="mail.mt_note",
            )
        resolution = (
            Markup("").join(Markup("<p>%s</p>") % line for line in text.split("\n"))
            if text
            else False
        )
        order.with_context(fsm_day_phone_change=True).write({"resolution": resolution})
        order.sudo().write({"fsm_day_notes_from_phone": True})
        self._fsm_day_after_phone(order, change, ctx)
        return {"changed": True}

    # Materials (R65-R67) --------------------------------------------------------

    def _fsm_day_material_reference(self, payload):
        reference = payload.get("material")
        if not isinstance(reference, str) or not 0 < len(reference) <= CLIENT_ID_MAX:
            raise ValidationError(self.env._("The material has no valid reference."))
        return reference

    def _fsm_day_apply_material_add(self, order, change, ctx, blob):
        payload = change["payload"]
        reference = self._fsm_day_material_reference(payload)
        Material = self.env["fsm.day.material"].sudo().with_context(active_test=False)
        existing = Material.search(
            [
                ("order_id", "=", order.id),
                ("user_id", "=", self.env.uid),
                ("client_id", "=", reference),
            ],
            limit=1,
        )
        if existing:
            return {"material_id": existing.id, "added": False}
        product_id = payload.get("product_id")
        quantity = payload.get("quantity")
        product = self.env["product.product"]
        if product_id is not None:
            if is_int(product_id):
                product = product.search(
                    [("id", "=", product_id)] + self._fsm_day_product_domain(),
                    limit=1,
                ).filtered(
                    lambda p: not p.company_id or p.company_id == order.company_id
                )
            if not product:
                raise ValidationError(
                    self.env._("This product is not available for field service.")
                )
            uom = product.uom_id
            description = False
        else:
            description = payload.get("description")
            description = description.strip() if isinstance(description, str) else ""
            if not description or len(description) > DESCRIPTION_MAX:
                raise ValidationError(
                    self.env._(
                        "Describe the material in at most %(max)s characters.",
                        max=DESCRIPTION_MAX,
                    )
                )
            uom = self.env.ref("uom.product_uom_unit")
        if not is_number(quantity) or not math.isfinite(quantity):
            raise ValidationError(self.env._("The quantity must be greater than zero."))
        quantity = float_round(quantity, precision_rounding=uom.rounding or 0.01)
        if quantity <= 0:
            raise ValidationError(self.env._("The quantity must be greater than zero."))
        material = Material.with_context(fsm_day_phone_change=True).create(
            {
                "order_id": order.id,
                "product_id": product.id,
                "description": description,
                "quantity": quantity,
                "uom_id": uom.id,
                "user_id": self.env.uid,
                "client_id": reference,
                "device_id": ctx["device_id"][:CLIENT_ID_MAX],
            }
        )
        self._fsm_day_after_phone(order, change, ctx)
        return {"material_id": material.id, "added": True}

    def _fsm_day_apply_material_remove(self, order, change, ctx, blob):
        """R66: the technician removes a line they added; it is kept
        archived, so that the office can still see it."""
        reference = self._fsm_day_material_reference(change["payload"])
        material = (
            self.env["fsm.day.material"]
            .sudo()
            .search(
                [
                    ("order_id", "=", order.id),
                    ("user_id", "=", self.env.uid),
                    ("client_id", "=", reference),
                ],
                limit=1,
            )
        )
        if material:
            material.with_context(fsm_day_phone_change=True).write({"active": False})
            self._fsm_day_after_phone(order, change, ctx)
        return {"material_id": material.id or None, "removed": bool(material)}

    # Files: photos and signatures (R71, R72, R85, R96) --------------------------

    @api.model
    def fsm_day_blob(self, form, raw, content_length=None, user_agent=None):
        """``/mi-dia/api/blob``: ``form`` holds the text fields, ``raw`` the
        file's bytes (None when the request was too large to be read)."""
        self = self._fsm_day_env()
        if not self._fsm_day_is_technician():
            return self._fsm_day_error("not_linked")
        if not self.env.user.company_id._fsm_day_setup_complete():
            return self._fsm_day_error("setup_incomplete")
        form = form if isinstance(form, dict) else {}

        def text(name, limit=CLIENT_ID_MAX):
            value = form.get(name)
            return value[:limit] if isinstance(value, str) else ""

        def integer(name):
            try:
                return int(text(name))
            except ValueError:
                return 0

        received = fields.Datetime.now()
        device_id = text("device_id")
        device = (
            self.env["fsm.day.device"]
            .sudo()
            .search(
                [("user_id", "=", self.env.uid), ("device_id", "=", device_id)],
                limit=1,
            )
        )
        # R60: the phone's current time when it sends one, else the offset
        # measured at the phone's last sending.
        sent = parse_time(text("sent_time"))
        if sent:
            offset, correction = self._fsm_day_clock(sent, received)
        else:
            offset = device.offset_seconds if device else 0
            correction = offset if abs(offset) > CLOCK_TOLERANCE else 0
        ctx = {
            "device_id": device_id,
            "received": received,
            "sent": sent,
            "offset": offset,
            "correction": correction,
        }
        self._fsm_day_touch_device(device_id, received, user_agent=user_agent)
        kind = text("kind")
        location = text("location", 1000)
        blob = {
            "raw": raw,
            "filename": text("filename", 200),
            "sha256": text("sha256", 128).lower(),
            "size": len(raw) if raw is not None else content_length,
            "signer_name": text("signer_name", 200),
            "signer_id_number": text("signer_id_number", 100),
            "summary": text("summary", 200000),
            "summary_sha256": text("summary_sha256", 128).lower(),
            "location": location,
        }
        line_id = integer("line_id")
        raw_change = {
            "id": text("id"),
            "seq": integer("seq"),
            "order_id": integer("order_id"),
            "kind": kind,
            "device_time": text("device_time"),
            "payload": {"line_id": line_id} if line_id else {},
        }
        client_id = raw_change["id"]
        if client_id:
            existing = self._fsm_day_existing(client_id)
            if existing:
                return self._fsm_day_result(existing, "duplicate")
        too_large = (content_length or 0) > MAX_BLOB_BYTES or (
            raw is not None and len(raw) > MAX_BLOB_BYTES
        )
        if client_id and not too_large and raw is not None:
            # R85: a file that differs from what the phone hashed is not kept;
            # the phone sends it again.
            damaged = hashlib.sha256(raw).hexdigest() != blob["sha256"]
            if kind == "signature":
                summary_hash = hashlib.sha256(blob["summary"].encode()).hexdigest()
                damaged = damaged or summary_hash != blob["summary_sha256"]
            if damaged:
                return {
                    "id": client_id,
                    "state": "rejected",
                    "code": "corrupt",
                    "message": self._fsm_day_message("corrupt"),
                    "data": None,
                }
        if too_large:
            blob["raw"] = None
            blob["too_large"] = True
        return self._fsm_day_receive(raw_change, ctx, blob=blob)

    def _fsm_day_blob_checks(self, blob):
        if blob.get("too_large"):
            raise Rejection("too_large")
        if not blob.get("raw"):
            raise ValidationError(self.env._("The file is missing."))

    def _fsm_day_apply_signature(self, order, change, ctx, blob):
        """R70-R72, R106."""
        company = order.company_id
        if not company.fsm_signature_capture:
            raise ValidationError(
                self.env._("On-site signatures are not enabled for this company.")
            )
        name = blob.get("signer_name", "").strip()
        if not SIGNER_NAME_MIN <= len(name) <= SIGNER_NAME_MAX:
            raise ValidationError(
                self.env._(
                    "Write the name of the person who signs (%(min)s to %(max)s "
                    "characters).",
                    min=SIGNER_NAME_MIN,
                    max=SIGNER_NAME_MAX,
                )
            )
        number = False
        if company.fsm_day_signer_id_mode == "name_id":
            number = blob.get("signer_id_number", "").strip()
            if not number:
                raise ValidationError(
                    self.env._(
                        "The identity card or passport number of the signer is missing."
                    )
                )
            if not SIGNER_ID_RE.fullmatch(number):
                raise ValidationError(
                    self.env._(
                        "Write the identity card or passport number (%(min)s to "
                        "%(max)s letters, digits or dashes).",
                        min=SIGNER_ID_MIN,
                        max=SIGNER_ID_MAX,
                    )
                )
        if guess_mimetype(blob["raw"]) != "image/png":
            raise ValidationError(self.env._("The signature must be a PNG image."))
        try:
            json.loads(blob["summary"])
        except ValueError as error:
            raise ValidationError(
                self.env._("The signed summary is not valid.")
            ) from error
        Signature = self.env["fsm.day.signature"].sudo()
        previous = order.sudo().fsm_day_signature_ids.filtered(
            lambda s: s.state == "valid"
        )
        previous.write(
            {
                "state": "superseded",
                "superseded_reason": self.env._("Replaced by a new signature."),
            }
        )
        image = base64.b64encode(blob["raw"])
        signature = Signature.create(
            {
                "order_id": order.id,
                "signer_name": name,
                "signer_id_number": number,
                "image": image,
                "summary_json": blob["summary"],
                "summary_sha256": blob["summary_sha256"],
                "captured_at": change["at"],
                "captured_device_time": change["device_time"],
                "received_at": ctx["received"],
                "device_id": ctx["device_id"][:CLIENT_ID_MAX],
                "device_seq": change["seq"],
                "user_id": self.env.uid,
            }
        )
        order.with_context(fsm_day_phone_change=True).write(
            {"signature": image, "signed_by": name, "signed_on": change["at"]}
        )
        order.sudo().message_post(
            body=self.env._("Signed on site by %(name)s.", name=name),
            attachments=[(f"firma-{order.name}.png", blob["raw"])],
            message_type="comment",
            subtype_xmlid="mail.mt_note",
        )
        return {"signature_id": signature.id}

    def _fsm_day_apply_blob(self, kind, order, change, ctx, blob):
        self._fsm_day_blob_checks(blob)
        if kind == "photo":
            return self._fsm_day_apply_photo(order, change, ctx, blob)
        return self._fsm_day_apply_signature(order, change, ctx, blob)
