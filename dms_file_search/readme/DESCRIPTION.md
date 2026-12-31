This module lets users find files of the document management system (OCA `dms`) by the
text inside them. Example: "find the contract that mentions this service".

It covers the three storage types of `dms`:

- **Database**: this module extracts the file's text when the file is saved, with the
  same readers Odoo uses for attachments.
- **File** (filestore): the content is an attachment, and Odoo's `attachment_indexation`
  already indexes it. The search reads that index.
- **Attachment** (a record's attachments shown as files): the search reads Odoo's index
  of the record's attachment.

Odoo's readers handle PDF (with the `pdfminer.six` library), DOCX, XLSX, PPTX,
OpenDocument and plain-text files.

A search only returns files the user may open: the DMS access rules apply to the
results, to the counts and to the excerpt of text shown with each match.

Some files have no text that can be read: an image, a scan without a text layer, a
damaged or protected PDF, or an unsupported type. These files are marked "Not indexed".
A content search lists them next to the matches, so the user knows which files the
search could not look into.
