"""Figures and checks of one DGII return (spec sections C-H).

The builder reads posted entries and writes nothing on them (R6). Documents,
amounts, NCF, withholdings, withholding dates and the 607 payment split come from
l10n_do_dgii_formats (R2); this file adds what the returns need on top of them.
"""

import calendar
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, localcontext

from odoo import fields

from odoo.addons.l10n_do_dgii_formats.const import (
    ABROAD_TYPES,
    WITHHOLDING_CATEGORIES,
    is_electronic,
    ncf_type,
)
from odoo.addons.l10n_do_dgii_formats.models.account_move import (
    CUSTOMER_TYPES,
    VENDOR_TYPES,
)
from odoo.addons.l10n_do_dgii_formats.models.report_builder import (
    COUNTERPART_ACCOUNT_TYPES,
    ReportBuilder,
    Withholding,
)

from ..const import (
    CLASS_RATES,
    COMPLEMENTARY_RATE,
    CONCEPT_LINE,
    COST_ROWS,
    DEDUCTIBLE_ROWS,
    IT1_CLASS_BOXES,
    IX_COLUMNS,
    SALES_CLASS_BOX,
    SECTION_A_GROUPS,
    TREATY_COUNTRY_OFFSET,
    ir17_box_numbers,
    ir17_lines,
)

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
HUNDRED = Decimal("100")
TEN_PERCENT = Decimal("0.10")
# R20: NCF type -> Anexo A section II box.
NCF_BOX = {
    "01": 1,
    "31": 1,
    "02": 2,
    "32": 2,
    "03": 3,
    "33": 3,
    "04": 4,
    "34": 4,
    "12": 5,
    "14": 6,
    "44": 6,
    "15": 7,
    "45": 7,
    "16": 8,
    "46": 8,
}
EXPORT_TYPES = ("16", "46")
SPECIAL_REGIME_TYPES = ("14", "44")
GOVERNMENT_TYPES = ("15", "45")
# R31: 607 payment split -> Anexo A section III box.
PAYMENT_BOXES = {
    "cash": 12,
    "bank": 13,
    "card": 14,
    "credit": 15,
    "barter": 17,
    "other": 18,
}
# R32: income type -> Anexo A section IV box.
INCOME_BOXES = {"01": 20, "02": 21, "03": 22, "04": 23, "05": 24, "06": 25}
# R21
LATE_DAYS = 30
# R58: Norma General 02-26
NORMA_0226_FROM = date(2026, 9, 16)
NORMA_0226_BOXES = (42, 43)


# ----------------------------------------------------------------------
# Arithmetic (R17, R18)
# ----------------------------------------------------------------------


def dec(value):
    """A Decimal from a float as written (repr), an int, or a Decimal."""
    if isinstance(value, Decimal):
        return value
    if not value:
        return Decimal(0)
    if isinstance(value, int):
        return Decimal(value)
    return Decimal(repr(float(value)))


def r2(value):
    """R17: half-up to cents, in decimal arithmetic."""
    return dec(value).quantize(CENT, rounding=ROUND_HALF_UP)


def rate_amount(base, rate):
    """R17: a "rate x base" box: the rounded base times the exact rate, rounded
    once."""
    return r2(r2(base) * dec(rate))


def positive(value):
    return value if value > 0 else ZERO


def tolerance(count):
    """R18: the larger of 1.00 and 0.01 per tax line."""
    return max(Decimal("1.00"), CENT * count)


def coefficient(numerator, denominator):
    """R38, box 54: N / D x 100, rounded half-up to two decimals (0 when D is
    0)."""
    denominator = dec(denominator)
    if not denominator:
        return ZERO
    with localcontext() as context:
        context.prec = 50
        value = dec(numerator) * HUNDRED / denominator
    return r2(value)


def proportional_amount(amount, numerator, denominator):
    """R38, box 55: amount x N / D with the exact quotient, rounded once."""
    denominator = dec(denominator)
    if not denominator:
        return ZERO
    with localcontext() as context:
        context.prec = 50
        value = r2(amount) * dec(numerator) / denominator
    return r2(value)


def section_a_rate(box):
    """R46: the rate the form applies to a base box of IT-1 section A."""
    for boxes, _form_box, rate in SECTION_A_GROUPS:
        if box in boxes:
            return rate
    return None


def section_a_amount(base, box):
    """R46: the form amount of a base of IT-1 section A (for example box 52:
    18 % x 30 % of box 43, one rounding)."""
    return rate_amount(base, section_a_rate(box))


def it1_result(v26, v27, v28, v29, v30, v31, v32):
    """R43: IT-1 33 (difference to pay) and 34 (new credit)."""
    v26, v27, v28, v29, v30, v31, v32 = (
        r2(v) for v in (v26, v27, v28, v29, v30, v31, v32)
    )
    if v26 > 0:
        rest = v26 - v28 - v29 - v30 - v31 - v32
        return (r2(rest) if rest > 0 else ZERO, r2(-rest) if rest < 0 else ZERO)
    return ZERO, r2(v27 + v28 + v29 + v30 + v31 + v32)


def blocking_findings(anexo56, field15, it1_60, field12):
    """R55: DGII's blocking checks. Returns (box code, form amount, 606 amount)
    for each check that fails."""
    result = []
    if r2(anexo56) > r2(field15):
        result.append(("anexo_56_total", r2(anexo56), r2(field15)))
    if r2(it1_60) < r2(field12):
        result.append(("it1_60", r2(it1_60), r2(field12)))
    return result


def fmt_money(value):
    return f"{r2(value):,.2f}"


def fmt_rate(rate):
    """A rate (fraction) as a percentage, for example 0.054 -> '5.4 %'."""
    percent = (dec(rate) * HUNDRED).normalize()
    return f"{percent:f} %"


def period_bounds(period):
    year, month = int(period[:4]), int(period[4:])
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


def previous_period(period):
    first, _last = period_bounds(period)
    return (first - timedelta(days=1)).strftime("%Y%m")


# ----------------------------------------------------------------------
# Formulas (Appendices A, B, D)
# ----------------------------------------------------------------------


class _Values:
    """Inputs of the formulas: computed parts (cq, ca, cs) and manual values
    (ma, ms, ov) of each box, by code."""

    def __init__(self, boxes):
        self.boxes = boxes
        self.out = {}

    def computed(self, code):
        return r2(self.boxes.get(code, {}).get("ca", 0))

    def computed_second(self, code):
        return r2(self.boxes.get(code, {}).get("cs", 0))

    def computed_quantity(self, code):
        return int(self.boxes.get(code, {}).get("cq", 0) or 0)

    def manual(self, code):
        return r2(self.boxes.get(code, {}).get("ma", 0))

    def manual_second(self, code):
        return r2(self.boxes.get(code, {}).get("ms", 0))

    def overridden(self, code):
        return bool(self.boxes.get(code, {}).get("ov"))

    def set(self, code, amount, quantity=0, second=ZERO, rate=ZERO, hidden=False):
        self.out[code] = {
            "amount": r2(amount),
            "quantity": int(quantity),
            "second": r2(second),
            "rate": r2(rate),
            "hidden": hidden,
        }

    def amount(self, code):
        return self.out[code]["amount"]

    def second(self, code):
        return self.out[code]["second"]

    def quantity(self, code):
        return self.out[code]["quantity"]

    def total(self, *codes):
        return sum((self.amount(code) for code in codes), ZERO)


def derive(kind, layout, boxes, entries):
    """Every box value of a return from its computed parts, manual values and
    manual entries. Returns {"boxes": {code: values}, ...}."""
    values = _Values(boxes)
    if kind == "it1":
        extra = _derive_it1(values, entries)
    else:
        extra = _derive_ir17(values, layout)
    return {"boxes": values.out, **extra}


def _ix_total(v, row):
    """R37: the total column is the sum of the three rounded columns."""
    v.set(
        f"anexo_{row}_total",
        v.total(*(f"anexo_{row}_{column}" for column in IX_COLUMNS)),
    )


def _derive_ix(v):
    a = "anexo_"
    # Section IX sources (R36) and sums (R37)
    for row in (45, 46, 47, 49, 50, 51, 53):
        for column in IX_COLUMNS:
            code = f"{a}{row}_{column}"
            v.set(code, v.computed(code))
    for row, parts in ((48, (45, 46, 47)), (52, (49, 50, 51))):
        for column in IX_COLUMNS:
            v.set(
                f"{a}{row}_{column}",
                v.total(*(f"{a}{p}_{column}" for p in parts)),
            )

    for row in (45, 46, 47, 48, 49, 50, 51, 52, 53):
        _ix_total(v, row)


def _derive_section_a(v):
    i = "it1_"
    # Section A (R45, R46)
    for n in (39, 40, 42, 43, 44, 45, 47, 48):
        v.set(f"{i}{n}", v.computed(f"{i}{n}"))
    v.set(f"{i}41", v.total(f"{i}39", f"{i}40"))
    v.set(f"{i}46", v.total(f"{i}44", f"{i}45"))
    v.set(f"{i}49", v.total(f"{i}47", f"{i}48"))
    rate_18 = CLASS_RATES[11]
    v.set(f"{i}50", rate_amount(v.amount(f"{i}41"), rate_18))
    v.set(f"{i}51", rate_amount(v.amount(f"{i}42"), rate_18))
    v.set(f"{i}52", section_a_amount(v.amount(f"{i}43"), 43))
    v.set(f"{i}53", section_a_amount(v.amount(f"{i}44"), 44))
    v.set(f"{i}54", section_a_amount(v.amount(f"{i}45"), 45))
    v.set(f"{i}55", v.total(f"{i}53", f"{i}54"))
    v.set(f"{i}56", section_a_amount(v.amount(f"{i}47"), 47))
    v.set(f"{i}57", section_a_amount(v.amount(f"{i}48"), 48))
    v.set(f"{i}58", v.total(f"{i}56", f"{i}57"))
    v.set(f"{i}59", ZERO)
    v.set(f"{i}60", v.total(*(f"{i}{n}" for n in (50, 51, 52, 55, 58, 59))))
    v.set(f"{i}62", positive(v.amount(f"{i}60") - v.amount(f"{i}61")))
    v.set(f"{i}63", positive(v.amount(f"{i}61") - v.amount(f"{i}60")))
    v.set(f"{i}67", v.total(f"{i}62", f"{i}64", f"{i}65", f"{i}66"))
    v.set(f"{i}68", v.total(f"{i}38", f"{i}67"))


def _derive_it1(v, entries):
    a = "anexo_"
    # Section II (R29, R30)
    for n in range(1, 9):
        v.set(f"{a}{n}", v.computed(f"{a}{n}"), v.computed_quantity(f"{a}{n}"))
    positive_entries = [e for e in entries if e["sign"] == "positive"]
    negative_entries = [e for e in entries if e["sign"] == "negative"]
    v.set(
        f"{a}9",
        v.computed(f"{a}9") + sum((r2(e["amount"]) for e in positive_entries), ZERO),
        v.computed_quantity(f"{a}9") + sum(e["quantity"] for e in positive_entries),
    )
    v.set(
        f"{a}10",
        sum((r2(e["amount"]) for e in negative_entries), ZERO),
        sum(e["quantity"] for e in negative_entries),
    )
    total = (
        v.total(*(f"{a}{n}" for n in (1, 2, 3, 5, 6, 7, 8, 9)))
        - v.amount(f"{a}4")
        - v.amount(f"{a}10")
    )
    # Box 11's quantity: every document and entry of boxes 1-10 (our reading).
    v.set(f"{a}11", total, sum(v.quantity(f"{a}{n}") for n in range(1, 11)))
    # Sections III-V (R31-R33)
    for n in list(range(12, 19)) + list(range(20, 26)) + list(range(27, 33)):
        v.set(f"{a}{n}", v.computed(f"{a}{n}"))
    v.set(f"{a}19", v.total(*(f"{a}{n}" for n in range(12, 19))))
    v.set(f"{a}26", v.total(*(f"{a}{n}" for n in range(20, 26))))
    v.set(f"{a}33", v.total(*(f"{a}{n}" for n in range(27, 33))))
    # Sections VI-VII (R34)
    invoiced_34 = v.computed(f"{a}34") + v.manual(f"{a}34")
    v.set(f"{a}34", invoiced_34, second=rate_amount(invoiced_34, TEN_PERCENT))
    v.set(f"{a}35", v.manual(f"{a}35"), second=v.manual_second(f"{a}35"))
    v.set(f"{a}36", ZERO, second=v.manual_second(f"{a}36"))
    v.set(
        f"{a}37",
        v.amount(f"{a}34") + v.amount(f"{a}35"),
        second=v.second(f"{a}34") + v.second(f"{a}35") + v.second(f"{a}36"),
    )
    v.set(f"{a}38", v.amount(f"{a}37") - v.second(f"{a}37"))
    for n in (39, 40):
        v.set(f"{a}{n}", v.manual(f"{a}{n}"), second=v.manual_second(f"{a}{n}"))
    v.set(
        f"{a}41",
        v.amount(f"{a}39") + v.amount(f"{a}40"),
        second=v.second(f"{a}39") + v.second(f"{a}40"),
    )
    v.set(f"{a}42", v.amount(f"{a}41") - v.second(f"{a}41"))
    # Section VIII (R35)
    v.set(f"{a}43", v.computed(f"{a}43"))
    v.set(f"{a}44", v.computed(f"{a}44"))
    _derive_ix(v)

    # IT-1 section II (R39, R40)
    i = "it1_"
    v.set(f"{i}1", v.amount(f"{a}11"))
    for n in IT1_CLASS_BOXES:
        amount = v.computed(f"{i}{n}")
        for entry in entries:
            if entry["class"] == n:
                sign = 1 if entry["sign"] == "positive" else -1
                amount += sign * r2(entry["amount"])
        v.set(f"{i}{n}", amount)
    v.set(f"{i}6", v.amount(f"{a}38"))
    v.set(f"{i}7", v.amount(f"{a}42"))
    v.set(f"{i}9", v.total(*(f"{i}{n}" for n in range(2, 9))))
    v.set(f"{i}10", v.amount(f"{i}1") - v.amount(f"{i}9"))

    # Proportionality (R38)
    numerator = v.amount(f"{i}2") + v.amount(f"{i}5") + v.amount(f"{i}10")
    denominator = v.amount(f"{i}1")
    shown = bool(v.amount(f"{a}53_total")) or bool(
        v.amount(f"{i}9") and v.amount(f"{i}10")
    )
    v.set(
        f"{a}54",
        coefficient(numerator, denominator) if shown else ZERO,
        hidden=not shown,
    )
    for column in IX_COLUMNS:
        v.set(
            f"{a}55_{column}",
            proportional_amount(v.amount(f"{a}53_{column}"), numerator, denominator),
        )
        v.set(
            f"{a}56_{column}",
            v.amount(f"{a}52_{column}") + v.amount(f"{a}55_{column}"),
        )
    _ix_total(v, 55)
    _ix_total(v, 56)

    # Liquidation (R41-R44)
    for target, source in ((16, 11), (17, 12), (18, 13), (19, 14), (20, 15)):
        v.set(
            f"{i}{target}",
            rate_amount(v.amount(f"{i}{source}"), CLASS_RATES[source]),
        )
    v.set(f"{i}21", v.total(*(f"{i}{n}" for n in range(16, 21))))
    v.set(f"{i}22", v.amount(f"{a}56_goods"))
    v.set(f"{i}23", v.amount(f"{a}56_services"))
    v.set(f"{i}24", v.amount(f"{a}56_imports"))
    v.set(f"{i}25", v.total(f"{i}22", f"{i}23", f"{i}24"))
    v.set(f"{i}26", positive(v.amount(f"{i}21") - v.amount(f"{i}25")))
    v.set(f"{i}27", positive(v.amount(f"{i}25") - v.amount(f"{i}21")))
    for n in (28, 31, 32, 35, 36, 37, 61, 64, 65, 66):
        v.set(f"{i}{n}", v.manual(f"{i}{n}"))
    v.set(
        f"{i}29",
        v.manual(f"{i}29") if v.overridden(f"{i}29") else v.computed(f"{i}29"),
    )
    v.set(f"{i}30", v.amount(f"{a}33"))
    v33, v34 = it1_result(*(v.amount(f"{i}{n}") for n in range(26, 33)))
    v.set(f"{i}33", v33)
    v.set(f"{i}34", v34)
    v.set(f"{i}38", v.total(f"{i}33", f"{i}35", f"{i}36", f"{i}37"))
    _derive_section_a(v)
    return {"numerator": numerator, "denominator": denominator}


def _derive_ir17(v, layout):
    numbers = ir17_box_numbers(layout)

    def code(key):
        return f"ir17_{numbers[key]}"

    # Lines (R48)
    line_taxes = ZERO
    for line, _concept, _name, _label, percent in ir17_lines(layout):
        base = v.computed(f"ir17_{line}")
        tax = rate_amount(base, percent / HUNDRED)
        v.set(f"ir17_{line}", base, second=tax, rate=percent)
        line_taxes += tax
    # R9C (R50)
    totals = {}
    for country, offset in TREATY_COUNTRY_OFFSET.items():
        withheld_total = ZERO
        for income in range(1, 17):
            box = f"r9c_{offset + income}"
            taxable = v.computed(box)
            withheld = v.computed_second(box)
            v.set(box, taxable, second=withheld, rate=coefficient(withheld, taxable))
            withheld_total += withheld
        totals[country] = withheld_total
    v.set("r9c_17", totals["es"])
    v.set("r9c_34", totals["ca"])
    v.set("r9c_35", totals["es"] + totals["ca"])
    # Totals and liquidation (R51)
    v.set(code("total_lines"), line_taxes)
    v.set(code("treaty"), v.amount("r9c_35"))
    v.set(
        code("total_withholdings"),
        v.amount(code("total_lines")) + v.amount(code("treaty")),
    )
    taxable = v.manual(code("complementary"))
    complementary = rate_amount(taxable, COMPLEMENTARY_RATE)
    v.set(
        code("complementary"),
        taxable,
        second=complementary,
        rate=COMPLEMENTARY_RATE * HUNDRED,
    )
    v.set(code("tax_to_pay"), v.amount(code("total_withholdings")) + complementary)
    for key in ("offsets", "payments", "surcharges", "interest"):
        v.set(code(key), v.manual(code(key)))
    previous = code("previous_credit")
    v.set(
        previous,
        v.manual(previous) if v.overridden(previous) else v.computed(previous),
    )
    reductions = v.total(code("offsets"), code("payments"), previous)
    v.set(code("difference"), positive(v.amount(code("tax_to_pay")) - reductions))
    v.set(code("new_credit"), positive(reductions - v.amount(code("tax_to_pay"))))
    v.set(
        code("total"),
        v.total(code("difference"), code("surcharges"), code("interest")),
    )
    return {}


# ----------------------------------------------------------------------
# Builder
# ----------------------------------------------------------------------


def doc_label(move):
    """A document as users know it: its name and, when it has one, its NCF."""
    ncf = move._l10n_do_dgii_reported_ncf() if move.is_invoice(True) else ""
    if ncf and ncf != move.name:
        return f"{move.name} ({ncf})"
    return move.display_name


class ReturnBuilder:
    """Collects the computed boxes, their sources and the findings of a return."""

    def __init__(self, ret):
        self.ret = ret
        self.env = ret.env
        self.company = ret.company_id
        self.period = ret.period
        self.kind = ret.kind
        self.layout = ret.layout
        self.first, self.last = period_bounds(self.period)
        # R2: documents, amounts and withholdings come from the formats module.
        self.formats = ReportBuilder(self._format_report("606"))
        self.values = defaultdict(lambda: {"cq": 0, "ca": ZERO, "cs": ZERO})
        self.sources = defaultdict(dict)
        self.findings = []
        self.itbis_explanation = ""
        self._named_taxes = set()
        # Facts for the checks of section H.
        self.ledger_itbis = ZERO
        self.ledger_itbis_lines = 0
        self.late_notes = self.env["account.move"]
        self.late_itbis = ZERO
        self.b_types = defaultdict(lambda: [0, ZERO])
        self.f15_now = defaultdict(lambda: ZERO)
        self.f14_now = defaultdict(lambda: ZERO)
        self.import_itbis_606 = defaultdict(lambda: ZERO)
        self.section_a = defaultdict(lambda: [ZERO, 0])
        self.section_a_ncf = ZERO
        self.isr_lines = defaultdict(lambda: [ZERO, 0])
        self.isr_ncf = ZERO
        self.paid_lines = self.env["account.move.line"]
        self._closing_moves = None

    def _format_report(self, fmt):
        return self.env["l10n_do_dgii.report"].new(
            {"company_id": self.company.id, "format": fmt, "period": self.period}
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def add(
        self,
        code,
        amount=ZERO,
        quantity=0,
        second=ZERO,
        move=None,
        line=None,
        base=ZERO,
        tax_amount=ZERO,
    ):
        value = self.values[code]
        value["ca"] += dec(amount)
        value["cq"] += quantity
        value["cs"] += dec(second)
        if move:
            key = (move.id, line.id if line else 0)
            source = self.sources[code].get(key)
            if not source:
                source = self.sources[code][key] = {
                    "move": move,
                    "line": line,
                    "amount": ZERO,
                    "base": ZERO,
                    "tax_amount": ZERO,
                }
            source["amount"] += dec(amount)
            source["base"] += dec(base)
            source["tax_amount"] += dec(tax_amount)

    def finding(self, severity, message, box=None, record=None):
        self.findings.append(
            {"severity": severity, "message": message, "box": box, "record": record}
        )

    def name_tax_once(self, tax, message):
        """An error naming a tax, once per tax and kind of problem."""
        key = (tax.id, message)
        if key in self._named_taxes:
            return
        self._named_taxes.add(key)
        self.finding("error", message, record=tax)

    def closing_moves(self):
        """Closing entries of returns and their reversals: never sources."""
        if self._closing_moves is None:
            returns = self.env["l10n_do_dgii.return"].search(
                [("company_id", "=", self.company.id)]
            )
            self._closing_moves = (
                returns.closing_move_id | returns.reversed_closing_move_id
            )
        return self._closing_moves

    def line_domain(self):
        return [
            ("company_id", "=", self.company.id),
            ("parent_state", "=", "posted"),
            ("date", ">=", self.first),
            ("date", "<=", self.last),
        ]

    def candidates(self, move_types):
        """Documents of P and earlier documents reconciled in P (R22, R33)."""
        formats = self.formats
        moves = formats.period_moves(move_types) | (
            formats.earlier_moves_reconciled_in_period(move_types)
        )
        formats.prefetch(moves)
        return moves

    # ------------------------------------------------------------------
    # Collect
    # ------------------------------------------------------------------

    def collect(self):
        missing = self.company._l10n_do_dgii_missing_conditions()
        for message in missing:
            self.finding("error", message, record=self.company)
        if missing:
            return
        withholdings = self.withholdings_made()
        if self.kind == "it1":
            self.collect_sales()
            self.collect_withheld_from_company()
            self.collect_mapped_accounts()
            self.collect_purchases()
            self.collect_section_a(withholdings)
        else:
            self.collect_ir17(withholdings)
        self.collect_previous_credit()

    # Sales (R19-R21, R29, R31, R32, R34, R35, R39, R56)

    def collect_sales(self):
        moves = self.formats.period_moves(CUSTOMER_TYPES)
        self.formats.prefetch(moves)
        for move in moves:
            if not move._l10n_do_dgii_reported_ncf():
                # R19, R57
                self.finding(
                    "warning",
                    self.env._(
                        "%s has no fiscal number: it is not counted in the IT-1.",
                        doc_label(move),
                    ),
                    record=move,
                )
                continue
            self.sale_document(self.formats.document(move))

    def sale_document(self, doc):
        move = doc.move
        kind = doc.ncf_type
        box = NCF_BOX.get(kind)
        if not box:
            # R20
            self.finding(
                "error",
                self.env._(
                    "%(document)s: NCF type %(type)s has no box in Anexo A section "
                    "II (buyer-issued types cannot be sales).",
                    document=doc_label(move),
                    type=kind,
                ),
                record=move,
            )
            return
        credit = doc.is_credit_note
        invoiced = dec(doc.invoiced)
        late = credit and self.is_late(doc)
        self.add(f"anexo_{box}", invoiced, 1, move=move)
        if late:
            self.late_notes |= move
            self.add("anexo_9", invoiced, 1, move=move)
            self.add("anexo_43", invoiced, move=move)
        if not is_electronic(doc.ncf):
            tally = self.b_types[kind]
            tally[0] += 1
            tally[1] += invoiced
        factor = -1 if credit else 1
        # R31
        if not credit:
            split = doc.payment_split_607(self.last)
            for key, number in PAYMENT_BOXES.items():
                if split.get(key):
                    self.add(f"anexo_{number}", split[key], move=move)
        # R32
        income = move.l10n_do_ecf_income_type
        number = INCOME_BOXES.get(income)
        if number:
            self.add(f"anexo_{number}", factor * invoiced, move=move)
        else:
            self.finding(
                "warning",
                self.env._(
                    "%s has no income type: it is not counted in Anexo A section IV.",
                    doc_label(move),
                ),
                record=move,
            )
        # R56: ITBIS charged in the ledger.
        for line in move.line_ids:
            if line.tax_line_id.l10n_do_dgii_category != "itbis":
                continue
            amount = dec(doc.sign * line.balance) * factor
            self.ledger_itbis += amount
            self.ledger_itbis_lines += 1
            # Sources of IT-1 21 for the closing entry (R63.1); IT-1 21 itself
            # is a form amount.
            self.add("it1_21", amount, move=move, line=line, tax_amount=amount)
            if late:
                self.late_itbis -= amount
        # R39
        income_05 = income == "05"
        for line in move.line_ids:
            if line.display_type == "product":
                self.sale_line(doc, line, credit, late, income_05)

    def sale_line(self, doc, line, credit, late, income_05):
        move = doc.move
        itbis = line.tax_ids.flatten_taxes_hierarchy().filtered(
            lambda tax: tax.l10n_do_dgii_category == "itbis"
        )
        if len(itbis) != 1:
            self.finding(
                "error",
                self.env._(
                    "%s: each product line needs exactly one ITBIS tax.",
                    doc_label(move),
                ),
                record=move,
            )
            return
        sales_class = itbis.l10n_do_dgii_it1_sales_class
        if not sales_class:
            # R23
            self.name_tax_once(
                itbis,
                self.env._(
                    "Tax %s has no IT-1 sales class: set it on the tax.", itbis.name
                ),
            )
            return
        if late:
            return
        amount = dec(doc.sign * line.balance) * (-1 if credit else 1)
        kind = doc.ncf_type
        goods = not line.product_id or line.product_id.type in ("consu", "combo")
        if sales_class in ("exempt", "zero_rated") and kind in EXPORT_TYPES:
            box = 2 if goods else 3
        elif sales_class == "exempt" and kind in SPECIAL_REGIME_TYPES:
            box = 5
        elif sales_class == "18" and income_05:
            box = 15
        elif sales_class == "construction_10":
            self.add("it1_11", r2(amount * TEN_PERCENT), move=move)
            self.add("anexo_34", amount, move=move)
            return
        else:
            box = SALES_CLASS_BOX[sales_class]
        self.add(f"it1_{box}", amount, move=move)

    def credited_date(self, doc):
        """R21: the invoice date of the document a credit note credits."""
        move = doc.move
        origin = move.reversed_entry_id
        if origin and origin.invoice_date:
            return origin.invoice_date
        if move.l10n_do_ecf_modified_date:
            return move.l10n_do_ecf_modified_date
        modified = doc.modified
        if modified:
            credited = self.env["account.move"].search(
                [
                    ("company_id", "=", self.company.id),
                    ("state", "=", "posted"),
                    ("move_type", "in", list(CUSTOMER_TYPES)),
                    "|",
                    ("l10n_do_dgii_fiscal_number", "=", modified),
                    ("l10n_do_ecf_encf", "=", modified),
                ],
                limit=1,
            )
            if credited.invoice_date:
                return credited.invoice_date
        return None

    def is_late(self, doc):
        credited = self.credited_date(doc)
        if not credited:
            self.finding(
                "warning",
                self.env._(
                    "%s: date of credited document unknown; the credit note is "
                    "treated as not late.",
                    doc_label(doc.move),
                ),
                record=doc.move,
            )
            return False
        when = doc.move.invoice_date or doc.move.date
        return (when - credited).days > LATE_DAYS

    # Section V (R33)

    def collect_withheld_from_company(self):
        for move in self.candidates(CUSTOMER_TYPES):
            doc = self.formats.document(move)
            for withholding in doc.withholdings(self.last):
                if withholding.category != "itbis_withholding" or not (
                    self.first <= withholding.date <= self.last
                ):
                    continue
                box = 31 if doc.ncf_type in GOVERNMENT_TYPES else 29
                self.add(
                    f"anexo_{box}",
                    withholding.amount,
                    move=move,
                    line=withholding.line,
                    tax_amount=withholding.amount,
                )

    def collect_mapped_accounts(self):
        """R33: Anexo 27, 28 and 30 from the accounts mapped in the settings."""
        closing = self.closing_moves()
        for number in (27, 28, 30):
            account = self.company[f"l10n_do_dgii_returns_anexo{number}_account_id"]
            if not account:
                continue
            lines = self.env["account.move.line"].search(
                self.line_domain() + [("account_id", "=", account.id)]
            )
            for line in lines:
                if line.move_id in closing:
                    continue
                self.add(
                    f"anexo_{number}", line.balance, move=line.move_id, line=line
                )

    # Section IX (R36, R57)

    def purchase_row(self, tax):
        row = tax.l10n_do_dgii_it1_purchase_row
        treatment = tax.l10n_do_dgii_itbis_treatment
        if treatment == "cost":
            return COST_ROWS.get(row, 47)
        if treatment == "proportional":
            return 53
        return DEDUCTIBLE_ROWS.get(row) or DEDUCTIBLE_ROWS.get(
            self.company.l10n_do_dgii_returns_destination or "taxed_goods"
        )

    def collect_purchases(self):
        moves = self.formats.period_moves(VENDOR_TYPES)
        self.formats.prefetch(moves)
        without_ncf = self.env["account.move"]
        for move in moves:
            ncf = move._l10n_do_dgii_reported_ncf()
            refund = move.move_type == "in_refund"
            for line in move.line_ids:
                tax = line.tax_line_id
                if tax.l10n_do_dgii_category != "itbis":
                    continue
                column = tax.l10n_do_dgii_it1_purchase_column or "goods"
                amount = dec(line.balance)
                if column == "imports":
                    if ncf:
                        self.import_itbis_606[move] += amount
                        self.f15_now[move] += amount
                    continue
                if not ncf:
                    without_ncf |= move
                    continue
                row = self.purchase_row(tax)
                self.add(f"anexo_{row}_{column}", amount, move=move, line=line)
                if row in (49, 50, 51, 53):
                    self.f15_now[move] += amount
                    self.paid_lines |= line
                else:
                    self.f14_now[move] += amount
            if ncf and ncf_type(ncf) in SPECIAL_REGIME_TYPES:
                # R35: Anexo 44 from 606 field 10.
                invoiced = dec(self.formats.document(move).invoiced)
                self.add("anexo_44", -invoiced if refund else invoiced, move=move)
        for move in without_ncf:
            self.finding(
                "warning",
                self.env._(
                    "ITBIS not deductible this period: %s has no fiscal number "
                    "(DGII allows deducting at most the ITBIS of 606).",
                    doc_label(move),
                ),
                record=move,
            )
        # R36.2: import-column ITBIS on any entry of P.
        lines = self.env["account.move.line"].search(
            self.line_domain()
            + [
                ("tax_line_id.l10n_do_dgii_category", "=", "itbis"),
                ("tax_line_id.l10n_do_dgii_it1_purchase_column", "=", "imports"),
            ]
        )
        for line in lines:
            row = self.purchase_row(line.tax_line_id)
            self.add(f"anexo_{row}_imports", line.balance, move=line.move_id, line=line)
            if row in (49, 50, 51, 53):
                self.paid_lines |= line
        # R57: ITBIS on entries that are neither sales nor vendor documents.
        others = self.env["account.move.line"].search(
            self.line_domain()
            + [
                ("tax_line_id.l10n_do_dgii_category", "=", "itbis"),
                ("move_id.move_type", "not in", list(CUSTOMER_TYPES + VENDOR_TYPES)),
            ]
        )
        others = others.filtered(
            lambda line: line.tax_line_id.l10n_do_dgii_it1_purchase_column != "imports"
        )
        for move in others.move_id:
            self.finding(
                "warning",
                self.env._(
                    "%s carries ITBIS but is neither a sales nor a vendor document: "
                    "it is not counted in the IT-1.",
                    move.display_name,
                ),
                record=move,
            )

    # Withholdings made by the company (R22)

    def withholdings_made(self):
        result = []
        for move in self.candidates(VENDOR_TYPES):
            doc = self.formats.document(move)
            for withholding in doc.withholdings(self.last):
                if self.first <= withholding.date <= self.last:
                    result.append((withholding, doc))
        lines = self.env["account.move.line"].search(
            self.line_domain()
            + [
                (
                    "tax_line_id.l10n_do_dgii_category",
                    "in",
                    list(WITHHOLDING_CATEGORIES),
                ),
                ("tax_line_id.type_tax_use", "!=", "sale"),
                ("move_id.move_type", "=", "entry"),
            ]
        )
        reconciled = {}
        for line in lines:
            move = line.move_id
            if move not in reconciled:
                reconciled[move] = self.reconciled_with_document(move)
            if reconciled[move]:
                continue
            result.append(
                (
                    Withholding(
                        line.tax_line_id.l10n_do_dgii_category,
                        abs(line.balance),
                        move.date,
                        line.tax_line_id,
                        abs(line.tax_base_amount),
                        line,
                    ),
                    None,
                )
            )
        return result

    @staticmethod
    def reconciled_with_document(move):
        counter = move.line_ids.filtered(
            lambda line: line.account_id.account_type in COUNTERPART_ACCOUNT_TYPES
        )
        partials = counter.matched_debit_ids | counter.matched_credit_ids
        others = (partials.debit_move_id | partials.credit_move_id).move_id - move
        return any(other.is_invoice(include_receipts=True) for other in others)

    # IT-1 section A (R26, R45, R58)

    def collect_section_a(self, withholdings):
        for withholding, doc in withholdings:
            if withholding.category != "itbis_withholding":
                continue
            tax = withholding.tax
            box = tax.l10n_do_dgii_it1_withholding_box
            if not box:
                self.name_tax_once(
                    tax,
                    self.env._(
                        "Withholding tax %s has no IT-1 withholding box: set it on "
                        "the tax.",
                        tax.name,
                    ),
                )
                continue
            box = int(box)
            move = doc.move if doc else withholding.line.move_id
            self.add(
                f"it1_{box}",
                withholding.base,
                move=move,
                line=withholding.line,
                base=withholding.base,
                tax_amount=withholding.amount,
            )
            group = self.section_a[box]
            group[0] += dec(withholding.amount)
            group[1] += 1
            if doc and doc.ncf:
                self.section_a_ncf += dec(withholding.amount)
            if box in NORMA_0226_BOXES and doc:
                self.check_norma_0226(withholding, doc, box)

    def check_norma_0226(self, withholding, doc, box):
        """R58"""
        partner = doc.move.commercial_partner_id
        ident = "".join(ch for ch in (partner.vat or "") if ch.isdigit())
        since = partner.l10n_do_dgii_electronic_since
        invoice_date = doc.move.invoice_date or doc.move.date
        if (
            withholding.date >= NORMA_0226_FROM
            and is_electronic(doc.ncf)
            and len(ident) == 9
            and since
            and since <= invoice_date
        ):
            self.finding(
                "warning",
                self.env._(
                    "%(document)s: ITBIS withheld on %(date)s from an authorised "
                    "electronic issuer on an e-CF; from 16 September 2026 Norma "
                    "General 02-26 says not to withhold it.",
                    document=doc_label(doc.move),
                    date=withholding.date,
                ),
                box=f"it1_{box}",
                record=doc.move,
            )

    # IR-17 (R27, R48, R50)

    def collect_ir17(self, withholdings):
        lines = {line for line, *_rest in ir17_lines(self.layout)}
        for withholding, doc in withholdings:
            if withholding.category != "isr_withholding":
                continue
            tax = withholding.tax
            concept = tax.l10n_do_dgii_ir17_concept
            move = doc.move if doc else withholding.line.move_id
            if not concept:
                self.name_tax_once(
                    tax,
                    self.env._(
                        "ISR withholding tax %s has no IR-17 concept: set it on the "
                        "tax.",
                        tax.name,
                    ),
                )
                continue
            if concept == "treaty":
                country = tax.l10n_do_dgii_treaty_country
                income = tax.l10n_do_dgii_treaty_income_type
                if not country or not income:
                    self.name_tax_once(
                        tax,
                        self.env._(
                            "Treaty withholding tax %s needs a treaty country and "
                            "income type.",
                            tax.name,
                        ),
                    )
                    continue
                code = f"r9c_{TREATY_COUNTRY_OFFSET[country] + int(income)}"
                self.add(
                    code,
                    withholding.base,
                    second=withholding.amount,
                    move=move,
                    line=withholding.line,
                    base=withholding.base,
                    tax_amount=withholding.amount,
                )
            else:
                line = CONCEPT_LINE[concept]
                if line not in lines:
                    self.name_tax_once(
                        tax,
                        self.env._(
                            "ISR withholding tax %(tax)s goes to IR-17 line %(line)s, "
                            "which the form of period %(period)s does not have.",
                            tax=tax.name,
                            line=line,
                            period=self.period,
                        ),
                    )
                    continue
                self.add(
                    f"ir17_{line}",
                    withholding.base,
                    move=move,
                    line=withholding.line,
                    base=withholding.base,
                    tax_amount=withholding.amount,
                )
                stats = self.isr_lines[line]
                stats[0] += dec(withholding.amount)
                stats[1] += 1
            if doc and doc.ncf:
                self.isr_ncf += dec(withholding.amount)

    # Previous credit (R42, R51)

    def new_credit_code(self, ret):
        if ret.kind == "it1":
            return "it1_34"
        return f"ir17_{ir17_box_numbers(ret.layout)['new_credit']}"

    def previous_credit_code(self):
        if self.kind == "it1":
            return "it1_29"
        return f"ir17_{ir17_box_numbers(self.layout)['previous_credit']}"

    def collect_previous_credit(self):
        before = previous_period(self.period)
        previous = self.env["l10n_do_dgii.return"].search(
            [
                ("company_id", "=", self.company.id),
                ("kind", "=", self.kind),
                ("period", "=", before),
                ("state", "in", ("filed", "closed")),
            ],
            order="version desc",
            limit=1,
        )
        code = self.previous_credit_code()
        if previous:
            box = previous.box_ids.filtered(
                lambda b: b.code == self.new_credit_code(previous)
            )
            self.add(code, box.amount)
        elif self.kind == "it1":
            self.finding(
                "warning",
                self.env._(
                    "No filed IT-1 for the previous period %s: enter the previous "
                    "credit if any.",
                    before,
                ),
                box=code,
            )

    # ------------------------------------------------------------------
    # Checks after the formulas (section H)
    # ------------------------------------------------------------------

    def check(self, derived):
        if self.company._l10n_do_dgii_missing_conditions():
            return
        boxes = derived["boxes"]

        def amount(code):
            return boxes[code]["amount"] if code in boxes else ZERO

        self.check_override(amount)
        self.check_period_ended()
        if self.kind == "it1":
            self.check_it1(derived, amount)
        else:
            self.check_ir17(amount)
        self.check_formats()

    def check_override(self, amount):
        """R42, R51: an override different from the default."""
        code = self.previous_credit_code()
        box = self.ret.box_ids.filtered(lambda b: b.code == code)
        default = r2(self.values[code]["ca"]) if code in self.values else ZERO
        if box.overridden and r2(box.manual_amount) != default:
            self.finding(
                "warning",
                self.env._(
                    "The previous credit is typed as %(typed)s; the previous "
                    "period's return gives %(default)s.",
                    typed=fmt_money(box.manual_amount),
                    default=fmt_money(default),
                ),
                box=code,
            )

    def check_period_ended(self):
        """R60"""
        if fields.Date.context_today(self.ret) <= self.last:
            self.finding(
                "warning",
                self.env._("The period %s has not ended yet.", self.period),
            )

    def check_it1(self, derived, amount):
        # R40
        classes = sum((amount(f"it1_{n}") for n in range(11, 16)), ZERO)
        if classes != amount("it1_10"):
            self.finding(
                "error",
                self.env._(
                    "IT-1 11 to 15 add up to %(classes)s but IT-1 10 is %(taxed)s; "
                    "DGII requires them to be equal.",
                    classes=fmt_money(classes),
                    taxed=fmt_money(amount("it1_10")),
                ),
                box="it1_10",
            )
        # R32, R60: negative boxes of Anexo IV.
        for number in range(20, 26):
            if amount(f"anexo_{number}") < 0:
                self.finding(
                    "warning",
                    self.env._(
                        "Anexo A box %(box)s is negative (%(amount)s): credit notes "
                        "exceed the period's sales of that income type.",
                        box=number,
                        amount=fmt_money(amount(f"anexo_{number}")),
                    ),
                    box=f"anexo_{number}",
                )
        # R38
        if amount("anexo_53_total") and not derived.get("denominator"):
            self.finding(
                "warning",
                self.env._(
                    "The proportionality coefficient cannot be computed: IT-1 1 is "
                    "zero, so no ITBIS subject to proportionality is admitted."
                ),
                box="anexo_54",
            )
        # R47
        for bases, form_box, rate in SECTION_A_GROUPS:
            withheld = sum((self.section_a[b][0] for b in bases), ZERO)
            count = sum(self.section_a[b][1] for b in bases)
            form = amount(f"it1_{form_box}")
            if count and abs(form - r2(withheld)) > tolerance(count):
                self.finding(
                    "error",
                    self.env._(
                        "IT-1 %(box)s: the ITBIS withheld is %(withheld)s, but the "
                        "form computes %(form)s at %(rate)s of the base; DGII takes "
                        "the form's amount.",
                        box=form_box,
                        withheld=fmt_money(withheld),
                        form=fmt_money(form),
                        rate=fmt_rate(rate),
                    ),
                    box=f"it1_{form_box}",
                )
        self.check_itbis_charged(amount)
        self.check_paid_lines()
        # R59
        if amount("it1_60"):
            filed = self.env["l10n_do_dgii.return"].search_count(
                [
                    ("company_id", "=", self.company.id),
                    ("kind", "=", "ir17"),
                    ("period", "=", self.period),
                    ("state", "in", ("filed", "closed")),
                ]
            )
            if not filed:
                self.finding(
                    "warning",
                    self.env._(
                        "The IR-17 of %s is not filed: DGII expects the ITBIS "
                        "withholdings of section A to be declared in the IR-17 "
                        "first.",
                        self.period,
                    ),
                    box="it1_60",
                )
        # R55
        f15, f12 = self.formats_now()
        anexo56 = amount("anexo_56_goods") + amount("anexo_56_services")
        for code, form, sent in blocking_findings(anexo56, f15, amount("it1_60"), f12):
            if code == "it1_60":
                message = self.env._(
                    "IT-1 60 (%(form)s) is smaller than the ITBIS withheld in 606 "
                    "(field 12: %(sent)s); DGII refuses such a return.",
                    form=fmt_money(form),
                    sent=fmt_money(sent),
                )
            else:
                message = self.env._(
                    "Anexo A 56, goods and services (%(form)s), is greater than "
                    "the ITBIS to credit of 606 (field 15: %(sent)s); DGII refuses "
                    "such a return.",
                    form=fmt_money(form),
                    sent=fmt_money(sent),
                )
            self.finding("error", message, box=code)

    def check_itbis_charged(self, amount):
        """R56"""
        form = amount("it1_21")
        ledger = r2(self.ledger_itbis)
        manual = ZERO
        for entry in self.ret.entry_ids:
            rate = CLASS_RATES.get(int(entry.it1_class), ZERO)
            sign = 1 if entry.sign == "positive" else -1
            manual += sign * r2(dec(entry.amount) * rate)
        late = r2(self.late_itbis)
        explained = late + manual
        rest = form - ledger - explained
        parts = []
        if late:
            parts.append(
                self.env._(
                    "late credit notes %(notes)s (%(amount)s)",
                    notes=", ".join(doc_label(m) for m in self.late_notes),
                    amount=fmt_money(late),
                )
            )
        if manual:
            parts.append(
                self.env._("manual entries (%s)", fmt_money(manual))
            )
        if rest:
            parts.append(self.env._("rounding (%s)", fmt_money(rest)))
        self.itbis_explanation = "; ".join(parts)
        if abs(rest) > tolerance(self.ledger_itbis_lines):
            self.finding(
                "warning",
                self.env._(
                    "ITBIS charged in the ledger %(ledger)s versus IT-1 21 %(form)s: "
                    "%(rest)s is not explained (explained: %(explained)s).",
                    ledger=fmt_money(ledger),
                    form=fmt_money(form),
                    rest=fmt_money(rest),
                    explained=self.itbis_explanation or "-",
                ),
                box="it1_21",
            )
        elif explained:
            self.finding(
                "warning",
                self.env._(
                    "ITBIS charged in the ledger %(ledger)s versus IT-1 21 %(form)s, "
                    "explained by %(explained)s.",
                    ledger=fmt_money(ledger),
                    form=fmt_money(form),
                    explained=self.itbis_explanation,
                ),
                box="it1_21",
            )

    def check_paid_lines(self):
        """R63.2: tax lines the closing entry cannot clear."""
        lines = self.paid_lines.filtered(
            lambda line: not line.tax_repartition_line_id.use_in_tax_closing
        )
        if lines:
            self.finding(
                "warning",
                self.env._(
                    "The closing entry will not clear these ITBIS lines, whose tax "
                    "distribution is not used in tax closing: %s.",
                    ", ".join(doc_label(m) for m in lines.move_id),
                ),
            )

    def check_ir17(self, amount):
        """R49"""
        for line, _concept, _name, _label, percent in ir17_lines(self.layout):
            withheld, count = self.isr_lines.get(line, (ZERO, 0))
            if not count:
                continue
            code = f"ir17_{line}"
            form = rate_amount(amount(code), percent / HUNDRED)
            if abs(form - r2(withheld)) > tolerance(count):
                self.finding(
                    "error",
                    self.env._(
                        "IR-17 line %(line)s: the ISR withheld is %(withheld)s, but "
                        "the form computes %(form)s at %(rate)s for %(period)s.",
                        line=line,
                        withheld=fmt_money(withheld),
                        form=fmt_money(form),
                        rate=fmt_rate(percent / HUNDRED),
                        period=self.period,
                    ),
                    box=code,
                )

    # Formats (R53-R55)

    def sent_report(self, fmt):
        return self.env["l10n_do_dgii.report"].search(
            [
                ("company_id", "=", self.company.id),
                ("format", "=", fmt),
                ("period", "=", self.period),
                ("state", "=", "sent"),
            ],
            order="version desc",
            limit=1,
        )

    def formats_now(self):
        """R55: 606 fields 15 and 12 of P as the formats module computes them
        now."""
        builder = ReportBuilder(self._format_report("606"))
        builder.build()
        field15 = ZERO
        field12 = ZERO
        for row in builder.rows:
            move = row["move"]
            sign = -1 if move and move.move_type == "in_refund" else 1
            amounts = row["amounts"]
            field12 += sign * dec(amounts.get("amount_itbis_withheld", 0))
            if row["kind"] == "first":
                field15 += sign * dec(amounts.get("amount_itbis_advance", 0))
                field15 -= self.import_itbis_606.get(move, ZERO)
        return field15, field12

    def check_formats(self):
        needed = ["606", "607"] if self.kind == "it1" else ["606"]
        if self.kind == "ir17" and any(
            ncf_type(m._l10n_do_dgii_reported_ncf()) in ABROAD_TYPES
            for m in self.formats.period_moves(("in_invoice",))
        ):
            needed.append("609")
        reports = {}
        for fmt in needed:
            reports[fmt] = self.sent_report(fmt)
            if not reports[fmt]:
                # R53
                self.finding(
                    "warning",
                    self.env._(
                        "Format %(format)s of %(period)s is not marked as sent; DGII "
                        "requires it before the %(kind)s.",
                        format=fmt,
                        period=self.period,
                        kind="IT-1" if self.kind == "it1" else "IR-17",
                    ),
                )
        sent_606 = reports.get("606")
        if self.kind == "it1":
            if sent_606:
                self.compare_606_it1(sent_606)
            if reports.get("607"):
                self.compare_607(reports["607"])
        elif sent_606:
            sent_609 = self.sent_report("609")
            sent = self.sum_field(sent_606, "amount_isr_withheld") + self.sum_field(
                sent_609, "amount_isr_withheld"
            )
            self.compare(
                self.env._("ISR withheld"),
                r2(self.isr_ncf),
                sent,
                self.env._("606 field 18 and 609 field 13"),
            )

    @staticmethod
    def sum_field(report, name, first_only=False, by_move=None):
        total = ZERO
        for line in report.line_ids:
            if first_only and line.kind != "first":
                continue
            sign = -1 if line.move_id.move_type in ("in_refund", "out_refund") else 1
            amount = sign * dec(line[name])
            total += amount
            if by_move is not None:
                by_move[line.move_id] += amount
        return r2(total)

    def compare(self, what, ours, sent, field, moves=None):
        """R54: one warning per difference with the formats as sent."""
        if r2(ours) == r2(sent):
            return
        message = self.env._(
            "%(what)s differs from the formats as sent: %(field)s sent %(sent)s, "
            "now %(now)s.",
            what=what,
            field=field,
            sent=fmt_money(sent),
            now=fmt_money(ours),
        )
        if moves:
            message += " " + self.env._(
                "Documents that differ: %s.", ", ".join(doc_label(m) for m in moves)
            )
        self.finding("warning", message)

    def compare_606_it1(self, report):
        # R54.1
        sent_by_move = defaultdict(lambda: ZERO)
        sent15 = self.sum_field(report, "amount_itbis_advance", True, sent_by_move)
        now15 = sum(self.f15_now.values(), ZERO)
        moves = [
            move
            for move in set(sent_by_move) | set(self.f15_now)
            if r2(sent_by_move.get(move, ZERO)) != r2(self.f15_now.get(move, ZERO))
        ]
        self.compare(
            self.env._("ITBIS to credit (Anexo A 52 and 53 with imports)"),
            now15,
            sent15,
            self.env._("606 field 15"),
            moves,
        )
        # R54.2
        sent_by_move = defaultdict(lambda: ZERO)
        sent14 = self.sum_field(report, "amount_itbis_cost", True, sent_by_move)
        now14 = sum(self.f14_now.values(), ZERO)
        moves = [
            move
            for move in set(sent_by_move) | set(self.f14_now)
            if r2(sent_by_move.get(move, ZERO)) != r2(self.f14_now.get(move, ZERO))
        ]
        self.compare(
            self.env._("ITBIS carried to cost (Anexo A 48)"),
            now14,
            sent14,
            self.env._("606 field 14"),
            moves,
        )
        # R54.3
        self.compare(
            self.env._("ITBIS withheld (IT-1 section A)"),
            self.section_a_ncf,
            self.sum_field(report, "amount_itbis_withheld"),
            self.env._("606 field 12"),
        )

    def compare_607(self, report):
        """R54.5: pre-electronic NCF types against 607 field 8."""
        sent = defaultdict(lambda: [0, ZERO])
        for line in report.line_ids:
            if line.kind != "first":
                continue
            tally = sent[ncf_type(line.ncf)]
            tally[0] += 1
            tally[1] += dec(line.amount_invoiced)
        if report.consumer_below_count:
            sent["02"][0] += report.consumer_below_count
            sent["02"][1] += dec(report.consumer_below_invoiced)
        for kind in sorted(set(sent) | set(self.b_types)):
            ours = self.b_types.get(kind, [0, ZERO])
            theirs = sent.get(kind, [0, ZERO])
            if ours[0] != theirs[0] or r2(ours[1]) != r2(theirs[1]):
                self.finding(
                    "warning",
                    self.env._(
                        "NCF type %(type)s: Anexo A counts %(count)s documents for "
                        "%(amount)s, the 607 as sent %(sent_count)s for "
                        "%(sent_amount)s.",
                        type=kind,
                        count=ours[0],
                        amount=fmt_money(ours[1]),
                        sent_count=theirs[0],
                        sent_amount=fmt_money(theirs[1]),
                    ),
                )
