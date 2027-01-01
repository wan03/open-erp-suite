# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Choices of the accounting and tax policy, with a one-line explanation
of each option and the source that supports it (spec C.2, C.3). The texts
are ours; they summarise the sources the spec names."""

# Constants: there is no env here, and the texts are translated when shown.
# pylint: disable=prefer-env-translation
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)

SRC_IFRIC = _lt(
    "IFRS Interpretations Committee, agenda decision on holdings of "
    "cryptocurrencies (June 2019): not cash and not a financial asset; an "
    "intangible asset under IAS 38, or inventory under IAS 2 when held for sale "
    "in the ordinary course of business; a broker-trader may use fair value less "
    "costs to sell (IAS 2.3(b))."
)
SRC_IAS38_COST = _lt(
    "IAS 38.74 (cost model) and IAS 36 (impairment, reversal up to the amount "
    "before impairment), as cited by the IFRS Interpretations Committee's 2019 "
    "decision."
)
SRC_IAS38_REVAL = _lt(
    "IAS 38.75-87 (revaluation model): needs an active market; increases go to a "
    "surplus in equity, decreases first reduce that surplus; the surplus may be "
    "moved to retained earnings when the asset is sold."
)
SRC_IAS2 = _lt(
    "IAS 2.9 and 2.28-2.33: inventory at the lower of cost and net realisable "
    "value; a write-down is reversed only up to the original write-down."
)
SRC_IAS2_BROKER = _lt(
    "IAS 2.3(b): commodity broker-traders may measure their inventory at fair "
    "value less costs to sell, with changes in profit or loss."
)
SRC_ASU = _lt(
    "FASB ASU 2023-08 (Subtopic 350-60), as summarised by the AICPA's Journal of "
    "Accountancy (July 2024): for years starting after 15 December 2024, in-scope "
    "crypto assets at fair value with changes in net income; before, cost less "
    "impairment."
)
SRC_IRS_FAQ = _lt(
    "IRS, frequently asked questions on virtual currency transactions: receiving "
    "crypto for goods or services is income at its fair value, which becomes the "
    "basis; selling, exchanging or paying with it is a disposal; held more than "
    "one year is long term; units may be specifically identified, otherwise first "
    "in, first out; moving between one's own wallets is not taxable."
)
SRC_IRS_NOTICE = _lt(
    "IRS Notice 2014-21: virtual currency is property for US federal tax purposes."
)
SRC_IRS_REVPROC = _lt(
    "IRS Rev. Proc. 2024-28: from 1 January 2025 basis is tracked wallet by "
    "wallet (account by account), with standing orders for specific "
    "identification."
)
SRC_DGII = _lt(
    "DGII technical answers of October 2021, October 2023 and September 2024: "
    "crypto assets are not legal tender nor foreign currency in the Dominican "
    "Republic; the income is taxable when the holdings are turned into money "
    "recognised in the country (Código Tributario arts. 267, 268, 296 and 297); "
    "there is no specific register or form."
)
SRC_LAW_30_26 = _lt(
    "Ley 30-26 (18 June 2026) and the published draft of its regulation (art. 18) "
    "bring digital assets and crypto assets into capital assets (Código "
    "Tributario art. 289); check the official text."
)
SRC_NONE = _lt(
    "Not prescribed by the sources above: allowed because some accountants use "
    "it; the business takes this choice."
)
SRC_OWN = _lt(
    "A setting of this module, not an accounting rule: choose it with your accountant."
)

# choice field -> option value -> (explanation, sources)
OPTIONS = {
    "cost_method": {
        "fifo": (
            _lt("The oldest units are the first to leave."),
            [SRC_IRS_FAQ],
        ),
        "average": (
            _lt("Every unit of the pool carries the same average cost."),
            [SRC_NONE],
        ),
        "specific": (
            _lt(
                "The person picks the lots; automatic disposals follow the "
                "standing order."
            ),
            [SRC_IRS_FAQ, SRC_IRS_REVPROC],
        ),
    },
    "specific_order": {
        "fifo": (_lt("Oldest lot first."), [SRC_IRS_REVPROC]),
        "lifo": (_lt("Newest lot first."), [SRC_IRS_REVPROC]),
        "hifo": (_lt("Highest cost per unit first."), [SRC_IRS_REVPROC]),
        "lofo": (_lt("Lowest cost per unit first."), [SRC_IRS_REVPROC]),
    },
    "lot_pooling": {
        "place": (
            _lt("A disposal takes only lots of the place the coins leave."),
            [SRC_IRS_REVPROC],
        ),
        "company": (
            _lt("A disposal takes lots of every place of the company."),
            [SRC_NONE],
        ),
    },
    "measurement": {
        "cost": (_lt("Cost, with no period-end adjustment."), [SRC_NONE]),
        "cost_impairment": (
            _lt("Cost, written down when the fair value is lower."),
            [SRC_IFRIC, SRC_IAS38_COST, SRC_ASU],
        ),
        "revaluation": (
            _lt("Fair value, with increases in a surplus in equity."),
            [SRC_IFRIC, SRC_IAS38_REVAL],
        ),
        "fair_value_pl": (
            _lt("Fair value, with every change in profit or loss."),
            [SRC_ASU],
        ),
        "inventory_nrv": (
            _lt("Inventory at the lower of cost and net realisable value."),
            [SRC_IFRIC, SRC_IAS2],
        ),
        "broker_fv_less_costs": (
            _lt("Broker-trader inventory at fair value less costs to sell."),
            [SRC_IFRIC, SRC_IAS2_BROKER],
        ),
    },
    "impairment_reversal": {
        "yes": (
            _lt("A later rise reverses the write-down, up to cost."),
            [SRC_IAS38_COST],
        ),
        "no": (_lt("Write-downs are never reversed."), [SRC_ASU]),
    },
    "surplus_transfer": {
        "yes": (
            _lt("On a sale, the lot's surplus moves to retained earnings."),
            [SRC_IAS38_REVAL],
        ),
        "no": (_lt("The surplus stays in equity."), [SRC_IAS38_REVAL]),
    },
    "tax_gain_timing": {
        "each_disposal": (
            _lt("Every sale, swap, payment or fee is a taxable disposal."),
            [SRC_IRS_FAQ, SRC_IRS_NOTICE],
        ),
        "on_money": (
            _lt("Only turning coins into money gives a taxable gain."),
            [SRC_DGII],
        ),
    },
    "tax_gain_class": {
        "capital": (_lt("Shown as a capital gain."), [SRC_LAW_30_26]),
        "ordinary": (_lt("Shown as ordinary income."), [SRC_DGII]),
        "undecided": (_lt("Not decided yet; ask your accountant."), [SRC_NONE]),
    },
    "closing_price_source": {
        "connector_ticker": (
            _lt("The exchange's price at the cut-off time, through a connector."),
            [SRC_OWN],
        ),
        "manual": (_lt("A price typed by a person."), [SRC_OWN]),
    },
}

# choices that are values rather than options
VALUE_SOURCES = {
    "selling_costs_pct": [SRC_IAS2, SRC_IAS2_BROKER],
    "long_term_days": [SRC_IRS_FAQ],
    "cutoff_time": [SRC_OWN],
}
