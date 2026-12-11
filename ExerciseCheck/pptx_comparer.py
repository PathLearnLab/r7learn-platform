"""Сравнение презентации ученика с эталоном (python-pptx)."""
from pptx import Presentation
from pptx.util import Emu

MAX_DIFFS = 30


def _text(shape):
    if not getattr(shape, "has_text_frame", False):
        return ""
    return "\n".join(p.text.strip() for p in shape.text_frame.paragraphs if p.text.strip())


def _slide_text(slide):
    return [t for t in (_text(s) for s in slide.shapes) if t]


def _kinds(slide):
    pics = tables = charts = 0
    for s in slide.shapes:
        if s.shape_type == 13:
            pics += 1
        if getattr(s, "has_table", False) and s.has_table:
            tables += 1
        if getattr(s, "has_chart", False) and s.has_chart:
            charts += 1
    return pics, tables, charts


def _norm(s):
    return " ".join(s.lower().split())


def compare_pptx(expected_path, solution_path):
    """Возвращает список различий (пустой — работа совпадает)."""
    diffs = []

    def add(msg):
        if len(diffs) < MAX_DIFFS:
            diffs.append(msg)

    exp = Presentation(expected_path)
    sol = Presentation(solution_path)
    e_slides, s_slides = list(exp.slides), list(sol.slides)

    if len(e_slides) != len(s_slides):
        add(f"Количество слайдов: ожидалось {len(e_slides)}, получено {len(s_slides)}")

    for i, (e, s) in enumerate(zip(e_slides, s_slides), start=1):
        e_txt, s_txt = [_norm(t) for t in _slide_text(e)], [_norm(t) for t in _slide_text(s)]
        for t in e_txt:
            if t not in s_txt:
                add(f"Слайд {i}: не найден текст «{t[:60]}»")
        if e.slide_layout.name != s.slide_layout.name:
            add(f"Слайд {i}: макет «{s.slide_layout.name}», ожидался «{e.slide_layout.name}»")
        ep, et, ec = _kinds(e)
        sp, st, sc = _kinds(s)
        if sp < ep:
            add(f"Слайд {i}: изображений {sp}, ожидалось не меньше {ep}")
        if st < et:
            add(f"Слайд {i}: таблиц {st}, ожидалось не меньше {et}")
        if sc < ec:
            add(f"Слайд {i}: диаграмм {sc}, ожидалось не меньше {ec}")
        e_notes = _norm(e.notes_slide.notes_text_frame.text) if e.has_notes_slide else ""
        s_notes = _norm(s.notes_slide.notes_text_frame.text) if s.has_notes_slide else ""
        if e_notes and not s_notes:
            add(f"Слайд {i}: отсутствуют заметки докладчика")

    return diffs
