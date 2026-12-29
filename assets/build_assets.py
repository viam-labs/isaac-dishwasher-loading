"""Builds the scene into dist/scene: stage.usdc (kitchen, dishwasher with its rack, lights), the dishes, textures.
usage: build_assets.py [--out DIR]"""
import argparse
import shutil
import sys
from pathlib import Path

import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom, UsdLux, UsdPhysics

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(Path(__file__).resolve().parent), str(ROOT)]
import layout as L  # noqa: E402
import textures  # noqa: E402
import usd as D  # noqa: E402
from usd import Shape  # noqa: E402

P = lambda *v: np.array(v, float)
FRONT, BODY, KICK, TOP = .015, .035, .10, .86                          # cabinets: face of the doors, of the bodies; top of the plinth; underside of the worktop
WALL_Y, WALL_X, LEFT_X, BACK_Y, ROOM_Z = L.COUNTER_Y, 2.64, -2.60, -3.80, 2.60


# --- dishes -------------------------------------------------------------------------------------------------------
def dish(kind, look="a", turns=96):
    """The drawn dish. It fills its collision shape, but for a hollow foot and softened edges."""
    s, mm = Shape(), lambda *q: [(max(r, .02) / 1e3, z / 1e3) for r, z in q]
    if kind == "bowl":
        s.lathe("food_bowl_a", mm((70.8, 63.6), (54.7, 26.4), (50, 22.6), (36, 12.2), (30, 12), (0, 12)), turns, L.KINDS[kind]["R"]); s.lathe("cream", mm((36, 6), (47, 15), (58, 24), (75, 63.2), (74.6, 63.9), (73, 64), (71.4, 64), (70.8, 63.6)), turns); s.lathe("foot", mm((31, .2), (31.5, 0), (34, 0), (34.3, .4)), turns); s.lathe("cream", mm((34.3, .4), (36, 6)), turns); s.lathe("cream", mm((0, 4), (30.5, 4), (31, .2)), turns); return s
    d = L.KINDS[kind]; (r0, z0), (r1, z1), (r2, z2), (r3, z3), (r4, z4) = d["rings"][0]; f = d["disc"][0][0]; back = {"dinner": "glaze_back", "side": "sage"}[kind]
    s.lathe(f"food_{kind}_{look}", mm((r3 - 1.4, z3 - .1), (r3 - 6, z3 - 1.95), (r4 + 4, z4 + 1.4), (r4 - 2, z4), (r4 - 8, z4), (0, z4)), turns, d["R"])
    s.lathe(back, mm((f + .3, .5), (r0, z0), (r1, z1), (r2 - .6, z2 - .1), (r2, z2 + .9), (r3, z3 - 1), (r3 - .5, z3 - .1), (r3 - 1.4, z3 - .1)), turns); s.lathe("foot", mm((f - 4, .4), (f - 3.6, 0), (f - .3, 0), (f + .3, .5)), turns); s.lathe(back, mm((0, z0 - .6), (f - 6, z0 - .6), (f - 4, .4)), turns); return s


def part(path, kind, look="a"):
    st = D.new(path, "/dish"); root = st.GetDefaultPrim(); mat = D.grip(st, "/dish/glaze_grip", L.GLAZE); m, c, I = L.mass_props(kind); Usd.ModelAPI(root).SetKind("component")   # measured in its own frame: else a dish lying at an angle gets too large a bounding box
    UsdPhysics.RigidBodyAPI.Apply(root); a = UsdPhysics.MassAPI.Apply(root); a.CreateMassAttr(float(m)); a.CreateCenterOfMassAttr(Gf.Vec3f(0, 0, float(c))); a.CreateDiagonalInertiaAttr(Gf.Vec3f(*map(float, I))); a.CreatePrincipalAxesAttr(Gf.Quatf(1))
    for k, v in (("maxDepenetrationVelocity", .5), ("angularDamping", L.ANGULAR_DAMPING), ("maxLinearVelocity", 6.), ("sleepThreshold", 0.), ("stabilizationThreshold", 0.)):      # sleep 0: a dish never sleeps, or it can hang in the air when it is let go
        D.physx(root, "PhysxRigidBodyAPI", f"physxRigidBody:{k}", D.T.Float, v)
    for i, p in enumerate(L.hulls(kind)):
        D.hull(st, f"/dish/piece_{i:02d}", p, mat)
    D.draw(st, "/dish", dish(kind, look)); st.GetRootLayer().Save()


# --- dishwasher ---------------------------------------------------------------------------------------------------
def rack():
    """The lower rack, in its own frame. Everything a dish can touch is drawn at its true size."""
    s, solids, bars = Shape(), [], L.wires(); X, Y, z0, z1 = L.ROOM_X, L.ROOM_Y, -.019, L.SIDE_TOP - .002; B = -L.BASKET; r = L.R_WIRE
    for a, b in bars:
        s.rod("wire", a, b, r, 8)
        if b[2] > .05:                                                 # rounded tips of the tines, with coloured caps drawn at the same size
            s.rod("grey_plastic", b - .006 * D.unit(b - a), b + .0015 * D.unit(b - a), r, 8)
    for z in (z0, .028, z1):                                           # sides: wire all round
        for a, b in ((P(B, 0, z), P(X, 0, z)), (P(B, Y, z), P(X, Y, z)), (P(B, 0, z), P(B, Y, z)), (P(X, 0, z), P(X, Y, z))):
            s.rod("wire", a, b, .0026 if z == z1 else r, 8)
    for x in np.linspace(B, X, 18):
        [s.rod("wire", P(x, y, z0), P(x, y, z1), r, 6) for y in (0, Y)]
    for y in np.linspace(0, Y, 17)[1:-1]:
        [s.rod("wire", P(x, y, z0), P(x, y, z1), r, 6) for x in (B, X)]
    for y in (.045, .245, .328, .472):
        s.rod("wire", P(B, y, z0), P(0, y, z0), r, 6)
    t = .002; solids += [((X - t, -t, z0 - t), (X + t, Y + t, L.SIDE_TOP)), ((B - t, -t, z0 - t), (X + t, t, L.SIDE_TOP)), ((B - t, Y - t, z0 - t), (X + t, Y + t, L.SIDE_TOP))]
    b0, b1, y0, y1, top = B + .006, -.004, .010, Y - .010, L.SIDE_TOP; solids += [((B - t, 0, z0 - t), (-.002, Y, L.SIDE_TOP))]          # cutlery basket
    for x in (b0, b1 - .003):
        s.box("basket", (x, y0, -.012), (x + .003, y1, .030)); [s.box("basket", (x, y, .030), (x + .003, y + .006, top)) for y in np.arange(y0, y1 - .005, .0161)]; s.box("basket", (x, y0, top - .008), (x + .003, y1, top))
    for y in np.linspace(y0, y1 - .003, 7):
        s.box("basket", (b0, y, -.012), (b1, y + .003, top - (.0 if y in (y0, y1 - .003) else .012)))
    s.box("basket", (b0, y0, -.014), (b1, y1, -.011)); c = (b0 + b1) / 2; s.pipe("basket", [P(c, Y / 2 - .075, top - .012), P(c, Y / 2 - .07, top - .002), P(c, Y / 2 + .07, top - .002), P(c, Y / 2 + .075, top - .012)], .0035)
    g = np.random.default_rng(8)
    for k in range(17):                                                # knives and forks, handles down, inside the basket
        y = y0 + .02 + k * .0275; x = c + g.uniform(-.010, .010); a, e = P(x, y, -.006), P(x + g.uniform(-.008, .008), y + g.uniform(-.006, .006), top - .008 - g.uniform(0, .02)); s.rod("cutlery", a, a + .55 * (e - a), .0032, 8)
        if k % 3 == 0:
            s.rod("cutlery", a + .55 * (e - a), a + .75 * (e - a), .0018, 6); u = a + .75 * (e - a); [s.rod("cutlery", u + [0, q, 0], e + [0, q, 0], .0010, 6) for q in (-.006, -.002, .002, .006)]; s.box("cutlery", u + [-.001, -.007, -.004], u + [.001, .007, .001])
        elif k % 3 == 1:
            m = a + .55 * (e - a); s.box("cutlery", m + [-.0008, -.007, 0], [m[0] + .0008, m[1] + .007, e[2]])
        else:
            u = a + .78 * (e - a); s.rod("cutlery", a + .55 * (e - a), u, .0018, 6); s.rod("cutlery", u + [-.0015, 0, .008], u + [.0015, 0, .008], .0125, 20)
    m = (B + X) / 2; s.box("grey_plastic", (m - .13, -.026, z1 - .022), (m + .13, -.004, z1 + .001)); s.box("grey_plastic", (m - .13, -.010, .030), (m + .13, -.004, z1 - .020))
    for x, d in ((B, -1), (X, 1)):                                     # four wheels a side
        for y in (.06, .19, .32, .45):
            s.rod("grey_plastic", P(x + d * .004, y, -.029), P(x + d * .016, y, -.029), .021, 20); s.rod("wire", P(x, y, -.029), P(x + d * .019, y, -.029), .005, 10); s.box("grey_plastic", (x - .004, y - .008, -.034), (x + .004, y + .008, .006))
    return s, solids, bars


def upper_rack(s, tumbler):
    """The upper rack, pushed in, with drawn glasses. x, y, z: world."""
    x0, x1, y0, y1, z = .045, .555, .050, .560, .500; r = .002
    for h in (z, z + .035, z + .080):
        [s.rod("wire", a, b, r, 6) for a, b in ((P(x0, y0, h), P(x1, y0, h)), (P(x0, y1, h), P(x1, y1, h)), (P(x0, y0, h), P(x0, y1, h)), (P(x1, y0, h), P(x1, y1, h)))]
    [s.rod("wire", P(x, y0, z), P(x, y1, z), r, 6) for x in np.linspace(x0, x1, 15)]; [s.rod("wire", P(x, y0, z), P(x, y0, z + .08), r, 6) for x in np.linspace(x0, x1, 15)]
    for x in np.linspace(x0 + .03, x1 - .03, 7):
        for y in (.12, .24, .36, .48):
            s.rod("wire", P(x, y, z), P(x, y, z + .075), r, 6); s.rod("tine_tip", P(x, y, z + .060), P(x, y, z + .077), .0028, 8)
    s.box("grey_plastic", (.17, y0 - .018, z + .055), (.43, y0 - .002, z + .082))
    for x, y in ((.115, .18), (.200, .18), (.375, .18), (.290, .30), (.460, .30), (.115, .42)):
        s.merge(tumbler.placed(P(x, y, z + .098), np.diag([1., -1, -1])))


def tumbler(look="tumbler"):
    s = Shape(); s.lathe(look, [(.0002, 0), (.027, 0), (.0285, .002), (.034, .094), (.0335, .095), (.0325, .094), (.027, .008), (.0002, .007)], 24); return s


def dishwasher():
    s = Shape(); x0, x1, d = .012, .588, L.COUNTER_Y - .02; solids = [((0, .02, KICK), (.03, d, TOP)), ((.57, .02, KICK), (.60, d, TOP)), ((0, d - .02, KICK), (.60, d, TOP)), ((0, .02, 0), (.60, d, .15)), ((.03, .04, .475), (.57, d - .02, .82))]
    s.box("tub", (x0, FRONT, .15), (.030, d, .85)); s.box("tub", (.570, FRONT, .15), (x1, d, .85)); s.box("tub", (.030, d - .02, .15), (.570, d, .85)); s.box("tub", (.030, .03, .13), (.570, d - .02, .15)); s.box("tub", (x0, FRONT, .838), (x1, d, TOP))
    for a, b in (((x0 + .004, FRONT - .004, .16), (x0 + .014, FRONT, .85)), ((x1 - .014, FRONT - .004, .16), (x1 - .004, FRONT, .85)), ((x0 + .004, FRONT - .004, .84), (x1 - .004, FRONT, .85))):
        s.box("gasket", a, b)
    for x in (.030, .564):                                             # rails, filter, spray bars
        s.box("steel", (x, .04, .192), (x + .006, d - .03, .200)); s.box("grey_plastic", (x, .04, .520), (x + .006, d - .03, .535))
    s.rod("grey_plastic", P(.30, .32, .15), P(.30, .32, .172), .055, 32); s.rod("steel_dark", P(.30, .32, .172), P(.30, .32, .174), .040, 32); s.box("grey_plastic", (.09, .295, .176), (.51, .345, .186)); s.box("grey_plastic", (.12, .30, .470), (.48, .34, .480)); s.rod("grey_plastic", P(.30, .32, .186), P(.30, .32, .200), .018, 20)
    y0 = -.725; solids.append(((.004, y0, .105), (.596, .02, .150)))  # the open door: black outside, steel pan inside
    s.box("black", (.003, y0, .105), (.597, .010, .127)); s.box("tub", (.012, y0 + .008, .127), (.588, .010, .1445))
    for a, b in (((.012, y0 + .008, .1445), (.034, .010, .150)), ((.566, y0 + .008, .1445), (.588, .010, .150)), ((.034, y0 + .008, .1445), (.566, y0 + .060, .150))):
        s.box("tub", a, b)
    s.box("steel_dark", (.05, y0 + .010, .150), (.55, y0 + .050, .1504)); [s.box("label", (.09 + k * .04, y0 + .024, .1504), (.105 + k * .04, y0 + .036, .1507)) for k in range(7)]
    s.box("grey_plastic", (.155, -.33, .1445), (.325, -.21, .1485)); s.box("steel_dark", (.165, -.32, .1485), (.245, -.22, .1492)); s.rod("grey_plastic", P(.40, -.27, .1445), P(.40, -.27, .1490), .028, 24)
    s.box("kick", (0, .06, 0), (.60, .08, .10)); upper_rack(s, tumbler()); return s, solids


# --- kitchen ------------------------------------------------------------------------------------------------------
def handle(s, a, b, out):
    """A slim bar on two feet. out: direction away from the door."""
    a, b, o = P(*a), P(*b), P(*out); s.rod("steel", a + o * .030, b + o * .030, .0055, 12); u = D.unit(b - a); [s.rod("steel", c, c + o * .030, .0045, 8) for c in (a + u * .02, b - u * .02)]


def fronts(s, run, side, columns, z0=KICK, z1=TOP - .01):
    """Doors and drawers. run: function (along, height, depth) -> point; columns: (from, to, list of heights where fronts part, handle kind)."""
    for a, b, cuts, kind in columns:
        z = [z0, *cuts, z1]
        for lo, hi in zip(z, z[1:]):
            p, q = run(a + .0015, lo + .0015, 0.), run(b - .0015, hi - .0015, .020); s.box("black", np.minimum(p, q), np.maximum(p, q)); o = side
            if kind == "bar" or hi - lo < .35:
                handle(s, run(a + .08, hi - .05, 0.), run(b - .08, hi - .05, 0.), o)
            else:
                x = a + .045 if kind == "left" else b - .045; up = z0 > 1.; handle(s, run(x, lo + .05 if up else hi - .30, 0.), run(x, lo + .30 if up else hi - .05, 0.), o)


def kitchen():
    s, solids = Shape(), []; Y, z, t = L.COUNTER_Y, L.COUNTER_Z, TOP; x0, x1, y0, y1 = L.SINK; back = lambda u, h, d: P(u, FRONT + d, h); right = lambda u, h, d: P(2.02 + FRONT + d, u, h)
    # worktops and bodies
    for lo, hi in (((-.60, 0, 0), (0, Y, z)), ((0, 0, t), (.60, Y, z)), ((.60, 0, 0), (x0, Y, z)), ((x0, 0, 0), (x1, y0, z)), ((x0, y1, 0), (x1, Y, z)), ((x0, y0, 0), (x1, y1, L.SINK_Z)), ((x1, 0, 0), (WALL_X, Y, z)), ((2.02, -.64, 0), (WALL_X, 0, z)), ((2.02, -1.40, 0), (WALL_X, -.64, z + .010)), ((2.02, -2.00, 0), (WALL_X, -1.40, z))):
        solids.append((lo, hi))
    for lo, hi in (((-.60, 0), (x0, Y)), ((x0, 0), (x1, y0)), ((x0, y1), (x1, Y)), ((x1, 0), (WALL_X, Y)), ((2.02, -.64), (WALL_X, 0)), ((2.02, -2.00), (WALL_X, -1.40))):
        s.box("stone", (*lo, t), (*hi, z))
    for lo, hi in (((-.60, BODY, KICK), (0, Y, t)), ((.60, BODY, KICK), (x0 - .01, Y, t)), ((x1 + .01, BODY, KICK), (2.05, Y, t)), ((x0 - .01, BODY, KICK), (x1 + .01, Y, .66)), ((2.02 + BODY, -.64, KICK), (WALL_X, BODY, t)), ((2.02 + BODY, -2.00, KICK), (WALL_X, -1.40, t)), ((x0 - .01, BODY, .66), (x1 + .01, .055, t))):
        s.box("black", lo, hi)
    for lo, hi in (((-.60, .07, 0), (0, .09, KICK)), ((.60, .07, 0), (2.09, .09, KICK)), ((2.09, -.64, 0), (2.11, .09, KICK)), ((2.09, -2.00, 0), (2.11, -1.40, KICK))):
        s.box("kick", lo, hi)
    fronts(s, back, P(0, -1, 0), [(-.60, 0, (.36, .62), "bar"), (.60, 1.00, (), "right"), (1.00, 1.40, (), "left"), (1.40, 1.98, (.36, .62), "bar")]); fronts(s, right, P(-1, 0, 0), [(-.64, -.04, (.62,), "bar"), (-2.00, -1.40, (.36, .62), "bar")])
    # sink, tap and what stands around it
    d = L.SINK_Z; k = .0015; s.box("steel", (x0, y0, d - k), (x1, y1, d)); s.box("steel", (x0 - k, y0 - k, d), (x0, y1 + k, t)); s.box("steel", (x1, y0 - k, d), (x1 + k, y1 + k, t)); s.box("steel", (x0, y0 - k, d), (x1, y0, t)); s.box("steel", (x0, y1, d), (x1, y1 + k, t)); c = P((x0 + x1) / 2, y1 - .10, d)
    s.rod("steel_dark", c, c + [0, 0, .0004], .045, 32); s.rod("cutlery", c + [0, 0, .0004], c + [0, 0, .0008], .030, 24); [s.rod("steel_dark", c + [.017 * np.cos(a), .017 * np.sin(a), .0008], c + [.017 * np.cos(a), .017 * np.sin(a), .0011], .004, 10) for a in np.arange(6) * np.pi / 3]
    f = P((x0 + x1) / 2, .560, z); s.rod("tap", f, f + [0, 0, .012], .027, 28); s.rod("tap", f, f + [0, 0, .20], .013, 20); s.rod("tap", f + [.013, 0, .07], f + [.060, 0, .085], .006, 12); arc = [f + [0, 0, .20]] + [f + [0, -.085 + .085 * np.cos(a), .36 + .085 * np.sin(a)] for a in np.linspace(0, np.pi, 15)] + [f + [0, -.17, .26]]; s.pipe("tap", arc, .0075, 14)
    line = np.concatenate([np.linspace(a, b, 40)[:-1] for a, b in zip(arc[:-1], arc[1:])]); far = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]); at = np.arange(0, far[-1], .0065); ring = np.column_stack([np.interp(at, far, line[:, i]) for i in range(3)]); [s.rod("tap", a, a + D.unit(b - a) * .0035, .0125, 14) for a, b in zip(ring, ring[1:])]     # the spring
    s.rod("tap", f + [0, -.17, .26], f + [0, -.17, .175], .015, 20); s.rod("steel", f + [0, -.17, .177], f + [0, -.17, .174], .013, 20); s.box("tap", f + [-.006, -.165, .235], f + [.006, .0, .247]); solids += [((f[0] - .028, f[1] - .028, z), (f[0] + .028, f[1] + .028, z + .30)), ((f[0] - .016, f[1] - .19, z + .17), (f[0] + .016, f[1], z + .46))]
    b = P(1.335, .52, z); s.lathe("soap", [(.0002, 0), (.030, 0), (.032, .003), (.032, .115), (.026, .130), (.011, .136), (.011, .150), (.0002, .150)][::1], 32); q = s.d.pop("soap"); m = Shape(); m.d = {"soap": q}; s.merge(m.placed(b, np.eye(3))); s.rod("tap", b + [0, 0, .15], b + [0, 0, .185], .004, 10); s.box("tap", b + [-.007, -.045, .185], b + [.007, .010, .195]); s.box("label", b + [-.018, -.0326, .03], b + [.018, -.031, .095]); solids.append((b - [.033, .046, 0], b + [.033, .033, .195]))
    s.box("sponge", (1.29, .355, z), (1.395, .425, z + .022)); s.box("scour", (1.29, .355, z + .022), (1.395, .425, z + .030)); solids.append(((1.29, .355, z), (1.395, .425, z + .030)))
    u0, u1 = 1.50, 1.72; s.box("cloth", (u0, .13, z), (u1, .47, z + .008)); s.box("cloth", (u0 + .004, .135, z + .008), (u1 - .006, .464, z + .015)); [s.box("stripe", (u0 + .004, y, z + .015), (u1 - .006, y + .010, z + .0156)) for y in (.150, .168, .425, .443)]; solids.append(((u0, .13, z), (u1, .47, z + .0156)))
    board = P(1.80, .50, z); s.box("oak", board, board + [.26, .022, .36]); s.box("oak", board + [.03, .024, 0], board + [.21, .044, .29]); solids.append((board, board + [.26, .044, .36]))
    v = P(2.36, .38, z); pot = Shape(); pot.lathe("clay", [(.0002, 0), (.045, 0), (.062, .10), (.066, .10), (.066, .118), (.058, .118), (.054, .100), (.0002, .100)], 32); s.merge(pot.placed(v, np.eye(3))); g = np.random.default_rng(4); solids.append((v - [.066, .066, 0], v + [.066, .066, .30]))
    for _ in range(46):                                                # a small herb: bent stems with leaves
        a, l, h = g.uniform(0, 6.3), g.uniform(.02, .10), g.uniform(.08, .20); p0, p1 = v + [.03 * np.cos(a), .03 * np.sin(a), .10], v + [l * np.cos(a), l * np.sin(a), .10 + h]; s.rod("leaf", p0, p1, .0012, 5); w = np.array([-np.sin(a), np.cos(a), 0]) * .013; n = P(np.cos(a), np.sin(a), .4) * .030; s.quad("leaf", [p1 - n * .2, p1 + w + n * .4, p1 + n, p1 - w + n * .4])
    # range and hood
    e = 2.02; r0, r1 = -1.40, -.64; m = (r0 + r1) / 2; s.box("steel", (e + .012, r0 + .003, .10), (WALL_X, r1 - .003, z + .002)); s.box("kick", (e + .06, r0, 0), (WALL_X, r1, .10)); s.box("glass", (e + .008, r0 + .10, .30), (e + .012, r1 - .10, .62)); s.box("steel_dark", (e + .010, r0 + .004, .755), (e + .0125, r1 - .004, .760)); s.box("steel_dark", (e + .010, r0 + .004, .225), (e + .0125, r1 - .004, .230)); handle(s, (e + .012, r0 + .06, .715), (e + .012, r1 - .06, .715), (-1.4, 0, 0))
    for k in range(5):
        y = r0 + .11 + k * .135; s.rod("steel_dark", P(e + .012, y, .825), P(e + .004, y, .825), .026, 24); s.rod("steel", P(e + .004, y, .825), P(e - .022, y, .825), .020, 24); s.box("steel_dark", (e - .023, y - .0015, .828), (e - .021, y + .0015, .844))
    s.box("iron", (e + .03, r0 + .015, z + .002), (WALL_X - .03, r1 - .015, z + .006))
    for x in (e + .17, e + .45):
        for y in (m - .23, m, m + .23):
            s.rod("iron", P(x, y, z + .006), P(x, y, z + .016), .038, 24); s.rod("steel_dark", P(x, y, z + .016), P(x, y, z + .020), .026, 24); solids.append(((x - .125, y - .11, z), (x + .125, y + .11, z + .036)))
            for q in (-.11, .11):
                s.box("iron", (x - .125, y + q - .005, z + .024), (x + .125, y + q + .005, z + .036)); s.box("iron", (x + q - .005, y - .11, z + .024), (x + q + .005, y + .11, z + .036)); [s.box("iron", (x + q - .005, y + w - .005, z + .004), (x + q + .005, y + w + .005, z + .024)) for w in (-.11, .11)]
            s.box("iron", (x - .11, y - .004, z + .026), (x - .03, y + .004, z + .036)); s.box("iron", (x + .03, y - .004, z + .026), (x + .11, y + .004, z + .036)); s.box("iron", (x - .004, y - .11, z + .026), (x + .004, y - .03, z + .036)); s.box("iron", (x - .004, y + .03, z + .026), (x + .004, y + .11, z + .036))
    s.box("steel", (2.14, r0 + .01, 1.62), (WALL_X, r1 - .01, 1.70)); s.box("steel_dark", (2.16, r0 + .03, 1.616), (WALL_X - .03, r1 - .03, 1.62)); s.box("steel", (2.34, m - .16, 1.70), (WALL_X, m + .16, ROOM_Z)); solids.append(((2.14, r0, 1.62), (WALL_X, r1, ROOM_Z)))
    # fridge, wall cabinets, glass cabinet
    s.box("black", (-1.52, -.02, .03), (-.615, Y, 1.86)); s.box("steel_dark", (-1.52, -.0205, .70), (-.615, -.019, .704)); s.box("steel_dark", (-1.069, -.0205, .704), (-1.066, -.019, 1.86)); handle(s, (-1.10, -.02, .95), (-1.10, -.02, 1.65), (0, -1.3, 0)); handle(s, (-1.035, -.02, .95), (-1.035, -.02, 1.65), (0, -1.3, 0)); handle(s, (-1.42, -.02, .64), (-.72, -.02, .64), (0, -1.3, 0)); solids.append(((-1.52, -.06, 0), (-.60, Y, 1.86)))
    h0, h1, dp = 1.45, 2.25, .33; f0 = Y - dp; wall = lambda u, h, d: P(u, f0 + d, h); s.box("black", (-1.52, f0 - .1, 1.90), (-.60, Y, h1)); s.box("black", (-.60, f0 + .02, h0), (.12, Y, h1)); fronts(s, wall, P(0, -1, 0), [(-.60, -.24, (), "right"), (-.24, .12, (), "left")], h0, h1); solids.append(((-1.52, f0 - .1, h0), (.62, Y, ROOM_Z)))
    ga, ge = .12, .62                                                  # open shelves behind glass-free frames: tumblers stand well inside
    s.box("black", (ga, f0 + .02, h0), (ga + .018, Y, h1)); s.box("black", (ge - .018, f0 + .02, h0), (ge, Y, h1)); s.box("black", (ga, f0 + .02, h1 - .018), (ge, Y, h1)); s.box("oak", (ga + .018, Y - .012, h0), (ge - .018, Y - .004, h1)); [s.box("oak", (ga + .018, f0 + .03, q), (ge - .018, Y - .01, q + .018)) for q in (h0, h0 + .26, h0 + .52)]
    for a, b in (((ga, h0), (ga + .035, h1)), ((ge - .035, h0), (ge, h1)), ((ga, h0), (ge, h0 + .035)), ((ga, h1 - .035), (ge, h1))):
        s.box("black", (a[0], f0, a[1]), (b[0], f0 + .02, b[1]))
    glass = tumbler(); [s.merge(glass.placed(P(x, y, q + .018), np.eye(3))) for q in (h0 + .26, h0 + .52) for x in np.arange(ga + .08, ge - .06, .085) for y in (f0 + .11, f0 + .20)]
    for i, x in enumerate((ga + .11, ga + .25, ga + .39)):
        s.rod(("cream", "sage", "clay")[i], P(x, f0 + .15, h0 + .018), P(x, f0 + .15, h0 + .148), .045, 32); s.rod("oak", P(x, f0 + .15, h0 + .148), P(x, f0 + .15, h0 + .166), .044, 32)
    # walls, window over the sink, floor, table
    X0, X1, Y0, Z = LEFT_X, WALL_X, BACK_Y, ROOM_Z; w0, w1, v0, v1 = .72, 1.72, 1.16, 2.16
    for lo, hi in (((X0, Y, 0), (w0, Y + .12, Z)), ((w1, Y, 0), (X1 + .12, Y + .12, Z)), ((w0, Y, 0), (w1, Y + .12, v0)), ((w0, Y, v1), (w1, Y + .12, Z)), ((X1, Y0, 0), (X1 + .12, Y, Z)), ((X0 - .12, Y0, 0), (X0, Y + .12, Z)), ((X0 - .12, Y0 - .12, 0), (X1 + .12, Y0, Z))):
        s.box("wall", lo, hi); solids.append((lo, hi))
    s.box("splash", (-.60, Y - .004, z), (w0, Y + .001, h0)); s.box("splash", (w0, Y - .004, z), (w1, Y + .001, v0)); s.box("splash", (w1, Y - .004, z), (X1, Y + .001, h0)); s.box("splash", (X1 - .004, -2.00, z), (X1 + .001, Y, 1.62)); s.box("ceiling", (X0, Y0, Z), (X1, Y, Z + .05))
    s.box("stone", (w0 - .02, Y - .03, v0 - .02), (w1 + .02, Y + .10, v0)); s.quad("outside", [(w0 - .6, Y + .75, v0 - .4), (w1 + .6, Y + .75, v0 - .4), (w1 + .6, Y + .75, v1 + .5), (w0 - .6, Y + .75, v1 + .5)], [(0, 0), (1, 0), (1, 1), (0, 1)])
    for a, b in (((w0, v0), (w0 + .045, v1)), ((w1 - .045, v0), (w1, v1)), ((w0, v0), (w1, v0 + .045)), ((w0, v1 - .045), (w1, v1)), (((w0 + w1) / 2 - .02, v0), ((w0 + w1) / 2 + .02, v1))):
        s.box("frame", (a[0], Y + .05, a[1]), (b[0], Y + .09, b[1]))
    s.box("skirting", (X0, Y - .015, 0), (-1.53, Y, .09)); s.box("skirting", (X0, Y0, 0), (X0 + .015, Y, .09)); s.box("skirting", (X1 - .015, Y0, 0), (X1, -2.00, .09)); s.box("skirting", (X0, Y0, 0), (X1, Y0 + .015, .09)); s.quad("plank", [(X0, Y0, 0), (X1, Y0, 0), (X1, Y, 0), (X0, Y, 0)]); solids += [((X0 - .5, Y0 - .5, -.5), (X1 + .5, Y + .5, 0)), ((X0, Y0, Z), (X1, Y, Z + .1))]
    s.box("frame", (X0, -2.6, 0), (X0 + .03, -1.6, 2.1)); s.box("skirting", (X0 + .03, -2.52, .02), (X0 + .045, -1.68, 2.03)); s.rod("steel", P(X0 + .045, -1.76, 1.0), P(X0 + .10, -1.76, 1.0), .010, 12); s.rod("steel", P(X0 + .095, -1.76, 1.0), P(X0 + .095, -1.90, 1.0), .009, 12)
    tx, ty = -1.15, -2.55; s.box("oak", (tx - .75, ty - .42, .71), (tx + .75, ty + .42, .75)); [s.box("oak", (tx + q * .68 - .03, ty + w * .35 - .03, 0), (tx + q * .68 + .03, ty + w * .35 + .03, .71)) for q in (-1, 1) for w in (-1, 1)]; solids.append(((tx - .75, ty - .42, 0), (tx + .75, ty + .42, .75)))
    for cx, cy, d in ((tx - .32, ty + .62, 1), (tx + .36, ty + .66, 1), (tx + .05, ty - .64, -1)):
        s.box("chair", (cx - .21, cy - .21, .43), (cx + .21, cy + .21, .48)); s.box("chair", (cx - .20, cy + d * .19 - .015, .56), (cx + .20, cy + d * .19 + .015, .86)); [s.rod("steel_dark", P(cx + q * .18, cy + w * .18, 0), P(cx + q * .18, cy + w * .18, .43 if w != d else .85), .011, 10) for q in (-1, 1) for w in (-1, 1)]; solids.append(((cx - .21, cy - .21, 0), (cx + .21, cy + .21, .86)))
    lamps = [(x, y) for x in (-1.2, .3, 1.7) for y in (-2.6, -.95)]
    for x, y in lamps:
        s.rod("frame", P(x, y, Z), P(x, y, Z - .008), .062, 32); s.rod("lamp", P(x, y, Z - .008), P(x, y, Z - .0095), .050, 32)
    return s, solids, lamps


def stage(path):
    st = D.new(path, "/World"); hard, soft = D.grip(st, "/World/surface_grip", L.WOOD), D.grip(st, "/World/wire_grip", L.WIRE)

    def put(name, at, shape, solids, mat):
        g = UsdGeom.Xform.Define(st, f"/World/{name}"); g.AddTranslateOp().Set(Gf.Vec3d(*map(float, at))); D.draw(st, f"/World/{name}", shape); [D.solid(st, f"/World/{name}/solid_{i:02d}", lo, hi, mat) for i, (lo, hi) in enumerate(solids)]
    s, solids, bars = rack(); put("rack", L.RACK, s, solids, soft); [D.bar(st, f"/World/rack/bar_{i:02d}", a, b, L.R_WIRE, soft) for i, (a, b) in enumerate(bars)]
    put("dishwasher", (0, 0, 0), *dishwasher(), hard); s, solids, lamps = kitchen(); put("kitchen", (0, 0, 0), s, solids, hard)

    def light(name, at, w, h, power, turn=(0, 0, 0), colour=(1, .96, .90)):
        q = UsdLux.RectLight.Define(st, f"/World/lights/{name}"); q.CreateWidthAttr(w); q.CreateHeightAttr(h); q.CreateIntensityAttr(power); q.CreateColorAttr(Gf.Vec3f(*colour)); q.AddTranslateOp().Set(Gf.Vec3d(*at)); q.AddRotateXYZOp().Set(Gf.Vec3f(*turn)); q.GetPrim().CreateAttribute("visibleInPrimaryRay", Sdf.ValueTypeNames.Bool, True).Set(False)   # hidden with "visibility" a light is off
    for i, (x, y) in enumerate(lamps):
        light(f"lamp_{i}", (x, y, ROOM_Z - .02), .10, .10, 90000.)
    light("window", (1.22, L.COUNTER_Y + .11, 1.66), 1.0, 1.0, 9000., (-90, 0, 0), (.86, .94, 1)); light("top", (.1, -1.5, ROOM_Z - .05), 4.6, 3.6, 650.); light("up", (.1, -1.5, 1.9), 4.6, 3.6, 160., (180, 0, 0)); light("south", (.1, BACK_Y + .1, 1.4), 4.8, 2.2, 420., (90, 0, 0)); light("west", (LEFT_X + .1, -1.6, 1.4), 2.2, 4.0, 300., (0, -90, 0))
    st.GetRootLayer().Save()


FILES = [("dinner", "a"), ("dinner", "b"), ("side", "a"), ("side", "b"), ("bowl", "a")]


def build(out):
    shutil.rmtree(out, ignore_errors=True); textures.build(out / "tex"); [part(out / f"{k}_{v}.usdc", k, v) for k, v in FILES]; stage(out / "stage.usdc")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--out", type=Path, default=ROOT / "dist" / "scene"); a = ap.parse_args(); build(a.out)
    for f in ("LICENSE", "NOTICE.md"):
        shutil.copy(ROOT / f, a.out)
    files = [p for p in a.out.rglob("*") if p.is_file()]; print(len(files), "files,", round(sum(p.stat().st_size for p in files) / 1e6, 1), "MB in", a.out)
