# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
import re

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import format_amount, format_date

from ..const import BANESCO_METHOD_CODE, CHANNELS, FILE_METHOD_CODES
from ..file_text import (
    amount_to_cents,
    normalize_email,
    normalize_identification,
    normalize_phone,
    normalize_text,
)

DEBIT_ACCOUNT_RE = re.compile(r"^[0-9]{1,12}$")
BENEFICIARY_ACCOUNT_RE = re.compile(r"^[0-9]{1,20}$")
BANESCO_CURRENCIES = ("DOP", "USD")
IDENTIFICATION_LENGTH = 15
NAME_LENGTH = 30
DESCRIPTION_LENGTH = 30
MAX_CENTS = 999999999999  # 12 digits, 2 of them decimals (R28)
MAX_COUNT = 999999999  # 9 digits (R29)
HEADER_LENGTH = 79
DETAIL_LENGTH = 188
RECORD_END = "\r\n"


class AccountPaymentOrder(models.Model):
    _inherit = "account.payment.order"

    l10n_do_channel = fields.Selection(
        selection=CHANNELS,
        string="Interbank Channel",
        compute="_compute_l10n_do_channel",
        store=True,
        readonly=False,
        precompute=True,
        tracking=True,
        help="How payments to accounts at other banks travel: ACH batches or "
        "instant payments (LBTR). Payments to accounts at the order's own bank "
        "are internal transfers whatever the channel.",
    )

    @api.depends("payment_method_line_id")
    def _compute_l10n_do_channel(self):
        """R20: taken from the payment method line when the method is chosen."""
        for order in self:
            method_line = order.payment_method_line_id
            if method_line.payment_method_id.code in FILE_METHOD_CODES:
                order.l10n_do_channel = method_line.l10n_do_channel or "ach"
            else:
                order.l10n_do_channel = False

    def write(self, vals):
        if "l10n_do_channel" in vals:
            for order in self:
                if (
                    order.state not in ("draft", "open")
                    and order.l10n_do_channel != vals["l10n_do_channel"]
                ):
                    raise UserError(
                        self.env._(
                            "The interbank channel of payment order %(order)s cannot "
                            "be changed once its file is generated.",
                            order=order.display_name,
                        )
                    )
        return super().write(vals)

    def _l10n_do_is_banesco_order(self):
        self.ensure_one()
        return self.payment_method_id.code == BANESCO_METHOD_CODE

    # ------------------------------------------------------------------
    # Checks (spec section E)
    # ------------------------------------------------------------------

    def _l10n_do_raise_errors(self, errors):
        self.ensure_one()
        if errors:
            raise UserError(
                self.env._(
                    "The Banesco file of payment order %(order)s cannot be "
                    "prepared:\n%(errors)s",
                    order=self.display_name,
                    errors="\n".join(f"- {error}" for error in errors),
                )
            )

    def _l10n_do_banesco_debit_errors(self):
        """R21: the journal's bank account is a Banesco account of 1-12 digits."""
        self.ensure_one()
        journal = self.journal_id
        if not journal:
            return [self.env._("The order has no bank journal.")]
        account = journal.bank_account_id
        if not account:
            return [
                self.env._(
                    "The bank journal %(journal)s has no bank account.",
                    journal=journal.display_name,
                )
            ]
        errors = []
        number = account.sanitized_acc_number or ""
        if not account.bank_id._l10n_do_is_banesco():
            errors.append(
                self.env._(
                    "The debit account %(account)s of journal %(journal)s is not an "
                    "account at Banesco.",
                    account=number,
                    journal=journal.display_name,
                )
            )
        if not DEBIT_ACCOUNT_RE.match(number):
            errors.append(
                self.env._(
                    "The debit account %(account)s of journal %(journal)s must have "
                    "1 to 12 digits and nothing else.",
                    account=number,
                    journal=journal.display_name,
                )
            )
        return errors

    def _l10n_do_banesco_line_errors(self, line):
        """R22-R24, R26, R27 for one payment line."""
        self.ensure_one()
        errors = []

        def add(problem):
            errors.append(
                self.env._(
                    "Payment line %(line)s (%(partner)s): %(problem)s",
                    line=line.name,
                    partner=line.partner_id.display_name,
                    problem=problem,
                )
            )

        currency = line.currency_id.name
        if currency not in BANESCO_CURRENCIES:
            add(
                self.env._(
                    "the currency %(currency)s cannot be paid in a Banesco file, "
                    "only DOP or USD.",
                    currency=currency,
                )
            )
        account = line.partner_bank_id
        if not account:
            add(self.env._("there is no bank account to pay."))
        else:
            number = account.sanitized_acc_number or ""
            bank = account.bank_id
            if not bank:
                add(
                    self.env._(
                        "the bank account %(account)s has no bank.", account=number
                    )
                )
            if not BENEFICIARY_ACCOUNT_RE.match(number):
                add(
                    self.env._(
                        "the account number %(account)s must have 1 to 20 digits "
                        "and nothing else.",
                        account=number,
                    )
                )
            if not account.l10n_do_account_type:
                add(
                    self.env._(
                        "the bank account %(account)s has no Dominican account type "
                        "(savings or current).",
                        account=number,
                    )
                )
            if account.currency_id and account.currency_id != line.currency_id:
                add(
                    self.env._(
                        "the bank account %(account)s is in %(account_currency)s but "
                        "the payment is in %(currency)s.",
                        account=number,
                        account_currency=account.currency_id.name,
                        currency=currency,
                    )
                )
            if bank and not bank._l10n_do_is_banesco():
                if currency == "USD":
                    add(
                        self.env._(
                            "a USD payment can only go to an account at Banesco, "
                            "and %(bank)s is not Banesco.",
                            bank=bank.name,
                        )
                    )
                elif self.l10n_do_channel == "lbtr" and not bank.l10n_do_lbtr_code:
                    add(
                        self.env._(
                            "the bank %(bank)s has no LBTR code, which instant "
                            "payments need.",
                            bank=bank.name,
                        )
                    )
                elif self.l10n_do_channel != "lbtr" and not bank.l10n_do_ach_routing:
                    add(
                        self.env._(
                            "the bank %(bank)s has no ACH routing number, which ACH "
                            "payments need.",
                            bank=bank.name,
                        )
                    )
            holder = account.acc_holder_name or line.partner_id.name
            if not normalize_text(holder, NAME_LENGTH):
                add(
                    self.env._(
                        "the account holder name %(name)s has nothing left once the "
                        "characters the bank refuses are removed.",
                        name=holder or "",
                    )
                )
        vat = self._l10n_do_line_identification(line)
        identification = normalize_identification(vat)
        if not identification:
            add(self.env._("the partner has no tax ID (RNC or cédula)."))
        elif len(identification) > IDENTIFICATION_LENGTH:
            add(
                self.env._(
                    "the tax ID %(vat)s gives %(identification)s, which has more "
                    "than 15 characters.",
                    vat=vat,
                    identification=identification,
                )
            )
        return errors

    # ------------------------------------------------------------------
    # What the file says about a beneficiary. Other modules override these
    # hooks (a payroll order identifies an employee by the identity document
    # of their payslip); by default they return the partner's data.
    # ------------------------------------------------------------------

    def _l10n_do_line_identification(self, line):
        """R26, R43: the identification of a payment line's beneficiary, before
        normalisation: the tax ID of the partner's commercial entity."""
        self.ensure_one()
        return line.partner_id.commercial_partner_id.vat or ""

    def _l10n_do_payment_identification(self, payment):
        """R37, R43: the identification of a payment's beneficiary, before
        normalisation: the tax ID of the partner's commercial entity."""
        self.ensure_one()
        return payment.partner_id.commercial_partner_id.vat or ""

    def _l10n_do_payment_contact(self, payment):
        """R45, R46: the email and phone of a payment's beneficiary, before
        normalisation: the partner's, or its commercial entity's."""
        self.ensure_one()
        partner = payment.partner_id
        commercial = partner.commercial_partner_id
        return (
            partner.email or commercial.email or "",
            partner.phone or commercial.phone or "",
        )

    def _l10n_do_banesco_transaction_type(self):
        """R19, R36.3: the transaction type of the header, from the method line."""
        self.ensure_one()
        return self.payment_method_line_id.l10n_do_transaction_type or "PP"

    def _l10n_do_banesco_lot_errors(self, lines):
        """R25: one execution date and one currency for the whole order."""
        self.ensure_one()
        keys = sorted({(line.date, line.currency_id) for line in lines}, key=str)
        if len(keys) <= 1:
            return []
        found = ", ".join(
            f"{format_date(self.env, day) if day else '-'} {currency.name}"
            for day, currency in keys
        )
        return [
            self.env._(
                "The payments have more than one execution date or currency "
                "(%(found)s), but a Banesco file has one date and one currency. Use a "
                "fixed execution date or split the order.",
                found=found,
            )
        ]

    def _l10n_do_banesco_payment_errors(self):
        """R25, R28, R29 on the payments, when the file is generated."""
        self.ensure_one()
        errors = []
        if len(self.payment_lot_ids) > 1:
            errors += self._l10n_do_banesco_lot_errors(self.payment_ids)
        total = 0
        for payment in self._l10n_do_banesco_payments():
            cents = amount_to_cents(payment.amount, payment.currency_id)
            total += cents
            if cents <= 0 or cents > MAX_CENTS:
                errors.append(
                    self.env._(
                        "Payment %(payment)s (%(partner)s): the amount %(amount)s must "
                        "be greater than zero and fit in the file's 12 digits (at "
                        "most 9,999,999,999.99).",
                        payment=payment.memo or payment.display_name,
                        partner=payment.partner_id.display_name,
                        amount=format_amount(
                            self.env, payment.amount, payment.currency_id
                        ),
                    )
                )
        if total > MAX_CENTS:
            errors.append(
                self.env._(
                    "The total of the order does not fit in the file's 12 digits (at "
                    "most 9,999,999,999.99); split the order."
                )
            )
        if len(self.payment_ids) > MAX_COUNT:
            errors.append(
                self.env._(
                    "The order has %(count)s payments; a Banesco file holds at most "
                    "999,999,999.",
                    count=len(self.payment_ids),
                )
            )
        return errors

    def _l10n_do_banesco_errors(self, at_generation=False):
        """Every problem of the order, one message per problem (section E)."""
        self.ensure_one()
        errors = self._l10n_do_banesco_debit_errors()
        for line in self.payment_line_ids:
            for error in self._l10n_do_banesco_line_errors(line):
                if error not in errors:
                    errors.append(error)
        if at_generation:
            errors += self._l10n_do_banesco_payment_errors()
        else:
            errors += self._l10n_do_banesco_lot_errors(self.payment_line_ids)
        return errors

    def draft2open(self):
        """Section E: check Banesco orders at confirmation, with the payment
        dates that OCA sets, before any payment is created."""
        for order in self:
            if order._l10n_do_is_banesco_order():
                for line in order.payment_line_ids:
                    line.write(line._prepare_write_draft2open())
                order._l10n_do_raise_errors(order._l10n_do_banesco_errors())
        return super().draft2open()

    # ------------------------------------------------------------------
    # File generation (spec section F)
    # ------------------------------------------------------------------

    def _l10n_do_file_generators(self):
        """R17, R52: one generator per bank file method of this module."""
        return {BANESCO_METHOD_CODE: self._l10n_do_banesco_file}

    def generate_payment_file(self):
        self.ensure_one()
        generator = self._l10n_do_file_generators().get(self.payment_method_id.code)
        if generator:
            return generator()
        return super().generate_payment_file()

    def _l10n_do_banesco_payments(self):
        """R32: the payments of the lot in OCA's payment sequence."""
        self.ensure_one()
        return self.payment_ids.sorted(lambda p: (p.payment_lot_id.name or "", p.id))

    def _l10n_do_banesco_file(self):
        """R31-R39: the Banesco file, as (bytes, extension)."""
        self.ensure_one()
        self._l10n_do_raise_errors(self._l10n_do_banesco_errors(at_generation=True))
        lot = self.payment_lot_ids
        payments = self._l10n_do_banesco_payments()
        details = [self._l10n_do_banesco_detail(payment) for payment in payments]
        total = sum(cents for _record, cents in details)
        header = self._l10n_do_banesco_header(lot, total, len(details))
        records = [header] + [record for record, _cents in details]
        content = "".join(record + RECORD_END for record in records)
        return content.encode("ascii"), "txt"

    def _l10n_do_banesco_header(self, lot, total, count):
        """R36 and Appendix B.1."""
        self.ensure_one()
        record = "".join(
            [
                "C",
                normalize_text(self.description or self.name, 30).ljust(30),
                self._l10n_do_banesco_transaction_type().ljust(2),
                (self.journal_id.bank_account_id.sanitized_acc_number or "").ljust(12),
                lot.date.strftime("%d/%m/%Y"),
                lot.currency_id.name,
                str(total).zfill(12),
                str(count).zfill(9),
            ]
        )
        return self._l10n_do_check_length(record, HEADER_LENGTH)

    def _l10n_do_banesco_detail(self, payment):
        """R37 and Appendix B.2; returns (record, amount in cents)."""
        self.ensure_one()
        account = payment.partner_bank_id
        bank = account.bank_id
        if bank._l10n_do_is_banesco():
            indicator, bank_code = "B", ""
        elif self.l10n_do_channel == "lbtr":
            indicator, bank_code = "L", bank.l10n_do_lbtr_code
        else:
            indicator, bank_code = "A", bank.l10n_do_ach_routing
        partner = payment.partner_id
        email, phone = self._l10n_do_payment_contact(payment)
        cents = amount_to_cents(payment.amount, payment.currency_id)
        record = "".join(
            [
                "D",
                indicator,
                normalize_text(
                    account.acc_holder_name or partner.name, NAME_LENGTH
                ).ljust(NAME_LENGTH),
                account.sanitized_acc_number.ljust(20),
                account._l10n_do_account_type_code(),
                (bank_code or "").ljust(12),
                str(cents).zfill(12),
                normalize_identification(
                    self._l10n_do_payment_identification(payment)
                ).ljust(IDENTIFICATION_LENGTH),
                normalize_text(payment.payment_reference, DESCRIPTION_LENGTH).ljust(
                    DESCRIPTION_LENGTH
                ),
                normalize_email(email).ljust(50),
                normalize_phone(phone).ljust(16),
            ]
        )
        return self._l10n_do_check_length(record, DETAIL_LENGTH), cents

    def _l10n_do_check_length(self, record, length):
        # The checks above keep every field in its width; this guards the layout.
        if len(record) != length or not record.isascii():
            raise UserError(
                self.env._(
                    "Internal error: a Banesco file record of %(found)s characters "
                    "was built instead of %(expected)s.",
                    found=len(record),
                    expected=length,
                )
            )
        return record
