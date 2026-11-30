# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.exceptions import ValidationError

from .common import VoipCallLogCommon


class TestNumbers(VoipCallLogCommon):
    def test_at01_normalisation_and_display(self):
        """AT-1 (R1, R2): numbers are normalised to E.164 with the company's
        country; those that cannot be keep no normalised form and are shown as
        received."""
        Call = self.env["voip.call"].with_user(self.sam)
        for number in (
            "809-555-0100",
            "(809) 555-0100",
            "8095550100",
            "18095550100",
            "+1 809 555 0100",
        ):
            with self.subTest(number=number):
                self.assertEqual(Call._call_normalise(number), "+18095550100")
                self.assertEqual(Call._call_display_number(number), "+1 809-555-0100")
        self.assertEqual(Call._call_normalise("+34 600 00 01 02"), "+34600000102")
        for number in ("809-555-01", "100", "018095550100"):
            with self.subTest(number=number):
                self.assertFalse(Call._call_normalise(number))
                self.assertEqual(Call._call_display_number(number), number)

    def test_at01_call_stores_e164(self):
        """AT-1 (R1): a call keeps its normalised number, or none."""
        call, data = self._call(
            self.sam, {"phone_number": "(809) 555-0100", "type_call": "outgoing"}
        )
        self.assertEqual(call.phone_e164, "+18095550100")
        self.assertEqual(data["phoneDisplay"], "+1 809-555-0100")
        call, data = self._call(
            self.sam, {"phone_number": "100", "type_call": "outgoing"}
        )
        self.assertFalse(call.phone_e164)
        self.assertEqual(data["phoneDisplay"], "100")

    def test_at02_dial_string(self):
        """AT-2 (R3): the dial string follows the PBX's dial format and
        outbound prefix; numbers with no normalised form are dialled as
        typed."""
        Call = self.env["voip.call"].with_user(self.sam)

        def dial(number):
            return Call.get_dial_string(number, self.p1.id)

        self.assertEqual(dial("+1 809-555-0100"), "18095550100")
        self.assertEqual(dial("+34 600 00 01 02"), "34600000102")
        self.p1.dial_format = "e164"
        self.assertEqual(dial("+1 809-555-0100"), "+18095550100")
        self.assertEqual(dial("+34 600 00 01 02"), "+34600000102")
        self.p1.dial_format = "local"
        self.assertEqual(dial("+1 809-555-0100"), "18095550100")
        self.assertEqual(dial("+34 600 00 01 02"), "01134600000102")
        self.p1.write({"dial_format": "e164_digits", "outbound_prefix": "9"})
        self.assertEqual(dial("+1 809-555-0100"), "918095550100")
        for dial_format in ("e164_digits", "e164", "local"):
            for prefix in (False, "9"):
                with self.subTest(dial_format=dial_format, prefix=prefix):
                    self.p1.write(
                        {"dial_format": dial_format, "outbound_prefix": prefix}
                    )
                    self.assertEqual(dial("100"), "100")
                    self.assertEqual(dial("*72"), "*72")
        self.p1.write({"dial_format": "e164_digits", "outbound_prefix": False})
        self.assertEqual(dial("(809) 555.01-02"), "18095550102")
        self.assertEqual(dial("1 (00)"), "100")

    def test_at02_outgoing_call_keeps_dial_string(self):
        """AT-2 (R3): create_call returns and stores the dial string of an
        outgoing call, computed with the user's PBX."""
        call, data = self._call(
            self.sam,
            {
                "phone_number": "+1 809-555-0101",
                "type_call": "outgoing",
                "pbx_id": self.p1.id,
            },
        )
        self.assertEqual(call.dial_string, "18095550101")
        self.assertEqual(data["dialString"], "18095550101")
        incoming, data = self._call(
            self.sam, {"phone_number": "18095550101", "type_call": "incoming"}
        )
        self.assertFalse(incoming.dial_string)

    def test_pbx_outbound_prefix_digits_only(self):
        """R3: the outbound prefix is digits only."""
        with self.assertRaises(ValidationError):
            self.p1.outbound_prefix = "9-"
        self.p1.outbound_prefix = "90"

    def test_at19_contact_search(self):
        """AT-19 (R4): the widget's contact search also finds numbers written
        differently; other text still matches names."""
        Partner = self.env["res.partner"].with_user(self.sam)

        def found(text):
            res = Partner.voip_get_contacts(text, 0, 100)["res.partner"]
            return {item["id"] for item in res}

        self.assertIn(self.ana.id, found("8095550100"))
        self.assertIn(self.ana.id, found("Ana"))
        self.assertNotIn(self.acme.id, found("8095550100"))
        self.assertFalse(found("zzz"))
        # Short or non-numeric texts do not reach the phone search (which
        # refuses fewer than 3 characters).
        self.assertIsInstance(found("An"), set)

    def test_at20_digits_to_match(self):
        """AT-20 (R39): "digits to match" accepts 0 and 6 to 15 only."""
        for value in (3, 16, 1, 5, -1):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                self.c1.call_match_digits = value
        for value in (0, 6, 8, 15):
            self.c1.call_match_digits = value
            self.assertEqual(self.c1.call_match_digits, value)
        self.assertEqual(
            self.env["res.company"].create({"name": "Otra"}).call_match_digits, 8
        )

    def test_at20_settings_field(self):
        """R39: the setting is reachable from the settings form."""
        settings = (
            self.env["res.config.settings"]
            .with_company(self.c1)
            .create({"call_match_digits": 10})
        )
        settings.execute()
        self.assertEqual(self.c1.call_match_digits, 10)
