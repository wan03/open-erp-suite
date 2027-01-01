# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixtures of specs/payroll_payment_batch.md, "Fixtures for payroll_payment_batch
(tests 1-20)". Every company, person, account number and amount is fictional."""

from datetime import date, datetime

from freezegun import freeze_time

from odoo import Command
from odoo.tests.common import new_test_user

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

MODULE = "payroll_payment_batch"
LANG = "es_DO"
D = date


class PayrollPaymentCommon(AccountTestInvoicingCommon):
    """The company "Prueba Pagos SRL", its structure, employees, the runs of
    February and March 2026 and the users of the fixtures."""

    freeze_date = "2026-03-30"
    # Browser tests let the clock run from the frozen date: the test browser's
    # shutdown waits on the clock.
    freeze_tick = False

    @classmethod
    @AccountTestInvoicingCommon.setup_country("do")
    @AccountTestInvoicingCommon.setup_chart_template("generic_coa")
    def setUpClass(cls):
        super().setUpClass()
        if cls.freeze_date:
            cls.startClassPatcher(freeze_time(cls.freeze_date, tick=cls.freeze_tick))
        cls._spanish()
        # The web client sends the user's language; every user here reads Spanish.
        cls.env = cls.env(
            context=dict(cls.env.context, tracking_disable=True, lang=LANG)
        )
        cls.env.user.group_ids = [
            Command.link(cls.env.ref("payroll.group_payroll_manager").id),
            Command.link(
                cls.env.ref("account_payment_batch_oca.group_account_payment").id
            ),
        ]
        cls.company = cls.company_data["company"]
        cls.company.write({"name": "Prueba Pagos SRL"})
        cls.company.partner_id.lang = LANG
        cls.currency = cls.company.currency_id
        cls._setup_accounts()
        cls._setup_structure()
        cls._setup_users()
        cls._setup_employees()

    # Language

    @classmethod
    def _spanish(cls):
        cls.env["res.lang"]._activate_lang(LANG)
        cls.env["ir.module.module"]._load_module_terms([MODULE], [LANG], overwrite=True)

    # Accounting

    @classmethod
    def _setup_accounts(cls):
        Account = cls.env["account.account"]
        cls.account_sueldos = Account.create(
            {"name": "Sueldos", "code": "610001", "account_type": "expense"}
        )
        cls.account_nominas = Account.create(
            {
                "name": "Nóminas por Pagar",
                "code": "210601",
                "account_type": "liability_payable",
                "reconcile": True,
            }
        )
        cls.journal_nomina = cls.env["account.journal"].create(
            {"name": "Nómina", "code": "NOMI", "type": "general"}
        )
        cls.bank_uno = cls.env["res.bank"].create({"name": "Banco Uno"})
        cls.bank_dos = cls.env["res.bank"].create({"name": "Banco Dos"})
        cls.bank_tres = cls.env["res.bank"].create({"name": "Banco Tres"})
        cls.bank_cuatro = cls.env["res.bank"].create({"name": "Banco Cuatro"})
        cls.company_account = cls.env["res.partner.bank"].create(
            {
                "acc_number": "1234567890",
                "partner_id": cls.company.partner_id.id,
                "bank_id": cls.bank_uno.id,
            }
        )
        cls.bank_journal = cls.company_data["default_journal_bank"]
        cls.bank_journal.write(
            {"name": "Banco Nómina", "bank_account_id": cls.company_account.id}
        )
        cls.manual_method = (
            cls.env["account.payment.method"]
            .sudo()
            .create(
                {
                    "name": "Transferencia manual de prueba",
                    "code": "test_manual",
                    "payment_type": "outbound",
                    "payment_order_ok": True,
                    "bank_account_required": True,
                }
            )
        )
        cls.account_transit = Account.create(
            {
                "name": "Pagos en tránsito",
                "code": "101999",
                "account_type": "asset_current",
                "reconcile": True,
            }
        )
        cls.method_line = cls.env["account.payment.method.line"].create(
            {
                "name": "Transferencia",
                "payment_account_id": cls.account_transit.id,
                "journal_id": cls.bank_journal.id,
                "payment_method_id": cls.manual_method.id,
                "payment_order_ok": True,
                "selectable": True,
                "group_lines": True,
            }
        )
        cls.supplier = cls.env["res.partner"].create(
            {"name": "Suplidora Ficticia SRL", "is_company": True}
        )
        cls.supplier_account = cls.env["res.partner.bank"].create(
            {
                "acc_number": "5550001111",
                "partner_id": cls.supplier.id,
                "bank_id": cls.bank_uno.id,
                "allow_out_payment": True,
            }
        )
        cls.bill = cls.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": cls.supplier.id,
                "invoice_date": "2026-03-01",
                "invoice_date_due": "2026-03-31",
                "partner_bank_id": cls.supplier_account.id,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Suministros",
                            "quantity": 1.0,
                            "price_unit": 1000.0,
                            "account_id": cls.company_data[
                                "default_account_expense"
                            ].id,
                            "tax_ids": [Command.clear()],
                        }
                    )
                ],
            }
        )
        cls.bill.action_post()

    # Structure

    @classmethod
    def _setup_structure(cls):
        Category = cls.env["hr.salary.rule.category"]
        Rule = cls.env["hr.salary.rule"]
        basic = Category.create({"name": "Básico", "code": "BASICO"})
        allowance = Category.create({"name": "Asignación", "code": "ASIG"})
        deduction = Category.create({"name": "Deducción", "code": "DEDU"})
        net = Category.create({"name": "Neto", "code": "NETO"})
        cls.rule_basic = Rule.create(
            {
                "name": "Salario",
                "code": "BASIC",
                "sequence": 1,
                "category_id": basic.id,
                "condition_select": "none",
                "amount_select": "code",
                "amount_python_compute": "result = contract.wage",
                "account_debit": cls.account_sueldos.id,
            }
        )
        cls.rule_bono = Rule.create(
            {
                "name": "Bono",
                "code": "BONO",
                "sequence": 10,
                "category_id": allowance.id,
                "condition_select": "none",
                "amount_select": "code",
                "amount_python_compute": "result = inputs.BONO and inputs.BONO.amount",
                "account_debit": cls.account_sueldos.id,
                "input_ids": [Command.create({"name": "Bono", "code": "BONO"})],
            }
        )
        cls.rule_desc = Rule.create(
            {
                "name": "Descuento",
                "code": "DESC",
                "sequence": 20,
                "category_id": deduction.id,
                "condition_select": "none",
                "amount_select": "code",
                "amount_python_compute": "result = inputs.DESC and inputs.DESC.amount",
                "account_credit": cls.account_sueldos.id,
                "input_ids": [Command.create({"name": "Descuento", "code": "DESC"})],
            }
        )
        cls.rule_net = Rule.create(
            {
                "name": "Neto",
                "code": "NET",
                "sequence": 100,
                "category_id": net.id,
                "condition_select": "none",
                "amount_select": "code",
                "amount_python_compute": "result = BASIC + BONO - DESC",
                "account_credit": cls.account_nominas.id,
                "is_net_pay": True,
            }
        )
        cls.structure = cls.env["hr.payroll.structure"].create(
            {
                "name": "Estructura de prueba",
                "code": "PRUEBA",
                "rule_ids": [
                    Command.set(
                        (
                            cls.rule_basic
                            | cls.rule_bono
                            | cls.rule_desc
                            | cls.rule_net
                        ).ids
                    )
                ],
            }
        )

    # Users

    @classmethod
    def _user(cls, login, name, groups):
        return new_test_user(
            cls.env,
            login=login,
            name=name,
            groups=groups,
            lang=LANG,
            tz="America/Santo_Domingo",
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
        )

    @classmethod
    def _setup_users(cls):
        cls.officer = cls._user(
            "oficial_nomina",
            "Oficial de nómina",
            "base.group_user,payroll.group_payroll_user",
        )
        cls.manager = cls._user(
            "gerente_nomina",
            "Gerente de nómina",
            "base.group_user,payroll.group_payroll_manager,"
            "account.group_validate_bank_account,base.group_partner_manager",
        )
        # Community lets only "Contact/Creation" users create bank accounts,
        # which HR does for employees (see the PR's questions).
        cls.hr_user = cls._user(
            "recursos_humanos",
            "Recursos Humanos",
            "base.group_user,hr.group_hr_manager,base.group_partner_manager",
        )
        cls.treasurer = cls._user(
            "tesorera",
            "Tesorera",
            "base.group_user,account_payment_batch_oca.group_account_payment",
        )
        cls.accountant = cls._user(
            "contador", "Contador", "base.group_user,account.group_account_user"
        )
        cls.approver = cls._user(
            "aprobadora",
            "Aprobadora",
            "base.group_user,payroll_payment_batch.group_payroll_payment_approver",
        )

    # Employees

    @classmethod
    def _setup_employees(cls):
        Department = cls.env["hr.department"]
        cls.ventas = Department.create({"name": "Ventas", "company_id": cls.company.id})
        cls.administracion = Department.create(
            {"name": "Administración", "company_id": cls.company.id}
        )
        # OCA's officer rule lets the officer read the payslips of the department
        # whose manager they are: Ventas.
        cls.ventas.manager_id = cls.env["hr.employee"].create(
            {
                "name": "Oficial de nómina",
                "company_id": cls.company.id,
                "user_id": cls.officer.id,
            }
        )
        cls.ana = cls._employee("Ana Ficticia Pérez", 60000.0, cls.ventas)
        cls.bruno = cls._employee("Bruno Inventado Gómez", 300000.0, cls.administracion)
        cls.dario = cls._employee(
            "Darío Muestra Peña", 40000.0, cls.ventas, start=D(2026, 3, 1)
        )
        cls.ana_0011 = cls._salary_account(cls.ana, "001234500011", cls.bank_uno)
        cls.bruno_0099 = cls._salary_account(cls.bruno, "0712300099", cls.bank_dos)
        cls.bruno_0022 = cls._salary_account(cls.bruno, "0712300022", cls.bank_dos)
        cls.dario_0033 = cls._salary_account(cls.dario, "2345670033", cls.bank_tres)
        cls.dario_3445 = cls._salary_account(cls.dario, "9600123445", cls.bank_cuatro)
        cls.ana.bank_account_ids = [Command.set(cls.ana_0011.ids)]
        cls.bruno.bank_account_ids = [
            Command.set((cls.bruno_0099 | cls.bruno_0022).ids)
        ]
        cls.bruno.salary_distribution = {
            str(cls.bruno_0099.id): {
                "amount": 50000.0,
                "amount_is_percentage": False,
                "sequence": 1,
            },
            str(cls.bruno_0022.id): {
                "amount": 100.0,
                "amount_is_percentage": True,
                "sequence": 2,
            },
        }
        cls.dario.bank_account_ids = [
            Command.set((cls.dario_0033 | cls.dario_3445).ids)
        ]
        cls.dario.salary_distribution = {
            str(cls.dario_0033.id): {
                "amount": 70.0,
                "amount_is_percentage": True,
                "sequence": 1,
            },
            str(cls.dario_3445.id): {
                "amount": 30.0,
                "amount_is_percentage": True,
                "sequence": 2,
            },
        }

    @classmethod
    def _employee(cls, name, wage, department, start=None):
        start = start or D(2025, 1, 1)
        employee = cls.env["hr.employee"].create(
            {
                "name": name,
                "company_id": cls.company.id,
                "department_id": department.id,
            }
        )
        employee.version_id.write(
            {
                "date_version": start,
                "contract_date_start": start,
                "wage": wage,
                "struct_id": cls.structure.id,
                "schedule_pay": "monthly",
            }
        )
        return employee

    @classmethod
    def _salary_account(cls, employee, number, bank):
        return cls.env["res.partner.bank"].create(
            {
                "acc_number": number,
                "partner_id": employee.work_contact_id.id,
                "bank_id": bank.id,
                "allow_out_payment": True,
            }
        )

    # Payslips and runs

    @classmethod
    def _payslip(cls, employee, start, end, number, run=None, inputs=None):
        """A computed payslip of ``employee`` with its number set by the test."""
        Payslip = cls.env["hr.payslip"]
        values = Payslip.get_payslip_vals(start, end, employee.id)["value"]
        slip = Payslip.create(
            {
                "employee_id": employee.id,
                "company_id": cls.company.id,
                "date_from": start,
                "date_to": end,
                "contract_id": values["contract_id"],
                "struct_id": values["struct_id"] or cls.structure.id,
                "journal_id": cls.journal_nomina.id,
                "payslip_run_id": run.id if run else False,
                "number": number,
                "worked_days_line_ids": [
                    Command.create(line) for line in values["worked_days_line_ids"]
                ],
                "input_line_ids": [
                    Command.create(line) for line in values["input_line_ids"]
                ],
            }
        )
        for code, amount in (inputs or {}).items():
            line = slip.input_line_ids.filtered(lambda x, code=code: x.code == code)
            if line:
                line.amount = amount
            else:
                slip.input_line_ids = [
                    Command.create(
                        {
                            "name": code,
                            "code": code,
                            "amount": amount,
                            "contract_id": values["contract_id"],
                        }
                    )
                ]
        slip.compute_sheet()
        return slip

    @classmethod
    def _run(cls, name, start, end, employees_numbers):
        run = cls.env["hr.payslip.run"].create(
            {
                "name": name,
                "date_start": start,
                "date_end": end,
                "journal_id": cls.journal_nomina.id,
                "company_id": cls.company.id,
            }
        )
        slips = cls.env["hr.payslip"]
        for employee, number in employees_numbers:
            slips |= cls._payslip(employee, start, end, number, run=run)
        for slip in slips:
            # OCA's confirmation reads a setting on one payslip at a time.
            slip.action_payslip_done()
        run.close_payslip_run()
        return run, slips

    @classmethod
    def _setup_february(cls):
        """Pay run "Febrero 2026", paid by the uploaded payroll order PAY-FEB."""
        cls.run_feb, slips = cls._run(
            "Febrero 2026",
            D(2026, 2, 1),
            D(2026, 2, 28),
            [(cls.ana, "SLIP/091"), (cls.bruno, "SLIP/092")],
        )
        cls.slip_091, cls.slip_092 = slips
        order = cls._pay_by_bank(cls.manager, run=cls.run_feb, date=D(2026, 3, 30))[
            "order"
        ]
        order.name = "PAY-FEB"
        cls._process(order)
        cls.order_feb = order

    @classmethod
    def _setup_march(cls):
        cls.run_mar, slips = cls._run(
            "Marzo 2026",
            D(2026, 3, 1),
            D(2026, 3, 31),
            [(cls.ana, "SLIP/101"), (cls.bruno, "SLIP/102"), (cls.dario, "SLIP/103")],
        )
        cls.slip_101, cls.slip_102, cls.slip_103 = slips

    # Paying

    @classmethod
    def _wizard(cls, user, run=None, slips=None, date=None, **values):
        Wizard = cls.env["payroll.pay.bank"].with_user(user)
        if run:
            Wizard = Wizard.with_context(
                active_model="hr.payslip.run", active_id=run.id
            )
        else:
            Wizard = Wizard.with_context(
                active_model="hr.payslip", active_ids=slips.ids
            )
        vals = {"payment_method_line_id": cls.method_line.id}
        if date:
            vals["date"] = date
        vals.update(values)
        return Wizard.create(vals)

    @classmethod
    def _pay_by_bank(cls, user, run=None, slips=None, date=None, **values):
        return cls._wizard(user, run, slips, date, **values)._payroll_pay()

    @classmethod
    def _confirm(cls, order, user=None):
        order.with_user(user or cls.manager).draft2open()

    @classmethod
    def _approve(cls, order, user=None):
        """Approved by Aprobadora, who ticks the review of changed accounts."""
        order.with_user(user or cls.approver)._payroll_approve(reviewed=True)

    @classmethod
    def _generate(cls, order, user=None):
        order.with_user(user or cls.manager).open2generated()

    @classmethod
    def _upload(cls, order, user=None):
        order.with_user(user or cls.treasurer).generated2uploaded()

    @classmethod
    def _process(cls, order):
        """Confirmed by the payroll manager, approved, generated by the payroll
        manager and uploaded by Tesorera (fixtures)."""
        cls._confirm(order)
        cls._approve(order)
        cls._generate(order)
        cls._upload(order)

    def _register(self, slip, amount):
        """A payment registered by hand from the journal items (Community)."""
        item = slip._net_pay_item()
        return (
            self.env["account.payment.register"]
            .with_context(active_model="account.move.line", active_ids=item.ids)
            .create(
                {
                    "amount": amount,
                    "payment_date": D(2026, 3, 30),
                    "journal_id": self.bank_journal.id,
                }
            )
            ._create_payments()
        )

    # Reading

    def lines_table(self, order):
        """(employee, account number, amount) of each line, in line order."""
        return [
            (
                line.payroll_payslip_id.employee_id.name,
                line.partner_bank_id.acc_number,
                line.amount_currency,
            )
            for line in order.sudo().payment_line_ids.sorted("id")
        ]

    def skipped(self, result):
        return {slip.number: code for slip, code, _text in result["skipped"]}

    @staticmethod
    def dt(*args):
        return datetime(*args)
