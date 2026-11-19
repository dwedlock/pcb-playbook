"""Orthogonal wire router for the generated schematic.

Grid maze router (A*) on a 1.27 mm grid. Rules that keep the drawing electrically honest:
  * two nets never run collinear through the same cell (that would join them),
  * a net may cross another only at a right angle, going straight through (no bend,
    no end point on a crossing - KiCad/Altium join wires at end points),
  * symbol bodies, pin lines, field text, power ports and no-connect flags are obstacles,
  * each pin is left in its outward direction.
Multi-pin nets are built as a tree: every further pin is routed to the nearest part of the
tree, and T-joins get a junction dot.
"""
import heapq

G = 1.27
DIRS = [(1, 0), (0, 1), (-1, 0), (0, -1)]          # E S W N  (schematic y grows downwards)
H, V, N = "H", "V", "N"


def cell(x, y):
    return (round(x / G), round(y / G))


def pos(c):
    return (round(c[0] * G, 4), round(c[1] * G, 4))


class Router:
    def __init__(self, w_mm, h_mm, bend=6, cross=5):
        self.W, self.H = int(w_mm / G), int(h_mm / G)
        self.blocked = set()
        self.use = {}            # cell -> {net: set of H/V/N}
        self.edges = {}          # net -> set of frozenset({c1, c2})
        self.pins = {}           # cell -> (net, outward dir index)
        self.bend, self.cross = bend, cross
        self.failed = []
        self.reserve = {}        # cell -> net that owns this pin-escape cell

    # ------------------------------------------------------------------ obstacles
    def block_rect(self, x0, y0, x1, y1):
        c0, c1 = cell(min(x0, x1), min(y0, y1)), cell(max(x0, x1), max(y0, y1))
        for i in range(c0[0], c1[0] + 1):
            for j in range(c0[1], c1[1] + 1):
                self.blocked.add((i, j))

    def add_pin(self, net, x, y, out_dir):
        c = cell(x, y)
        self.pins[c] = (net, DIRS.index(out_dir))
        self.blocked.discard(c)
        self._mark(c, net, N)

    def _mark(self, c, net, kind):
        self.use.setdefault(c, {}).setdefault(net, set()).add(kind)

    # ------------------------------------------------------------------ search
    def _other(self, c, net):
        return {k: v for k, v in self.use.get(c, {}).items() if k != net}

    def _route(self, net, src, targets):
        """src: pin cell. targets: {cell: set of allowed arrival dir indices, or None for any}."""
        sdir = self.pins[src][1]
        tx = [c[0] for c in targets]; ty = [c[1] for c in targets]
        bx0, bx1, by0, by1 = min(tx), max(tx), min(ty), max(ty)

        def h(c):
            dx = bx0 - c[0] if c[0] < bx0 else (c[0] - bx1 if c[0] > bx1 else 0)
            dy = by0 - c[1] if c[1] < by0 else (c[1] - by1 if c[1] > by1 else 0)
            return dx + dy

        start = (src[0] + DIRS[sdir][0], src[1] + DIRS[sdir][1])
        if start in targets and (targets[start] is None or sdir in targets[start]):
            return [(src, sdir), (start, sdir)]
        if not self._enter_ok(start, sdir, net, targets):
            return None
        g0 = 1 + (self.cross if self._crossing(start, net) else 0)
        heap = [(g0 + h(start), g0, start, sdir)]
        came = {(start, sdir): (src, sdir)}
        best = {(start, sdir): g0}
        while heap:
            f, g, c, d = heapq.heappop(heap)
            if best.get((c, d), 1e18) < g:
                continue
            if c in targets and (targets[c] is None or d in targets[c]):
                path = [(c, d)]
                while path[-1][0] != src:
                    path.append(came[path[-1]])
                return list(reversed(path))
            straight_only = self._crossing(c, net)
            for nd, (dx, dy) in enumerate(DIRS):
                if nd == (d + 2) % 4 or (straight_only and nd != d):
                    continue
                c2 = (c[0] + dx, c[1] + dy)
                if not self._enter_ok(c2, nd, net, targets):
                    continue
                ng = g + 1 + (self.bend if nd != d else 0) + (self.cross if self._crossing(c2, net) else 0)
                if ng < best.get((c2, nd), 1e18):
                    best[(c2, nd)] = ng
                    came[(c2, nd)] = (c, d)
                    heapq.heappush(heap, (ng + h(c2), ng, c2, nd))
        return None

    def _crossing(self, c, net):
        return bool(self._other(c, net))

    def _enter_ok(self, c, d, net, targets):
        if not (0 < c[0] < self.W and 0 < c[1] < self.H):
            return False
        if self.reserve.get(c, net) != net:
            return False
        if c in targets:
            return not self._other(c, net)
        if c in self.blocked or c in self.pins:
            return False
        orient = H if d in (0, 2) else V
        for kinds in self._other(c, net).values():
            if N in kinds or orient in kinds:
                return False
        own = self.use.get(c, {}).get(net)
        return not own    # never wander through our own copper except at the target

    # ------------------------------------------------------------------ nets
    def open_escapes(self):
        for c, (_, d) in self.pins.items():
            esc = (c[0] + DIRS[d][0], c[1] + DIRS[d][1])
            if esc not in self.pins:
                self.blocked.discard(esc)
            for k in (1, 2, 3):
                rc = (c[0] + DIRS[d][0] * k, c[1] + DIRS[d][1] * k)
                if rc in self.pins or rc in self.blocked and k > 1:
                    break
                self.reserve.setdefault(rc, self.pins[c][0])

    def route_net(self, net, pin_cells):
        tree = {pin_cells[0]}
        todo = list(pin_cells[1:])
        while todo:
            todo.sort(key=lambda p: min(abs(p[0] - t[0]) + abs(p[1] - t[1]) for t in tree))
            p = todo.pop(0)
            targets = {}
            for t in tree:
                if t in self.pins:           # arrive at a pin from outside only
                    targets[t] = {(self.pins[t][1] + 2) % 4}
                else:
                    kinds = self.use[t][net]
                    if N in kinds:
                        targets[t] = None
                    else:                    # T-join only perpendicular to the segment
                        targets[t] = {1, 3} if H in kinds else {0, 2}
            path = self._route(net, p, targets)
            if path is None:
                self.failed.append((net, p))
                tree.add(p)
                continue
            self._commit(net, path)
            tree |= {c for c, _ in path}

    def _commit(self, net, path):
        es = self.edges.setdefault(net, set())
        for i, (c, d) in enumerate(path):
            if i == 0 or i == len(path) - 1:
                self._mark(c, net, N)
            else:
                nd = path[i + 1][1]
                self._mark(c, net, N if nd != d else (H if d in (0, 2) else V))
            if i:
                es.add(frozenset((path[i - 1][0], c)))
        end = path[-1][0]
        if end not in self.pins:
            self.use[end][net] = {N}         # a join point is a node

    # ------------------------------------------------------------------ output
    def wires(self, net):
        """Merge unit edges into straight segments; return (segments, junction cells)."""
        es = self.edges.get(net, set())
        adj = {}
        for e in es:
            a, b = tuple(e)
            adj.setdefault(a, set()).add(b); adj.setdefault(b, set()).add(a)
        junctions = [c for c, n in adj.items() if len(n) >= 3 or (c in self.pins and len(n) >= 2)]
        segs, seen = [], set()
        for e in es:
            if e in seen:
                continue
            a, b = tuple(e)
            horiz = a[1] == b[1]
            line = [a, b]
            seen.add(e)
            for end in (0, 1):   # grow both ways while straight and through a degree-2 cell
                while True:
                    tip = line[-1] if end else line[0]
                    prev = line[-2] if end else line[1]
                    nxt = (2 * tip[0] - prev[0], 2 * tip[1] - prev[1])
                    ne = frozenset((tip, nxt))
                    if ne in es and ne not in seen and len(adj[tip]) == 2 and tip not in self.pins:
                        seen.add(ne)
                        if end:
                            line.append(nxt)
                        else:
                            line.insert(0, nxt)
                    else:
                        break
            segs.append((pos(line[0]), pos(line[-1]), horiz))
        return segs, [pos(c) for c in junctions]
