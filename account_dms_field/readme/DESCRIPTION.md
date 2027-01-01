This module adds a _Documents_ tab to customer and vendor invoices, credit notes and
receipts. The tab shows the invoice's folder of the document management system (OCA
`dms`, through `dms_field`): its files and subfolders, which can be previewed,
downloaded, added, renamed and deleted from the invoice.

Who sees what follows the rules of `dms_field`:

- a user sees an invoice's folder only if they may open the invoice and are in one of
  the folder's access groups;
- someone who may not open the invoice never sees its files, its folder, the folder's
  name or how many files it holds, in any screen of the document app or by a direct
  call; the access group made for the invoice, which carries its name, is hidden from
  them too;
- a posted invoice's folder still takes files;
- a cancelled invoice keeps its folder; a deleted draft keeps its folder and files,
  which only DMS managers of the folder's access groups still see.

Journal entries that are not invoices get no folder and no tab.
