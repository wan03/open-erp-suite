To search files by their text:

1. Open _Documents > Files_.
2. Type words in the search bar and pick _Search Text in the file for: ..._. A file
   matches when its text contains what you typed, in that order. Upper and lower case,
   and accents, do not matter.
3. The results show the matching files, with a piece of their text around the words in
   the list view. Above the results, a line says how many of the files you may open
   could not be read: the search cannot look inside them. Add the filter _Include not
   indexed_ to list them too, marked _Not indexed_.

The filters _Indexed files_ and _Not indexed_ also work without a text search. Use _Not
indexed_ to find the files a search cannot look into.

If a file was saved before its text could be read, for example before `pdfminer.six` was
installed, open it and click _Read the text again_. To do this for many files at once,
select them in the list and use the action of the same name. You need the right to edit
those files.

Known limits:

- A plain-text file that is neither UTF-8 nor Windows-1252 is read as Latin-1; letters
  outside it may show wrongly. Files saved before this version keep Odoo's index, which
  holds only ASCII characters: use _Read the text again_ on them.
- Scans and photos have no text layer, so they stay _Not indexed_ until a text layer is
  added (survey item T8).
- When the module is installed, every existing file kept in the database is read once.
  On a large store this takes time.
