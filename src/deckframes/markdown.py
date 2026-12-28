"""Markdown → deck tree (chapters › subsections › slides) and inline-run parsing."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

# --------------------------------------------------------------------------- model


@dataclass
class Block:
    kind: str  # bullets | para | sub | quote | image | table | code
    data: object


@dataclass
class Container:
    title: str = ""
    subtitle: str = ""
    blocks: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    locate: list = field(default_factory=list)        # `Map:` line — nodes of the deck's flowmap


@dataclass
class Subsection(Container):
    slides: list = field(default_factory=list)


@dataclass
class Section(Container):
    slides: list = field(default_factory=list)        # slides before the first subsection
    subsections: list = field(default_factory=list)


@dataclass
class Doc:
    meta: dict
    cover: Container
    sections: list


@dataclass
class SlideSpec:
    role: str  # cover | agenda | section | content | closing
    title: str = ""
    subtitle: str = ""
    blocks: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    label: str = ""


# --------------------------------------------------------------------------- markdown

HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
LIST_ITEM = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
IMAGE_LINE = re.compile(r'^!\[([^\]]*)\]\(\s*<?([^)\s>]+)>?(?:\s+"([^"]*)")?\s*\)$')
FENCE = re.compile(r"^(`{3,}|~{3,})\s*([\w+-]*)\s*(.*)$")
HR = re.compile(r"^\s*(-{3,}|\*{3,}|_{3,})\s*$")
TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
ALERT = re.compile(r"^\[!(\w+)\]\s*(.*)$")
SOURCE = re.compile(r"^(資料來源|来源|來源|參考資料|Sources?|Ref(?:erences?)?)\s*[:：]", re.I)
COMPONENT_TYPES = {"cards", "steps", "timeline", "flow", "stats", "compare", "chart", "diagram", "lanes",
                   "mapping", "stack", "matrix", "pyramid", "funnel", "cycle", "progress", "gantt", "annotate",
                   "flowmap"}
MAP = re.compile(r"^Map\s*[:：]\s*(.+)$")
ATTR = re.compile(r"^(tag|img|icon|color|lane|note|tone|window|at|area)\s*[:：]\s*(.+)$", re.I)
STEP = re.compile(r"^\+{3,}\s*(.*)$")
BUILD_ARG = re.compile(r"(?:^|\s)build(?:=(\w+))?(?=\s|$)")
FOCUS_ARG = re.compile(r"(?:^|\s)focus=(\S+)")


def is_cjk(ch: str) -> bool:
    return unicodedata.east_asian_width(ch) in ("W", "F")


# Emoji are banned from decks: use `icon:` (Font Awesome / SVG) instead. Plain typographic symbols
# such as ✓ ✗ ○ × → ★ stay allowed — only code points with emoji presentation are rejected.
_EMOJI_BMP = (
    (0x231A, 0x231B), (0x23E9, 0x23EC), (0x23F0, 0x23F0), (0x23F3, 0x23F3), (0x25FD, 0x25FE),
    (0x2614, 0x2615), (0x2648, 0x2653), (0x267F, 0x267F), (0x2693, 0x2693), (0x26A1, 0x26A1),
    (0x26AA, 0x26AB), (0x26BD, 0x26BE), (0x26C4, 0x26C5), (0x26CE, 0x26CE), (0x26D4, 0x26D4),
    (0x26EA, 0x26EA), (0x26F2, 0x26F3), (0x26F5, 0x26F5), (0x26FA, 0x26FA), (0x26FD, 0x26FD),
    (0x2705, 0x2705), (0x270A, 0x270B), (0x2728, 0x2728), (0x274C, 0x274C), (0x274E, 0x274E),
    (0x2753, 0x2755), (0x2757, 0x2757), (0x2795, 0x2797), (0x27B0, 0x27B0), (0x27BF, 0x27BF),
    (0x2B1B, 0x2B1C), (0x2B50, 0x2B50), (0x2B55, 0x2B55),
)


def is_emoji(text: str, i: int) -> bool:
    cp = ord(text[i])
    if 0x1F000 <= cp <= 0x1FAFF:          # pictographs, emoticons, transport, flags, symbols & pictographs
        return True
    if any(a <= cp <= b for a, b in _EMOJI_BMP):
        return True
    nxt = text[i + 1] if i + 1 < len(text) else ""
    return nxt == "\uFE0F" or nxt == "\u20E3"  # emoji variation selector / keycap


def find_emoji(text: str) -> list[tuple[int, int, str]]:
    """[(line, column, char)] for every emoji in `text` (1-based)."""
    hits = []
    for ln, line in enumerate(text.split("\n"), 1):
        for col, ch in enumerate(line):
            if is_emoji(line, col):
                hits.append((ln, col + 1, ch))
    return hits


def join_lines(a: str, b: str) -> str:
    if not a:
        return b
    if a and b and (is_cjk(a[-1]) or is_cjk(b[0])):
        return a + b
    return a + " " + b


def split_frontmatter(text: str):
    meta = {}
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            for line in text[3:end].strip().splitlines():
                if ":" in line and not line.lstrip().startswith("#"):
                    k, v = line.split(":", 1)
                    v = v.strip().strip('"').strip("'")
                    if v.lower() in ("true", "false"):
                        v = v.lower() == "true"
                    meta[k.strip()] = v
            text = text[end + 4:]
    return meta, text


def split_row(line: str):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in re.split(r"(?<!\\)\|", s)]


def split_heading(text: str):
    """`標題 | Subtitle` → (標題, Subtitle)"""
    if " | " in text:
        a, b = text.split(" | ", 1)
        return a.strip(), b.strip()
    return text.strip(), ""


def make_item(text: str, preserve_empty=False):
    pos, attrs = [], {}
    for part in re.split(r"\s+\|(?=\s)" if preserve_empty else r"\s\|\s", text):
        part = part.strip()
        m = ATTR.match(part)
        if m:
            attrs[m.group(1).lower()] = m.group(2).strip()
        elif part or preserve_empty:
            pos.append(part)
    if len(pos) > 1:  # "標題： | 說明" — the separator is the pipe, drop the dangling colon
        pos[0] = pos[0].rstrip("：:").rstrip()
    return {"title": pos[0] if pos else "", "desc": pos[1] if len(pos) > 1 else "",
            "extra": pos[2:], "attrs": attrs, "children": []}


def parse_step(args: str) -> dict:
    """`+++ [dim] [overlay] [focus=2,3]` → build-step marker data."""
    m = re.search(r"(?:^|\s)focus=(.+?)(?=\s+(?:dim|overlay)(?:\s|$)|$)", args)
    words = re.sub(r"(?:^|\s)focus=.+?(?=\s+(?:dim|overlay)(?:\s|$)|$)", " ", args).lower().split()
    return {"dim": "dim" in words, "overlay": "overlay" in words, "focus": m.group(1).strip() if m else None,
            "notes": []}


def parse_flowmap(body: str) -> dict:
    """`panel: title | tag: x | row: 1 | tone: 1 | x: 0-70 | dir: tb` lines, their `- node | caption | at: col,row | db`
    items and `group: title | A, B` boxes, then `A -> B` (solid) and `A ~> B` (dashed) edges and
    `legend: solid | dashed`. `row: 1-2` covers two rows."""
    panels, edges, legend = [], [], []
    for line in filter(None, (ln.strip() for ln in body.split("\n"))):
        parts = [p.strip() for p in line.split(" | ")]
        attrs = dict(re.split(r"\s*[:：]\s*", p, maxsplit=1) for p in parts[1:]
                     if re.match(r"(tag|row|tone|at|x|dir)\s*[:：]", p))
        if re.match(r"panel\s*[:：]", line):
            rows = [int(v) for v in re.split(r"\s*[-–]\s*", attrs.get("row", "1"))]
            if len(rows) > 2 or rows[0] > rows[-1]:
                raise ValueError(f"flowmap: `row: {attrs['row']}` is not a row or a range of rows such as `1-2`")
            if attrs.get("dir", "lr") not in ("lr", "tb"):
                raise ValueError(f"flowmap: `dir: {attrs['dir']}` is not `lr` (left to right) or `tb` (top to bottom)")
            panels.append({"title": re.split(r"[:：]", parts[0], maxsplit=1)[1].strip(), "tag": attrs.get("tag", ""),
                           "rows": (rows[0], rows[-1]), "tone": int(attrs.get("tone", 1)) - 1, "nodes": [], "groups": [],
                           "x": [float(v) for v in re.split(r"\s*[-–]\s*", attrs["x"])] if "x" in attrs else None,
                           "dir": attrs.get("dir", "lr")})
        elif re.match(r"group\s*[:：]", line) and panels and len(parts) == 2:
            panels[-1]["groups"].append({"title": re.split(r"[:：]", parts[0], maxsplit=1)[1].strip(),
                                         "nodes": [n for n in re.split(r"\s*[,，、]\s*", parts[1]) if n]})
        elif re.match(r"legend\s*[:：]", line):
            legend = [v.strip() for v in re.split(r"[:：]", line, maxsplit=1)[1].split(" | ", 1)]
        elif line.startswith("- "):
            if not panels:
                raise ValueError("flowmap: a `panel:` line must come before the first node")
            free = [p for p in parts[1:] if p != "db" and not re.match(r"(at)\s*[:：]", p)]
            at = [float(v) for v in attrs.get("at", str(len(panels[-1]["nodes"]) + 1)).split(",")]
            if min(at) < 1:
                raise ValueError(f"flowmap: {parts[0][2:].strip()!r}: columns and rows of `at:` start at 1")
            panels[-1]["nodes"].append({"title": parts[0][2:].strip(), "desc": free[0] if free else "",
                                        "at": (at[0], at[1] if len(at) > 1 else 1.0),
                                        "shape": "db" if "db" in parts[1:] else "box"})
        else:
            m = re.match(r"(.+?)\s*(->|~>)\s*(.+)$", line)
            if not m:
                raise ValueError(f"flowmap: cannot read line {line!r}")
            edges.append({"from": m[1], "to": m[3], "dashed": m[2] == "~>"})
    if not panels or not all(p["nodes"] for p in panels):
        raise ValueError("flowmap: every `panel:` needs at least one `- node` line")
    numbers = sorted({r for p in panels for r in range(p["rows"][0], p["rows"][1] + 1)})
    for p in panels:
        p["rows"] = (numbers.index(p["rows"][0]), numbers.index(p["rows"][1]))
        for g in p["groups"]:
            if not g["nodes"]:
                raise ValueError(f"flowmap: group {g['title']!r} names no nodes")
            for name in set(g["nodes"]) - {n["title"] for n in p["nodes"]}:
                raise ValueError(f"flowmap: group {g['title']!r} names {name!r}, not a node of its panel")
    for r, number in enumerate(numbers):
        mates = [p for p in panels if p["rows"][0] <= r <= p["rows"][1]]
        if any(p["x"] or p["rows"][0] != p["rows"][1] for p in mates):
            ranges = sorted(p["x"] or [] for p in mates)
            marks = [-1.0, *(v for x in ranges for v in x), 101.0]
            if any(len(x) != 2 for x in ranges) or any(b - a < 1 for a, b in zip(marks, marks[1:])):
                raise ValueError(f"flowmap: row {number}: give every panel its own `x: left-right` (0-100), with space "
                                 "between them; a panel over several rows needs one too")
    names = [n["title"] for p in panels for n in p["nodes"] + p["groups"]]
    for name in {n for n in names if names.count(n) > 1}:
        raise ValueError(f"flowmap: node {name!r} is defined twice")
    for e in edges:
        for name in (e["from"], e["to"]):
            if name not in names:
                raise ValueError(f"flowmap: edge names an unknown node {name!r}")
    return {"type": "flowmap", "args": [], "info": "", "items": [], "lines": [], "rows": [], "build": None,
            "focus": None, "panels": panels, "edges": edges, "legend": legend}


def parse_component(kind: str, info: str, body: str):
    if kind == "flowmap":
        return parse_flowmap(body)
    build = focus = None
    bm = BUILD_ARG.search(info)
    if bm:  # `build` / `build=dim` / `build=focus`: reveal the items one slide at a time
        build = (bm.group(1) or "").lower()
        info = (info[:bm.start()] + " " + info[bm.end():]).strip()
    fm = FOCUS_ARG.search(info)
    if fm and kind not in ("diagram", "lanes"):  # these draw their own `focus=` (names may contain spaces)
        focus = fm.group(1)
        info = (info[:fm.start()] + " " + info[fm.end():]).strip()
    items, free = [], []
    for line in body.split("\n"):
        m = LIST_ITEM.match(line.replace("\t", "    "))
        if m and (not m.group(1) or not items):
            items.append(make_item(m.group(3), kind in ("gantt", "steps", "timeline")))
        elif m:
            items[-1]["children"].append(m.group(3).strip())
        elif line.strip() and items and line.startswith((" ", "\t")):
            items[-1]["children"].append(line.strip())
        elif line.strip():
            free.append(line.strip())
    if kind == "flow" and not items:
        for ln in free:
            if "->" in ln or "→" in ln:
                items += [make_item(x) for x in re.split(r"\s*(?:->|→)\s*", ln) if x.strip()]
    if kind in ("steps", "timeline"):
        for it in items:
            children, panels = [], []
            for child in it["children"]:
                if child.startswith(">"):
                    panels.append({"title": child[1:].strip(), "lines": []})
                elif panels:
                    panels[-1]["lines"].append(child)
                else:
                    children.append(child)
            if panels:
                it.update(children=children, panels=panels)
    if kind == "annotate":
        for it in items:
            if "area" in it["attrs"]:
                area = [float(v.strip()) for v in it["attrs"]["area"].split(",")]
                if len(area) != 4 or any(v < 0 or v > 100 for v in area) or \
                        area[0] + area[2] > 100 or area[1] + area[3] > 100:
                    raise ValueError("annotate area must be x,y,w,h percentages inside the image")
                it["area"] = area
    rows = [split_row(l) for l in free if l.startswith("|") and not TABLE_SEP.match(l)]
    if kind == "gantt":
        columns = gantt_columns(info.split())
        groups = []
        for line in free:
            m = re.match(r"group\s+(.+?)\s*[:：]\s*(.+)$", line, re.I)
            if m:
                groups.append({"title": m[1], "span": gantt_span(columns, m[2])})
        for it in items:
            for key, value in (("span", next(iter(it["extra"]), "")),
                               ("window", it["attrs"].get("window")), ("at", it["attrs"].get("at"))):
                if value:
                    it[key] = gantt_span(columns, value)
        return {"type": kind, "args": info.split(), "info": info, "items": items, "lines": free, "rows": rows,
                "build": build, "focus": focus, "columns": columns, "groups": groups}
    return {"type": kind, "args": info.split(), "info": info, "items": items, "lines": free, "rows": rows,
            "build": build, "focus": focus}


MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


MONTH_KEY = re.compile(r"^([A-Za-z]{3})(?:'?(\d{2}|\d{4}))?$")


def month_key(tok):
    """`Jul` → (6, None), `Jul'26` / `Jul2026` → (6, 2026); None when `tok` is not a month."""
    m = MONTH_KEY.match(tok.strip())
    if not m or m[1].title() not in MONTHS:
        return None
    year = int(m[2]) + (2000 if m[2] and len(m[2]) == 2 else 0) if m[2] else None
    return MONTHS.index(m[1].title()), year


def gantt_columns(args):
    """Column keys of a gantt: `Jan-Dec`, `Jul-Sep` (wraps into the next year), `Jul'25-Sep'26` (one column per
    month, keys carry the year), `1-12` / `2017-2026`, or `cols=Q1,Q2`."""
    explicit = next((a[5:] for a in args if a.startswith("cols=")), None)
    if explicit:
        return explicit.split(",")
    token = next((a for a in args if "=" not in a), "1-12")
    a, b = re.split(r"[-–]", token, maxsplit=1)
    ma, mb = month_key(a), month_key(b)
    if ma and mb:
        if ma[1] and mb[1]:
            n = (mb[1] - ma[1]) * 12 + mb[0] - ma[0]
            return [f"{MONTHS[(ma[0] + i) % 12]}'{(ma[1] + (ma[0] + i) // 12) % 100:02d}" for i in range(n + 1)]
        end = mb[0] + (12 if mb[0] < ma[0] else 0)
        return [MONTHS[i % 12] for i in range(ma[0], end + 1)]
    return [str(i) for i in range(int(a), int(b) + 1)]


def gantt_label(key):
    """Display label of a column key: `Jul'26` → `Jul`."""
    return key.split("'")[0]


def gantt_span(columns, text):
    """`Nov-May` / `Jul'26-Aug'26` / `Sep` → (first, last) column index. A bare month names its first
    occurrence (the end: first at or after the start); a year-qualified one names that exact column."""
    parts = re.split(r"\s*[-–]\s*", text.strip(), maxsplit=1)
    keys = [c.casefold() for c in columns]
    labels = [gantt_label(c).casefold() for c in columns]

    def find(tok, start=0):
        tok = tok.strip().casefold()
        mk = month_key(tok)
        if mk and mk[1]:
            tok = f"{MONTHS[mk[0]]}'{mk[1] % 100:02d}".casefold()
        for seq in (keys, labels):
            if tok in seq[start:]:
                return seq.index(tok, start)
        raise ValueError(f"gantt: '{tok}' is not a column of {columns[0]}–{columns[-1]}")

    start = find(parts[0])
    return start, find(parts[-1], start)


def parse_markdown(text: str) -> Doc:
    meta, body = split_frontmatter(text.replace("\r\n", "\n"))
    sec_lv = int(meta.get("section_level", 2))
    sub_lv = int(meta.get("subsection_level", 3))
    sl_lv = int(meta.get("slide_level", 4))
    doc = Doc(meta=meta, cover=Container(title=meta.get("title", "")), sections=[])
    cur: Container = doc.cover
    cur_section: Section | None = None
    cur_sub: Subsection | None = None
    title_seen = bool(meta.get("title"))
    has_flowmap = re.search(r"^\s*(```+|~~~+)\s*flowmap\b", body, re.M) is not None

    para: list[str] = []
    bullets: list | None = None
    indents: list[int] = []

    def flush():
        nonlocal para, bullets, indents
        if para:
            text_ = ""
            for ln in para:
                text_ = join_lines(text_, ln.strip())
            cur.blocks.append(Block("source" if SOURCE.match(text_) else "para", text_))
            para = []
        if bullets:
            cur.blocks.append(Block("bullets", bullets))
        bullets, indents = None, []

    def ensure_section():
        nonlocal cur_section
        if cur_section is None:
            cur_section = Section(title="")
            doc.sections.append(cur_section)
        return cur_section

    lines = body.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # speaker notes: <!-- ... -->
        if stripped.startswith("<!--"):
            flush()
            chunk = [stripped[4:]]
            while "-->" not in chunk[-1] and i + 1 < len(lines):
                i += 1
                chunk.append(lines[i])
            note = "\n".join(chunk).split("-->")[0].strip()
            note = re.sub(r"^(notes?|備註|讲稿|講稿)\s*[:：]\s*", "", note, flags=re.I)
            if note:
                steps = [b for b in cur.blocks if b.kind == "step"]
                (steps[-1].data["notes"] if steps else cur.notes).append(note)
            i += 1
            continue

        fm = FENCE.match(stripped)
        if fm:
            flush()
            fence, lang, info = fm.group(1), fm.group(2), fm.group(3)
            code = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith(fence):
                code.append(lines[i])
                i += 1
            if lang.lower() in COMPONENT_TYPES:
                cur.blocks.append(Block("component", parse_component(lang.lower(), info, "\n".join(code))))
            else:
                cur.blocks.append(Block("code", {"lang": lang, "text": "\n".join(code)}))
            i += 1
            continue

        hm = HEADING.match(line)
        if hm:
            flush()
            lvl = len(hm.group(1))
            title, subtitle = split_heading(hm.group(2))
            if lvl == 1 and not title_seen:
                doc.cover.title, doc.cover.subtitle = title, subtitle
                cur = doc.cover
                title_seen = True
            elif sec_lv and lvl <= sec_lv:
                cur_section = Section(title=title, subtitle=subtitle)
                doc.sections.append(cur_section)
                cur, cur_sub = cur_section, None
            elif sub_lv and lvl == sub_lv:
                ensure_section()
                cur_sub = Subsection(title=title, subtitle=subtitle)
                cur_section.subsections.append(cur_sub)
                cur = cur_sub
            elif lvl <= sl_lv:
                ensure_section()
                cur = Container(title=title, subtitle=subtitle)
                (cur_sub.slides if cur_sub else cur_section.slides).append(cur)
            else:
                cur.blocks.append(Block("sub", hm.group(2).strip()))
            i += 1
            continue

        mm = MAP.match(stripped) if has_flowmap else None
        if mm and cur is not doc.cover:
            flush()
            cur.locate = [n.strip() for n in re.split(r"[,，、]", mm.group(1)) if n.strip()]
            i += 1
            continue

        sm = STEP.match(stripped)
        if sm and cur is not doc.cover:
            flush()
            cur.blocks.append(Block("step", parse_step(sm.group(1))))
            i += 1
            continue

        if HR.match(line):
            flush()
            owner = cur_sub.slides if cur_sub else (cur_section.slides if cur_section else None)
            if owner is not None and (cur in owner or cur is cur_sub):
                cur = Container(title=cur.title, subtitle=cur.subtitle, locate=cur.locate)
                owner.append(cur)
            i += 1
            continue

        im = IMAGE_LINE.match(stripped)
        if im:
            flush()
            cur.blocks.append(Block("image", {"alt": im.group(1), "path": im.group(2),
                                              "opts": (im.group(3) or "").lower().split()}))
            i += 1
            continue

        if stripped.startswith("|") and i + 1 < len(lines) and TABLE_SEP.match(lines[i + 1]):
            flush()
            header = split_row(lines[i])
            aligns = []
            for c in split_row(lines[i + 1]):
                aligns.append("r" if c.endswith(":") and not c.startswith(":")
                              else "c" if c.startswith(":") and c.endswith(":") else "l")
            rows = [header]
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(split_row(lines[i]))
                i += 1
            cur.blocks.append(Block("table", {"rows": rows, "aligns": aligns}))
            continue

        if stripped.startswith(">"):
            flush()
            q = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                q.append(lines[i].strip()[1:].strip())
                i += 1
            am = ALERT.match(q[0]) if q else None
            if am:
                q[0] = am.group(2)
            text_ = ""
            for ln in q:
                text_ = join_lines(text_, ln)
            if am:
                cur.blocks.append(Block("callout", {"kind": am.group(1).lower(), "text": text_}))
            else:
                cur.blocks.append(Block("quote", text_))
            continue

        lm = LIST_ITEM.match(line.replace("\t", "    "))
        if lm:
            if para:
                flush()
            indent = len(lm.group(1))
            if bullets is None:
                bullets, indents = [], []
            while indents and indent < indents[-1]:
                indents.pop()
            if not indents or indent > indents[-1]:
                indents.append(indent)
            level = min(len(indents) - 1, 4)
            ordered = lm.group(2)[0].isdigit()
            bullets.append({"level": level, "text": lm.group(3).strip(), "ordered": ordered})
            i += 1
            continue

        if not stripped:
            if para:
                flush()
            i += 1
            continue

        # continuation line of a list item, or plain paragraph text
        if bullets and line.startswith((" ", "\t")):
            bullets[-1]["text"] = join_lines(bullets[-1]["text"], stripped)
        else:
            if bullets:
                flush()
            para.append(stripped)
        i += 1

    flush()
    return doc


# --------------------------------------------------------------------------- inline

# Emphasis text: a `code span` is taken whole, so a marker inside one never closes the emphasis
_EMPH_BODY = r"(?:`[^`]+`|`(?![^`]*`)|[^`])+?"
INLINE = re.compile(
    rf"==(?P<hl>{_EMPH_BODY})==|\*\*(?P<b>{_EMPH_BODY})\*\*|__(?P<b2>{_EMPH_BODY})__|`(?P<code>[^`]+)`"
    r"|\[(?P<lt>[^\]]+)\]\((?P<lu>[^)]+)\)"
    rf"|(?<![\w*])\*(?!\s)(?P<i>{_EMPH_BODY})(?<!\s)\*(?!\*)|(?<!\w)_(?!\s)(?P<i2>{_EMPH_BODY})(?<!\s)_(?!\w)"
)


def inline_runs(text: str):
    runs, pos = [], 0
    for m in INLINE.finditer(text):
        if m.start() > pos:
            runs.append((text[pos:m.start()], {}))
        if m.group("code"):
            runs.append((m.group("code"), {"code": True}))
        elif m.group("lt"):
            runs.append((m.group("lt"), {"link": m.group("lu")}))
        else:
            if m.group("hl"):
                body, fmt = m.group("hl"), {"hl": True, "bold": True}
            elif m.group("b") or m.group("b2"):
                body, fmt = m.group("b") or m.group("b2"), {"bold": True}
            else:
                body, fmt = m.group("i") or m.group("i2"), {"italic": True}
            # emphasis around a code span keeps the code span's own text and font
            runs += [(t, {**f, **fmt}) for t, f in inline_runs(body)] if "`" in body else [(body, fmt)]
        pos = m.end()
    if pos < len(text):
        runs.append((text[pos:], {}))
    return runs or [("", {})]


def plain(text: str) -> str:
    return "".join(t for t, _ in inline_runs(text))


def disp_width(s: str) -> float:
    """Approximate width in em."""
    w = 0.0
    for ch in s:
        if is_cjk(ch):
            w += 1.0
        elif ch == " ":
            w += 0.28
        elif ch.isupper() or ch.isdigit():
            w += 0.62
        else:
            w += 0.5
    return w
