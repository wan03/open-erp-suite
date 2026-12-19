"""Rows, findings and figures of one DGII period report (spec sections B-M).

The builder reads posted moves and their reconciliations and writes nothing on
them (R93). It returns plain dictionaries; the report model stores them.
"""

import calendar
from collections import defaultdict
from datetime import date

from babel.core import get_global

from odoo.tools import float_compare, float_is_zero, float_round

from ..const import (
    ABROAD_TYPES,
    AMOUNT_COLUMNS,
    B_TYPES,
    COUNTRY_OVERRIDES,
    CREDIT_NOTE_TYPES,
    DGII_COUNTRY_CODES,
    FORMAT_FIELDS,
    FORMAT_RE,
    GOVERNMENT_ECF_FROM,
    GOVERNMENT_ECF_ISR_TYPE,
    GOVERNMENT_ECF_PREFIX,
    ISR_CATTLE_EXPENSE_TYPE,
    ISR_CATTLE_NCF,
    ISR_CATTLE_TYPE,
    ISR_MAX_RATES,
    JOURNAL_METHOD_606,
    NON_REGISTERED_TYPES,
    NOTE_TYPES_B,
    NOTE_TYPES_E,
    OWN_ID_TYPES_606,
    WITHHOLDING_CATEGORIES,
    field_shape_ok,
    is_electronic,
    ncf_type,
    normalize_ncf,
)
from .account_move import CUSTOMER_TYPES, VENDOR_TYPES, partner_identification

FORMAT_MOVE_TYPES = {
    "606": VENDOR_TYPES,
    "607": CUSTOMER_TYPES,
    "609": ("in_invoice",),
}
COUNTERPART_ACCOUNT_TYPES = ("asset_receivable", "liability_payable")
PAYMENT_JOURNAL_TYPES = ("bank", "cash", "credit")
PAYMENT_607_KEYS = ("cash", "bank", "card", "barter", "other")
NCF_FIELDS = {"606": "f606_04", "607": "f607_03", "608": "f608_01"}
# R39: a withholding field needs its date field.
WITHHOLDING_DATE_FIELDS = {
    "606": ("f606_07", ("f606_12", "f606_18")),
    "607": ("f607_07", ("f607_10", "f607_12")),
    "609": ("f609_11", ("f609_13",)),
}


def period_bounds(period):
    year, month = int(period[:4]), int(period[4:])
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


def round2(value):
    return float_round(value or 0.0, precision_digits=2, rounding_method="HALF-UP")


def fmt_amount(value, always=False):
    """R34, R35"""
    value = round2(value)
    if float_is_zero(value, precision_digits=2):
        return "0.00" if always else ""
    return f"{value:.2f}"


def fmt_date(value):
    """R74"""
    return value.strftime("%Y%m%d") if value else ""


def fmt_money(value):
    return f"{round2(value):,.2f}"


def text_amount(text):
    """The value of an amount field as written in the file (0.0 when empty)."""
    try:
        return float(text or 0.0)
    except ValueError:
        return 0.0


def isr_limit_amount(base_text, percent):
    """R97: the ISR limit the way DGII's tool computes it, in IEEE 754 doubles:
    the base field's text read as a float, times the rate as a float fraction,
    rounded half-even at cents as round(p * 100.0) / 100.0. Neither decimal
    rounding of the exact product nor round(p, 2) gives DGII's results."""
    product = text_amount(base_text) * (percent / 100.0)
    return round(product * 100.0) / 100.0


def isr_rate(isr_type, period):
    """R96: (base field, percent) of an ISR type in a report period, or None.
    Q17: periods after the last measured one keep the latest rate."""
    entry = ISR_MAX_RATES.get(isr_type)
    if not entry:
        return None
    base_field, rates = entry
    percent = rates[0][1]
    for start, value in rates:
        if period >= start:
            percent = value
    return base_field, percent


def isr_limit(isr_type, period, texts):
    """R96, R97: the ISR limit of a 606 row, given the texts of its fields.
    Returns None for an unknown type, else a dict with the base field, its text,
    the percent and the limit."""
    found = isr_rate(isr_type, period)
    if not found:
        return None
    base_field, percent = found
    base_text = texts.get(base_field) or ""
    return {
        "base_field": base_field,
        "base_text": base_text,
        "percent": percent,
        "limit": isr_limit_amount(base_text, percent),
    }


def cents(value):
    return int(round(value * 100.0))


def clean_text(value):
    """R80: no separator or line break inside a text field."""
    return (value or "").replace("|", " ").replace("\r", " ").replace("\n", " ")


_NUMERIC_COUNTRIES = None


def numeric_country_code(alpha2):
    """R86: ISO 3166-1 numeric code of DGII's 609 list, or None."""
    global _NUMERIC_COUNTRIES
    if _NUMERIC_COUNTRIES is None:
        mapping = defaultdict(list)
        for key, value in get_global("territory_aliases").items():
            if len(key) != 3 or not key.isdigit():
                continue
            targets = value.split() if isinstance(value, str) else list(value)
            if len(targets) == 1:
                mapping[targets[0]].append(key)
        _NUMERIC_COUNTRIES = {
            code: keys[0] for code, keys in mapping.items() if len(keys) == 1
        }
    if not alpha2 or alpha2 == "DO":
        return None
    code = COUNTRY_OVERRIDES.get(alpha2) or _NUMERIC_COUNTRIES.get(alpha2)
    return code if code in DGII_COUNTRY_CODES else None


class Withholding:
    __slots__ = ("category", "amount", "date", "tax", "base", "line")

    def __init__(self, category, amount, when, tax, base, line=None):
        self.category = category
        self.amount = amount
        self.date = when
        self.tax = tax
        self.base = base
        # The journal item of the withholding (used by l10n_do_dgii_returns).
        self.line = line


class Document:
    """Facts of one move that every format reads (R21, R26-R30, R33, R36)."""

    def __init__(self, builder, move):
        self.builder = builder
        self.move = move
        self.ncf = move._l10n_do_dgii_reported_ncf()
        self.ncf_type = ncf_type(self.ncf)
        self.modified = move._l10n_do_dgii_reported_modified_ncf()
        self.is_credit_note = move.move_type in ("in_refund", "out_refund")
        self.is_note = bool(self.is_credit_note or move.debit_origin_id)
        self.sign = (
            1 if move.move_type in ("in_invoice", "in_receipt", "out_refund") else -1
        )
        self.services = 0.0
        self.goods = 0.0
        self.taxes = defaultdict(float)
        self.doc_withholdings = []
        self.unclassified = move.env["account.tax"]
        for line in move.line_ids:
            if line.display_type == "product":
                amount = self.sign * line.balance
                if line.product_id.type in ("consu", "combo"):
                    self.goods += amount
                else:
                    self.services += amount
            elif line.tax_line_id:
                tax = line.tax_line_id
                category = tax.l10n_do_dgii_category
                if not category:
                    self.unclassified |= tax
                elif category in WITHHOLDING_CATEGORIES:
                    self.doc_withholdings.append(
                        (
                            category,
                            abs(line.balance),
                            tax,
                            abs(line.tax_base_amount),
                            line,
                        )
                    )
                else:
                    amount = self.sign * line.balance
                    self.taxes[category] += amount
                    if category == "itbis":
                        treatment = tax.l10n_do_dgii_itbis_treatment
                        if treatment == "cost":
                            self.taxes["itbis_cost"] += amount
                        elif treatment == "proportional":
                            self.taxes["itbis_proportional"] += amount
        self.invoiced = self.services + self.goods
        self.gross = (
            self.invoiced
            + self.taxes["itbis"]
            + self.taxes["isc"]
            + self.taxes["other"]
            + self.taxes["legal_tip"]
        )
        self.total = abs(move.amount_total_signed)
        self.found_total = self.gross - sum(w[1] for w in self.doc_withholdings)
        self.counter_lines = move.line_ids.filtered(
            lambda line: line.account_id.account_type in COUNTERPART_ACCOUNT_TYPES
        )
        self.partials = []
        for partial in (
            self.counter_lines.matched_debit_ids | self.counter_lines.matched_credit_ids
        ):
            ours_debit = partial.debit_move_id in self.counter_lines
            ours_credit = partial.credit_move_id in self.counter_lines
            if ours_debit and ours_credit:
                continue
            other = partial.credit_move_id if ours_debit else partial.debit_move_id
            self.partials.append((partial, other.move_id))
        self._withholdings = {}

    # R36
    def settled_amounts(self, as_of):
        total = sum(abs(line.balance) for line in self.counter_lines)
        done = [(p, m) for p, m in self.partials if p.max_date <= as_of]
        return total, done, sum(p.amount for p, _m in done)

    def settlement_date(self, as_of):
        total, done, reconciled = self.settled_amounts(as_of)
        if float_compare(total, reconciled, precision_digits=2) > 0:
            return None
        invoice_date = self.move.invoice_date or self.move.date
        dates = [p.max_date for p, _m in done]
        return max(max(dates) if dates else invoice_date, invoice_date)

    # R37
    def withholdings(self, as_of):
        if as_of in self._withholdings:
            return self._withholdings[as_of]
        result = []
        settled = self.settlement_date(as_of)
        if settled:
            for category, amount, tax, base, line in self.doc_withholdings:
                result.append(Withholding(category, amount, settled, tax, base, line))
        by_payment = defaultdict(float)
        for partial, counterpart in self.partials:
            if partial.max_date > as_of or counterpart.is_invoice(
                include_receipts=True
            ):
                continue
            by_payment[counterpart] += partial.amount
        for payment, reconciled in by_payment.items():
            lines = payment.line_ids.filtered(
                lambda line: line.tax_line_id.l10n_do_dgii_category
                in WITHHOLDING_CATEGORIES
            )
            if not lines or payment.date > as_of:
                continue
            share = self.builder.payment_share(payment, reconciled)
            for line in lines:
                result.append(
                    Withholding(
                        line.tax_line_id.l10n_do_dgii_category,
                        abs(line.balance) * share,
                        payment.date,
                        line.tax_line_id,
                        abs(line.tax_base_amount) * share,
                        line,
                    )
                )
        self._withholdings[as_of] = result
        return result

    def is_payment_entry(self, move):
        return bool(
            move.origin_payment_id
            or move.statement_line_id
            or move.journal_id.type in PAYMENT_JOURNAL_TYPES
        )

    # R42
    def payment_codes_606(self, as_of):
        total, done, reconciled = self.settled_amounts(as_of)
        codes = set()
        for _partial, counterpart in done:
            if counterpart.is_invoice(include_receipts=True):
                codes.add("06")
            elif self.is_payment_entry(counterpart):
                method = counterpart.journal_id.l10n_do_dgii_payment_method or "other"
                codes.add(JOURNAL_METHOD_606[method])
        if float_compare(total, reconciled, precision_digits=2) > 0:
            codes.add("04")
        return codes

    # R43
    def payment_split_607(self, as_of):
        _total, done, _reconciled = self.settled_amounts(as_of)
        split = dict.fromkeys(PAYMENT_607_KEYS, 0.0)
        for partial, counterpart in done:
            key = "other"
            if not counterpart.is_invoice(
                include_receipts=True
            ) and self.is_payment_entry(counterpart):
                method = counterpart.journal_id.l10n_do_dgii_payment_method
                key = method if method in split else "other"
            split[key] += partial.amount
        withheld = sum(w[1] for w in self.doc_withholdings)
        if any(not float_is_zero(v, precision_digits=2) for v in split.values()):
            largest = max(PAYMENT_607_KEYS, key=lambda k: split[k])
            split[largest] += withheld
        split["credit"] = self.gross - sum(split.values())
        return split


class ReportBuilder:
    def __init__(self, report):
        self.report = report
        self.env = report.env
        self.company = report.company_id
        self.format = report.format
        self.first, self.last = period_bounds(report.period)
        self.company_vat = self.company._l10n_do_dgii_vat()
        self.rows = []
        self.findings = []  # report-level
        self._payment_totals = {}
        self.documents = {}

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _(self, message, *args, **kwargs):
        return self.env._(message, *args, **kwargs)

    def finding(self, target, severity, message, field=None, record=None):
        target.append(
            {
                "severity": severity,
                "field_name": field or False,
                "message": message,
                "record": record,
            }
        )

    def payment_share(self, payment, reconciled):
        """R37.2: part of a payment entry's tax lines that belongs to a document."""
        if payment not in self._payment_totals:
            lines = payment.line_ids.filtered(
                lambda line: line.account_id.account_type in COUNTERPART_ACCOUNT_TYPES
            )
            self._payment_totals[payment] = sum(
                p.amount for p in (lines.matched_debit_ids | lines.matched_credit_ids)
            )
        total = self._payment_totals[payment]
        return reconciled / total if total else 0.0

    def prefetch(self, moves):
        """R94: read lines and reconciliations of all documents in batches."""
        lines = moves.line_ids
        partials = lines.matched_debit_ids | lines.matched_credit_ids
        counterparts = partials.debit_move_id | partials.credit_move_id
        counterparts.move_id.line_ids.tax_line_id.mapped("l10n_do_dgii_category")
        counterparts.move_id.journal_id.mapped("l10n_do_dgii_payment_method")
        lines.tax_line_id.mapped("l10n_do_dgii_isr_type")
        lines.product_id.mapped("type")

    def document(self, move):
        if move not in self.documents:
            self.documents[move] = Document(self, move)
        return self.documents[move]

    def base_domain(self, move_types):
        return [
            ("company_id", "=", self.company.id),
            ("state", "=", "posted"),
            ("move_type", "in", list(move_types)),
        ]

    def period_moves(self, move_types):
        return self.env["account.move"].search(
            self.base_domain(move_types)
            + [("date", ">=", self.first), ("date", "<=", self.last)],
            order="invoice_date, id",
        )

    def earlier_moves_reconciled_in_period(self, move_types):
        """Candidates for withholding rows (R38): reconciled during the period."""
        domain = self.base_domain(move_types) + [("date", "<", self.first)]
        Move = self.env["account.move"]
        result = Move
        for side in ("matched_debit_ids", "matched_credit_ids"):
            result |= Move.search(
                domain
                + [
                    (f"line_ids.{side}.max_date", ">=", self.first),
                    (f"line_ids.{side}.max_date", "<=", self.last),
                ]
            )
        return result

    def rows_of(self, doc, isr_only=False):
        """R38: (kind, withholdings) of the rows a document gives in the period."""
        move = doc.move
        withholdings = doc.withholdings(self.last)
        if isr_only:
            withholdings = [w for w in withholdings if w.category == "isr_withholding"]
        if self.first <= move.date <= self.last:
            return [("first", withholdings)]
        if move.date < self.first:
            current = [w for w in withholdings if self.first <= w.date <= self.last]
            if current:
                return [("withholding", current)]
        return []

    def new_row(self, doc, kind, withholdings):
        return {
            "kind": kind,
            "move": doc.move if doc else None,
            "doc": doc,
            "withholdings": withholdings,
            "texts": {},
            "amounts": {},
            "findings": [],
            "ncf": doc.ncf if doc else "",
            "identification": "",
            "date": doc.move.invoice_date if doc else None,
            "line": None,
        }

    # ------------------------------------------------------------------
    # Common checks
    # ------------------------------------------------------------------

    def check_ncf(self, row, field, modified_field=None):
        """R19, R59"""
        doc = row["doc"]
        findings = row["findings"]
        ncf = doc.ncf
        if not ncf:
            self.finding(findings, "error", self._("fiscal number missing"), field)
        elif not FORMAT_RE[self.format].match(ncf):
            if field_shape_ok(ncf):
                message = self._(
                    "NCF type %(type)s not accepted by %(format)s",
                    type=doc.ncf_type,
                    format=self.format,
                )
            else:
                message = self._(
                    "%(ncf)s does not match the NCF pattern of %(format)s",
                    ncf=ncf,
                    format=self.format,
                )
            self.finding(findings, "error", message, field, doc.move)
        if ncf:
            notes = NOTE_TYPES_E if is_electronic(ncf) else NOTE_TYPES_B
            if doc.is_credit_note and doc.ncf_type not in notes:
                self.finding(
                    findings,
                    "error",
                    self._("a credit note needs a note NCF type (03, 04, 33 or 34)"),
                    field,
                    doc.move,
                )
            elif not doc.is_note and doc.ncf_type in notes:
                self.finding(
                    findings,
                    "error",
                    self._(
                        "NCF type %(type)s is a note type, but the document is not a "
                        "credit or debit note",
                        type=doc.ncf_type,
                    ),
                    field,
                    doc.move,
                )
        if modified_field and doc.is_note:
            if not doc.modified:
                self.finding(
                    findings,
                    "error",
                    self._("modified fiscal number missing on a note"),
                    modified_field,
                    doc.move,
                )
            elif not FORMAT_RE[self.format].match(doc.modified):
                self.finding(
                    findings,
                    "error",
                    self._(
                        "modified fiscal number %(ncf)s does not match the NCF "
                        "pattern of %(format)s",
                        ncf=doc.modified,
                        format=self.format,
                    ),
                    modified_field,
                    doc.move,
                )

    def check_identification(self, row, field, ident, id_type, partner, own):
        """R57, R58"""
        findings = row["findings"]
        record = self.company if own else partner
        if not ident:
            self.finding(
                findings, "error", self._("identification missing"), field, record
            )
            return
        if id_type != "3":
            if not ident.isdigit():
                self.finding(
                    findings,
                    "error",
                    self._("identification %s must contain only digits", ident),
                    field,
                    record,
                )
            elif len(ident) not in (9, 11):
                self.finding(
                    findings,
                    "error",
                    self._(
                        "identification %s has a wrong length: an RNC has 9 digits, "
                        "a cédula 11",
                        ident,
                    ),
                    field,
                    record,
                )
            elif ident == "00000000000":
                self.finding(
                    findings,
                    "error",
                    self._("cédula 00000000000 is not accepted"),
                    field,
                    record,
                )
            elif not own and not self.env["res.partner"].check_vat_do(ident):
                self.finding(
                    findings,
                    "warning",
                    self._("identification %s fails the DGII check digit", ident),
                    field,
                    record,
                )

    def check_amounts(self, row):
        """R34, R62: no negative and no too-long amount."""
        for name, text in row["texts"].items():
            if name not in AMOUNT_COLUMNS[self.format]:
                continue
            if text.startswith("-"):
                self.finding(
                    row["findings"],
                    "error",
                    self._("negative amount %s", text),
                    name,
                    row["move"],
                )
            elif len(text) > 12:
                self.finding(
                    row["findings"],
                    "error",
                    self._("amount %s is longer than 12 characters", text),
                    name,
                    row["move"],
                )

    def check_isr_606(self, row):
        """R96-R100: ISR checks from DGII's pre-validator, on the row as written."""
        texts = row["texts"]
        isr = text_amount(texts.get("f606_18"))
        isr_code = texts.get("f606_17") or ""
        if not isr_code and float_is_zero(isr, precision_digits=2):
            self.check_isr_required_606(row)
            return
        if not isr_code or float_is_zero(isr, precision_digits=2):
            # ISR without a single type (R31's error), or R101's type 07 with no
            # amount.
            return
        if isr_code == ISR_CATTLE_TYPE:
            self.check_isr_cattle_606(row)
        found = isr_limit(isr_code, self.report.period, texts)
        if not found:
            return
        base_field = found["base_field"]
        number, base_name = self.field_number_and_name(base_field)
        base = text_amount(found["base_text"])
        if base_field != "f606_10" and float_is_zero(base, precision_digits=2):
            # R98
            if base_field == "f606_09":
                message = self._(
                    "ISR of type %(code)s may only be withheld on goods, and field "
                    "%(number)s %(field)s is zero",
                    code=isr_code,
                    number=number,
                    field=base_name,
                )
            else:
                message = self._(
                    "ISR of type %(code)s may only be withheld on services, and "
                    "field %(number)s %(field)s is zero",
                    code=isr_code,
                    number=number,
                    field=base_name,
                )
            self.finding(row["findings"], "error", message, "f606_18", row["move"])
            return
        limit = found["limit"]
        # R97: compared in cents; equal to the limit passes.
        if cents(isr) > cents(limit):
            self.finding(
                row["findings"],
                "error",
                self._(
                    "ISR withheld %(isr)s is above the limit %(limit)s for ISR type "
                    "%(code)s in period %(period)s: %(rate)s of field %(number)s "
                    "%(field)s (%(base)s)",
                    isr=fmt_money(isr),
                    limit=fmt_money(limit),
                    code=isr_code,
                    period=self.report.period,
                    rate=f"{found['percent']:g} %",
                    number=number,
                    field=base_name,
                    base=fmt_money(base),
                ),
                "f606_18",
                row["move"],
            )

    def field_number_and_name(self, name):
        """Field number and DGII name of a field of this format (Appendix A)."""
        for number, (field, dgii_name, _label) in enumerate(
            FORMAT_FIELDS[self.format], start=1
        ):
            if field == name:
                return number, dgii_name
        return 0, name

    def check_isr_required_606(self, row):
        """R100: services paid to an individual need an ISR withholding type."""
        texts = row["texts"]
        if (
            texts.get("f606_02") != "2"
            # Q18: rows without a payment date are not checked.
            or not texts.get("f606_07")
            or text_amount(texts.get("f606_08")) <= 0
        ):
            return
        if row["doc"].ncf_type in OWN_ID_TYPES_606:
            # Q19: the company's own cédula; the company does not withhold from
            # itself.
            self.finding(
                row["findings"],
                "warning",
                self._(
                    "this row carries the company's own cédula, so no ISR is "
                    "required; DGII may still ask for ISR on services paid to an "
                    "individual"
                ),
                "f606_17",
                row["move"],
            )
            return
        self.finding(
            row["findings"],
            "error",
            self._(
                "DGII requires ISR on services paid to an individual: this row has "
                "services (field 8) and a payment date (field 7) but no ISR "
                "withholding type (field 17)"
            ),
            "f606_17",
            row["move"],
        )

    def check_isr_cattle_606(self, row):
        """R99: the conditions of ISR type 09, each a blocking error."""
        texts = row["texts"]
        findings = row["findings"]
        move = row["move"]
        if texts.get("f606_03") != ISR_CATTLE_EXPENSE_TYPE:
            self.finding(
                findings,
                "error",
                self._(
                    "ISR type %(code)s requires expense type %(expense)s",
                    code=ISR_CATTLE_TYPE,
                    expense=ISR_CATTLE_EXPENSE_TYPE,
                ),
                "f606_03",
                move,
            )
        ncf = texts.get("f606_04") or ""
        if not any(
            ncf.startswith(prefix) and len(ncf) == length
            for prefix, length in ISR_CATTLE_NCF
        ):
            self.finding(
                findings,
                "error",
                self._(
                    "ISR type %s requires an NCF of type 11 in series B (B11) or of "
                    "type 41 in series E (E41)",
                    ISR_CATTLE_TYPE,
                ),
                "f606_04",
                move,
            )
        if texts.get("f606_02") != "2":
            self.finding(
                findings,
                "error",
                self._(
                    "ISR type %s requires a supplier identified by cédula "
                    "(identification type 2)",
                    ISR_CATTLE_TYPE,
                ),
                "f606_02",
                move,
            )

    def check_document(self, row, total_field):
        """R29, R33, R63"""
        doc = row["doc"]
        for tax in doc.unclassified:
            self.finding(
                row["findings"],
                "error",
                self._("tax %s has no DGII category", tax.name),
                total_field,
                tax,
            )
        if round2(abs(doc.total - doc.found_total)) > 0.01:
            self.finding(
                row["findings"],
                "error",
                self._(
                    "amounts by kind do not add up to the document total: "
                    "%(expected)s expected, %(found)s found",
                    expected=fmt_money(doc.total),
                    found=fmt_money(doc.found_total),
                ),
                total_field,
                doc.move,
            )

    def check_dates(self, row, date_field):
        """R39, R63"""
        texts = row["texts"]
        date_name, amount_names = WITHHOLDING_DATE_FIELDS[self.format]
        filled = [
            name for name in amount_names if texts.get(name) not in (None, "", "0.00")
        ]
        if filled and not texts.get(date_name):
            if "f606_12" in filled:
                # DGII's pre-validator: "Si tiene ITBIS Retenido debe Especificar
                # la Fecha de Pago".
                message = self._(
                    "ITBIS withheld (field 12) is reported without a payment date "
                    "(field 7); DGII rejects such a row"
                )
            else:
                message = self._("a withholding is reported without its date")
            self.finding(row["findings"], "error", message, date_name, row["move"])
        when = row["date"]
        if not when:
            self.finding(
                row["findings"], "error", self._("document date missing"), date_field
            )
        elif when > self.last:
            self.finding(
                row["findings"],
                "error",
                self._(
                    "document date %s is after the end of the period", fmt_date(when)
                ),
                date_field,
                row["move"],
            )

    def not_reported(self, move_types):
        """R10, R70: documents without a fiscal number."""
        for move in self.period_moves(move_types):
            if not move._l10n_do_dgii_reported_ncf():
                self.finding(
                    self.findings,
                    "warning",
                    self._("no fiscal number: %s is not reported", move.display_name),
                    None,
                    move,
                )

    # ------------------------------------------------------------------
    # 606 (sections B-H)
    # ------------------------------------------------------------------

    def build_606(self):
        moves = self.period_moves(
            VENDOR_TYPES
        ) | self.earlier_moves_reconciled_in_period(VENDOR_TYPES)
        self.prefetch(moves)
        for move in moves:
            if not move._l10n_do_dgii_reported_ncf():
                continue
            doc = self.document(move)
            for kind, withholdings in self.rows_of(doc):
                # TODO: question 5 on the issue.
                if kind == "withholding" and doc.ncf_type in ABROAD_TYPES:
                    # R40: such a row would carry no withholding field.
                    continue
                self.rows.append(self.row_606(doc, kind, withholdings))
        self.not_reported(VENDOR_TYPES)

    def payment_code_606(self, doc, findings):
        """R42: the override, else the code of the reconciliations."""
        move = doc.move
        if move.l10n_do_dgii_payment_method_override:
            return move.l10n_do_dgii_payment_method_override
        codes = doc.payment_codes_606(self.last)
        if len(codes) == 1:
            return codes.pop()
        if codes:
            return "07"
        self.finding(
            findings,
            "warning",
            self._("payment method undetermined; written as 04"),
            "f606_23",
            move,
        )
        return "04"

    def government_ecf_606(self, doc, texts):
        """R101: from 202607, a governmental e-CF (E45) paid without ISR is written
        with ISR type 07 and no amount, which DGII accepts (measured by the
        maintainer from 202607 for identification types 1 and 2); R100 then does
        not apply to it."""
        if (
            self.report.period >= GOVERNMENT_ECF_FROM
            and doc.ncf.startswith(GOVERNMENT_ECF_PREFIX)
            and texts["f606_07"]
            and text_amount(texts["f606_08"]) > 0
            and not texts["f606_17"]
            and not texts["f606_18"]
        ):
            texts["f606_17"] = GOVERNMENT_ECF_ISR_TYPE

    def row_606(self, doc, kind, withholdings):
        move = doc.move
        row = self.new_row(doc, kind, withholdings)
        findings = row["findings"]
        partner = move.commercial_partner_id
        own = doc.ncf_type in OWN_ID_TYPES_606
        ident = self.company_vat if own else partner_identification(partner)
        id_type = {9: "1", 11: "2"}.get(len(ident), "") if ident.isdigit() else ""
        row["identification"] = ident
        abroad = doc.ncf_type in ABROAD_TYPES

        itbis_withheld = sum(
            w.amount for w in withholdings if w.category == "itbis_withholding"
        )
        isr = [w for w in withholdings if w.category == "isr_withholding"]
        isr_withheld = sum(w.amount for w in isr)
        taxes = doc.taxes
        values = {
            "itbis_withheld": itbis_withheld,
            "proportional": taxes["itbis_proportional"],
            "cost": taxes["itbis_cost"],
            "isc": taxes["isc"],
            "other": taxes["other"],
            "tip": taxes["legal_tip"],
            "isr": isr_withheld,
        }
        if abroad:
            # R40
            blanked = [
                key
                for key, value in values.items()
                if key != "isr" and not float_is_zero(value, precision_digits=2)
            ]
            if blanked:
                self.finding(
                    findings,
                    "warning",
                    self._(
                        "payments abroad (NCF type %s) do not report ITBIS withheld, "
                        "proportional or carried-to-cost ITBIS, ISC, other taxes or "
                        "legal tip in 606; those amounts are left out",
                        doc.ncf_type,
                    ),
                    "f606_12",
                    move,
                )
            values = dict.fromkeys(values, 0.0)

        if withholdings:
            pay_date = max(w.date for w in withholdings)
        elif kind == "first" and move.move_type != "in_refund":
            pay_date = doc.settlement_date(self.last)
        else:
            pay_date = None

        isr_code = ""
        if not float_is_zero(values["isr"], precision_digits=2):
            types = {w.tax.l10n_do_dgii_isr_type for w in isr}
            if len(types) == 1 and False not in types:
                isr_code = types.pop()
            else:
                names = ", ".join(sorted({w.tax.name for w in isr}))
                self.finding(
                    findings,
                    "error",
                    self._(
                        "ISR withholding type missing or ambiguous (taxes: %s)", names
                    ),
                    "f606_17",
                    isr[0].tax if isr else move,
                )

        pay_code = self.payment_code_606(doc, findings)

        itbis = taxes["itbis"]
        texts = {
            "f606_01": ident,
            "f606_02": id_type,
            "f606_03": move.l10n_do_dgii_expense_type or "",
            "f606_04": doc.ncf,
            "f606_05": doc.modified if doc.is_note else "",
            "f606_06": fmt_date(move.invoice_date),
            "f606_07": fmt_date(pay_date),
            "f606_08": fmt_amount(doc.services),
            "f606_09": fmt_amount(doc.goods),
            "f606_10": fmt_amount(doc.invoiced, True),
            "f606_11": fmt_amount(itbis, True),
            "f606_12": fmt_amount(values["itbis_withheld"]),
            "f606_13": fmt_amount(values["proportional"]),
            "f606_14": fmt_amount(values["cost"]),
            "f606_15": fmt_amount(itbis - values["cost"], True),
            "f606_16": "",
            "f606_17": isr_code,
            "f606_18": fmt_amount(values["isr"]),
            "f606_19": "",
            "f606_20": fmt_amount(values["isc"]),
            "f606_21": fmt_amount(values["other"]),
            "f606_22": fmt_amount(values["tip"]),
            "f606_23": pay_code,
        }
        self.government_ecf_606(doc, texts)
        row["texts"] = texts

        self.check_identification(row, "f606_01", ident, id_type, partner, own)
        if doc.ncf_type in NON_REGISTERED_TYPES and len(ident) != 11:
            self.finding(
                findings,
                "warning",
                self._(
                    "purchases from non-registered persons (type %s) expect the "
                    "supplier's cédula",
                    doc.ncf_type,
                ),
                "f606_01",
                partner,
            )
        if own and ident != self.company_vat:
            self.finding(
                findings,
                "error",
                self._("NCF type %s must carry the company's own RNC", doc.ncf_type),
                "f606_01",
            )
        self.check_ncf(row, "f606_04", "f606_05")
        if not move.l10n_do_dgii_expense_type:
            self.finding(
                findings, "error", self._("expense type missing"), "f606_03", move
            )
        for field in ("f606_08", "f606_09"):
            if texts[field].startswith("-"):
                self.finding(
                    findings,
                    "error",
                    self._("the split between services and goods is negative"),
                    field,
                    move,
                )
        if (
            float_compare(values["cost"], itbis, precision_digits=2) > 0
            or float_compare(values["proportional"], itbis, precision_digits=2) > 0
        ):
            self.finding(
                findings,
                "error",
                self._(
                    "ITBIS carried to cost or subject to proportionality is greater "
                    "than ITBIS invoiced"
                ),
                "f606_14",
                move,
            )
        self.check_isr_606(row)
        self.check_amounts(row)
        self.check_document(row, "f606_10")
        self.check_dates(row, "f606_06")
        since = partner.l10n_do_dgii_electronic_since
        if (
            doc.ncf.startswith("B")
            and since
            and move.invoice_date
            and move.invoice_date >= since
        ):
            self.finding(
                findings,
                "warning",
                self._(
                    "the supplier issues e-CF since %s; a series B fiscal number is "
                    "not expected",
                    since,
                ),
                "f606_04",
                partner,
            )
        self.set_amounts(row)
        return row

    # ------------------------------------------------------------------
    # 607
    # ------------------------------------------------------------------

    def build_607(self):
        threshold = self.company.l10n_do_dgii_consumer_threshold
        self.consumer = {key: defaultdict(float) for key in ("below", "all")}
        self.ecf_summary = defaultdict(lambda: defaultdict(float))
        moves = self.period_moves(
            CUSTOMER_TYPES
        ) | self.earlier_moves_reconciled_in_period(CUSTOMER_TYPES)
        self.prefetch(moves)
        for move in moves:
            ncf = move._l10n_do_dgii_reported_ncf()
            if not ncf:
                continue
            doc = self.document(move)
            in_period = self.first <= move.date <= self.last
            if is_electronic(ncf):
                # R5, R50
                if in_period:
                    summary = self.ecf_summary[doc.ncf_type]
                    summary["count"] += 1
                    summary["invoiced"] += doc.invoiced
                    summary["itbis"] += doc.taxes["itbis"]
                continue
            below = (
                float_compare(round2(doc.invoiced), threshold, precision_digits=2) < 0
            )
            if doc.ncf_type == "02" and not doc.is_note:
                # R6, R49
                if in_period:
                    keys = ("below", "all") if below else ("all",)
                    for key in keys:
                        summary = self.consumer[key]
                        summary["count"] += 1
                        summary["invoiced"] += doc.invoiced
                        summary["itbis"] += doc.taxes["itbis"]
                        # TODO: question 8 on the issue (ISC counted as other).
                        summary["other"] += doc.taxes["other"] + doc.taxes["isc"]
                        summary["tip"] += doc.taxes["legal_tip"]
                        summary["total"] += doc.gross
                if below:
                    continue
            optional_id = bool(doc.is_note and ncf_type(doc.modified) == "02" and below)
            for kind, withholdings in self.rows_of(doc):
                self.rows.append(self.row_607(doc, kind, withholdings, optional_id))
        self.not_reported(CUSTOMER_TYPES)

    def row_607(self, doc, kind, withholdings, optional_id):
        move = doc.move
        row = self.new_row(doc, kind, withholdings)
        findings = row["findings"]
        partner = move.commercial_partner_id
        own = doc.ncf_type == "12"
        if own:
            ident = self.company_vat
            id_type = {9: "1", 11: "2"}.get(len(ident), "")
        elif partner.country_id and partner.country_id.code != "DO":
            ident = "".join((partner.vat or "").split())
            id_type = "3" if ident else ""
        else:
            ident = partner_identification(partner)
            id_type = {9: "1", 11: "2"}.get(len(ident), "") if ident else ""
        row["identification"] = ident

        itbis_withheld = sum(
            w.amount for w in withholdings if w.category == "itbis_withholding"
        )
        isr_withheld = sum(
            w.amount for w in withholdings if w.category == "isr_withholding"
        )
        withholding_date = max(w.date for w in withholdings) if withholdings else None
        income = move.l10n_do_ecf_income_type or ""
        taxes = doc.taxes
        texts = {
            "f607_01": ident,
            "f607_02": id_type,
            "f607_03": doc.ncf,
            "f607_04": doc.modified if doc.is_note else "",
            "f607_05": income[1:2] if len(income) == 2 else income,
            "f607_06": fmt_date(move.invoice_date),
            "f607_07": fmt_date(withholding_date),
            "f607_08": fmt_amount(doc.invoiced, True),
            "f607_09": fmt_amount(taxes["itbis"], True),
            "f607_10": fmt_amount(itbis_withheld),
            "f607_11": "",
            "f607_12": fmt_amount(isr_withheld),
            "f607_13": "",
            "f607_14": fmt_amount(taxes["isc"]),
            "f607_15": fmt_amount(taxes["other"]),
            "f607_16": fmt_amount(taxes["legal_tip"]),
            "f607_21": "",
        }
        payment_fields = {
            "cash": "f607_17",
            "bank": "f607_18",
            "card": "f607_19",
            "credit": "f607_20",
            "barter": "f607_22",
            "other": "f607_23",
        }
        if doc.ncf_type in CREDIT_NOTE_TYPES:
            for field in payment_fields.values():
                texts[field] = ""
        else:
            split = doc.payment_split_607(self.last)
            for key, field in payment_fields.items():
                texts[field] = fmt_amount(split[key])
            written = sum(round2(split[key]) for key in payment_fields)
            if float_compare(written, round2(doc.gross), precision_digits=2) != 0:
                self.finding(
                    findings,
                    "error",
                    self._(
                        "payment columns add up to %(sum)s, not to the gross amount "
                        "%(gross)s",
                        sum=fmt_money(written),
                        gross=fmt_money(doc.gross),
                    ),
                    "f607_20",
                    move,
                )
            if all(not texts[field] for field in payment_fields.values()):
                self.finding(
                    findings,
                    "error",
                    self._("at least one payment column must be non-zero"),
                    "f607_17",
                    move,
                )
        row["texts"] = {name: texts[name] for name, _s, _e in FORMAT_FIELDS["607"]}

        if ident or not optional_id:
            self.check_identification(row, "f607_01", ident, id_type, partner, own)
            # Type 3 is only checked for its length (R13, R66).
            if id_type == "3" and len(ident) > 11:
                self.finding(
                    findings,
                    "warning",
                    self._(
                        "foreign identification %s is longer than 11 characters",
                        ident,
                    ),
                    "f607_01",
                    partner,
                )
        if own and ident != self.company_vat:
            self.finding(
                findings,
                "error",
                self._("NCF type 12 must carry the company's own RNC"),
                "f607_01",
            )
        self.check_ncf(row, "f607_03", "f607_04")
        if not texts["f607_05"]:
            self.finding(
                findings, "error", self._("income type missing"), "f607_05", move
            )
        if float_compare(doc.invoiced, taxes["itbis"], precision_digits=2) < 0:
            self.finding(
                findings,
                "error",
                self._("invoiced amount is smaller than ITBIS invoiced"),
                "f607_08",
                move,
            )
        self.check_amounts(row)
        self.check_document(row, "f607_08")
        self.check_dates(row, "f607_06")
        self.set_amounts(row)
        return row

    # ------------------------------------------------------------------
    # 608 (section L)
    # ------------------------------------------------------------------

    def build_608(self):
        moves = self.env["account.move"].search(
            [
                ("company_id", "=", self.company.id),
                ("state", "=", "cancel"),
                ("move_type", "in", list(CUSTOMER_TYPES)),
                ("l10n_do_dgii_fiscal_number", "!=", False),
                ("l10n_do_dgii_void_date", ">=", self.first),
                ("l10n_do_dgii_void_date", "<=", self.last),
            ],
            order="l10n_do_dgii_void_date, id",
        )
        for move in moves:
            if move.l10n_do_dgii_ecf_numbered or is_electronic(
                move.l10n_do_dgii_fiscal_number
            ):
                continue
            row = self.new_row(None, "first", [])
            row["move"] = move
            self.row_608(
                row,
                move.l10n_do_dgii_fiscal_number,
                move.l10n_do_dgii_void_date,
                move.l10n_do_dgii_void_reason,
                move,
            )
        for line in self.report.line_ids.filtered(lambda r: r.kind == "manual"):
            row = self.new_row(None, "manual", [])
            row["line"] = line
            self.row_608(
                row,
                normalize_ncf(line.manual_ncf) or "",
                line.manual_date,
                line.manual_reason,
                None,
            )

    def row_608(self, row, ncf, when, reason, move):
        """R82, R83"""
        row["ncf"] = ncf
        row["date"] = when
        row["texts"] = {
            "f608_01": ncf,
            "f608_02": fmt_date(when),
            "f608_03": reason or "",
        }
        findings = row["findings"]
        if not ncf:
            self.finding(findings, "error", self._("fiscal number missing"), "f608_01")
        elif not FORMAT_RE["608"].match(ncf) or ncf_type(ncf) not in B_TYPES:
            self.finding(
                findings,
                "error",
                self._(
                    "%s is not a pre-electronic NCF (series B with 11 characters, or "
                    "A or P with 19)",
                    ncf,
                ),
                "f608_01",
                move,
            )
        if not when:
            self.finding(
                findings, "error", self._("void date missing"), "f608_02", move
            )
        elif not self.first <= when <= self.last:
            self.finding(
                findings,
                "error",
                self._("void date %s is outside the period", fmt_date(when)),
                "f608_02",
                move,
            )
        if not reason:
            self.finding(
                findings, "error", self._("void reason missing"), "f608_03", move
            )
        self.rows.append(row)

    # ------------------------------------------------------------------
    # 609 (section M)
    # ------------------------------------------------------------------

    def is_abroad_ncf(self, ncf):
        kind = ncf_type(ncf)
        return (ncf.startswith("E") and kind == "47") or (
            ncf.startswith("B") and kind == "17"
        )

    def build_609(self):
        moves = self.period_moves(
            ("in_invoice",)
        ) | self.earlier_moves_reconciled_in_period(("in_invoice",))
        self.prefetch(moves)
        for move in moves:
            ncf = move._l10n_do_dgii_reported_ncf()
            if not ncf or not self.is_abroad_ncf(ncf):
                continue
            doc = self.document(move)
            for kind, withholdings in self.rows_of(doc, isr_only=True):
                self.rows.append(self.row_609(doc, kind, withholdings))
        # R84: foreign service bills without a payment-abroad NCF.
        for move in self.period_moves(("in_invoice",)):
            partner = move.commercial_partner_id
            ncf = move._l10n_do_dgii_reported_ncf()
            if (
                partner.country_id
                and partner.country_id.code != "DO"
                and (not ncf or not self.is_abroad_ncf(ncf))
                and any(
                    line.product_id.type not in ("consu", "combo")
                    for line in move.invoice_line_ids
                    if line.display_type == "product"
                )
            ):
                self.finding(
                    self.findings,
                    "warning",
                    self._(
                        "%s buys services from abroad but has no fiscal number of "
                        "type 17 or 47; it is not in 609",
                        move.display_name,
                    ),
                    None,
                    move,
                )

    def row_609(self, doc, kind, withholdings):
        move = doc.move
        row = self.new_row(doc, kind, withholdings)
        findings = row["findings"]
        partner = move.commercial_partner_id
        name = clean_text(partner.name)
        if len(name) > 50:
            self.finding(
                findings,
                "warning",
                self._("supplier name truncated to 50 characters"),
                "f609_01",
                partner,
            )
            name = name[:50]
        tax_id = clean_text("".join((partner.vat or "").split()))
        country = numeric_country_code(partner.country_id.code)
        number = clean_text(move.ref or move.name or "")
        isr = sum(w.amount for w in withholdings)
        presumed = sum(w.base for w in withholdings)
        isr_date = max(w.date for w in withholdings) if withholdings else None
        row["identification"] = tax_id
        texts = {
            "f609_01": name,
            "f609_02": "2" if partner.is_company else "1",
            "f609_03": tax_id,
            "f609_04": country or "",
            "f609_05": move.l10n_do_dgii_service_type or "",
            "f609_06": move.l10n_do_dgii_service_detail or "",
            "f609_07": "1" if partner.l10n_do_dgii_related_party else "0",
            "f609_08": number,
            "f609_09": fmt_date(move.invoice_date),
            "f609_10": fmt_amount(doc.invoiced, True),
            "f609_11": fmt_date(isr_date),
            # TODO: question 3 on the issue (0.00, not empty, without ISR).
            "f609_12": fmt_amount(presumed, True),
            "f609_13": fmt_amount(isr, True),
        }
        row["texts"] = texts
        if not name:
            self.finding(findings, "error", self._("supplier name missing"), "f609_01")
        if not tax_id:
            self.finding(
                findings, "error", self._("identification missing"), "f609_03", partner
            )
        # TODO: question 9 on the issue (too long is an error, not truncated).
        elif len(tax_id) > 50:
            self.finding(
                findings,
                "error",
                self._("tax ID is longer than 50 characters"),
                "f609_03",
                partner,
            )
        if not country:
            self.finding(
                findings,
                "error",
                self._(
                    "country %s has no code in DGII's 609 list",
                    partner.country_id.name or "-",
                ),
                "f609_04",
                partner,
            )
        service_type = move.l10n_do_dgii_service_type
        detail = move.l10n_do_dgii_service_detail
        if not service_type or not detail:
            self.finding(
                findings,
                "error",
                self._("service type or detail missing"),
                "f609_05",
                move,
            )
        elif detail[0] != service_type:
            self.finding(
                findings,
                "error",
                self._(
                    "service detail %(detail)s does not belong to service type "
                    "%(type)s",
                    detail=detail,
                    type=service_type,
                ),
                "f609_06",
                move,
            )
        if len(number) > 30:
            self.finding(
                findings,
                "error",
                self._("document number is longer than 30 characters"),
                "f609_08",
                move,
            )
        self.check_amounts(row)
        self.check_document(row, "f609_10")
        self.check_dates(row, "f609_09")
        self.set_amounts(row)
        return row

    # ------------------------------------------------------------------
    # Report-level checks
    # ------------------------------------------------------------------

    def set_amounts(self, row):
        for name, amount_field in AMOUNT_COLUMNS[self.format].items():
            text = row["texts"].get(name) or "0"
            row["amounts"][amount_field] = float(text)

    def check_duplicates(self):
        """R59: the same NCF (606: with the same identification) twice."""
        seen = defaultdict(list)
        for row in self.rows:
            if not row["ncf"] or self.format == "609":
                continue
            key = (
                (row["identification"], row["ncf"])
                if self.format == "606"
                else row["ncf"]
            )
            seen[key].append(row)
        for rows in seen.values():
            if len(rows) > 1:
                for row in rows:
                    self.finding(
                        row["findings"],
                        "error",
                        self._("NCF repeated: %s appears more than once", row["ncf"]),
                        NCF_FIELDS[self.format],
                        row["move"],
                    )

    def check_already_reported(self):
        """R54"""
        firsts = [row for row in self.rows if row["kind"] == "first"]
        if not firsts:
            return
        lines = self.env["l10n_do_dgii.report.line"].search(
            [
                ("report_id.company_id", "=", self.company.id),
                ("report_id.format", "=", "606"),
                ("report_id.state", "=", "sent"),
                ("report_id.period", "<", self.report.period),
                ("ncf", "in", [row["ncf"] for row in firsts]),
            ]
        )
        sent = defaultdict(set)
        for line in lines:
            sent[(line.identification, line.ncf)].add(line.report_id.period)
        for row in firsts:
            periods = sent.get((row["identification"], row["ncf"]))
            if periods:
                self.finding(
                    row["findings"],
                    "warning",
                    self._(
                        "NCF already reported in period %s", ", ".join(sorted(periods))
                    ),
                    "f606_04",
                    row["move"],
                )

    def check_modified_reported(self):
        """R64"""
        notes = [row for row in self.rows if row["doc"] and row["doc"].is_note]
        modified = {row["doc"].modified for row in notes if row["doc"].modified}
        if not modified:
            return
        here = {row["ncf"] for row in self.rows}
        lines = self.env["l10n_do_dgii.report.line"].search(
            [
                ("report_id.company_id", "=", self.company.id),
                ("report_id.format", "=", "606"),
                ("report_id.state", "=", "sent"),
                ("report_id.period", "<", self.report.period),
                ("ncf", "in", list(modified)),
            ]
        )
        known = here | set(lines.mapped("ncf"))
        earlier = self.env["account.move"].search(
            self.base_domain(VENDOR_TYPES)
            + [
                ("date", "<", self.first),
                "|",
                ("l10n_do_dgii_fiscal_number", "in", list(modified)),
                ("l10n_do_ecf_encf", "in", list(modified)),
            ]
        )
        known |= {move._l10n_do_dgii_reported_ncf() for move in earlier}
        for row in notes:
            if row["doc"].modified and row["doc"].modified not in known:
                self.finding(
                    row["findings"],
                    "warning",
                    self._(
                        "the modified NCF %s has not been reported in 606",
                        row["doc"].modified,
                    ),
                    "f606_05",
                    row["move"],
                )

    def ledger_comparison(self):
        """R48: tax categories of first-report rows against the ledger.

        TODO: question 4 on the issue. Both sides use the tax lines of the
        documents, so withholdings not yet reported because the document is not
        settled do not count as a difference.
        """
        move_types = FORMAT_MOVE_TYPES[self.format]
        lines = self.env["account.move.line"].search(
            [
                ("company_id", "=", self.company.id),
                ("parent_state", "=", "posted"),
                ("date", ">=", self.first),
                ("date", "<=", self.last),
                ("tax_line_id.l10n_do_dgii_category", "!=", False),
                ("move_id.move_type", "in", list(move_types)),
            ]
        )
        ledger = defaultdict(float)
        ledger_moves = defaultdict(lambda: self.env["account.move"])
        for line in lines:
            category = line.tax_line_id.l10n_do_dgii_category
            ledger[category] += self.ledger_amount(line, category)
            ledger_moves[category] |= line.move_id
        reported = defaultdict(float)
        row_moves = self.env["account.move"]
        for row in self.rows:
            if row["kind"] != "first" or not row["doc"]:
                continue
            row_moves |= row["move"]
            for line in row["move"].line_ids:
                category = line.tax_line_id.l10n_do_dgii_category
                if category:
                    reported[category] += self.ledger_amount(line, category)
        result = []
        for category in sorted(set(ledger) | set(reported)):
            difference = round2(ledger[category] - reported[category])
            explaining = ledger_moves[category] - row_moves
            result.append(
                {
                    "category": category,
                    "reported": round2(reported[category]),
                    "ledger": round2(ledger[category]),
                    "difference": difference,
                    "moves": explaining,
                }
            )
            if not float_is_zero(difference, precision_digits=2):
                field = self.env["account.tax"]._fields["l10n_do_dgii_category"]
                label = dict(field._description_selection(self.env))[category]
                self.finding(
                    self.findings,
                    "warning",
                    self._(
                        "ledger comparison, %(category)s: the rows hold %(reported)s "
                        "and the ledger %(ledger)s; documents without a row: "
                        "%(moves)s",
                        category=label,
                        reported=fmt_money(reported[category]),
                        ledger=fmt_money(ledger[category]),
                        moves=", ".join(explaining.mapped("display_name")) or "-",
                    ),
                )
        return result

    def ledger_amount(self, line, category):
        move = line.move_id
        credit_note = move.move_type in ("in_refund", "out_refund")
        if category in WITHHOLDING_CATEGORIES:
            return -abs(line.balance) if credit_note else abs(line.balance)
        sign = 1 if move.move_type in ("in_invoice", "in_receipt", "out_refund") else -1
        amount = sign * line.balance
        return -amount if credit_note else amount

    # ------------------------------------------------------------------
    # Entry point
    # ------------------------------------------------------------------

    def build(self):
        getattr(self, f"build_{self.format}")()
        for row in self.rows:
            row["sort"] = (
                row["date"] or date.max,
                row["ncf"] or "",
                {"first": 0, "manual": 0, "withholding": 1}[row["kind"]],
                row["move"].id if row["move"] else 0,
            )
        self.rows.sort(key=lambda row: row["sort"])
        self.check_duplicates()
        if self.format == "606":
            self.check_already_reported()
            self.check_modified_reported()
        ledger = self.ledger_comparison() if self.format in ("606", "607") else []
        return ledger
