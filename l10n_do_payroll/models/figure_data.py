# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The legal figures of Appendix A of specs/l10n_do_payroll.md, shipped with no
company. ``_l10n_do_load_figures`` adds them on install and update (R17).

Each figure: code -> (name, type, versions); each version a dict with the start
date, value, and optionally end date, state, review date and source."""

import json

SCALE_2025_2026 = [
    {"hasta": 416220.0, "fijo": 0.0, "tasa": 0.0, "sobre": 0.0},
    {"hasta": 624329.0, "fijo": 0.0, "tasa": 0.15, "sobre": 416220.0},
    {"hasta": 867123.0, "fijo": 31216.0, "tasa": 0.2, "sobre": 624329.0},
    {"hasta": None, "fijo": 79776.0, "tasa": 0.25, "sobre": 867123.0},
]
SCALE_2027 = [
    {"hasta": 480000.0, "fijo": 0.0, "tasa": 0.0, "sobre": 0.0},
    {"hasta": 685000.0, "fijo": 0.0, "tasa": 0.15, "sobre": 480000.0},
    {"hasta": 910000.0, "fijo": 30750.0, "tasa": 0.2, "sobre": 685000.0},
    {"hasta": 4800000.0, "fijo": 75750.0, "tasa": 0.25, "sobre": 910000.0},
    {"hasta": None, "fijo": 1048250.0, "tasa": 0.27, "sobre": 4800000.0},
]

LEY_87_01 = "Ley 87-01 de Seguridad Social"
TSS_FAQ = "TSS, preguntas frecuentes"
CNS_01_2025 = "Resolución CNS-01-2025 del Comité Nacional de Salarios"
REVIEW_2027 = "2027-02-26"


def _official(start, value, source, review=False):
    return {
        "date_from": start,
        "value": value,
        "state": "oficial",
        "source": source,
        "review": review,
    }


FIGURES = {
    "DO_SMN": (
        "Salario mínimo nacional (TSS)",
        "float",
        [
            _official(
                "2025-04-01", 21674.80, "Aviso de la TSS del 03/04/2025 (Res. 01-2025)"
            ),
            _official(
                "2026-02-01",
                23223.00,
                "Avisos de la TSS del 03/04/2025 y del 04/02/2026; " + TSS_FAQ + " 14",
                REVIEW_2027,
            ),
        ],
    ),
    "DO_TOPE_SFS_SMN": (
        "Tope SFS (múltiplo del SMN)",
        "float",
        [_official("2025-01-01", 10, LEY_87_01 + ", art. 143")],
    ),
    "DO_TOPE_AFP_SMN": (
        "Tope AFP (múltiplo del SMN)",
        "float",
        [_official("2025-01-01", 20, LEY_87_01 + ", art. 57")],
    ),
    "DO_TOPE_SRL_SMN": (
        "Tope SRL (múltiplo del SMN)",
        "float",
        [
            _official(
                "2025-01-01",
                4,
                "Res. CNSS 151-10, bajo el art. 201 de la " + LEY_87_01 + "; "
                "TSS, preguntas frecuentes 14",
            )
        ],
    ),
    "DO_SFS_EMPLEADO": (
        "SFS, aporte del trabajador (%)",
        "float",
        [_official("2025-01-01", 3.04, LEY_87_01 + ", art. 140; " + TSS_FAQ + " 13")],
    ),
    "DO_SFS_EMPLEADOR": (
        "SFS, aporte del empleador (%)",
        "float",
        [_official("2025-01-01", 7.09, LEY_87_01 + ", art. 140; " + TSS_FAQ + " 13")],
    ),
    "DO_AFP_EMPLEADO": (
        "AFP, aporte del trabajador (%)",
        "float",
        [
            _official(
                "2025-01-01",
                2.87,
                LEY_87_01 + ", art. 56 (Ley 13-20); " + TSS_FAQ + " 13",
            )
        ],
    ),
    "DO_AFP_EMPLEADOR": (
        "AFP, aporte del empleador (%)",
        "float",
        [
            _official(
                "2025-01-01",
                7.10,
                LEY_87_01 + ", art. 56 (Ley 13-20); " + TSS_FAQ + " 13",
            )
        ],
    ),
    "DO_INFOTEP_EMPLEADOR": (
        "INFOTEP, aporte del empleador (%)",
        "float",
        [_official("2025-01-01", 1.00, "Ley 116-80, art. 24 a")],
    ),
    "DO_DEP_ADIC": (
        "Cargo mensual por dependiente adicional",
        "float",
        [
            _official(
                "2025-11-01",
                1919.78,
                "Aviso de la TSS del 05/11/2025 (Res. CNSS 624-02)",
            ),
            _official(
                "2026-10-01",
                1970.42,
                "Aviso de la TSS del 05/10/2026 (Res. CNSS 645-16)",
            ),
            {
                "date_from": "2027-01-01",
                "value": False,
                "state": "pendiente",
                "source": "Res. CNSS 650-02, según DIDA el 15/12/2026",
                "review": False,
            },
        ],
    ),
    "DO_DIVISOR_DIARIO": (
        "Divisor del salario diario",
        "float",
        [_official("2025-01-01", 23.83, "Reglamento 258-93, art. 32 d")],
    ),
    "DO_MIN_WAGE_LARGE": (
        "Salario mínimo, empresa grande",
        "float",
        [
            _official("2025-04-01", 27988.80, CNS_01_2025),
            _official("2026-02-01", 29988.00, CNS_01_2025, REVIEW_2027),
        ],
    ),
    "DO_MIN_WAGE_MEDIUM": (
        "Salario mínimo, empresa mediana",
        "float",
        [
            _official("2025-04-01", 25656.96, CNS_01_2025),
            _official("2026-02-01", 27489.60, CNS_01_2025, REVIEW_2027),
        ],
    ),
    "DO_MIN_WAGE_SMALL": (
        "Salario mínimo, empresa pequeña",
        "float",
        [
            _official("2025-04-01", 17193.12, CNS_01_2025),
            _official("2026-02-01", 18421.20, CNS_01_2025, REVIEW_2027),
        ],
    ),
    "DO_MIN_WAGE_MICRO": (
        "Salario mínimo, microempresa",
        "float",
        [
            _official("2025-04-01", 15860.32, CNS_01_2025),
            _official("2026-02-01", 16993.20, CNS_01_2025, REVIEW_2027),
        ],
    ),
    "DO_ISR_ESCALA": (
        "Escala del ISR",
        "json",
        [
            dict(
                _official(
                    "2025-01-01",
                    json.dumps(SCALE_2025_2026),
                    "DGII, Res. DDG-AR1-2025-00001, punto quinto",
                ),
                date_to="2025-12-31",
            ),
            dict(
                _official(
                    "2026-01-01",
                    json.dumps(SCALE_2025_2026),
                    "DGII, Res. DDG-AR1-2026-00001, punto quinto; guía IR-3",
                ),
                date_to="2026-12-31",
            ),
            {
                "date_from": "2027-01-01",
                "date_to": "2027-12-31",
                "value": json.dumps(SCALE_2027),
                "state": "provisional",
                "source": "Ley 30-26, art. 10 (art. 296 del Código Tributario); "
                "DGII, Aviso 10-26",
                "review": False,
            },
        ],
    ),
}

# Figures each company enters (R29-R31): code -> (name, type). Nothing is shipped.
COMPANY_FIGURES = {
    "DO_COMPANY_SIZE": ("Tamaño de la empresa (CNS)", "string"),
    "DO_SRL_RATE": ("Tasa SRL (%)", "float"),
    "DO_MIN_WAGE_COMPANY": ("Salario mínimo del sector de la empresa", "float"),
}

# The minimum wage figure of each size tier (R30, Appendix A.2).
MIN_WAGE_BY_SIZE = {
    "grande": "DO_MIN_WAGE_LARGE",
    "mediana": "DO_MIN_WAGE_MEDIUM",
    "pequena": "DO_MIN_WAGE_SMALL",
    "micro": "DO_MIN_WAGE_MICRO",
}
