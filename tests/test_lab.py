"""The `lab` theme and the style switches it adds (tab nav, underlined marks, framed pictures, ruled tables)."""
import pytest
from PIL import Image
from pptx import Presentation
from pptx.oxml.ns import qn
from pptx.util import Inches

from deckframes.check import check
from deckframes.cli import main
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

    def run(theme="lab", dividers="false"):
        src, out = tmp_path / "d.md", tmp_path / "d.pptx"
        src.write_text(DECK.format(theme=theme, dividers=dividers), encoding="utf-8")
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
