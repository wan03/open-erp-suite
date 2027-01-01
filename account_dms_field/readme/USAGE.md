To give invoices a folder:

1. In _Documents > Configuration_, create a storage of type _Database_ or _File_ (a
   storage of type _Attachment_ cannot hold record folders).
2. Create an access group with the users who should see invoice files, with the rights
   they need (create, write, delete).
3. In _Documents > Configuration > Organizing > Embedded DMS templates_, create a
   template for the model _Journal Entry_, with that storage and that access group. Its
   folder, with the subfolders and files you put in it, is copied for each new invoice.
   Set a _Parent directory_ to keep every invoice's folder inside one folder.

From then on each new invoice, credit note or receipt gets its folder. On an invoice
created before the template, open the _Documents_ tab and click the button that creates
the folder.

The folder's name is set when the invoice is created, from the template's _Directory
format name_. By default it is the invoice's name at that time: "Draft Invoice" for a
draft, followed by the invoice's number in the database ("Draft Invoice #57") when a
folder next to it already has that name. Posting the invoice does not rename its folder.
A format such as `{{object.partner_id.name}} {{object.id}}` gives more telling names.
