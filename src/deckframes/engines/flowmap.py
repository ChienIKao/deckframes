"""flowmap: a staged pipeline chart drawn once in full, then reused as a locator on later slides.

The ```flowmap block draws every panel (rows stack top → bottom, nodes run left → right). A `Map: node`
line on any slide puts that node's panel in the top-right corner: the current node is filled, the nodes
leading to it keep their ink, the ones still to come are greyed out. `Map: panel title` shows the whole stage.
"""
from __future__ import annotations

from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN

from .style import W, mix

PAD = 0.55
MAP_H = 1.2          # locator height
MAP_MAX_W = 4.7
TITLE_MIN = 20       # a title beside a locator shrinks to this size, then wraps


class FlowmapMixin:
    flowmap = None   # the deck's flowmap block, set by build()

    # ------------------------------------------------------------------ lookup
    def locate(self, names):
        """Names of a `Map:` line → (panel, current node names); a panel title gives no current node."""
        if self.flowmap is None:
            raise ValueError("Map: needs a ```flowmap block somewhere in the deck")
        for p in self.flowmap["panels"]:
            nodes = [n["title"] for n in p["nodes"]]
            hit = [n for n in names if n in nodes]
            if len(hit) == len(names):
                return p, set(hit)
        for p in self.flowmap["panels"]:
            if names == [p["title"]]:
                return p, set()
        raise ValueError(f"Map: {', '.join(names)} — not nodes of one flowmap panel, nor a panel title")

    def passed(self, panel, current):
        """Nodes of the panel that lead to a current node (the current ones excluded)."""
        inside = {n["title"] for n in panel["nodes"]}
        seen, todo = set(), list(current)
        while todo:
            b = todo.pop()
            for e in self.flowmap["edges"]:
                if e["to"] == b and e["from"] in inside - seen - current:
                    seen.add(e["from"])
                    todo.append(e["from"])
        return seen

    @staticmethod
    def span(panel):
        return (max(n["at"][0] for n in panel["nodes"]), max(n["at"][1] for n in panel["nodes"]))

    # ------------------------------------------------------------------ full chart
    def comp_flowmap(self, s, d, x, y, w, h):
        rows = sorted({p["row"] for p in d["panels"]})
        gap_x, gap_y, label = 0.16, 0.42, 0.42
        depth = {r: max(self.span(p)[1] for p in d["panels"] if p["row"] == r) for r in rows}
        unit = (h - gap_y * (len(rows) - 1) - (label + 0.12) * len(rows)) / sum(depth.values())
        boxes, frames, yy = {}, {}, y
        for r in rows:
            ps = [p for p in d["panels"] if p["row"] == r]
            ph = label + 0.12 + unit * depth[r]
            pitch = (w - gap_x * (len(ps) - 1)) / sum(self.span(p)[0] for p in ps)
            px = x
            for p in ps:
                pw = pitch * self.span(p)[0]
                self.panel_frame(s, p, px, yy, pw, ph, 15)
                boxes.update(self.node_cells(p, px, yy + label, pw, unit * depth[r], depth[r]))
                frames[p["title"]] = (yy, yy + ph)
                px += pw + gap_x
            yy += ph + gap_y
        self.flow_edges(s, d["edges"], boxes, frames, 1.75)
        for p in d["panels"]:
            for n in p["nodes"]:
                self.flow_node(s, n, boxes[n["title"]], p, "done", 14, caption=True)

    @staticmethod
    def node_cells(panel, x, y, w, h, depth, first=1.0):
        """Node boxes on a grid of `depth` rows; `first` is the row position at the top of the area."""
        cols, _ = FlowmapMixin.span(panel)
        cw, ch = w / cols, h / depth
        bw, bh = cw * 0.8, min(ch * 0.8, cw * 0.72)
        return {n["title"]: (x + (n["at"][0] - 0.5) * cw - bw / 2, y + (n["at"][1] - first + 0.5) * ch - bh / 2, bw, bh)
                for n in panel["nodes"]}

    def panel_frame(self, s, p, x, y, w, h, size):
        base = self.pal(p["tone"])
        sp = self.shape(s, MSO_SHAPE.RECTANGLE, x, y, w, h, fill=mix(base, self.ground, 0.9), line=base,
                        lw=1.0 + size / 20)
        self.dash(sp, "dash")
        m, th = size / 150, size / 72 * 1.5
        self.text(s, x + m, y + 0.03, w - 2 * m, th, p["title"], size, bold=True, color=self.title_ink,
                  anchor=MSO_ANCHOR.MIDDLE)
        if p["tag"]:
            tw = self.measure(p["tag"], size) + 0.2
            self.text(s, x + w - tw - m, y + 0.03, tw, th, p["tag"], size, bold=True, color=base,
                      align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE, font="heading")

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
        top = 0.0
        if db:
            sp.adjustments[0] = min(0.5, 0.22 * h / min(w, h))
            top = 0.12 * h
        while size > 7 and self.measure(n["title"], size) > w - 0.04 and not caption:
            size -= 0.5
        lines = [{"text": n["title"], "size": size, "bold": True, "color": ink}]
        if caption and n["desc"]:
            lines.append({"text": n["desc"], "size": 11, "color": self.card_muted, "bold": False})
        self.text(s, x - 0.04, y + top, w + 0.08, h - top, lines, size, align=PP_ALIGN.CENTER,
                  anchor=MSO_ANCHOR.MIDDLE)

    # ------------------------------------------------------------------ edges
    def segment(self, s, x1, y1, x2, y2, color, width, dashed, head):
        if head:
            c = self.arrow(s, x1, y1, x2, y2, color=color, width=width)
        else:
            c = self.line(s, x1, y1, x2, y2, color=color, width=width)
        if dashed:
            self.dash(c, "dash")

    def flow_edges(self, s, edges, boxes, frames, width, colors=None):
        """Solid edges leave on the right and enter on the left; edges to a lower row leave at the bottom,
        turn in the gap between the rows and enter at the top."""
        colors = colors or {}
        for e in edges:
            if e["from"] not in boxes or e["to"] not in boxes:
                continue
            (ax, ay, aw, ah), (bx, by, bw, bh) = boxes[e["from"]], boxes[e["to"]]
            color = colors.get((e["from"], e["to"]), mix(self.muted, self.black, 0.15) if e["dashed"] else self.black)
            if by > ay + ah and frames and self.frame_of(frames, ay) != self.frame_of(frames, by):
                x1, y1, x2, y2 = ax + aw / 2, ay + ah, bx + bw / 2, by
                mid = self.frame_of(frames, ay)[1] + 0.21
                pts = [(x1, y1), (x1, mid), (x2, mid), (x2, y2)]
            else:
                x1, y1, x2, y2 = ax + aw, ay + ah / 2, bx, by + bh / 2
                mid = (x1 + x2) / 2
                pts = [(x1, y1), (mid, y1), (mid, y2), (x2, y2)]
            pts = [p for k, p in enumerate(pts) if k == 0 or max(abs(p[0] - pts[k - 1][0]),
                                                                 abs(p[1] - pts[k - 1][1])) > 0.004]
            for k, (p, q) in enumerate(zip(pts, pts[1:])):
                self.segment(s, *p, *q, color, width, e["dashed"], k == len(pts) - 2)

    @staticmethod
    def frame_of(frames, y):
        return next(f for f in frames.values() if f[0] <= y <= f[1])

    # ------------------------------------------------------------------ locator
    def map_width(self, names):
        """Width the locator takes from the title row (0 without a `Map:` line)."""
        if not names:
            return 0.0
        return min(MAP_MAX_W, self.span(self.locate(names)[0])[0] * 0.86)

    def draw_map(self, s, names, top):
        panel, current = self.locate(names)
        done = self.passed(panel, current) if current else {n["title"] for n in panel["nodes"]}
        w = self.map_width(names)
        x, y, label = W - PAD - w, top - 0.02, 0.26
        self.panel_frame(s, panel, x, y, w, MAP_H, 10)
        first = min(n["at"][1] for n in panel["nodes"])
        boxes = self.node_cells(panel, x, y + label, w, MAP_H - label - 0.04, self.span(panel)[1] - first + 1, first)
        faint = mix(self.muted, self.ground, 0.6)
        lit = done | current
        colors = {(e["from"], e["to"]): self.black if {e["from"], e["to"]} <= lit else faint
                  for e in self.flowmap["edges"]}
        self.flow_edges(s, self.flowmap["edges"], boxes, {}, 1.0, colors)
        for n in panel["nodes"]:
            state = "now" if n["title"] in current else "done" if n["title"] in done else "next"
            self.flow_node(s, n, boxes[n["title"]], panel, state, 10)
