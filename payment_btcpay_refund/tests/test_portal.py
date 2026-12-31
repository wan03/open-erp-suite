# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""The customer's address page (spec R81-R83; acceptance test 55)."""

from freezegun import freeze_time

from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment_btcpay_coins.tests.common import NOW

from .common import LOGGERS, MONERO_ADDRESS, TRON_ADDRESS, BTCPayRefundCommon, plain

OTHER_MONERO = (
    "4LL9oSLmtpccfufTMvppY6JwXNouMBzSkbLYfpAV5Usx3skxNgYeYTRj5UzqtReoS44qo9mtmXCqY"
    "45DJ852K5Jv2bYXZKKQePHES9khPK"
)


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestPortal(BTCPayRefundCommon):
    def setUp(self):
        super().setUp()
        self.tx2 = self.t2()
        self.refund(self.tx2)
        self.task = self.tasks(self.tx2)
        self.url = f"/my/crypto-refund/{self.task.id}"

    def page(self, token=None):
        self.logout()
        self._csrf = None
        query = f"?access_token={token}" if token is not None else ""
        return self.url_open(self.url + query)

    def open_form(self):
        """The visitor opens the page and gets the form's CSRF token."""
        text = self.page(self.task.access_token).text
        marker = 'name="csrf_token" value="'
        start = text.index(marker) + len(marker)
        self._csrf = text[start : text.index('"', start)]

    def submit(self, address, confirm_address=None, confirmed=True, token=None):
        if not getattr(self, "_csrf", None):
            self.open_form()
        data = {
            "access_token": token or self.task.access_token,
            "address": address,
            "address_confirm": address if confirm_address is None else confirm_address,
            "csrf_token": self._csrf,
        }
        if confirmed:
            data["confirmed"] = "on"
        response = self.url_open(self.url, data=data, method="POST")
        self.env.invalidate_all()
        return response

    @mute_logger(*LOGGERS)
    def test_55_token(self):
        """Test 55 (R82): without the task's token the page answers 404 and
        shows nothing."""
        for token in (None, "", "mal", self.task.access_token[:-1] + "x"):
            response = self.page(token)
            self.assertEqual(response.status_code, 404, token)
            self.assertNotIn("Monero", response.text)
            self.assertNotIn("1,180.00", response.text)
        # Another task's token does not open this one.
        other = self.new_task(self.coin_tron)
        other._portal_ensure_token()
        self.assertEqual(self.page(other.access_token).status_code, 404)
        # A wrong token cannot post an address either.
        response = self.submit(MONERO_ADDRESS, token="mal")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.task.state, "waiting_address")
        self.assertFalse(self.task.address)

    @mute_logger(*LOGGERS)
    def test_55_address_page(self):
        """Test 55 (R81, R82): the page shows the coin, network, amounts and the
        warning; refuses different, invalid or unconfirmed addresses; takes a
        valid one once and then shows it masked, without a form."""
        response = self.page(self.task.access_token)
        self.assertEqual(response.status_code, 200)
        text = plain(response.text)
        self.assertIn("Monero", text)
        self.assertIn("RD$ 1,180.00", text)
        self.assertIn("aprox.", text)
        self.assertIn("0.100000000000 XMR", text)
        self.assertIn(
            "Indique solo una dirección de Monero en la red Monero. Si la dirección es "
            "de otra red, el dinero se pierde y no podremos recuperarlo.",
            text,
        )
        self.assertIn("Confirmo que esta dirección es mía y es de la red Monero.", text)
        response = self.submit(MONERO_ADDRESS, OTHER_MONERO)
        self.assertIn("Las direcciones no coinciden.", plain(response.text))
        self.assertEqual(self.task.state, "waiting_address")
        response = self.submit(TRON_ADDRESS)
        self.assertIn("La dirección no es válida para Monero.", plain(response.text))
        response = self.submit(MONERO_ADDRESS, confirmed=False)
        self.assertIn("Confirme que la dirección es suya", plain(response.text))
        self.assertEqual(self.task.state, "waiting_address")
        response = self.submit(MONERO_ADDRESS)
        self.assertEqual(response.status_code, 200)
        self.assertIn(
            "Gracias. Le avisaremos cuando enviemos su reembolso.", plain(response.text)
        )
        self.assertEqual(self.task.state, "ready")
        self.assertEqual(self.task.address, MONERO_ADDRESS)
        self.assertEqual(self.task.address_user_id, self.env.ref("base.public_user"))
        text = plain(self.page(self.task.access_token).text)
        self.assertIn("4AdUnd…684Rge", text)
        self.assertNotIn(MONERO_ADDRESS, text)
        self.assertNotIn('name="address"', text)
        self.assertIn("Lista para enviar", text)

    @mute_logger(*LOGGERS)
    def test_55_customer_cannot_change(self):
        """R82, R83: once the task is ready, a second submission (a repeated
        click, or a second tab) changes nothing."""
        self.submit(MONERO_ADDRESS)
        self.assertEqual(self.task.state, "ready")
        response = self.submit(OTHER_MONERO)
        self.assertNotIn("Gracias.", plain(response.text))
        self.assertEqual(self.task.address, MONERO_ADDRESS)

    @mute_logger(*LOGGERS)
    def test_83_staff_change_address(self):
        """Test 55 (R83): staff change the address of a ready task; the task
        records who and when, and the chatter keeps the old address."""
        self.submit(MONERO_ADDRESS)
        self.env.flush_all()
        self.env.cr.precommit.run()
        # The test commons disable tracking; the web client does not.
        self.task.with_user(self.acc).with_context(
            tracking_disable=False, mail_notrack=False
        ).address = OTHER_MONERO
        self.env.flush_all()
        self.env.cr.precommit.run()  # tracking is written at commit
        self.env.invalidate_all()
        self.assertEqual(self.task.address, OTHER_MONERO)
        self.assertEqual(self.task.address_user_id, self.acc)
        self.assertEqual(str(self.task.address_date), NOW)
        tracking = self.env["mail.tracking.value"].search(
            [
                ("mail_message_id", "in", self.task.message_ids.ids),
                ("field_id.name", "=", "address"),
            ]
        )
        self.assertIn(MONERO_ADDRESS, tracking.mapped("old_value_char"))
        self.assertIn(OTHER_MONERO, tracking.mapped("new_value_char"))
