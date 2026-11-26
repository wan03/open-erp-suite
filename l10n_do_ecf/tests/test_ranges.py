import hashlib
import threading
from datetime import date

from freezegun import freeze_time
from lxml import etree
from psycopg2 import errors

from odoo import api, fields
from odoo.exceptions import UserError, ValidationError
from odoo.orm.environments import Transaction
from odoo.sql_db import db_connect
from odoo.tests import TransactionCase, tagged
from odoo.tools import file_open, file_path

from ..tools import xmltools
from .common import EcfCommon


@tagged("post_install_l10n", "post_install", "-at_install")
@freeze_time("2026-06-15 12:00:00")
class TestRanges(EcfCommon):
    def test_r13_r18_assignment_in_order_and_next_range(self):
        """R13-R18, acceptance 1: numbers in order, then the next range; refused
        when no usable range is left, naming type and environment."""
        self.create_range("31", 1, 5, "2026-12-31")
        second = self.create_range("31", 6, 10, "2027-12-31")
        names = [self.make_invoice().name for _i in range(5)]
        self.assertEqual(
            names,
            [f"E3100000000{n:02d}" for n in range(1, 6)],
        )
        sixth = self.make_invoice()
        self.assertEqual(sixth.name, "E310000000006")
        self.assertEqual(sixth.l10n_do_ecf_encf, "E310000000006")
        second.last_number = 6
        with self.assertRaisesRegex(UserError, r"type 31.*Pre-certification"):
            self.make_invoice()

    def test_r17_expired_range_refused(self):
        """R17, acceptance 1: an issue date after the range's expiry is refused."""
        self.create_range("31", 1, 5, "2026-12-31")
        with self.assertRaisesRegex(UserError, "expired"):
            self.make_invoice(date="2027-01-01")

    def test_r17_range_expired_today_not_used(self):
        """R17: a range is expired from the day after its expiry date."""
        self.create_range("31", 1, 5, "2026-06-14")
        with self.assertRaisesRegex(UserError, "expired"):
            self.make_invoice()

    def test_r14_range_validation(self):
        """R14: bounds, overlaps and the expiry date are checked on save."""
        with self.assertRaises(ValidationError):
            self.create_range("31", 10, 5)
        with self.assertRaises(ValidationError):
            self.create_range("31", 0, 5)
        with self.assertRaises(ValidationError):
            self.create_range("31", 1, 10000000000)
        with self.assertRaises(ValidationError):
            self.create_range("31", 1, 5, expiry=False)
        self.create_range("31", 1, 5)
        with self.assertRaises(ValidationError):
            self.create_range("31", 5, 8)
        # Types 32 and 34 may have no expiry date; other environments do not overlap.
        self.create_range("32", 1, 5, expiry=False)
        self.create_range("34", 1, 5, expiry=False)
        self.create_range("31", 1, 5, environment="ecf")

    def test_r90_ranges_of_another_environment_unused(self):
        """R90: a range of one environment is never used in another."""
        self.create_range("31", 1, 5, environment="ecf")
        with self.assertRaisesRegex(UserError, "no usable e-NCF range"):
            self.make_invoice()

    def test_r16_encf_format_and_type(self):
        """R16: E + type + ten digits, and the type matches the move."""
        self.create_range("31", 1, 5)
        move = self.make_invoice()
        self.assertRegex(move.name, r"^E31\d{10}$")
        self.assertEqual(move.l10n_latam_document_number, move.name)
        self.assertEqual(move.l10n_latam_document_type_id.code, "31")

    def test_r19_low_range_warning_and_activity(self):
        """R19: warning when few numbers are left; one activity for the manager."""
        number_range = self.create_range("31", 1, 50, "2026-12-31")
        self.assertIn("50", number_range.warning)
        self.env["l10n_do_ecf.range"]._cron_warn_low_ranges()
        self.assertEqual(len(number_range.activity_ids), 1)
        self.env["l10n_do_ecf.range"]._cron_warn_low_ranges()
        self.assertEqual(len(number_range.activity_ids), 1)
        roomy = self.create_range("32", 1, 1000, False)
        self.assertFalse(roomy.warning)

    def test_r93_precertification_ranges(self):
        """R93, acceptance 21: ten ranges with DGII's pre-certification values."""
        created = self.company.l10n_do_ecf_action_create_precertification_ranges()
        self.assertEqual(len(created), 10)
        by_type = {r.ecf_type: r for r in created}
        self.assertEqual(by_type["32"].last_number, 50000000)
        self.assertFalse(by_type["32"].expiry_date)
        self.assertEqual(by_type["34"].last_number, 10000000)
        self.assertFalse(by_type["34"].expiry_date)
        for code in ("31", "33", "41", "43", "44", "45", "46", "47"):
            self.assertEqual(by_type[code].first_number, 1)
            self.assertEqual(by_type[code].last_number, 10000000)
            self.assertEqual(by_type[code].expiry_date, date(2028, 12, 31))
            self.assertEqual(by_type[code].environment, "testecf")
        # Running it again creates nothing new.
        self.assertFalse(
            self.company.l10n_do_ecf_action_create_precertification_ranges()
        )

    def test_r6_document_types(self):
        """R6: the ten e-CF types are LATAM document types of the Dominican Republic."""
        for code, doc_type in self.doc_types.items():
            self.assertEqual(doc_type.country_id.code, "DO")
            self.assertEqual(doc_type.doc_code_prefix, f"E{code}")
        self.assertEqual(self.doc_types["33"].internal_type, "debit_note")
        self.assertEqual(self.doc_types["34"].internal_type, "credit_note")
        self.assertEqual(self.doc_types["31"].internal_type, "invoice")

    def test_r28_province_codes(self):
        """R28: base.state_DO_NN maps to DGII code NN0000, a code of DGII's table."""
        codes = xmltools.get_enumeration("31", "ProvinciaMunicipioType")
        for number in range(1, 33):
            state = self.env.ref(f"base.state_DO_{number:02d}")
            self.assertEqual(state.l10n_do_ecf_dgii_code, f"{number:02d}0000")
            self.assertIn(state.l10n_do_ecf_dgii_code, codes)


@tagged("post_install_l10n", "post_install", "-at_install")
class TestXsdCopies(TransactionCase):
    def test_r22_shipped_xsds(self):
        """R22, Q3, acceptance 29: the patched XSDs compile; the originals are
        present and byte-identical to the recorded hashes."""
        for key in ("31", "RFCE", "ACECF"):
            path = file_path(f"l10n_do_ecf/data/xsd/patched/{xmltools.XSD_FILES[key]}")
            with open(path, "rb") as xsd:
                etree.XMLSchema(etree.parse(xsd))
        with file_open("l10n_do_ecf/data/xsd/SHA256SUMS-dgii") as sums:
            lines = [line.split("  ", 1) for line in sums.read().splitlines() if line]
        self.assertEqual(len(lines), 15)
        for digest, name in lines:
            path = file_path(f"l10n_do_ecf/data/xsd/dgii/{name}")
            with open(path, "rb") as original:
                self.assertEqual(
                    hashlib.sha256(original.read()).hexdigest(), digest, name
                )
        for key in xmltools.XSD_FILES:
            xmltools.get_schema(key)


@tagged("post_install", "-at_install")
class TestNumberingConcurrency(TransactionCase):
    """R15, acceptance 2: two transactions numbering at once get consecutive
    numbers, one waiting on the other's lock."""

    def test_r15_no_duplicates_under_concurrency(self):
        dbname = self.env.cr.dbname
        registry = self.registry
        doc_type_id = self.env.ref("l10n_do_ecf.document_type_31").id
        company_id = self.env.ref("base.main_company").id
        with db_connect(dbname).cursor() as cr:
            cr.transaction = Transaction(registry)
            env = api.Environment(cr, api.SUPERUSER_ID, {})
            range_id = (
                env["l10n_do_ecf.range"]
                .create(
                    {
                        "company_id": company_id,
                        "environment": "certecf",
                        "document_type_id": doc_type_id,
                        "first_number": 1,
                        "last_number": 100,
                        "expiry_date": "2099-12-31",
                    }
                )
                .id
            )
            # Leaving the block commits, so that the other connections see the range.
        results = {}
        retries = []
        first_has_lock = threading.Event()

        def take(name, hold):
            # Odoo retries a transaction that hits a serialization failure (its
            # requests and crons do); the waiting transaction does the same here.
            for _attempt in range(5):
                try:
                    take_number(name, hold)
                    return
                except errors.SerializationFailure:
                    retries.append(name)
                    hold = False
                except Exception as error:  # pylint: disable=broad-except
                    results[name] = error
                    first_has_lock.set()
                    return

        def take_number(name, hold):
            with db_connect(dbname).cursor() as cr:
                # The main thread holds the registry lock while tests run: give the
                # cursor its transaction directly instead of looking it up.
                cr.transaction = Transaction(registry)
                env = api.Environment(cr, api.SUPERUSER_ID, {})
                company = env["res.company"].browse(company_id)
                if not hold:
                    first_has_lock.wait(5)
                _range, encf = env["l10n_do_ecf.range"]._take_number(
                    company, "31", "certecf", fields.Date.today()
                )
                if hold:
                    first_has_lock.set()
                    threading.Event().wait(0.5)
                # Leaving the block commits this connection's transaction.
            results[name] = encf

        threads = [
            threading.Thread(target=take, args=("first", True)),
            threading.Thread(target=take, args=("second", False)),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        try:
            self.assertEqual(results["first"], "E310000000001")
            self.assertEqual(results["second"], "E310000000002")
            self.assertEqual(retries, ["second"])
        finally:
            with db_connect(dbname).cursor() as cr:
                cr.execute("DELETE FROM l10n_do_ecf_range WHERE id = %s", [range_id])
