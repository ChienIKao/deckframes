"""Where the lines of a flowmap run, as plain geometry: boxes in, straight stretches out.

Inside a stage a line goes from the right side of a node to the left side of a later one, or from the bottom to the
top when the later one is below it. Between stages it keeps to the gaps: out at the bottom or the top, along the gap
between two rows, past the stages in between, and in at the top, or at the bottom when it comes from below. The first
node of a stage (the stage title is above it) and a node with another one in the way are entered at the left side.

A drawing must not show a link that is not there: lines that join different nodes stay apart, and a line without a
free way is refused. Lines keep clear of titles as long as there is another way.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import cmp_to_key
from itertools import combinations

NEAR = 0.004   # closer than this is the same place (inches)
AIR = 0.06     # least distance between a line and what it passes
TRACK = 0.09   # between two lines side by side


@dataclass(frozen=True)
class Gap:
    """A height in the gap below row `row`, settled once all lines are known."""
    row: int


@dataclass(frozen=True)
class Link:
    start: str
    end: str
    style: tuple  # (dashed, colour)
    way: str      # how it leaves its start: see FlowLines.way
    side: str     # where it arrives: at the "left", "top" or "bottom"

    @property
    def line(self):
        """Links to one node in one style end as a single line."""
        return self.end, self.style

    def meets(self, other, known):
        """Whether the two may share a stretch: they have a node in common, or all four links between their nodes exist."""
        kind = self.style[0]
        return (self.start == other.start or self.end == other.end or kind == other.style[0]
                and {(self.start, other.end, kind), (other.start, self.end, kind)} <= known)

    def __str__(self):
        return f"{self.start} -> {self.end}"


def corners(points):
    """The points without repeated ones and without those on a straight stretch."""
    out = []
    for p in points:
        if out and max(abs(p[0] - out[-1][0]), abs(p[1] - out[-1][1])) < NEAR:
            continue
        if len(out) > 1 and any(max(abs(p[i] - o[i]) for o in out[-2:]) < NEAR for i in (0, 1)):
            out.pop()
        out.append(p)
    return out


def through(p, q, box, air=-0.01):
    """Whether the stretch p–q runs through a box, or closer to it than `air`."""
    x, y, w, h = box
    return (min(p[0], q[0]) < x + w + air and max(p[0], q[0]) > x - air
            and min(p[1], q[1]) < y + h + air and max(p[1], q[1]) > y - air)


class FlowLines:
    """`boxes`: name → (x, y, w, h) of every node and group. `stages`: a dict per stage with its `title`, its `box`,
    the first and last row it covers (`rows`), its `nodes`, its `groups` (title → node names) and its `texts`
    (titles and tags, each with its `box`); `down` when its nodes run downwards. `rows`: (top, bottom) of every row.
    A corner map is `small`: one stage and no rows, and no line is refused, as the full chart has passed."""

    def __init__(self, boxes, stages, rows=(), small=False):
        self.boxes, self.stages, self.rows, self.small = boxes, stages, rows, small
        self.air, self.track = (AIR / 2, TRACK / 2) if small else (AIR, TRACK)
        self.home = {name: st for st in stages for name in [*st["nodes"], *st["groups"]]}
        self.groups = {title: nodes for st in stages for title, nodes in st["groups"].items()}
        self.crowd = {}     # row → lines that run one below the other in the gap below it
        self.over = []      # titles and tags that a line runs through all the same

    def stretches(self, edges):
        """[(p, q, style, has an arrow head)] for `edges` = [(from, to, style)]. Edges to one node in one style end
        as a single line with several feeders, so dashes never lie on each other."""
        links = [Link(a, b, style, *self.way(a, b)) for a, b, style in edges]
        known = {(ln.start, ln.end, ln.style[0]) for ln in links}

        def port(name, side, *key):   # x of a line at the top or the bottom of a node, among all lines there
            used = sorted({(self.centre(ln.end), ln.end) for ln in links if (ln.start, ln.way) == (name, side)}
                          | {(self.centre(name), name, *ln.style) for ln in links if (ln.end, ln.side) == (name, side)})
            x, _, w, _ = self.boxes[name]
            return x + w * (used.index(key) + 1) / (len(used) + 1)

        routes = []
        for ln in links:
            leave = port(ln.start, ln.way, self.centre(ln.end), ln.end) if ln.way in ("top", "bottom") else None
            arrive = port(ln.end, ln.side, self.centre(ln.end), ln.end, *ln.style) if ln.way in ("top", "bottom") and ln.side != "left" else None
            # lines that turn in the same gap of a stage may share the turn
            others = [(o, points) for o, points in routes if o.line != ln.line
                      and not (ln.way == o.way in ("right", "down") and ln.style[0] == o.style[0] and ln.meets(o, known))]
            tips = [points[-1] for o, points in routes if o.line == ln.line]
            best = None
            for points in self.options(ln, leave, arrive):
                wrong = bool(self.trouble(ln, points))
                if best and wrong > best[0][0]:
                    continue
                shared = [(self.shared(points, theirs, self.track * 0.9), ln.meets(o, known)) for o, theirs in others]
                cost = (wrong, sum(n for n, fine in shared if not fine), len(self.words(points)),
                        sum(n for n, fine in shared if fine) + sum(tip != points[-1] for tip in tips))
                if best is None or cost < best[0]:
                    best = cost, points
                if not any(cost):
                    break
            routes.append((ln, best[1]))
        level = self.settle(routes)
        routes = [(ln, corners([(x, level[y, ln.line] if isinstance(y, Gap) else y) for x, y in points]))
                  for ln, points in routes]
        self.over = [text for ln, points in routes for text in self.words(points)]
        for ln, points in () if self.small else routes:
            if trouble := self.trouble(ln, points):
                raise ValueError(f"flowmap: the line {ln} would {trouble}")
        for (one, points), (two, theirs) in () if self.small else combinations(routes, 2):
            if not one.meets(two, known) and self.shared(points, theirs, 0.02):
                raise ValueError(f"flowmap: the lines {one} and {two} would run over each other; change the rows of "
                                 "their nodes with `at:`")
        return self.merged(routes)

    @staticmethod
    def merged(routes):
        """Stretches of one line that lie on each other become one."""
        parts, out = {}, []
        for ln, points in routes:
            for p, q in zip(points, points[1:]):
                axis = int(abs(p[0] - q[0]) < NEAR)
                # arrows that arrive on the same side share their last stretch
                tip = (round(q[0], 2), round(q[1], 2), q[axis] > p[axis]) if q == points[-1] else None
                parts.setdefault((ln.line, axis, round(p[1 - axis], 3), tip), []).append(sorted((p, q), key=lambda v: v[axis]))
        for ((_, style), axis, _, tip), same in parts.items():
            runs = []
            for lo, hi in sorted(same, key=lambda run: run[0][axis]):
                if runs and lo[axis] <= runs[-1][1][axis] + NEAR:
                    runs[-1][1] = max(runs[-1][1], hi, key=lambda v: v[axis])
                else:
                    runs.append([lo, hi])
            out += [(*(run if not tip or tip[2] else run[::-1]), style, bool(tip)) for run in runs]
        return out

    # ------------------------------------------------------------------ one line
    def centre(self, name):
        return self.boxes[name][0] + self.boxes[name][2] / 2

    def others(self, name):
        """Boxes of the other nodes of its stage; for a group those outside it."""
        st = self.home[name]
        return [self.boxes[n] for n in st["nodes"] if n != name and n not in st["groups"].get(name, ())]

    def way(self, a, b):
        """How the line leaves a (`down` or `right` to a node of its stage, or through a gap at the `top` or `bottom`)
        and the side of b where it arrives."""
        (ax, ay, aw, ah), (bx, by, _, bh) = self.boxes[a], self.boxes[b]
        sa, sb = self.home[a], self.home[b]
        if sa is sb:
            down = by >= ay + ah and (sa["down"] or abs(self.centre(a) - self.centre(b)) < 0.01)
            return ("down", "top") if down else ("right", "left")
        if sb["rows"][0] > sa["rows"][1]:
            return "bottom", self.entry(b, sb["rows"][0] - 1)
        if sb["rows"][1] < sa["rows"][0]:
            return "top", self.entry(b, sb["rows"][1])
        y1, y2, lane = ay + ah / 2, by + bh / 2, self.left_of(sb)
        walls = self.others(a) + self.others(b) + [st["box"] for st in self.stages if st is not sa and st is not sb]
        clear = lane > ax + aw and not any(through((ax + aw, y1), (lane, y1), box) or through((lane, y2), (bx, y2), box)
                                           for box in walls)
        above, below = sa["rows"][0] - 1, sa["rows"][1]
        up, down = above >= 0, below < len(self.rows) - 1     # is there a gap on that side
        if clear or not (up or down):
            return "right", "left"
        if up and (self.is_open(above, self.centre(a), lane) or not down):
            return "top", self.entry(b, above)
        return "bottom", self.entry(b, below)

    def entry(self, name, gap):
        """Side where a line out of a gap arrives. The title of a stage is above its first node."""
        (x, y, _, _), rows = self.boxes[name], self.home[name]["rows"]
        column = [o[1] for o in self.others(name) if o[0] < self.centre(name) < o[0] + o[2]]
        if gap == rows[0] - 1 and y <= min(column, default=y) and any(o[0] + o[2] <= x for o in self.others(name)):
            return "top"
        return "bottom" if gap == rows[1] and y >= max(column, default=y) else "left"

    def options(self, ln, leave, arrive):
        """Ways the line can go as lists of corner points, the plainest first; heights in the gaps are still open.
        `leave` and `arrive`: its x at the top or bottom of its nodes."""
        a, b, way = ln.start, ln.end, ln.way
        (ax, ay, aw, ah), (bx, by, bw, bh) = self.boxes[a], self.boxes[b]
        sa, sb = self.home[a], self.home[b]
        if way == "down":
            x1, x2 = self.centre(a), self.centre(b)
            for y in self.turns(ay + ah, by, [(o[1], o[1] + o[3]) for o in self.others(b)]):
                yield [(x1, ay + ah), (x1, y), (x2, y), (x2, by)]
            return
        y1, y2 = ay + ah / 2, by + bh / 2
        if way == "right":
            if a in sa["groups"] and ay < y2 < ay + ah:   # a group is tall enough to be met straight on
                y1 = y2
            elif b in sb["groups"] and by < y1 < by + bh:
                y2 = y1
            if sa is sb:
                places = self.turns(ax + aw, bx, [(o[0], o[0] + o[2]) for o in self.others(b)])
            else:
                places = self.tracks(self.left_of(sb), ax + aw, bx)
            for x in places:
                yield [(ax + aw, y1), (x, y1), (x, y2), (bx, y2)]
            return
        first = sa["rows"][0] - 1 if way == "top" else sa["rows"][1]
        starts = [(x, [(x, ay if way == "top" else ay + ah)]) for x in self.spots(leave, ax, aw)
                  if not any(o[0] < x < o[0] + o[2] and (o[1] < ay if way == "top" else o[1] > ay) for o in self.others(a))]
        # around what is in the way above or below
        right = min((o[0] for o in self.others(a) if o[0] >= ax + aw), default=sa["box"][0] + sa["box"][2])
        starts += [(x, [(ax + aw, y1), (x, y1)]) for x in self.tracks(min(ax + aw + 0.1, (ax + aw + right) / 2), ax + aw, right)]
        below, above = sb["rows"][0] > sa["rows"][1], sb["rows"][1] < sa["rows"][0]
        last = sb["rows"][0] - 1 if below else sb["rows"][1] if above else first
        beside = [o[0] + o[2] for o in self.others(b) if o[0] + o[2] <= bx]
        near = last in (sb["rows"][0] - 1, sb["rows"][1])
        x2 = (max(beside) + bx) / 2 if beside and near else self.left_of(sb)
        behind = [t["box"][0] + t["box"][2] + self.air for t in sb["texts"]]     # just past a title
        ends = [(x, [(x, y2), (bx, y2)]) for x in (*self.tracks(x2, 0, bx), *(x for x in behind if x < bx - self.air))]
        if ln.side != "left":
            ends = [(x, [(x, by if ln.side == "top" else by + bh)]) for x in self.spots(arrive, bx, bw)] + ends
        for x1, start in starts:
            for x, end in ends:
                for lane in self.lanes(first, last, x1, x):
                    yield [*start, (x1, Gap(first)), (lane, Gap(first)), (lane, Gap(last)), (x, Gap(last)), *end]

    def left_of(self, st):
        """x of a line that reaches a stage from the left: midway to its neighbour, close by when there is none."""
        edge = st["box"][0]
        near = [o["box"][0] + o["box"][2] for o in self.stages if o is not st and o["box"][0] < edge
                and o["rows"][0] <= st["rows"][1] and st["rows"][0] <= o["rows"][1]]
        return (max([edge - 0.32, *near]) + edge) / 2

    def tracks(self, x, left, right):
        """x and places beside it for a run up or down between `left` and `right`, none on the side of a stage."""
        sides = [v for st in self.stages for v in (st["box"][0], st["box"][0] + st["box"][2])]
        return [x] + [v for k in (-1, 1, -2, 2, -3, 3) for v in [x + k * self.track]
                      if left + self.air < v < right - self.air and all(abs(v - side) > self.air / 2 for side in sides)]

    def turns(self, start, end, blocks):
        """Places between two nodes of a stage where a line may turn: in the gaps that `blocks` leave, the last one first."""
        gaps = []
        for lo, hi in sorted(b for b in blocks if start - NEAR < b[0] and b[1] < end + NEAR):
            if lo > start:
                gaps.insert(0, (start, lo))
            start = max(start, hi)
        gaps.insert(0, (start, end))
        places = [self.tracks((lo + hi) / 2, lo, hi) for lo, hi in gaps]
        return [p[0] for p in places] + [v for p in places for v in p[1:]]

    def spots(self, x, left, w):
        """x and other places where a line may meet the top or the bottom of a node."""
        return [x] + [v for v in (x - 2 * self.track, x + 2 * self.track, left + w * 0.15, left + w * 0.85)
                      if left + self.air < v < left + w - self.air]

    def is_open(self, gap, x1, x2):
        """Whether no stage that covers both rows closes the gap between x1 and x2."""
        return not any(st["rows"][0] <= gap < st["rows"][1] and st["box"][0] < max(x1, x2)
                       and st["box"][0] + st["box"][2] > min(x1, x2) for st in self.stages)

    def lanes(self, first, last, x1, x2):
        """Places for the run from gap `first` to gap `last`, past the stages of the rows in between."""
        if first == last:
            return [x1]
        lo, hi = sorted((first, last))
        walls = sorted((st["box"][0], st["box"][0] + st["box"][2]) for st in self.stages
                       if st["rows"][0] <= hi and st["rows"][1] > lo)
        beside = [(a[1] + b[0]) / 2 for a, b in zip(walls, walls[1:])]
        beside += [v for left, right in walls for k in range(4) for v in (left - 0.12 - k * TRACK, right + 0.12 + k * TRACK)]
        return [v for v in (x1, x2, *sorted(beside, key=lambda v: abs(v - x2)))
                if not any(left - AIR < v < right + AIR for left, right in walls)
                and self.is_open(first, x1, v) and self.is_open(last, v, x2)] or [x1]

    # ------------------------------------------------------------------ all lines
    def height(self, y):
        return (self.rows[y.row][1] + self.rows[y.row + 1][0]) / 2 if isinstance(y, Gap) else y

    def legs(self, points):
        """(axis it runs along, its place on the other axis, from, to) of every stretch, but those along a gap, which
        have no height yet. A run into a gap may end anywhere in it, so it counts down to the other side."""
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            if isinstance(y1, Gap) and y1 == y2:
                continue
            if abs(x1 - x2) < NEAR:
                sides = [v for y in (y1, y2) for v in ((self.rows[y.row][1], self.rows[y.row + 1][0]) if isinstance(y, Gap) else (y,))]
                yield 1, x1, min(sides), max(sides)
            else:
                yield 0, y1, min(x1, x2), max(x1, x2)

    def shared(self, one, two, near):
        """How many stretches of two lines run along each other, closer than `near`."""
        return sum(i == k and abs(u - v) < near and min(hi, top) - max(lo, low) > NEAR
                   for i, u, lo, hi in self.legs(one) for k, v, low, top in self.legs(two))

    def settle(self, routes):
        """{(gap, line): height}. Lines that would lie on each other in a gap run one below the other, in the order
        with the fewest crossings."""
        runs = {}   # gap → line → (all x, x of the parts that come from above, x of those from below)
        for ln, points in routes:
            for k, (x, y) in enumerate(points):
                if isinstance(y, Gap):
                    run = runs.setdefault(y, {}).setdefault(ln.line, ([], [], []))
                    run[0].append(x)
                    for _, v in points[max(k - 1, 0):k + 2]:
                        if v != y:
                            run[1 if self.height(v) < self.height(y) else 2].append(x)
        out = {}
        for gap, lines in runs.items():
            def inside(xs, i):
                return sum(min(lines[i][0]) + NEAR < x < max(lines[i][0]) - NEAR for x in xs)

            def crossings(i, j):   # when i runs above j; parts at one x would even lie on each other
                return (inside(lines[j][1], i) + inside(lines[i][2], j)
                        + sum(2 for x in lines[j][1] for v in lines[i][2] if abs(x - v) < TRACK / 2))

            depth = {}
            for i in sorted(lines, key=cmp_to_key(lambda i, j: crossings(i, j) - crossings(j, i))):
                depth[i] = 1 + max((n for j, n in depth.items() if min(lines[i][0]) < max(lines[j][0]) + TRACK
                                    and min(lines[j][0]) < max(lines[i][0]) + TRACK), default=0)
            top, low = self.rows[gap.row][1], self.rows[gap.row + 1][0]
            self.crowd[gap.row] = max(depth.values())
            out.update({(gap, i): top + (low - top) * n / (self.crowd[gap.row] + 1) for i, n in depth.items()})
        return out

    def words(self, points):
        """Titles and tags the line runs through."""
        points = [(x, self.height(y)) for x, y in points]
        return [text for st in self.stages for text in st["texts"]
                if any(through(p, q, text["box"], 0.02) for p, q in zip(points, points[1:]))]

    def trouble(self, ln, points):
        """What the line would do wrong: run behind a node or a group, or across a stage, it has nothing to do with."""
        ends = {ln.start, ln.end}     # only their sides may be touched
        points = [(x, self.height(y)) for x, y in points]
        for p, q in zip(points, points[1:]):
            for name, box in self.boxes.items():
                if not ends & {*self.groups.get(name, ())} and through(p, q, box, -0.01 if name in ends else 0.02):
                    return f"run behind {name!r}; move a node with `at:`"
            for st in self.stages:
                if not ends & {*st["nodes"], *st["groups"]} and through(p, q, st["box"]):
                    return f"cross {st['title']!r}; leave room beside it with `x:`"
        return ""
