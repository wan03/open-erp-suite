#!/usr/bin/env python3
# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Comprueba un paquete de evidencias de firma (formato
sign_oca_workflow.evidence/1) sin conexión y solo con la biblioteca estándar.

Uso:
    python3 verificar_evidencia.py evidencia.json [documento.pdf]

Recalcula el hash de cada evento y el último hash del registro y, si se indica un
PDF, compara su huella SHA-256 con la del documento firmado y la del original.
Termina con el código 0 si todo coincide y con 1 si algo no coincide.
"""

import hashlib
import json
import sys

FORMAT = "sign_oca_workflow.evidence/1"
GENESIS = "0" * 64
KEYS = (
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


def say(line):
    sys.stdout.write(line + "\n")


def canonical(event):
    """La forma canónica de un evento: JSON UTF-8 con claves ordenadas, sin
    espacios y sin escapar caracteres no ASCII."""
    values = {key: event.get(key) for key in KEYS}
    return json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def chain(previous, text):
    digest = hashlib.sha256()
    digest.update(previous.encode("ascii"))
    digest.update(b"\n")
    digest.update(text.encode("utf-8"))
    return digest.hexdigest()


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def check_events(package):
    previous = GENESIS
    for number, event in enumerate(package.get("events") or [], 1):
        expected = chain(previous, canonical(event))
        if (
            event.get("seq") != number
            or event.get("prev_hash") != previous
            or event.get("hash") != expected
        ):
            say(
                f"El evento {event.get('seq', number)} no coincide: el registro fue "
                "modificado a partir de ese evento."
            )
            return False, None
        say(f"Evento {number} ({event.get('type')}): correcto.")
        previous = event["hash"]
    return True, previous


def check_document(package, path):
    documents = package.get("documents") or {}
    found = file_sha256(path)
    say(f"Huella SHA-256 del archivo: {found}")
    if found == documents.get("final_sha256"):
        say("El archivo coincide con el documento firmado.")
        return True
    if found == documents.get("original_sha256"):
        say("El archivo coincide con el documento original, antes de las firmas.")
        return True
    say(
        "El archivo no coincide con el documento firmado ni con el original. "
        "Compruebe que es el archivo recibido por correo, sin abrirlo y guardarlo "
        "de nuevo."
    )
    return False


def main(argv):
    if len(argv) not in (2, 3):
        say("Uso: python3 verificar_evidencia.py evidencia.json [documento.pdf]")
        return 2
    with open(argv[1], encoding="utf-8") as handle:
        package = json.load(handle)
    if package.get("format") != FORMAT:
        say(f"Formato desconocido: {package.get('format')!r}; se esperaba {FORMAT}.")
        return 1
    request = package.get("request") or {}
    say(f"Solicitud {request.get('reference')} de {request.get('company')}")
    ok, head = check_events(package)
    if ok:
        if head == package.get("chain_head"):
            say(f"Último hash del registro: {head} (coincide).")
        else:
            say(
                "El último hash del registro no coincide con el indicado en el paquete."
            )
            ok = False
    if len(argv) == 3:
        ok = check_document(package, argv[2]) and ok
    say("Resultado: todo coincide." if ok else "Resultado: hay diferencias.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
