"""The `lab` theme and the style switches it adds (tab nav, underlined marks, framed pictures, ruled tables)."""
import json

import pytest
from PIL import Image
from pptx import Presentation
from pptx.oxml.ns import qn
from pptx.util import Inches

from deckframes.check import check
from deckframes.cli import main
from deckframes.engines.canvas import Canvas, Page
from deckframes.layout import plan
from deckframes.lint import missing_notes
from deckframes.markdown import parse_markdown
from deckframes.themes import resolve_theme

DECK = """---
theme: {theme}
outline: false
closing: false
dividers: {dividers}
cover_image: photo.png
logo_left: mark.svg
logo_right: mark.svg
---

# Title

<!-- opening -->

## Background | Intro

### Setting

#### Staffing

**Weekly roster**

- Too few people: ==queues grow==

![Crowd by hour](photo.png)

#### Drawing

![](mark.svg)

### Aim

#### Options

| Item | Plan | Alternative |
|---|---|---|
| Scope | Keep the current scope and run the final evaluation on the held-out months as planned | Add three public datasets from another city and repeat every experiment with the same settings |
| Time | none | two more weeks for downloading, cleaning and training on the additional public datasets |

## Results | Results

### Cases

#### Tags

```cards stack
- Office | uses it already | tag: 2026
- Station | shows live numbers | tag: forecasts the next twelve hours
```
"""


@pytest.fixture
def build(tmp_path):
    Image.new("RGB", (900, 600), "#808080").save(tmp_path / "photo.png")
    (tmp_path / "mark.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 20">'
                                       '<rect width="40" height="20" fill="#548235"/></svg>', encoding="utf-8")

    def run(theme="lab", dividers="false", extra=""):
        src, out = tmp_path / "d.md", tmp_path / "d.pptx"
        src.write_text(DECK.format(theme=theme, dividers=dividers) + extra, encoding="utf-8")
        main(["build", str(src), "-o", str(out)])
        assert check(out)["ok"]
        return list(Presentation(str(out)).slides)
    return run


def run_of(slide, text):
    return next(r for sh in slide.shapes if sh.has_text_frame for p in sh.text_frame.paragraphs for r in p.runs
                if r.text == text)


def frames(slide, picture):
    return [sh for sh in slide.shapes if sh.shape_type == 1 and sh.left < picture.left and sh.top < picture.top
            and sh.left + sh.width > picture.left + picture.width and sh.width < Inches(12)
            and sh.top + sh.height > picture.top + picture.height]


def content_picture(slide):
    return next(sh for sh in slide.shapes if sh._element.tag == qn("p:pic") and sh.top > Inches(1.2))


def test_dividers_can_be_switched_off(build):
    assert len(build()) + 2 == len(build(dividers="true"))
    doc = parse_markdown("---\ndividers: false\n---\n# T\n\n<!-- n -->\n\n## A\n\n### S\n\n- a\n")
    assert missing_notes(doc) == []


def test_marks_are_underlined_and_bold_text_is_darker_than_the_body(build):
    slide = build()[1]
    mark, strong = run_of(slide, "queues grow"), run_of(slide, "Weekly roster")
    assert mark.font.underline and mark._r.rPr.find(qn("a:highlight")) is None
    colors = resolve_theme("lab")[0]["colors"]
    assert str(strong.font.color.rgb) == colors["strong"] != colors["text"]


def test_pictures_get_a_card_but_drawings_do_not(build):
    slides = build()
    assert frames(slides[1], content_picture(slides[1]))
    assert not frames(slides[2], content_picture(slides[2]))


def test_ruled_table_keeps_short_labels_on_one_line(build):
    table = next(sh for sh in build()[3].shapes if sh.has_table).table
    for side in ("a:lnL", "a:lnR"):
        assert all(c._tc.tcPr.find(qn(side)).find(qn("a:noFill")) is not None for r in table.rows for c in r.cells)
    widths = [c.width for c in table.columns]
    assert widths[0] > Inches(0.8) and widths[0] * 3 < min(widths[1:])


def test_long_tag_stays_on_its_card(build):
    slide = build()[4]
    tag = next(sh for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text.startswith("forecasts the"))
    card = max((sh for sh in slide.shapes if sh.shape_type == 1 and sh.top < tag.top + tag.height
                and sh.top + sh.height > tag.top + tag.height and sh.width < Inches(12)), key=lambda sh: sh.width)
    assert tag.left + tag.width <= card.left + card.width


def test_other_themes_keep_their_look(build):
    slide = build(theme="academic")[1]
    assert run_of(slide, "queues grow")._r.rPr.find(qn("a:highlight")) is not None
    assert not frames(slide, content_picture(slide))


@pytest.fixture
def canvas(tmp_path):
    Image.new("RGB", (900, 600), "#808080").save(tmp_path / "photo.png")
    (tmp_path / "mark.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 20"/>', encoding="utf-8")

    def make(meta=None, colors=None, **style):
        tokens = json.loads(json.dumps(resolve_theme("lab")[0]))
        tokens["style"].update(style)
        tokens["colors"].update(colors or {})
        return Canvas(tokens, meta or {}, tmp_path)
    return make


def texts(slide):
    return [sh for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text]


def size_of(shape):
    return shape.text_frame.paragraphs[0].runs[0].font.size.pt


def assert_on_slide(slide):
    for sh in slide.shapes:
        assert sh.width > 0 and (sh.height > 0 or sh._element.tag == qn("p:cxnSp"))
        assert sh.left >= 0 and sh.left + sh.width <= Inches(13.34)


@pytest.mark.parametrize("chapters", [5, 9])
def test_tab_nav_keeps_long_names_between_the_logos(canvas, chapters):
    sections = "".join(f"\n### Multi-scale forecasting model design {k}\n\n- a\n" for k in range(7))
    c = canvas({"logo_left": "mark.svg", "logo_right": "mark.svg"})
    c.chapters = parse_markdown("# T\n" + "".join(f"\n## 研究方法與平台建置 {k}\n{sections}"
                                                   for k in range(chapters))).sections
    slide = c.new_slide()
    c.nav_tabs(slide, chapters - 1, 6)
    assert_on_slide(slide)
    for sh in texts(slide):
        assert sh.left >= Inches(1.5) and sh.left + sh.width <= Inches(11.9)
    names = [sh for sh in texts(slide) if sh.text_frame.text.startswith("研究方法")]
    assert all(c.measure(sh.text_frame.text, size_of(sh), "heading") <= sh.width / Inches(1) for sh in names)


def test_photo_cover_wraps_a_long_title_and_keeps_long_lines_on_the_slide(canvas):
    c = canvas({"cover_image": "missing.png", "eyebrow": True, "authors": "Author Name;" * 12,
                "affiliations": "Department of Something Long"})
    title = "結合可解釋多尺度預測與情境生成之都市人流分析平台：以臺北市與新北市的電信信令資料為例"
    c.render_cover(Page("cover", title=title, subtitle="A Long English Title " * 8))
    slide = c.prs.slides[0]
    assert_on_slide(slide)
    for sh in texts(slide):
        pt, room = size_of(sh), sh.width / Inches(1) - 0.2
        lines = -(-c.measure(sh.text_frame.text, pt, "heading") // room)
        assert lines * pt * 1.2 / 72 <= sh.height / Inches(1)
    assert max(size_of(sh) for sh in texts(slide)) >= 24


@pytest.mark.parametrize("w, h", [(0.3, 0.3), (5, 0.4), (0.2, 4)])
def test_picture_in_a_tiny_area_keeps_a_positive_size(canvas, w, h):
    c = canvas()
    slide = c.new_slide()
    c.draw_image(slide, {"path": "photo.png", "alt": "Crowd"}, 1, 1, w, h)
    assert_on_slide(slide)


@pytest.mark.parametrize("name", ["photo.png", "mark.svg"])
def test_captions_are_plain_text_that_fits_the_area(canvas, name):
    c = canvas()
    slide = c.new_slide()
    c.draw_image(slide, {"path": name, "alt": "各時段的實際人數與預測人數，信義商圈"}, 1, 1, 4.2, 3)
    caption = texts(slide)[-1]
    assert caption.fill.type is None or caption.fill.type == 5  # no filled pill behind the words
    assert c.measure(caption.text_frame.text, size_of(caption)) <= caption.width / Inches(1)


def test_picture_page_prints_its_caption_once(build):
    slide = build(extra="\n#### Photo\n\n![Only caption](photo.png)\n")[-1]
    assert [sh.text_frame.text for sh in texts(slide)].count("Only caption") == 1


def test_borderless_cards_have_one_shadow(canvas):
    c = canvas(surface="flat", elevation=True)
    box = c.tint_box(c.new_slide(), 1, 1, 3, 2)
    assert len(box._element.spPr.findall(".//" + qn("a:outerShdw"))) == 1


def test_marks_stay_readable_on_a_dark_ground(canvas):
    assert Canvas.luminance(canvas(colors={"ground": "101010"}).mark_ink) > 0.5


PLAIN_CHAPTERS = ("---\ntheme: lab\noutline: false\nclosing: false\ndividers: false\n---\n# T\n\n<!-- open -->\n\n"
                  "## A\n\n<!-- first chapter -->\n\nShort intro.\n\n"
                  "## B\n\n<!-- second chapter -->\n\n### S\n\n#### P\n\n- point\n\n<!-- slide note -->\n")


def test_chapter_text_survives_without_dividers(tmp_path):
    src, out = tmp_path / "d.md", tmp_path / "d.pptx"
    src.write_text(PLAIN_CHAPTERS, encoding="utf-8")
    main(["build", str(src), "-o", str(out)])
    _, intro, page = Presentation(str(out)).slides
    assert "Short intro." in [sh.text_frame.text for sh in texts(intro)]
    assert intro.notes_slide.notes_text_frame.text == "first chapter"
    assert page.notes_slide.notes_text_frame.text == "second chapter\n\nslide note"


def test_template_decks_can_switch_dividers_off_too():
    specs = plan(parse_markdown(PLAIN_CHAPTERS), {})
    assert [sp.role for sp in specs] == ["cover", "agenda", "content", "content"]
    assert specs[-1].notes == ["second chapter", "slide note"]


def test_closing_slide_can_come_before_the_appendix(tmp_path):
    Image.new("RGB", (900, 600), "#808080").save(tmp_path / "photo.png")
    text = ("---\ntheme: lab\noutline: false\nclosing: Q&A\nclosing_before: Appendix\nclosing_image: photo.png\n---\n"
            "# T\n\n<!-- n -->\n\n## Main\n\n<!-- n -->\n\n### S\n\n- a\n\n## Appendix\n\n<!-- n -->\n\n### X\n\n- b\n")
    src, out = tmp_path / "d.md", tmp_path / "d.pptx"
    src.write_text(text, encoding="utf-8")
    main(["build", str(src), "-o", str(out)])
    titles = [[sh.text_frame.text for sh in texts(s)] for s in Presentation(str(out)).slides]
    assert ["Q&A" in t for t in titles] == [False, False, False, True, False, False]
    roles = [sp.role for sp in plan(parse_markdown(text), {})]
    assert roles.index("closing") == len(roles) - 3
