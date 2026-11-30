"""DGII's status of a received e-CF (spec R30-R32, R49, R50)."""

from datetime import datetime, timedelta

from odoo import fields, models
from odoo.tools import float_compare

from odoo.addons.l10n_do_ecf.models.l10n_do_ecf_client import (
    DgiiError,
    extract_message,
)

from ..const import DGII_CHECK_DELAYS, DGII_CHECK_LATER, DGII_CHECK_STOP_DAYS

STATUS_PATH = "consultaestado/api/consultas/estado"
# R30: codigo 0 (DGII does not find the document) is not a final answer; the
# status stays pending (maintainer decision: no separate "not found" status).
CODE_STATES = {0: "pending", 1: "accepted", 2: "rejected"}
DATE_FORMATS = ("%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y")


def _dgii_date(value):
    """DGII's fechaEmision, in any of its usual formats (time part ignored)."""
    text = str(value or "").strip()
    for pattern in DATE_FORMATS:
        try:
            return datetime.strptime(text[:10], pattern).date()
        except ValueError:
            continue
    return None


def _answer_text(data):
    """R30: DGII's estado and mensaje texts, as shown on the record and the bill."""
    estado = str(data.get("estado") or "").strip()
    mensaje = data.get("mensaje")
    if isinstance(mensaje, list | tuple):
        mensaje = "; ".join(
            str(item.get("valor") if isinstance(item, dict) else item)
            for item in mensaje
            if item
        )
    mensaje = str(mensaje or "").strip()
    return " - ".join(filter(None, [estado, mensaje]))[:500]


def _amount_text(value):
    """DGII's montoTotal written with two decimals when it is a number."""
    try:
        return f"{float(value):.2f}"
    except (TypeError, ValueError):
        return str(value)


class L10nDoEcfReceivedDgii(models.AbstractModel):
    """Methods of the received e-CF for DGII status."""

    _name = "l10n_do_ecf.received.dgii.mixin"
    _description = "Received e-CF: DGII status"

    def _check_dgii_status(self, manual=False):
        """R30: ask DGII's consultaestado about the document."""
        self.ensure_one()
        if self.receipt_state != "received":
            return
        if self.environment == "certecf":
            # R32: DGII does not publish this service in certification.
            self.write({"dgii_state": "not_checkable", "dgii_next_check_at": False})
            return
        company = self.company_id
        url = company._l10n_do_ecf_dgii_url(STATUS_PATH, environment=self.environment)
        params = {
            "rncemisor": self.supplier_rnc,
            "ncfelectronico": self.encf,
            "rnccomprador": self.buyer_rnc,
            "codigoseguridad": self.security_code,
        }
        now = fields.Datetime.now()
        try:
            response = self.env["l10n_do_ecf.client"]._call(
                company, "GET", url, params=params, environment=self.environment
            )
        except DgiiError as error:
            # R30: an error does not replace the last answer shown.
            self.write({"dgii_error": error.message})
            self._plan_next_dgii_check(now, manual)
            return
        verdict, data = self._dgii_verdict(response)
        if verdict is None:
            # Unknown answers are retried like a transport failure (R30).
            self.write(
                {
                    "dgii_error": self.env._(
                        "Unexpected answer: %s", extract_message(response.content)
                    )
                }
            )
            self._plan_next_dgii_check(now, manual)
            return
        self.write(
            {
                "dgii_answer": response.content.decode("utf-8", "replace")[:4000],
                "dgii_answer_at": now,
                "dgii_last_answer": _answer_text(data),
                "dgii_error": False,
            }
        )
        if verdict == "pending":
            # R30, R32: DGII does not find the document yet; keep checking.
            self._plan_next_dgii_check(now, manual)
            return
        self.write(
            {
                "dgii_state": verdict,
                "dgii_last_check_at": now,
                "dgii_check_count": self.dgii_check_count + 1,
                "dgii_next_check_at": False,
            }
        )
        if verdict in ("accepted", "accepted_conditional"):
            self._compare_dgii_data(data)
        elif verdict == "rejected":
            self._on_dgii_rejected()

    def _dgii_verdict(self, response):
        """R30: codigo 0 pending (not found yet), 1 accepted, 2 rejected; the
        estado text "Aceptado Condicional" is conditionally accepted. Anything
        else: None."""
        if response.status_code != 200:
            return None, None
        try:
            data = response.json()
        except ValueError:
            return None, None
        if not isinstance(data, dict):
            return None, None
        estado = str(data.get("estado") or "").strip().lower()
        if estado == "aceptado condicional":
            return "accepted_conditional", data
        try:
            code = int(str(data.get("codigo")).strip())
        except (TypeError, ValueError):
            return None, data
        return CODE_STATES.get(code), data

    def _plan_next_dgii_check(self, now, manual=False):
        """R32: 1, 5, 15 and 60 minutes, then every 6 hours; stop after 10 days."""
        count = self.dgii_check_count + 1
        values = {"dgii_last_check_at": now, "dgii_check_count": count}
        received = self.received_at or now
        if not manual and now - received >= timedelta(days=DGII_CHECK_STOP_DAYS):
            values.update({"dgii_state": "unconfirmed", "dgii_next_check_at": False})
            self.write(values)
            message = self.env._(
                "DGII gave no final answer about e-CF %s within 10 days.", self.encf
            )
            self._add_reason("dgii_unconfirmed", message)
            self._schedule_review(message)
            return
        # The first check is one minute after reception; then 5, 15 and 60.
        delay = (
            DGII_CHECK_DELAYS[count]
            if count < len(DGII_CHECK_DELAYS)
            else DGII_CHECK_LATER
        )
        if not (manual and self.dgii_state != "pending"):
            values["dgii_next_check_at"] = now + timedelta(minutes=delay)
        self.write(values)

    def _compare_dgii_data(self, data):
        """R31: DGII's montoTotal, fechaEmision and codigoSeguridad against the
        received XML."""
        dgii_total = data.get("montoTotal")
        dgii_date = data.get("fechaEmision")
        dgii_code = data.get("codigoSeguridad")
        self.write(
            {
                "dgii_total": "" if dgii_total is None else str(dgii_total),
                "dgii_issue_date": "" if dgii_date is None else str(dgii_date),
                "dgii_security_code": "" if dgii_code is None else str(dgii_code),
            }
        )
        # (what differs, as a stable key; the same in words)
        differences = []
        if dgii_total is not None:
            try:
                total = float(dgii_total)
            except (TypeError, ValueError):
                total = None
            if total is None or float_compare(
                total, self.total_amount, precision_digits=2
            ):
                differences.append(
                    (
                        f"total={_amount_text(dgii_total)}",
                        self.env._(
                            "total %(dgii)s (document: %(document)s)",
                            dgii=_amount_text(dgii_total),
                            document=self.total_text,
                        ),
                    )
                )
        parsed_date = _dgii_date(dgii_date)
        if dgii_date is not None and parsed_date != self.issue_date:
            date_key = (
                parsed_date.isoformat() if parsed_date else str(dgii_date).strip()
            )
            differences.append(
                (
                    f"date={date_key}",
                    self.env._(
                        "issue date %(dgii)s (document: %(document)s)",
                        dgii=dgii_date,
                        document=self.issue_date_text,
                    ),
                )
            )
        if dgii_code is not None and str(dgii_code).strip() != self.security_code:
            differences.append(
                (
                    f"code={str(dgii_code).strip()}",
                    self.env._(
                        "security code %(dgii)s (document: %(document)s)",
                        dgii=dgii_code,
                        document=self.security_code,
                    ),
                )
            )
        if differences:
            self._add_dgii_mismatch(
                "dgii:" + "|".join(key for key, _words in differences),
                self.env._(
                    "DGII's data differ: %s",
                    "; ".join(words for _key, words in differences),
                ),
            )

    def _add_dgii_mismatch(self, check_key, message):
        """R31, R60 (issue #99): one reason line per set of differences. A
        re-check that finds the same differences updates the open line instead
        of adding one, and leaves a cleared line cleared; differences that
        change open one new line."""
        lines = self.reason_ids.filtered(lambda r: r.code == "dgii_data_mismatch")

        def same_differences(reason):
            if not reason.check_key:
                # A line written before the key existed: compare the words.
                return reason.message == message
            return reason.check_key == check_key

        same = lines.filtered(same_differences)
        still_open = same.filtered("is_open")
        if still_open:
            still_open.filtered(lambda r: r.message != message).sudo().write(
                {"message": message}
            )
            return still_open
        latest = lines.sorted("id")[-1:]
        if latest and latest in same:
            # Cleared under R31, and DGII's data have not changed since.
            return latest
        return self._add_reason("dgii_data_mismatch", message, check_key=check_key)

    def _on_dgii_rejected(self):
        """R49, R50: reason dgii_rejected and an activity for the responsible."""
        message = self.env._("DGII rejected e-CF %s.", self.encf)
        self._add_reason("dgii_rejected", message)
        self._schedule_review(message)
