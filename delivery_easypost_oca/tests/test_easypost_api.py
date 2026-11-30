# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The module against the pinned ``easypost`` library (7.15.0).

The other test files mock the library's classes, so they cannot see a call the
library does not accept. Here the real library runs and only its HTTP session
is replaced by ``FakeEasypostServer`` (no network). Issue #89, survey P11
(``specs/oca-replacements.md`` section 6).
"""

from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tools import mute_logger

from ..models.easypost_request import EasypostRequest
from .common import EasypostTestBaseCase
from .fake_easypost_server import TRACK_URL, FakeEasypostServer
from .mock_easypost import mock_requests_get_label

LOGGER = "odoo.addons.delivery_easypost_oca.models.easypost_request"


class TestEasypostApi(EasypostTestBaseCase):
    def _shipment_values(self):
        return {
            "from_address": self.carrier._prepare_address(self.company),
            "to_address": self.carrier._prepare_address(self.partner),
            "parcel": {"weight": 16.0},
        }

    def _ship_order(self, server):
        """Confirm an order with the Easypost carrier and validate its delivery."""
        with server.serve():
            order = self._create_sale_order(1)
        picking = order.picking_ids
        # Ship from the fictional New York address of the common setup.
        picking.picking_type_id.warehouse_id.partner_id = self.company
        picking.action_assign()
        picking.move_line_ids.write({"quantity": 1})
        label = mock_requests_get_label(b"^XA^FDLABEL^FS^XZ")
        with server.serve(), patch("requests.get", return_value=label):
            picking._action_done()
        return order, picking

    def test_rate_shipment(self):
        """P11: an order's rate is EasyPost's lowest rate for its weight."""
        server = FakeEasypostServer()
        with server.serve():
            order = self._create_sale_order(2)
            res = self.carrier.easypost_oca_rate_shipment(order)
        self.assertTrue(res["success"])
        self.assertAlmostEqual(res["price"], 7.15)
        self.assertEqual(res["easypost_oca_carrier_name"], "USPS")
        self.assertEqual(res["easypost_oca_shipment_id"], "shp_1")
        sent = server.bodies("POST", "/v2/shipments")[-1]["shipment"]
        # 2 x 3 lb = 96 oz
        self.assertEqual(sent["parcel"], {"weight": 96.0})
        self.assertEqual(sent["to_address"]["zip"], "29201")

    def test_ship_uses_existing_end_shipper(self):
        """P11: a USPS label is bought with the account's end shipper."""
        server = FakeEasypostServer(end_shippers=["es_existing"])
        order, picking = self._ship_order(server)
        buy = server.bodies("POST", "/v2/shipments/shp_1/buy")
        self.assertEqual(buy[0]["end_shipper_id"], "es_existing")
        self.assertEqual(buy[0]["rate"], {"id": "rate_1_1"})
        self.assertNotIn("/v2/end_shippers", server.paths("POST"))
        self.assertEqual(picking.carrier_tracking_ref, "TRKSHP_1")
        self.assertAlmostEqual(picking.carrier_price, 7.15)
        self.assertEqual(picking.easypost_oca_carrier_id, "ca_usps")
        self.assertEqual(
            picking.easypost_oca_tracking_url, TRACK_URL.format("TRKSHP_1")
        )
        label = self.env["ir.attachment"].search(
            [("res_model", "=", "stock.picking"), ("res_id", "=", picking.id)]
        )
        self.assertEqual(label.name, f"Label-{picking.name}.zpl")
        self.assertEqual(label.raw, b"^XA^FDLABEL^FS^XZ")

    def test_ship_creates_end_shipper(self):
        """P11: with no end shipper on the account, one is created from the
        shipment's sender address before a USPS label is bought.

        Fails before the port: the library's Address object was unpacked with
        ``**``, which easypost 7.15.0 does not support.
        """
        server = FakeEasypostServer(end_shippers=[])
        order, picking = self._ship_order(server)
        created = server.bodies("POST", "/v2/end_shippers")
        self.assertEqual(len(created), 1)
        address = created[0]["address"]
        self.assertEqual(address["street1"], "44 Wall Street")
        self.assertEqual(address["street2"], "Suite 603")
        self.assertEqual(address["city"], "New York")
        self.assertEqual(address["country"], "US")
        self.assertNotIn("id", address)
        self.assertNotIn("object", address)
        buy = server.bodies("POST", "/v2/shipments/shp_1/buy")
        self.assertEqual(buy[0]["end_shipper_id"], "es_1")
        self.assertEqual(picking.carrier_tracking_ref, "TRKSHP_1")

    def test_end_shipper_street2_defaults_to_street1(self):
        """P11: an end shipper without a second street line repeats the first."""
        server = FakeEasypostServer()
        self.company.street2 = False
        with server.serve():
            shipment = EasypostRequest(self.carrier).create_shipment(
                self._shipment_values()
            )
            EasypostRequest(self.carrier).create_end_shipper(shipment.from_address)
        address = server.bodies("POST", "/v2/end_shippers")[0]["address"]
        self.assertEqual(address["street2"], "44 Wall Street")

    def test_ship_fedex_needs_no_end_shipper(self):
        """P11: carriers other than USPS and UPS are bought without an end
        shipper."""
        server = FakeEasypostServer(rates=[("FedEx", "GROUND", "9.00")])
        order, picking = self._ship_order(server)
        self.assertNotIn("/v2/end_shippers", server.paths())
        buy = server.bodies("POST", "/v2/shipments/shp_1/buy")
        self.assertNotIn("end_shipper_id", buy[0])
        self.assertAlmostEqual(picking.carrier_price, 9.0)

    def test_retrieve_shipment(self):
        """P11: a shipment is read back by its id.

        Fails before the port: ``Shipment.retrieve`` takes the id as its first
        argument, not as ``id=``.
        """
        server = FakeEasypostServer()
        ep_request = EasypostRequest(self.carrier)
        with server.serve():
            created = ep_request.create_shipment(self._shipment_values())
            shipment = ep_request.retrieve_shipment(created.id)
        self.assertEqual(shipment.id, created.id)
        self.assertEqual(shipment.to_address.zip, "29201")
        self.assertIn(f"/v2/shipments/{created.id}", server.paths("GET"))

    @mute_logger(LOGGER)
    def test_retrieve_unknown_shipment(self):
        """P11: an API error reaches the user as a UserError."""
        server = FakeEasypostServer()
        with server.serve(), self.assertRaises(UserError):
            EasypostRequest(self.carrier).retrieve_shipment("shp_missing")

    def test_create_and_buy_batch(self):
        """P11: shipments are grouped in a batch, and the batch is bought.

        Fails before the port: ``easypost.batch`` is the library's module, not
        its ``Batch`` resource.
        """
        server = FakeEasypostServer()
        ep_request = EasypostRequest(self.carrier)
        with server.serve():
            shipments = [
                ep_request.create_shipment(self._shipment_values()) for _i in range(2)
            ]
            batch = ep_request.create_batch(shipments)
            bought = ep_request.buy_batch(batch.id)
        self.assertEqual(
            server.bodies("POST", "/v2/batches")[0],
            {"batch": {"shipments": [{"id": s.id} for s in shipments]}},
        )
        self.assertIn(f"/v2/batches/{batch.id}/buy", server.paths("POST"))
        self.assertEqual(bought.id, batch.id)
        self.assertEqual(bought.state, "purchased")
