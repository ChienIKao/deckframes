"""flowmap (staged pipeline chart) and the `Map:` corner locator."""
import pytest
from pptx import Presentation

from deckframes.check import check
from deckframes.cli import main
from deckframes.layout import degrade
from deckframes.markdown import Block, parse_component, parse_markdown

HEAD = "---\ntheme: academic\noutline: false\nclosing: false\n---\n\n# T\n\n## 章 | Ch\n\n### 節\n\n"
CHART = """#### Overview

```flowmap
panel: Stage 1 Train | tag: Offline | row: 1
- Data | hourly | at: 1,1.5 | db
- Clean | at: 2,1
- Label | at: 2,2
- Model | at: 3,1.5 | db
panel: Stage 2 Answer | tag: Online | row: 2 | tone: 2
- Question
- Predict
- Report
Data -> Clean
Data -> Label
Clean -> Model
Label -> Model
Question -> Predict
Predict -> Report
Model ~> Predict
```

"""


def build(tmp_path, body):
    src, out = tmp_path / "d.md", tmp_path / "d.pptx"
    src.write_text(HEAD + CHART + body, encoding="utf-8")
    main(["build", str(src), "-o", str(out)])
    assert check(out)["ok"]
    return list(Presentation(str(out)).slides)[2:]


def nodes(slide):
    return {sh.name.split(":")[2]: sh for sh in slide.shapes if sh.name.startswith("flowmap:")}


def states(slide):
    return {sh.name.split(":")[2]: sh.name.split(":")[1] for sh in slide.shapes if sh.name.startswith("flowmap:")}


def test_chart_runs_left_to_right_with_rows_stacked(tmp_path):
    chart = nodes(build(tmp_path, "")[0])
    assert chart["Data"].left < chart["Clean"].left < chart["Model"].left
    assert chart["Question"].left < chart["Predict"].left < chart["Report"].left
    upper = max(chart[n].top + chart[n].height for n in ("Data", "Clean", "Label", "Model"))
    assert upper < min(chart[n].top for n in ("Question", "Predict", "Report"))


def test_locator_marks_current_passed_and_upcoming_nodes(tmp_path):
    slide = build(tmp_path, "#### Labels\n\nMap: Label\n\n- a\n- b\n")[1]
    assert states(slide) == {"Data": "done", "Clean": "next", "Label": "now", "Model": "next"}
    title = next(sh for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text.endswith("Labels"))
    assert title.left + title.width < min(sh.left for sh in nodes(slide).values())


def test_panel_title_shows_the_whole_stage(tmp_path):
    slide = build(tmp_path, "#### Result\n\nMap: Stage 2 Answer\n\n- a\n")[1]
    assert states(slide) == {"Question": "done", "Predict": "done", "Report": "done"}


def test_locator_nodes_are_centred_whatever_row_they_use(tmp_path):
    body = "#### Late\n\nMap: B\n\n- a\n"
    src, out = tmp_path / "c.md", tmp_path / "c.pptx"
    src.write_text(HEAD + "#### O\n\n```flowmap\npanel: P\n- A | at: 1,2\n- B | at: 2,2\nA -> B\n```\n\n" + body,
                   encoding="utf-8")
    main(["build", str(src), "-o", str(out)])
    late = list(Presentation(str(out)).slides)[3]
    frame = next(sh for sh in late.shapes if sh.width > nodes(late)["A"].width * 2 and sh.height > nodes(late)["A"].height
                 and sh.left < nodes(late)["A"].left and sh.top < nodes(late)["A"].top)
    a = nodes(late)["A"]
    assert a.top + a.height < frame.top + frame.height


def test_locator_survives_page_splits(tmp_path):
    long = "\n".join(f"- point {i} " + "word " * 30 for i in range(14))
    slides = build(tmp_path, f"#### Long\n\nMap: Clean\n\n{long}\n")[1:]
    assert len(slides) > 1
    assert all(states(s)["Clean"] == "now" for s in slides)


@pytest.mark.parametrize("line", ["Map: Nowhere", "Map: Clean, Predict"])
def test_unknown_or_mixed_nodes_are_rejected(tmp_path, line):
    with pytest.raises((ValueError, SystemExit)):
        build(tmp_path, f"#### X\n\n{line}\n\n- a\n")


@pytest.mark.parametrize("body", ["- A", "panel: P\n- A\n- A", "panel: P\n- A\nA -> B", "panel: P\n- A\nwhat"])
def test_bad_chart_lines_are_rejected(body):
    with pytest.raises(ValueError):
        parse_component("flowmap", "", body)


def test_map_line_is_not_slide_text():
    doc = parse_markdown(HEAD + CHART + "#### X\n\nMap: Data、Clean\n\n- a\n")
    slide = doc.sections[0].subsections[0].slides[1]
    assert slide.locate == ["Data", "Clean"]
    assert [b.kind for b in slide.blocks] == ["bullets"]


def test_map_paragraph_without_a_flowmap_stays_text(tmp_path):
    doc = parse_markdown(HEAD + "#### X\n\nMap: Taipei\n")
    slide = doc.sections[0].subsections[0].slides[0]
    assert slide.locate == []
    assert [(b.kind, b.data) for b in slide.blocks] == [("para", "Map: Taipei")]


def test_template_engine_keeps_the_stages_as_a_table():
    chart = parse_component("flowmap", "", "panel: P | tag: Offline\n- A | first\n- B\nA -> B")
    (table,) = degrade([Block("component", chart)])
    assert table.kind == "table"
    assert table.data["rows"] == [["Stage", "Step", "Note"], ["P (Offline)", "A", "first"], ["P (Offline)", "B", ""]]
