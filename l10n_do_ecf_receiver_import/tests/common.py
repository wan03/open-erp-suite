"""Common data of the import tests (spec, Acceptance tests). Every value is
fictional. DGII and the suppliers' services are the receiver's fakes (R54)."""

from odoo import Command

from odoo.addons.l10n_do_ecf_receiver.tests import fixtures
from odoo.addons.l10n_do_ecf_receiver.tests.common import ReceiverCommon

from . import import_fixtures as imp

F31_NAME = imp.F31_NAME
P31_NAME = imp.P31_NAME


class ImportCommon(ReceiverCommon):
    """"Receptora Ficticia SRL", RNC 199009012, e-CF issuing on, production,
    import switch on, tax mapping filled, purchase journal "Bills" with alias
    facturas@receptora.example, responsible "Ana Ficticia"; accounting manager
    "Marta Gerente", invoicing user "Luis Cuentas"; supplier "Suministros
    Ficticios SRL" (199009029)."""

    # Tests that approve commercially on purpose (test 28) set this.
    expect_approvals = False

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.l10n_do_ecf_imp_enabled = True
        cls.bills_journal.name = "Bills"
        cls.supplier.email = imp.SUPPLIER_EMAIL
        groups_invoice = cls.env.ref("account.group_account_invoice")
        groups_manager = cls.env.ref("account.group_account_manager")
        user_group = cls.env.ref("base.group_user")
        cls.luis = cls._make_user(
            "Luis Cuentas", "luis.cuentas", [groups_invoice, user_group]
        )
        cls.marta = cls._make_user(
            "Marta Gerente", "marta.gerente", [groups_manager, user_group]
        )
        cls.Batch = cls.env["l10n_do_ecf.import.batch"]
        cls.Line = cls.env["l10n_do_ecf.import.line"]
        cls.pdf = imp.minimal_pdf()
        # Texts table: the Spanish translation is checked where the spec asks.
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["l10n_do_ecf_receiver", "l10n_do_ecf_receiver_import"],
            ["es_DO"],
            overwrite=True,
        )

    @classmethod
    def _make_user(cls, name, login, groups, companies=None):
        companies = companies or cls.company
        return cls.env["res.users"].create(
            {
                "name": name,
                "login": login,
                "email": f"{login}@receptora.example",
                "company_id": companies[:1].id,
                "company_ids": [Command.set(companies.ids)],
                "group_ids": [Command.set([group.id for group in groups])],
                "notification_type": "inbox",
            }
        )

    def tearDown(self):
        # R52, R54: an import never answers the supplier or DGII's approval
        # service; and the reception of the supplier's services got nothing.
        if not self.expect_approvals:
            self.assertEqual(self.fake.supplier_approvals, [], "R52: no ACECF")
            self.assertEqual(self.fake.dgii_approvals, [], "R52: no ACECF to DGII")
        self.assertEqual(self.fake.buyer_received, [], "R52: nothing to suppliers")
        self.assertEqual(self.fake.count("buyer_reception"), 0)
        super().tearDown()

    # ------------------------------------------------------------------
    # Fixtures
    # ------------------------------------------------------------------

    def f31(self, encf=fixtures.F31_ENCF, **options):
        return self.signed(imp.f31(encf), **options)

    def ecf(self, values, **options):
        return self.signed(values, **options)

    # ------------------------------------------------------------------
    # Entry points
    # ------------------------------------------------------------------

    def upload(self, files, user=None, journal=None):
        """R6: Community's upload on the vendor bills (one or many files).

        :returns: (action, batch or empty)
        """
        user = user or self.luis
        journal = journal or self.bills_journal
        last = self.Batch.sudo().search([], order="id desc", limit=1).id or 0
        attachments = (
            self.env["ir.attachment"]
            .with_user(user)
            .create(
                [
                    {"name": name, "raw": data, "res_model": "account.journal"}
                    for name, data in files
                ]
            )
        )
        action = (
            journal.with_user(user)
            .with_context(default_move_type="in_invoice")
            .create_document_from_attachment(attachments.ids)
        )
        self.env.invalidate_all()
        batch = self.Batch.sudo().search([("id", ">", last)], order="id desc", limit=1)
        return action, batch

    @classmethod
    def setup_alias(cls):
        domain = cls.env["mail.alias.domain"].create({"name": imp.ALIAS_DOMAIN})
        cls.company.alias_domain_id = domain
        cls.bills_journal.write(
            {"alias_name": imp.ALIAS, "alias_domain_id": domain.id}
        )

    def deliver(self, attachments, **options):
        """R7: an e-mail through Community's mail gateway (message_process)."""
        if not self.bills_journal.alias_name:
            self.setup_alias()
        raw = imp.email(attachments, **options)
        self.env["mail.thread"].sudo().message_process(None, raw)
        self.env.invalidate_all()
        return self.Batch.sudo().search([], order="id desc", limit=1)

    def run_import_cron(self):
        self.env["l10n_do_ecf.import.batch"].sudo()._cron_process()
        self.env.invalidate_all()

    # ------------------------------------------------------------------
    # Assertions
    # ------------------------------------------------------------------

    def lines(self, batch):
        return batch.line_ids.sorted("sequence")

    def states(self, batch):
        return [line.state for line in self.lines(batch)]

    def opened_batch(self, action, batch):
        self.assertEqual(action.get("res_model"), "l10n_do_ecf.import.batch")
        self.assertEqual(action.get("res_id"), batch.id)

    def bills_of(self, action):
        self.assertEqual(action.get("res_model"), "account.move")
        if action.get("res_id"):
            return self.env["account.move"].browse(action["res_id"])
        ids = [term for term in action["domain"] if term[0] == "id"][0][2]
        return self.env["account.move"].browse(ids)

    def product_lines(self, bill):
        return bill.invoice_line_ids.filtered(lambda r: r.display_type == "product")

    def attachments_of(self, record):
        return self.env["ir.attachment"].search(
            [("res_model", "=", record._name), ("res_id", "=", record.id)]
        )

    def es(self, record):
        """The record read by a reader whose language is Spanish."""
        return record.with_context(lang="es_DO")
