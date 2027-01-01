"""Common data of the bill reading tests (spec, Acceptance tests). Every name,
RNC, fiscal number and amount is fictional."""

import socket
import tempfile
from email.message import EmailMessage
from unittest.mock import patch

from freezegun.api import freeze_time  # freezegun's own, with "ignore"

from odoo import Command

from odoo.addons.l10n_do_ecf_receiver_import.tests.common import ImportCommon

from .fixtures import make_fixtures

COMPANY_RNC = "199009012"
SUPPLIER_RNC = "199009029"
ODD_RNC = "199009053"
OTHER_COMPANY_RNC = "199009037"
UNKNOWN_RNC = "199009045"
WRONG_DIGIT_RNC = "199009020"
ALIAS = "facturas"
ALIAS_DOMAIN = "compradora.example"
SUPPLIER_EMAIL = "ventas@suministros.example"
MIB = 1024 * 1024


class NetworkUsed(AssertionError):
    pass


def _no_network(*args, **kwargs):
    """R72.1: any socket connection fails the test."""
    raise NetworkUsed(f"R67: a network connection was attempted: {args!r}")


class BillReadingCommon(ImportCommon):
    """ "Compradora Ficticia SRL", RNC 199009012, e-CF issuing on, import
    switch on, receiver tax mapping (18 %, 16 %, exempt); purchase journal
    "Facturas de proveedores"; switch 1 on; "Marta Gerente" (accounting
    manager) and "Luis Cuentas" (invoicing user), both in Spanish; suppliers
    "Suministros Ficticios SRL" (199009029) and "Servicios Raros SRL"
    (199009053). The settings S1, P1, P2 and P3 are not chosen."""

    # R72.1: the browser tests talk to the browser through a socket.
    block_network = True
    # Acceptance tests, common data: "today is 2027-01-20 in
    # America/Santo_Domingo". Classes that need it set this; the reading
    # process's timer keeps the real clock.
    frozen_now = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if cls.block_network:
            cls.startClassPatcher(patch.object(socket.socket, "connect", _no_network))
            cls.startClassPatcher(patch("socket.create_connection", _no_network))
        if cls.frozen_now:
            cls.startClassPatcher(
                freeze_time(
                    cls.frozen_now,
                    ignore=["subprocess", "selectors", "threading"],
                )
            )
        cls.company.name = "Compradora Ficticia SRL"
        cls.bills_journal.name = "Facturas de proveedores"
        cls.company.l10n_do_bill_enabled = True
        cls.odd_supplier = cls.env["res.partner"].create(
            {
                "name": "Servicios Raros SRL",
                "vat": ODD_RNC,
                "is_company": True,
                "country_id": cls.env.ref("base.do").id,
            }
        )
        (cls.luis | cls.marta).write({"lang": "es_DO"})
        cls.company.partner_id.lang = "es_DO"
        cls.env["ir.module.module"]._load_module_terms(
            ["l10n_do_bill_pdf_text"], ["es_DO"], overwrite=True
        )
        # Acceptance tests, common data: the receiver's tax mapping.
        TaxMap = cls.env["l10n_do_ecf.received.tax_map"]
        TaxMap.search([("company_id", "=", cls.company.id)]).unlink()
        template = cls.env["account.chart.template"].with_company(cls.company)
        cls.tax_16_purch = template.ref("tax_16_purch")
        TaxMap.create(
            [
                {
                    "company_id": cls.company.id,
                    "indicator": indicator,
                    "goods_services": "any",
                    "tax_id": tax.id,
                }
                for indicator, tax in (
                    ("1", cls.tax_18_purch),
                    ("2", cls.tax_16_purch),
                    ("4", cls.tax_0_purch),
                )
            ]
        )
        cls.Reading = cls.env["l10n_do_bill.reading"]
        directory = tempfile.mkdtemp(prefix="l10n_do_bill_fixtures_")
        paths = make_fixtures.make_all(directory)
        cls.fx = {}
        for key, path in paths.items():
            with open(path, "rb") as handle:
                cls.fx[key] = handle.read()
        cls.fx_names = {
            key: name for key, (name, _lines) in make_fixtures.TEXT_FIXTURES.items()
        }
        cls.fx_names.update(SCAN="scan.pdf", LOCKED="locked.pdf")

    # ------------------------------------------------------------------
    # Entry points
    # ------------------------------------------------------------------

    def file(self, key):
        """(file name, bytes) of a fixture of Appendix B."""
        return (self.fx_names[key], self.fx[key])

    def upload_files(self, files, user=None, journal=None):
        """R6: Community's upload on the vendor bills.

        :returns: (action, readings of the upload)
        """
        user = user or self.luis
        journal = journal or self.bills_journal
        last = self.Reading.sudo().search([], order="id desc", limit=1).id or 0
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
        readings = self.Reading.sudo().search([("id", ">", last)], order="id")
        return action, readings

    def upload_lines(self, lines, name="factura.pdf", **options):
        """Upload a one-page PDF made of these text lines; (reading, bill)."""
        files = [(name, make_fixtures.text_pdf(list(lines)))]
        _action, readings = self.upload_files(files, **options)
        self.assertEqual(len(readings), 1)
        return readings, readings.bill_id

    @staticmethod
    def fixture_lines(key):
        """The text lines of a fixture of Appendix B."""
        return list(make_fixtures.TEXT_FIXTURES[key][1])

    def renumbered(self, key, number, name=None):
        """(file name, bytes) of a fixture with another NCF than B0100000123:
        B01's variants share its NCF, and one document gives one bill (R56)."""
        lines = [
            line.replace("B0100000123", number) for line in self.fixture_lines(key)
        ]
        return (name or self.fx_names[key], make_fixtures.text_pdf(lines))

    def upload(self, key, **options):
        """Upload one fixture; returns (reading, bill)."""
        _action, readings = self.upload_files([self.file(key)], **options)
        self.assertEqual(len(readings), 1)
        return readings, readings.bill_id

    @classmethod
    def setup_bill_alias(cls):
        domain = cls.env["mail.alias.domain"].create({"name": ALIAS_DOMAIN})
        cls.company.alias_domain_id = domain
        cls.bills_journal.write({"alias_name": ALIAS, "alias_domain_id": domain.id})

    def deliver_mail(self, files, sender=SUPPLIER_EMAIL, subject="Facturas enero"):
        """R7: an e-mail to facturas@compradora.example through Community's mail
        gateway."""
        if self.bills_journal.alias_domain_id.name != ALIAS_DOMAIN:
            self.setup_bill_alias()
        message = EmailMessage()
        message["From"] = sender
        message["To"] = f"{ALIAS}@{ALIAS_DOMAIN}"
        message["Subject"] = subject
        message["Message-Id"] = f"<{abs(hash((subject, len(files))))}@ficticio>"
        message.set_content("Adjuntamos las facturas.")
        for name, data in files:
            message.add_attachment(
                data, maintype="application", subtype="pdf", filename=name
            )
        last = self.env["account.move"].sudo().search([], order="id desc", limit=1)
        self.env["mail.thread"].sudo().message_process(None, message.as_bytes())
        self.env.invalidate_all()
        return (
            self.env["account.move"]
            .sudo()
            .search([("id", ">", last.id or 0)], order="id")
        )

    def run_reading_cron(self):
        self.env["l10n_do_bill.reading"].sudo()._cron_process()
        self.env.invalidate_all()

    def set_param(self, key, value):
        self.env["ir.config_parameter"].sudo().set_param(f"l10n_do_bill.{key}", value)

    # ------------------------------------------------------------------
    # Assertions
    # ------------------------------------------------------------------

    def journal_moves(self, journal=None):
        return self.env["account.move"].search(
            [("journal_id", "=", (journal or self.bills_journal).id)]
        )

    def notes(self, record):
        """Chatter bodies, as plain text."""
        return [
            message.preview or ""
            for message in record.message_ids.sorted("id")
            if message.message_type in ("notification", "comment")
        ]

    def as_user(self, records, user=None):
        """`records` as the web client gives them to `user` (Luis): with the
        user's language in the context."""
        user = user or self.luis
        return records.with_user(user).with_context(lang=user.lang)

    def values(self, reading, user=None):
        """{key: value record} of a reading, read as `user` (Luis)."""
        records = self.as_user(reading, user).value_ids
        return {record.key: record for record in records}

    def current(self, reading):
        """{key: (value, source, confidence)} of the keys that have a value."""
        return {
            key: (record.value, record.source, record.confidence)
            for key, record in self.values(reading).items()
            if record.value
        }

    def open_checks(self, reading, user=None):
        """{code: check} of the open checks, read as `user` (Luis)."""
        checks = self.as_user(reading, user).check_ids
        return {check.code: check for check in checks if check.is_open}

    def info_codes(self, reading):
        return [code for code, _params in (reading.read_notes or {}).get("info", [])]

    def make_user(self, name, login, groups, companies=None):
        return self._make_user(name, login, groups, companies)

    @classmethod
    def groups(cls, *xmlids):
        return [cls.env.ref(xmlid) for xmlid in xmlids]

    @staticmethod
    def set_groups(groups):
        return [Command.set([group.id for group in groups])]
