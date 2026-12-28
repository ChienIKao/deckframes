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


# the third stage beside the first two, its nodes one below the other
TALL = (STACKED.replace("row: 1\n- Counts", "row: 2 | x: 0-70\n- Counts").replace("row: 1\n- Texts", "row: 1 | x: 0-70\n- Texts")
        .replace("row: 2 | x: 45-80", "row: 1-2 | x: 73-100 | dir: tb"))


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


def seen(slide, near=4000):
    """(from, to, is dashed) of the links a reader finds: from every arrow head back along all lines joined to it."""
    boxes = {sh.name.split(":")[-1]: box(sh) for sh in slide.shapes if sh.name.startswith("flow")}
    parts = [ln for ln in lines(slide) if ln[1] > min(b[1] for b in boxes.values()) - Inches(0.35)]    # not the legend

    def on(x, y, ln):
        return (min(ln[0], ln[2]) - near < x < max(ln[0], ln[2]) + near and min(ln[1], ln[3]) - near < y < max(ln[1], ln[3]) + near)

    def at(x, y):
        return {name for name, (left, top, right, bottom) in boxes.items()
                if left - near < x < right + near and top - near < y < bottom + near
                and min(abs(x - left), abs(x - right), abs(y - top), abs(y - bottom)) < near}

    found = set()
    for head in (ln for ln in parts if ln[4]):
        joined, todo = [], [head]
        while todo:
            a = todo.pop()
            joined.append(a)
            todo += [b for b in parts if b[5] == head[5] and b not in joined + todo
                     and (on(*a[:2], b) or on(*a[2:4], b) or on(*b[:2], a) or on(*b[2:4], a))]
        starts = {name for ln in joined for name in at(*ln[:2]) | (set() if ln[4] else at(*ln[2:4]))}
        found |= {(a, b, head[5]) for b in at(*head[2:4]) for a in starts - {b}}
    return found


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


def test_legend_stands_beside_the_title(tmp_path):
    slide = build(tmp_path, "", STACKED.replace("Overview", "Overview of all the stages of the system and of the way they work"))[0]
    text = {sh.text_frame.text: box(sh) for sh in slide.shapes if sh.has_text_frame}
    title = next(b for t, b in text.items() if t.endswith("the way they work"))
    legend = [text["data"], text["offline product used online"]]
    assert title[2] < legend[0][0] < legend[1][0]
    assert all(b[3] < frame(slide, "One")[1] + Inches(0.05) for b in legend)


def test_stage_over_two_rows_runs_downwards(tmp_path):
    chart, step = build(tmp_path, "#### Step\n\nMap: Scenes\n\n- a\n", TALL)
    one, two, three, four = (frame(chart, t) for t in ("One", "Two", "Three", "Four"))
    assert abs(three[1] - one[1]) < 20 and abs(three[3] - two[3]) < 20 and three[0] > max(one[2], two[2])
    assert abs(four[0] - one[0]) < 20 and abs(four[2] - three[2]) < 20 and four[1] > two[3]      # nothing left open
    errors, scenes = nodes(chart)["Errors"], nodes(chart)["Scenes"]
    assert abs(errors.left - scenes.left) < 20 and errors.top + errors.height < scenes.top
    assert crossed(chart, {name: box(sh) for name, sh in nodes(chart).items()}) == set()
    small = nodes(step)
    assert small["Errors"].top == small["Scenes"].top and small["Errors"].left < small["Scenes"].left


def rows(*links, top="- A | at: 1,1\n- B | at: 1,2\n- C | at: 2,1\n- D | at: 2,2", low="- E\n- F\n- G"):
    return f"#### O\n\n```flowmap\npanel: Top\n{top}\npanel: Low | row: 2\n{low}\n" + "\n".join(links) + "\n```\n\n"


@pytest.mark.parametrize("links, message", [
    (["E -> G"], "run behind 'F'"),                     # straight through the node in between
    (["C -> A"], "run behind"),                          # backwards: the arrow would be hidden
    (["A -> D", "B -> C"], "run over each other")])     # reads as if A led to C and B to D as well
def test_line_that_would_mislead_is_refused(tmp_path, links, message):
    with pytest.raises((ValueError, SystemExit), match=message):
        build(tmp_path, "", rows(*links))


def test_line_across_a_stage_is_refused(tmp_path):
    chart = ("#### O\n\n```flowmap\npanel: P | x: 10-40\n- A\npanel: Tall | row: 1-2 | x: 45-100\n- B\n"
             "panel: Q | row: 2 | x: 14-40\n- C\npanel: R | row: 3\n- D\nB -> A\n```\n\n")
    slide = build(tmp_path, "", chart)[0]
    assert crossed(slide, {"Q": frame(slide, "Q")}) == set()
    with pytest.raises((ValueError, SystemExit), match="cross 'Q'"):
        build(tmp_path, "", chart.replace("x: 14-40", "x: 0-40"))


def test_line_does_not_pass_through_a_group_of_others(tmp_path):
    with pytest.raises((ValueError, SystemExit), match="run behind 'Tools'"):
        build(tmp_path, "", STACKED.replace("Types ~> Split", "Split -> Answer"))


TWO_ROWS = "panel: Top\n- X\n- A\n- B\npanel: Low | row: 2\n- Y\n- C\n- D\n"
READABLE = {
    "stages with groups": STACKED.split("```flowmap\n")[1].split("```")[0],
    "stage over two rows": TALL.split("```flowmap\n")[1].split("```")[0],
    "all links of two pairs": "panel: P\n- A | at: 1,1\n- B | at: 1,2\n- C | at: 2,1\n- D | at: 2,2\nA -> C\nA -> D\nB -> C\nB -> D",
    "straight across and crossed": TWO_ROWS + "A -> C\nB -> D\nX ~> D\nB ~> Y",
    "crossed": TWO_ROWS + "A -> D\nB -> C",
    "solid and dashed to one node": TWO_ROWS + "A -> D\nB ~> D\nX ~> C",
    "back up": TWO_ROWS + "C ~> B\nB -> D\nD ~> X",
    "past a node of the column": "panel: P\n- A | at: 1,1\n- B | at: 1,2\n- C | at: 2,1\n- D | at: 3,1\nA -> C\nC -> D\nB ~> D",
    "around the node below": "panel: P\n- A | at: 1,1\n- B | at: 1,2\n- C | at: 2,1.5\npanel: Q | row: 2\n- E\n- F\nA -> E\nA ~> F",
    "side by side": ("panel: Top\n- A\n- B\npanel: Left | row: 2\n- L\npanel: Right | row: 2\n- D | at: 1,1\n- E | at: 1,2\n"
                     "A ~> D\nB ~> E"),
    "wide group above a node": ("panel: Top | x: 0-65\n- A | at: 1,1\n- B | at: 3,1\n- C | at: 2,2\n- D | at: 4,1\ngroup: G | A, B\n"
                                "panel: Low | row: 2\n- E\n- F\nG ~> F"),
    "fork and join downwards": ("panel: One | x: 0-70\n- X\npanel: Two | row: 2 | x: 0-70\n- Y\npanel: Tall | row: 1-2 | x: 73-100 | dir: tb\n"
                                "- Data | at: 1,1.5 | db\n- Clean | at: 2,1\n- Label | at: 2,2\n- Model | at: 3,1.5 | db\n"
                                "Data -> Clean\nData -> Label\nClean -> Model\nLabel -> Model\nY ~> Data"),
}


@pytest.mark.parametrize("chart", READABLE.values(), ids=READABLE)
def test_drawing_reads_as_the_links_of_the_chart(tmp_path, chart):
    slide = build(tmp_path, "", f"#### O\n\n```flowmap\n{chart}\n```\n\n")[0]
    assert seen(slide) == {(e["from"], e["to"], e["dashed"]) for e in parse_component("flowmap", "", chart)["edges"]}
    assert crossed(slide, {name: box(sh) for name, sh in nodes(slide).items()}) == set()


def test_corner_map_has_room_for_lines_that_fit_in_the_chart(tmp_path):
    chart = "#### O\n\n```flowmap\npanel: P\n- A | at: 1,1\n- B | at: 1,2\n- C | at: 2,3\n- D | at: 2,4\nA -> C\nB -> D\n```\n\n"
    for slide in build(tmp_path, "#### Step\n\nMap: P\n\n- a\n", chart):
        assert seen(slide) == {("A", "C", False), ("B", "D", False)}


def test_nodes_and_groups_stay_inside_their_stage(tmp_path):
    chart = ("#### O\n\n```flowmap\npanel: One\n- A | at: 1,1\n- B | at: 1,2\npanel: Two | row: 2\n- C | at: 1,1\n- D | at: 1,2\n"
             "panel: Three | row: 3 | tag: Online\n- Top | at: 1,1 | db\n- Low | at: 2,3 | db\n- E | at: 3,1 | db\n- F | at: 4,1 | db\n"
             "group: First | Top\ngroup: Last | E, F\nTop -> E\n```\n\n")
    whole, *maps = build(tmp_path, "#### S\n\nMap: Top\n\n- a\n\n#### T\n\nMap: Low\n\n- a\n", chart)
    for slide in (whole, *maps):
        left, top, right, bottom = frame(slide, "Three")
        words = next(sh for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text == "Three")
        for name in ("Top", "Low", "E", "F"):
            b = box(nodes(slide)[name])
            assert left < b[0] and words.top + words.height < b[1] + Inches(0.03) and b[2] < right and b[3] < bottom
    groups = [box(sh) for sh in whole.shapes if sh.name.startswith("flowgroup:")]
    top, bottom = frame(whole, "Three")[1::2]
    assert len(groups) == 2 and all(top + Inches(0.3) < g[1] and g[3] < bottom for g in groups)    # below title and tag


@pytest.mark.parametrize("title, text_bottom", [
    ("Overview | System architecture", lambda sh: sh.top + Inches(0.27)),      # a subtitle at the top of its box
    ("Overview of all the stages of the system and of the way they work together",
     lambda sh: sh.top + sh.height / 2 + Inches(20 * 1.2 / 72))])               # two lines in the middle of theirs
def test_chart_starts_below_the_title(tmp_path, title, text_bottom):
    slide = build(tmp_path, "", STACKED.replace("Overview", title))[0]
    last = next(sh for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text.endswith(title.split(" | ")[-1]))
    assert text_bottom(last) < frame(slide, "One")[1]


def test_legend_stays_off_the_text_above_a_chart(tmp_path):
    long = "This sentence runs across the whole width of the slide, so that nothing else has a place beside it. " * 2
    src, out = tmp_path / "d.md", tmp_path / "d.pptx"
    src.write_text(HEAD.replace("closing: false", "closing: false\nvisual_below: true") + STACKED.replace("```flowmap", f"{long}\n\n```flowmap"),
                   encoding="utf-8")
    main(["build", str(src), "-o", str(out)])
    slide = list(Presentation(str(out)).slides)[2]
    text = next(sh for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text.startswith("This sentence"))
    legend = next(sh for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text == "data")
    assert text.top + text.height <= legend.top


def test_every_link_of_two_pairs_may_share_a_stretch(tmp_path):
    slide = build(tmp_path, "", rows("A -> C", "A -> D", "B -> C", "B -> D"))[0]
    assert sum(ln[4] for ln in lines(slide)) == 2      # one arrow head per target


def test_lines_to_two_nodes_of_a_column_stay_apart(tmp_path):
    slide = build(tmp_path, "", rows("B ~> E", "D ~> F", low="- E | at: 1,1\n- F | at: 1,2"))[0]
    drops = sorted(ln[0] for ln in lines(slide) if ln[0] == ln[2] and max(ln[1], ln[3]) > frame(slide, "Low")[1])
    assert len(drops) == 2 and drops[1] - drops[0] > Inches(0.07)


def test_line_from_below_arrives_at_the_bottom(tmp_path):
    slide = build(tmp_path, "", rows("F ~> D", "D -> G"))[0]
    d, f = box(nodes(slide)["D"]), box(nodes(slide)["F"])
    up, = [ln for ln in lines(slide) if ln[4] and ln[3] < ln[1]]
    assert abs(up[3] - d[3]) < 20 and d[0] < up[2] < d[2] and up[1] < f[1]
    down, = [ln for ln in lines(slide) if ln[0] == ln[2] and abs(ln[1] - d[3]) < 20]      # leaves beside the arrow
    assert abs(down[0] - up[0]) > Inches(0.1)


TITLED = """#### O

```flowmap
panel: Top
- A
- B
- C
- D
panel: {title} | row: 2
- E
- F
- G
- H
B ~> F
```

"""


def test_line_keeps_beside_a_title(tmp_path):
    slide = build(tmp_path, "", TITLED.format(title="A stage with a title over E and a part of F"))[0]
    title = next(sh for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text.startswith("A stage with"))
    words = title.left + Inches(sum(0.5 if ch.isascii() else 1 for ch in title.text_frame.text) * 15 / 72)
    f = box(nodes(slide)["F"])
    arrow, = [ln for ln in lines(slide) if ln[4]]
    assert f[0] < words < f[2] and arrow[0] == arrow[2] and words < arrow[2] < f[2]


def test_line_passes_behind_a_title_that_leaves_no_room(tmp_path):
    slide = build(tmp_path, "", TITLED.format(title="A stage with a title so long that it reaches over E and F and G and H"))[0]
    shapes = list(slide.shapes)
    title = next(sh for sh in shapes if sh.has_text_frame and sh.text_frame.text.startswith("A stage with"))
    line = next(sh for sh in shapes if isinstance(sh, Connector) and "tailEnd" in sh._element.xml)
    patch, = [sh for sh in shapes[shapes.index(line):shapes.index(title)] if not isinstance(sh, Connector)
              and sh.left < line.begin_x < sh.left + sh.width and sh.top == title.top]
    assert shapes.index(line) < shapes.index(patch) < shapes.index(title)


def test_locator_draws_the_way_here_above_the_greyed_out_lines(tmp_path):
    slide = build(tmp_path, "#### C\n\nMap: Clean\n\n- a\n")[1]
    data = box(nodes(slide)["Data"])
    first = [sh for sh in slide.shapes if isinstance(sh, Connector) and abs(sh.begin_x - data[2]) < 20]
    lit = [sh for sh in slide.shapes if isinstance(sh, Connector) and "tailEnd" in sh._element.xml
           and abs(sh.end_x - nodes(slide)["Clean"].left) < 20 and sh.end_y < (data[1] + data[3]) / 2]
    assert len(first) == 2 and first[-1].line.color.rgb == lit[0].line.color.rgb != first[0].line.color.rgb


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
    "panel: P | x: 40\n- A", "panel: P | x: 60-120\n- A", "panel: P\npanel: Q\n- A", "panel: P\n- A | at: 0,1",
    "panel: P | row: 1-2\n- A\npanel: Q | row: 2 | x: 50-100\n- B", "panel: P | x: 0-50\n- A\npanel: Q | x: 50-100\n- B",
    "panel: P | row: 2-1\n- A", "panel: P | dir: td\n- A", "panel: P\n- A\ngroup: G | ,"])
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
