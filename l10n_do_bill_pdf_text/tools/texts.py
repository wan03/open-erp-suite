"""User-visible texts of the spec's texts tables, rendered in the reader's
language.

Source strings are English (our wording); `i18n/es.po` holds the required
Spanish. Readings, values and checks keep only codes and the values of the
placeholders, so that every reader sees them in their own language.
"""

from datetime import date, datetime


def amount(value):
    """Amounts in messages: two decimals, comma thousands (R45)."""
    try:
        return f"{float(value):,.2f}"
    except (TypeError, ValueError):
        return str(value or "")


def day(value):
    """Dates in messages: dd/mm/yyyy."""
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, str) and len(value) == 10 and value[4] == "-":
        return f"{value[8:10]}/{value[5:7]}/{value[0:4]}"
    return str(value or "")


def rate(value):
    """An ITBIS rate as the texts write it: 18, 16, 7.5."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value or "")
    return str(int(number)) if number == int(number) else f"{number:g}"


def size(value):
    try:
        value = int(value)
    except (TypeError, ValueError):
        return str(value or "")
    mib = 1024 * 1024
    if value and value % mib == 0:
        return f"{value // mib} MiB"
    if value >= 1000000:
        return f"{value / 1000000:g} MP"
    return str(value)


def value_label(env, key):
    """Values table: the label of a value key."""
    if key.startswith("taxable_"):
        return env._("Taxable at %(rate)s %%", rate=key.split("_", 1)[1])
    if key.startswith("itbis_"):
        return env._("ITBIS at %(rate)s %%", rate=key.split("_", 1)[1])
    labels = {
        "supplier_rnc": lambda: env._("Supplier RNC"),
        "supplier_name": lambda: env._("Supplier name"),
        "buyer_rnc": lambda: env._("Buyer RNC"),
        "fiscal_number": lambda: env._("NCF or e-NCF"),
        "modified_fiscal_number": lambda: env._("Modified NCF"),
        "invoice_date": lambda: env._("Issue date"),
        "ncf_expiry": lambda: env._("Sequence expiry date"),
        "due_date": lambda: env._("Payment due date"),
        "currency": lambda: env._("Currency"),
        "exempt": lambda: env._("Exempt"),
        "tip": lambda: env._("Legal tip"),
        "other_taxes": lambda: env._("Other taxes and charges"),
        "total": lambda: env._("Total"),
        "purchase_kind": lambda: env._("Goods or services"),
        "security_code": lambda: env._("Security code"),
        "signature_time": lambda: env._("Digital signature time"),
    }
    return labels[key]() if key in labels else key


def formula(env, params):
    """R27: the formula of a computed value."""
    code = params.get("formula")
    if code == "split":
        return env._(
            "%(itbis)s = %(rate)s %% of %(base)s",
            itbis=amount(params.get("itbis")),
            rate=rate(params.get("rate")),
            base=amount(params.get("base")),
        )
    if code == "difference":
        return env._(
            "%(total)s minus the other amounts", total=amount(params.get("total"))
        )
    if code == "sum":
        return env._("sum of the amounts")
    return ""


def source_detail(env, code, params):
    """Texts table "Source details"."""
    params = dict(params or {})
    if code == "text":
        return env._(
            "Page %(page)s, line %(line)s: «%(text)s»",
            page=params.get("page", ""),
            line=params.get("line", ""),
            text=params.get("text", ""),
        )
    if code == "layout":
        return env._(
            "Layout «%(layout)s», rule for %(field)s",
            layout=params.get("layout", ""),
            field=value_label(env, params.get("key", "")),
        )
    if code == "qr_page":
        return env._("QR code on page %(page)s", page=params.get("page", ""))
    if code == "qr_photo":
        return env._("QR code in the photo")
    if code == "computed":
        return env._("Calculated: %(formula)s", formula=formula(env, params))
    if code == "registry":
        return env._("DGII taxpayer list of %(date)s", date=day(params.get("date")))
    if code == "partner":
        return env._(
            "Contact %(partner)s with RNC %(rnc)s",
            partner=params.get("partner", ""),
            rnc=params.get("rnc", ""),
        )
    if code == "user":
        return env._(
            "%(user)s, %(time)s", user=params.get("user", ""), time=params.get("time")
        )
    if code == "default":
        return env._("Company setting")
    if code == "xml":
        return env._("Received e-CF %(encf)s", encf=params.get("encf", ""))
    return ""


def setting_name(env, key):
    """The names of the legal settings (texts "P1 name" ... and S1)."""
    names = {
        "p1_printout": lambda: env._("e-CF printouts whose XML has not arrived"),
        "p2_expired": lambda: env._("NCF issued after its sequence expired"),
        "p3_check_record": lambda: env._(
            "Record of the DGII validity check (series B and older NCF)"
        ),
        "type32": lambda: env._("Consumer invoices (B02 and type 32)"),
    }
    return names[key]() if key in names else key


def figures(env, rows):
    """bill_differs: each figure with both values."""
    names = {
        "untaxed": lambda: env._("Untaxed amount"),
        "tax": lambda: env._("Taxes"),
        "total": lambda: env._("Total"),
    }
    return "; ".join(
        env._(
            "%(figure)s: bill %(bill)s, document %(document)s",
            figure=names[figure](),
            bill=amount(bill),
            document=amount(document),
        )
        for figure, bill, document in rows
    )


def bill_names(env, ids):
    """Bills named in a check, as the reader sees them."""
    moves = env["account.move"].sudo().browse(ids or []).exists()
    return ", ".join(moves.mapped("display_name"))


def documents(env, params):
    """duplicate_found: the bills, and the received e-CF without a bill."""
    names = [bill_names(env, params.get("bill_ids"))]
    names += [
        source_detail(env, "xml", {"encf": encf}) for encf in params.get("encfs") or []
    ]
    return ", ".join(name for name in names if name)


def xml_fields(env, rows):
    """pdf_differs_from_xml: each field with both values."""
    return "; ".join(
        env._(
            "%(field)s (PDF %(pdf)s; XML %(xml)s)",
            field=value_label(env, key),
            pdf=shown_value(key, pdf),
            xml=shown_value(key, xml),
        )
        for key, pdf, xml in rows
    )


def qr_fields(env, rows):
    """qr_text_mismatch: each field with the QR's and the text's values."""
    return "; ".join(
        env._(
            "%(field)s (QR %(qr)s; text %(text)s)",
            field=value_label(env, key),
            qr=shown_value(key, qr),
            text=shown_value(key, text),
        )
        for key, qr, text in rows
    )


def shown_value(key, value):
    """A canonical value as messages show it (dates dd/mm/yyyy, amounts with
    two decimals)."""
    if not value:
        return "-"
    if key in ("invoice_date", "ncf_expiry", "due_date"):
        return day(value)
    if key.startswith(("taxable_", "itbis_")) or key in (
        "exempt",
        "tip",
        "other_taxes",
        "total",
    ):
        return amount(value)
    return str(value)


def layout_error(env, captured, error):
    """layout_rule_failed's %(error)s: the text a rule captured and could not
    read, or the error of the expression."""
    if captured is not None:
        return env._("«%(text)s» is not a valid value for this field.", text=captured)
    return error or ""


def check_text(env, code, params=None):
    """Texts table "Checks and reasons": the message of a check or a reason."""
    params = dict(params or {})
    get = params.get
    texts = {
        "rnc_missing": lambda: env._(
            "The supplier's RNC was not found; choose the supplier."
        ),
        "rnc_check_digit": lambda: env._(
            "The RNC or cédula %(rnc)s has a wrong check digit.", rnc=get("rnc", "")
        ),
        "supplier_not_found": lambda: env._(
            "No contact has the RNC %(rnc)s.", rnc=get("rnc", "")
        ),
        "supplier_ambiguous": lambda: env._(
            "Several contacts have the RNC %(rnc)s: %(partners)s",
            rnc=get("rnc", ""),
            partners=get("partners", ""),
        ),
        "supplier_differs": lambda: env._(
            "The bill's supplier has RNC %(partner_rnc)s, but the document says "
            "%(rnc)s.",
            partner_rnc=get("partner_rnc", ""),
            rnc=get("rnc", ""),
        ),
        "own_document": lambda: env._(
            "The issuer is this company; its own documents are not read as vendor "
            "bills."
        ),
        "fiscal_number_missing": lambda: env._(
            "No NCF or e-NCF was found; this bill will not be reported in the 606 "
            "without one."
        ),
        "fiscal_number_invalid": lambda: env._(
            "%(number)s is not a valid NCF or e-NCF for purchases.",
            number=get("number", ""),
        ),
        "type_from_buyer": lambda: env._(
            "Fiscal type %(type)s is issued by the buyer itself, not by a supplier.",
            type=get("type", ""),
        ),
        "several_fiscal_numbers": lambda: env._(
            "The document shows several fiscal numbers: %(numbers)s. Check the one "
            "chosen.",
            numbers=", ".join(get("numbers") or []),
        ),
        "buyer_other": lambda: env._(
            "The document is addressed to RNC %(rnc)s, not to this company.",
            rnc=get("rnc", ""),
        ),
        "buyer_missing": lambda: env._(
            "A credit-fiscal document should show the buyer's RNC; none was found."
        ),
        "date_missing": lambda: env._("The issue date was not found."),
        "date_future": lambda: env._(
            "The issue date %(date)s is later than today.", date=day(get("date"))
        ),
        "ncf_expired": lambda: env._(
            "The NCF was issued on %(date)s, after its sequence expired on %(expiry)s.",
            date=day(get("date")),
            expiry=day(get("expiry")),
        ),
        "itbis_mismatch": lambda: env._(
            "ITBIS at %(rate)s %%: the document says %(itbis)s; %(rate)s %% of "
            "%(base)s is %(expected)s.",
            rate=rate(get("rate")),
            itbis=amount(get("itbis")),
            base=amount(get("base")),
            expected=amount(get("expected")),
        ),
        "itbis_rate_unknown": lambda: env._(
            "The ITBIS %(itbis)s does not match any rate on %(base)s; enter the "
            "amounts per rate.",
            itbis=amount(get("itbis")),
            base=amount(get("base")),
        ),
        "total_mismatch": lambda: env._(
            "The amounts add up to %(sum)s, but the document's total is %(total)s.",
            sum=amount(get("sum")),
            total=amount(get("total")),
        ),
        "tax_breakdown_missing": lambda: env._(
            "Only the total was found; enter the taxable, exempt and ITBIS amounts."
        ),
        "no_tax_breakdown": lambda: env._("Only the total was found."),
        "tip_present": lambda: env._(
            "The document has a legal tip of %(amount)s; add it with the legal tip "
            "tax.",
            amount=amount(get("amount")),
        ),
        "other_taxes_present": lambda: env._(
            "The document has other taxes or charges of %(amount)s; add them with "
            "their taxes.",
            amount=amount(get("amount")),
        ),
        "tax_unmapped": lambda: env._(
            "No purchase tax is set for this kind of amount; choose the tax on the "
            "line."
        ),
        "bill_differs": lambda: env._(
            "The bill does not match the document: %(figures)s",
            figures=figures(env, get("figures") or []),
        ),
        "currency_unknown": lambda: env._(
            "The currency %(currency)s is not active; the bill was left in pesos.",
            currency=get("currency", ""),
        ),
        "reference_not_found": lambda: env._(
            "The document modified by this note (%(number)s) was not found.",
            number=get("number", ""),
        ),
        "setting_needed": lambda: env._(
            'Choose the setting "%(setting)s" before posting.',
            setting=setting_name(env, get("setting", "")),
        ),
        "xml_missing": lambda: env._("The XML of this e-CF has not been received."),
        "possible_duplicate": lambda: env._(
            "Other bills have the fiscal number %(number)s: %(bills)s",
            number=get("number", ""),
            bills=bill_names(env, get("bill_ids")),
        ),
        "duplicate_found": lambda: env._(
            "This document is already booked: %(documents)s",
            documents=documents(env, params),
        ),
        "duplicate_several": lambda: env._(
            "Several bills already have %(number)s of this supplier: %(bills)s",
            number=get("number", ""),
            bills=bill_names(env, get("bill_ids")),
        ),
        "several_qr": lambda: env._(
            "The file has QR codes for different e-NCF: %(numbers)s.",
            numbers=", ".join(get("numbers") or []),
        ),
        "qr_not_dgii": lambda: env._(
            "A QR code was found, but it is not a DGII verification code; it was "
            "ignored."
        ),
        "qr_text_mismatch": lambda: env._(
            "The QR code and the printed text disagree: %(fields)s",
            fields=qr_fields(env, get("fields") or []),
        ),
        "qr_test_environment": lambda: env._(
            "The QR code belongs to a DGII test environment (%(env)s); this is not a "
            "fiscal document.",
            env=get("env", ""),
        ),
        "qr_drawn_not_searched": lambda: env._(
            "QR codes drawn as vector graphics were not searched (renderer not "
            "installed)."
        ),
        "pdf_differs_from_xml": lambda: env._(
            "The PDF and the received XML differ: %(fields)s. The XML's data are used.",
            fields=xml_fields(env, get("fields") or []),
        ),
        "security_code_differs": lambda: env._(
            "The security code of the PDF (%(pdf)s) differs from the XML's (%(xml)s).",
            pdf=get("pdf", ""),
            xml=get("xml", ""),
        ),
        "consumer_refused": lambda: env._(
            "The company chose not to book consumer invoices (B02 or type 32)."
        ),
        "dgii_check_failed": lambda: env._(
            'The last DGII check recorded "%(result)s".',
            result=dgii_result(env, get("result")),
        ),
        "encrypted": lambda: env._(
            "The PDF is password-protected and could not be read."
        ),
        "no_text": lambda: env._(
            "The file has no readable text (a scan or photo needs character "
            "recognition)."
        ),
        "pages_cut": lambda: env._(
            "Only the first %(pages)s pages were read.", pages=get("pages", "")
        ),
        "text_cut": lambda: env._(
            "The text was cut at %(chars)s characters.", chars=get("chars", "")
        ),
        "too_large": lambda: env._(
            "The file is larger than %(limit)s and was not read.",
            limit=size(get("limit")),
        ),
        "too_complex": lambda: env._(
            "Reading the file took too long or used too much memory."
        ),
        "unreadable_file": lambda: env._("The file could not be read."),
        "layout_rule_failed": lambda: env._(
            "The rule for %(field)s of layout «%(layout)s» failed: %(error)s",
            field=value_label(env, get("key", "")),
            layout=get("layout", ""),
            error=layout_error(env, get("captured"), get("error")),
        ),
    }
    return texts[code]() if code in texts else code


def dgii_result(env, result):
    results = {
        "valid": lambda: env._("Valid"),
        "not_valid": lambda: env._("Not valid"),
        "not_found": lambda: env._("Not found"),
    }
    return results[result]() if result in results else str(result or "")


def post_text(env, code, params=None):
    """Texts table "Posting refusals"."""
    params = dict(params or {})
    texts = {
        "post_not_confirmed": lambda: env._(
            "Confirm the values read from the document before posting."
        ),
        "post_setting": lambda: env._(
            'Choose the setting "%(setting)s" before posting.',
            setting=setting_name(env, params.get("setting", "")),
        ),
        "post_wait_xml": lambda: env._(
            "The company waits for the e-CF XML before posting; it has not been "
            "received."
        ),
        "post_needs_check": lambda: env._(
            "Record a valid check of this document on DGII's page before posting."
        ),
        "post_expired": lambda: env._(
            "The NCF was issued after its sequence expired; the company does not "
            "post such documents."
        ),
    }
    return texts[code]()


def line_label(env, kind, number, rate_value=None):
    """R41: the labels of the lines built from the values."""
    if kind == "taxable":
        return env._(
            "Taxable at %(rate)s %% – %(number)s", rate=rate(rate_value), number=number
        )
    if kind == "exempt":
        return env._("Exempt – %(number)s", number=number)
    return env._("Document total – %(number)s", number=number)
