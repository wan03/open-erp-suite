# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Fixtures of specs/payroll_payment_batch.md, "Fixtures for `payroll_portal`
(tests 29-40)". Every person, company, address and number here is made up.

The fixtures do not depend on which other modules are installed: when
`payroll_account` is there (it is in CI), each company gets its own payroll
journal, and a bank journal, which `account_payment_base_oca` needs for the
payment providers Community copies to a new company."""

import calendar
import re
from datetime import date
from urllib.parse import unquote

from lxml import html

from odoo import Command
from odoo.tests import new_test_user

LANG = "es_DO"
D = date
ANA = "ana.portal@prueba.example"
BRUNO = "bruno.interno@prueba.example"
ELENA = "elena.portal@prueba.example"
MANAGER = "gerente.nomina@prueba.example"
OFFICER = "oficial.nomina@prueba.example"


class PayrollPortalData:
    @classmethod
    def _setup_portal(cls):
        cls.env = cls.env(
            context=dict(
                cls.env.context,
                tracking_disable=True,
                mail_create_nolog=True,
                no_reset_password=True,
            )
        )
        cls._spanish()
        cls.journals = {}
        cls.structures = {}
        cls.company = cls._company("Prueba Pagos SRL")
        portal = "base.group_portal"
        cls.ana_user = cls._user(ANA, "Ana Ficticia Pérez", portal)
        cls.bruno_user = cls._user(BRUNO, "Bruno Inventado Gómez", "base.group_user")
        cls.elena_user = cls._user(ELENA, "Elena Supuesta Ruiz", portal)
        cls.manager = cls._user(
            MANAGER,
            "Gerente de nómina",
            "base.group_user,payroll.group_payroll_manager",
        )
        cls.officer = cls._user(
            OFFICER, "Oficial de nómina", "base.group_user,payroll.group_payroll_user"
        )
        cls.ana = cls._employee("Ana Ficticia Pérez", 60000.0, cls.ana_user)
        cls.bruno = cls._employee("Bruno Inventado Gómez", 300000.0, cls.bruno_user)
        cls.elena = cls._employee(
            "Elena Supuesta Ruiz", 45000.0, cls.elena_user, departure=D(2026, 6, 30)
        )
        cls.gerardo = cls._employee("Gerardo Prueba Soto", 80000.0, cls.manager)
        cls.s091 = cls._payslip(cls.ana, "SLIP/091", 2026, 2)
        cls.s101 = cls._payslip(cls.ana, "SLIP/101", 2026, 3)
        cls.s111 = cls._payslip(cls.ana, "SLIP/111", 2026, 4, state="draft")
        cls.s095 = cls._payslip(cls.ana, "SLIP/095", 2026, 2, state="cancel")
        cls.s102 = cls._payslip(cls.bruno, "SLIP/102", 2026, 3)
        cls.s121 = cls._payslip(cls.elena, "SLIP/121", 2026, 5)
        cls.s131 = cls._payslip(cls.elena, "SLIP/131", 2026, 6)
        cls.s141 = cls._payslip(cls.gerardo, "SLIP/141", 2026, 3)

    @classmethod
    def _spanish(cls):
        cls.env["res.lang"]._activate_lang(LANG)
        cls.env["ir.module.module"]._load_module_terms(
            ["payroll_portal"], [LANG], overwrite=True
        )
        # With `website` installed, portal pages use only the website's
        # languages; without it, every active language.
        website = cls.env.ref("website.default_website", raise_if_not_found=False)
        if website:
            website.language_ids |= cls.env["res.lang"]._lang_get(LANG)

    @classmethod
    def _company(cls, name, code="P"):
        company = cls.env["res.company"].create(
            {"name": name, "currency_id": cls.env.ref("base.DOP").id}
        )
        cls.env.user.company_ids |= company
        if "account.journal" in cls.env:
            Journal = cls.env["account.journal"]
            Journal.create(
                {
                    "name": f"Banco {name}",
                    "code": f"BNK{code}",
                    "type": "bank",
                    "company_id": company.id,
                }
            )
            cls.journals[company.id] = Journal.create(
                {
                    "name": f"Nómina {name}",
                    "code": f"NOM{code}",
                    "type": "general",
                    "company_id": company.id,
                }
            )
        return company

    @classmethod
    def _structure(cls, company):
        """A structure of any country: the salary, and the net pay."""
        if company.id in cls.structures:
            return cls.structures[company.id]
        Category = cls.env["hr.salary.rule.category"]
        basic = Category.create(
            {"name": "Básico", "code": "BASIC", "company_id": company.id}
        )
        net = Category.create({"name": "Neto", "code": "NET", "company_id": company.id})
        Rule = cls.env["hr.salary.rule"]
        rules = Rule.create(
            [
                {
                    "name": "Salario",
                    "code": "BASIC",
                    "sequence": 1,
                    "category_id": basic.id,
                    "condition_select": "none",
                    "amount_select": "code",
                    "amount_python_compute": "result = contract.wage",
                    "company_id": company.id,
                },
                {
                    "name": "Neto a pagar",
                    "code": "NET",
                    "sequence": 200,
                    "category_id": net.id,
                    "condition_select": "none",
                    "amount_select": "code",
                    "amount_python_compute": "result = categories.BASIC",
                    "company_id": company.id,
                },
            ]
        )
        cls.structures[company.id] = cls.env["hr.payroll.structure"].create(
            {
                "name": "Estructura de prueba",
                "code": "PRUEBA",
                "company_id": company.id,
                "rule_ids": [Command.set(rules.ids)],
            }
        )
        return cls.structures[company.id]

    @classmethod
    def _user(cls, login, name, groups, company=None):
        company = company or cls.company
        return new_test_user(
            cls.env,
            login=login,
            name=name,
            email=login,
            groups=groups,
            lang=LANG,
            tz="America/Santo_Domingo",
            company_id=company.id,
            company_ids=[Command.set(company.ids)],
        )

    @classmethod
    def _employee(cls, name, wage, user=None, company=None, departure=None, **extra):
        company = company or cls.company
        values = {
            "name": name,
            "company_id": company.id,
            "user_id": user.id if user else False,
        }
        values.update(extra)
        employee = cls.env["hr.employee"].create(values)
        employee.version_id.write(
            {
                "date_version": D(2025, 1, 1),
                "contract_date_start": D(2025, 1, 1),
                "wage": wage,
                "struct_id": cls._structure(company).id,
            }
        )
        if departure:
            employee.departure_date = departure
        return employee

    @classmethod
    def _payslip(cls, employee, number, year, month, state="done"):
        """The monthly payslip of ``employee``, numbered by the test, in
        ``state`` (draft, verify, done or cancel)."""
        company = employee.company_id
        values = {
            "name": f"Nómina de {employee.name}",
            "number": number,
            "employee_id": employee.id,
            "company_id": company.id,
            "date_from": D(year, month, 1),
            "date_to": D(year, month, calendar.monthrange(year, month)[1]),
            "contract_id": employee.version_id.id,
            "struct_id": employee.version_id.struct_id.id,
        }
        if company.id in cls.journals:
            values["journal_id"] = cls.journals[company.id].id
        slip = cls.env["hr.payslip"].create(values)
        if state != "draft":
            slip.compute_sheet()
        if state == "done":
            slip.action_payslip_done()
        elif state == "cancel":
            slip.action_payslip_cancel()
        return slip


class PortalPageMixin:
    """Reading the portal pages the way a person sees them."""

    def _tree(self, response):
        return html.fromstring(response.content)

    def _table(self, response):
        """The payslip table: its column titles and one dict per row."""
        tree = self._tree(response)
        table = tree.xpath(
            "//div[contains(@class, 'o_payroll_portal_payslips')]//table"
        )
        if not table:
            return [], []
        headers = [
            " ".join(th.text_content().split()) for th in table[0].xpath(".//th")
        ]
        rows = []
        for tr in table[0].xpath(".//tbody/tr"):
            cells = [" ".join(td.text_content().split()) for td in tr.xpath("./td")]
            rows.append(dict(zip(headers, cells, strict=False)))
        return headers, rows

    @staticmethod
    def _path(url):
        """A link without the language prefix the website may add."""
        return re.sub(r"^/es(_DO)?(?=/)", "", url or "")

    def _links(self, response, path, tag="a", attribute="href"):
        tree = self._tree(response)
        return [
            node
            for node in tree.xpath(f"//{tag}[@{attribute}]")
            if self._path(node.get(attribute)) == path
        ]

    def _numbers(self, response):
        return [row.get("Número") for row in self._table(response)[1]]

    @staticmethod
    def _filename(response):
        disposition = response.headers.get("Content-Disposition", "")
        return unquote(disposition.split("''", 1)[-1])
