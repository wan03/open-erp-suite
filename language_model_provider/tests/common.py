# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Test helpers of spec crm_lead_suggestion: the fake model (R4) and the common
data of the acceptance tests (companies, rate, users, partners, providers)."""

from contextlib import contextmanager
from datetime import datetime

from odoo import Command
from odoo.tests import TransactionCase, new_test_user

from ..tools import fake as fake_tools
from ..tools.fake import FakeLanguageModel
from ..tools.request import LanguageModelError, LanguageModelRequest


@contextmanager
def fake_language_model():
    """R4: providers of kind ``fake`` answer from this block's queue.

    Yields an object with ``answer(...)``, ``fail(...)`` and ``requests``. A call
    with an empty queue, or a queue not empty when the block ends, fails the test.
    """
    fake = FakeLanguageModel()
    fake_tools.push(fake)
    try:
        yield fake
    except BaseException:
        fake_tools.pop(fake)
        raise
    fake_tools.pop(fake)
    if fake.unexpected:
        raise AssertionError(
            f"The fake language model was called with an empty queue: {fake.unexpected}"
        )
    if fake.queue:
        raise AssertionError(
            f"The fake language model still has {len(fake.queue)} queued "
            f"item(s) at the end of the block."
        )


def catch_language_model_error(test, call, *args, **kwargs):
    """The :class:`LanguageModelError` that ``call`` raises.

    Unlike ``assertRaises``, which rolls back to a savepoint, this keeps what the
    call wrote before raising (the log row, the failure counter), as a feature
    that catches the error does (R12).
    """
    try:
        call(*args, **kwargs)
    except LanguageModelError as error:
        return error
    test.fail("LanguageModelError not raised")


def make_request(**values):
    """A request with harmless made-up texts, for tests."""
    defaults = {
        "purpose": "test_purpose",
        "res_model": None,
        "res_id": None,
        "system_text": "Sistema",
        "user_text": "Texto",
    }
    defaults.update(values)
    return LanguageModelRequest(**defaults)


class LanguageModelCommon(TransactionCase):
    """Common data of the acceptance tests, step 1 (companies, rate, users,
    partners and the provider PF)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.env["res.lang"]._activate_lang("es_ES")
        # Load the Spanish terms before any label is read: field labels are kept
        # in a cache that loading terms later does not clear.
        cls.env["ir.module.module"]._load_module_terms(
            ["language_model_provider"], ["es_ES"], overwrite=True
        )
        cls.dop = cls.env.ref("base.DOP")
        cls.usd = cls.env.ref("base.USD")
        (cls.dop | cls.usd).write({"active": True})
        cls.c1 = cls.env["res.company"].create(
            {
                "name": "Comercial Ejemplo SRL",
                "currency_id": cls.dop.id,
                "country_id": cls.env.ref("base.do").id,
            }
        )
        cls.c2 = cls.env["res.company"].create(
            {"name": "Segunda Ejemplo SRL", "currency_id": cls.dop.id}
        )
        cls.env["res.currency.rate"].create(
            {
                "name": "2026-12-01",
                "currency_id": cls.usd.id,
                "company_id": cls.c1.id,
                "rate": 1 / 60.0,
            }
        )
        cls.admin = cls.env.ref("base.user_admin")
        cls.admin.write(
            {"company_ids": [Command.link(cls.c1.id), Command.link(cls.c2.id)]}
        )
        cls.u1 = cls._make_user("Ana Prueba", "ana.prueba", "es_ES")
        cls.u2 = cls._make_user("Bruno Ejemplo", "bruno.ejemplo", "en_US")
        cls.u3 = cls._make_user("Delia Muestra", "delia.muestra", "es_ES")
        cls.p0 = cls.env["res.partner"].create(
            {
                "name": "Constructora Ficticia SRL",
                "is_company": True,
                "vat": "1-99-99999-9",
            }
        )
        cls.p1 = cls.env["res.partner"].create(
            {
                "name": "Carla Ficticia",
                "parent_id": cls.p0.id,
                "email": "carla@ejemplo.test",
                "phone": "+1 809 555 0101",
                "lang": "es_ES",
            }
        )
        cls.pf = cls.env["language.model.provider"].create(
            {
                "name": "Prueba",
                "kind": "fake",
                "model_name": "modelo-prueba",
                "location": "on_premises",
                "max_output_tokens": 1000,
                "temperature": 0.2,
                "currency_id": cls.usd.id,
                "price_input": 2.0,
                "price_output": 8.0,
            }
        )
        cls.as_admin(cls.c1).write(
            {
                "language_model_personal_data_basis": "relationship",
                "language_model_enabled": True,
                "language_model_monthly_requests": 500,
                "language_model_user_monthly_requests": 100,
                "language_model_monthly_cost": 0.0,
            }
        )

    @classmethod
    def _make_user(cls, name, login, lang, groups="base.group_user"):
        return new_test_user(
            cls.env,
            login=login,
            name=name,
            groups=groups,
            lang=lang,
            company_id=cls.c1.id,
            company_ids=[Command.set(cls.c1.ids)],
        )

    @classmethod
    def as_admin(cls, records):
        """``records`` seen by ADMIN with both companies allowed."""
        return records.with_user(cls.admin).with_context(
            allowed_company_ids=[cls.c1.id, cls.c2.id]
        )

    def make_log(self, when, user=None, company=None, **values):
        """A log row written as the module does it (sudo), dated ``when``."""
        vals = {
            "date": when
            if isinstance(when, datetime)
            else datetime.fromisoformat(when),
            "user_id": (user or self.u1).id,
            "company_id": (company or self.c1).id,
            "purpose": "test_purpose",
            "provider_id": self.pf.id,
            "status": "ok",
            "sent": True,
        }
        vals.update(values)
        return self.env["language.model.request"].sudo().create(vals)
