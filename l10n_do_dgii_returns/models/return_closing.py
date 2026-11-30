"""Closing entries of filed returns (spec section I, R62-R66)."""

from collections import defaultdict

from odoo import Command
from odoo.exceptions import UserError

from ..const import IX_COLUMNS, ir17_box_numbers
from .return_compute import ZERO, dec, fmt_money, r2

INTERNAL = "l10n_do_dgii_returns_internal"
PAID_ROWS = (49, 50, 51, 53)
SECTION_A_BASES = (39, 40, 42, 43, 44, 45, 47, 48)


class ClosingBuilder:
    def __init__(self, ret):
        self.ret = ret
        self.env = ret.env
        self.company = ret.company_id
        self.boxes = {box.code: box for box in ret.box_ids}
        self.lines = []

    def _(self, message, *args, **kwargs):
        return self.env._(message, *args, **kwargs)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def amount(self, code):
        box = self.boxes.get(code)
        return r2(box.amount) if box else ZERO

    def setting(self, name, label):
        """R62: an account (or the journal) of the settings, refused when unset."""
        value = self.company._l10n_do_dgii_returns_setting(name)
        if not value:
            raise UserError(
                self._(
                    "The closing entry needs the setting '%s'; set it in the "
                    "accounting settings (DGII returns).",
                    label,
                )
            )
        return value

    def add(self, account, balance, label):
        """One line per account and purpose; balance = debit - credit."""
        balance = r2(balance)
        if not balance:
            return
        for line in self.lines:
            if line["account"] == account and line["label"] == label:
                line["balance"] += balance
                return
        self.lines.append({"account": account, "balance": balance, "label": label})

    def add_setting(self, name, setting_label, balance, label):
        if r2(balance):
            self.add(self.setting(name, setting_label), balance, label)

    def add_counterpart(self, code, balance, label):
        """R8: a manual reduction books its counterpart account."""
        if not r2(balance):
            return
        box = self.boxes[code]
        if not box.counterpart_account_id:
            raise UserError(
                self._(
                    "Box %(box)s has an amount but no counterpart account; set it "
                    "on the box before posting the closing entry.",
                    box=box.number,
                )
            )
        self.add(box.counterpart_account_id, balance, label)

    def sources(self, *codes):
        return self.ret.box_ids.filtered(lambda b: b.code in codes).source_ids

    @staticmethod
    def by_account(sources, value):
        result = defaultdict(lambda: ZERO)
        for source in sources:
            if source.line_id:
                result[source.line_id.account_id] += dec(value(source))
        return result

    # ------------------------------------------------------------------
    # IT-1 (R63)
    # ------------------------------------------------------------------

    def it1_lines(self):
        # 1. ITBIS charged
        label = self._("ITBIS charged (IT-1 16-21)")
        for account, balance in self.by_account(
            self.sources("it1_21"), lambda s: s.line_id.balance
        ).items():
            self.add(account, -balance, label)
        # 2. ITBIS paid (only lines used in tax closing)
        label = self._("ITBIS paid (Anexo A 49-53, IT-1 22-25)")
        codes = [f"anexo_{row}_{column}" for row in PAID_ROWS for column in IX_COLUMNS]
        paid = self.sources(*codes).filtered(
            lambda s: s.line_id.tax_repartition_line_id.use_in_tax_closing
        )
        for account, balance in self.by_account(
            paid, lambda s: s.line_id.balance
        ).items():
            self.add(account, -balance, label)
        # 3. Non-admitted proportional ITBIS
        self.add_setting(
            "non_admitted",
            self._("Non-admitted proportional ITBIS account"),
            self.amount("anexo_53_total") - self.amount("anexo_55_total"),
            self._("Non-admitted proportional ITBIS (Anexo A 53 - 55)"),
        )
        # 4. Withheld from the company
        label = self._("ITBIS withheld from the company (Anexo A 29, 31)")
        for account, withheld in self.by_account(
            self.sources("anexo_29", "anexo_31"), lambda s: s.tax_amount
        ).items():
            self.add(account, -withheld, label)
        for number in (27, 28, 30):
            amount = self.amount(f"anexo_{number}")
            if amount:
                account = self.company[f"l10n_do_dgii_returns_anexo{number}_account_id"]
                self.add(
                    account,
                    -amount,
                    self._("Computable payments (Anexo A %s)", number),
                )
        # 5. Previous credit
        self.add_setting(
            "itbis_carried",
            self._("ITBIS credit carried forward account"),
            -self.amount("it1_29"),
            self._("Previous credit (IT-1 29)"),
        )
        # 6. Manual reductions
        for number in (28, 31, 32):
            self.add_counterpart(
                f"it1_{number}",
                -self.amount(f"it1_{number}"),
                self._("IT-1 %s", number),
            )
        # 7. Result
        self.add_setting(
            "itbis_payable",
            self._("ITBIS payable account"),
            -self.amount("it1_33"),
            self._("Difference to pay (IT-1 33)"),
        )
        self.add_setting(
            "itbis_carried",
            self._("ITBIS credit carried forward account"),
            self.amount("it1_34"),
            self._("New credit (IT-1 34)"),
        )
        # 8. Withheld by the company
        label = self._("ITBIS withheld by the company (IT-1 39-49)")
        codes = [f"it1_{n}" for n in SECTION_A_BASES]
        for account, withheld in self.by_account(
            self.sources(*codes), lambda s: s.tax_amount
        ).items():
            self.add(account, withheld, label)
        self.add_setting(
            "withholding_payable",
            self._("ITBIS withholdings payable account"),
            -self.amount("it1_62"),
            self._("Withholdings to pay (IT-1 62)"),
        )
        self.add_counterpart("it1_61", -self.amount("it1_61"), self._("IT-1 61"))
        self.add_counterpart("it1_61", self.amount("it1_63"), self._("IT-1 63"))
        # 9. Difference
        explanation = self.ret.itbis_explanation or self._("rounding")
        self.add_difference(self._("Return differences: %s", explanation))

    # ------------------------------------------------------------------
    # IR-17 (R64)
    # ------------------------------------------------------------------

    def ir17_lines(self):
        numbers = ir17_box_numbers(self.ret.layout)

        def code(key):
            return f"ir17_{numbers[key]}"

        label = self._("ISR withheld (IR-17 lines and R9C)")
        codes = [b.code for b in self.ret.box_ids if b.form in ("ir17", "r9c")]
        for account, withheld in self.by_account(
            self.sources(*codes), lambda s: s.tax_amount
        ).items():
            self.add(account, withheld, label)
        complementary = self.boxes[code("complementary")]
        self.add_setting(
            "complementary",
            self._("Complementary-benefits tax expense account"),
            r2(complementary.second_amount),
            self._("Complementary benefits (IR-17 %s)", complementary.number),
        )
        previous = self.boxes[code("previous_credit")]
        self.add_setting(
            "isr_carried",
            self._("ISR credit carried forward account"),
            -self.amount(previous.code),
            self._("Previous credit (IR-17 %s)", previous.number),
        )
        for key in ("offsets", "payments"):
            box = self.boxes[code(key)]
            self.add_counterpart(
                box.code, -self.amount(box.code), self._("IR-17 %s", box.number)
            )
        self.add_setting(
            "isr_payable",
            self._("ISR withholdings payable account"),
            -self.amount(code("difference")),
            self._("Difference to pay (IR-17 %s)", numbers["difference"]),
        )
        self.add_setting(
            "isr_carried",
            self._("ISR credit carried forward account"),
            self.amount(code("new_credit")),
            self._("New credit (IR-17 %s)", numbers["new_credit"]),
        )
        self.add_difference(self._("Return differences"))

    def add_difference(self, label):
        rest = -sum((line["balance"] for line in self.lines), ZERO)
        self.add_setting(
            "difference",
            self._("Return differences account"),
            rest,
            label,
        )

    # ------------------------------------------------------------------
    # Posting
    # ------------------------------------------------------------------

    def post(self):
        ret = self.ret
        last = ret._period_last_day()
        # R65
        lock = max(
            self.company.fiscalyear_lock_date or last.min,
            self.company.hard_lock_date or last.min,
        )
        if last <= lock:
            raise UserError(
                self._(
                    "The closing entry would be dated %(date)s, on or before the "
                    "company's lock date %(lock)s.",
                    date=last,
                    lock=lock,
                )
            )
        journal = self.setting("journal", self._("Closing journal"))
        if ret.kind == "it1":
            self.it1_lines()
            ref = f"IT-1 {ret.period} v{ret.version}"
        else:
            self.ir17_lines()
            ref = f"IR-17 {ret.period} v{ret.version}"
        if not self.lines:
            raise UserError(self._("The closing entry would have no lines."))
        # R66: first reverse the closing entry of the latest earlier version.
        previous = self.env["l10n_do_dgii.return"].search(
            [
                ("company_id", "=", ret.company_id.id),
                ("kind", "=", ret.kind),
                ("period", "=", ret.period),
                ("version", "<", ret.version),
                ("closing_move_id", "!=", False),
            ],
            order="version desc",
            limit=1,
        )
        reversal = self.env["account.move"]
        if previous and previous.closing_move_id.state == "posted":
            original = previous.closing_move_id
            reversal = original._reverse_moves(
                [
                    {
                        "date": original.date,
                        "ref": self._("Reversal of %s", original.ref),
                    }
                ]
            )
            reversal.action_post()
        move = self.env["account.move"].create(
            {
                "move_type": "entry",
                "journal_id": journal.id,
                "date": last,
                "ref": ref,
                "line_ids": [
                    Command.create(
                        {
                            "account_id": line["account"].id,
                            "name": line["label"],
                            "debit": max(float(line["balance"]), 0.0),
                            "credit": max(-float(line["balance"]), 0.0),
                            "tax_ids": [Command.clear()],
                        }
                    )
                    for line in self.lines
                ],
            }
        )
        move.action_post()
        values = {"closing_move_id": move.id, "state": "closed"}
        if reversal:
            values["reversed_closing_move_id"] = reversal.id
        ret.with_context(**{INTERNAL: True}).write(values)
        message = self._(
            "Closing entry %(move)s posted (%(total)s).",
            move=move.display_name,
            total=fmt_money(sum(move.line_ids.mapped("debit"))),
        )
        ret.message_post(body=message)
        # R63: the IT-1 sets the tax lock date.
        if ret.kind == "it1" and (
            not self.company.tax_lock_date or self.company.tax_lock_date < last
        ):
            self.company.sudo().tax_lock_date = last
        return move
