"""User-visible texts of the spec's texts table, rendered in the reader's language.

The source strings are English; `i18n/es.po` holds the required Spanish. A line
keeps only its reason code and the values of the placeholders, so that every
reader sees the message in their own language (texts table, acceptance test 29).
"""


def _size(value):
    """A byte count as the texts write it (10 MiB, 25 MiB)."""
    try:
        value = int(value)
    except (TypeError, ValueError):
        return str(value or "")
    mib = 1024 * 1024
    if value and value % mib == 0:
        return f"{value // mib} MiB"
    return str(value)


def reason_text(env, code, params=None):
    """The message of a reason code or line state, in env's language."""
    params = dict(params or {})
    texts = {
        "too_large": lambda: env._(
            "The file is larger than %(limit)s and was not read.",
            limit=_size(params.get("limit")),
        ),
        "unsafe_xml": lambda: env._(
            "The XML contains a DOCTYPE declaration or entities, which are not "
            "accepted."
        ),
        "unreadable": lambda: env._("The issuer's RNC or the e-NCF could not be read."),
        "dgii_other_document": lambda: env._(
            "This is a DGII document (%(root)s), not an invoice.",
            root=params.get("root", ""),
        ),
        "own_document": lambda: env._(
            "The issuer is this company; its own e-CF are not imported as vendor bills."
        ),
        "type_not_received": lambda: env._(
            "Type %(type)s is issued by the buyer, not by a supplier.",
            type=params.get("type", ""),
        ),
        "buyer_missing": lambda: env._("The document does not state the buyer's RNC."),
        "buyer_other_company": lambda: _buyer_other_company(env, params),
        "buyer_unknown": lambda: env._(
            "The buyer (RNC %(rnc)s) is not this company.", rnc=params.get("rnc", "")
        ),
        "repeated": lambda: env._("The same file appears earlier in this import."),
        "already_received": lambda: env._(
            "This e-CF was already received; no other bill was created."
        ),
        "waiting_receipt": lambda: env._(
            "This same file reached the reception service and is waiting for its "
            "receipt there."
        ),
        "refused_before": lambda: env._(
            "The reception service already refused this same file: %(reason)s",
            reason=_receipt_reason(env, params.get("reason")),
        ),
        "duplicate_other_file": lambda: env._(
            "Another file with e-NCF %(encf)s of this supplier was already received.",
            encf=params.get("encf", ""),
        ),
        "duplicate_manual_bill": lambda: env._(
            "A bill entered by hand already has e-NCF %(encf)s of this supplier: "
            "%(bills)s",
            encf=params.get("encf", ""),
            bills=params.get("bills", ""),
        ),
        "specification": lambda: env._(
            "The document does not follow DGII's format: %(detail)s",
            detail=params.get("detail", ""),
        ),
        "signature": lambda: env._(
            "The digital signature is not valid: %(detail)s",
            detail=params.get("detail", ""),
        ),
        "dgii_rejected": lambda: env._(
            "DGII rejected this e-CF (%(answer)s); it has no tax validity.",
            answer=params.get("answer", ""),
        ),
        "type32_refused": lambda: env._(
            "The company chose not to import consumer invoices (type 32)."
        ),
        "zip_invalid": lambda: env._(
            "The ZIP file is damaged or uses a format that is not supported."
        ),
        "zip_nested": lambda: env._("A ZIP inside the ZIP is not opened."),
        "zip_encrypted": lambda: env._(
            "The file is encrypted inside the ZIP and cannot be read."
        ),
        "zip_too_many": lambda: env._("The ZIP holds more than 500 files."),
        "zip_too_large": lambda: env._(
            "The ZIP's content exceeds 100 MiB; this file was not read."
        ),
        "batch_limit": lambda: env._(
            "This import exceeds 500 files; this one was not processed."
        ),
        "daily_limit": lambda: env._(
            "The daily limit of files received by e-mail (%(limit)s) was reached.",
            limit=params.get("limit", ""),
        ),
        "queued": lambda: env._("Queued"),
        "waiting_setting": lambda: env._(
            "Waiting for a setting: %(setting)s",
            setting=setting_name(env, params.get("setting")),
        ),
        "imported": lambda: env._("Imported"),
        "passed_on": lambda: env._("Sent to the standard import"),
        "ignored": lambda: env._("Ignored (neither XML nor PDF)"),
        "failed": lambda: env._("The bill could not be created"),
    }
    text = texts.get(code)
    return text() if text else ""


def _buyer_other_company(env, params):
    """R18.3: the RNC always; the company's name and the hint only when the
    reader may see that company (never for e-mail)."""
    text = env._(
        "The buyer (RNC %(rnc)s) is another company of this database.",
        rnc=params.get("rnc", ""),
    )
    company_id = params.get("company_id")
    if company_id and params.get("show_company"):
        company = env["res.company"].sudo().browse(company_id).exists()
        if company and company in env.user.company_ids:
            text = "{} {}".format(
                text,
                env._("Upload it from a journal of %(company)s.", company=company.name),
            )
    return text


def _receipt_reason(env, code):
    """R19.3: the receipt's reason code (1-4) in words."""
    words = {
        "1": env._("specification error"),
        "2": env._("digital signature error"),
        "3": env._("duplicate submission"),
        "4": env._("the buyer's RNC does not correspond"),
    }
    return words.get(str(code or ""), str(code or ""))


def setting_name(env, key):
    names = {
        "type32": env._("Consumer invoices (type 32) from suppliers"),
        "currency_rate": env._("Exchange rate of e-CF in another currency"),
        "dgii_rejected": env._("e-CF rejected by DGII"),
    }
    return names.get(key, key or "")
