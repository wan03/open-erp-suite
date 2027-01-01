# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Search DMS files by the text inside them (specs/office-tools-survey.md, T6).

Where the text comes from mirrors how `dms` reads a file's content
(`dms.file._compute_content`):

- a file kept in the filestore (storage "file") is an attachment of the file's
  `content_file` field: Community indexes it, its text is that attachment's
  `index_content`;
- a file kept in the database (storage "database") has no attachment: this
  module indexes it the same way, with `ir.attachment._index`, into
  `index_text`;
- a record's attachment shown as a file (storage "attachment") is indexed by
  Community: its text is that attachment's `index_content`.

Plain-text files are the exception (issue #309): Community keeps only their
ASCII characters, so this module reads them itself, in every storage, into
`index_text`, which comes first when present. Words are matched with and
without accents (see `text.py`).
"""

import re

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools import SQL, escape_psql
from odoo.tools.mimetypes import guess_mimetype

from .text import (
    ACCENTED,
    MARKS,
    PLAIN,
    decode_text,
    fold,
    fold_with_positions,
    is_text_file,
)

EXCERPT_RADIUS = 80


class DmsFile(models.Model):
    _inherit = "dms.file"

    index_text = fields.Text(
        string="Indexed Text",
        compute="_compute_index_text",
        store=True,
        readonly=True,
        prefetch=False,
        copy=False,
        help="Text read by this module: from a file kept in the database, and "
        "from plain-text files in any storage. Other files kept in the "
        "filestore or as attachments use the attachment's own index.",
    )
    index_state = fields.Selection(
        selection=[("indexed", "Indexed"), ("not_indexed", "Not indexed")],
        string="Text Search",
        compute="_compute_index_state",
        store=True,
        readonly=True,
        copy=False,
        help="Not indexed: no text could be read from the file (an image, a "
        "scan without a text layer, a damaged or protected document, or a "
        "type that cannot be read). A search by text cannot look into it, so "
        "it lists the file instead.",
    )
    content_search = fields.Char(
        string="Text in the file",
        compute="_compute_content_search",
        search="_search_content_search",
    )
    content_excerpt = fields.Char(
        string="Excerpt",
        compute="_compute_content_excerpt",
        help="The part of the file's text around the searched words.",
    )

    # Reading the text --------------------------------------------------------

    @api.depends(
        "content_binary",
        "content_file",
        "attachment_id",
        "attachment_id.checksum",
        "mimetype",
        "extension",
    )
    def _compute_index_text(self):
        Attachment = self.env["ir.attachment"]
        file_attachments = self.filtered("id")._get_content_file_attachments()
        for record in self:
            binary = record._without_bin_size().content_binary
            text_file = is_text_file(record.mimetype, record.extension)
            if binary:
                if text_file:
                    text = decode_text(binary)
                else:
                    text = Attachment._index(binary, guess_mimetype(binary))
            elif text_file:
                attachment = file_attachments.get(record.id) or (
                    record.sudo().attachment_id
                )
                text = decode_text(attachment.sudo().raw) if attachment else ""
            else:
                text = False
            record.index_text = text or False

    def _without_bin_size(self):
        """The web client reads binaries as sizes (`bin_size`): read the
        bytes."""
        return self.with_context(bin_size=False, bin_size_content_binary=False)

    @api.depends(
        "content_binary",
        "content_file",
        "index_text",
        "attachment_id",
        "attachment_id.index_content",
    )
    def _compute_index_state(self):
        texts = self._get_index_texts()
        for record in self:
            record.index_state = (
                "indexed" if (texts.get(record.id) or "").strip() else "not_indexed"
            )

    def _get_content_file_attachments(self):
        """The filestore attachments of `content_file`, by file id."""
        ids = [i for i in self.ids if i]
        if not ids:
            return {}
        attachments = (
            self.env["ir.attachment"]
            .sudo()
            .search(
                [
                    ("res_model", "=", self._name),
                    ("res_field", "=", "content_file"),
                    ("res_id", "in", ids),
                ]
            )
        )
        return {attachment.res_id: attachment for attachment in attachments}

    def _get_index_texts(self):
        """The indexed text of each file, by id, read with superuser rights.

        Callers MUST only pass files the user may read."""
        file_attachments = self._get_content_file_attachments()
        texts = {}
        for record in self.sudo():
            attachment = file_attachments.get(record.id)
            if record.index_text:
                texts[record.id] = record.index_text
            elif attachment:
                texts[record.id] = attachment.index_content or ""
            elif record.with_context(bin_size=True).content_binary:
                texts[record.id] = ""
            elif record.attachment_id:
                texts[record.id] = record.attachment_id.index_content or ""
            else:
                texts[record.id] = ""
        return texts

    # Searching -------------------------------------------------------------

    def _compute_content_search(self):
        self.content_search = False

    def _search_content_search(self, operator, value):
        """Files whose text contains `value`, with or without accents and
        in any case (issue #309). With the context key
        `dms_include_not_indexed` (the filter "Include not indexed"), also
        every file that could not be indexed, so that the search lists them
        instead of skipping them. `not ilike` is the framework's negation of
        this.

        Only ids come out of the query: the caller's search applies the DMS
        access rules on top, so files the user cannot open never come back.
        """
        if operator != "ilike" or not isinstance(value, str):
            return NotImplemented
        if not value.strip():
            return Domain.TRUE
        pattern = f"%{escape_psql(fold(value))}%"
        query = SQL(
            """
            SELECT file.id
              FROM dms_file AS file
              LEFT JOIN ir_attachment AS stored
                ON stored.res_model = 'dms.file'
               AND stored.res_field = 'content_file'
               AND stored.res_id = file.id
              LEFT JOIN ir_attachment AS linked
                ON linked.id = file.attachment_id
             WHERE translate(
                    COALESCE(
                        file.index_text,
                        CASE
                            WHEN stored.id IS NOT NULL THEN stored.index_content
                            WHEN file.content_binary IS NOT NULL THEN NULL
                            ELSE linked.index_content
                        END
                    ),
                    %s,
                    %s
                   ) ILIKE %s
            """,
            ACCENTED + MARKS,
            PLAIN,
            pattern,
        )
        self.env["dms.file"].flush_model(
            ["content_binary", "index_text", "attachment_id"]
        )
        self.env["ir.attachment"].flush_model(
            ["index_content", "res_model", "res_field", "res_id"]
        )
        self.env.cr.execute(query)
        ids = [row[0] for row in self.env.cr.fetchall()]
        domain = Domain("id", "in", ids)
        if self.env.context.get("dms_include_not_indexed"):
            domain |= Domain("index_state", "=", "not_indexed")
        return domain

    @api.model
    def get_not_indexed_count(self, domain):
        """How many files of a content search could not be read, counting
        only files the user may open (issue #309). False when `domain` does
        not search the files' text."""
        domain = Domain(domain)
        if not any(
            condition.field_expr == "content_search"
            for condition in domain.iter_conditions()
        ):
            return False
        return self.with_context(dms_include_not_indexed=True).search_count(
            domain & Domain("index_state", "=", "not_indexed")
        )

    @api.depends_context("dms_content_search")
    def _compute_content_excerpt(self):
        terms = self.env.context.get("dms_content_search")
        if isinstance(terms, list | tuple):
            terms = [t for t in terms if isinstance(t, str) and t.strip()]
        elif isinstance(terms, str) and terms.strip():
            terms = [terms]
        else:
            terms = []
        self.content_excerpt = False
        real = self.filtered("id")
        if not terms or not real:
            return
        # The excerpt reads the index with superuser rights: give it only to
        # the files this user may read.
        readable = real if self.env.su else real._filtered_access("read")
        texts = readable._get_index_texts()
        for record in readable:
            record.content_excerpt = self._make_excerpt(texts.get(record.id), terms)

    @api.model
    def _make_excerpt(self, text, terms):
        if not text:
            return False
        folded, positions = fold_with_positions(text)
        for term in terms:
            needle = fold(term.strip())
            match = needle and re.search(re.escape(needle), folded, re.IGNORECASE)
            if match:
                first = positions[match.start()]
                last = positions[match.end() - 1] + 1
                start = max(first - EXCERPT_RADIUS, 0)
                end = min(last + EXCERPT_RADIUS, len(text))
                excerpt = " ".join(text[start:end].split())
                prefix = "… " if start else ""
                suffix = " …" if end < len(text) else ""
                return f"{prefix}{excerpt}{suffix}"
        return False

    # Actions ---------------------------------------------------------------

    def action_reindex(self):
        """Read the text of the files again, for example after the PDF reader
        was installed. Needs the right to edit the files."""
        self.check_access("write")
        Attachment = self.env["ir.attachment"].sudo()
        file_attachments = self._get_content_file_attachments()
        for record in self.sudo():
            attachment = file_attachments.get(record.id) or (
                not record.with_context(bin_size=True).content_binary
                and record.attachment_id
            )
            if attachment:
                raw = attachment.raw or b""
                attachment.write(
                    {"index_content": Attachment._index(raw, attachment.mimetype)}
                )
        for name in ("index_text", "index_state"):
            self.env.add_to_compute(self._fields[name], self)
        self.flush_recordset(["index_text", "index_state"])
        return True
