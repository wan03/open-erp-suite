# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from decimal import Decimal

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .. import utils
from .common import APPENDIX_B_PEM, H1, H2, H3, H4, SECRET, W1, W2, W3, BinanceCommon


@tagged("post_install", "-at_install")
class TestSigning(BinanceCommon):
    def test_01_hmac_vectors(self):
        """Test 1 (R32): each vector H1-H4 signs to the given upper-case hex, and
        changing one byte of the body changes the signature."""
        for timestamp, nonce, body, signature in (H1, H2, H3, H4):
            self.assertEqual(
                utils.sign_request(SECRET, timestamp, nonce, body.encode()), signature
            )
            changed = bytearray(body.encode())
            changed[-1] ^= 1
            self.assertNotEqual(
                utils.sign_request(SECRET, timestamp, nonce, bytes(changed)), signature
            )

    def test_01_hmac_escaped_unicode_differs(self):
        """Test 1 (R32): escaping the í of H1 as \\u00ed gives another signature,
        so the body must keep UTF-8 characters as they are."""
        timestamp, nonce, body, signature = H1
        escaped = body.replace("í", "\\u00ed").encode()
        self.assertNotEqual(
            utils.sign_request(SECRET, timestamp, nonce, escaped), signature
        )

    def test_01_body_serialisation_matches_h1(self):
        """R32: compact JSON, UTF-8 kept, amounts with exactly their decimals."""
        body = utils.dumps(
            {
                "env": {"terminalType": "WEB"},
                "merchantTradeNo": "OES1S00042Z17",
                "fiatAmount": Decimal("1180.00"),
                "fiatCurrency": "DOP",
                "description": "Panadería Ficticia del Caribe: S00042",
            }
        )
        self.assertEqual(
            body,
            '{"env":{"terminalType":"WEB"},"merchantTradeNo":"OES1S00042Z17",'
            '"fiatAmount":1180.00,"fiatCurrency":"DOP",'
            '"description":"Panadería Ficticia del Caribe: S00042"}',
        )
        self.assertEqual(
            utils.dumps({"refundAmount": Decimal("4.79674796")}),
            '{"refundAmount":4.79674796}',
        )
        self.assertEqual(utils.dumps({}), "{}")

    def test_01_nonce(self):
        """R32: the nonce is 32 ASCII letters, different each time."""
        nonce = utils.make_nonce()
        self.assertRegex(nonce, r"^[a-zA-Z]{32}$")
        self.assertNotEqual(nonce, utils.make_nonce())

    def test_02_rsa_vectors(self):
        """Test 2 (R52): W1-W3 verify with the Appendix B key; W1's signature
        does not verify once 19.18699187 becomes 19.18699188."""
        for timestamp, nonce, body, signature in (W1, W2, W3):
            self.assertTrue(
                utils.verify_webhook_signature(
                    APPENDIX_B_PEM, timestamp, nonce, body.encode(), signature
                )
            )
        timestamp, nonce, body, signature = W1
        changed = body.replace("19.18699187", "19.18699188", 1)
        self.assertFalse(
            utils.verify_webhook_signature(
                APPENDIX_B_PEM, timestamp, nonce, changed.encode(), signature
            )
        )

    def test_02_rsa_malformed_inputs(self):
        """R52: a missing or malformed signature, key, nonce or timestamp never
        verifies, and never raises."""
        timestamp, nonce, body, signature = W1
        for args in (
            (APPENDIX_B_PEM, timestamp, nonce, body.encode(), ""),
            (APPENDIX_B_PEM, timestamp, nonce, body.encode(), "not base64!!"),
            (APPENDIX_B_PEM, timestamp, nonce, body.encode(), "QUJD"),
            ("not a key", timestamp, nonce, body.encode(), signature),
            (APPENDIX_B_PEM, "", nonce, body.encode(), signature),
            (APPENDIX_B_PEM, timestamp, "", body.encode(), signature),
            (APPENDIX_B_PEM, "1798700300001", nonce, body.encode(), signature),
        ):
            self.assertFalse(utils.verify_webhook_signature(*args))

    def test_04_trade_numbers(self):
        """Test 4 (R30): trade numbers from prefix, cleaned reference and id."""
        cases = [
            ("S00042", 17, "OES1S00042Z17"),
            ("INV/2026/00017-1", 123456, "OES1INV2026000171Z123456"),
            ("Order 00012-003-0004", 9, "OES1Order000120030004Z9"),
            (
                "Pedido de evento muy largo número 0001-2",
                4242,
                "OES1PedidodeeventomuylargonZ4242",
            ),
        ]
        for reference, record_id, expected in cases:
            self.assertEqual(utils.trade_number("OES1", reference, record_id), expected)
        self.assertEqual(len(cases[-1][2]), 32)

    def test_04_prefix_refused(self):
        """Test 4 (R3, M1): prefix OES-1 is refused."""
        for prefix in ("OES-1", "", "ABCDEFG", "ÑAB"):
            with (
                self.assertRaisesRegex(
                    ValidationError,
                    "The order prefix must have 1 to 6 letters or digits.",
                ),
                self.env.cr.savepoint(),
            ):
                self.binance.binance_trade_prefix = prefix
        self.binance.binance_trade_prefix = "ab12"

    def test_04_trade_number_stored_and_unique(self):
        """R30: the trade number is stored on the transaction when it is
        created, from the provider prefix, the reference and the id."""
        tx = self.make_tx("S00042")
        self.assertEqual(tx.binance_trade_no, f"OES1S00042Z{tx.id}")
        other = self.make_tx("S00042-1")
        self.assertEqual(other.binance_trade_no, f"OES1S000421Z{other.id}")

    def test_31_clean_text(self):
        """R31: cleaning removes backslash, double quote, control characters and
        characters outside the BMP, then truncates."""
        self.assertEqual(
            utils.clean_text('Pan "de" agua\\ \x07\n🍞 ñ', 256), "Pan de agua  ñ"
        )
        self.assertEqual(utils.clean_text("x" * 300, 256), "x" * 256)
