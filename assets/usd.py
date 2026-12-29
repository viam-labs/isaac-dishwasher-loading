"""Writes meshes, materials and colliders with usd-core."""
import sys
from pathlib import Path

import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics, UsdShade
from scipy.spatial import ConvexHull

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import layout as L  # noqa: E402
from textures import MEAN  # noqa: E402

T = Sdf.ValueTypeNames
# look: linear colour, roughness, metallic, surface family, metres per texture tile, extras. OWN: the family's colour map holds the colour itself
OWN = (.8, .8, .8)
LOOKS = {
    "glaze": ((.80, .79, .76), .12, 0, None, 1), "glaze_back": ((.78, .77, .74), .16, 0, None, 1), "foot": ((.60, .56, .50), .6, 0, None, 1), "sage": ((.27, .38, .30), .14, 0, None, 1), "cream": ((.72, .66, .54), .16, 0, None, 1),
    "food_dinner_a": (OWN, .16, 0, None, 1, {}, "dinner_a.jpg"), "food_dinner_b": (OWN, .16, 0, None, 1, {}, "dinner_b.jpg"), "food_side_a": (OWN, .16, 0, None, 1, {}, "side_a.jpg"), "food_side_b": (OWN, .16, 0, None, 1, {}, "side_b.jpg"), "food_bowl_a": (OWN, .16, 0, None, 1, {}, "bowl_a.jpg"),
    "wire": ((.42, .44, .47), .38, .15, None, 1), "grey_plastic": ((.30, .31, .33), .5, 0, "paint", .2), "basket": ((.24, .25, .27), .55, 0, "paint", .2), "tine_tip": ((.42, .035, .03), .5, 0, None, 1), "gasket": ((.03, .03, .032), .75, 0, "paint", .1), "tub": ((.62, .63, .64), .42, .35, "metal", .4), "cutlery": ((.62, .62, .63), .2, .9, None, 1),
    "black": ((.026, .026, .029), .48, 0, "paint", .5), "kick": ((.012, .012, .013), .6, 0, "paint", .5), "steel": ((.55, .56, .57), .30, .8, "metal", .4), "steel_dark": ((.10, .10, .11), .4, .4, "metal", .4), "iron": ((.020, .020, .021), .65, .1, "paint", .1), "glass": ((.015, .018, .020), .06, 0, None, 1), "tap": ((.015, .015, .016), .38, .2, None, 1),
    "stone": (OWN, .22, 0, "stone", 1.2), "splash": (OWN, .25, 0, "stone", 1.2), "wall": ((.74, .73, .70), .7, 0, "wall", 1.2), "ceiling": ((.80, .80, .78), .8, 0, "wall", 1.2), "plank": (OWN, .42, 0, "plank", 1.4), "oak": (OWN, .45, 0, "oak", .8), "skirting": ((.72, .71, .69), .5, 0, "paint", .5),
    "chair": ((.24, .26, .28), .75, 0, "cloth", .15), "cloth": ((.62, .60, .55), .9, 0, "cloth", .10), "stripe": ((.12, .20, .33), .9, 0, "cloth", .10), "sponge": ((.72, .55, .08), .9, 0, "cloth", .05), "scour": ((.05, .20, .08), .95, 0, "cloth", .04), "soap": ((.55, .33, .10), .15, 0, None, 1), "label": ((.75, .74, .70), .6, 0, None, 1), "leaf": ((.05, .16, .035), .55, 0, None, 1), "clay": ((.45, .20, .11), .75, 0, "paint", .1),
    "tumbler": ((.55, .62, .64), .05, 0, None, 1), "outside": ((.05, .05, .05), .9, 0, None, 1, dict(glow=1.3), "outside.jpg"), "frame": ((.70, .70, .68), .4, 0, None, 1), "lamp": ((.9, .9, .9), .4, 0, None, 1, dict(glow=(3., 2.9, 2.7)))}


def unit(v):
    v = np.asarray(v, float); return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


class Shape:
    """Collects faces per look. Points are not shared between flat faces, so edges stay sharp."""

    def __init__(self):
        self.d = {}

    def _add(self, look, P, N, UV, faces):
        a = self.d.setdefault(look, [[], [], [], [], 0]); a[0].append(P); a[1].append(N); a[2].append(UV); a[3] += [[i + a[4] for i in f] for f in faces]; a[4] += len(P)

    def quad(self, look, q, uv=None):
        """Corners counter-clockwise seen from the front; uv defaults to metres divided by the look's tile size."""
        q = np.asarray(q, float); n = unit(np.cross(q[1] - q[0], q[3] - q[0]))
        if uv is None:
            e = unit(q[1] - q[0]); f = np.cross(n, e); uv = np.column_stack([q @ e, q @ f]) / LOOKS[look][4]
        self._add(look, q, np.repeat(n[None], 4, 0), np.asarray(uv, float), [[0, 1, 2, 3]])

    def box(self, look, lo, hi, R=None, at=(0, 0, 0)):
        c = np.array([[(lo, hi)[(i >> k) & 1][k] for k in range(3)] for i in range(8)], float)
        c = c @ np.asarray(R).T + at if R is not None else c + np.asarray(at, float)
        for f in ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)):
            self.quad(look, c[list(f)])

    def rod(self, look, a, b, r, n=16, caps=True):
        a, b = np.asarray(a, float), np.asarray(b, float); z = unit(b - a); x = unit(np.cross(z, [0, 0, 1.] if abs(z[2]) < .9 else [1., 0, 0])); y = np.cross(z, x); t = np.linspace(0, 2 * np.pi, n + 1); o = np.outer(np.cos(t), x) + np.outer(np.sin(t), y)
        s = LOOKS[look][4]; P = np.concatenate([a + o * r, b + o * r]); uv = np.concatenate([np.column_stack([t * r / s, 0 * t]), np.column_stack([t * r / s, 0 * t + np.linalg.norm(b - a) / s])]); self._add(look, P, np.concatenate([o, o]), uv, [[i, i + 1, i + n + 2, i + n + 1] for i in range(n)])
        for c, d, turn in ((a, -z, -1), (b, z, 1)) if caps else ():
            self._add(look, c + o[:-1] * r, np.repeat(d[None], n, 0), np.column_stack([o[:-1] @ x, o[:-1] @ y]) * r / s, [list(range(n))[::turn]])

    def sheet(self, look, P, flip=False):
        """A smooth surface through a grid of points; its front is d/di x d/dj."""
        P = np.asarray(P, float); n = unit(np.cross(np.gradient(P, axis=0), np.gradient(P, axis=1))) * (-1 if flip else 1); h, w = P.shape[:2]; s = LOOKS[look][4]
        u = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P[:, w // 2], axis=0), axis=1))]); v = np.concatenate([np.zeros((h, 1)), np.cumsum(np.linalg.norm(np.diff(P, axis=1), axis=2), 1)], 1)
        f = [[i * w + j, (i + 1) * w + j, (i + 1) * w + j + 1, i * w + j + 1] for i in range(h - 1) for j in range(w - 1)]; self._add(look, P.reshape(-1, 3), n.reshape(-1, 3), np.column_stack([np.repeat(u, w), v.ravel()]) / s, [x[::-1] for x in f] if flip else f)

    def loft(self, look, rings, caps=(True, True)):
        """A body along x. rings: (x, outline, normals), all with the same number of points, counter-clockwise seen from +x. Edges between bands stay sharp."""
        t = LOOKS[look][4]; full = lambda a: np.concatenate([a, a[:1]]); body = lambda x, q: np.column_stack([np.full(len(q), x), q])
        for (xa, a, na), (xb, b, nb) in zip(rings, rings[1:]):
            A, B = body(xa, full(a)), body(xb, full(b)); n0, n1 = full(na), full(nb); k = len(A); grow = np.einsum("ij,ij->i", full(b) - full(a), n0)[:, None]; u = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(full(b if np.ptp(b) > np.ptp(a) else a), axis=0), axis=1))]) / t
            if np.allclose(A, B):
                continue
            N = [unit(np.column_stack([-grow[:, 0], n * (xb - xa) if xb > xa else n * 1e-9])) for n in (n0, n1)]; self._add(look, np.concatenate([A, B]), np.concatenate(N), np.concatenate([np.column_stack([u, np.full(k, xa / t)]), np.column_stack([u, np.full(k, xa / t + np.hypot(xb - xa, abs(grow).max()) / t)])]), [[i, i + 1, i + k + 1, i + k] for i in range(k - 1)])
        for on, (x, q, _), d in zip(caps, (rings[0], rings[-1]), (-1, 1)):
            if on:
                self._add(look, body(x, q), np.repeat([[float(d), 0, 0]], len(q), 0), q / t, [list(range(len(q)))[::d]])

    def lathe(self, look, section, turns=96, picture=None):
        """A round surface about z: section is a list of (radius, height); its front lies to the right of the way it runs. Corners sharper than 35 degrees stay sharp. picture: radius that fills the picture; it lies flat over the shape."""
        q = np.asarray(section, float); way = unit(np.diff(q, axis=0)); cut = [0] + [i + 1 for i in range(len(way) - 1) if way[i] @ way[i + 1] < .82] + [len(q) - 1]; a = np.linspace(0, 2 * np.pi, turns + 1); c, s = np.cos(a), np.sin(a)
        for i, j in zip(cut, cut[1:]):
            p, w = q[i:j + 1], way[i:j]; e = np.column_stack([w[:, 1], -w[:, 0]]); n = unit(np.concatenate([e[:1], e[:-1] + e[1:], e[-1:]]) if len(e) > 1 else np.repeat(e, 2, 0)); P = np.stack([np.outer(p[:, 0], c), np.outer(p[:, 0], s), np.repeat(p[:, 1:], turns + 1, 1)], -1); N = np.stack([np.outer(n[:, 0], c), np.outer(n[:, 0], s), np.repeat(n[:, 1:], turns + 1, 1)], -1); k = turns + 1
            uv = P[..., :2].reshape(-1, 2) / (2 * picture) + .5 if picture else np.column_stack([np.tile(a, len(p)), np.repeat(np.arange(len(p)), k)]); self._add(look, P.reshape(-1, 3), N.reshape(-1, 3), uv, [[u * k + v, (u + 1) * k + v, (u + 1) * k + v + 1, u * k + v + 1][::-1] for u in range(len(p) - 1) for v in range(turns)])

    def pipe(self, look, points, r, n=12):
        """A bent round bar."""
        for a, b in zip(points, points[1:]):
            self.rod(look, a, b, r, n)

    def placed(self, p, R):
        """The same shape somewhere else."""
        m = Shape(); m.d = {k: [[q @ np.asarray(R).T + p for q in a[0]], [n @ np.asarray(R).T for n in a[1]], list(a[2]), list(a[3]), a[4]] for k, a in self.d.items()}; return m

    def merge(self, other):
        for k, a in other.d.items():
            m = self.d.setdefault(k, [[], [], [], [], 0]); m[0] += a[0]; m[1] += a[1]; m[2] += a[2]; m[3] += [[i + m[4] for i in f] for f in a[3]]; m[4] += a[4]


def new(path, root):
    path.parent.mkdir(parents=True, exist_ok=True); path.unlink(missing_ok=True); st = Usd.Stage.CreateNew(str(path)); UsdGeom.SetStageMetersPerUnit(st, 1); UsdGeom.SetStageUpAxis(st, UsdGeom.Tokens.z); st.SetDefaultPrim(UsdGeom.Xform.Define(st, root).GetPrim()); return st


def material(st, path, rgb=(1, 1, 1), rough=.5, metal=0, family=None, _tile=1, extra=None, image=None):
    """A preview-surface material. family uses the three maps of a surface; image uses one picture, glow makes it light up."""
    m = UsdShade.Material.Define(st, path); s = UsdShade.Shader.Define(st, path + "/surface"); s.CreateIdAttr("UsdPreviewSurface"); extra = extra or {}; s.CreateInput("metallic", T.Float).Set(float(metal)); glow = extra.get("glow")
    if family or image:
        r = UsdShade.Shader.Define(st, path + "/uv"); r.CreateIdAttr("UsdPrimvarReader_float2"); r.CreateInput("varname", T.Token).Set("st"); ro = r.CreateOutput("result", T.Float2)

    def tex(tag, file, scale=(1, 1, 1, 1), bias=(0, 0, 0, 0), space="raw"):
        t = UsdShade.Shader.Define(st, f"{path}/{tag}"); t.CreateIdAttr("UsdUVTexture"); t.CreateInput("file", T.Asset).Set(f"./tex/{file}"); t.CreateInput("st", T.Float2).ConnectToSource(ro); t.CreateInput("sourceColorSpace", T.Token).Set(space)
        t.CreateInput("scale", T.Float4).Set(Gf.Vec4f(*map(float, scale))); t.CreateInput("bias", T.Float4).Set(Gf.Vec4f(*map(float, bias)))
        for w in ("wrapS", "wrapT"):
            t.CreateInput(w, T.Token).Set("repeat")
        return t
    d = s.CreateInput("diffuseColor", T.Color3f); o = s.CreateInput("roughness", T.Float)
    if family:
        d.ConnectToSource(tex("colour", f"{family}_c.jpg", (*np.array(rgb) / MEAN, 1)).CreateOutput("rgb", T.Float3)); o.ConnectToSource(tex("rough", f"{family}_r.jpg", bias=(rough - .5,) * 3 + (0,)).CreateOutput("r", T.Float))
        s.CreateInput("normal", T.Normal3f).ConnectToSource(tex("normal", f"{family}_n.jpg", (2, 2, 2, 1), (-1, -1, -1, 0)).CreateOutput("rgb", T.Float3))
    elif image:
        t = tex("picture", image, space="sRGB"); out = t.CreateOutput("rgb", T.Float3); o.Set(float(rough))
        if extra.get("rough_map"):
            o.ConnectToSource(tex("rough", extra["rough_map"]).CreateOutput("r", T.Float))
        if glow:
            d.Set(Gf.Vec3f(.01, .01, .01)); g = tex("glow", image, (glow,) * 3 + (1,), space="sRGB"); s.CreateInput("emissiveColor", T.Color3f).ConnectToSource(g.CreateOutput("rgb", T.Float3))
        else:
            d.ConnectToSource(out)
    else:
        d.Set(Gf.Vec3f(*map(float, rgb))); o.Set(float(rough))
        if glow:
            s.CreateInput("emissiveColor", T.Color3f).Set(Gf.Vec3f(*glow))
    m.CreateSurfaceOutput().ConnectToSource(s.CreateOutput("surface", T.Token)); return m


def draw(st, root, shape):
    """One mesh per look under root, each with its material under root/looks."""
    for look, (P, N, UV, F, _) in shape.d.items():
        mp = f"{root}/looks/{look}"; mat = UsdShade.Material(st.GetPrimAtPath(mp)) if st.GetPrimAtPath(mp) else material(st, mp, *LOOKS[look]); P, N, UV = (np.concatenate(a).astype(np.float32) for a in (P, N, UV))
        m = UsdGeom.Mesh.Define(st, f"{root}/{look}"); m.CreatePointsAttr(P); m.CreateNormalsAttr(N); m.SetNormalsInterpolation("vertex"); m.CreateFaceVertexCountsAttr([len(f) for f in F]); m.CreateFaceVertexIndicesAttr([i for f in F for i in f]); m.CreateSubdivisionSchemeAttr("none"); m.CreateDoubleSidedAttr(True)
        m.CreateExtentAttr(np.array([P.min(0), P.max(0)])); UsdGeom.PrimvarsAPI(m).CreatePrimvar("st", T.TexCoord2fArray, "vertex").Set(UV); UsdShade.MaterialBindingAPI.Apply(m.GetPrim()).Bind(mat)


def picture(st, path, q, image, looks, rough=.6, **extra):
    """A flat picture. Corners: lower left, lower right, upper right, upper left, seen from the front."""
    q = np.asarray(q, np.float32); m = UsdGeom.Mesh.Define(st, path); m.CreatePointsAttr(q); m.CreateNormalsAttr(np.repeat(unit(np.cross(q[1] - q[0], q[3] - q[0]))[None], 4, 0).astype(np.float32)); m.SetNormalsInterpolation("vertex"); m.CreateFaceVertexCountsAttr([4]); m.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
    m.CreateSubdivisionSchemeAttr("none"); m.CreateDoubleSidedAttr(True); m.CreateExtentAttr(np.array([q.min(0), q.max(0)])); UsdGeom.PrimvarsAPI(m).CreatePrimvar("st", T.TexCoord2fArray, "vertex").Set(np.array([(0, 0), (1, 0), (1, 1), (0, 1)], np.float32))
    UsdShade.MaterialBindingAPI.Apply(m.GetPrim()).Bind(material(st, f"{looks}/{path.rsplit('/', 1)[1]}", rough=rough, image=image, extra=extra))


def physx(prim, api, name, typ, val):
    if api not in prim.GetAppliedSchemas():
        prim.AddAppliedSchema(api)
    prim.CreateAttribute(name, typ, False).Set(val)


def grip(st, path, mu):
    m = UsdShade.Material.Define(st, path); a = UsdPhysics.MaterialAPI.Apply(m.GetPrim()); a.CreateStaticFrictionAttr(mu); a.CreateDynamicFrictionAttr(mu * .8); a.CreateRestitutionAttr(0.); return m


def collide(geom, mat):
    """A collision shape: solid, not drawn."""
    p = geom.GetPrim(); geom.CreatePurposeAttr("guide"); UsdPhysics.CollisionAPI.Apply(p); physx(p, "PhysxCollisionAPI", "physxCollision:contactOffset", T.Float, L.CONTACT_OFFSET); physx(p, "PhysxCollisionAPI", "physxCollision:restOffset", T.Float, L.REST_OFFSET); UsdShade.MaterialBindingAPI.Apply(p).Bind(mat, UsdShade.Tokens.weakerThanDescendants, "physics")


def solid(st, path, lo, hi, mat):
    lo, hi = np.array(lo, float), np.array(hi, float); b = UsdGeom.Cube.Define(st, path); b.CreateSizeAttr(1.); b.AddTranslateOp().Set(Gf.Vec3d(*map(float, (lo + hi) / 2))); b.AddScaleOp().Set(Gf.Vec3f(*map(float, hi - lo))); collide(b, mat)


def bar(st, path, a, b, r, mat):
    """A round bar with half round ends."""
    a, b = np.asarray(a, float), np.asarray(b, float); d = b - a; n = float(np.linalg.norm(d)); z = d / n; x = unit(np.cross([0, 1., 0] if abs(z[1]) < .9 else [1., 0, 0], z)); q = L.quat(np.stack([x, np.cross(z, x), z], 1)); c = UsdGeom.Capsule.Define(st, path); c.CreateAxisAttr("Z"); c.CreateRadiusAttr(r); c.CreateHeightAttr(n); c.CreateExtentAttr([Gf.Vec3f(-r, -r, -n / 2 - r), Gf.Vec3f(r, r, n / 2 + r)])
    c.AddTranslateOp().Set(Gf.Vec3d(*map(float, (a + b) / 2))); c.AddOrientOp().Set(Gf.Quatf(*map(float, q))); collide(c, mat)


def hull(st, path, pts, mat):
    """A convex piece with its real surface, faces outward."""
    h = ConvexHull(pts); at = {k: i for i, k in enumerate(h.vertices)}; F = []
    for t, n in zip(h.simplices, h.equations):
        a, b, c = pts[t]; F += [at[k] for k in (t if np.dot(np.cross(b - a, c - a), n[:3]) > 0 else t[::-1])]
    q = pts[h.vertices]; m = UsdGeom.Mesh.Define(st, path); m.CreatePointsAttr(q.astype(np.float32)); m.CreateFaceVertexCountsAttr([3] * (len(F) // 3)); m.CreateFaceVertexIndicesAttr([int(i) for i in F]); m.CreateSubdivisionSchemeAttr("none"); m.CreateExtentAttr(np.array([q.min(0), q.max(0)], np.float32)); collide(m, mat); UsdPhysics.MeshCollisionAPI.Apply(m.GetPrim()).CreateApproximationAttr("convexHull")
