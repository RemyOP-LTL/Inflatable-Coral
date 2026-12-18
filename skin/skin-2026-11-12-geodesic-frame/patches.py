#!/usr/bin/env python3
"""
Patches: parts (a pentagon plate and its arms) joined into one flat piece, as big as will fit a 4 x 8 ft sheet.

Two parts are INTERCONNECTED when they share a node: an arm of one ends on a corner of the other, or the arms of both
end on the same node. A patch is a tree of parts grown from a first pentagon. Each new part is placed by the same hinge
rule as an arm: the spoke that joins it keeps the angle it has in 3D (seen from above the plate it hinges on), so
nothing is stretched; the curved skin is made by folding along the fold lines. A part is added only if it does not
overlap what is already placed and the patch still fits a 48 x 96 in sheet. Needs numpy and shapely.
"""
import math

import numpy as np
from shapely import affinity
from shapely.geometry import Point
from shapely.ops import unary_union

import geom
from frame import newell

SHEET = (48.0, 96.0)
OVERLAP_OK = 0.15            # square inches of overlap tolerated


def _rot(t):
    c, s = math.cos(t), math.sin(t)
    return np.array([[c, -s], [s, c]])


def Polygon_circle(c, r):
    return Point(float(c[0]), float(c[1])).buffer(r, 24)


def incircle_fold(centre, apothem, corner, u, w):
    """Fold line of a spoke leaving a pentagon corner (Remy): perpendicular to the spoke's axis and tangent to the circle inscribed in
    the pentagon (the circle that touches its sides). `u` is the unit direction of the spoke away from the corner; the line crosses
    the axis at distance  apothem - (corner - centre).u  from the corner. Returns the two end points, w apart."""
    s = apothem - float((np.asarray(corner) - np.asarray(centre)) @ np.asarray(u))
    m = np.asarray(corner) + np.asarray(u) * s
    n = np.array([-u[1], u[0]])
    a, b = m + n * w / 2.0, m - n * w / 2.0
    return [[round(float(a[0]), 3), round(float(a[1]), 3)], [round(float(b[0]), 3), round(float(b[1]), 3)]]


class Patcher:
    def __init__(self, fr, w, D, f, maxp=5):
        self.fr, self.w, self.D, self.f = fr, w, D, f
        self.maxp = maxp                                  # most pentagons in one patch
        self.fp = min(f, fr.hole_diameter / 3.0)         # radius where a spoke meets a pentagon: never more than 1/3 of the polyp hole
        self._local = {}
        self.usable = set()
        self.plates_at = {}
        for q in fr.part.get("plates", []):
            for v in fr.polys[q]:
                self.plates_at.setdefault(v, []).append(q)
        allsp = sorted(tuple(sorted(e)) for e in (set(fr.tree) | {frozenset(e) for e in fr.loose} | set(fr.spine_spokes) | set(fr.edge_spokes)))
        self.sid = {frozenset(e): i + 1 for i, e in enumerate(allsp)}                  # spoke numbers for the labels (S1, S2, ...)

    def typical_length(self):
        if not hasattr(self, "_typ"):
            ls = [float(np.linalg.norm(self.fr.V[c] - self.fr.V[f_])) for lst in self.fr.arms.values() for c, f_ in lst]
            self._typ = float(np.median(ls)) if ls else 3.0
        return self._typ

    def arm_list(self, p, patch):
        if "_arms" not in patch:
            patch["_arms"] = {}
            for q in patch["order"]:
                self._raw_arms(q, patch)
            self._merge_tips(patch)
        return patch["_arms"][p]

    def _merge_tips(self, patch):
        """Two or more arms of different pentagons that end on the same node meet there in 3D, but laid flat their tips land a little apart
        (a flat patch does not close), which drew the node as a stretched circle. Each such arm is turned a few degrees about its own
        corner (its length is kept) until its tip lands on the common point."""
        groups = {}
        for lst in patch["_arms"].values():
            for a in lst:
                if a["real_far"] is not None and not a["into"] and not a["stub"] and not a["nored"]:
                    groups.setdefault(a["real_far"], []).append(a)
        for far, items in groups.items():
            if len(items) < 2:
                continue
            tips = np.array([it["b"] for it in items], float)
            if np.max(np.linalg.norm(tips - tips.mean(0), axis=1)) > 2.0:
                continue
            tgt = tips.mean(0)
            for _ in range(60):
                new = []
                for it in items:
                    d = tgt - it["a"]; Ln = float(np.linalg.norm(it["b"] - it["a"]))
                    new.append(it["a"] + d / (np.linalg.norm(d) or 1.0) * Ln)
                tgt = np.mean(new, axis=0)
            for it, nb in zip(items, new):
                it["b"] = nb

    def _raw_arms(self, p, patch):
        """The arms of plate p as drawn in this patch (no spoke is ever cut in half). Each: corner, far, a/b flat ends, A3/B3 3D ends, normals,
        into (the arm runs on into another pentagon of this patch). A pentagon corner that has no arm of its own in this patch gets either
        a `stub` (the corner's spoke belongs to a neighbouring pentagon's patch or to the spine: this corner gets a round tip with a rivet
        hole, lying on that spoke's tip) or, when its spoke ran off the edge of the surface, a plain `extra` spoke straight out."""
        cache = patch["_arms"]
        fr, T, order = self.fr, patch["T"], patch["order"]
        L = self.local(p)
        plate_nodes = {v for q in order for v in self.local(q)["plate"]}
        out = []
        for a in L["arms"]:
            c, far = a["corner"], a["far"]
            A, B = self.pos(p, T, c), self.pos(p, T, far)
            into = far in plate_nodes and any(far in self.local(q)["plate"] and np.linalg.norm(self.pos(q, T, far) - B) < 0.05 for q in order)
            out.append(dict(corner=c, far=far, real_far=far, a=A, b=B, A3=fr.V[c], B3=fr.V[far], nA=fr.vnorm[c], nB=fr.vnorm[far], into=into, half=False,
                            stub=False, nored=False, tilt=a["tilt"], length=a["length"], spoke=frozenset((c, far))))
        have = {a["corner"] for a in L["arms"]}
        _, n, e1, e2 = L["frame"]
        for v in L["plate"]:
            if v in have:
                continue
            if any(q != p and q in order and any(f_ == v for c, f_ in lst) for q, lst in fr.arms.items()):
                continue                                                          # a neighbour in this patch runs its spoke on into this corner
            owned = any(q != p and any(f_ == v for c, f_ in lst) for q, lst in fr.arms.items()) or any(v in e for e in (set(fr.spine_spokes) | set(fr.edge_spokes)))
            A = self.pos(p, T, v)
            if owned:
                out.append(dict(corner=v, far=None, real_far=None, a=A, b=A, A3=fr.V[v], B3=fr.V[v], nA=fr.vnorm[v], nB=fr.vnorm[v], into=False, half=False,
                                stub=True, nored=True, tilt=0.0, length=0.0, spoke=None))
            elif not [x for x in fr.adj[v] if x not in fr.polys[p]]:
                rad = L["q"][v] - np.mean([L["q"][x] for x in L["plate"]], axis=0)
                d3 = (rad[0] * e1 + rad[1] * e2) / (np.linalg.norm(rad) or 1.0)
                ln = self.typical_length()
                az = self.az3(p, d3)
                th = az + T[p][0]
                B = A + ln * np.array([math.cos(th), math.sin(th)])
                out.append(dict(corner=v, far=None, real_far=None, a=A, b=B, A3=fr.V[v], B3=fr.V[v] + d3 * ln, nA=fr.vnorm[v], nB=fr.vnorm[v], into=False, half=False,
                                stub=False, nored=True, tilt=math.degrees(math.atan2(float(np.dot(d3, n)), 1.0)), length=ln, spoke=None))
        cache[p] = out
        return out

    # ---- one part in its own plate plane -------------------------------------------------------
    def local(self, p):
        if p in self._local:
            return self._local[p]
        fr = self.fr
        V = fr.V
        plate = fr.polys[p]
        P3 = V[plate]; o = P3.mean(0); n = newell(P3)
        e1 = P3[0] - o; e1 = e1 - n * np.dot(e1, n); e1 /= np.linalg.norm(e1)
        e2 = np.cross(n, e1)
        q = {v: np.array([np.dot(V[v] - o, e1), np.dot(V[v] - o, e2)]) for v in plate}
        arms = []
        for v, w_ in fr.arms.get(p, []):
            d3 = V[w_] - V[v]
            h = float(np.dot(d3, n))
            qq = np.array([np.dot(d3, e1), np.dot(d3, e2)])
            if np.linalg.norm(qq) < 1e-6:
                qq = q[v]
            az = math.atan2(qq[1], qq[0])
            Ln = float(np.linalg.norm(d3))
            q[w_] = q[v] + Ln * np.array([math.cos(az), math.sin(az)])
            arms.append(dict(corner=v, far=w_, tilt=math.degrees(math.atan2(h, float(np.linalg.norm(qq)))), length=Ln))
        parts = [geom.plate_shape([tuple(q[v]) for v in plate])]
        for a in arms:
            parts.append(self.arm_shape(tuple(q[a["corner"]]), tuple(q[a["far"]]), False))
        L = dict(frame=(o, n, e1, e2), q=q, arms=arms, plate=list(plate), shape=unary_union(parts),
                 tip_of={a["far"]: a["corner"] for a in arms})
        self._local[p] = L
        return L

    def arm_shape(self, A, B, into_plate_at_far):
        """An arm from its plate corner A to its far node B. At A it carries straight on into the pentagon (no tip); at B it ends in
        a tip, or, if B is a corner of another pentagon in the patch, carries straight on into that one."""
        ux, uy = B[0] - A[0], B[1] - A[1]
        L = math.hypot(ux, uy) or 1e-9
        ux, uy = ux / L, uy / L
        k = 1.2 * self.w
        a2 = (A[0] - ux * k, A[1] - uy * k)
        b2 = (B[0] + ux * k, B[1] + uy * k) if into_plate_at_far else B
        return geom.spoke_shape(a2, b2, self.w, self.D, 0.0, ends=(False, not into_plate_at_far))

    def az3(self, p, d3):
        _, _, e1, e2 = self.local(p)["frame"]
        return math.atan2(float(np.dot(d3, e2)), float(np.dot(d3, e1)))

    # ---- placement -----------------------------------------------------------------------------
    def pos(self, p, T, node):
        rot, t = T[p]
        return _rot(rot) @ self.local(p)["q"][node] + t

    def connect(self, A, B, T):
        """Rigid placement (rot, t) of part B so that it joins the already placed part A, or None."""
        fr = self.fr
        LA, LB = self.local(A), self.local(B)
        for n in sorted(set(LA["q"]) & set(LB["q"])):
            cA, cB = LA["tip_of"].get(n), LB["tip_of"].get(n)
            if n in LB["plate"] and cA is not None:                      # A's arm ends on B's corner
                psi = math.atan2(*(self.pos(A, T, cA) - self.pos(A, T, n))[::-1])
                phi = self.az3(B, fr.V[cA] - fr.V[n])
            elif n in LA["plate"] and cB is not None:                    # B's arm ends on A's corner
                psi = self.az3(A, fr.V[cB] - fr.V[n]) + T[A][0]
                d = LB["q"][cB] - LB["q"][n]; phi = math.atan2(d[1], d[0])
            elif cA is not None and cB is not None:                      # both arms end on this node
                psiA = math.atan2(*(self.pos(A, T, cA) - self.pos(A, T, n))[::-1])
                nb = fr.ccw(n)
                s = 1.0 if (nb.index(cB) - nb.index(cA)) % len(nb) == 1 else -1.0
                psi = psiA + s * fr.angle3d(n, cA, cB)
                d = LB["q"][cB] - LB["q"][n]; phi = math.atan2(d[1], d[0])
            else:
                continue
            rot = psi - phi
            return rot, self.pos(A, T, n) - _rot(rot) @ LB["q"][n]
        return None

    def shape(self, p, T):
        rot, t = T[p]
        return affinity.translate(affinity.rotate(self.local(p)["shape"], rot, origin=(0, 0), use_radians=True), t[0], t[1])

    @staticmethod
    def fits(geometry):
        rect = geometry.minimum_rotated_rectangle
        xs, ys = rect.exterior.coords.xy
        a = math.hypot(xs[1] - xs[0], ys[1] - ys[0]); b = math.hypot(xs[2] - xs[1], ys[2] - ys[1])
        a, b = sorted((a, b))
        return a <= SHEET[0] and b <= SHEET[1], a, b

    # ---- growing patches -----------------------------------------------------------------------
    def grow(self, root, free):
        """One patch grown from `root` out of the plates in `free`. Returns (T, order, geometry dict)."""
        fr = self.fr
        T = {root: (0.0, np.zeros(2))}
        shapes = {root: self.shape(root, T)}
        order = [root]
        c0 = np.array(fr.info[root]["centre"])
        while len(order) < self.maxp:
            cands = []
            for B in free:
                if B in T:
                    continue
                for A in order:
                    if set(self.local(A)["q"]) & set(self.local(B)["q"]):
                        cands.append(B); break
            def rank(b):                                  # first the pentagons joined to this patch by a spoke between their corners (both then keep all their spokes), then arm-to-arm joints, then nearest
                direct = any(self.local(A)["tip_of"].get(n) is not None and n in self.local(b)["plate"] or self.local(b)["tip_of"].get(n) is not None and n in self.local(A)["plate"]
                             for A in order for n in set(self.local(A)["q"]) & set(self.local(b)["q"]))
                return (0 if direct else 1, float(np.linalg.norm(np.array(fr.info[b]["centre"]) - c0)))
            cands.sort(key=rank)
            added = False
            for B in cands:
                for A in order:
                    st = self.connect(A, B, T)
                    if st is None:
                        continue
                    T2 = dict(T); T2[B] = st
                    sh = self.shape(B, T2)
                    shared = [Point(*self.pos(B, T2, n)).buffer(self.D) for n in set(self.local(A)["q"]) & set(self.local(B)["q"])]
                    others = unary_union([shapes[x] for x in order])
                    over = sh.intersection(others)
                    if shared:
                        over = over.difference(unary_union(shared))
                    if over.area > OVERLAP_OK:
                        continue
                    ok, _, _ = self.fits(unary_union([others, sh]))
                    if not ok:
                        continue
                    T, shapes[B] = T2, sh
                    order.append(B)
                    added = True
                    break
                if added:
                    break
            if not added:
                break
        return T, order, shapes

    def partition(self, usable):
        free = sorted(usable)
        self.usable = set(free)
        out, left = [], list(free)
        while left:
            T, order, shapes = self.grow(left[0], left)
            out.append(dict(T=T, order=order, shapes=shapes))
            left = [p for p in left if p not in T]
        return out

    # ---- what the page needs -------------------------------------------------------------------
    def payload(self, patch):
        fr, T, order = self.fr, patch["T"], patch["order"]
        parts, pos_of, bodies = [], {}, []
        cen = {q_: np.mean([self.pos(q_, T, v) for v in self.local(q_)["plate"]], axis=0) for q_ in order}
        def apo(q_):
            return float(np.mean([np.linalg.norm(self.pos(q_, T, v) - cen[q_]) for v in self.local(q_)["plate"]]) * math.cos(math.pi / 5))
        ends, spokes_lab = [], []
        for p in order:
            L = self.local(p)
            for v in L["q"]:
                pos_of.setdefault(v, self.pos(p, T, v))
            bodies.append(self.shape_plate_only(p, T))
            arms = []
            for a in self.arm_list(p, patch):
                A, B = a["a"], a["b"]
                if a["stub"]:
                    rad = A - cen[p]; rad = rad / (np.linalg.norm(rad) or 1.0)
                    ends.append(dict(id=0, node=int(a["corner"]), spine=False, half=True, dir=[round(float(rad[0]), 3), round(float(rad[1]), 3)], xy=[round(float(A[0]), 3), round(float(A[1]), 3)]))
                    continue
                bodies.append(self.arm_shape(tuple(A), tuple(B), a["into"]))
                if a["real_far"] is not None and not a["into"]:
                    pos_of[a["real_far"]] = np.asarray(B, float)
                if not a["into"]:
                    uu = np.asarray(B, float) - np.asarray(A, float); uu = uu / (np.linalg.norm(uu) or 1.0)
                    ends.append(dict(id=0, node=(int(a["real_far"]) if a["real_far"] is not None else None), spine=False, half=True, dir=[round(float(uu[0]), 3), round(float(uu[1]), 3)], xy=[round(float(B[0]), 3), round(float(B[1]), 3)]))       # every open spoke end carries a rivet hole
                u = (np.array(B) - np.array(A)); u = u / (np.linalg.norm(u) or 1.0)
                root = incircle_fold(cen[p], apo(p), A, u, self.w)
                if a["into"]:
                    q_ = next(x for x in order if a["far"] in self.local(x)["plate"])
                    farf = incircle_fold(cen[q_], apo(q_), B, -u, self.w)
                else:
                    farf = [[round(x, 3), round(y, 3)] for x, y in geom.fold_segments(A, B, self.w, self.D)[1]]
                sid = self.sid.get(a["spoke"], 0)
                arms.append(dict(corner=a["corner"], far=a["far"], tilt=round(a["tilt"], 2), L=round(a["length"], 3), into=a["into"], half=a["half"], sid=sid,
                                 folds=[root, farf], a=[round(float(A[0]), 3), round(float(A[1]), 3)], b=[round(float(B[0]), 3), round(float(B[1]), 3)]))
            parts.append(dict(pent=p, plate=[[round(float(self.pos(p, T, v)[0]), 3), round(float(self.pos(p, T, v)[1]), 3)] for v in L["plate"]], plate_nodes=L["plate"], arms=arms))
        nodes = set(pos_of)
        for (a_, b_) in fr.loose:
            for v in (a_, b_):
                if v in nodes and not any(v in fr.polys[p] for p in order):
                    ends.append(dict(id=self.sid.get(frozenset((a_, b_)), 0), node=v, spine=False, xy=[round(float(pos_of[v][0]), 3), round(float(pos_of[v][1]), 3)]))
        for key in set(fr.spine_spokes) | set(fr.edge_spokes):
            for v in key:
                if v in nodes and v not in fr.band:
                    ends.append(dict(id=self.sid.get(key, 0), node=v, spine=True, xy=[round(float(pos_of[v][0]), 3), round(float(pos_of[v][1]), 3)]))
        labels, folds_x = [], []
        ex = patch.get("extra")
        if ex:
            e2, labels, folds_x, n2 = ex["lp"].items(ex)
            ends += e2
        body = self.body_shape(patch, bodies)
        ok, a, b = self.fits(body)
        nlab = [dict(id=int(v), xy=[round(float(pos_of[v][0]), 3), round(float(pos_of[v][1]), 3)]) for v in sorted(nodes)]
        return dict(parts=parts, body=geom.polys_of(body), ends=ends, nodes=nlab, size=dict(w=round(b, 2), h=round(a, 2), fits=ok), plates=order,
                    vertices=sorted(nodes), spokes=[[x["corner"], x["far"]] for pt in parts for x in pt["arms"]],
                    hole=fr.hole_diameter, w=self.w, D=self.D, f=self.f, labels=labels, folds=folds_x, n_extra=len(ex["order"]) if ex else 0)

    def body_shape(self, patch, bodies=None, extras=True):
        """The patch outline (shapely) with inside corners rounded, but only where a spoke meets a pentagon or where tips are
        (a rounding pass over the whole outline would also fill every window narrower than the rounding circle).
        Pentagon joins: radius min(f, 1/3 hole). Open-tip necks and spoke-to-spoke corners: radius f, built from just the spokes
        at that node."""
        ex = patch.get("extra") if extras else None
        ck = "body_x" if ex else "body"
        if ck in patch:
            return patch[ck]
        T, order = patch["T"], patch["order"]
        w, D, f, fp = self.w, self.D, self.f, self.fp
        R = geom.tip_radius(w, D)
        plate_of = {v: p_ for p_ in order for v in self.local(p_)["plate"]}
        plates = {p_: geom.plate_shape([tuple(self.pos(p_, T, v)) for v in self.local(p_)["plate"]]) for p_ in order}
        base, fills = [], []
        corner_dirs = []                                   # (plate, corner xy, unit direction of the spoke leaving it)
        tips = {}
        for p in order:
            base.append(plates[p])
            for a in self.arm_list(p, patch):
                A, B = a["a"], a["b"]
                if a["stub"]:
                    loc = unary_union([plates[p], Polygon_circle(A, R)])
                    base.append(Polygon_circle(A, R))
                    fills.append(geom.blend(loc, fp).difference(loc))
                    continue
                d = B - A; Ln = float(np.linalg.norm(d)); u = d / (Ln or 1.0)
                into = a["into"]
                base.append(self.arm_shape(tuple(A), tuple(B), into))
                corner_dirs.append((p, tuple(A), tuple(u)))
                if into:
                    corner_dirs.append((plate_of[a["far"]], tuple(B), tuple(-u)))
                else:
                    tips.setdefault((round(float(B[0]) / 0.05), round(float(B[1]) / 0.05)), (B, []))[1].append((-u, Ln))
        if ex:                                              # loose spokes hung on this patch's open tips
            lpq = ex["lp"]
            for i in ex["order"]:
                q_ = ex["placed"][i]
                base.append(lpq.shape(q_["p0"], q_["p1"]))
                for p0_, p1_ in ((q_["p0"], q_["p1"]), (q_["p1"], q_["p0"])):
                    d_ = p1_ - p0_; Ln_ = float(np.linalg.norm(d_))
                    tips.setdefault((round(float(p0_[0]) / 0.05), round(float(p0_[1]) / 0.05)), (p0_, []))[1].append((d_ / (Ln_ or 1.0), Ln_))
        for pl, c, u in corner_dirs:                        # a spoke carrying straight on into a pentagon: round both inside corners
            loc = unary_union([plates[pl], geom.stub(c, u, w, 1.2 * w, 2.0 * w + 3.0 * fp)])
            fills.append(geom.blend(loc, fp).difference(loc))
        joints = []
        for B, items in tips.values():                      # a free tip: round the necks; two or more spokes on one node: round the corners between them
            loc = [Polygon_circle(B, R)]
            for u, Ln in items:
                ell = min(Ln, 2 * f + 2 * R + w)
                loc.append(geom.spoke_shape(tuple(B), tuple(B + u * ell), w, D, 0.0, ends=(True, False)))
            loc = unary_union(loc)
            neck = geom.blend(loc, f).difference(loc)
            if len(items) >= 2:                              # two or more spokes on one node: each corner between them is one radius tangent to both edges and the tip circle
                fl, wedges = geom.junction_fillers([(tuple(B), [tuple(u) for u, _ in items])], w, D, f)
                if wedges:
                    neck = neck.difference(unary_union(wedges))
                fills += fl
            fills.append(neck)
        patch[ck] = unary_union(base + fills)
        return patch[ck]

    def shape_plate_only(self, p, T):
        rot, t = T[p]
        poly = geom.plate_shape([tuple(self.pos(p, T, v)) for v in self.local(p)["plate"]])
        return poly
