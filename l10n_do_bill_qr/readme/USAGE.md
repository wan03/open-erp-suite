Nothing to do on screen yet: this step adds the functions that the bill reading will
use. From code:

```python
from odoo.addons.l10n_do_bill_qr.tools import qr

result = qr.find_in_pdf(pdf_bytes, max_pages=20, max_megapixels=40)
for code in result["codes"]:
    values = qr.parse_dgii_qr(code["text"])
    if values is None:
        listed = qr.shown_text(code["text"])  # not DGII's: list it, never use it
    elif values.is_test_environment:
        ...  # a document of DGII's test environments is not a fiscal one
```

`qr.find_in_image(image_bytes, max_megapixels=40)` does the same for a JPEG, PNG or WebP
photo. Both raise `qr.TooLarge` or `qr.Unreadable` for files they cannot search.
