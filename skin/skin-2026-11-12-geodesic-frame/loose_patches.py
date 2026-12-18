#!/usr/bin/env python3
"""
Loose patches (Remy, 2026-11-17): spokes that are not part of a pentagon patch (the loose spokes, the edge spokes to the spine and the braces)
are joined into flat pieces too, so there are as few single spokes as possible. A piece is a tree of spokes that share nodes: the first
spoke lies along the x axis; each next spoke leaves a node of a placed spoke at the angle it has in 3D (measured in the surface's tangent
plane there), so nothing is stretched. A spoke is added only if it does not overlap what is placed and the piece still fits a 4 x 8 ft sheet.
Needs numpy and shapely.
"""
import math

import numpy as np
from shapely.geometry import Point
from shapely.ops import unary_union

import geom

SHEET = (48.0, 96.0)
OVERLAP_OK = 0.02
GAP = 0.06                                  # inches kept between parts of one piece (except at the joint a spoke starts from)
MAX_SPOKES = 400
MIN_PIECE = 10                              # a loose patch should have at least this many spokes (Remy, 2026-11-18); smaller ones are merged into neighbours or grown


class LoosePatcher:
    def __init__(self, fr, w, D, f, sid=None):
        self.fr, self.w, self.D, self.f = fr, w, max(D, w), f
        self.R = geom.tip_radius(w, D)
        self.sid = sid or {}
        self.spokes = []                          # dict(key, a, b, L, edge) ; for an edge spoke b is the spine-edge node and the far end is virtual
        for a, b in fr.loose:
            self.spokes.append(dict(key=frozenset((a, b)), a=a, b=b, L=float(np.linalg.norm(fr.V[a] - fr.V[b])), edge=False))
        for e in fr.braces:
            a, b = sorted(e)
            self.spokes.append(dict(key=frozenset((a, b)), a=a, b=b, L=float(np.linalg.norm(fr.V[a] - fr.V[b])), edge=False))
        for t in (fr.layout.get("spine", {}) or {}).get("edges", []) if fr.spine else []:
            n, e = t["node"], t["edge"]
            self.spokes.append(dict(key=frozenset((n, e)), a=n, b=e, L=float(np.linalg.norm(fr.V[e] - fr.V[n])) + self.R, edge=True))
        self.at = {}                              # node -> spoke indices that can hang on it (an edge spoke hangs only on its own node)
        for i, s in enumerate(self.spokes):
            self.at.setdefault(s["a"], []).append(i)
            if not s["edge"]:
                self.at.setdefault(s["b"], []).append(i)

    # ---- geometry -------------------------------------------------------------------------------
    def tan_vec(self, node, other):
        """Direction from `node` toward node `other`, projected on the surface's tangent plane at `node`."""
        fr = self.fr
        d = fr.V[other] - fr.V[node]
        N = fr.vnorm[node]
        t = d - N * float(np.dot(d, N))
        return t / (np.linalg.norm(t) or 1.0)

    def rel_angle(self, node, ref_other, new_other):
        N = self.fr.vnorm[node]
        t0, t1 = self.tan_vec(node, ref_other), self.tan_vec(node, new_other)
        return math.atan2(float(np.dot(N, np.cross(t0, t1))), float(np.dot(t0, t1)))

    def shape(self, p0, p1):
        return geom.spoke_shape(tuple(p0), tuple(p1), self.w, self.D, 0.0, ends=(True, True))

    @staticmethod
    def fits(g):
        rect = g.minimum_rotated_rectangle
        xs, ys = rect.exterior.coords.xy
        a = math.hypot(xs[1] - xs[0], ys[1] - ys[0]); b = math.hypot(xs[2] - xs[1], ys[2] - ys[1])
        a, b = sorted((a, b))
        return a <= SHEET[0] and b <= SHEET[1]

    # ---- growing --------------------------------------------------------------------------------
    def _grow(self, queue, base_shape, free, placed, shapes, cap):
        """Hang free spokes on the nodes in `queue` (node, flat position, node the reference spoke goes to, its direction there)."""
        nodepos = {}
        for q_ in queue:
            nodepos.setdefault(q_[0], []).append(np.asarray(q_[1], float))
        for i_, pl_ in placed.items():
            nodepos.setdefault(pl_["start"], []).append(pl_["p0"])
        qi = 0
        while qi < len(queue) and len(placed) < cap:
            node, pos, ref_other, th_ref = queue[qi]; qi += 1
            for i in sorted(self.at.get(node, [])):
                if i in placed or i not in free:
                    continue
                s = self.spokes[i]
                other = s["b"] if s["a"] == node else s["a"]
                th = th_ref + self.rel_angle(node, ref_other, other)
                end = pos + s["L"] * np.array([math.cos(th), math.sin(th)])
                sh = self.shape(pos, end)
                others = unary_union([base_shape] + list(shapes.values())) if base_shape is not None else unary_union(list(shapes.values()))
                # two ends of one flat piece may never overlap (it could not be cut): everything but the joint at the spoke's own start must keep a small gap
                over = sh.buffer(GAP, 8).intersection(others).difference(Point(float(pos[0]), float(pos[1])).buffer(self.R + 0.05 + GAP, 16))
                if over.area > OVERLAP_OK:
                    continue
                if not self.fits(unary_union([others, sh])):
                    continue
                placed[i] = dict(p0=pos, p1=end, th=th, start=node)
                nodepos.setdefault(node, []).append(pos)
                if not s["edge"]:
                    nodepos.setdefault(other, []).append(end)
                shapes[i] = sh
                if not s["edge"]:
                    queue.append((other, end, node, th + math.pi))
                if len(placed) >= cap:
                    break

    def grow(self, seed, free):
        s0 = self.spokes[seed]
        placed = {seed: dict(p0=np.zeros(2), p1=np.array([s0["L"], 0.0]), th=0.0, start=s0["a"])}
        shapes = {seed: self.shape(placed[seed]["p0"], placed[seed]["p1"])}
        queue = [(s0["a"], placed[seed]["p0"], s0["b"], 0.0)]
        if not s0["edge"]:
            queue.append((s0["b"], placed[seed]["p1"], s0["a"], math.pi))
        self._grow(queue, None, free, placed, shapes, MAX_SPOKES)
        return placed, shapes

    def anchors(self, pt, patch, free):
        """Places on a pentagon patch where a free spoke can hang: the open tip of an arm, or a corner that has no arm of its own
        (a free spoke then leaves the corner itself; the hinge rule gives its direction). As (node, flat position, node of the reference direction, its angle)."""
        queue, stubs = [], set()
        for p in patch["order"]:
            for a in pt.arm_list(p, patch):
                if a["real_far"] is not None and not a["into"] and not a["stub"] and not a["nored"]:
                    A, B = np.asarray(a["a"], float), np.asarray(a["b"], float)
                    d = A - B
                    queue.append((a["real_far"], B, a["corner"], math.atan2(float(d[1]), float(d[0]))))
                elif a["stub"] and a["corner"] not in stubs:
                    v = a["corner"]
                    cand = [i for i in sorted(self.at.get(v, [])) if i in free]
                    if cand:
                        s0 = self.spokes[cand[0]]
                        other = s0["b"] if s0["a"] == v else s0["a"]
                        th = pt.az3(p, self.fr.V[other] - self.fr.V[v]) + patch["T"][p][0]
                        stubs.add(v)
                        queue.append((v, np.asarray(a["a"], float), other, th))
        return queue

    def ends_queue(self, placed):
        """Every end of the spokes already placed in a piece: a free spoke may hang on any of them."""
        q = []
        for i, pl in placed.items():
            s = self.spokes[i]; p0, p1, n0 = pl["p0"], pl["p1"], pl["start"]
            th = math.atan2(float(p1[1] - p0[1]), float(p1[0] - p0[0]))
            if s["edge"]:
                q.append((n0, p0, s["b"], th))
            else:
                n1 = s["b"] if s["a"] == n0 else s["a"]
                q.append((n0, p0, n1, th)); q.append((n1, p1, n0, th + math.pi))
        return q

    def extend(self, pt, patch, free, cap=10):
        """Hang free spokes on the open spoke tips of a pentagon patch (so they join that patch instead of being single pieces)."""
        placed, shapes = {}, {}
        self._grow(self.anchors(pt, patch, free), pt.body_shape(patch, extras=False), free, placed, shapes, cap)
        return dict(placed=placed, shapes=shapes, order=sorted(placed))

    def all(self, free=None):
        """Every piece with at least two spokes, biggest first found from the most connected spokes."""
        free = set(range(len(self.spokes))) if free is None else set(free)
        deg = lambda i: sum(len(self.at.get(n, [])) for n in (self.spokes[i]["a"], self.spokes[i]["b"]))
        order = sorted(free, key=lambda i: (-deg(i), i))
        out = []
        for seed in order:
            if seed not in free:
                continue
            placed, shapes = self.grow(seed, free)
            if len(placed) < 2:
                continue
            free -= set(placed)
            out.append(dict(placed=placed, shapes=shapes, order=sorted(placed)))
        return out

    def subtree(self, ex, i):
        """Spoke i of a piece together with everything hung beyond it."""
        placed = ex["placed"]
        out, stack = [i], [i]
        while stack:
            j = stack.pop(); s_ = self.spokes[j]
            if s_["edge"]:
                continue
            far = s_["b"] if s_["a"] == placed[j]["start"] else s_["a"]
            for k in ex["order"]:
                if k not in out and placed[k]["start"] == far:
                    out.append(k); stack.append(k)
        return out

    def pieces_of(self, spokes):
        """Lay a set of connected-or-not free spokes as pieces: biggest tree first, then what is left, lone spokes as pieces of one."""
        rest, out = set(spokes), []
        for l in self.all(set(rest)):
            rest -= set(l["order"]); out.append(l)
        for i in sorted(rest):
            placed, shapes = self.grow(i, {i})
            out.append(dict(placed=placed, shapes=shapes, order=sorted(placed)))
        return out

    def merge_smalls(self, pieces, MIN, tries=14):
        """Two neighbouring small pieces are re-laid together, trying several first spokes; kept when the shortfall (spokes missing
        from MIN, summed over all pieces) shrinks. This is how a chain of little pieces around a window becomes one."""
        def deficit(ps):
            return sum(max(0, MIN - len(p["order"])) for p in ps)
        def nodes(p):
            return {n for i in p["order"] for n in (self.spokes[i]["a"], self.spokes[i]["b"])}
        pieces = list(pieces)
        for _ in range(60):
            improved = False
            for X in sorted([p for p in pieces if len(p["order"]) < MIN], key=lambda p: len(p["order"])):
                nx = nodes(X)
                for Y in sorted([p for p in pieces if p is not X and nodes(p) & nx], key=lambda p: len(p["order"])):
                    union = set(X["order"]) | set(Y["order"])
                    before = deficit([X, Y])
                    deg = lambda i: sum(len(self.at.get(n, [])) for n in (self.spokes[i]["a"], self.spokes[i]["b"]))
                    best = None
                    for seed in sorted(union, key=lambda i: (-deg(i), i))[:tries]:
                        placed, shapes = self.grow(seed, set(union))
                        rest = union - set(placed)
                        cand = [dict(placed=placed, shapes=shapes, order=sorted(placed))] + (self.pieces_of(rest) if rest else [])
                        d = deficit(cand)
                        if d < before and (best is None or d < best[0]):
                            best = (d, cand)
                    if best:
                        pieces = [p for p in pieces if p is not X and p is not Y] + best[1]
                        improved = True
                        break
                if improved:
                    break
            if not improved:
                break
        return pieces

    def regroup(self, pt, res, lps, free, MIN=MIN_PIECE):
        """No tiny pieces (Remy, 2026-11-18). Loose patches with fewer than MIN spokes, and single spokes, are taken apart and
        (1) their spokes hang on whichever neighbouring piece has room (several neighbours may each take one: that is splitting a
        big patch at the shared node), (2) what is left grows into a piece again, taking the outermost spokes of neighbours
        (pieces on pentagon patches freely, loose patches only while they stay at least MIN) until it has MIN spokes."""
        pool = set(free)
        for l in [l for l in lps if len(l["order"]) < MIN]:
            lps.remove(l); pool |= set(l["order"])
        if not pool:
            return
        def ex_of(pa):
            if not pa.get("extra"):
                pa["extra"] = dict(placed={}, shapes={}, order=[], lp=self)
            return pa["extra"]
        def fill(pa, ex, avail):
            before = set(ex["placed"])
            queue = (self.anchors(pt, pa, avail) if pa is not None else []) + self.ends_queue(ex["placed"])
            self._grow(queue, pt.body_shape(pa, extras=False) if pa is not None else None, avail, ex["placed"], ex["shapes"], 10 ** 6)
            ex["order"] = sorted(ex["placed"])
            new = set(ex["placed"]) - before
            avail -= new
        # (1) merge into neighbours
        for _ in range(3):
            n0 = len(pool)
            for pa in res:
                if pool:
                    fill(pa, ex_of(pa), pool)
            for l in lps:
                if pool:
                    fill(None, l, pool)
            if len(pool) == n0:
                break
        for pa in res:
            if pa.get("extra") and not pa["extra"]["order"]:
                pa.pop("extra")
        # (2) what is left: grow pieces, borrowing outer spokes until each has MIN
        def donors():
            out = []
            for pa in res:
                if pa.get("extra"):
                    out.append((pa["extra"], 0))
            for l in lps:
                out.append((l, MIN))
            return out
        def leaves(ex):
            starts = {ex["placed"][i]["start"] for i in ex["order"]}
            out = []
            for i in ex["order"]:
                s_ = self.spokes[i]
                far = s_["b"] if s_["a"] == ex["placed"][i]["start"] else s_["a"]
                if s_["edge"] or far not in starts:
                    out.append(i)
            return out
        rest = set(pool)
        news = self.all(set(pool))
        for l in news:
            rest -= set(l["order"])
        for i in sorted(rest):                                            # a lone spoke starts a piece of its own, then borrows
            placed, shapes = self.grow(i, {i})
            news.append(dict(placed=placed, shapes=shapes, order=sorted(placed)))
        import os
        if os.environ.get('FRAME_DEBUG'): print('news before', sorted(len(x['order']) for x in news))
        news = self.merge_smalls(news, MIN)
        if os.environ.get('FRAME_DEBUG'): print('news after', sorted(len(x['order']) for x in news))
        rest = set()
        for l in sorted(news, key=lambda l: -len(l["order"])):
            new = l
            while len(new["order"]) < MIN:
                took = False
                nn = {n for i in new["order"] for n in (self.spokes[i]["a"], self.spokes[i]["b"])}
                cands = []
                for ex, keep in donors():
                    if ex is new:
                        continue
                    first = next(iter(ex["placed"]), None) if ex in lps or ex.get("lp") is None else None
                    for i in ex["order"]:
                        s_ = self.spokes[i]
                        if i == first or not ({s_["a"], s_["b"]} & nn):
                            continue
                        sub = self.subtree(ex, i)
                        if len(ex["order"]) - len(sub) < keep or (first is not None and first in sub):
                            continue
                        cands.append((len(sub), i, ex, sub))
                for _, i, ex, sub in sorted(cands, key=lambda c: (c[0], c[1])):
                    before = set(new["placed"])
                    self._grow(self.ends_queue(new["placed"]), None, set(sub), new["placed"], new["shapes"], len(before) + len(sub))
                    if set(sub) <= set(new["placed"]):
                        for j in sub:
                            ex["placed"].pop(j, None); ex["shapes"].pop(j, None)
                        ex["order"] = sorted(ex["placed"])
                        new["order"] = sorted(new["placed"]); took = True
                        break
                    for j in set(new["placed"]) - before:                  # did not all fit: undo
                        new["placed"].pop(j); new["shapes"].pop(j)
                if not took:
                    break
            lps.append(new)
        lps[:] = self.merge_smalls([l for l in lps if l["order"]], MIN)
        free.clear(); free |= rest
        lps[:] = [l for l in lps if l["order"]]

    def connections(self, pt, res, lps, free):
        """Remy's count: every spoke end that is left open (has to be riveted to something) is one connection; an end that lands on a
        corner of the same piece, or meets another end of the same piece, is not. Spine tips count one each."""
        total = 0
        def count(ends):
            nonlocal total
            c = {}
            for n in ends:
                c[n] = c.get(n, 0) + 1
            total += sum(1 for n, k in c.items() if k == 1 and n is not None) + sum(1 for n in ends if n is None)
        for r in res:
            ends = []
            for p in r["order"]:
                for a in pt.arm_list(p, r):
                    if a["real_far"] is not None and not a["into"] and not a["stub"]:
                        ends.append(a["real_far"])
                    elif a["stub"]:
                        ends += [a["corner"], a["corner"]]            # a plate corner is solid: whatever hangs on it is joined
                    elif a["nored"]:
                        ends.append(-1 - len(ends))
            ex = r.get("extra")
            for i in (ex["order"] if ex else []):
                s_ = self.spokes[i]; st = ex["placed"][i]["start"]
                ends.append(st); ends.append(None if s_["edge"] else (s_["b"] if s_["a"] == st else s_["a"]))
            count(ends)
        for lp in lps:
            ends = []
            for i in lp["order"]:
                s_ = self.spokes[i]; st = lp["placed"][i]["start"]
                ends.append(st); ends.append(None if s_["edge"] else (s_["b"] if s_["a"] == st else s_["a"]))
            count(ends)
        for i in free:
            total += 2
        return total

    # ---- what the page needs --------------------------------------------------------------------
    def body(self, lp):
        w, D, f, R = self.w, self.D, self.f, self.R
        base = [lp["shapes"][i] for i in lp["order"]]
        tips = {}
        for i in lp["order"]:
            pl, s = lp["placed"][i], self.spokes[i]
            for p, q in ((pl["p0"], pl["p1"]), (pl["p1"], pl["p0"])):
                d = q - p; Ln = float(np.linalg.norm(d)); u = d / (Ln or 1.0)
                tips.setdefault((round(float(p[0]) / 0.05), round(float(p[1]) / 0.05)), (p, []))[1].append((u, Ln))
        fills = []
        for B, items in tips.values():
            loc = [Point(float(B[0]), float(B[1])).buffer(R, 24)]
            for u, Ln in items:
                ell = min(Ln, 2 * f + 2 * R + w)
                loc.append(geom.spoke_shape(tuple(B), tuple(B + u * ell), w, D, 0.0, ends=(True, False)))
            loc = unary_union(loc)
            neck = geom.blend(loc, f).difference(loc)
            if len(items) >= 2:
                fl, wedges = geom.junction_fillers([(tuple(B), [tuple(u) for u, _ in items])], w, D, f)
                if wedges:
                    neck = neck.difference(unary_union(wedges))
                fills += fl
            fills.append(neck)
        return unary_union(base + fills)

    def items(self, lp):
        """Rivet holes, labels and bend lines of the spokes of a piece (or of the extra spokes hung on a pentagon patch)."""
        ends, labels, folds, nodes = [], [], [], set()
        for i in lp["order"]:
            pl, s = lp["placed"][i], self.spokes[i]
            p0, p1 = pl["p0"], pl["p1"]
            n0 = pl["start"]
            n1 = s["b"] if s["edge"] else (s["b"] if s["a"] == n0 else s["a"])            # an edge spoke ends on the spine edge node (labelled, so you can see where it rivets)
            d = p1 - p0; u = d / (np.linalg.norm(d) or 1.0)
            for p, n, out in ((p0, n0, -u), (p1, n1, u)):
                ends.append(dict(id=0, node=(int(n) if n is not None else None), spine=bool(s["edge"] and p is p1), half=True,
                                 dir=[round(float(out[0]), 3), round(float(out[1]), 3)], xy=[round(float(p[0]), 3), round(float(p[1]), 3)]))
                if n is not None and not (s["edge"] and n == n1 and p is p1):
                    nodes.add(int(n))
            mid = (p0 + p1) / 2
            ang = -math.degrees(math.atan2(float(d[1]), float(d[0])))
            if ang > 90: ang -= 180
            if ang < -90: ang += 180
            labels.append(dict(xy=[round(float(mid[0]), 3), round(float(mid[1]), 3)], ang=round(ang, 1), text="S%d" % self.sid.get(s["key"], 0)))
            for seg in geom.fold_segments(tuple(p0), tuple(p1), self.w, self.D):
                folds.append([[round(x, 3), round(y, 3)] for x, y in seg])
        return ends, labels, folds, nodes

    def payload(self, lp, hole, rivet_hole):
        body = self.body(lp)
        ends, labels, folds, nodes = self.items(lp)
        rect = body.minimum_rotated_rectangle
        xs, ys = rect.exterior.coords.xy
        a = math.hypot(xs[1] - xs[0], ys[1] - ys[0]); b = math.hypot(xs[2] - xs[1], ys[2] - ys[1])
        a, b = sorted((a, b))
        return dict(parts=[], body=geom.polys_of(body), ends=ends, nodes=[], labels=labels, folds=folds, loose=True,
                    size=dict(w=round(b, 2), h=round(a, 2), fits=bool(a <= SHEET[0] and b <= SHEET[1])), plates=[],
                    vertices=sorted(nodes), spokes=[[self.spokes[i]["a"], self.spokes[i]["b"]] for i in lp["order"]],
                    hole=hole, w=self.w, D=self.D, f=self.f, n_spokes=len(lp["order"]))
