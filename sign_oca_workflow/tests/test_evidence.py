# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Evidence record: canonical form, chain and its check (I1): tests 32-34."""

import json

from odoo.exceptions import AccessError
from odoo.tests import freeze_time, tagged

from odoo.addons.sign_oca_workflow.models.evidence_format import (
    GENESIS,
    canonical_json,
    chain_hash,
)

from .common import SEND_AT, SignWorkflowCommon

H1 = "81880aad8fe86beeabef2c8b1518f941db245cac20de92a29bd66077c8dc07e1"
H2 = "b135605343e5a45c8f7945cb9bc914390b3089e34dc0b4903e40b86512394259"
H1_CHANGED = "bfee873cb40440916e42d3ab44c01d849f8c1aed1c6ecb3e1c28a2689ab3cce9"


@tagged("post_install", "-at_install")
@freeze_time(SEND_AT)
class TestEvidence(SignWorkflowCommon):
    def _vector_events(self):
        first = {
            "seq": 1,
            "type": "sent",
            "at": "2027-03-01T13:00:00Z",
            "request": "FIRMA-2027-00001",
            "signer": None,
            "actor": "user:Ana Prueba",
            "ip": "192.0.2.10",
            "user_agent": "",
            "doc_sha256": "a" * 64,
            "data": {"signers": 2},
        }
        second = {
            "seq": 2,
            "type": "consent_accepted",
            "at": "2027-03-01T14:05:09Z",
            "request": "FIRMA-2027-00001",
            "signer": "S1",
            "actor": "signer",
            "ip": "198.51.100.7",
            "user_agent": "Mozilla/5.0 (Prueba)",
            "doc_sha256": "a" * 64,
            "data": {"consent_version": 1, "text_sha256": "b" * 64},
        }
        return first, second

    def test_32_canonical_form_and_chain(self):
        """R74, R76 (test 32): the spec's test vectors are the oracle."""
        first, second = self._vector_events()
        self.assertEqual(
            canonical_json(first),
            '{"actor":"user:Ana Prueba","at":"2027-03-01T13:00:00Z",'
            '"data":{"signers":2},"doc_sha256":"' + "a" * 64 + '",'
            '"ip":"192.0.2.10","request":"FIRMA-2027-00001","seq":1,"signer":null,'
            '"type":"sent","user_agent":""}',
        )
        self.assertEqual(GENESIS, "0" * 64)
        hash1 = chain_hash(GENESIS, canonical_json(first))
        self.assertEqual(hash1, H1)
        self.assertEqual(chain_hash(hash1, canonical_json(second)), H2)
        first["ip"] = "192.0.2.11"
        self.assertEqual(chain_hash(GENESIS, canonical_json(first)), H1_CHANGED)

    def test_32b_stored_events_follow_the_canonical_form(self):
        """R73, R74, R76: stored events rebuild their canonical form and hashes."""
        q1 = self.make_q1()
        self.send(q1)
        previous = GENESIS
        for number, event in enumerate(self.events(q1), 1):
            self.assertEqual(event.seq, number)
            self.assertEqual(event.prev_hash, previous)
            canonical = event._canonical_json()
            values = json.loads(canonical)
            self.assertEqual(values["request"], "FIRMA-2027-00001")
            self.assertEqual(values["at"], "2027-03-01T13:00:00Z")
            self.assertEqual(event.hash, chain_hash(previous, canonical))
            previous = event.hash

    def test_33_check_in_the_back_end(self):
        """R77 (test 33): «Comprobar evidencias» finds a stored IP changed in SQL."""
        q2 = self.make_q2()
        self.send(q2)
        self.sign_all(q2)
        events = self.events(q2)
        self.assertGreaterEqual(len(events), 4)
        message = self.es(q2).with_user(self.u1)._sign_workflow_check_chain()
        self.assertEqual(
            message,
            f"Registro íntegro: {len(events)} eventos, último hash {events[-1].hash}.",
        )
        action = q2.with_user(self.u1).action_sign_workflow_check_evidence()
        self.assertEqual(action["tag"], "display_notification")
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE sign_oca_evidence_event SET ip = '10.0.0.9' "
            "WHERE request_id = %s AND seq = 4",
            [q2.id],
        )
        self.env.invalidate_all()
        self.assertEqual(
            self.es(q2).with_user(self.u1)._sign_workflow_check_chain(),
            "El registro no coincide a partir del evento 4.",
        )

    def test_34_events_are_read_only(self):
        """R73 (test 34): no one, not even a sign administrator, writes or deletes
        an event through the ORM."""
        q2 = self.make_q2()
        self.send(q2)
        event = self.events(q2)[0].with_user(self.u2).sudo(False)
        self.assertTrue(event.hash)
        with self.assertRaises(AccessError):
            event.write({"ip": "10.0.0.1"})
        with self.assertRaises(AccessError):
            event.unlink()
        with self.assertRaises(AccessError):
            self.env["sign.oca.evidence.event"].with_user(self.u2).create(
                {"request_id": q2.id, "seq": 99, "type": "sent"}
            )
