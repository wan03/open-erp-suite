Finds the QR code that DGII requires on the printed representation of an e-CF, in
suppliers' PDF files and in photos, and tells whether it is DGII's own verification
code. Everything runs on the company's own server: no file, code or address is sent
anywhere, and a QR code is never opened.

It adds to the reading of vendor bills (`l10n_do_bill_pdf_text`) a second switch, "Read
the QR code of printed e-CF". With it on:

- photos of printed e-CF are read like PDF files, from their QR code only;
- DGII's code gives the supplier and buyer RNC, the e-NCF, the issue date, the total,
  the security code and the signature time, with high confidence, ahead of the printed
  text; a printed value that disagrees is kept beside it and raises an error until a
  person confirms the value;
- QR codes for different e-NCF in one file, and codes that are not DGII's, are
  reported; a code of DGII's test environments refuses the file: it is not a fiscal
  document.

How the code is searched:

- **In a PDF**: every embedded image of at least 100 × 100 pixels on the pages read is
  decoded, in page order. When none of them is DGII's code and the optional renderer
  `pypdfium2` is installed, the first and last pages are drawn at 200 dpi and searched
  too, which finds QR codes drawn as vector graphics. Without `pypdfium2` the result
  says that drawn codes were not searched.
- **In a photo** (JPEG, PNG or WebP, recognised by its first bytes): the whole image,
  then the image in grayscale with auto-contrast.
- **DGII's code**: an `https` address on `ecf.dgii.gov.do` or `fc.dgii.gov.do`, in the
  production or a test environment, with exactly the parameters of the full or the
  short form and valid values (RNC, e-NCF, dates, amount, security code). Any other
  text is not recognised; it can be listed, escaped and cut to 300 characters, and is
  never used.
- **Untrusted files**: a photo larger than the pixel limit is refused before its pixels
  are decoded; embedded images larger than the limit are skipped; truncated and
  malformed files are reported as unreadable.
- The search runs in the reading's child process, with its limits, and opens no file
  and no socket.
