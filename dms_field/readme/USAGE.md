1. Go to the form view of an existing partner and click on the "Documents" tab icon, a
   hierarchy of folders and files linked to that record will be created.
2. Create a new partner. A hierarchy of folders and files linked to that record will be
   created.

Who sees a record's folder: a user who may open the record and who is in one of the
folder's access groups. Users who cannot open the record see none of its folders or
files, anywhere. When the record is deleted its folder and files stay, visible only to
DMS managers in the folder's groups. The access group made for a record, which carries
the record's name, is shown to the same users as the record's folder. When two contacts
are merged, the folders of the merged contact go to the contact that stays.

A record's folder is named from the template's _Directory format name_ (the record's
name by default), with a "-" for each "/"; when a folder next to it already has that
name, the record's number in the database is added ("Juan Pérez #57"). When the record
is renamed, its folder takes the new name, wherever someone moved it, as long as it
still has the name it was given from the record. A folder someone renamed keeps the name
they gave it. Only folders made from this version on follow their record's name. Models
may say when a record's name is final: an invoice's folder takes its name when the
invoice is posted (module `account_dms_field`).
