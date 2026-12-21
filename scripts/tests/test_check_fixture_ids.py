"""Tests of scripts/check-fixture-ids (issue #74, AGENTS.md 24).

The numbers below that are outside the fictional ranges are built from parts at run
time, so this file passes the check it tests.
"""

import importlib.machinery
import importlib.util
import subprocess
import sys

import pytest
from conftest import SCRIPTS

SCRIPT = SCRIPTS / "check-fixture-ids"


def load():
    loader = importlib.machinery.SourceFileLoader("check_fixture_ids", str(SCRIPT))
    spec = importlib.util.spec_from_loader("check_fixture_ids", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


CHECK = load()
# Out-of-range numbers, assembled so that this file holds none of them whole.
OUT_RNC = "131" + "000002"
OUT_CEDULA = "001" + "00000004"
# Dashed forms, built the same way so this file holds no real-looking ID itself.
OUT_RNC_DASHED = "1-31-" + "00000-2"
OUT_RNC_DASHED3 = "131-" + "00000-2"
OUT_CEDULA_DASHED = "001-" + "0000000-4"
OUT_CEDULA_SHORT = "4029999999" + "-1"


def numbers(text, allowed=()):
    return [number for _line, number, _msg in CHECK.problems(text, set(allowed))]


@pytest.mark.parametrize(
    "text",
    [
        "vat 199000005",
        "1-99-00000-5 and 199-00000-5",
        "cédula 99900000011 or 999-0000001-1",
        "the fictional cédula 00100000009",
        "DGII_F_606_199009001_202603.TXT",
        "199009002E310000000001.xml",
    ],
)
def test_fictional_numbers_pass(text):
    assert numbers(text) == []


@pytest.mark.parametrize(
    "text, found",
    [
        (f'"vat": "{OUT_RNC}"', [OUT_RNC]),
        (f"{OUT_RNC}|1|02|B0100000123", [OUT_RNC]),
        (f"DGII_F_606_{OUT_RNC}_202603.TXT", [OUT_RNC]),
        (f"{OUT_RNC}E310000000001.xml", [OUT_RNC]),
        (f"serialNumber RNC{OUT_RNC}", [OUT_RNC]),
        (
            f"VATDO-{OUT_RNC_DASHED} and VAT-{OUT_RNC_DASHED3}",
            [OUT_RNC_DASHED, OUT_RNC_DASHED3],
        ),
        (f"cédula {OUT_CEDULA}", [OUT_CEDULA]),
        (f"written {OUT_CEDULA_DASHED}", [OUT_CEDULA_DASHED]),
        (f"written {OUT_CEDULA_SHORT}", [OUT_CEDULA_SHORT]),
    ],
)
def test_other_numbers_fail(text, found):
    assert numbers(text) == found


@pytest.mark.parametrize(
    "text",
    [
        # Hashes and UUIDs.
        "sha256:226371968d4f83343785db347770838bcf9e5d4e88cf45a401f98f7766c6e0ab",
        "spec @ 517239024b6c7aa8cd97137662d85861815d2250",
        "session 89095f7a-3aa9-48e6-9558-a271944425cc",
        # Fictional NANP phone numbers.
        "+18095550101 and 12015550103",
        # Longer digit runs, such as fixed-width bank file fields.
        "000000100000131000002000",
        # Shorter numbers and amounts.
        "13100000 and 1310000021 and 1,310,000.02",
    ],
)
def test_not_tax_ids_are_ignored(text):
    assert numbers(text) == []


def test_allowed_numbers_pass():
    assert numbers(f"{OUT_RNC} {OUT_CEDULA}", {OUT_RNC}) == [OUT_CEDULA]
    for number in CHECK.ALLOWED:
        assert numbers(f"value {number}", CHECK.ALLOWED) == []


def test_reference_files_are_allowed():
    """Routing numbers of real banks (issue #74's exception) are allowed."""
    reference = CHECK.reference_numbers()
    assert "111023280" in reference  # Banesco, the bank directory's first row
    assert numbers("routing 111023280", reference) == []


def run(root, *files):
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root), *files],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode, proc.stdout


def test_files_are_reported_with_line_and_name(tmp_path):
    (tmp_path / "ok.txt").write_text("606|199009001|202603|1\n")
    bad = f"DGII_F_606_{OUT_RNC}_202603.TXT"
    (tmp_path / bad).write_text(f"606|{OUT_RNC}|202603|1\n{OUT_CEDULA}|2\n")
    (tmp_path / "skipped.bin").write_bytes(b"\xff\xfe" + OUT_RNC.encode())
    assert run(tmp_path, "ok.txt", "skipped.bin") == (0, "")
    code, out = run(tmp_path, "ok.txt", bad)
    assert code == 1
    assert out.splitlines() == [
        f"{bad}:1: RNC {OUT_RNC} is not in 199…",
        f"{bad}:2: cédula {OUT_CEDULA} is not in 999… or 00100000009",
        f"{bad}: file name: RNC {OUT_RNC} is not in 199…",
    ]


def test_specs_sources_are_skipped(tmp_path):
    (tmp_path / "specs" / "_sources").mkdir(parents=True)
    (tmp_path / "specs" / "_sources" / "page.md").write_text(OUT_RNC)
    assert run(tmp_path, "specs/_sources/page.md") == (0, "")


def test_repository_passes():
    """Every tracked file of this repository holds fictional tax IDs only."""
    code, out = run(SCRIPTS.parent)
    assert (code, out) == (0, "")
