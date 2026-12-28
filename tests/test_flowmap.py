"""flowmap (staged pipeline chart) and the `Map:` corner locator."""
import pytest
from pptx import Presentation
from pptx.shapes.connector import Connector
from pptx.util import Inches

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


# two offline stages on top, a narrower one below them, the online stage at the bottom
STACKED = """#### Overview

```flowmap
panel: One | tag: Offline | row: 1
- Texts | at: 1,1.5 | db
- Types | at: 2,1.5 | db
panel: Two | tag: Offline | row: 1
- Counts | at: 1,1 | db
- Weather | at: 1,2 | db
- Model | at: 2,1.5 | db
- Reasons | at: 3,1.5
panel: Three | tag: Offline | row: 2 | x: 45-80
- Errors | db
- Scenes | db
panel: Four | tag: Online | row: 3 | tone: 2
- Ask | at: 1,1.5
- Split | at: 2,1.5
- Crowds | at: 3,1
- Places | at: 4,1
- Rules | at: 3,2
- News | at: 4,2
- Answer | at: 5,1.5
group: Tools | Crowds, Places, Rules, News
Texts -> Types
Counts -> Model
Weather -> Model
Model -> Reasons
Model -> Errors
Errors -> Scenes
Ask -> Split
Split -> Tools
Tools -> Answer
Types ~> Split
Model ~> Crowds
Reasons ~> Crowds
Scenes ~> Crowds
legend: data | offline product used online
```

"""


def build(tmp_path, body, chart=CHART):
    src, out = tmp_path / "d.md", tmp_path / "d.pptx"
    src.write_text(HEAD + chart + body, encoding="utf-8")
    main(["build", str(src), "-o", str(out)])
    assert check(out)["ok"]
    return list(Presentation(str(out)).slides)[2:]


def nodes(slide):
    return {sh.name.split(":")[2]: sh for sh in slide.shapes if sh.name.startswith("flowmap:")}


def states(slide):
    return {sh.name.split(":")[2]: sh.name.split(":")[1] for sh in slide.shapes if sh.name.startswith("flowmap:")}


def box(shape):
    return shape.left, shape.top, shape.left + shape.width, shape.top + shape.height


def frame(slide, title):
    """Frame of a stage: the rectangle that starts just above and left of its title text."""
    text = next(sh for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text == title)
    return box(min((sh for sh in slide.shapes if not sh.name.startswith("flow") and sh.width > text.width
                    and 0 < text.left - sh.left < Inches(0.2) and 0 < text.top - sh.top < Inches(0.1)),
                   key=lambda sh: sh.width))


def lines(slide):
    """(x1, y1, x2, y2, has an arrow head, is dashed) of every connector, from its start to its end."""
    return [(sh.begin_x, sh.begin_y, sh.end_x, sh.end_y, "tailEnd" in sh._element.xml, "prstDash" in sh._element.xml)
            for sh in slide.shapes if isinstance(sh, Connector)]


def crossed(slide, areas):
    """Names of the areas a line runs through (touching a border does not count)."""
    return {name for name, (left, top, right, bottom) in areas.items() for x1, y1, x2, y2, _, _ in lines(slide)
            if min(x1, x2) < right - 20 and max(x1, x2) > left + 20 and min(y1, y2) < bottom - 20 and max(y1, y2) > top + 20}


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


def test_cylinder_text_sits_between_the_lid_and_the_bottom(tmp_path):
    slide = build(tmp_path, "", STACKED)[0]
    for name in ("Texts", "Counts", "Errors"):
        can = nodes(slide)[name]
        lid = can.adjustments[0] * min(can.width, can.height)
        text = next(sh for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text == name)
        assert text.top >= can.top + lid
        assert text.top + text.height < can.top + can.height


def test_lines_between_rows_keep_clear_of_the_stages_in_between(tmp_path):
    slide = build(tmp_path, "", STACKED)[0]
    left, top, right, bottom = frame(slide, "Three")
    drops = [ln for ln in lines(slide) if ln[0] == ln[2] and min(ln[1], ln[3]) < top and max(ln[1], ln[3]) > bottom]
    assert len(drops) == 3 and all(ln[5] for ln in drops)     # Types, Model and Reasons to the online stage
    assert all(not left < ln[0] < right for ln in drops)
    assert crossed(slide, {name: box(sh) for name, sh in nodes(slide).items()}) == set()


def test_lines_run_around_the_other_nodes_of_a_column(tmp_path):
    chart = ("#### O\n\n```flowmap\npanel: Top\n- A | at: 1,1\n- B | at: 1,2\n- C | at: 2,1.5\n"
             "panel: Low | row: 2\n- D | at: 1,1.5\n- E | at: 2,1\n- F | at: 2,2\nA ~> F\n```\n\n")
    slide = build(tmp_path, "", chart)[0]
    a, f = box(nodes(slide)["A"]), box(nodes(slide)["F"])
    assert crossed(slide, {name: box(sh) for name, sh in nodes(slide).items()}) == set()
    assert any(abs(ln[0] - a[2]) < 20 and a[1] < ln[1] < a[3] for ln in lines(slide))                 # out at the right
    assert any(ln[4] and abs(ln[2] - f[0]) < 20 and ln[0] < f[0] and f[1] < ln[3] < f[3] for ln in lines(slide))


def test_separate_stretches_on_one_level_stay_separate(tmp_path):
    chart = ("#### O\n\n```flowmap\npanel: Top | x: 5-55\n- A\npanel: Mid | row: 2\n- B\n- C\n"
             "panel: Low | row: 3 | x: 0-60\n- D\n- E\n- F | at: 3,1\n- G | at: 3,2\n- H | at: 4,1\nA -> G\n```\n\n")
    slide = build(tmp_path, "", chart)[0]      # the line leaves A and reaches G on the same vertical
    assert crossed(slide, {"Mid": frame(slide, "Mid")}) == set()


def test_first_node_of_a_lower_stage_is_entered_from_the_left(tmp_path):
    slide = build(tmp_path, "", STACKED)[0]
    errors, stage = box(nodes(slide)["Errors"]), frame(slide, "Three")
    (x1, y1, x2, y2, _, _), = [ln for ln in lines(slide) if ln[4] and abs(ln[2] - errors[0]) < 20]
    assert y1 == y2 and errors[1] < y2 < errors[3]
    assert x1 < stage[0]


def test_group_is_one_box_that_edges_meet_at_the_height_of_the_node(tmp_path):
    slide = build(tmp_path, "", STACKED)[0]
    group = box(next(sh for sh in slide.shapes if sh.name == "flowgroup:Tools"))
    for name in ("Crowds", "Places", "Rules", "News"):
        inner = box(nodes(slide)[name])
        assert group[0] < inner[0] and group[1] < inner[1] and inner[2] < group[2] and inner[3] < group[3]
    split, answer = box(nodes(slide)["Split"]), box(nodes(slide)["Answer"])
    flat = [ln for ln in lines(slide) if ln[4] and ln[1] == ln[3]]
    assert any(abs(ln[0] - split[2]) < 20 and abs(ln[2] - group[0]) < 20 for ln in flat)
    assert any(abs(ln[0] - group[2]) < 20 and abs(ln[2] - answer[0]) < 20
               and abs(ln[1] - (answer[1] + answer[3]) / 2) < 20 for ln in flat)


def test_locator_treats_a_group_as_all_of_its_nodes(tmp_path):
    tools = ("Crowds", "Places", "Rules", "News")
    whole, one, last = build(tmp_path, "#### A\n\nMap: Tools\n\n- a\n\n#### B\n\nMap: Places\n\n- a\n\n"
                                       "#### C\n\nMap: Answer\n\n- a\n", STACKED)[1:]
    assert states(whole) == {"Ask": "done", "Split": "done", **dict.fromkeys(tools, "now"), "Answer": "next"}
    assert states(one) == {"Ask": "done", "Split": "done", **dict.fromkeys(tools, "next"), "Places": "now", "Answer": "next"}
    assert states(last) == {"Ask": "done", "Split": "done", **dict.fromkeys(tools, "done"), "Answer": "now"}


def test_node_right_below_another_gets_one_straight_arrow(tmp_path):
    chart = "#### O\n\n```flowmap\npanel: P\n- A | at: 1,1\n- B | at: 1,2\n- C | at: 2,1\nA -> B\nA -> C\n```\n\n"
    slide = build(tmp_path, "", chart)[0]
    a, b = box(nodes(slide)["A"]), box(nodes(slide)["B"])
    (x1, y1, x2, y2, _, _), = [ln for ln in lines(slide) if ln[4] and ln[0] == ln[2]]
    assert abs(y1 - a[3]) < 20 and abs(y2 - b[1]) < 20 and a[0] < x1 < a[2]


def test_legend_needs_a_free_place(tmp_path):
    texts = [sh.text_frame.text for sh in build(tmp_path, "", STACKED)[0].shapes if sh.has_text_frame]
    assert "offline product used online" in texts
    with pytest.raises((ValueError, SystemExit)):
        build(tmp_path, "", STACKED.replace(" | x: 45-80", ""))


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


@pytest.mark.parametrize("body", [
    "- A", "panel: P\n- A\n- A", "panel: P\n- A\nA -> B", "panel: P\n- A\nwhat",
    "group: G | A", "panel: P\n- A\ngroup: G | A, B", "panel: P\n- A\ngroup: A | A",
    "panel: P | x: 10-40\n- A\npanel: Q\n- B", "panel: P | x: 10-40\n- A\npanel: Q | x: 30-60\n- B",
    "panel: P | x: 40\n- A", "panel: P | x: 60-120\n- A"])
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
