# dgii-prevalidator

Runs DGII's **Herramienta de Pre-Validación de Envío de Datos** without a screen, so
that 606/607/608/609/612/613 files can be checked by DGII's own rules in tests and CI.

The tool is a .NET 2.0 Windows Forms program. It runs on Linux under Mono, without Wine.
`Prevalidate.cs` fills the tool's form the way a user would, runs the tool's own
verification, and prints its result.

```
docker build -t dgii-prevalidator tools/dgii-prevalidator
docker run --rm -v "$PWD:/data" dgii-prevalidator 606 131000001 202603 /data/DGII_F_606_131000001_202603.TXT
```

Arguments: format, RNC or cédula, period `AAAAMM`, the file, and optionally the totals
the tool asks for (ITBIS facturado, ITBIS retenido, monto facturado).

Exit codes:

- `0`: accepted;
- `1`: the tool reported errors, which are printed one per line, in DGII's own words;
- `2` or `3`: a problem with the harness or its arguments;
- `4`: every row passed the tool's checks, but the tool's final summary step failed.
  This is a known problem under Mono with files of more than one row ("Cast from
  'String' to type 'Integer'"), not yet explained. Treat it as "rows valid, totals
  unchecked".

The tool stops at the first error in each line, as it does on Windows.

**Rights.** The tool belongs to DGII ("Todos los Derechos Reservados"). It is downloaded
from dgii.gov.do when the image is built, checked against the hash in the `Dockerfile`,
and never committed here. When DGII publishes a new version, the hash check fails:
update `PREVALIDATOR_SHA256` after checking the new version.
