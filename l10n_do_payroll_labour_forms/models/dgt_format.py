# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Appendix E of specs/l10n_do_payroll_filings.md: the columns of the Ministry
of Labour's lists, how their values are written, and the two files a list is
kept as (XLSX and PDF)."""

import io

import xlsxwriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from odoo.addons.l10n_do_payroll_tss.models import tss_format as fmt

DGT_KINDS = ("DGT3", "DGT4", "DGT5")
# R83: the order of the rows of a day, and of the items of a change.
CHANGE_ORDER = ("ingreso", "modificacion", "salida")
CHANGED_ITEM_ORDER = ("salario", "ocupacion", "turno", "traslado")
# The printed table: its font size, and the space a cell adds around its text
# (reportlab's default padding, 6 points on each side, and the grid).
FONT_SIZE = 5.5
CELL_PADDING = 13


def e1_columns(env):
    """E.1: DGT-3, in the order of the Ministry's guide."""
    return [
        ("novelty", env._("Type of novelty")),
        ("id_type", env._("Document type")),
        ("id_number", env._("Document number")),
        ("worker_name", env._("Name")),
        ("nationality", env._("Nationality")),
        ("sex", env._("Sex")),
        ("education", env._("Education level")),
        ("disability", env._("Disability")),
        ("wage", env._("Salary")),
        ("service_start", env._("Start date")),
        ("occupation_code", env._("Occupation")),
        ("occupation_name", env._("Occupation description")),
        ("vacation_from", env._("Vacation from")),
        ("vacation_to", env._("Vacation to")),
        ("shift_code", env._("Shift ID")),
        ("establishment_code", env._("Establishment ID")),
    ]


def columns(env, kind):
    """The columns of a list of ``kind``: (line field, header)."""
    if kind == "DGT3":
        return e1_columns(env)
    if kind == "DGT4":
        return e1_columns(env) + [
            ("change_type", env._("Type of change")),
            ("date_move", env._("Date of the change")),
            ("changed_item", env._("Item that changes")),
            ("old_value", env._("Old value")),
            ("new_value", env._("New value")),
        ]
    return [
        ("id_type", env._("Document type")),
        ("id_number", env._("Document number")),
        ("worker_name", env._("Name")),
        ("nationality", env._("Nationality")),
        ("sex", env._("Sex")),
        ("occupation_code", env._("Occupation")),
        ("occupation_name", env._("Occupation description")),
        ("wage", env._("Salary")),
        ("date_from", env._("From")),
        ("date_to", env._("To")),
        ("establishment_code", env._("Establishment ID")),
    ]


def salary(value):
    """E.1: whole pesos without separators when there are no cents
    (``60000``), else with a point and two decimals (``27489.60``)."""
    amount = fmt.money(value)
    if amount == amount.to_integral_value():
        return str(int(amount))
    return f"{amount:.2f}"


def has_cents(value):
    amount = fmt.money(value)
    return amount != amount.to_integral_value()


def day(value):
    """DD/MM/AAAA, or empty."""
    return fmt.human_date(value) if value else ""


def xlsx_bytes(title, heading, headers, rows):
    """The list as a spreadsheet: the heading lines, then one row of headers
    and the rows, every value as text (to paste in the portal as it is)."""
    buffer = io.BytesIO()
    book = xlsxwriter.Workbook(buffer, {"in_memory": True})
    sheet = book.add_worksheet(title[:31])
    bold = book.add_format({"bold": True})
    text = book.add_format({"num_format": "@"})
    row_number = 0
    for line in heading:
        sheet.write_string(row_number, 0, line, bold if row_number == 0 else None)
        row_number += 1
    row_number += 1
    for column, header in enumerate(headers):
        sheet.write_string(row_number, column, header, bold)
        sheet.set_column(column, column, max(12, len(header) + 2))
    for values in rows:
        row_number += 1
        for column, value in enumerate(values):
            sheet.write_string(row_number, column, value or "", text)
    book.close()
    return buffer.getvalue()


def column_widths(total, headers, rows, size):
    """Widths in proportion to the longest word of each column, measured in
    the fonts of the table, so that no header and no value is split when the
    page is wide enough."""

    def widest(texts, font):
        words = [word for text in texts for word in (text or "").split()]
        return max((stringWidth(word, font, size) for word in words), default=0)

    needs = [
        max(
            widest([header], "Helvetica-Bold"),
            widest([values[index] for values in rows], "Helvetica"),
        )
        + CELL_PADDING
        for index, header in enumerate(headers)
    ]
    scale = total / sum(needs)
    return [need * scale for need in needs]


def pdf_bytes(title, heading, headers, rows):
    """The list as a printable PDF, landscape A4. ``invariant`` keeps the
    bytes the same for the same list."""
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=8 * mm,
        rightMargin=8 * mm,
        topMargin=10 * mm,
        bottomMargin=10 * mm,
        title=title,
        invariant=1,
    )
    styles = getSampleStyleSheet()
    cell = styles["BodyText"].clone(
        "dgt_cell", fontSize=FONT_SIZE, leading=FONT_SIZE + 1
    )
    head = cell.clone("dgt_head", fontName="Helvetica-Bold")

    def paragraph(value, style):
        escaped = (value or "").replace("&", "&amp;").replace("<", "&lt;")
        return Paragraph(escaped.replace(">", "&gt;"), style)

    story = [paragraph(heading[0], styles["Heading2"])]
    story += [paragraph(line, styles["BodyText"]) for line in heading[1:]]
    story.append(Spacer(1, 4 * mm))
    data = [[paragraph(header, head) for header in headers]]
    data += [[paragraph(value, cell) for value in values] for values in rows]
    widths = column_widths(document.width, headers, rows, FONT_SIZE)
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    story.append(table)
    document.build(story)
    return buffer.getvalue()
