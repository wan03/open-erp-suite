To search files by their text:

1. Open _Documents > Files_.
2. Type words in the search bar and pick _Search Text in the file for: ..._. A file
   matches when its text contains what you typed, in that order. Upper and lower case do
   not matter.
3. The results show the matching files, with a piece of their text around the words in
   the list view. They also show the files that could not be read, marked _Not indexed_.
   Add the filter _Indexed files_ to hide those.

The filters _Indexed files_ and _Not indexed_ also work without a text search. Use _Not
indexed_ to find the files a search cannot look into.

If a file was saved before its text could be read, for example before `pdfminer.six` was
installed, open it and click _Read the text again_. To do this for many files at once,
select them in the list and use the action of the same name. You need the right to edit
those files.

Known limits:

- Plain-text files are indexed by Odoo's own reader, which keeps only ASCII characters.
  Words with accents are found in PDF and office files, not in plain-text files.
- Scans and photos have no text layer, so they stay _Not indexed_ until a text layer is
  added (survey item T8).
- When the module is installed, every existing file kept in the database is read once.
  On a large store this takes time.
