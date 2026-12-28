"""flowmap: a staged pipeline chart drawn once in full, then reused as a locator on later slides.

The ```flowmap block draws every panel (rows stack top → bottom, nodes run left → right). A `Map: node`
line on any slide puts that node's panel in the top-right corner: the current node is filled, the nodes
leading to it keep their ink, the ones still to come are greyed out. `Map: panel title` shows the whole stage.
"""
from __future__ import annotations

from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN

from .flowlines import FlowLines
from .style import W, mix

PAD = 0.55
MAP_H = 1.2          # locator height
MAP_MAX_W = 4.7
TITLE_MIN = 20       # a title beside a locator or a legend shrinks to this size, then wraps
GAP_X, GAP_Y = 0.16, 0.27  # between panels side by side, between rows
LABEL, FOOT = 0.32, 0.08   # a panel's title line and bottom margin
HEAD = 0.23          # a group's title line


class FlowmapMixin:
    flowmap = None   # the deck's flowmap block, set by build()

    # ------------------------------------------------------------------ lookup
    def members(self, name):
        """The nodes a name stands for: a group stands for all of its nodes."""
        return next((set(g["nodes"]) for p in self.flowmap["panels"] for g in p["groups"] if g["title"] == name), {name})

    def locate(self, names):
        """Names of a `Map:` line → (panel, current node names); a panel title gives no current node."""
        if self.flowmap is None:
            raise ValueError("Map: needs a ```flowmap block somewhere in the deck")
        title, names = names, [m for n in names for m in self.members(n)]
        for p in self.flowmap["panels"]:
            nodes = [n["title"] for n in p["nodes"]]
            hit = [n for n in names if n in nodes]
            if len(hit) == len(names):
                return p, set(hit)
        for p in self.flowmap["panels"]:
            if title == [p["title"]]:
                return p, set()
        raise ValueError(f"Map: {', '.join(title)} — not nodes of one flowmap panel, nor a panel title")

    def passed(self, panel, current):
        """Nodes of the panel that lead to a current node (the current ones excluded)."""
        inside = {n["title"] for n in panel["nodes"]}
        seen, todo = set(), list(current)
        while todo:
            b = todo.pop()
            for e in self.flowmap["edges"]:
                if b in self.members(e["to"]):
                    new = self.members(e["from"]) & (inside - seen - current)
                    seen |= new
                    todo += new
        return seen

    @staticmethod
    def places(panel, full=False):
        """Grid position of every node. A `dir: tb` panel runs downwards in the full chart only."""
        turn = full and panel["dir"] == "tb"
        return {n["title"]: n["at"][::-1] if turn else n["at"] for n in panel["nodes"]}

    @staticmethod
    def span(at):
        return max(col for col, _ in at.values()), max(row for _, row in at.values())

    # ------------------------------------------------------------------ full chart
    def comp_flowmap(self, s, d, x, y, w, h):
        panels, gaps = d["panels"], []
        for _ in range(2):   # a gap with several lines in it gets wider in the second round
            boxes, stages, rows = self.arrange(panels, x, y, w, h, gaps)
            lines = FlowLines(boxes, stages, rows)
            runs = self.flow_runs(lines, d["edges"])
            gaps = [GAP_Y + 0.11 * (lines.crowd.get(r, 1) - 1) for r in range(len(rows) - 1)]
        for p, st in zip(panels, stages):
            self.panel_frame(s, p, *st["box"], 15)
            self.group_frames(s, p, boxes, 1.25)
        self.flow_edges(s, runs, 1.75)
        for p, st in zip(panels, stages):
            self.draw_titles(s, st["texts"], lines.over)
            for n in p["nodes"]:
                self.flow_node(s, n, boxes[n["title"]], p, "done", 14, caption=True)
        self.flow_legend(s, d["legend"], x + w, y)

    def arrange(self, panels, x, y, w, h, gaps):
        """(boxes of all nodes and groups, stages, (top, bottom) of every row) for the full chart."""
        ats = [self.places(p, full=True) for p in panels]
        slots = self.slots(panels, ats, x, w)
        heads = [self.head_line(p, at, pw) for p, at, (_, pw) in zip(panels, ats, slots)]
        rows = []   # (height of its title line, height of its grid as a share)
        for r in range(max(p["rows"][1] for p in panels) + 1):
            own = [k for k, p in enumerate(panels) if p["rows"] == (r, r)]
            share = max((self.span(ats[k])[1] * (1.3 if self.stacked(panels[k], ats[k]) else 1) for k in own), default=1)
            rows.append((max((heads[k] for k in own), default=LABEL), share))
        gaps = gaps or [GAP_Y] * (len(rows) - 1)
        unit = (h - sum(gaps) - sum(head + FOOT for head, _ in rows)) / sum(share for _, share in rows)
        edges = []
        for (head, share), gap in zip(rows, [*gaps, 0]):
            edges.append((y, y + head + unit * share + FOOT))
            y = edges[-1][1] + gap
        boxes, stages = {}, []
        for p, at, (px, pw), head in zip(panels, ats, slots, heads):
            top, low = edges[p["rows"][0]][0], edges[p["rows"][1]][1]
            boxes.update(self.node_cells(p, at, px, top + head, pw, low - top - head - FOOT, head=HEAD))
            box = px, top, pw, low - top
            stages.append(self.stage(p, box, self.titles(p, box, 15, boxes, 13), p["dir"] == "tb"))
        return boxes, stages, edges

    def slots(self, panels, ats, x, w):
        """(left, width) of every panel: its `x:` range, or a share of the width by its columns."""
        out = []
        for p, at in zip(panels, ats):
            if p["x"]:
                out.append((x + w * p["x"][0] / 100, w * (p["x"][1] - p["x"][0]) / 100))
                continue
            mates = [self.span(o)[0] for q, o in zip(panels, ats) if q["rows"] == p["rows"]]
            before = sum(1 for q in panels[:len(out)] if q["rows"] == p["rows"])
            pitch = (w - GAP_X * (len(mates) - 1)) / sum(mates)
            out.append((x + sum(mates[:before]) * pitch + before * GAP_X, pitch * mates[before]))
        return out

    def head_line(self, panel, at, w):
        """Height above the nodes: the title line, and a line more when a group starts below the title or the tag."""
        pitch = w / self.span(at)[0]
        left = self.measure(panel["title"], 15) + 0.3
        right = w - (self.measure(panel["tag"], 15) + 0.5 if panel["tag"] else 0)
        for g in panel["groups"]:
            cols = [at[t][0] for t in g["nodes"]]
            if min(at[t][1] for t in g["nodes"]) < 2 and ((min(cols) - 0.95) * pitch < left
                                                          or (max(cols) - 0.05) * pitch > right):
                return LABEL + HEAD + 0.06
        return LABEL

    def stacked(self, panel, at):
        """Cylinders above one another, or in a panel of one row, need more height: their text sits below the lid."""
        cols = [at[n["title"]][0] for n in panel["nodes"] if n["shape"] == "db"]
        return len(cols) > len(set(cols)) or bool(cols) and self.span(at)[1] == 1

    @staticmethod
    def stage(panel, box, texts, down=False):
        return {"title": panel["title"], "box": box, "rows": panel["rows"], "texts": texts, "down": down,
                "nodes": [n["title"] for n in panel["nodes"]], "groups": {g["title"]: g["nodes"] for g in panel["groups"]}}

    def titles(self, panel, box, size, boxes=None, small=0):
        """Title and tag of a panel and the titles of its groups: `area` is the line they stand in, `box` fits them."""
        base, (x, y, w, _), m, h = self.pal(panel["tone"]), box, size / 150, size / 72 * 1.5
        out = [{"text": panel["title"], "size": size, "color": self.title_ink, "font": "body", "align": PP_ALIGN.LEFT},
               {"text": panel["tag"], "size": size, "color": base, "font": "heading", "align": PP_ALIGN.RIGHT}]
        for t in out:
            t.update(area=(x + m, y + 0.03, w - 2 * m, h), fill=mix(base, self.ground, 0.9))
        for g in panel["groups"] if boxes else ():
            gx, gy, gw, _ = boxes[g["title"]]
            out.append({"text": g["title"], "size": small, "color": self.title_ink, "font": "body", "align": PP_ALIGN.CENTER,
                        "area": (gx, gy + 0.02, gw, HEAD), "fill": mix(base, self.ground, 0.75)})
        for t in out:
            (ax, ay, aw, ah), tw = t["area"], self.measure(t["text"], t["size"], t["font"])
            left = {PP_ALIGN.LEFT: 0, PP_ALIGN.CENTER: 0.5, PP_ALIGN.RIGHT: 1}[t["align"]] * (aw - tw)
            t["box"] = ax + left, ay, tw, ah
        return [t for t in out if t["text"]]

    def draw_titles(self, s, titles, over=()):
        """`over`: titles with a line across them; the line passes behind their words."""
        for t in titles:
            if t in over:
                x, y, w, h = t["box"]
                self.shape(s, MSO_SHAPE.RECTANGLE, x - 0.03, y, w + 0.06, h, fill=t["fill"], line=None)
            self.text(s, *t["area"], t["text"], t["size"], bold=True, color=t["color"], align=t["align"],
                      anchor=MSO_ANCHOR.MIDDLE, font=t["font"])

    def node_cells(self, panel, at, x, y, w, h, first=1.0, head=0.0):
        """Boxes of the nodes on their grid, and of the groups around them (`head`: their title line). `first` is the
        row position at the top of the area."""
        cols, rows = self.span(at)
        rows += 1 - first
        cw, ch = w / cols, h / rows
        text = max(max(self.measure(n["title"], 14), self.measure(n["desc"], 11)) for n in panel["nodes"])
        bw, boxes = min(cw * 0.8, max(1.65, text + 0.2)), {}
        for n in panel["nodes"]:
            col, row = at[n["title"]]
            mid, alone = row - first + 0.5, sum(c == col for c, _ in at.values()) == 1
            # nothing above or below: a cylinder may be taller than a row, but not reach out of the grid
            room = min(1.3, 2 * mid, 2 * (rows - mid)) * ch if alone else ch
            bh = min(room * 0.91, cw * 0.8, 0.64) if n["shape"] == "db" else min(ch * 0.88, cw * 0.72, 0.62)
            boxes[n["title"]] = (x + (col - 0.5) * cw - bw / 2, y + (row - first + 0.5) * ch - bh / 2, bw, bh)
        for g in panel["groups"]:
            ins = [boxes[t] for t in g["nodes"]]
            px, py = cw * 0.05, min(ch * 0.1, 0.06)
            left, top = min(b[0] for b in ins) - px, min(b[1] for b in ins) - py - head
            boxes[g["title"]] = (left, top, max(b[0] + b[2] for b in ins) + px - left,
                                 max(b[1] + b[3] for b in ins) + py - top)
        return boxes

    def group_frames(self, s, panel, boxes, width, faint=None):
        """A box around the nodes of each group."""
        for g in panel["groups"]:
            sp = self.shape(s, MSO_SHAPE.RECTANGLE, *boxes[g["title"]], fill=mix(self.pal(panel["tone"]), self.ground, 0.75),
                            line=(faint or {}).get(g["title"], self.black), lw=width)
            sp.name = f"flowgroup:{g['title']}"

    def legend_width(self, labels):
        return sum(self.measure(t, 12) + 0.9 for t in labels)

    def flow_legend(self, s, labels, right, y):
        """What solid and dashed arrows mean, at the right end of the slide's title row (`y`: top of the chart)."""
        x, y = right - self.legend_width(labels), y - 0.24
        for k, label in enumerate(labels):
            x += self.measure(label, 12) + 0.9
            left = x - self.measure(label, 12)
            self.segment(s, left - 0.55, y, left - 0.05, y, self.edge_color(k == 1), 1.75, k == 1, True)
            self.text(s, left - 0.1, y - 0.15, x - left + 0.1, 0.3, label, 12, color=self.card_muted,
                      align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)

    def panel_frame(self, s, p, x, y, w, h, size):
        base = self.pal(p["tone"])
        sp = self.shape(s, MSO_SHAPE.RECTANGLE, x, y, w, h, fill=mix(base, self.ground, 0.9), line=base,
                        lw=1.0 + size / 20)
        self.dash(sp, "dash")

    def flow_node(self, s, n, box, panel, state, size, caption=False):
        x, y, w, h = box
        base, bg = self.pal(panel["tone"]), mix(self.pal(panel["tone"]), self.ground, 0.9)
        fill, line, ink = {"done": (self.white, self.black, self.card_ink),
                           "now": (base, base, self.on(base)),
                           "next": (bg, mix(self.muted, bg, 0.65), mix(self.muted, bg, 0.4))}[state]
        db = n["shape"] == "db"
        sp = self.shape(s, MSO_SHAPE.CAN if db else MSO_SHAPE.RECTANGLE, x, y, w, h, fill=fill, line=line,
                        lw=1.75 if caption else 1.0)
        sp.name = f"flowmap:{state}:{n['title']}"
        top = low = 0.0
        if db:  # the text stays between the lid and the rounded bottom
            top = min(0.12, 0.2 * h)
            low = top * 0.4
            sp.adjustments[0] = top / min(w, h)
        note = n["desc"] if caption else ""
        small = 11
        while size > 7 and (self.measure(n["title"], size) > w - 0.04 or note and self.measure(note, small) > w + 0.04
                            or (size + (small if note else 0)) * 1.2 / 72 > h - top - low):
            size, small = size - 0.5, max(small - 0.5, 7)
        lines = [{"text": n["title"], "size": size, "bold": True, "color": ink}]
        if note:
            lines.append({"text": note, "size": small, "color": self.card_muted, "bold": False})
        self.text(s, x - 0.04, y + top, w + 0.08, h - top - low, lines, size, align=PP_ALIGN.CENTER,
                  anchor=MSO_ANCHOR.MIDDLE, line_spacing=0.9)

    # ------------------------------------------------------------------ edges
    def edge_color(self, dashed):
        return mix(self.muted, self.black, 0.15) if dashed else self.black

    def segment(self, s, x1, y1, x2, y2, color, width, dashed, head):
        if head:
            c = self.arrow(s, x1, y1, x2, y2, color=color, width=width)
        else:
            c = self.line(s, x1, y1, x2, y2, color=color, width=width)
        if dashed:
            self.dash(c, "dash")

    def flow_runs(self, lines, edges, colors=None):
        return lines.stretches([(e["from"], e["to"], (e["dashed"], (colors or {}).get((e["from"], e["to"]),
                                                                                      self.edge_color(e["dashed"]))))
                                for e in edges if e["from"] in lines.boxes and e["to"] in lines.boxes])

    def flow_edges(self, s, runs, width):
        for p, q, (dashed, color), head in runs:
            self.segment(s, *p, *q, color, width, dashed, head)

    # ------------------------------------------------------------------ locator
    def map_width(self, names):
        """Width the locator takes from the title row (0 without a `Map:` line)."""
        if not names:
            return 0.0
        return min(MAP_MAX_W, self.span(self.places(self.locate(names)[0]))[0] * 0.86)

    def draw_map(self, s, names, top):
        panel, current = self.locate(names)
        done = self.passed(panel, current) if current else {n["title"] for n in panel["nodes"]}
        w = self.map_width(names)
        x, y, label, foot = W - PAD - w, top - 0.02, 0.26, 0.1 if panel["groups"] else 0.04
        self.panel_frame(s, panel, x, y, w, MAP_H, 10)
        at = self.places(panel)
        boxes = self.node_cells(panel, at, x, y + label, w, MAP_H - label - foot, min(row for _, row in at.values()))
        faint = mix(self.muted, self.ground, 0.6)
        lit = done | current
        colors = {(e["from"], e["to"]): self.black if all(self.members(e[k]) & lit for k in ("from", "to")) else faint
                  for e in self.flowmap["edges"]}
        self.group_frames(s, panel, boxes, 0.75, {g["title"]: faint for g in panel["groups"] if not set(g["nodes"]) & lit})
        titles = self.titles(panel, (x, y, w, MAP_H), 10)
        self.draw_titles(s, titles)
        lines = FlowLines(boxes, [self.stage(panel, (x, y, w, MAP_H), titles)], small=True)
        runs = self.flow_runs(lines, self.flowmap["edges"], colors)
        self.flow_edges(s, sorted(runs, key=lambda run: run[2][1] != faint), 1.0)   # greyed out ones below
        for n in panel["nodes"]:
            state = "now" if n["title"] in current else "done" if n["title"] in done else "next"
            self.flow_node(s, n, boxes[n["title"]], panel, state, 10)
