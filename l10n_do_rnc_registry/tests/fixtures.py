"""R80-R83: fictional fixture lists, generated at test time.

Every number is fictional: RNCs 199000000-199999999 and cédulas
99900000000-99999999999 (R80); no record comes from DGII's lists."""

import io
import random
import zipfile

from ..tools.numbers import cedula_check_digit, rnc_check_digit

CSV_HEADER = (
    "RNC,RAZÓN SOCIAL,ACTIVIDAD ECONÓMICA,FECHA DE INICIO OPERACIONES,"
    "ESTADO,RÉGIMEN DE PAGO"
)
CSV_MEMBER = "RNC_Contribuyentes_Actualizado_28_Nov_2026.csv"
TXT_MEMBER = "TMP/DGII_RNC.TXT"

# Acceptance tests, list L1 (CSV, list date 2026-11-28).
L1 = [
    (
        "199000005",
        "ALFA PRUEBA SRL",
        "VENTA AL POR MAYOR DE ARTÍCULOS DE FERRETERÍA",
        "15/03/2010",
        "ACTIVO",
        "NORMAL",
    ),
    (
        "199000013",
        "BETA ENSAYO SRL",
        "SERVICIOS DE CONSULTORÍA",
        "01/07/2015",
        "SUSPENDIDO",
        "NORMAL",
    ),
    (
        "199000021",
        "GAMMA FICTICIA SA",
        "CONSTRUCCIÓN DE EDIFICIOS",
        "20/01/2005",
        "DADO DE BAJA",
        "NORMAL",
    ),
    (
        "199000031",
        "DELTA MODELO EIRL",
        "COLMADOS",
        "05/05/2020",
        "CESE TEMPORAL",
        "RST",
    ),
    ("199000048", "ÉPSILON MUESTRA SRL", "", "", "ANULADO", "NORMAL"),
    (
        "199000082",
        "ETA EXPERIMENTO SRL",
        "SERVICIOS INFORMÁTICOS",
        "00/00/0000",
        "ACTIVO",
        "NORMAL",
    ),
    (
        "99900000011",
        "JUANA PÉREZ DE PRUEBA",
        "SERVICIOS PROFESIONALES",
        "10/10/2012",
        "ACTIVO",
        "RST",
    ),
    (
        "99900000029",
        "PEDRO FICTICIO GÓMEZ",
        "TRANSPORTE DE CARGA",
        "02/02/2018",
        "SUSPENDIDO",
        "NORMAL",
    ),
    (
        "99900000010",
        "LUISA LISTADA SIN DÍGITO",
        "COMERCIO AL POR MENOR",
        "03/03/2019",
        "ACTIVO",
        "NORMAL",
    ),
]


def make_l2():
    """List L2 (CSV, list date 2026-12-05)."""
    records = [list(r) for r in L1 if r[0] != "199000021"]
    for record in records:
        if record[0] == "199000005":
            record[1] = "ALFA PRUEBA DOMINICANA SRL"
        if record[0] == "199000013":
            record[4] = "ACTIVO"
    records.append(
        ["199000056", "ZETA NUEVA SRL", "COMERCIO", "01/12/2026", "ACTIVO", "NORMAL"]
    )
    return [tuple(r) for r in records]


L2 = make_l2()

# List T1 (TXT, list date 2026-11-21): physical lines, record 2 broken in two.
T1_LINES = [
    "199000005|ALFA PRUEBA SRL|FERRETERIA ALFA|VENTA AL POR MAYOR DE ARTÍCULO"
    "| | | | |15/03/2010|ACTIVO|NORMAL",
    "199000072|PRUEBA PARTIDA",
    " SRL|PARTIDA|SERVICIOS| | | | |01/02/2020|ACTIVO|NORMAL",
    "199000013|BETA ENSAYO SRL||SERVICIOS DE CONSULTORÍA| | | | |01/07/2015"
    "|SUSPENDIDO|NORMAL",
]


def csv_line(fields):
    return ",".join('"{}"'.format(str(f).replace('"', '""')) for f in fields)


def make_csv(records, header=CSV_HEADER):
    """R81: ISO-8859-1, header of R20, LF line ends, every field quoted."""
    lines = [header] + [csv_line(r) for r in records]
    return ("\n".join(lines) + "\n").encode("cp1252")


def make_txt(lines):
    """R81: ISO-8859-1, CR LF line ends."""
    return ("\r\n".join(lines) + "\r\n").encode("cp1252")


def make_zip(data, member=CSV_MEMBER, when=(2026, 11, 28, 5, 0, 0), members=None):
    """A ZIP like DGII's: one member, dated ``when`` (R32). ``members``: a
    list of (name, data) to build other shapes (R27 tests)."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in members or [(member, data)]:
            info = zipfile.ZipInfo(name, date_time=when)
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, content)
    return buffer.getvalue()


def csv_zip(records, when=(2026, 11, 28, 5, 0, 0)):
    return make_zip(make_csv(records), CSV_MEMBER, when)


def txt_zip(lines, when=(2026, 11, 21, 6, 0, 0)):
    return make_zip(make_txt(lines), TXT_MEMBER, when)


# ----------------------------------------------------------------------
# R83: large synthetic lists
# ----------------------------------------------------------------------

STATUSES = ["ACTIVO"] * 5 + ["SUSPENDIDO"] * 4 + ["DADO DE BAJA", "CESE TEMPORAL"]
WORDS = [
    "PRUEBA",
    "FICTICIA",
    "MODELO",
    "ENSAYO",
    "MUESTRA",
    "EJEMPLO",
    "SIMULADA",
    "INVENTADA",
    "IMAGINARIA",
    "DEMOSTRACION",
]


def synthetic_numbers(count):
    """Fictional numbers with valid check digits: first every RNC
    1990000xx-1999999xx, then cédulas 999xxxxxxxx (R80)."""
    produced = 0
    for base in range(19900000, 20000000):
        if produced == count:
            return
        text = str(base)
        yield text + str(rnc_check_digit(text + "0"))
        produced += 1
    for base in range(9990000000, 10000000000):
        if produced == count:
            return
        text = str(base)
        yield text + str(cedula_check_digit(text + "0"))
        produced += 1


def synthetic_records(count, seed=48, changed=0):
    """``count`` random records; the first ``changed`` (by a second seed)
    get another status, for re-import tests (R88)."""
    rng = random.Random(seed)
    for index, number in enumerate(synthetic_numbers(count)):
        name = " ".join(rng.choice(WORDS) for _i in range(3)) + " SRL"
        status = rng.choice(STATUSES)
        if index < changed:
            status = "RECHAZADO"
        day = rng.randint(1, 28)
        month = rng.randint(1, 12)
        year = rng.randint(1960, 2025)
        yield (
            number,
            name,
            "SERVICIOS " + rng.choice(WORDS),
            f"{day:02d}/{month:02d}/{year}",
            status,
            rng.choice(["NORMAL", "RST", "PST"]),
        )


def write_synthetic_zip(path, count, changed=0, when=(2026, 11, 28, 5, 0, 0)):
    """Write a large CSV list straight into a ZIP on disk (never all in
    memory)."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        info = zipfile.ZipInfo(CSV_MEMBER, date_time=when)
        info.compress_type = zipfile.ZIP_DEFLATED
        with archive.open(info, "w", force_zip64=True) as member:
            member.write((CSV_HEADER + "\n").encode("cp1252"))
            chunk = []
            for record in synthetic_records(count, changed=changed):
                chunk.append(csv_line(record))
                if len(chunk) == 5000:
                    member.write(("\n".join(chunk) + "\n").encode("cp1252"))
                    chunk = []
            if chunk:
                member.write(("\n".join(chunk) + "\n").encode("cp1252"))
