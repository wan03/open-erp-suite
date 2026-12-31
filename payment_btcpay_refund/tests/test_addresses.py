# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Address rules (spec R81; acceptance test 56), with the examples the spec
cites, and Keccak-256 (spec section 1)."""

from freezegun import freeze_time

from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment_btcpay_coins.tests.common import NOW

from ..models.libs import addresses
from ..models.libs.keccak import keccak256
from .common import (
    EVM_ADDRESS,
    LOGGERS,
    MONERO_ADDRESS,
    MONERO_INTEGRATED,
    TRON_ADDRESS,
    BTCPayRefundCommon,
)


def monero_encode(raw):
    """Monero's block-wise Base58, to build addresses of other networks."""
    alphabet = addresses.MONERO_ALPHABET
    sizes = [0, 2, 3, 5, 6, 7, 9, 10, 11]
    out = ""
    for start in range(0, len(raw), 8):
        block = raw[start : start + 8]
        value = int.from_bytes(block, "big")
        chars = ""
        for _ in range(sizes[len(block)]):
            value, digit = divmod(value, 58)
            chars = alphabet[digit] + chars
        out += chars
    return out


def monero_with_network(address, network):
    raw = bytearray(addresses.monero_base58_decode(address))
    raw[0] = network
    body = bytes(raw[:-4])
    return monero_encode(body + keccak256(body)[:4])


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestAddresses(BTCPayRefundCommon):
    def test_keccak(self):
        """Spec section 1: Keccak-256 with the original padding, not SHA-3."""
        self.assertEqual(
            keccak256(b"").hex(),
            "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470",
        )
        self.assertEqual(
            keccak256(b"abc").hex(),
            "4e03657aea45a94fc7d47ba826c8d667c0d1e6e33a64a036ec44f58fa12d6c45",
        )
        self.assertEqual(len(keccak256(b"x" * 300)), 32)

    def test_56_monero(self):
        """Test 56 (R81): the spec's Monero examples."""
        check = addresses.check_address
        self.assertEqual(check("monero", MONERO_ADDRESS), "ok")
        self.assertEqual(check("monero", MONERO_ADDRESS[:-1] + "f"), "invalid")
        self.assertEqual(check("monero", MONERO_INTEGRATED), "ok")
        self.assertEqual(check("monero", MONERO_ADDRESS[:94]), "invalid")
        self.assertEqual(check("monero", MONERO_ADDRESS + "1"), "invalid")
        self.assertEqual(
            check("monero", MONERO_ADDRESS.replace("4", "0", 1)), "invalid"
        )
        self.assertEqual(monero_with_network(MONERO_ADDRESS, 18), MONERO_ADDRESS)
        subaddress = monero_with_network(MONERO_ADDRESS, 42)
        self.assertTrue(subaddress.startswith("8"))
        self.assertEqual(check("monero", subaddress), "ok")
        for network in (24, 36, 53, 63):
            test_address = monero_with_network(MONERO_ADDRESS, network)
            self.assertEqual(check("monero", test_address), "testnet", network)
            self.assertEqual(check("monero", test_address, test_mode=True), "ok")
        test_integrated = monero_with_network(MONERO_INTEGRATED, 54)
        self.assertEqual(check("monero", test_integrated), "testnet")

    def test_81_monero_stagenet_integrated(self):
        """R81, as answered on issue #288 (question 2): an integrated address
        of Monero's stagenet (first byte 25) is a test network too, refused
        outside test mode with the test-network message, accepted in test
        mode; with the length of a main address it is invalid."""
        check = addresses.check_address
        stagenet_integrated = monero_with_network(MONERO_INTEGRATED, 25)
        self.assertEqual(len(stagenet_integrated), 106)
        self.assertEqual(check("monero", stagenet_integrated), "testnet")
        self.assertEqual(check("monero", stagenet_integrated, test_mode=True), "ok")
        self.assertEqual(
            check("monero", monero_with_network(MONERO_ADDRESS, 25), test_mode=True),
            "invalid",
        )
        # A main-network byte with the length of another kind.
        self.assertEqual(
            check("monero", monero_with_network(MONERO_INTEGRATED, 18)), "invalid"
        )
        self.assertEqual(
            check("monero", monero_with_network(MONERO_ADDRESS, 7)), "invalid"
        )

    def test_56_tron(self):
        """Test 56 (R81): the spec's Tron examples."""
        check = addresses.check_address
        self.assertEqual(check("tron", TRON_ADDRESS), "ok")
        self.assertEqual(check("tron", TRON_ADDRESS[:-1] + "M"), "invalid")
        self.assertEqual(check("tron", "X" + TRON_ADDRESS[1:]), "invalid")
        self.assertEqual(check("tron", TRON_ADDRESS[:-1]), "invalid")
        self.assertEqual(check("tron", TRON_ADDRESS[:-1] + "0"), "invalid")

    def test_56_evm(self):
        """Test 56 (R81): the spec's EIP-55 examples."""
        check = addresses.check_address
        self.assertEqual(check("evm", EVM_ADDRESS), "ok")
        self.assertEqual(check("evm", EVM_ADDRESS.lower()), "ok")
        self.assertEqual(check("evm", "0x" + EVM_ADDRESS[2:].upper()), "ok")
        self.assertEqual(check("evm", "0x5AAeb6" + EVM_ADDRESS[8:]), "invalid")
        self.assertEqual(check("evm", EVM_ADDRESS[:-1]), "invalid")
        self.assertEqual(check("evm", EVM_ADDRESS[2:]), "invalid")

    def test_56_liquid(self):
        """R81: Liquid addresses are only checked for their characters and
        length; the form asks to confirm them."""
        check = addresses.check_address
        self.assertEqual(check("liquid", "a" * 20), "unchecked")
        self.assertEqual(check("liquid", "a" * 120), "unchecked")
        self.assertEqual(check("liquid", "a" * 19), "invalid")
        self.assertEqual(check("liquid", "a" * 121), "invalid")
        self.assertEqual(check("liquid", "a" * 30 + "-"), "invalid")

    def test_86_txids(self):
        """R86: network transaction ids and Monero keys of the right form."""
        self.assertTrue(addresses.check_txid("monero", "1f" * 32))
        self.assertTrue(addresses.check_txid("tron", "AB" * 32))
        self.assertTrue(addresses.check_txid("liquid", "ab" * 32))
        self.assertFalse(addresses.check_txid("monero", "1f" * 31))
        self.assertFalse(addresses.check_txid("monero", "0x" + "1f" * 32))
        self.assertTrue(addresses.check_txid("evm", "0x" + "1f" * 32))
        self.assertFalse(addresses.check_txid("evm", "1f" * 32))
        self.assertTrue(addresses.check_tx_key("2e" * 32))
        self.assertFalse(addresses.check_tx_key("2e" * 33))

    @mute_logger(*LOGGERS)
    def test_81_on_tasks(self):
        """R81: wherever an address is entered on a task, the coin's rule
        applies, with the spec's messages."""
        task = self.new_task(self.coin_xmr)
        with self.assertRaisesRegex(
            ValidationError, "La dirección no es válida para Monero."
        ):
            task.with_user(self.acc).address = MONERO_ADDRESS[:-1] + "f"
        stagenet = monero_with_network(MONERO_ADDRESS, 24)
        # B1 is in test mode: test networks are allowed.
        task.with_user(self.acc).address = stagenet
        self.assertEqual(task.state, "ready")
        # Out of test mode, set as a fixture: payment_btcpay_setup, when
        # installed, guards enabling a provider (its R77), which this module's
        # rule does not depend on (#310).
        self.b1.flush_recordset()
        self.env.cr.execute(
            "UPDATE payment_provider SET state = 'enabled' WHERE id = %s",
            [self.b1.id],
        )
        self.b1.invalidate_recordset(["state"])
        self.assertEqual(self.b1.state, "enabled")
        live = self.new_task(self.coin_xmr)
        with self.assertRaisesRegex(
            ValidationError, "Esta dirección es de una red de prueba."
        ):
            live.with_user(self.acc).address = stagenet
        tron = self.new_task(self.coin_tron)
        with self.assertRaisesRegex(
            ValidationError, r"La dirección no es válida para USDT \(Tron\)."
        ):
            tron.with_user(self.acc).address = TRON_ADDRESS[:-1] + "M"
        tron.with_user(self.acc).address = TRON_ADDRESS
        self.assertFalse(tron.address_unchecked)
        eth = self.new_task(self.coin_eth)
        with self.assertRaises(ValidationError):
            eth.with_user(self.acc).address = "0x5AAeb6" + EVM_ADDRESS[8:]
        eth.with_user(self.acc).address = EVM_ADDRESS
        liquid_coin = self.env.ref(
            "payment_btcpay_coins.payment_method_btcpay_usdt_liquid"
        )
        liquid = self.new_task(liquid_coin)
        liquid.with_user(self.acc).address = "VJL" + "a" * 40
        self.assertTrue(liquid.address_unchecked)
        self.assertEqual(
            self.env["payment.btcpay.refund.task"]
            .with_context(lang="es_DO")
            .get_views([(False, "form")])["views"]["form"]["arch"]
            .count("No podemos comprobar esta dirección; confírmela con el cliente."),
            1,
        )

    def test_82_mask(self):
        """R82: the first 6 and last 6 characters, the middle hidden."""
        self.assertEqual(addresses.mask_address(MONERO_ADDRESS), "4AdUnd…684Rge")
        self.assertEqual(addresses.mask_address(TRON_ADDRESS), "TNPeea…1NYqeL")
