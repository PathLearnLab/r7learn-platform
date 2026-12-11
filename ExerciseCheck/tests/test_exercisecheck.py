import os, sys, zipfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
import docx, openpyxl
from openpyxl.styles import Font
from pptx import Presentation
import endpoint, office_info, xlsx_comparer, pptx_comparer, docx_comparer


def _set_app(path, name):
    """Подменяет <Application> в docProps/app.xml (имитация редактора)."""
    tmp = path + ".tmp"
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        names = zin.namelist()
        for n in names:
            data = zin.read(n)
            if n == "docProps/app.xml":
                continue
            zout.writestr(n, data)
        zout.writestr("docProps/app.xml",
            f'<?xml version="1.0"?><Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Application>{name}</Application><AppVersion>7.5</AppVersion></Properties>')
    os.replace(tmp, path)


def make_xlsx(path, value=10, bold=True, formula="=A1*2"):
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Расчёт"
    ws["A1"] = value; ws["B1"] = formula
    ws["A1"].font = Font(bold=bold)
    wb.save(path)


def make_pptx(path, title="Заголовок", slides=2):
    p = Presentation()
    for i in range(slides):
        s = p.slides.add_slide(p.slide_layouts[1])
        s.shapes.title.text = title if i == 0 else f"Слайд {i+1}"
        s.placeholders[1].text = "Текст"
    p.save(path)


def make_docx(path, text="Привет"):
    d = docx.Document(); d.add_paragraph(text); d.save(path)


def test_xlsx_same_and_different(tmp_path):
    a, b, c = (str(tmp_path / n) for n in ("a.xlsx", "b.xlsx", "c.xlsx"))
    make_xlsx(a); make_xlsx(b); make_xlsx(c, value=11, bold=False)
    assert xlsx_comparer.compare_xlsx(a, b) == []
    diffs = xlsx_comparer.compare_xlsx(a, c)
    assert diffs and any("A1" in d for d in diffs)


def test_pptx_same_and_different(tmp_path):
    a, b, c, d = (str(tmp_path / n) for n in ("a.pptx", "b.pptx", "c.pptx", "d.pptx"))
    make_pptx(a); make_pptx(b); make_pptx(c, title="Другое"); make_pptx(d, slides=1)
    assert pptx_comparer.compare_pptx(a, b) == []
    assert any("заголовок" in x for x in pptx_comparer.compare_pptx(a, c))
    assert any("слайдов" in x for x in pptx_comparer.compare_pptx(a, d))


def test_docx_length_bug(tmp_path):
    a, b = str(tmp_path / "a.docx"), str(tmp_path / "b.docx")
    make_docx(a)
    d = docx.Document(); d.add_paragraph("Привет"); d.add_paragraph("лишний"); d.save(b)
    assert docx_comparer.compare_docx(a, b)


def test_r7_detection(tmp_path):
    f = str(tmp_path / "x.xlsx"); make_xlsx(f)
    _set_app(f, "R7-Office")
    assert office_info.produced_by(f)["r7Office"] is True
    _set_app(f, "Microsoft Excel")
    assert office_info.produced_by(f)["r7Office"] is False


@pytest.fixture
def env(tmp_path, monkeypatch):
    ex = tmp_path / "exercises"; tmp = tmp_path / "temp_exercise"
    (ex / "5").mkdir(parents=True); tmp.mkdir()
    monkeypatch.setattr(endpoint, "exercises_dir_path", str(ex))
    monkeypatch.setattr(endpoint, "temp_dir_path", str(tmp))
    monkeypatch.setattr(endpoint, "update_course_progress", lambda *a, **k: True)
    return ex, tmp


def test_check_exercise_xlsx_ok_and_mismatch(env, monkeypatch):
    ex, tmp = env
    make_xlsx(str(ex / "5" / "expected.xlsx"))
    sol = str(tmp / "user_1_1.xlsx"); make_xlsx(sol); _set_app(sol, "R7-Office")
    diffs, ok, prod = endpoint.check_exercise(5, 1, sol, "Bearer x")
    assert ok and diffs == [] and prod["r7Office"]
    bad = str(tmp / "user_1_2.docx"); make_docx(bad)
    diffs, ok, _ = endpoint.check_exercise(5, 1, bad, "Bearer x")
    assert not ok and ".xlsx" in diffs[0]


def test_require_r7(env, monkeypatch):
    ex, tmp = env
    make_pptx(str(ex / "5" / "expected.pptx"))
    sol = str(tmp / "user_1_1.pptx"); make_pptx(sol); _set_app(sol, "Microsoft PowerPoint")
    monkeypatch.setattr(endpoint, "REQUIRE_R7_OFFICE", True)
    diffs, ok, _ = endpoint.check_exercise(5, 1, sol, "Bearer x")
    assert not ok and "Р7" in diffs[0]
    monkeypatch.setattr(endpoint, "REQUIRE_R7_OFFICE", False)
    assert endpoint.check_exercise(5, 1, sol, "Bearer x")[1]


def test_path_injection_guard(env):
    ex, tmp = env
    from fastapi import HTTPException
    for bad in ("/etc/passwd", str(tmp / ".." / "exercises" / "5" / "expected.xlsx"), str(tmp / "user_2_1.xlsx")):
        with pytest.raises(HTTPException):
            endpoint.resolve_user_file(1, bad)
    ok = tmp / "user_1_9.xlsx"; ok.write_bytes(b"x")
    assert endpoint.resolve_user_file(1, str(ok)) == os.path.realpath(ok)


def test_zip_bomb_guard(tmp_path):
    f = str(tmp_path / "b.xlsx")
    with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("big.bin", b"0" * (210 * 1024 * 1024))
    with pytest.raises(ValueError):
        office_info.check_zip_safe(f)
