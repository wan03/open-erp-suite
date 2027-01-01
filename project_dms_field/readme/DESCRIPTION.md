This module adds a _Documents_ tab to the project form. The tab shows the project's
folder of the document management system (OCA `dms`, through `dms_field`): its files
and subfolders, which can be previewed, downloaded, added, renamed and deleted from the
project.

Who sees what follows the rules of `dms_field`:

- a user sees a project's folder only if they may open the project and are in one of
  the folder's access groups;
- someone who may not open the project (for example a project open to its invited users
  only) never sees its files, its folder, the folder's name or how many files it holds,
  in any screen of the document app or by a direct call; the access group made for the
  project, which carries its name, is hidden from them too;
- an archived or renamed project keeps its folder; a deleted project keeps its folder
  and files, which only DMS managers of the folder's access groups still see.
