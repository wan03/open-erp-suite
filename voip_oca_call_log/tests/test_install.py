# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from lxml import etree

from odoo.tests import Form, tagged

from .common import VoipCallLogCommon


@tagged("post_install", "-at_install")
class TestInstall(VoipCallLogCommon):
    def _arch(self, model, view_xmlid, view_type="form", user=None):
        Model = self.env[model].with_user(user) if user else self.env[model]
        view = self.env.ref(view_xmlid)
        arch = Model.get_views([(view.id, view_type)])["views"][view_type]["arch"]
        return etree.fromstring(arch)

    def test_at40_password_widget(self):
        """AT-40 (R32): the SIP password is a password input in the user form
        and in the preferences form."""
        for xmlid, user in (
            ("base.view_users_form", None),
            ("base.view_users_form_simple_modif", self.sam),
        ):
            with self.subTest(view=xmlid):
                arch = self._arch("res.users", xmlid, user=user)
                fields = arch.xpath("//field[@name='voip_password']")
                self.assertTrue(fields)
                self.assertTrue(all(f.get("password") == "True" for f in fields))

    def test_at40_views(self):
        """AT-40 (R40): list, form, pivot and graph of calls; filters and
        groupings; the technical menu opens our list."""
        action = self.env.ref("voip_oca.voip_call_act_window_list")
        self.assertEqual(action.view_mode, "list,form,pivot,graph")
        lst = self._arch("voip.call", "voip_oca_call_log.voip_call_view_list", "list")
        names = [f.get("name") for f in lst.xpath("//field")]
        for name in (
            "create_date",
            "user_id",
            "type_call",
            "phone_display",
            "partner_id",
            "record_name",
            "duration",
            "outcome",
        ):
            self.assertIn(name, names)
        search = self._arch(
            "voip.call", "voip_oca_call_log.voip_call_view_search", "search"
        )
        filters = {f.get("name") for f in search.xpath("//filter")}
        for name in (
            "my_calls",
            "incoming",
            "outgoing",
            "missed",
            "today",
            "last_7_days",
            "group_user",
            "group_outcome",
            "group_direction",
            "group_model",
        ):
            self.assertIn(name, filters)
        for view_type in ("pivot", "graph"):
            arch = self._arch(
                "voip.call", f"voip_oca_call_log.voip_call_view_{view_type}", view_type
            )
            self.assertIn("duration", [f.get("name") for f in arch.xpath("//field")])
        menu = self.env.ref("voip_oca.voip_call_menu_action")
        self.assertEqual(menu.action, action)

    def test_at40_pbx_form(self):
        """R40: the PBX form shows dial format, outbound prefix and
        company."""
        with Form(self.env["voip.pbx"]) as form:
            form.name = "Otra"
            form.dial_format = "local"
            form.outbound_prefix = "9"
            form.company_id = self.c1
        self.assertEqual(form.record.dial_format, "local")

    def test_at40_form_readonly_facts(self):
        """R16, R40: in the call form the facts are read-only and outcome and
        note are editable."""
        call = self._call(self.sam, {"phone_number": "100"})[0]
        with Form(call.with_user(self.sam)) as form:
            form.outcome = "voicemail"
            form.note = "Hola"
            for name in ("phone_number", "user_id", "start_date", "duration"):
                self.assertTrue(form._get_modifier(name, "readonly"), name)
        self.assertEqual(call.outcome, "voicemail")
        self.assertEqual(call.with_user(self.sam).action_open_record(), False)
