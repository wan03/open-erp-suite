# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Context markers that only this module's code can set.

R57 lets "our own code paths" write protected fields, and R97/R98 let a signer
act after the controller checked their token. Both are marked in the context with
Python objects: a JSON-RPC client can put any JSON in its context, but never one of
these objects, so the marks cannot be forged from outside the server.
"""

CONTEXT_KEY = "sign_workflow_internal"
SIGNER_KEY = "sign_workflow_signer"


class _Internal:
    __slots__ = ()

    def __repr__(self):
        return "<sign_oca_workflow internal>"


INTERNAL = _Internal()


class VerifiedSigner:
    """The signer whose token (or own user) was checked for this call."""

    __slots__ = ("signer_id", "session_digest")

    def __init__(self, signer_id, session_digest=None):
        self.signer_id = signer_id
        self.session_digest = session_digest

    def __repr__(self):
        return f"<verified signer {self.signer_id}>"


def internal(records):
    """The records with the internal mark."""
    return records.with_context(**{CONTEXT_KEY: INTERNAL})


def is_internal(records):
    return records.env.context.get(CONTEXT_KEY) is INTERNAL


def as_signer(signer, session_digest=None):
    return signer.with_context(
        **{SIGNER_KEY: VerifiedSigner(signer.id, session_digest)}
    )


def verified_signer(records):
    value = records.env.context.get(SIGNER_KEY)
    return value if isinstance(value, VerifiedSigner) else None
