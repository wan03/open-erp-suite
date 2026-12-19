# Clean-room record: delivery_easypost_oca

- Spec: specs/oca-replacements.md @ 8268923e901dffc693eddda81c122ccb6a3fb494, section 6,
  rank P11 ("Port `delivery_easypost_oca` (delivery-carrier PR #1256)"), and issue #89.
  This is a port of an OCA module, not a module written from a behaviour spec.
- Spec sources: specs/\_sources/oca-replacements.md @
  ebc8a9d87fe9ea5694e8b6b88bd8e632fb0520af (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 479fa475-c49d-4a6d-80b8-d79a7e902e7f, 2026-11-30
- Implementation session(s): 60230ef5-7e14-46e2-86fe-b6f008534ccc, 2026-11-30 (issue
  #89: made installable, fixed four calls that the pinned `easypost` 7.15.0 does not
  accept, added the fake EasyPost server tests)
- Reused code: the whole module is OCA code (AGPL-3, authors Binhex and the Odoo
  Community Association), copied from OCA/delivery-carrier PR #1256 at commit
  `18944b559acb7973595772382abcbcd3881ee81b`, as `VENDORED.md` records. It stays AGPL-3
  with its authors; "open-erp-suite contributors" was added to the authors for our
  changes. `utils/pdf.py` keeps its Camptocamp copyright header.
- Python library: `easypost` 7.15.0 (MIT), pinned in the manifest and in
  `requirements.txt`; not bundled. The port was checked against that version's source as
  installed from PyPI.
- Encountered forbidden material: none
