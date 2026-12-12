import os
import shutil
import subprocess
import sys

import openpyxl
import pytest
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.styles.colors import Color

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import xlsx_comparer as x  # noqa: E402

RUB = '#,##0 "₽"'


def book(path, mutate=None, fmt=RUB, header_fill="FFC000", rows=6):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Бюджет"
    for c in "ABCDE":
        ws[f"{c}1"] = c
        ws[f"{c}1"].fill = PatternFill("solid", fgColor=header_fill)
        ws[f"{c}1"].font = Font(bold=True)
    for r in range(2, rows + 1):
        for c in "BCDE":
            ws[f"{c}{r}"] = r * 100
            ws[f"{c}{r}"].number_format = fmt
    if mutate:
        mutate(ws)
    wb.save(path)
    return str(path)


def run(tmp_path, mutate=None, **kw):
    a = book(tmp_path / "e.xlsx")
    b = book(tmp_path / "s.xlsx", mutate, **kw)
    return x.compare_xlsx(a, b)


def test_identical(tmp_path):
    assert run(tmp_path) == []


def test_adjacent_cells_become_one_range(tmp_path):
    d = run(tmp_path, fmt="0.00")
    assert len(d) == 1
    assert "B2:E6" in d[0] and "числовой формат" in d[0] and RUB in d[0]
    assert d.groups[0]["count"] == 20 and len(d.groups[0]["cells"]) == 20


def test_header_fill_range(tmp_path):
    d = run(tmp_path, header_fill="00FF00")
    assert len(d) == 1 and "A1:E1" in d[0] and "заливка" in d[0] and "#FFC000" in d[0]


def test_non_contiguous_cells(tmp_path):
    def m(ws):
        ws["B2"] = 1; ws["B4"] = 1; ws["D3"] = 1
    d = run(tmp_path, m)
    assert len(d) == 1
    assert set(d.groups[0]["ranges"]) == {"B2", "B4", "D3"}


def test_mixed_categories_stay_separate(tmp_path):
    def m(ws):
        ws["B2"] = 1
        ws["A1"].font = Font(bold=False)
        ws["C3"].number_format = "0"
    d = run(tmp_path, m)
    cats = {g["category"] for g in d.groups}
    assert cats == {"value", "bold", "number_format"}


@pytest.mark.parametrize("variant", ['#,##0 [$₽-419]', '#,##0\\ "₽"', '#,##0 "₽"', '#,##0 "₽"', '#,##0 [$RUB]'])
def test_equivalent_currency_formats_are_not_errors(tmp_path, variant):
    assert run(tmp_path, fmt=variant) == []


def test_genuinely_different_currency_is_error(tmp_path):
    assert run(tmp_path, fmt='#,##0 "$"')


def test_theme_and_indexed_colours_resolve_to_same_rgb(tmp_path):
    a = tmp_path / "e.xlsx"
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "S"
    ws["A1"] = 1; ws["A1"].fill = PatternFill("solid", fgColor="FFFF0000"); wb.save(a)
    b = tmp_path / "s.xlsx"
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "S"
    ws["A1"] = 1; ws["A1"].fill = PatternFill("solid", fgColor=Color(indexed=10)); wb.save(b)  # indexed 10 = FF0000
    assert x.compare_xlsx(str(a), str(b)) == []
    c = tmp_path / "t.xlsx"
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "S"
    ws["A1"] = 1; ws["A1"].fill = PatternFill("solid", fgColor=Color(theme=4)); wb.save(c)
    assert x.compare_xlsx(str(a), str(c))  # accent1 blue is not red


def test_general_alignment_equals_unset(tmp_path):
    def m(ws):
        ws["B2"].alignment = Alignment(horizontal="general")
    assert run(tmp_path, m) == []


def test_missing_sheet(tmp_path):
    a = book(tmp_path / "e.xlsx")
    wb = openpyxl.Workbook(); wb.active.title = "Другой"; wb.save(tmp_path / "s.xlsx")
    d = x.compare_xlsx(a, str(tmp_path / "s.xlsx"))
    assert any("Не найден лист «Бюджет»" in m for m in d)


def test_large_error_set_is_compact(tmp_path):
    a = book(tmp_path / "e.xlsx", rows=300)
    b = book(tmp_path / "s.xlsx", fmt="0", rows=300)
    d = x.compare_xlsx(a, b)
    assert len(d) == 1 and "B2:E300" in d[0]
    g = d.groups[0]
    assert g["count"] == 4 * 299 and len(g["cells"]) == x.MAX_DETAIL_CELLS and g["truncated"]


def test_many_scattered_ranges_are_summarised(tmp_path):
    def m(ws):
        for r in range(2, 20, 2):
            ws[f"B{r}"] = -1
    a = book(tmp_path / "e.xlsx", rows=20)
    b = book(tmp_path / "s.xlsx", m, rows=20)
    d = x.compare_xlsx(a, b)
    assert "и ещё" in d[0] and d.groups[0]["count"] == 9


def test_to_ranges():
    assert x.to_ranges(["A1", "B1", "C1", "A2", "B2", "C2"]) == ["A1:C2"]
    assert x.to_ranges(["A1", "A3"]) == ["A1", "A3"]
    assert x.to_ranges(["B2", "C2", "B3"]) == ["B2:C2", "B3"]


@pytest.mark.skipif(not shutil.which("soffice"), reason="LibreOffice is not installed")
def test_libreoffice_roundtrip_has_no_false_positives(tmp_path):
    """A file re-saved by LibreOffice (which rewrites styles, colours and number formats) must still match."""
    src = book(tmp_path / "src" / "e.xlsx") if (tmp_path / "src").mkdir() is None else None
    out = tmp_path / "out"
    out.mkdir()
    r = subprocess.run(["soffice", "--headless", "--convert-to", "xlsx", "--outdir", str(out), src],
                       capture_output=True, timeout=120, env={**os.environ, "HOME": str(tmp_path)})
    assert r.returncode == 0, r.stderr
    resaved = str(out / "e.xlsx")
    assert os.path.exists(resaved)
    assert x.compare_xlsx(src, resaved) == []


@pytest.mark.skipif(not shutil.which("soffice"), reason="LibreOffice is not installed")
def test_libreoffice_roundtrip_still_finds_real_errors(tmp_path):
    (tmp_path / "src").mkdir()
    src = book(tmp_path / "src" / "e.xlsx")
    bad = book(tmp_path / "src" / "s.xlsx", fmt="0.00")
    out = tmp_path / "out"; out.mkdir()
    subprocess.run(["soffice", "--headless", "--convert-to", "xlsx", "--outdir", str(out), bad],
                   capture_output=True, timeout=120, env={**os.environ, "HOME": str(tmp_path)})
    d = x.compare_xlsx(src, str(out / "s.xlsx"))
    assert len(d) == 1 and "B2:E6" in d[0]
