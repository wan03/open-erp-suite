"""The draft bill built from a reading, its checks, confirmation and the
posting gate (spec R11, R36, R39-R54)."""

import pytz

from odoo import Command, fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL

from ..const import (
    BUYER_ISSUED_TYPES,
    CONSUMER_TYPES,
    CREDIT_FISCAL_TYPES,
    ITBIS_TOLERANCE,
    KEY_TYPES,
    TOTAL_TOLERANCE,
)
from ..tools import textrules, texts, values

GOODS_PRODUCT = "l10n_do_ecf_receiver.product_goods_received"
COST_TAXES = {"goods": "tax_18_property_cost", "services": "tax_18_serv_cost"}
KIND_CODES = {"goods": "1", "services": "2"}
EXEMPT_INDICATOR = "4"
# Values a person need not confirm: they are not used by the bill (R18).
NOT_USED_BY_THE_BILL = ("supplier_name",)
TIMEZONE = "America/Santo_Domingo"


class L10nDoBillReading(models.Model):
    _inherit = "l10n_do_bill.reading"

    # R46.2: the warnings a person saw when confirming.
    acknowledged_by_id = fields.Many2one(
        "res.users", string="Warnings seen by", readonly=True
    )
    acknowledged_at = fields.Datetime(string="Warnings seen at", readonly=True)
    acknowledged_codes = fields.Char(string="Warnings seen", readonly=True)

    # ------------------------------------------------------------------
    # Values
    # ------------------------------------------------------------------

    def _l10n_do_bill_value_records(self):
        self.ensure_one()
        return {record.key: record for record in self.sudo().value_ids}

    def _l10n_do_bill_get(self, key):
        """The current value of `key` as a Python value, or None."""
        record = self._l10n_do_bill_value_records().get(key)
        if not record or not record.value:
            return None
        return values.to_python(values.key_type(key, KEY_TYPES), record.value)

    def _l10n_do_bill_fiscal(self):
        return self._l10n_do_bill_get("fiscal_number") or ""

    def _l10n_do_bill_fiscal_type(self):
        return textrules.fiscal_type(self._l10n_do_bill_fiscal())

    def _l10n_do_bill_is_encf(self):
        return self._l10n_do_bill_fiscal().startswith("E")

    def _l10n_do_bill_is_consumer(self):
        return self._l10n_do_bill_fiscal_type() in CONSUMER_TYPES

    def _l10n_do_bill_rate_rows(self):
        """[(rate, billing indicator)], highest rate first (R43.1)."""
        rates = self.company_id._l10n_do_bill_rates()
        return sorted(rates.items(), reverse=True)

    def _l10n_do_bill_amount(self, key):
        return self._l10n_do_bill_get(key) or 0.0

    def _l10n_do_bill_amount_keys(self, prefix):
        return [
            f"{prefix}{rate}" for rate, _indicator in self._l10n_do_bill_rate_rows()
        ]

    def _l10n_do_bill_known(self, *keys):
        return [key for key in keys if self._l10n_do_bill_get(key) is not None]

    # ------------------------------------------------------------------
    # R11: refusals
    # ------------------------------------------------------------------

    def _l10n_do_bill_refusal(self):
        """R11: own_document or consumer_refused, or None."""
        self.ensure_one()
        company_rnc = self.company_id._l10n_do_bill_rnc()
        labelled = (self.read_notes or {}).get("labelled_rncs") or []
        if labelled and all(rnc == company_rnc for rnc in labelled):
            return "own_document"
        if (
            self._l10n_do_bill_is_consumer()
            and self.company_id.l10n_do_ecf_imp_type32 == "refuse"
        ):
            return "consumer_refused"
        return None

    def _l10n_do_bill_refuse(self, reason):
        self.ensure_one()
        self.sudo().write({"state": "refused", "reason_code": reason, "bill_id": False})

    # ------------------------------------------------------------------
    # R40: header
    # ------------------------------------------------------------------

    def _l10n_do_bill_partners(self, rnc):
        """Receiver R35: commercial entities visible to the company whose vat,
        digits only, is `rnc`."""
        self.ensure_one()
        if not rnc:
            return self.env["res.partner"]
        self.env.flush_all()
        self.env.cr.execute(
            SQL(
                "SELECT id FROM res_partner WHERE active AND vat IS NOT NULL"
                " AND regexp_replace(vat, '[^0-9]', '', 'g') = %s"
                " AND (company_id IS NULL OR company_id = %s)",
                rnc,
                self.company_id.id,
            )
        )
        ids = [row[0] for row in self.env.cr.fetchall()]
        return self.env["res.partner"].sudo().browse(ids).commercial_partner_id

    def _l10n_do_bill_currency(self):
        """R24: the value's currency when it is active, else the company's."""
        self.ensure_one()
        code = self._l10n_do_bill_get("currency")
        company_currency = self.company_id.currency_id
        if not code or code == company_currency.name:
            return company_currency
        currency = (
            self.env["res.currency"]
            .sudo()
            .search([("name", "=", code), ("active", "=", True)], limit=1)
        )
        return currency or company_currency

    def _l10n_do_bill_header(self):
        """R40: the bill's header fields from the values."""
        self.ensure_one()
        get = self._l10n_do_bill_get
        kind = textrules.document_kind(self._l10n_do_bill_fiscal())
        partners = self._l10n_do_bill_partners(get("supplier_rnc"))
        fiscal = get("fiscal_number") or False
        header = {
            "move_type": "in_refund" if kind == "credit" else "in_invoice",
            "partner_id": partners.id if len(partners) == 1 else False,
            "ref": fiscal,
            "l10n_do_dgii_fiscal_number": fiscal,
            "invoice_date": get("invoice_date") or False,
            "currency_id": self._l10n_do_bill_currency().id,
        }
        if get("due_date"):
            header["invoice_payment_term_id"] = False
            header["invoice_date_due"] = get("due_date")
        return header

    def _l10n_do_bill_origin(self):
        """R42: the document a note modifies: bills of received e-CF first,
        then hand-typed or read bills. Returns (origin, candidates)."""
        self.ensure_one()
        number = self._l10n_do_bill_get("modified_fiscal_number")
        rnc = self._l10n_do_bill_get("supplier_rnc")
        Move = self.env["account.move"].sudo()
        if not number or not rnc:
            return Move, Move
        origin = (
            self.env["l10n_do_ecf.received"]
            .sudo()
            .search(
                [
                    ("company_id", "=", self.company_id.id),
                    ("supplier_rnc", "=", rnc),
                    ("encf", "=", number),
                    ("bill_id", "!=", False),
                ],
                order="id desc",
                limit=1,
            )
            .bill_id
        )
        if origin:
            return origin, origin
        candidates = (
            Move._l10n_do_ecf_imp_manual_bills(self.company_id, rnc, number)
            - self.bill_id
        )
        if len(candidates) == 1:
            return candidates, candidates
        return Move, candidates

    def _l10n_do_bill_apply_header(self, move):
        """R40, R42: write the header on the draft bill."""
        self.ensure_one()
        header = self._l10n_do_bill_header()
        kind = textrules.document_kind(self._l10n_do_bill_fiscal())
        building = move.with_context(l10n_do_bill_building=True)
        if move.move_type != header["move_type"] and not move.invoice_line_ids:
            building.write({"move_type": header.pop("move_type")})
        header.pop("move_type", None)
        building.write(header)
        if kind in ("credit", "debit"):
            origin, _candidates = self._l10n_do_bill_origin()
            field = "reversed_entry_id" if kind == "credit" else "debit_origin_id"
            if field in move._fields:
                building.write({field: origin.id or False})
        modified = self._l10n_do_bill_get("modified_fiscal_number")
        if modified or kind in ("credit", "debit"):
            building.write({"l10n_do_dgii_modified_fiscal_number": modified or False})

    # ------------------------------------------------------------------
    # R41, R51: lines
    # ------------------------------------------------------------------

    def _l10n_do_bill_kind(self):
        kind = self._l10n_do_bill_get("purchase_kind")
        return kind if kind in KIND_CODES else "services"

    def _l10n_do_bill_taxes(self, indicator, rate):
        """R41, R51: the purchase taxes of a taxable or exempt line."""
        self.ensure_one()
        company = self.company_id
        kind = self._l10n_do_bill_kind()
        Tax = self.env["account.tax"]
        if self._l10n_do_bill_is_consumer() and indicator != EXEMPT_INDICATOR:
            setting = company.l10n_do_ecf_imp_type32
            if not setting:
                return Tax
            if setting == "cost":
                if rate != 18:
                    return Tax
                return (
                    self.env["account.chart.template"]
                    .with_company(company)
                    .ref(COST_TAXES[kind], raise_if_not_found=False)
                    or Tax
                )
        return self.env["l10n_do_ecf.received.tax_map"]._find(
            company, indicator, KIND_CODES[kind]
        )

    def _l10n_do_bill_line_values(self, env):
        """R41: one line per amount, in the order of the table."""
        self.ensure_one()
        number = self._l10n_do_bill_fiscal() or self.name
        product = self.env["product.product"]
        if self._l10n_do_bill_kind() == "goods":
            product = self.env.ref(GOODS_PRODUCT, raise_if_not_found=False) or product
        lines = []

        def line(key, label, amount, taxes):
            values_ = {
                "name": label,
                "quantity": 1.0,
                "price_unit": amount,
                "tax_ids": [Command.set(taxes.ids)],
                "l10n_do_bill_line_key": key,
            }
            if product and key != "total":
                values_["product_id"] = product.id
            lines.append(values_)

        for rate, indicator in self._l10n_do_bill_rate_rows():
            amount = self._l10n_do_bill_get(f"taxable_{rate}")
            if amount and amount > 0:
                line(
                    f"taxable_{rate}",
                    texts.line_label(env, "taxable", number, rate),
                    amount,
                    self._l10n_do_bill_taxes(indicator, rate),
                )
        exempt = self._l10n_do_bill_get("exempt")
        if exempt and exempt > 0:
            line(
                "exempt",
                texts.line_label(env, "exempt", number),
                exempt,
                self._l10n_do_bill_taxes(EXEMPT_INDICATOR, 0),
            )
        total = self._l10n_do_bill_get("total")
        if not lines and total:
            line(
                "total",
                texts.line_label(env, "total", number),
                total,
                self.env["account.tax"],
            )
        return lines

    def _l10n_do_bill_build_lines(self, move):
        """R41, R46.5: replace the bill's product lines by lines built from
        the values."""
        self.ensure_one()
        env = self._l10n_do_bill_env()
        building = move.with_env(env).with_context(l10n_do_bill_building=True)
        old = move.invoice_line_ids.filtered(
            lambda line: line.display_type == "product"
        )
        commands = [Command.unlink(line.id) for line in old]
        commands += [
            Command.create(values_) for values_ in self._l10n_do_bill_line_values(env)
        ]
        building.write(
            {"invoice_line_ids": commands, "l10n_do_bill_lines_changed": False}
        )

    def _l10n_do_bill_fill_bill(self, move):
        """R40-R42: header and lines of a new read bill."""
        self.ensure_one()
        self._l10n_do_bill_apply_header(move)
        self._l10n_do_bill_build_lines(move)

    # ------------------------------------------------------------------
    # R44: checks
    # ------------------------------------------------------------------

    def _l10n_do_bill_today(self):
        return fields.Datetime.now().astimezone(pytz.timezone(TIMEZONE)).date()

    def _l10n_do_bill_latest_dgii_check(self):
        self.ensure_one()
        checks = self.bill_id.sudo().l10n_do_bill_dgii_check_ids
        return checks.sorted(lambda c: (c.checked_at, c.id), reverse=True)[:1]

    def _l10n_do_bill_expired(self):
        """R44 ncf_expired: (issue date, expiry) when it holds, else None."""
        self.ensure_one()
        issued = self._l10n_do_bill_get("invoice_date")
        expiry = self._l10n_do_bill_get("ncf_expiry")
        if not issued or not expiry:
            return None
        if (
            self._l10n_do_bill_fiscal_type()
            in self.company_id._l10n_do_bill_non_expiring()
        ):
            return None
        return (issued, expiry) if issued > expiry else None

    def _l10n_do_bill_wanted_checks(self):
        """R44: {(code, check key): (severity, params)} that hold now."""
        self.ensure_one()
        wanted = {}

        def add(code, severity, params=None, key=""):
            wanted[(code, key)] = (severity, params or {})

        self._l10n_do_bill_value_checks(add)
        self._l10n_do_bill_amount_checks(add)
        if self.bill_id:
            self._l10n_do_bill_bill_checks(add)
        return wanted

    def _l10n_do_bill_value_checks(self, add):
        """R44: the checks on the values themselves."""
        self._l10n_do_bill_identity_checks(add)
        self._l10n_do_bill_date_checks(add)
        notes = self.read_notes or {}
        records = self._l10n_do_bill_value_records()
        fiscal = self._l10n_do_bill_fiscal()
        currency = records.get("currency")
        if (
            currency
            and currency.value
            and currency.source != "user"
            and currency.value != self._l10n_do_bill_currency().name
        ):
            add("currency_unknown", "warning", {"currency": currency.value})
        for failure in notes.get("layout_failed") or []:
            add("layout_rule_failed", "warning", failure, failure.get("key", ""))
        if fiscal.startswith("E") and not self._l10n_do_bill_xml_backed():
            add("xml_missing", "info")
        latest = self._l10n_do_bill_latest_dgii_check() if self.bill_id else None
        if latest and latest.result != "valid":
            add("dgii_check_failed", "error", {"result": latest.result})

    def _l10n_do_bill_identity_checks(self, add):
        """R44: RNCs, fiscal numbers and the buyer."""
        get = self._l10n_do_bill_get
        notes = self.read_notes or {}
        records = self._l10n_do_bill_value_records()
        company = self.company_id
        fiscal = self._l10n_do_bill_fiscal()
        fiscal_type = self._l10n_do_bill_fiscal_type()
        for key in ("supplier_rnc", "buyer_rnc"):
            rnc = get(key)
            if rnc and not textrules.valid_rnc(rnc):
                add("rnc_check_digit", "warning", {"rnc": rnc}, key)
        if not fiscal:
            add("fiscal_number_missing", "warning")
        for key in ("fiscal_number", "modified_fiscal_number"):
            number = get(key)
            if number and not textrules.FISCAL_606_RE.match(number):
                add("fiscal_number_invalid", "error", {"number": number}, key)
        if fiscal_type in BUYER_ISSUED_TYPES:
            add("type_from_buyer", "error", {"type": fiscal_type})
        several = notes.get("several_fiscal_numbers") or []
        fiscal_record = records.get("fiscal_number")
        if (
            several
            and fiscal_record
            and fiscal_record.source == "text"
            and fiscal_record.state == "suggested"
        ):
            add("several_fiscal_numbers", "warning", {"numbers": several})
        buyer = get("buyer_rnc")
        if buyer and buyer != company._l10n_do_bill_rnc():
            add("buyer_other", "error", {"rnc": buyer})
        if fiscal_type in CREDIT_FISCAL_TYPES and not buyer:
            add("buyer_missing", "warning")

    def _l10n_do_bill_date_checks(self, add):
        """R44, R50.3: dates, the expired sequence and the settings needed."""
        get = self._l10n_do_bill_get
        company = self.company_id
        issued = get("invoice_date")
        if not issued:
            add("date_missing", "error")
        elif issued > self._l10n_do_bill_today():
            add("date_future", "error", {"date": issued.isoformat()})
        expired = self._l10n_do_bill_expired()
        if expired:
            p2 = company.l10n_do_bill_p2_expired
            add(
                "ncf_expired",
                "warning" if p2 == "warn" else "error",
                {"date": expired[0].isoformat(), "expiry": expired[1].isoformat()},
            )
            if not p2:
                add("setting_needed", "error", {"setting": "p2_expired"}, "p2_expired")
        if self._l10n_do_bill_is_consumer() and not company.l10n_do_ecf_imp_type32:
            add("setting_needed", "error", {"setting": "type32"}, "type32")

    def _l10n_do_bill_amount_checks(self, add):
        get = self._l10n_do_bill_get
        notes = self.read_notes or {}
        taxable_keys = self._l10n_do_bill_amount_keys("taxable_")
        itbis_keys = self._l10n_do_bill_amount_keys("itbis_")
        for rate, _indicator in self._l10n_do_bill_rate_rows():
            base = get(f"taxable_{rate}")
            itbis = get(f"itbis_{rate}")
            if base is None and itbis is None:
                continue
            expected = round((base or 0.0) * rate / 100, 2)
            if abs((itbis or 0.0) - expected) > ITBIS_TOLERANCE:
                add(
                    "itbis_mismatch",
                    "error",
                    {
                        "rate": rate,
                        "itbis": itbis or 0.0,
                        "base": base or 0.0,
                        "expected": expected,
                    },
                    str(rate),
                )
        unknown = notes.get("itbis_rate_unknown")
        if unknown and not self._l10n_do_bill_known(*taxable_keys, *itbis_keys):
            add("itbis_rate_unknown", "error", unknown)
        parts = self._l10n_do_bill_known(*taxable_keys, "exempt", *itbis_keys)
        total = get("total")
        if total is not None and parts:
            amount_sum = round(
                sum(
                    self._l10n_do_bill_amount(key)
                    for key in (
                        *taxable_keys,
                        "exempt",
                        *itbis_keys,
                        "tip",
                        "other_taxes",
                    )
                ),
                2,
            )
            if abs(amount_sum - total) > TOTAL_TOLERANCE:
                add("total_mismatch", "error", {"sum": amount_sum, "total": total})
        if total is not None and not self._l10n_do_bill_known(*taxable_keys, "exempt"):
            if self._l10n_do_bill_fiscal()[:1] in ("B", "E"):
                add("tax_breakdown_missing", "error")
            else:
                add("no_tax_breakdown", "info")

    def _l10n_do_bill_bill_checks(self, add):
        """R44: the checks that compare the values with the bill."""
        move = self.bill_id.sudo()
        get = self._l10n_do_bill_get
        rnc = get("supplier_rnc")
        partner = move.partner_id.commercial_partner_id
        if not partner:
            if not rnc:
                add("rnc_missing", "error")
            else:
                partners = self._l10n_do_bill_partners(rnc)
                if len(partners) > 1:
                    add(
                        "supplier_ambiguous",
                        "error",
                        {
                            "rnc": rnc,
                            "partners": ", ".join(partners.mapped("display_name")),
                        },
                    )
                else:
                    add("supplier_not_found", "error", {"rnc": rnc})
        elif rnc:
            partner_rnc = "".join(ch for ch in partner.vat or "" if ch.isdigit())
            if partner_rnc != rnc:
                add(
                    "supplier_differs",
                    "error",
                    {"partner_rnc": partner_rnc, "rnc": rnc},
                )
        kind = textrules.document_kind(self._l10n_do_bill_fiscal())
        if kind in ("credit", "debit"):
            origin = (
                move.reversed_entry_id
                if kind == "credit"
                else (
                    move.debit_origin_id if "debit_origin_id" in move._fields else None
                )
            )
            if not origin:
                add(
                    "reference_not_found",
                    "warning",
                    {"number": get("modified_fiscal_number") or "-"},
                )
        self._l10n_do_bill_tax_line_checks(move, add)
        self._l10n_do_bill_differs(move, add)

    def _l10n_do_bill_tax_line_checks(self, move, add):
        get = self._l10n_do_bill_get
        tax_lines = move.line_ids.filtered(lambda line: line.display_type == "tax")

        def tax_amount(categories):
            lines = tax_lines.filtered(
                lambda line: line.tax_line_id.l10n_do_dgii_category in categories
            )
            return abs(sum(lines.mapped("amount_currency")))

        tip = get("tip")
        if tip and tip > 0 and abs(tax_amount(("legal_tip",)) - tip) > TOTAL_TOLERANCE:
            add("tip_present", "error", {"amount": tip})
        others = get("other_taxes")
        if (
            others
            and others > 0
            and abs(tax_amount(("isc", "other")) - others) > TOTAL_TOLERANCE
        ):
            add("other_taxes_present", "error", {"amount": others})
        consumer_waiting = (
            self._l10n_do_bill_is_consumer()
            and not self.company_id.l10n_do_ecf_imp_type32
        )
        for line in move.invoice_line_ids:
            key = line.l10n_do_bill_line_key or ""
            if not key.startswith(("taxable_", "exempt")) or line.tax_ids:
                continue
            if consumer_waiting and key.startswith("taxable_"):
                continue
            add("tax_unmapped", "error", {"key": key}, key)

    def _l10n_do_bill_differs(self, move, add):
        """R44 bill_differs: untaxed, tax and total of the bill against the
        document."""
        taxable_keys = self._l10n_do_bill_amount_keys("taxable_")
        itbis_keys = self._l10n_do_bill_amount_keys("itbis_")
        amount = self._l10n_do_bill_amount
        rows = []
        if self._l10n_do_bill_known(*taxable_keys, "exempt"):
            document = round(sum(amount(k) for k in (*taxable_keys, "exempt")), 2)
            rows.append(("untaxed", move.amount_untaxed, document))
        if self._l10n_do_bill_known(*itbis_keys, "tip", "other_taxes"):
            document = round(
                sum(amount(k) for k in (*itbis_keys, "tip", "other_taxes")), 2
            )
            rows.append(("tax", move.amount_tax, document))
        total = self._l10n_do_bill_get("total")
        if total is not None:
            rows.append(("total", move.amount_total, total))
        rows = [
            (figure, bill, document)
            for figure, bill, document in rows
            if abs(bill - document) > TOTAL_TOLERANCE
        ]
        if rows:
            add("bill_differs", "error", {"figures": rows})

    def _l10n_do_bill_xml_backed(self):
        self.ensure_one()
        move = self.bill_id.sudo()
        return bool(
            move
            and "l10n_do_ecf_rcv_received_id" in move._fields
            and move.l10n_do_ecf_rcv_received_id
        )

    def _l10n_do_bill_sync_checks(self):
        """R44: raise what holds, close what no longer holds (by the current
        user when a person made the change)."""
        for reading in self:
            wanted = reading._l10n_do_bill_wanted_checks()
            Check = self.env["l10n_do_bill.reading.check"].sudo()
            existing = {}
            for check in reading.sudo().check_ids.filtered("is_open"):
                key = (check.code, check.check_key or "")
                if key in wanted and key not in existing:
                    existing[key] = check
                elif check.code not in INFO_ONLY:
                    check.write(reading._l10n_do_bill_closing_values())
            for key, (severity, params) in wanted.items():
                check = existing.get(key)
                if check:
                    if check.severity != severity or check.params != params:
                        check.write({"severity": severity, "params": params})
                    continue
                Check.create(
                    {
                        "reading_id": reading.id,
                        "code": key[0],
                        "check_key": key[1] or False,
                        "severity": severity,
                        "params": params,
                    }
                )
            reading._l10n_do_bill_setting_activity(wanted)

    def _l10n_do_bill_closing_values(self):
        person = not self.env.su and not self.env.user._is_superuser()
        return {
            "is_open": False,
            "closed_by_id": self.env.user.id if person else False,
            "closed_at": fields.Datetime.now(),
        }

    def _l10n_do_bill_open_checks(self, severity):
        self.ensure_one()
        return self.sudo().check_ids.filtered(
            lambda check: check.is_open and check.severity == severity
        )

    # ------------------------------------------------------------------
    # R50.3: the activity for the accounting managers
    # ------------------------------------------------------------------

    def _l10n_do_bill_setting_activity(self, wanted):
        self.ensure_one()
        settings = [
            params["setting"]
            for (code, _key), (_severity, params) in wanted.items()
            if code == "setting_needed"
        ]
        if not settings:
            return
        company = self.company_id.sudo()
        today = self._l10n_do_bill_today().isoformat()
        done = [
            item
            for item in (company.l10n_do_bill_setting_notified or "").split(",")
            if item.endswith(today)
        ]
        new = [key for key in settings if f"{key}:{today}" not in done]
        if not new:
            return
        managers = (
            self.env["res.users"]
            .sudo()
            .search(
                [
                    (
                        "group_ids",
                        "in",
                        self.env.ref("account.group_account_manager").id,
                    ),
                    ("company_ids", "in", company.id),
                    ("share", "=", False),
                ]
            )
        )
        for key in new:
            for manager in managers:
                env = self.with_context(lang=manager.lang or "en_US").env
                self.sudo().activity_schedule(
                    "mail.mail_activity_data_todo",
                    user_id=manager.id,
                    summary=env._("Choose the bill reading settings"),
                    note=texts.setting_name(env, key),
                )
            done.append(f"{key}:{today}")
        company.l10n_do_bill_setting_notified = ",".join(done)

    # ------------------------------------------------------------------
    # R46: confirmation
    # ------------------------------------------------------------------

    def _l10n_do_bill_update_state(self):
        """R46.4: confirmed when every value used by the bill is confirmed or
        edited and no error is open; back to review otherwise."""
        for reading in self:
            if reading.state not in ("to_review", "confirmed"):
                continue
            pending = reading.sudo().value_ids.filtered(
                lambda value: value.value
                and value.key not in NOT_USED_BY_THE_BILL
                and value.state not in ("confirmed", "edited")
            )
            errors = reading._l10n_do_bill_open_checks("error")
            state = "confirmed" if not pending and not errors else "to_review"
            if state != reading.state:
                reading.sudo().state = state

    def _l10n_do_bill_refresh(self):
        """After a value, the bill or a setting changed: checks and state."""
        readings = self.filtered(lambda r: r.state in ("to_review", "confirmed"))
        readings._l10n_do_bill_sync_checks()
        readings._l10n_do_bill_update_state()

    def _l10n_do_bill_check_can_confirm(self):
        """R46.1: refused while an error is open; the message lists them."""
        self.ensure_one()
        self.check_access("read")
        if not self.env.user.has_group("account.group_account_invoice"):
            raise UserError(self.env._("Only invoicing users can confirm values."))
        if self.state not in ("to_review", "confirmed"):
            raise UserError(self.env._("There are no values to confirm."))
        errors = self._l10n_do_bill_open_checks("error")
        if errors:
            raise UserError(
                self.env._(
                    "The values cannot be confirmed while these errors are open:\n"
                    "%(errors)s",
                    errors="\n".join(
                        f"- {message}"
                        for message in errors.with_env(self.env).mapped("message")
                    ),
                )
            )

    def _l10n_do_bill_confirm_all(self, codes=None):
        """R46.2: confirm every suggested value, and keep the warnings seen."""
        self.ensure_one()
        self._l10n_do_bill_check_can_confirm()
        now = fields.Datetime.now()
        self.sudo().value_ids.filtered(
            lambda value: value.value and value.state == "suggested"
        ).write(
            {"state": "confirmed", "changed_by_id": self.env.uid, "changed_at": now}
        )
        if codes:
            self.sudo().write(
                {
                    "acknowledged_by_id": self.env.uid,
                    "acknowledged_at": now,
                    "acknowledged_codes": ",".join(codes),
                }
            )
        self._l10n_do_bill_refresh()

    def action_l10n_do_bill_confirm_values(self):
        """R46.2: "Confirm values": the warnings dialog when warnings are open,
        else confirm at once."""
        self.ensure_one()
        self._l10n_do_bill_check_can_confirm()
        if self._l10n_do_bill_open_checks("warning"):
            return {
                "type": "ir.actions.act_window",
                "name": self.env._("Confirm values"),
                "res_model": "l10n_do_bill.confirm",
                "view_mode": "form",
                "target": "new",
                "context": {"default_reading_id": self.id},
            }
        self._l10n_do_bill_confirm_all()
        return None

    # ------------------------------------------------------------------
    # R46.3, R46.5: edits
    # ------------------------------------------------------------------

    def _l10n_do_bill_user_detail(self):
        moment = fields.Datetime.context_timestamp(self, fields.Datetime.now())
        return {"user": self.env.user.name, "time": moment.strftime("%d/%m/%Y %H:%M")}

    def _l10n_do_bill_set_value(self, key, value, from_bill=False):
        """R46.3: a person's value: source user, state edited; the value it
        replaces becomes an alternative. Then the bill follows, unless the
        change came from the bill."""
        self.ensure_one()
        record = self._l10n_do_bill_value_records().get(key)
        if not record:
            raise UserError(self.env._("This document has no value %s.", key))
        alternatives = list(record.alternatives or [])
        if record.value and record.source != "user" and record.value != value:
            alternatives.insert(
                0,
                {
                    "value": record.value,
                    "source": record.source,
                    "confidence": record.confidence,
                    "detail_code": record.detail_code,
                    "detail_params": record.detail_params,
                },
            )
        record.write(
            {
                "value": value or False,
                "source": "user",
                "confidence": "high",
                "state": "edited",
                "detail_code": "user",
                "detail_params": self._l10n_do_bill_user_detail(),
                "changed_by_id": self.env.uid,
                "changed_at": fields.Datetime.now(),
                "alternatives": alternatives or False,
            }
        )
        if not from_bill and self.bill_id and self.bill_id.state == "draft":
            self._l10n_do_bill_value_to_bill(key)
        self._l10n_do_bill_refresh()

    def _l10n_do_bill_value_to_bill(self, key):
        """R46.3, R46.5: the bill follows an edited value."""
        self.ensure_one()
        move = self.bill_id
        building = move.with_context(l10n_do_bill_building=True)
        header = self._l10n_do_bill_header()
        fields_of = {
            "supplier_rnc": ("partner_id",),
            "fiscal_number": ("ref", "l10n_do_dgii_fiscal_number"),
            "invoice_date": ("invoice_date",),
            "due_date": ("invoice_payment_term_id", "invoice_date_due"),
            "currency": ("currency_id",),
        }
        if key in fields_of:
            building.write(
                {name: header[name] for name in fields_of[key] if name in header}
            )
        if key in ("fiscal_number", "modified_fiscal_number", "supplier_rnc"):
            self._l10n_do_bill_apply_header(move)
        amount_keys = (
            *self._l10n_do_bill_amount_keys("taxable_"),
            "exempt",
            "total",
            "purchase_kind",
            "fiscal_number",
        )
        if key in amount_keys and not move.l10n_do_bill_lines_changed:
            self._l10n_do_bill_build_lines(move)

    def _l10n_do_bill_bill_edited(self, changes):
        """R46.3: fields a person changed on the bill: {value key: value}."""
        self.ensure_one()
        for key, value in changes.items():
            self._l10n_do_bill_set_value(key, value, from_bill=True)
        self._l10n_do_bill_refresh()

    # ------------------------------------------------------------------
    # R47: the posting gate
    # ------------------------------------------------------------------

    def _l10n_do_bill_post_causes(self, env):
        """R47: the texts of every cause that refuses posting."""
        self.ensure_one()
        company = self.company_id
        causes = []
        if self.state != "confirmed":
            causes.append(("post_not_confirmed", {}))
        fiscal = self._l10n_do_bill_fiscal()
        needs = []
        if self._l10n_do_bill_is_consumer() and not company.l10n_do_ecf_imp_type32:
            needs.append("type32")
        expired_open = self._l10n_do_bill_open_checks("error").filtered(
            lambda c: c.code == "ncf_expired"
        ) or self._l10n_do_bill_open_checks("warning").filtered(
            lambda c: c.code == "ncf_expired"
        )
        if expired_open and not company.l10n_do_bill_p2_expired:
            needs.append("p2_expired")
        latest = self._l10n_do_bill_latest_dgii_check()
        valid = latest.result == "valid" if latest else False
        if fiscal.startswith("E") and not self._l10n_do_bill_xml_backed():
            p1 = company.l10n_do_bill_p1_printout
            if not p1:
                needs.append("p1_printout")
            elif p1 == "wait_xml":
                causes.append(("post_wait_xml", {}))
            elif not valid:
                causes.append(("post_needs_check", {}))
        elif fiscal[:1] in ("B", "A", "P", "Q"):
            p3 = company.l10n_do_bill_p3_check_record
            if not p3:
                needs.append("p3_check_record")
            elif p3 == "required" and not valid:
                causes.append(("post_needs_check", {}))
        for setting in needs:
            causes.insert(
                1 if causes and causes[0][0] == "post_not_confirmed" else 0,
                ("post_setting", {"setting": setting}),
            )
        if expired_open and company.l10n_do_bill_p2_expired == "block":
            causes.append(("post_expired", {}))
        return [texts.post_text(env, code, params) for code, params in causes]

    # ------------------------------------------------------------------
    # R50.4: a setting was chosen
    # ------------------------------------------------------------------

    def _l10n_do_bill_setting_chosen(self, keys):
        """R50.4: S1 decides the taxes of the ITBIS lines the module built and
        no person changed; the note setting_applied says so."""
        for reading in self:
            move = reading.bill_id
            if not move or move.state != "draft":
                continue
            wanted_before = reading.sudo().check_ids.filtered(
                lambda c: c.is_open and c.code == "setting_needed"
            )
            waited = {c.check_key for c in wanted_before}
            if (
                "type32" in keys
                and "type32" in waited
                and not move.l10n_do_bill_lines_changed
            ):
                reading._l10n_do_bill_build_lines(move)
                env = reading._l10n_do_bill_env()
                move.sudo()._message_log(
                    body=env._(
                        'The setting "%(setting)s" was applied to this draft.',
                        setting=texts.setting_name(env, "type32"),
                    )
                )
            reading._l10n_do_bill_refresh()


INFO_ONLY = ("encrypted", "no_text", "pages_cut", "text_cut", "qr_drawn_not_searched")
