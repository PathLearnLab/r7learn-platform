"""Compares a student's .xlsx with the reference one (cells, formulas, formatting, merges, charts...).

Only what the reference actually sets is checked, so the student may add anything else.
Formulas may differ textually if they give the same calculated value (the cached values are written by the office app).

Errors are *grouped*: all cells of one sheet that break the same rule in the same way become a single message
about a range ("Лист «Бюджет»: в диапазоне B2:E6 неверный числовой формат ..."). The per-cell details are kept
in ``Diffs.groups`` for an expandable view. ``compare_xlsx`` still returns a plain list of strings.

Formatting is compared in a *normalized* form so files saved by LibreOffice / R7-Office / Excel do not produce
false positives: equivalent number formats and currency notations, theme / indexed / RGB colours, "general" alignment.
"""
import colorsys
import re
import zipfile
from xml.etree import ElementTree as ET

import openpyxl
from openpyxl.styles.colors import COLOR_INDEX
from openpyxl.utils import get_column_letter

MAX_MESSAGES = 30
MAX_CELLS = 100_000
MAX_DETAIL_CELLS = 200      # per group, the rest is only counted
MAX_RANGES_SHOWN = 6
COLOR_TOLERANCE = 6          # per RGB channel; office apps round tinted theme colours differently
_NS_CHART = re.compile(rb"<c:(\w+Chart)\b")


class Diffs(list):
    """A list of messages that also carries the structured groups (``.groups``)."""

    groups: list


# --------------------------------------------------------------------------- values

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


# --------------------------------------------------------------------------- number formats

_CURRENCY = re.compile(r"\[\$([^\]-]*)(?:-[0-9A-Fa-f]+)?\]")
_ALIASES = {"руб.": "₽", "руб": "₽", "rub": "₽", "р.": "₽", "р": "₽", "usd": "$", "eur": "€"}


def normalize_number_format(fmt) -> str:
    """Canonical form of a number format: same display => same string, whatever app wrote it."""
    if fmt is None:
        return "general"
    s = str(fmt)
    s = _CURRENCY.sub(lambda m: m.group(1), s)       # [$₽-419] / [$RUB] -> ₽ / RUB
    s = s.replace("\\", "").replace('"', "")          # \₽, "₽" -> ₽
    s = re.sub(r"_.", "", s)                          # padding like _) or _-
    s = re.sub(r"\*.", "", s)                         # fill like * (repeat)
    s = s.replace(" ", " ")
    s = re.sub(r"\s+", " ", s).strip().lower()
    for alias, sym in _ALIASES.items():
        s = re.sub(rf"(?<![a-zа-я]){re.escape(alias)}(?![a-zа-я])", sym, s)
    s = re.sub(r"\s*([;,.])\s*", r"\1", s)
    s = re.sub(r"\s+", "", s)                         # "#,##0 ₽" == "#,##0₽"
    return "general" if s in ("", "general", "основной") else s


# --------------------------------------------------------------------------- colours

_DEFAULT_THEME = ["FFFFFF", "000000", "E7E6E6", "44546A", "4472C4", "ED7D31", "A5A5A5", "FFC000", "5B9BD5", "70AD47", "0563C1", "954F72"]
_THEME_TAGS = ["lt1", "dk1", "lt2", "dk2", "accent1", "accent2", "accent3", "accent4", "accent5", "accent6", "hlink", "folHlink"]


def _theme_palette(wb) -> list[str]:
    try:
        root = ET.fromstring(wb.loaded_theme)
    except Exception:
        return _DEFAULT_THEME
    ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
    scheme = root.find(".//a:clrScheme", ns)
    if scheme is None:
        return _DEFAULT_THEME
    out = []
    for i, tag in enumerate(_THEME_TAGS):
        el = scheme.find(f"a:{tag}", ns)
        val = None
        if el is not None and len(el):
            child = el[0]
            val = child.get("val") if child.tag.endswith("srgbClr") else child.get("lastClr")
        out.append((val or _DEFAULT_THEME[i]).upper())
    return out


def _apply_tint(rgb: str, tint: float) -> str:
    if not tint:
        return rgb
    r, g, b = (int(rgb[i:i + 2], 16) / 255 for i in (0, 2, 4))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    l = l * (1 + tint) if tint < 0 else l * (1 - tint) + tint
    r, g, b = colorsys.hls_to_rgb(h, min(1.0, max(0.0, l)), s)
    return "".join(f"{round(c * 255):02X}" for c in (r, g, b))


def resolve_color(color, palette) -> str | None:
    """RGB / theme(+tint) / indexed colour -> 'RRGGBB' (None when it cannot be resolved)."""
    if color is None:
        return None
    try:
        kind = color.type
        if kind == "rgb":
            value = color.rgb
            if not isinstance(value, str) or len(value) < 6:
                return None
            return value[-6:].upper()
        if kind == "theme":
            idx = int(color.theme)
            base = palette[idx] if idx < len(palette) else None
            return _apply_tint(base, float(color.tint or 0)) if base else None
        if kind == "indexed":
            idx = int(color.indexed)
            if idx in (64, 65):  # system foreground / background
                return None
            raw = COLOR_INDEX[idx] if idx < len(COLOR_INDEX) else None
            return raw[-6:].upper() if raw else None
    except Exception:
        return None
    return None


def _same_color(a: str | None, b: str | None) -> bool:
    if a is None or b is None:
        return a == b
    return all(abs(int(a[i:i + 2], 16) - int(b[i:i + 2], 16)) <= COLOR_TOLERANCE for i in (0, 2, 4))


def _fill_color(cell, palette):
    f = cell.fill
    if f is None or f.fill_type != "solid":
        return None
    return resolve_color(f.fgColor, palette)


def _align(cell):
    h = cell.alignment.horizontal
    return None if h in (None, "general") else h


# --------------------------------------------------------------------------- ranges

def _col_row(coord: str) -> tuple[int, int]:
    m = re.match(r"([A-Z]+)(\d+)$", coord)
    n = 0
    for ch in m.group(1):
        n = n * 26 + ord(ch) - 64
    return n, int(m.group(2))


def to_ranges(coords: list[str]) -> list[str]:
    """['B2','C2','B3','C3','F9'] -> ['B2:C3','F9']: adjacent cells merged into rectangles."""
    cells = sorted({_col_row(c) for c in coords}, key=lambda t: (t[1], t[0]))
    rows: dict[int, list[tuple[int, int]]] = {}
    for col, row in cells:  # horizontal runs per row
        runs = rows.setdefault(row, [])
        if runs and runs[-1][1] == col - 1:
            runs[-1] = (runs[-1][0], col)
        else:
            runs.append((col, col))
    rects: list[list[int]] = []  # c1, c2, r1, r2
    open_rects: dict[tuple[int, int], list[int]] = {}
    for row in sorted(rows):
        current = {}
        for run in rows[row]:
            rect = open_rects.get(run)
            if rect and rect[3] == row - 1:
                rect[3] = row
            else:
                rect = [run[0], run[1], row, row]
                rects.append(rect)
            current[run] = rect
        open_rects = current
    rects.sort(key=lambda r: (r[2], r[0]))
    out = []
    for c1, c2, r1, r2 in rects:
        a, b = f"{get_column_letter(c1)}{r1}", f"{get_column_letter(c2)}{r2}"
        out.append(a if a == b else f"{a}:{b}")
    return out


# --------------------------------------------------------------------------- grouping / messages

class _Collector:
    def __init__(self):
        self.groups: dict[tuple, dict] = {}
        self.order: list[tuple] = []

    def cell(self, sheet, category, coord, key="", expected=None, actual=None, **meta):
        k = (sheet, category, key)
        g = self.groups.get(k)
        if g is None:
            g = self.groups[k] = {"sheet": sheet, "category": category, "key": key, "cells": [], "count": 0, "meta": meta}
            self.order.append(k)
        g["count"] += 1
        g["coords"] = g.get("coords", []) + [coord]
        if len(g["cells"]) < MAX_DETAIL_CELLS:
            g["cells"].append({"cell": coord, "expected": expected, "actual": actual})

    def sheet_level(self, sheet, category, message, hint=""):
        k = (sheet, category, message)
        if k not in self.groups:
            self.groups[k] = {"sheet": sheet, "category": category, "key": message, "cells": [], "count": 1, "meta": {}, "plain": (message, hint)}
            self.order.append(k)


_CELL_TEXT = {
    "value": ("неверные значения", "Проверьте содержимое ячеек: ошибки в данных или опечатки.", None),
    "formula": ("неверные формулы", "Используйте формулы, как в задании (начинаются со знака «=»), а не готовые числа. Результат должен совпадать с эталоном.", None),
    "number_format": ("неверный числовой формат", "Выделите ячейки → Формат ячеек → вкладка «Число» (Excel: Ctrl+1, Р7-Офис/LibreOffice: Формат → Ячейки).", "Ожидался: «{exp}»"),
    "bold": ("нужен полужирный шрифт", "Выделите ячейки и нажмите Ctrl+B.", None),
    "italic": ("нужен курсив", "Выделите ячейки и нажмите Ctrl+I.", None),
    "fill": ("неверная заливка", "Выделите диапазон → «Цвет заливки» (Excel: Главная; Р7-Офис/LibreOffice: Формат → Ячейки → Фон).", "Ожидался цвет #{exp}"),
    "align": ("неверное выравнивание", "Выделите ячейки → выравнивание на панели инструментов или в Формат ячеек → Выравнивание.", "Ожидалось выравнивание: {exp}"),
}


def _human_align(a):
    return {"left": "по левому краю", "right": "по правому краю", "center": "по центру", "justify": "по ширине"}.get(a, str(a))


def _group_message(g) -> dict:
    sheet, category = g["sheet"], g["category"]
    if "plain" in g:
        text, hint = g["plain"]
        return {"sheet": sheet, "category": category, "message": text, "hint": hint, "ranges": [], "count": 1, "cells": [], "truncated": False}
    label, hint, tail = _CELL_TEXT[category]
    ranges = to_ranges(g["coords"])
    shown = ranges[:MAX_RANGES_SHOWN]
    where = ", ".join(shown)
    if len(ranges) > MAX_RANGES_SHOWN:
        where += f" и ещё {len(ranges) - MAX_RANGES_SHOWN} диапазонов"
    noun = "в диапазоне" if len(ranges) == 1 else "в диапазонах"
    if len(ranges) == 1 and ":" not in ranges[0]:
        noun = "в ячейке"
    text = f"Лист «{sheet}»: {noun} {where} — {label}."
    if tail:
        exp = g["meta"].get("expected_text", g["key"])
        if category == "align":
            exp = _human_align(g["key"])
        text += " " + tail.format(exp=exp)
    return {
        "sheet": sheet, "category": category, "message": text, "hint": hint, "ranges": ranges,
        "count": g["count"], "cells": g["cells"], "truncated": g["count"] > len(g["cells"]),
    }


def _finish(col: _Collector) -> Diffs:
    groups = [_group_message(col.groups[k]) for k in col.order]
    messages = Diffs()
    for g in groups[:MAX_MESSAGES]:
        messages.append(f"{g['message']} {g['hint']}".strip())
    if len(groups) > MAX_MESSAGES:
        messages.append(f"…и ещё {len(groups) - MAX_MESSAGES} замечаний. Исправьте найденное и проверьте снова.")
    messages.groups = groups[:MAX_MESSAGES]
    return messages


# --------------------------------------------------------------------------- charts

def _chart_types(path: str) -> list[str]:
    types: list[str] = []
    with zipfile.ZipFile(path) as z:
        for name in sorted(z.namelist()):
            if name.startswith("xl/charts/chart") and name.endswith(".xml"):
                types += [m.decode() for m in _NS_CHART.findall(z.read(name))]
    return sorted(types)


# --------------------------------------------------------------------------- main

def compare_xlsx(expected_path: str, solution_path: str) -> Diffs:
    col = _Collector()

    exp_f = openpyxl.load_workbook(expected_path)                 # formulas
    exp_v = openpyxl.load_workbook(expected_path, data_only=True)  # cached values
    sol_f = openpyxl.load_workbook(solution_path)
    sol_v = openpyxl.load_workbook(solution_path, data_only=True)
    pal_e, pal_s = _theme_palette(exp_f), _theme_palette(sol_f)

    scanned = 0
    for ws_e in exp_f.worksheets:
        title = ws_e.title
        if title not in sol_f.sheetnames:
            col.sheet_level(title, "sheet", f"Не найден лист «{title}». Проверьте название листа.", "Названия листов должны совпадать с заданием.")
            continue
        ws_s, ws_ev, ws_sv = sol_f[title], exp_v[title], sol_v[title]

        for row in ws_e.iter_rows():
            for ce in row:
                scanned += 1
                if scanned > MAX_CELLS:
                    col.sheet_level(title, "size", "Таблица слишком большая для автоматической проверки.", "Оставьте только данные задания.")
                    return _finish(col)
                if ce.value is None and not ce.has_style:
                    continue
                cs = ws_s[ce.coordinate]
                coord = ce.coordinate

                if ce.value is not None:
                    if _is_formula(ce.value):
                        if not _is_formula(cs.value):
                            if not _same_value(ws_ev[coord].value, cs.value):
                                col.cell(title, "formula", coord, expected=str(ce.value), actual=_show(cs.value) + " (не формула)")
                        elif _norm_formula(ce.value) != _norm_formula(cs.value):
                            ev, sv = ws_ev[coord].value, ws_sv[coord].value
                            if ev is None or sv is None or not _same_value(ev, sv):
                                col.cell(title, "formula", coord, expected=str(ce.value), actual=str(cs.value))
                    elif not _same_value(ce.value, cs.value):
                        col.cell(title, "value", coord, expected=_show(ce.value), actual=_show(cs.value))

                if normalize_number_format(ce.number_format) != "general":
                    if normalize_number_format(ce.number_format) != normalize_number_format(cs.number_format):
                        col.cell(title, "number_format", coord, key=normalize_number_format(ce.number_format),
                                 expected=ce.number_format, actual=cs.number_format, expected_text=ce.number_format)
                if ce.font.b and not cs.font.b:
                    col.cell(title, "bold", coord, expected="полужирный", actual="обычный")
                if ce.font.i and not cs.font.i:
                    col.cell(title, "italic", coord, expected="курсив", actual="обычный")
                exp_fill = _fill_color(ce, pal_e)
                if ce.fill.fill_type == "solid" and exp_fill is not None:
                    got = _fill_color(cs, pal_s)
                    if not _same_color(exp_fill, got):
                        col.cell(title, "fill", coord, key=exp_fill, expected="#" + exp_fill, actual=("#" + got) if got else "нет заливки", expected_text=exp_fill)
                if _align(ce) and _align(ce) != _align(cs):
                    col.cell(title, "align", coord, key=_align(ce), expected=_human_align(_align(ce)), actual=_human_align(_align(cs)) if _align(cs) else "по умолчанию")

        sol_merged = {str(r) for r in ws_s.merged_cells.ranges}
        for r in ws_e.merged_cells.ranges:
            if str(r) not in sol_merged:
                col.sheet_level(title, "merge", f"Лист «{title}»: не объединены ячейки {r}.", "Выделите диапазон → «Объединить ячейки».")
        if ws_e.freeze_panes and ws_e.freeze_panes != ws_s.freeze_panes:
            col.sheet_level(title, "freeze", f"Лист «{title}»: не закреплена область {ws_e.freeze_panes}.", "Вид → Закрепить области.")
        if ws_e.auto_filter.ref and ws_e.auto_filter.ref != ws_s.auto_filter.ref:
            col.sheet_level(title, "filter", f"Лист «{title}»: не включён автофильтр {ws_e.auto_filter.ref}.", "Выделите заголовок таблицы → Данные → Автофильтр.")
        if len(ws_e.conditional_formatting) > len(ws_s.conditional_formatting):
            col.sheet_level(title, "cond", f"Лист «{title}»: не хватает условного форматирования.", "Формат → Условное форматирование.")
        if len(ws_e.data_validations.dataValidation) > len(ws_s.data_validations.dataValidation):
            col.sheet_level(title, "validation", f"Лист «{title}»: не хватает проверки данных.", "Данные → Проверка данных.")
        for letter, dim in ws_e.column_dimensions.items():
            if dim.hidden and not ws_s.column_dimensions[letter].hidden:
                col.sheet_level(title, "hidden", f"Лист «{title}»: должен быть скрыт столбец {letter}.", "ПКМ по заголовку столбца → Скрыть.")

    exp_charts, sol_charts = _chart_types(expected_path), _chart_types(solution_path)
    for t in sorted(set(exp_charts)):
        if sol_charts.count(t) < exp_charts.count(t):
            kind = t.replace("Chart", "")
            col.sheet_level("", "chart", f"Не хватает диаграммы типа «{kind}».", "Вставка → Диаграмма.")
    return _finish(col)
