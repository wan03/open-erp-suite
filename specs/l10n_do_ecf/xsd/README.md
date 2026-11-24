# DGII e-CF XSDs (version 1.0)

These are the schemas the Dirección General de Impuestos Internos (DGII) publishes on
its public e-CF technical-documentation page. They are copied here so the implementation
session, which has no web access, can use them as test oracles (`standards/testing.md`).

- `dgii/`: the 15 files as DGII served them on 2026-11-24. They are byte-identical to
  the sha256 values recorded in `specs/_sources/l10n_do_ecf.md` (checked on download).
  Do not edit them.
- `patched/`: minimal fixes so that `lxml` compiles three of them. These are the only
  changes:
  - `e-CF 31 v.1.0.xsd`: the type name `" IndicadorServicioTodoIncluidoType"` loses its
    leading space.
  - `ACECF v.1.0.xsd` and `RFCE 32 v.1.0.xsd`: non-capturing groups `(?:` become `(`.
    XSD regular expressions have no `(?:`, and the match is the same.
  - `RFCE 32 v.1.0.xsd`: `Comprador` gets `minOccurs="0"`. Without it the XSD
    contradicts DGII's rule against empty tags when the consumer has no identification
    (spec R60, Q15).

The implementer copies these into the module (suggested path `l10n_do_ecf/data/xsd/`)
and validates against `patched/` where a patched copy exists, and against `dgii/`
otherwise.

Source and rights: published by DGII, Dominican Republic, for anyone implementing e-CF.
DGII states no licence for these files. They are included unmodified (or with the fixes
listed above) for interoperability, and they are not covered by this repository's LGPL-3
licence.
