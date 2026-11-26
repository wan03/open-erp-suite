from odoo import Command

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


class DgiiCommon(AccountTestInvoicingCommon):
    """Common setup of the spec's acceptance tests: company "Ficticia SRL", RNC
    131000001, l10n_do chart, e-CF issuing off. Every value is fictional."""

    @classmethod
    @AccountTestInvoicingCommon.setup_country("do")
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data["company"]
        cls.company.with_context(no_vat_validation=True).write(
            {"name": "Ficticia SRL", "vat": "131000001"}
        )
        cls.do = cls.env.ref("base.do")
        ref = cls.env["account.chart.template"].with_company(cls.company).ref
        cls.tax_ref = ref
        cls.cash = cls.company_data["default_journal_cash"]
        cls.bank = cls.company_data["default_journal_bank"]
        Partner = cls.env["res.partner"].with_context(no_vat_validation=True)
        cls.suplidor = Partner.create(
            {
                "name": "Suplidor Uno SRL",
                "vat": "131000002",
                "country_id": cls.do.id,
                "is_company": True,
            }
        )
        cls.pedro = Partner.create(
            {"name": "Pedro Abogado", "vat": "00100000004", "country_id": cls.do.id}
        )
        cls.foreign = Partner.create(
            {
                "name": "Foreign Cloud Inc.",
                "vat": "US987654321",
                "country_id": cls.env.ref("base.us").id,
                "is_company": True,
            }
        )
        cls.cliente = Partner.create(
            {
                "name": "Cliente Dos SRL",
                "vat": "131000003",
                "country_id": cls.do.id,
                "is_company": True,
            }
        )
        cls.consumidor = Partner.create(
            {"name": "Consumidor Grande", "vat": "00100000003", "country_id": cls.do.id}
        )
        cls.sin_documento = Partner.create({"name": "Sin Documento"})
        cls.office = cls.env["product.category"].create(
            {"name": "Office", "l10n_do_dgii_expense_type": "09"}
        )
        cls.consulting = cls.env["product.product"].create(
            {"name": "Consulting", "type": "service", "l10n_do_dgii_expense_type": "02"}
        )
        cls.paper = cls.env["product.product"].create(
            {"name": "Paper", "type": "consu", "categ_id": cls.office.id}
        )
        cls.cloud = cls.env["product.product"].create(
            {
                "name": "Cloud licence",
                "type": "service",
                "l10n_do_dgii_expense_type": "02",
            }
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @classmethod
    def taxes(cls, *xmlids):
        return cls.env["account.tax"].union(*(cls.tax_ref(x) for x in xmlids))

    def make_move(
        self,
        partner,
        ncf,
        when,
        lines,
        move_type="in_invoice",
        post=True,
        accounting_date=None,
        **values,
    ):
        """lines: (product or False, price, taxes) tuples."""
        move = self.env["account.move"].create(
            {
                "move_type": move_type,
                "partner_id": partner.id,
                "invoice_date": when,
                "date": accounting_date or when,
                "l10n_do_dgii_fiscal_number": ncf,
                "invoice_line_ids": [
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
                ],
                **values,
            }
        )
        if post:
            move.action_post()
        return move

    def bill(self, partner, ncf, when, lines, **kwargs):
        return self.make_move(partner, ncf, when, lines, "in_invoice", **kwargs)

    def invoice(self, partner, ncf, when, lines, **kwargs):
        return self.make_move(partner, ncf, when, lines, "out_invoice", **kwargs)

    def pay(self, moves, amount, when, journal):
        wizard = (
            self.env["account.payment.register"]
            .with_context(active_model="account.move", active_ids=moves.ids)
            .create(
                {
                    "payment_date": when,
                    "journal_id": journal.id,
                    "amount": amount,
                    "group_payment": True,
                }
            )
        )
        return wizard._create_payments()

    def reverse(self, move, when, **values):
        wizard = (
            self.env["account.move.reversal"]
            .with_context(active_model="account.move", active_ids=move.ids)
            .create({"date": when, "journal_id": move.journal_id.id})
        )
        action = wizard.refund_moves()
        note = self.env["account.move"].browse(action["res_id"])
        if values:
            note.write(values)
        return note

    def set_lines(self, move, lines):
        move.invoice_line_ids = [Command.clear()] + [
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

    @staticmethod
    def reconcile(*moves):
        lines = moves[0].line_ids.browse()
        for move in moves:
            lines |= move.line_ids.filtered(
                lambda line: line.account_id.account_type
                in ("asset_receivable", "liability_payable")
                and not line.reconciled
            )
        lines.reconcile()

    def report(self, fmt, period, generate=True):
        report = self.env["l10n_do_dgii.report"].create(
            {"company_id": self.company.id, "format": fmt, "period": period}
        )
        if generate:
            report.action_generate()
        return report

    @staticmethod
    def rows(report, move=None):
        lines = report.line_ids
        if move:
            lines = lines.filtered(lambda line: line.move_id == move)
        return lines.mapped("line_text")

    @staticmethod
    def messages(report, move=None, severity=None):
        findings = report.finding_ids
        if move:
            findings = findings.filtered(lambda f: f.line_id.move_id == move)
        if severity:
            findings = findings.filtered(lambda f: f.severity == severity)
        return findings.mapped("message")
