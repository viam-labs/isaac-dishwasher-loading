import sys
from pathlib import Path

import numpy as np
import pytest
from pxr import Gf, Usd, UsdGeom, UsdPhysics, UsdShade, UsdUtils
from scipy.spatial import ConvexHull

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "assets"), str(ROOT / "scripts")]
import build_assets as B  # noqa: E402
import build_config  # noqa: E402
import layout as L  # noqa: E402

DISHES = [f"{k}_{v}" for k, v in B.FILES]


@pytest.fixture(scope="session")
def scene(tmp_path_factory):
    out = tmp_path_factory.mktemp("scene"); B.build(out); return out


def shapes(st, drawn):
    return [p for p in st.Traverse() if p.IsA(UsdGeom.Gprim) and (UsdGeom.Imageable(p).ComputePurpose() != "guide") == drawn]


def outside(kind):
    """How far points in the dish's frame are outside its collision shape (negative: inside), in metres."""
    eq = [ConvexHull(h).equations for h in L.hulls(kind)]; return lambda q: np.min([(q @ e[:, :3].T + e[:, 3]).max(1) for e in eq], 0)


@pytest.mark.parametrize("name", DISHES)
def test_dish(scene, name):
    """The shipped file holds the collision pieces, mass and settings of the layout, and nothing outside itself."""
    kind = name.split("_")[0]; st = Usd.Stage.Open(str(scene / f"{name}.usdc")); root = st.GetDefaultPrim(); m, c, I = L.mass_props(kind); a = UsdPhysics.MassAPI(root); kids = {p.GetName(): p for p in root.GetChildren()}; get = lambda n: root.GetAttribute(f"physxRigidBody:{n}").Get()
    assert root.HasAPI(UsdPhysics.RigidBodyAPI) and a.GetMassAttr().Get() == pytest.approx(m) and np.allclose(a.GetCenterOfMassAttr().Get(), (0, 0, c), atol=1e-6) and np.allclose(a.GetDiagonalInertiaAttr().Get(), I, rtol=1e-4) and Usd.ModelAPI(root).GetKind() == "component"
    assert get("sleepThreshold") == 0 and get("stabilizationThreshold") == 0 and get("angularDamping") == pytest.approx(L.ANGULAR_DAMPING) and get("maxDepenetrationVelocity") == .5 and get("maxLinearVelocity") == 6
    want = L.hulls(kind); assert sum(n.startswith("piece_") for n in kids) == len(want)
    for i, h in enumerate(want):
        p = kids[f"piece_{i:02d}"]; v = np.array(p.GetAttribute("points").Get()); assert np.allclose(v.min(0), h.min(0), atol=1e-6) and np.allclose(v.max(0), h.max(0), atol=1e-6) and ConvexHull(v).volume == pytest.approx(ConvexHull(h).volume, rel=1e-4)
        f = UsdPhysics.MaterialAPI(UsdShade.MaterialBindingAPI(p).ComputeBoundMaterial("physics")[0].GetPrim()); assert p.HasAPI(UsdPhysics.CollisionAPI) and f.GetPath().HasPrefix(root.GetPath()) and f.GetStaticFrictionAttr().Get() == pytest.approx(L.GLAZE)
    assert all(t.HasPrefix(root.GetPath()) for p in st.Traverse() for r in p.GetRelationships() for t in r.GetTargets())


@pytest.mark.parametrize("name", DISHES)
def test_drawn_dish_matches_collision(scene, name):
    kind = name.split("_")[0]; st = Usd.Stage.Open(str(scene / f"{name}.usdc")); P = np.concatenate([np.array(p.GetAttribute("points").Get()) for p in shapes(st, True)]); assert outside(kind)(P).max() < .0015
    H = np.concatenate(L.hulls(kind)); assert np.abs(P.min(0) - H.min(0)).max() < .002 and np.abs(P.max(0) - H.max(0)).max() < .002


def test_nothing_missing(scene):
    for f in scene.glob("*.usdc"):
        _, assets, missing = UsdUtils.ComputeAllDependencies(str(f)); assert not missing and all(Path(a).is_relative_to(scene) for a in assets)


def test_faces_point_out(scene):
    """Stored normals agree with the direction of the faces."""
    for f in scene.glob("*.usdc"):
        st = Usd.Stage.Open(str(f))
        for p in shapes(st, True):
            P, N, C, I = (np.array(p.GetAttribute(k).Get()) for k in ("points", "normals", "faceVertexCounts", "faceVertexIndices")); s = np.concatenate([[0], np.cumsum(C)[:-1]]); a, b, c = P[I[s]], P[I[s + 1]], P[I[s + 2]]; g = np.cross(b - a, c - a); k = np.linalg.norm(g, axis=1) > 1e-10
            assert (np.einsum("ij,ij->i", g, N[I[s]])[k] > 0).mean() > .995, (f.name, p.GetPath())


def test_dish_faces_look_the_right_way(scene):
    """The picture of the used side is seen from above, the foot from below."""
    for name in DISHES:
        st = Usd.Stage.Open(str(scene / f"{name}.usdc")); found = 0
        for p in shapes(st, True):
            n = np.array(p.GetAttribute("normals").Get()).mean(0)[2]; look = p.GetName()
            if "food" in look:
                assert n > .3, (name, look); found += 1
        assert found == 1, (name, [p.GetName() for p in shapes(st, True)])


def fixed(scene):
    """Fixed boxes as transforms; rack bars as end points in the world."""
    st = Usd.Stage.Open(str(scene / "stage.usdc")); cache = UsdGeom.XformCache(); m = lambda p: np.array(cache.GetLocalToWorldTransform(p)); all_ = shapes(st, False); bars = []
    for p in all_:
        if p.IsA(UsdGeom.Capsule):
            M = m(p); h = p.GetAttribute("height").Get() / 2; bars.append(((np.array([0, 0, -h, 1]) @ M)[:3], (np.array([0, 0, h, 1]) @ M)[:3]))
    return [m(p) for p in all_ if p.IsA(UsdGeom.Cube)], bars


def test_rack_bars_are_the_layout(scene):
    bars = fixed(scene)[1]; want = L.wires(); assert len(bars) == len(want)
    for (a, b), (c, d) in zip(bars, want):
        c, d = np.add(c, L.RACK), np.add(d, L.RACK); assert min(max(np.linalg.norm(a - c), np.linalg.norm(b - d)), max(np.linalg.norm(a - d), np.linalg.norm(b - c))) < 1e-5


def deepest(q, boxes):
    """Largest depth in metres of any point inside any box."""
    h = np.column_stack([q, np.ones(len(q))]); return max(((.5 - np.abs((h @ np.linalg.inv(M))[:, :3])) * np.linalg.norm(M[:3, :3], axis=1)).min(1).max() for M in boxes)


@pytest.mark.parametrize("n", (1, 2, 3))
def test_dishes_start_clear(scene, n):
    boxes, _ = fixed(scene)
    for name, (p, q) in build_config.load(n).items():
        v = np.concatenate(L.hulls(name.split("_")[0])) @ L.rot(q).T + p; assert deepest(v, boxes) < 1e-3, name


def test_every_place_is_clear_of_the_machine(scene):
    """No box of the kitchen or the dishwasher reaches into a dish at its place."""
    boxes, _ = fixed(scene)
    for kind, i in L.places():
        for lean in (None,) if kind == "bowl" else (0., L.LEAN[kind]):
            p, R = L.seat(kind, i, lean=lean); assert deepest(np.concatenate(L.hulls(kind)) @ R.T + p, boxes) < 1e-3, (kind, i, lean)


def test_way_into_the_rack_is_open(scene):
    """Nothing fixed hangs over the rack or the worktop beside it, up to 0.45 m above the worktop."""
    boxes, _ = fixed(scene); x, y, z = np.meshgrid(np.linspace(.02, .58, 15), np.linspace(-.70, -.02, 15), np.linspace(.40, 1.35, 20)); assert deepest(np.stack([x, y, z], -1).reshape(-1, 3), boxes) < 0


def test_lights(scene):
    """Every light is on, and each side light points into the room."""
    st = Usd.Stage.Open(str(scene / "stage.usdc")); cache = UsdGeom.XformCache(); want = {"up": (0, 0, 1), "window": (0, -1, 0), "south": (0, 1, 0), "west": (1, 0, 0)}; lights = [p for p in st.Traverse() if p.GetTypeName() == "RectLight"]; assert len(lights) == 11
    for p in lights:
        assert UsdGeom.Imageable(p).ComputeVisibility() != "invisible"; ray = -np.array(cache.GetLocalToWorldTransform(p))[2, :3]; assert ray @ np.array(want.get(p.GetName(), (0, 0, -1))) > .9, (p.GetName(), ray)


def test_a_dish_lying_at_an_angle_is_measured_exactly(scene):
    st = Usd.Stage.CreateInMemory(); x = UsdGeom.Xform.Define(st, "/World/p"); x.GetPrim().GetReferences().AddReference(str(scene / "dinner_a.usdc")); x.ClearXformOpOrder(); x.AddOrientOp().Set(Gf.Quatf(*[float(v) for v in L.quat(L.rz(37) @ L.on_edge(20))]))
    b = UsdGeom.BBoxCache(0, ["default", "render"]).ComputeUntransformedBound(x.GetPrim()).ComputeAlignedRange().GetSize(); assert abs(b[0] - 2 * L.KINDS["dinner"]["R"]) < 3e-3 and b[2] < .04
