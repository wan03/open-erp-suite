# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Common data and the fake Meta of spec section 10.1."""

import hashlib
import hmac
import json
import re
from contextlib import contextmanager
from unittest.mock import patch

import requests

from odoo.tests import HttpCase, new_test_user

GRAPH = "https://graph.facebook.com/"
LOCAL = ("http://127.0.0.1", "http://localhost")
MESSAGES_URL = re.compile(r"^https://graph\.facebook\.com/v[\d.]+/(\d+)/messages$")
MEDIA_URL = re.compile(r"^https://graph\.facebook\.com/v[\d.]+/(\d+)/media$")

PHONE_P1 = "18095550101"
BSUID_P1 = "DO.1000000000000000001"
TS_DEFAULT = "1796119200"  # 2026-12-01 10:00:00 UTC


def _response(status, data, url):
    response = requests.Response()
    response.status_code = status
    response.reason = "OK" if status < 400 else "Bad Request"
    response._content = json.dumps(data).encode()
    response.headers["Content-Type"] = "application/json"
    response.url = url
    return response


class FakeMeta:
    """Records every HTTP call of the gateway modules and answers like Meta
    (spec 10.1). Calls to unforeseen URLs are recorded in ``unexpected`` and
    make the test fail in tearDown."""

    def __init__(self, real_get=None, real_post=None):
        self.real_get = real_get
        self.real_post = real_post
        self.calls = []
        self.queue = []
        self.get_answers = {}
        self.unexpected = []
        self.n = 0
        self.media = 0

    # answers
    def queue_error(self, code, title="Error", details="details"):
        self.queue.append(
            (
                400,
                {
                    "error": {
                        "message": f"(#{code}) {title}",
                        "type": "OAuthException",
                        "code": code,
                        "error_data": {
                            "messaging_product": "whatsapp",
                            "details": details,
                        },
                        "fbtrace_id": "TRACE",
                    }
                },
            )
        )

    def queue_exception(self, exception):
        self.queue.append(exception)

    def queue_success(self):
        self.queue.append(None)

    # requests API
    def post(self, url, headers=None, json=None, data=None, **kwargs):
        if url.startswith(LOCAL):
            # the test browser and the test server, not the gateway modules
            return self.real_post(url, headers=headers, json=json, data=data, **kwargs)
        self.calls.append(
            {"method": "POST", "url": url, "headers": headers or {}, "json": json}
        )
        if MESSAGES_URL.match(url):
            answer = self.queue.pop(0) if self.queue else None
            if isinstance(answer, Exception):
                raise answer
            if answer is not None:
                return _response(answer[0], answer[1], url)
            self.n += 1
            recipient = (json or {}).get("to") or (json or {}).get("recipient")
            return _response(
                200,
                {
                    "messaging_product": "whatsapp",
                    "contacts": [
                        {
                            "input": recipient,
                            "wa_id": (recipient or "").lstrip("+"),
                        }
                    ],
                    "messages": [{"id": f"wamid.OUT{self.n}"}],
                },
                url,
            )
        if MEDIA_URL.match(url):
            self.media += 1
            return _response(200, {"id": f"MEDIA{self.media}"}, url)
        self.unexpected.append(url)
        return _response(404, {}, url)

    def get(self, url, headers=None, **kwargs):
        if url.startswith(LOCAL):
            return self.real_get(url, headers=headers, **kwargs)
        self.calls.append({"method": "GET", "url": url, "headers": headers or {}})
        if url in self.get_answers:
            answer = self.get_answers[url]
            if isinstance(answer, Exception):
                raise answer
            return _response(answer[0], answer[1], url)
        self.unexpected.append(url)
        return _response(404, {}, url)

    # inspection
    def message_calls(self):
        return [c for c in self.calls if MESSAGES_URL.match(c["url"])]

    def media_calls(self):
        return [c for c in self.calls if MEDIA_URL.match(c["url"])]

    def bodies(self):
        return [c["json"] for c in self.message_calls()]


class WhatsAppCommon(HttpCase):
    """Spec 10.1: companies, users, gateway G1, contacts P1/P2, templates T1/T2,
    consent K1 and the fake Meta."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        country_do = cls.env.ref("base.do")
        cls.c1 = cls.env.ref("base.main_company")
        cls.c1.write({"name": "Demo Company", "country_id": country_do.id})
        cls.c2 = cls.env["res.company"].create(
            {"name": "Second Company", "country_id": country_do.id}
        )
        cls.agent = new_test_user(
            cls.env,
            login="wa_agent",
            name="Agent",
            groups=cls._agent_groups(),
            company_id=cls.c1.id,
            company_ids=[(6, 0, cls.c1.ids)],
            tz="America/Santo_Domingo",
        )
        cls.plain = new_test_user(
            cls.env,
            login="wa_plain",
            name="Plain",
            groups="base.group_user",
            company_id=cls.c1.id,
            company_ids=[(6, 0, cls.c1.ids)],
            tz="America/Santo_Domingo",
        )
        cls.hook = new_test_user(
            cls.env,
            login="wa_hook",
            name="Hook",
            groups=cls._hook_groups(),
            company_id=cls.c1.id,
            company_ids=[(6, 0, (cls.c1 | cls.c2).ids)],
            tz="America/Santo_Domingo",
        )
        # Spec 10.1 names every gateway of the tests (demo ones are removed)
        cls.env["mail.gateway"].search([("gateway_type", "=", "whatsapp")]).unlink()
        cls.g1 = cls.env["mail.gateway"].create(
            {
                "name": "Ventas",
                "gateway_type": "whatsapp",
                "token": "TEST-TOKEN",
                "webhook_key": "wa-test-key",
                "webhook_secret": "test-app-secret",
                "whatsapp_security_key": "verify-me",
                "whatsapp_from_phone": "100000000000001",
                "whatsapp_account_id": "200000000000001",
                "whatsapp_version": "27.0",
                "company_id": cls.c1.id,
                "member_ids": [(6, 0, cls.agent.ids)],
                "webhook_user_id": cls.hook.id,
                "integrated_webhook_state": "integrated",
            }
        )
        cls.p1 = cls.env["res.partner"].create(
            {
                "name": "Ana Pérez",
                "phone": "+1 809 555 0101",
                "country_id": country_do.id,
                "lang": cls._spanish(),
            }
        )
        cls.p2 = cls.env["res.partner"].create(
            {
                "name": "Luis Gómez",
                "phone": "809-555-0102",
                "country_id": country_do.id,
            }
        )
        cls.t1 = cls._template(
            "Pedido listo",
            "utility",
            "Hola {{1}}, su pedido está listo.",
            "300000000000001",
            template_name="order_ready",
        )
        cls.t2 = cls._template(
            "Oferta",
            "marketing",
            "Hola {{1}}, tenemos ofertas.",
            "300000000000002",
            template_name="december_offer",
        )
        cls.k1 = cls.env["mail.whatsapp.consent"].create(
            {
                "company_id": cls.c1.id,
                "phone_sanitized": "+18095550101",
                "state": "opt_in",
                "source": "web_form",
            }
        )

    @classmethod
    def _agent_groups(cls):
        # The spec's agent is also a salesman (10.1); in this module, which does
        # not depend on sales, contact creation gives the same right to post on
        # contacts (R71).
        return "base.group_user,base.group_partner_manager,mail_gateway.gateway_user"

    @classmethod
    def _hook_groups(cls):
        return "base.group_user,mail_gateway.gateway_user"

    @classmethod
    def _spanish(cls):
        lang = cls.env["res.lang"].with_context(active_test=False)
        spanish = lang.search([("code", "=", "es_ES")], limit=1)
        if not spanish.active:
            spanish.action_unarchive()
        return "es_ES"

    @classmethod
    def _template(
        cls,
        name,
        category,
        body,
        uid,
        model="res.partner",
        fields=None,
        gateway=None,
        template_name=None,
    ):
        fields = fields or {"{{1}}": "name"}
        variables = []
        for placeholder, value in fields.items():
            values = {"name": placeholder, "line_type": "body"}
            if value == "document_link":
                values["value_kind"] = "document_link"
            else:
                values["field_name"] = value
            variables.append((0, 0, values))
        template = cls.env["mail.whatsapp.template"].create(
            {
                "name": name,
                "category": category,
                "language": "es",
                "body": body,
                "model_id": cls.env["ir.model"]._get_id(model),
                "gateway_id": (gateway or cls.g1).id,
                "variable_ids": variables,
            }
        )
        template.write(
            {
                "state": "approved",
                "is_supported": True,
                "template_uid": uid,
                "template_name": template_name or template.template_name,
            }
        )
        return template

    def setUp(self):
        super().setUp()
        self.meta = FakeMeta(real_get=requests.get, real_post=requests.post)
        post_patch = patch("requests.post", side_effect=self.meta.post)
        get_patch = patch("requests.get", side_effect=self.meta.get)
        post_patch.start()
        get_patch.start()
        self.addCleanup(post_patch.stop)
        self.addCleanup(get_patch.stop)

    def tearDown(self):
        self.assertEqual(self.meta.unexpected, [], "Unforeseen URL called")
        super().tearDown()

    # ------------------------------------------------------------------
    # Webhook helpers (spec 10.1)
    # ------------------------------------------------------------------
    @staticmethod
    def sign(body, secret="test-app-secret"):
        digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        return f"sha256={digest}"

    def post_webhook(
        self, payload=None, raw=None, key="wa-test-key", signature=True, secret=None
    ):
        body = raw
        if body is None:
            body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
            body = body.encode()
        headers = {"Content-Type": "application/json"}
        if signature is True:
            headers["X-Hub-Signature-256"] = self.sign(
                body, secret or "test-app-secret"
            )
        elif signature:
            headers["X-Hub-Signature-256"] = signature
        response = self.url_open(
            f"/gateway/whatsapp/{key}/update", data=body, headers=headers
        )
        self.env.invalidate_all()
        return response

    @staticmethod
    def envelope(value, field="messages", phone_number_id="100000000000001"):
        value = dict(value)
        if field == "messages":
            value.setdefault("messaging_product", "whatsapp")
            value.setdefault(
                "metadata",
                {
                    "display_phone_number": "18095550000",
                    "phone_number_id": phone_number_id,
                },
            )
        return {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "id": "200000000000001",
                    "changes": [{"field": field, "value": value}],
                }
            ],
        }

    @staticmethod
    def message(
        from_=PHONE_P1,
        id_="wamid.IN1",
        ts=TS_DEFAULT,
        text="Hola",
        user_id=BSUID_P1,
        **extra,
    ):
        message = {"id": id_, "timestamp": ts}
        if from_:
            message["from"] = from_
        if user_id:
            message["from_user_id"] = user_id
        if text is not None:
            message.update({"type": "text", "text": {"body": text}})
        message.update(extra)
        return message

    @staticmethod
    def contact(from_=PHONE_P1, name="Ana", user_id=BSUID_P1):
        contact = {"profile": {"name": name}}
        if from_:
            contact["wa_id"] = from_
        if user_id:
            contact["user_id"] = user_id
        return contact

    def M(self, from_=PHONE_P1, id_="wamid.IN1", ts=TS_DEFAULT, text="Hola", **kw):
        name = kw.pop("name", "Ana")
        phone_number_id = kw.pop("phone_number_id", "100000000000001")
        user_id = kw.pop("user_id", BSUID_P1)
        return self.envelope(
            {
                "contacts": [self.contact(from_, name=name, user_id=user_id)],
                "messages": [self.message(from_, id_, ts, text, user_id=user_id, **kw)],
            },
            phone_number_id=phone_number_id,
        )

    def S(self, id_, status, errors=None, recipient_id=PHONE_P1):
        info = {
            "id": id_,
            "status": status,
            "timestamp": "1796127000",
            "recipient_user_id": BSUID_P1,
        }
        if recipient_id:
            info["recipient_id"] = recipient_id
        if errors:
            info["errors"] = errors
        return self.envelope({"statuses": [info]})

    # ------------------------------------------------------------------
    # Records
    # ------------------------------------------------------------------
    def conversation(self, token=PHONE_P1, gateway=None):
        return self.env["discuss.channel"].search(
            [
                ("gateway_id", "=", (gateway or self.g1).id),
                ("gateway_channel_token", "=", token),
            ]
        )

    @staticmethod
    def comments(record):
        return record.message_ids.filtered(
            lambda m: m.message_type == "comment"
        ).sorted("id")

    def composer(self, record, user=None, **values):
        user = user or self.agent
        if "gateway_id" not in values and user == self.agent:
            values["gateway_id"] = self.g1.id
        composer = (
            self.env["whatsapp.composer"]
            .with_user(user)
            .with_context(
                default_res_model=record._name,
                default_res_id=record.id,
            )
            .create(values)
        )
        return composer

    def send_template(self, record, template, user=None, **values):
        composer = self.composer(record, user=user, template_id=template.id, **values)
        composer.onchange_template_id()
        composer.action_send_whatsapp()
        self.env.invalidate_all()
        return composer

    def gateway_notifications(self, message):
        return message.notification_ids.filtered(
            lambda n: n.notification_type == "gateway"
        )

    @contextmanager
    def assertNoCall(self):
        before = len(self.meta.calls)
        yield
        self.assertEqual(len(self.meta.calls), before, "Unexpected HTTP call")
