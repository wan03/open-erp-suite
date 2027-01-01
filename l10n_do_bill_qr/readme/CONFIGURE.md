An accounting manager turns on "Read the QR code of printed e-CF" in the settings of
vendor bill reading. It needs "Read vendor bills from PDF files" on; turning that one
off turns this one off too.

To also find QR codes drawn as vector graphics in PDF files, install the optional Python
package `pypdfium2` on the server. It is not part of the distribution (its bundled
licences have not been reviewed yet); without it, those codes are reported as not
searched.

Community shrinks uploaded PNG and JPEG images to at most 1920 pixels a side when it
stores them (system parameter `base.image_autoresize_max_px`), before they are read;
set it to `0` to keep photos as they were sent.
