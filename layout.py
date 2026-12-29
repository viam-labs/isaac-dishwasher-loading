"""Every size, place and tolerance of the kitchen. Assets, config, service and tests all read this file.

Metres and degrees. World: z up, the counter front lies at y = 0, the open door and the rack towards -y. Dish: its origin is the middle of the foot, z points out of the eating side or the opening."""
import numpy as np

# --- dishes: sections (radius, height) in millimetres, each convex, turned about z. They are the drawn shape and the collision shape in one
SIDES = 24                                                             # the collision shape is a polygon, half inside and half outside the circle
KINDS = {
    "dinner": dict(label="dinner plate", R=.135, H=.0248, mass=.69, disc=((83, 0), (85, 3), (85, 7.8)), rings=(((85, 3), (105, 8), (135, 20), (135, 24.8), (85, 7.8)),)),
    "side": dict(label="side plate", R=.100, H=.0203, mass=.34, disc=((58, 0), (60, 3), (60, 7.3)), rings=(((60, 3), (76, 8), (100, 16), (100, 20.3), (60, 7.3)),)),
    "bowl": dict(label="bowl", R=.075, H=.064, mass=.32, disc=((34, 0), (36, 6), (36, 12)), rings=(((36, 6), (58, 24), (54.7, 26.4), (36, 11.1)), ((58, 24), (75, 64), (70.65, 64), (54.7, 26.4))))}
GROW = 1 + (1 - np.cos(np.pi / SIDES)) / 2
GLAZE, WIRE, WOOD = .25, .45, .35                                       # friction; between two bodies the mean counts
CONTACT_OFFSET, REST_OFFSET, ANGULAR_DAMPING = .001, 0., .1
# --- rack: x from the basket, y from the rack front, z from the middle of the base wires
RACK, ROOM_X, ROOM_Y, SIDE_TOP = (.095, -.56, .22), .470, .510, .076    # where that frame lies; inside width and depth of the rows; top of the rack sides
BASKET = .060                                                          # width of the cutlery basket, left of the rows
R_WIRE, TILT, PITCH = .002, 10., .032                                   # wires are 4 mm; tines tilt away from the basket
ROWS = {"dinner": dict(y=.145, first=.045, n=11, tine=.100, wire=.060, length=.110), "side": dict(y=.400, first=.294, n=4, tine=.072, wire=.045, length=.090)}   # middle, first slot, slots; the two tine lines and base wires lie this far in front of and behind the middle
BOWL_X, BOWL_Y, BOWL_TILT, BOWL_TINE, BOWL_POST = (.041, .120, .199), .400, 32., .062, .082
# --- kitchen
COUNTER_Z, COUNTER_Y, SINK, SINK_Z = .90, .62, (.72, 1.22, .10, .50), .70   # sink: x0, x1, y0, y1 inside, and its floor
RACKED = ("dinner_1", "dinner_2", "side_1", "bowl_1")                  # in the rack from the start
# --- scoring
LEAN = {"dinner": 16.5, "side": 20.5}                                  # how far a plate can lean on its back between its tines
LEAN_WRONG = {"dinner": (2.5, 32.5), "side": (-2., 33.5)}               # the same for a plate that faces the wrong way
LEAN_TOL, TURN_TOL, UP_TOL, DEPTH_TOL = 2., 8., .004, .012
BOWL_DOWN, BOWL_TURN, BOWL_X_TOL, BOWL_Y_TOL, BOWL_Z_TOL = (20., 45.), 15., .010, .009, .006
FLOOR_Z, ABOVE_RACK = .05, .30


def cos(d):
    return float(np.cos(np.radians(d)))


def sin(d):
    return float(np.sin(np.radians(d)))


def stock():
    """All 14 dishes. look: which of the drawn used plates it is."""
    return [dict(name=f"{k}_{i + 1}", kind=k, look="ab"[i % 2] if k != "bowl" else "a") for k, n in (("dinner", 7), ("side", 4), ("bowl", 3)) for i in range(n)]


def places():
    """The 18 places of the rack in the order of their numbers: front row from the basket on, bowl places, back row."""
    return [("dinner", i) for i in range(ROWS["dinner"]["n"])] + [("bowl", i) for i in range(len(BOWL_X))] + [("side", i) for i in range(ROWS["side"]["n"])]


def slot_x(kind, i):
    return BOWL_X[i] if kind == "bowl" else ROWS[kind]["first"] + PITCH * i


# --- rotations
def rz(d):
    return np.array([[cos(d), -sin(d), 0], [sin(d), cos(d), 0], [0, 0, 1.]])


def quat(R):
    K = np.array([[R[0, 0] - R[1, 1] - R[2, 2], 0, 0, 0], [R[0, 1] + R[1, 0], R[1, 1] - R[0, 0] - R[2, 2], 0, 0], [R[0, 2] + R[2, 0], R[1, 2] + R[2, 1], R[2, 2] - R[0, 0] - R[1, 1], 0], [R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1], np.trace(R)]]) / 3
    v = np.linalg.eigh(K, UPLO="L")[1][:, -1]; q = np.array([v[3], v[0], v[1], v[2]]); return q if q[0] >= 0 else -q


def rot(q):
    w, x, y, z = np.array(q, float) / np.linalg.norm(q); return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)], [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])


def on_edge(lean, way=1, roll=0.):
    """On edge, leaning to +x. way 1: eating side towards the basket; -1: away from it, as the opening of a bowl."""
    u = np.array([sin(lean), 0, cos(lean)]); n = way * np.array([-cos(lean), 0, sin(lean)]); return np.stack([u, np.cross(n, u), n], 1) @ rz(roll)


# --- a plate between its tines
def ridge(kind):
    """Outline of a plate's rim: radius and height of the lower and of the upper edge."""
    (r0, z0), (r1, z1), (r2, z2), (r3, z3), (r4, z4) = np.array(KINDS[kind]["rings"][0]) / 1e3; return np.array([(r0, z0), (r1, z1), (r2, z2)]), np.array([(r4, z4), (r3, z3)])


def rim_points(kind, y):
    """Points (up, out) of the plate's outline at a distance y beside its middle: up along the plate from its middle, out towards the eating side."""
    d = KINDS[kind]; low, high = ridge(kind); r = np.linspace(d["disc"][0][0] / 1e3, d["R"], 160); r = r[r > abs(y)]; r = np.concatenate([[abs(y)] if abs(y) > d["disc"][0][0] / 1e3 else [], r]); up = np.sqrt(np.maximum(r * r - y * y, 0)); lo, hi = np.interp(r, *low.T), np.interp(r, *high.T)
    return np.concatenate([np.column_stack([s * up, z]) for s in (1, -1) for z in (lo, hi)] + [np.array([[s * d["R"] * 0 + s * np.sqrt(d["R"] ** 2 - y * y), z] for s in (1, -1) for z in np.linspace(low[-1, 1], high[-1, 1], 9)])])


def between(kind, lean, way=1):
    """Height of the plate's origin over the base wires, and the lowest and highest x it can have, from the middle of its slot. No room when low > high."""
    w = ROWS[kind]; u, n = np.array([sin(lean), cos(lean)]), way * np.array([-cos(lean), sin(lean)]); off = np.linspace(-R_WIRE, R_WIRE, 41) * .999; h = -9.
    for d in off:
        p = rim_points(kind, w["wire"] + d); h = max(h, float((np.sqrt(R_WIRE ** 2 - d * d) - p[:, 0] * u[1] - p[:, 1] * n[1]).max()))
    lo, hi, t = 9., -9., np.tan(np.radians(TILT))
    for d in off:
        p = rim_points(kind, w["tine"] + d); x, z = p[:, 0] * u[0] + p[:, 1] * n[0], p[:, 0] * u[1] + p[:, 1] * n[1] + h; on = (z > 0) & (z < w["length"] * cos(TILT)); e = np.sqrt(R_WIRE ** 2 - d * d) / cos(TILT)
        if on.any():
            s = x[on] - z[on] * t; lo, hi = min(lo, float(s.min()) - e), max(hi, float(s.max()) + e)
    return h, -PITCH / 2 - lo, PITCH / 2 - hi


def seat(kind, i, roll=0., up=0., lean=None):
    """World pose of a dish in place i of its row. A plate leans on its back, as far as its tines let it."""
    if kind == "bowl":
        d = KINDS[kind]; u, n = np.array([sin(BOWL_TILT), 0, cos(BOWL_TILT)]), np.array([cos(BOWL_TILT), 0, -sin(BOWL_TILT)]); return np.array(RACK) + [BOWL_X[i], BOWL_Y, R_WIRE] + u * (d["R"] * GROW + up) - n * d["H"], on_edge(BOWL_TILT, -1, roll)
    lean = LEAN[kind] - .5 if lean is None else lean; h, a, b = between(kind, lean); return np.array(RACK) + [slot_x(kind, i) + (a + b) / 2, ROWS[kind]["y"], h + up], on_edge(lean, 1, roll)


def wires():
    """Every round bar of the rack that can carry or hold a dish: (from, to) in the rack frame."""
    out = []; d = np.array([sin(TILT), 0, cos(TILT)]); P = lambda *v: np.array(v, float)
    for w in ROWS.values():
        for y in (w["y"] - w["tine"], w["y"] + w["tine"]):
            for i in range(w["n"] + 1):
                b = P(w["first"] + PITCH * (i - .5), y, 0); out.append((b, b + d * w["length"]))
        out += [(P(0, w["y"] + s * w[k], 0), P(ROOM_X, w["y"] + s * w[k], 0)) for k in ("wire", "tine") for s in (-1, 1)]
    u, n = np.array([sin(BOWL_TILT), 0, cos(BOWL_TILT)]), np.array([cos(BOWL_TILT), 0, -sin(BOWL_TILT)])
    for x in BOWL_X:
        b = P(x, BOWL_Y, R_WIRE)
        for s in (-1, 1):
            t, p = b + n * R_WIRE + [0, s * BOWL_TINE, 0], b - n * .005 + [0, s * BOWL_POST, 0]; out += [(t, t + u * .130), (p, p + u * .100)]
        out.append((P(x - .0065, BOWL_Y - .04, .006), P(x - .0065, BOWL_Y + .04, .006)))
    return out + [(P(0, BOWL_Y, 0), P(.275, BOWL_Y, 0))] + [(P(x, 0, -.019), P(x, ROOM_Y, -.019)) for x in (.002, .118, .235, .352, .468)]


# --- collision shape and mass
def hulls(kind):
    """Corner points of the convex pieces of a dish: one disc, and wedges around it."""
    d = KINDS[kind]; a = np.arange(SIDES) * 2 * np.pi / SIDES; at = lambda sec, turns: np.array([[GROW * r * np.cos(t), GROW * r * np.sin(t), z] for r, z in sec for t in turns]) / 1e3
    return [at(d["disc"], a)] + [at(sec, (t, t + 2 * np.pi / SIDES)) for sec in d["rings"] for t in a]


def mass_props(kind):
    """Mass, height of its centre, and moments of inertia, for one even material."""
    d = KINDS[kind]; g = .1; r, z = np.meshgrid(np.arange(g / 2, 140, g), np.arange(g / 2, 70, g)); m = np.zeros(r.shape, bool)
    for sec in (((0, d["disc"][0][1]), *d["disc"], (0, d["disc"][-1][1])), *d["rings"]):
        p = np.array(sec, float); c = np.zeros(r.shape, bool)
        for (x1, y1), (x2, y2) in zip(p, np.roll(p, -1, 0)):
            c ^= ((y1 > z) != (y2 > z)) & (r < (x2 - x1) * (z - y1) / (y2 - y1 + 1e-12) + x1)
        m |= c
    w = m * r; w = w / w.sum() * d["mass"]; c = (w * z).sum() / w.sum(); iz = (w * r * r).sum() * 1e-6; ix = iz / 2 + (w * (z - c) ** 2).sum() * 1e-6; return d["mass"], c / 1e3, np.array([ix, ix, iz])


# --- the kitchen around it
COUNTERS = ((-.60, 0., 2.02, COUNTER_Y), (2.02, -.64, 2.64, COUNTER_Y), (2.02, -2.00, 2.64, -1.40))   # x0, y0, x1, y1 of the worktops; the range stands in the gap
