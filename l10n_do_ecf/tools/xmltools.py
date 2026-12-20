"""XML helpers for DGII documents: formatting, XSD order, building and serialising.

Spec references: R22-R27 and R40 of specs/l10n_do_ecf.md.
"""

import copy
import functools
import os
import re

from lxml import etree

from odoo.tools import file_path, float_repr, float_round

from ..const import XSD_FILES

XS_NS = "http://www.w3.org/2001/XMLSchema"
XML_DECLARATION = b'<?xml version="1.0" encoding="utf-8"?>'

# Characters that XML 1.0 does not allow at all.
_ILLEGAL_XML_CHARS = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")
PHONE_RE = re.compile(r"^\d{3}-\d{3}-\d{4}$")


# ---------------------------------------------------------------------------
# Value formatting (R25-R27)
# ---------------------------------------------------------------------------


def fmt_amount(value):
    """R26: two decimals, dot separator, half-up rounding."""
    return float_repr(float_round(value or 0.0, precision_digits=2), 2)


def fmt_price(value):
    """R26: unit prices with two to four decimals."""
    text = float_repr(float_round(value or 0.0, precision_digits=4), 4)
    integer, decimals = text.split(".")
    decimals = decimals.rstrip("0").ljust(2, "0")
    return f"{integer}.{decimals}"


def fmt_rate(value):
    """R26: TipoCambio with exactly four decimals."""
    return float_repr(float_round(value, precision_digits=4), 4)


def fmt_quantity(value):
    """R26: quantities with two decimals, rounded half-up."""
    return float_repr(float_round(value, precision_digits=2), 2)


def fmt_percent(value):
    """Percentages and tax rates (Decimal5D1or2): integer when exact."""
    rounded = float_round(value, precision_digits=2)
    if rounded == int(rounded):
        return str(int(rounded))
    return float_repr(rounded, 2)


def fmt_date(value):
    """R27: dd-MM-yyyy."""
    return value.strftime("%d-%m-%Y") if value else None


def fmt_datetime(value):
    """R27: dd-MM-yyyy HH:mm:ss (the caller converts to Dominican time)."""
    return value.strftime("%d-%m-%Y %H:%M:%S") if value else None


def clean_text(value, max_length):
    """R25: drop illegal characters, cut to the maximum length, strip spaces."""
    if not value:
        return None
    text = _ILLEGAL_XML_CHARS.sub("", str(value)).strip()
    text = text[:max_length].rstrip()
    return text or None


def first_line(value):
    return (value or "").strip().split("\n")[0].strip()


def clean_phone(value):
    """R25: phones are written 999-999-9999, or left out."""
    digits = re.sub(r"\D", "", value or "")
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) != 10:
        return None
    return f"{digits[:3]}-{digits[3:6]}-{digits[6:]}"


def clean_email(value, key="31"):
    """R25: e-mails that do not fit DGII's `CorreoValidationType` are left out.

    The type's pattern is an XML Schema regular expression, whose `\\w` is not
    Python's: it excludes punctuation such as `_` (issue #159). The value is
    therefore checked by libxml2, which also validates the whole document (R22),
    against the type as the XSD of `key` declares it (pattern and 80 characters).
    """
    value = (value or "").strip()
    if not value or not matches_simple_type(value, key, "CorreoValidationType"):
        return None
    return value


def clean_pattern_text(value, max_length, forbidden=r"[^\s\w]"):
    """R25: remove the characters a pattern forbids, then cut (TerminoPago)."""
    text = re.sub(forbidden, "", value or "")
    return clean_text(text, max_length)


def only_digits(value):
    return re.sub(r"\D", "", value or "")


# ---------------------------------------------------------------------------
# XSD access
# ---------------------------------------------------------------------------


def xsd_path(key):
    """Path of the shipped XSD: the patched copy when there is one (R22, Q3)."""
    name = XSD_FILES[key]
    for folder in ("patched", "dgii"):
        relative = os.path.join("l10n_do_ecf", "data", "xsd", folder, name)
        try:
            return file_path(relative)
        except FileNotFoundError:
            continue
    raise FileNotFoundError(name)


@functools.cache
def get_schema(key):
    with open(xsd_path(key), "rb") as xsd_file:
        return etree.XMLSchema(etree.parse(xsd_file))


def validate(root, key):
    """Validate an element tree against the shipped XSD; returns a list of errors."""
    schema = get_schema(key)
    if schema.validate(root):
        return []
    return [f"{error.path}: {error.message}" for error in schema.error_log]


@functools.cache
def _simple_type_schema(key, type_name):
    """A schema with one element `v` of the simple type `type_name` copied from
    the shipped XSD of `key`, to check single values the way R22 does."""
    with open(xsd_path(key), "rb") as xsd_file:
        source = etree.parse(xsd_file).getroot()
    simple_type = source.find(f"{{{XS_NS}}}simpleType[@name='{type_name}']")
    if simple_type is None:
        raise KeyError(f"{type_name} is not in the XSD of {key}")
    schema = etree.Element(f"{{{XS_NS}}}schema", nsmap={"xs": XS_NS})
    schema.append(copy.deepcopy(simple_type))
    etree.SubElement(schema, f"{{{XS_NS}}}element", name="v", type=type_name)
    return etree.XMLSchema(schema)


def matches_simple_type(value, key, type_name):
    """Whether `value` is valid for the simple type `type_name` of the XSD of `key`."""
    element = etree.Element("v")
    try:
        element.text = value
    except ValueError:  # characters that XML cannot hold
        return False
    return _simple_type_schema(key, type_name).validate(element)


@functools.cache
def get_xsd_order(key):
    """Return (root name, nested dict of child names in xs:sequence order)."""
    with open(xsd_path(key), "rb") as xsd_file:
        doc = etree.parse(xsd_file)
    ns = {"xs": XS_NS}
    named_types = {
        node.get("name"): node for node in doc.getroot().findall("xs:complexType", ns)
    }

    def walk(element):
        complex_type = element.find("xs:complexType", ns)
        if complex_type is None:
            complex_type = named_types.get(element.get("type"))
        if complex_type is None:
            return None
        children = {}
        sequence = complex_type.find("xs:sequence", ns)
        if sequence is not None:
            for child in sequence.findall("xs:element", ns):
                children[child.get("name")] = walk(child)
        return children

    root = doc.getroot().find("xs:element", ns)
    return root.get("name"), walk(root)


@functools.cache
def get_enumeration(key, type_name):
    """Values of a named simple type's enumeration (e.g. ProvinciaMunicipioType)."""
    with open(xsd_path(key), "rb") as xsd_file:
        doc = etree.parse(xsd_file)
    ns = {"xs": XS_NS}
    for simple in doc.getroot().iter(f"{{{XS_NS}}}simpleType"):
        if simple.get("name") == type_name:
            return frozenset(
                node.get("value") for node in simple.iterfind(".//xs:enumeration", ns)
            )
    return frozenset()


# ---------------------------------------------------------------------------
# Building (R22-R24)
# ---------------------------------------------------------------------------


def _is_empty(value):
    return value is None or value is False or value == "" or value == {} or value == []


def _build(name, value, order):
    element = etree.Element(name)
    if isinstance(value, dict):
        for child_name, child_order in (order or {}).items():
            child_value = value.get(child_name)
            items = child_value if isinstance(child_value, list) else [child_value]
            for item in items:
                if _is_empty(item):
                    continue
                child = _build(child_name, item, child_order)
                if child is not None:
                    element.append(child)
        if not len(element):
            return None
    else:
        element.text = str(value)
    return element


def build_document(key, values):
    """Build an element tree in the order of the XSD named by `key`.

    `values` is a nested dict keyed by element names. Elements that do not exist
    in the type's XSD are left out (R23: never write an element marked 0), and
    so are empty values and empty groups (R24).
    """
    root_name, order = get_xsd_order(key)
    root = _build(root_name, values, order)
    if root is None:
        root = etree.Element(root_name)
    return root


# ---------------------------------------------------------------------------
# Serialising (R25, R40)
# ---------------------------------------------------------------------------


def _escape(text, attribute=False):
    text = (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
        .replace("\r", "&#13;")
    )
    if attribute:
        text = text.replace("\n", "&#10;").replace("\t", "&#9;")
    return text


def _attribute_name(key, nsmap):
    qname = etree.QName(key)
    if not qname.namespace:
        return qname.localname
    for prefix, uri in nsmap.items():
        if uri == qname.namespace and prefix:
            return f"{prefix}:{qname.localname}"
    raise ValueError(f"No prefix declared for {qname.namespace}")


def _serialize(element, parent_nsmap, out):
    localname = etree.QName(element).localname
    tag = f"{element.prefix}:{localname}" if element.prefix else localname
    attributes = [
        (f"xmlns:{prefix}" if prefix else "xmlns", uri)
        for prefix, uri in element.nsmap.items()
        if parent_nsmap.get(prefix) != uri
    ]
    attributes += [
        (_attribute_name(key, element.nsmap), value)
        for key, value in element.attrib.items()
    ]
    out.append(f"<{tag}")
    for name, value in attributes:
        out.append(f' {name}="{_escape(value, attribute=True)}"')
    out.append(">")
    if element.text:
        out.append(_escape(element.text))
    for child in element:
        if isinstance(child.tag, str):
            _serialize(child, element.nsmap, out)
            if child.tail:
                out.append(_escape(child.tail))
    out.append(f"</{tag}>")


def serialize(root):
    """Compact UTF-8 serialisation with the exact declaration of R40.

    Every `"`, `'`, `<`, `>` and `&` in text is written as a predefined entity (R25).
    """
    out = []
    _serialize(root, {}, out)
    return XML_DECLARATION + "".join(out).encode("utf-8")


def strip_insignificant(root):
    """R40: remove whitespace-only text nodes and every comment or PI."""
    for node in list(root.iter(etree.Comment, etree.ProcessingInstruction)):
        parent = node.getparent()
        if parent is not None:
            if node.tail and node.tail.strip():
                previous = node.getprevious()
                if previous is not None:
                    previous.tail = (previous.tail or "") + node.tail
                else:
                    parent.text = (parent.text or "") + node.tail
            parent.remove(node)
    for element in root.iter():
        if element.text is not None and not element.text.strip():
            element.text = None
        if element.tail is not None and not element.tail.strip():
            element.tail = None
    return root


def element_values(element):
    """Inverse of build_document: nested dict of an element (lists for repeats)."""
    if element is None:
        return None
    children = [child for child in element if isinstance(child.tag, str)]
    if not children:
        return element.text
    values = {}
    for child in children:
        value = element_values(child)
        if child.tag in values:
            if not isinstance(values[child.tag], list):
                values[child.tag] = [values[child.tag]]
            values[child.tag].append(value)
        else:
            values[child.tag] = value
    return values


def parse(data):
    """Parse bytes from a third party without resolving entities or the network.

    DGII's documents never carry a DOCTYPE; one is refused (issue #11: an entity
    declaration made the XSD validation crash instead of refusing the document)."""
    parser = etree.XMLParser(
        resolve_entities=False, no_network=True, remove_comments=False, huge_tree=False
    )
    if isinstance(data, str):
        data = data.encode("utf-8")
    root = etree.fromstring(data, parser=parser)
    if root.getroottree().docinfo.doctype:
        raise etree.XMLSyntaxError("A DOCTYPE is not accepted", 0, 1, 1)
    return root
