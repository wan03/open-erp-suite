# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import socket
import tempfile
from unittest import mock

from odoo.tests import BaseCase

from .fixtures import make_fixtures


def _no_network(*args, **kwargs):
    raise AssertionError(f"R67, R72.1: a test opened a network connection {args!r}")


class NoNetworkCase(BaseCase):
    """R72.1: every socket connection fails the test."""

    def setUp(self):
        super().setUp()
        for target in ("socket.socket.connect", "socket.create_connection"):
            patcher = mock.patch(target, _no_network)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.assertIs(socket.create_connection, _no_network)


class FixtureCase(NoNetworkCase):
    """The QR fixtures of Appendix B, generated at test time (R72.2)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        directory = tempfile.TemporaryDirectory(prefix="l10n_do_bill_qr_")
        cls.addClassCleanup(directory.cleanup)
        cls.fixtures = make_fixtures.make_all(directory.name)

    def fixture(self, name):
        return self.fixtures[name].read_bytes()
