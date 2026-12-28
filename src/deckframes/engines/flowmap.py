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
GAP_X, GAP_Y = 0.16, 0.28  # between panels side by side, between rows
LABEL, FOOT = 0.34, 0.1    # a panel's title line and bottom margin
HEAD = 0.24          # a group's title line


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
    def span(panel):
        return (max(n["at"][0] for n in panel["nodes"]), max(n["at"][1] for n in panel["nodes"]))

    # ------------------------------------------------------------------ full chart
    def comp_flowmap(self, s, d, x, y, w, h):
        rows = [[p for p in d["panels"] if p["row"] == r] for r in sorted({p["row"] for p in d["panels"]})]
        depth = [max(self.span(p)[1] for p in ps) for ps in rows]
        # cylinders need more height than boxes: their text sits below the lid
        share = [n * (1.3 if any(v["shape"] == "db" for p in ps for v in p["nodes"]) else 1) for n, ps in zip(depth, rows)]
        unit = (h - GAP_Y * (len(rows) - 1) - (LABEL + FOOT) * len(rows)) / sum(share)
        boxes, frames, yy = {}, [], y
        for ps, n, k in zip(rows, depth, share):
            ph = LABEL + unit * k + FOOT
            slots = self.slots(ps, x, w)
            for p, (px, pw) in zip(ps, slots):
                self.panel_frame(s, p, px, yy, pw, ph, 15)
                boxes.update(self.node_cells(p, px, yy + LABEL, pw, unit * k, n, head=HEAD))
            frames.append((yy, yy + ph, [(px, px + pw) for px, pw in slots]))
            yy += ph + GAP_Y
        for p in d["panels"]:
            self.group_frames(s, p, boxes, 13)
        self.flow_edges(s, d["edges"], boxes, 1.75, frames)
        for p in d["panels"]:
            for n in p["nodes"]:
                self.flow_node(s, n, boxes[n["title"]], p, "done", 14, caption=True)
        if d["legend"]:
            self.flow_legend(s, d["legend"], frames, x, w)

    def slots(self, panels, x, w):
        """(left, width) of the panels in one row: their `x:` range, or a share of the width by columns."""
        if panels[0]["x"]:
            return [(x + w * p["x"][0] / 100, w * (p["x"][1] - p["x"][0]) / 100) for p in panels]
        pitch = (w - GAP_X * (len(panels) - 1)) / sum(self.span(p)[0] for p in panels)
        out = []
        for p in panels:
            out.append((x, pitch * self.span(p)[0]))
            x += out[-1][1] + GAP_X
        return out

    @staticmethod
    def node_cells(panel, x, y, w, h, depth, first=1.0, head=0.0):
        """Boxes of the nodes on a grid of `depth` rows, and of the groups around them (`head`: their title line).
        `first` is the row position at the top of the area."""
        cols, _ = FlowmapMixin.span(panel)
        cw, ch = w / cols, h / depth
        bw, tall = cw * 0.8, {"box": min(ch * 0.86, cw * 0.72), "db": min(ch * 0.93, cw * 0.8)}
        boxes = {}
        for n in panel["nodes"]:
            bh = tall[n["shape"]]
            boxes[n["title"]] = (x + (n["at"][0] - 0.5) * cw - bw / 2,
                                 y + (n["at"][1] - first + 0.5) * ch - bh / 2, bw, bh)
        for g in panel["groups"]:
            ins = [boxes[t] for t in g["nodes"]]
            px, py = cw * 0.05, ch * 0.1
            left, top = min(b[0] for b in ins) - px, min(b[1] for b in ins) - py - head
            boxes[g["title"]] = (left, top, max(b[0] + b[2] for b in ins) + px - left,
                                 max(b[1] + b[3] for b in ins) + py - top)
        return boxes

    def group_frames(self, s, panel, boxes, size=0, faint=None):
        """A box around the nodes of each group; `size` 0 leaves its title out."""
        base = self.pal(panel["tone"])
        for g in panel["groups"]:
            x, y, w, h = boxes[g["title"]]
            sp = self.shape(s, MSO_SHAPE.RECTANGLE, x, y, w, h, fill=mix(base, self.ground, 0.75),
                            line=(faint or {}).get(g["title"], self.black), lw=1.25 if size else 0.75)
            sp.name = f"flowgroup:{g['title']}"
            if size:
                self.text(s, x, y + 0.02, w, HEAD, g["title"], size, bold=True, color=self.title_ink,
                          align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

    def flow_legend(self, s, labels, frames, x, w):
        """What solid and dashed arrows mean, in the widest space an `x:` panel leaves free in its row."""
        free = [(right - left, left, (top + low) / 2) for top, low, panels in frames
                for left, right in ((x, panels[0][0]), (panels[-1][1], x + w))]
        room, left, cy = max(free)
        if room < 1.5:
            raise ValueError("flowmap: `legend:` needs a row with free space — give its panel an `x:` range")
        for k, label in enumerate(labels):
            y = cy + (k - (len(labels) - 1) / 2) * 0.32
            self.segment(s, left + 0.1, y, left + 0.65, y, self.edge_color(k == 1), 1.75, k == 1, True)
            self.text(s, left + 0.78, y - 0.15, room - 0.8, 0.3, label, 13, color=self.card_muted,
                      anchor=MSO_ANCHOR.MIDDLE)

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
        top = low = 0.0
        if db:  # the text stays between the lid and the rounded bottom
            top = min(0.13, 0.22 * h)
            low = top * 0.4
            sp.adjustments[0] = top / min(w, h)
        while size > 7 and self.measure(n["title"], size) > w - 0.04 and not caption:
            size -= 0.5
        lines = [{"text": n["title"], "size": size, "bold": True, "color": ink}]
        if caption and n["desc"]:
            lines.append({"text": n["desc"], "size": 11, "color": self.card_muted, "bold": False})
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

    @staticmethod
    def falls(a, b, rows):
        """(row of a, row of b) when the edge leaves at the bottom: b is in a lower row, or right below a."""
        ra, rb = (next((k for k, r in enumerate(rows) if r[0] <= box[1] <= r[1]), 0) for box in (a, b))
        below = b[1] >= a[1] + a[3] and abs(b[0] + b[2] / 2 - a[0] - a[2] / 2) < 0.01
        return (ra, rb) if rb > ra or below else None

    def route(self, a, b, x1, rows, nodes):
        """Corner points of an edge. Down: out at the bottom at `x1`, sideways between two rows and in at the top,
        beside the panels of the rows in between. A node with another one below it is left on the right side; a
        node below another one, or the first of its panel (whose title is above it), is entered on the left side.
        Otherwise right side → left side."""
        (ax, ay, aw, ah), (bx, by, bw, bh) = a, b
        fall = self.falls(a, b, rows)
        if fall and fall[0] == fall[1]:
            return [(x1, ay + ah), (x1, by)]
        if fall:
            ra, rb = fall
            x2, cy = bx + bw / 2, by + bh / 2
            start, last = [(x1, ay + ah)], [(x2, by)]
            if any(o[0] < x1 < o[0] + o[2] and ay + ah <= o[1] <= rows[ra][1] for o in nodes):
                x1 = ax + aw * 1.0625
                start = [(ax + aw, ay + ah / 2), (x1, ay + ah / 2)]
            edge = next(left for left, right in rows[rb][2] if left <= x2 <= right)
            if bx - edge < bw / 2:
                x2 = (max([edge - 0.32] + [right for _, right in rows[rb][2] if right <= edge]) + edge) / 2
                last = [(x2, cy), (bx, cy)]
            elif any(o[0] < x2 < o[0] + o[2] and rows[rb][0] <= o[1] < by - o[3] for o in nodes):
                x2 = bx - bw * 0.125
                last = [(x2, cy), (bx, cy)]
            between = [span for r in rows[ra + 1:rb] for span in r[2]]
            beside = sorted((v for left, right in between for v in (left - 0.12, right + 0.12)), key=lambda v: abs(v - x2))
            lane = next((v for v in (x1, x2, *beside) if not any(left < v < right for left, right in between)), x1)
            first, final = ((rows[k][1] + rows[k + 1][0]) / 2 for k in (ra, rb - 1))
            return [*start, (x1, first), (lane, first), (lane, final), (x2, final), *last]
        y1, y2 = ay + ah / 2, by + bh / 2
        if ay < y2 < ay + ah and bh <= ah:   # a group is tall enough to be met straight on
            y1 = y2
        elif by < y1 < by + bh:
            y2 = y1
        mid = (ax + aw + bx) / 2
        return [(ax + aw, y1), (mid, y1), (mid, y2), (bx, y2)]

    @staticmethod
    def corners(points):
        """The points without repeated ones and without those on a straight stretch."""
        out = []
        for p in points:
            if out and max(abs(p[0] - out[-1][0]), abs(p[1] - out[-1][1])) < 0.004:
                continue
            if len(out) > 1 and any(max(abs(p[i] - o[i]) for o in out[-2:]) < 0.004 for i in (0, 1)):
                out.pop()
            out.append(p)
        return out

    def flow_edges(self, s, edges, boxes, width, rows=(), colors=None):
        """Edges with the same target are drawn as one line with several feeders, so dashes never overlap: the
        stretches on one level that touch become one."""
        edges = [e for e in edges if e["from"] in boxes and e["to"] in boxes]
        nodes = [boxes[n["title"]] for p in self.flowmap["panels"] for n in p["nodes"] if n["title"] in boxes]
        parts = {}
        for e in edges:
            a, b = boxes[e["from"]], boxes[e["to"]]
            down = sorted((boxes[o["to"]][0] + boxes[o["to"]][2] / 2, o["to"]) for o in edges
                          if o["from"] == e["from"] and self.falls(a, boxes[o["to"]], rows))
            port = [name for _, name in down].index(e["to"]) + 1 if self.falls(a, b, rows) else 0
            pts = self.corners(self.route(a, b, a[0] + a[2] * port / (len(down) + 1), rows, nodes))
            color = (colors or {}).get((e["from"], e["to"]), self.edge_color(e["dashed"]))
            for k, (p, q) in enumerate(zip(pts, pts[1:])):
                head, axis = k == len(pts) - 2, int(abs(p[0] - q[0]) < 0.004)
                parts.setdefault((e["to"], e["dashed"], color, head, axis, round(p[1 - axis], 3)), []).append((p, q))
        for (_, dashed, color, head, axis, _), same in parts.items():
            runs = []
            for lo, hi in sorted((sorted(part, key=lambda pt: pt[axis]) for part in same), key=lambda run: run[0][axis]):
                if runs and lo[axis] <= runs[-1][1][axis] + 0.004:
                    runs[-1][1] = max(runs[-1][1], hi, key=lambda pt: pt[axis])
                else:
                    runs.append([lo, hi])
            for p, q in runs:
                if head and max(abs(p[0] - same[0][1][0]), abs(p[1] - same[0][1][1])) < 0.004:
                    p, q = q, p
                self.segment(s, *p, *q, color, width, dashed, head)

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
        x, y, label, foot = W - PAD - w, top - 0.02, 0.26, 0.1 if panel["groups"] else 0.04
        self.panel_frame(s, panel, x, y, w, MAP_H, 10)
        first = min(n["at"][1] for n in panel["nodes"])
        boxes = self.node_cells(panel, x, y + label, w, MAP_H - label - foot, self.span(panel)[1] - first + 1, first)
        faint = mix(self.muted, self.ground, 0.6)
        lit = done | current
        colors = {(e["from"], e["to"]): self.black if all(self.members(e[k]) & lit for k in ("from", "to")) else faint
                  for e in self.flowmap["edges"]}
        self.group_frames(s, panel, boxes, faint={g["title"]: faint for g in panel["groups"] if not set(g["nodes"]) & lit})
        self.flow_edges(s, self.flowmap["edges"], boxes, 1.0, colors=colors)
        for n in panel["nodes"]:
            state = "now" if n["title"] in current else "done" if n["title"] in done else "next"
            self.flow_node(s, n, boxes[n["title"]], panel, state, 10)
