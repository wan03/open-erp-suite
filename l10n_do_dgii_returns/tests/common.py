from odoo import Command

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


class ReturnsCommon(AccountTestInvoicingCommon):
    """Common setup of the spec's acceptance tests: company "Ficticia SRL", tax ID
    199000001, l10n_do chart, e-CF issuing off (e-NCF are written on the moves
    directly). Every name and number is fictional (AGENTS.md rule 24)."""

    @classmethod
    @AccountTestInvoicingCommon.setup_country("do")
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data["company"]
        cls.company.with_context(no_vat_validation=True).write(
            {"name": "Ficticia SRL", "vat": "199000001"}
        )
        cls.do = cls.env.ref("base.do")
        cls.tax_ref = cls.env["account.chart.template"].with_company(cls.company).ref
        cls.cash = cls.company_data["default_journal_cash"]
        cls.bank = cls.company_data["default_journal_bank"]
        cls.misc = cls.company_data["default_journal_misc"]
        Partner = cls.env["res.partner"].with_context(no_vat_validation=True)

        def partner(name, vat, country=None, company=True):
            values = {
                "name": name,
                "country_id": (country or cls.do).id,
                "is_company": company,
            }
            if vat:
                values["vat"] = vat
            return Partner.create(values)

        cls.suplidor_uno = partner("Suplidor Uno SRL", "199000002")
        cls.suplidor_dos = partner("Suplidor Dos SRL", "199000003")
        cls.ana = partner("Ana Consultora", "00100000009", company=False)
        cls.luis = partner("Luis Plomero", "99900000002", company=False)
        cls.agencia = partner("Agencia Aduanal Ficticia SRL", "199000007")
        cls.banco_iberico = partner(
            "Banco Ibérico SA", "ESA00000000", cls.env.ref("base.es")
        )
        cls.cliente_dos = partner("Cliente Dos SRL", "199000004")
        cls.gobierno = partner("Gobierno Ficticio", "199000005")
        cls.zona_franca = partner("Zona Franca Cliente SRL", "199000006")
        cls.consumidor = Partner.create({"name": "Consumidor Final"})
        cls.foreign_buyer = partner(
            "Foreign Buyer Inc.", "US123456789", cls.env.ref("base.us")
        )

        Product = cls.env["product.product"]
        cls.office = cls.env["product.category"].create(
            {"name": "Office", "l10n_do_dgii_expense_type": "09"}
        )

        def product(name, kind, expense=None, **values):
            values.update({"name": name, "type": kind})
            if expense:
                values["l10n_do_dgii_expense_type"] = expense
            return Product.create(values)

        cls.consulting = product("Consulting", "service", "02")
        cls.paper = product("Paper", "consu", categ_id=cls.office.id)
        cls.rice = product("Rice", "consu")
        cls.security = product("Security service", "service", "02")
        cls.advertising = product("Advertising", "service", "05")
        cls.office_rent = product("Office rent", "service", "03")
        cls.used_truck = product("Used truck", "consu")
        cls.technical_direction = product("Technical direction", "service")
        cls.loan_interest = product("Loan interest", "service", "07")

        cls.tax_customer_withheld = cls.make_tax(
            "ITBIS withheld by customer 30 %",
            -5.4,
            "sale",
            "11080301",
            l10n_do_dgii_category="itbis_withholding",
        )
        cls.tax_proportional = cls.make_tax(
            "ITBIS 18 % proportional",
            18.0,
            "purchase",
            "11080104",
            l10n_do_dgii_category="itbis",
            l10n_do_dgii_itbis_treatment="proportional",
            l10n_do_dgii_it1_purchase_column="services",
        )
        cls.tax_isr_fees = cls.make_tax(
            "ISR 10 % fees",
            -10.0,
            "purchase",
            "21030301",
            l10n_do_dgii_category="isr_withholding",
            l10n_do_dgii_isr_type="02",
        )
        cls.tax_treaty = cls.make_tax(
            "ISR 10 % treaty Spain interest",
            -10.0,
            "purchase",
            "21030304",
            l10n_do_dgii_category="isr_withholding",
            l10n_do_dgii_ir17_concept="treaty",
            l10n_do_dgii_treaty_country="es",
            l10n_do_dgii_treaty_income_type="5",
        )

        Account = cls.env["account.account"]

        def account(code, name, kind):
            return Account.create(
                {
                    "code": code,
                    "name": name,
                    "account_type": kind,
                    "company_ids": [Command.set(cls.company.ids)],
                }
            )

        cls.itbis_payable = account(
            "21030510", "ITBIS payable (test)", "liability_current"
        )
        cls.isr_payable = account("21030511", "ISR payable (test)", "liability_current")
        cls.differences = account("61089900", "Return differences (test)", "expense")
        cls.complementary_expense = account(
            "61089901", "Complementary benefits tax (test)", "expense"
        )
        cls.company.write(
            {
                "l10n_do_dgii_returns_itbis_payable_account_id": cls.itbis_payable.id,
                "l10n_do_dgii_returns_isr_payable_account_id": cls.isr_payable.id,
                "l10n_do_dgii_returns_isr_carried_account_id": cls.account(
                    "11080303"
                ).id,
                "l10n_do_dgii_returns_difference_account_id": cls.differences.id,
            }
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @classmethod
    def account(cls, code):
        return cls.tax_ref(f"l10n_do_{code}")

    @classmethod
    def make_tax(cls, name, amount, use, account_code, **values):
        account = cls.account(account_code)
        repartition = [
            Command.create({"repartition_type": "base"}),
            Command.create({"repartition_type": "tax", "account_id": account.id}),
        ]
        return cls.env["account.tax"].create(
            {
                "name": name,
                "amount": amount,
                "amount_type": "percent",
                "type_tax_use": use,
                "company_id": cls.company.id,
                "invoice_repartition_line_ids": repartition,
                "refund_repartition_line_ids": repartition,
                **values,
            }
        )

    @classmethod
    def taxes(cls, *xmlids):
        return cls.env["account.tax"].union(*(cls.tax_ref(x) for x in xmlids))

    @classmethod
    def line_values(cls, lines):
        return [
            Command.create(
                {
                    "product_id": product.id if product else False,
                    "name": product.name if product else "Line",
                    "quantity": 1,
                    "price_unit": price,
                    "tax_ids": [Command.set(taxes.ids if taxes else [])],
                }
            )
            for product, price, taxes in lines
        ]

    @classmethod
    def make_move(cls, partner, ncf, when, lines, move_type, post=True, **values):
        """lines: (product or False, price, taxes) tuples."""
        move = cls.env["account.move"].create(
            {
                "move_type": move_type,
                "partner_id": partner.id,
                "invoice_date": when,
                "date": when,
                "l10n_do_dgii_fiscal_number": ncf or False,
                "invoice_line_ids": cls.line_values(lines),
                **values,
            }
        )
        if post:
            move.action_post()
        return move

    @classmethod
    def bill(cls, partner, ncf, when, lines, **kwargs):
        return cls.make_move(partner, ncf, when, lines, "in_invoice", **kwargs)

    @classmethod
    def invoice(cls, partner, ncf, when, lines, **kwargs):
        return cls.make_move(partner, ncf, when, lines, "out_invoice", **kwargs)

    @classmethod
    def refund(cls, partner, ncf, when, lines, **kwargs):
        return cls.make_move(partner, ncf, when, lines, "out_refund", **kwargs)

    @classmethod
    def pay(cls, moves, amount, when, journal=None):
        wizard = (
            cls.env["account.payment.register"]
            .with_context(active_model="account.move", active_ids=moves.ids)
            .create(
                {
                    "payment_date": when,
                    "journal_id": (journal or cls.bank).id,
                    "amount": amount,
                    "group_payment": True,
                }
            )
        )
        return wizard._create_payments()

    @classmethod
    def reverse(cls, move, when, ncf, lines):
        """A customer credit note made with Community's reversal, then given its
        own lines and fiscal number and posted."""
        wizard = (
            cls.env["account.move.reversal"]
            .with_context(active_model="account.move", active_ids=move.ids)
            .create({"date": when, "journal_id": move.journal_id.id})
        )
        action = wizard.refund_moves()
        note = cls.env["account.move"].browse(action["res_id"])
        note.write(
            {
                "invoice_date": when,
                "date": when,
                "l10n_do_dgii_fiscal_number": ncf,
                "invoice_line_ids": [Command.clear()] + cls.line_values(lines),
            }
        )
        note.action_post()
        return note

    def new_return(self, kind, period, compute=True):
        ret = self.env["l10n_do_dgii.return"].create(
            {"company_id": self.company.id, "kind": kind, "period": period}
        )
        if compute:
            ret.action_compute()
        return ret

    @staticmethod
    def box(ret, code):
        box = ret.box_ids.filtered(lambda b: b.code == code)
        assert len(box) == 1, f"box {code}: {len(box)} records"
        return box

    def assert_boxes(self, ret, expected):
        """expected: {code: amount or (quantity, amount)}; every other box with a
        quantity or an amount must be zero."""
        for box in ret.box_ids:
            value = expected.get(box.code, 0.0)
            if isinstance(value, tuple):
                quantity, amount = value
                self.assertEqual(box.quantity, quantity, f"{box.code} quantity")
            else:
                amount = value
                if box.has_quantity and box.code not in expected:
                    self.assertEqual(box.quantity, 0, f"{box.code} quantity")
            self.assertAlmostEqual(box.amount, amount, 2, msg=box.code)

    def assert_values(self, ret, expected):
        """expected: {code: amount or (quantity, amount)}, only those boxes."""
        for code, value in expected.items():
            box = self.box(ret, code)
            if isinstance(value, tuple):
                quantity, amount = value
                self.assertEqual(box.quantity, quantity, f"{code} quantity")
            else:
                amount = value
            self.assertAlmostEqual(box.amount, amount, 2, msg=code)

    @staticmethod
    def messages(ret, severity=None):
        findings = ret.finding_ids
        if severity:
            findings = findings.filtered(lambda f: f.severity == severity)
        return findings.mapped("message")

    @staticmethod
    def closing_lines(move):
        """{account code: (debit, credit)}, one line per account expected."""
        result = {}
        for line in move.line_ids:
            code = line.account_id.code
            debit, credit = result.get(code, (0.0, 0.0))
            result[code] = (
                round(debit + line.debit, 2),
                round(credit + line.credit, 2),
            )
        return result


class DataSetM(ReturnsCommon):
    """Data set M (month 202608) of the spec, used by tests 1-6 and 18."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        t = cls.taxes
        sale18 = t("tax_18_sale")
        sale0 = t("tax_0_sale")
        # Sales
        cls.s1 = cls.invoice(
            cls.cliente_dos,
            "B0100000101",
            "2026-08-05",
            [(cls.consulting, 100000.0, sale18 | cls.tax_customer_withheld)],
        )
        cls.pay(cls.s1, 112600.0, "2026-08-20")
        cls.s2 = cls.invoice(
            cls.consumidor, False, "2026-08-10", [(cls.paper, 10000.0, sale18)]
        )
        cls.s2.l10n_do_ecf_encf = "E320000000001"
        cls.pay(cls.s2, 11800.0, "2026-08-10", cls.cash)
        cls.s3 = cls.invoice(
            cls.cliente_dos, False, "2026-08-12", [(cls.rice, 50000.0, sale0)]
        )
        cls.s3.l10n_do_ecf_encf = "E310000000002"
        cls.s4 = cls.invoice(
            cls.foreign_buyer, False, "2026-08-15", [(cls.paper, 200000.0, sale0)]
        )
        cls.s4.l10n_do_ecf_encf = "E460000000001"
        cls.pay(cls.s4, 200000.0, "2026-08-25")
        cls.s5 = cls.reverse(
            cls.s1, "2026-08-25", "B0400000011", [(cls.consulting, 10000.0, sale18)]
        )
        cls.june = cls.invoice(
            cls.cliente_dos,
            "B0100000050",
            "2026-06-10",
            [(cls.consulting, 5000.0, sale18)],
        )
        cls.s6 = cls.reverse(
            cls.june, "2026-08-26", "B0400000012", [(cls.consulting, 5000.0, sale18)]
        )
        # Purchases
        cls.p1 = cls.bill(
            cls.suplidor_uno,
            "B0100000201",
            "2026-08-03",
            [(cls.paper, 30000.0, t("tax_18_purch"))],
        )
        cls.pay(cls.p1, 35400.0, "2026-08-10")
        cls.p2 = cls.bill(
            cls.ana,
            "B0100000031",
            "2026-08-04",
            [
                (
                    cls.consulting,
                    20000.0,
                    t(
                        "tax_18_purch_serv",
                        "ret_100_tax_person",
                        "ret_15_income_person",
                    ),
                )
            ],
        )
        cls.pay(cls.p2, 17000.0, "2026-08-14")
        cls.p3 = cls.bill(
            cls.suplidor_dos,
            "B0100000077",
            "2026-08-06",
            [(cls.security, 10000.0, t("tax_18_purch_serv", "ret_100_tax_security"))],
        )
        cls.pay(cls.p3, 10000.0, "2026-08-16")
        cls.p4 = cls.bill(
            cls.suplidor_uno,
            "B0100000203",
            "2026-08-07",
            [(cls.advertising, 5000.0, t("tax_18_serv_cost"))],
        )
        cls.p5 = cls.bill(
            cls.suplidor_dos,
            "B0100000078",
            "2026-08-08",
            [(cls.office_rent, 30000.0, cls.tax_proportional)],
        )
        # Other: D1, dividends with ISR withheld.
        cls.d1 = cls.env["account.move"].create(
            {
                "move_type": "entry",
                "journal_id": cls.misc.id,
                "date": "2026-08-28",
                "line_ids": [
                    Command.create(
                        {
                            "name": "Dividends",
                            "account_id": cls.account("21020100").id,
                            "debit": 100000.0,
                            "tax_ids": [
                                Command.set(t("ret_10_income_dividend").ids)
                            ],
                        }
                    ),
                    Command.create(
                        {
                            "name": "Dividends paid",
                            "account_id": cls.bank.default_account_id.id,
                            "credit": 90000.0,
                        }
                    ),
                ],
            }
        )
        cls.d1.action_post()
        # Formats: 606 and 607 generated and sent first.
        cls.formats = {}
        for fmt in ("606", "607"):
            report = cls.env["l10n_do_dgii.report"].create(
                {"company_id": cls.company.id, "format": fmt, "period": "202608"}
            )
            report.action_generate()
            errors = report.finding_ids.filtered(lambda f: f.severity == "error")
            assert not errors, errors.mapped("message")
            report.action_mark_sent()
            cls.formats[fmt] = report
