# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""A fake EasyPost v2 REST server for tests.

It replaces the HTTP session of the ``easypost`` library (7.15.0), so the
module's calls go through the real library (object conversion, URL building,
parameter wrapping) and only the network is faked. Responses are fictional and
follow the shape of EasyPost's documented JSON objects.
"""

import json
import re
from contextlib import contextmanager
from unittest.mock import patch
from urllib.parse import urlparse

import easypost.requestor

LABEL_URL = "https://labels.example.com/label_{}.zpl"
TRACK_URL = "https://track.example.com/{}"


def _address(addr_id, values):
    return dict(values, id=addr_id, object="Address", mode="test")


def _rate(rate_id, shipment_id, carrier, service, amount):
    return {
        "id": rate_id,
        "object": "Rate",
        "mode": "test",
        "shipment_id": shipment_id,
        "carrier": carrier,
        "service": service,
        "rate": amount,
        "currency": "USD",
        "carrier_account_id": f"ca_{carrier.lower()}",
    }


class FakeResponse:
    def __init__(self, status, body):
        self.status_code = status
        self.text = json.dumps(body)


class FakeEasypostServer:
    """Routes ``(method, path)`` to canned EasyPost answers and records calls.

    ``rates`` is the list of ``(carrier, service, amount)`` each new shipment
    gets. ``end_shippers`` is the list of end shipper ids the account has.
    """

    def __init__(self, rates=None, end_shippers=None):
        self.rates = rates or [
            ("FedEx", "GROUND", "12.40"),
            ("USPS", "Priority", "7.15"),
        ]
        self.end_shippers = list(end_shippers or [])
        self.shipments = {}
        self.batches = {}
        self.calls = []

    # -- helpers ---------------------------------------------------------
    def paths(self, method=None):
        return [path for (m, path, _body) in self.calls if not method or m == method]

    def bodies(self, method, path):
        return [body for (m, p, body) in self.calls if m == method and p == path]

    def _new_shipment(self, values):
        number = len(self.shipments) + 1
        shp_id = f"shp_{number}"
        shipment = {
            "id": shp_id,
            "object": "Shipment",
            "mode": "test",
            "reference": values.get("reference"),
            "from_address": _address(f"adr_from{number}", values["from_address"]),
            "to_address": _address(f"adr_to{number}", values["to_address"]),
            "parcel": dict(values["parcel"], id=f"prcl_{number}", object="Parcel"),
            "options": values.get("options", {}),
            "rates": [
                _rate(f"rate_{number}_{i}", shp_id, carrier, service, amount)
                for i, (carrier, service, amount) in enumerate(self.rates)
            ],
            "selected_rate": None,
            "postage_label": None,
            "tracker": None,
            "tracking_code": None,
        }
        self.shipments[shp_id] = shipment
        return shipment

    def _buy(self, shp_id, body):
        shipment = self.shipments[shp_id]
        rate = next(r for r in shipment["rates"] if r["id"] == body["rate"]["id"])
        tracking_code = f"TRK{shp_id.upper()}"
        shipment.update(
            {
                "selected_rate": rate,
                "tracking_code": tracking_code,
                "postage_label": {
                    "id": f"pl_{shp_id}",
                    "object": "PostageLabel",
                    "label_url": LABEL_URL.format(shp_id),
                },
                "tracker": {
                    "id": f"trk_{shp_id}",
                    "object": "Tracker",
                    "tracking_code": tracking_code,
                    "public_url": TRACK_URL.format(tracking_code),
                },
            }
        )
        return shipment

    # -- the HTTP entry point ---------------------------------------------
    def request(self, method, url, **kwargs):
        method = method.upper()
        path = urlparse(url).path
        body = kwargs.get("json") or kwargs.get("params") or {}
        self.calls.append((method, path, body))
        route = (method, path)

        if route == ("POST", "/v2/shipments"):
            return FakeResponse(201, self._new_shipment(body["shipment"]))
        match = re.fullmatch(r"/v2/shipments/(shp_\w+)(/buy)?", path)
        if match:
            shp_id, buy = match.groups()
            if shp_id not in self.shipments:
                return FakeResponse(
                    404, {"error": {"code": "NOT_FOUND", "message": "Not found"}}
                )
            if method == "POST" and buy:
                return FakeResponse(200, self._buy(shp_id, body))
            if method == "GET" and not buy:
                return FakeResponse(200, self.shipments[shp_id])
        if route == ("GET", "/v2/end_shippers"):
            return FakeResponse(
                200,
                {
                    "end_shippers": [
                        {"id": es_id, "object": "EndShipper"}
                        for es_id in self.end_shippers
                    ],
                    "has_more": False,
                },
            )
        if route == ("POST", "/v2/end_shippers"):
            es_id = f"es_{len(self.end_shippers) + 1}"
            self.end_shippers.append(es_id)
            return FakeResponse(
                201, dict(body["address"], id=es_id, object="EndShipper")
            )
        if route == ("POST", "/v2/batches"):
            batch_id = f"batch_{len(self.batches) + 1}"
            self.batches[batch_id] = {
                "id": batch_id,
                "object": "Batch",
                "state": "created",
                "shipments": [{"id": s["id"]} for s in body["batch"]["shipments"]],
            }
            return FakeResponse(201, self.batches[batch_id])
        match = re.fullmatch(r"/v2/batches/(batch_\w+)(/buy)?", path)
        if match and match.group(1) in self.batches:
            batch = self.batches[match.group(1)]
            if method == "POST" and match.group(2):
                batch["state"] = "purchased"
                return FakeResponse(200, batch)
            if method == "GET" and not match.group(2):
                return FakeResponse(200, batch)
        return FakeResponse(
            404, {"error": {"code": "NOT_FOUND", "message": f"No route {route}"}}
        )

    @contextmanager
    def serve(self):
        """Answer the easypost library's HTTP calls while the block runs."""
        with patch.object(
            easypost.requestor.requests_session, "request", side_effect=self.request
        ):
            yield self
