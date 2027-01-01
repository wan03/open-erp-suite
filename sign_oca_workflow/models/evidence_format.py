# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The published form of evidence events (specs/sign_oca_workflow.md R74, R76).

Pure functions, with the standard library only, so that the offline check script
(tools/verificar_evidencia.py) can follow exactly the same rules.
"""

import hashlib
import json

GENESIS = "0" * 64
CANONICAL_KEYS = (
    "seq",
    "type",
    "at",
    "request",
    "signer",
    "actor",
    "ip",
    "user_agent",
    "doc_sha256",
    "data",
)
USER_AGENT_MAX = 512


def canonical_json(values):
    """R74: UTF-8 JSON with sorted keys, no spaces, non-ASCII kept."""
    event = {key: values[key] for key in CANONICAL_KEYS}
    return json.dumps(event, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def chain_hash(prev_hash, canonical):
    """R76: SHA-256 of the previous hash, a newline byte and the canonical form."""
    digest = hashlib.sha256()
    digest.update(prev_hash.encode("ascii"))
    digest.update(b"\n")
    digest.update(canonical.encode("utf-8"))
    return digest.hexdigest()


def data_json(data):
    """The `data` object as stored: canonical JSON of the object alone."""
    return json.dumps(
        data or {}, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )


def sha256_hex(raw):
    return hashlib.sha256(raw).hexdigest()


def mask_email(email):
    """R42: first and last character of the local part, stars between."""
    if not email or "@" not in email:
        return email or ""
    local, domain = email.rsplit("@", 1)
    if len(local) <= 2:
        return f"{local[:1]}*@{domain}"
    return f"{local[0]}{'*' * (len(local) - 2)}{local[-1]}@{domain}"


def mask_phone(phone):
    """R42: E.164 number with every digit but the last four replaced."""
    if not phone:
        return ""
    digits = [c for c in phone if c.isdigit()]
    if len(digits) <= 4:
        return "+" + "".join(digits)
    return "+" + "*" * (len(digits) - 4) + "".join(digits[-4:])


def mask_ip(address):
    """R109: IPv4 last number replaced by x; IPv6 first three groups then ::x."""
    if not address:
        return ""
    if ":" in address:
        groups = [g for g in address.split(":") if g][:3]
        return ":".join(groups) + "::x"
    parts = address.split(".")
    return ".".join(parts[:-1] + ["x"])
