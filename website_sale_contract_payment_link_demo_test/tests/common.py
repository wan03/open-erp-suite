# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Shared set-up of specs/payment_btcpay_coins.md, acceptance tests 99, 100 and
105 (M8), with the payment providers of `website_sale_contract_demo_test`:
Community's demo provider ("Demo", which can save payment methods) and wire
transfer (`payment_custom`, which cannot, like a crypto provider). No test
reaches the network.

All names, RNCs and emails are fictional.
"""

from odoo.addons.website_sale_contract_demo_test.tests.common import (
    ShopContractDemoCommon,
)
from odoo.addons.website_sale_contract_payment_link.tests.common import (
    ShopContractLinkCommon,
)

# website_sale_contract R42: the sentence of the payment step when the payment
# method will be saved.
TOKEN_NOTICE = "will be saved and used to pay the later invoices of your contract"
TOKENIZE_CHECKBOX = 'name="o_payment_tokenize_checkbox"'
NO_PROVIDER = "No payment method available"
NO_TOKEN_MESSAGE = "No payment method was saved"


class ShopContractLinkDemoCommon(ShopContractLinkCommon, ShopContractDemoCommon):
    pass
