"""Compares a student's .xlsx with the reference one (cells, formulas, formatting, merges, charts...).

Only what the reference actually sets is checked, so the student may add anything else.
Formulas may differ textually if they give the same calculated value (the cached values are written by the office app).
"""
import re
import zipfile

import openpyxl
from openpyxl.utils import get_column_letter

MAX_DIFFS = 30
MAX_CELLS = 100_000
_NS_CHART = re.compile(rb"<c:(\w+Chart)\b")


def _norm_formula(value) -> str:
    return re.sub(r"\s+", "", str(value)).lstrip("=").upper()


def _is_formula(value) -> bool:
    return isinstance(value, str) and value.startswith("=")


def _same_value(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))
    if isinstance(a, str) and isinstance(b, str):
        return a.strip() == b.strip()
    return a == b


def _show(v) -> str:
    return "пусто" if v is None else f"«{v}»"


def _color(c):
    try:
        return c.rgb if c is not None and c.type == "rgb" else None
    except Exception:
        return None


def _chart_types(path: str) -> list[str]:
    types: list[str] = []
    with zipfile.ZipFile(path) as z:
        for name in sorted(z.namelist()):
            if name.startswith("xl/charts/chart") and name.endswith(".xml"):
                types += [m.decode() for m in _NS_CHART.findall(z.read(name))]
    return sorted(types)


def compare_xlsx(expected_path: str, solution_path: str) -> list[str]:
    diffs: list[str] = []

    def add(msg: str) -> bool:
        if len(diffs) < MAX_DIFFS:
            diffs.append(msg)
        return len(diffs) >= MAX_DIFFS

    exp_f = openpyxl.load_workbook(expected_path)                 # formulas
    exp_v = openpyxl.load_workbook(expected_path, data_only=True)  # cached values
    sol_f = openpyxl.load_workbook(solution_path)
    sol_v = openpyxl.load_workbook(solution_path, data_only=True)

    scanned = 0
    for ws_e in exp_f.worksheets:
        title = ws_e.title
        if title not in sol_f.sheetnames:
            if add(f"Не найден лист «{title}»"):
                return diffs
            continue
        ws_s, ws_ev, ws_sv = sol_f[title], exp_v[title], sol_v[title]

        for row in ws_e.iter_rows():
            for ce in row:
                scanned += 1
                if scanned > MAX_CELLS:
                    add("Слишком большая таблица для проверки")
                    return diffs
                if ce.value is None and not ce.has_style:
                    continue
                cs = ws_s[ce.coordinate]
                where = f"Лист «{title}», ячейка {ce.coordinate}"

                if ce.value is not None:
                    if _is_formula(ce.value):
                        if not _is_formula(cs.value):
                            if not _same_value(ws_ev[ce.coordinate].value, cs.value):
                                if add(f"{where}: нужна формула {ce.value}, а в ячейке {_show(cs.value)}"):
                                    return diffs
                        elif _norm_formula(ce.value) != _norm_formula(cs.value):
                            ev, sv = ws_ev[ce.coordinate].value, ws_sv[ce.coordinate].value
                            if ev is None or sv is None or not _same_value(ev, sv):
                                if add(f"{where}: формула {cs.value} даёт другой результат (ожидалась {ce.value})"):
                                    return diffs
                    elif not _same_value(ce.value, cs.value):
                        if add(f"{where}: ожидалось {_show(ce.value)}, получено {_show(cs.value)}"):
                            return diffs

                if ce.number_format != "General" and ce.number_format != cs.number_format:
                    if add(f"{where}: другой числовой формат (ожидался «{ce.number_format}»)"):
                        return diffs
                if ce.font.b and not cs.font.b:
                    if add(f"{where}: нужен полужирный шрифт"):
                        return diffs
                if ce.font.i and not cs.font.i:
                    if add(f"{where}: нужен курсив"):
                        return diffs
                if ce.fill.fill_type == "solid" and (cs.fill.fill_type != "solid" or _color(ce.fill.fgColor) != _color(cs.fill.fgColor)):
                    if add(f"{where}: другая заливка ячейки"):
                        return diffs
                if ce.alignment.horizontal and ce.alignment.horizontal != cs.alignment.horizontal:
                    if add(f"{where}: другое выравнивание ({ce.alignment.horizontal})"):
                        return diffs

        sol_merged = {str(r) for r in ws_s.merged_cells.ranges}
        for r in ws_e.merged_cells.ranges:
            if str(r) not in sol_merged and add(f"Лист «{title}»: не объединены ячейки {r}"):
                return diffs
        if ws_e.freeze_panes and ws_e.freeze_panes != ws_s.freeze_panes:
            if add(f"Лист «{title}»: не закреплена область {ws_e.freeze_panes}"):
                return diffs
        if ws_e.auto_filter.ref and ws_e.auto_filter.ref != ws_s.auto_filter.ref:
            if add(f"Лист «{title}»: не включён автофильтр {ws_e.auto_filter.ref}"):
                return diffs
        if len(ws_e.conditional_formatting) > len(ws_s.conditional_formatting):
            if add(f"Лист «{title}»: не хватает условного форматирования"):
                return diffs
        if len(ws_e.data_validations.dataValidation) > len(ws_s.data_validations.dataValidation):
            if add(f"Лист «{title}»: не хватает проверки данных"):
                return diffs
        for col, dim in ws_e.column_dimensions.items():
            if dim.hidden and not ws_s.column_dimensions[col].hidden:
                if add(f"Лист «{title}»: должен быть скрыт столбец {col}"):
                    return diffs

    exp_charts, sol_charts = _chart_types(expected_path), _chart_types(solution_path)
    for t in set(exp_charts):
        if sol_charts.count(t) < exp_charts.count(t):
            kind = t.replace("Chart", "")
            if add(f"Не хватает диаграммы типа «{kind}»"):
                return diffs
    return diffs
