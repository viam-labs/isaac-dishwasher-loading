import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import build_config  # noqa: E402
import layout as L  # noqa: E402

O = np.array(L.RACK)


def surface(kind, turns=1440):
    """Points on the round shape of a dish."""
    p = []
    for sec in (L.KINDS[kind]["disc"], *L.KINDS[kind]["rings"]):
        q = np.array(sec, float)
        for a, b in zip(q, np.roll(q, -1, 0)):
            p.append(a + (b - a) * np.linspace(0, 1, max(2, int(np.hypot(*(b - a)))))[:, None])
    p = np.concatenate(p) / 1e3; a = np.arange(turns) * 2 * np.pi / turns; return np.stack([p[:, :1] * np.cos(a), p[:, :1] * np.sin(a), np.repeat(p[:, 1:], turns, 1)], -1).reshape(-1, 3)


def depths(q, bars):
    """How deep points reach into round bars, in mm; negative: free by that much."""
    out = []
    for a, b in bars:
        d = b - a; t = np.clip((q - a) @ d / (d @ d), 0, 1); out.append(float((L.R_WIRE - np.linalg.norm(q - a - t[:, None] * d, axis=1)).max() * 1e3))
    return np.array(out)


@pytest.mark.parametrize("kind,i", L.places())
def test_every_place_holds_its_dish(kind, i):
    """At rest a dish touches its wires, goes through none, and stays inside the rack and off the basket."""
    q = surface(kind)
    for lean in ((None,) if kind == "bowl" else (0., L.LEAN[kind] / 2, L.LEAN[kind] - .5)):
        p, R = L.seat(kind, i, lean=lean); w = q @ R.T + p - O; d = depths(w, L.wires()); assert -.1 < d.max() < .1, (lean, d.max()); low = w[w[:, 2] < L.SIDE_TOP]
        assert low[:, 0].min() > .004 and low[:, 0].max() < L.ROOM_X - .004 and w[:, 1].min() > .008 and w[:, 1].max() < L.ROOM_Y - .008 and w[:, 0].max() < L.ROOM_X


def gap(a, b):
    """Smallest free distance along x between two dishes, as seen on a grid across the rack; None if they pass each other. The grid makes it look up to about 2 mm smaller than it is."""
    m = {}
    for k, q in enumerate((a, b)):
        for y, z, x in zip(*np.round(q[:, 1:] / .004).astype(int).T, q[:, 0]):
            e = m.setdefault((y, z), [[9., -9.], [9., -9.]])[k]; e[0] = min(e[0], x); e[1] = max(e[1], x)
    g = [e[1][0] - e[0][1] for e in m.values() if e[0][0] < 9 and e[1][0] < 9]; return min(g) if g else None


def axial(a, b):
    """The same along the axis of the bowls: from the foot of the next one to the rim plane of this one."""
    n = L.seat("bowl", 0)[1][:, 2]; return float((b @ n).min() - (a @ n).max())


@pytest.mark.parametrize("kind,least", (("dinner", .006), ("side", .006), ("bowl", .0025)))
def test_neighbours_do_not_touch(kind, least):
    q = surface(kind, 240); a, b = (q @ R.T + p for p, R in (L.seat(kind, 0), L.seat(kind, 1))); assert (gap(a, b) if kind != "bowl" else axial(a, b)) > least


def test_bowls_and_side_plates_do_not_touch():
    p, R = L.seat("bowl", 2); b = surface("bowl", 240) @ R.T + p; p, R = L.seat("side", 0, lean=0.); g = gap(b, surface("side", 240) @ R.T + p); assert g is None or g > .002


def test_rows_do_not_touch():
    """Front and back row leave room between them, whatever the lean."""
    y = [(surface(k) @ L.seat(k, 0)[1].T + L.seat(k, 0)[0])[:, 1] for k in ("dinner", "side")]; assert y[1].min() - y[0].max() > .010


@pytest.mark.parametrize("kind", ("dinner", "side"))
def test_lean_limits(kind):
    """The limits used for the score are the ones the tines give."""
    room = lambda l, way: (lambda s: s[2] >= s[1])(L.between(kind, l, way)); back = [l for l in np.arange(-30, 40.1, .5) if room(l, 1)]; wrong = [l for l in np.arange(-30, 40.1, .5) if room(l, -1)]
    assert back[-1] == L.LEAN[kind] and (wrong[0], wrong[-1]) == L.LEAN_WRONG[kind]


@pytest.mark.parametrize("kind", L.KINDS)
def test_stacked_dishes_stand_on_their_feet(kind):
    """In a stack of one kind only foot and floor touch: at any turn the collision shapes of the rims leave a gap."""
    d = L.KINDS[kind]; up = d["disc"][-1][1] / 1e3
    worst = (np.array([[r, z] for sec in d["rings"] for r, z in sec]) / 1e3)                        # corner radii vary by GROW and by its cosine
    lo, hi = L.GROW * np.cos(np.pi / L.SIDES), L.GROW
    for sec in d["rings"]:
        s = np.array(sec, float) / 1e3; n = len(s) - 2 if len(s) == 5 else 2; under, over = s[:n], s[n:][::-1]
        for r in np.linspace(under[0, 0] + .001, under[-1, 0] - .001, 60):
            below = np.interp(r / hi, over[:, 0], over[:, 1]) if r / hi <= over[-1, 0] else None; above = up + np.interp(r / hi, under[:, 0], under[:, 1]); below = np.interp(r / lo, over[:, 0], over[:, 1]) if below is not None and r / lo <= over[-1, 0] else below
            assert below is None or above - below > 0, (kind, r, above - below)
    assert len(worst)


def test_loads():
    d = json.loads((ROOT / "loads.json").read_text())["loads"]; assert set(d) == {"1", "2", "3"}
    for k in d:
        at = build_config.load(k); assert set(at) == {s["name"] for s in L.stock()}


def test_config():
    c = build_config.config("org/dishwasher-loading-scene", "1.2.3", "me:mod:loading", 2); w = c["components"][0]["attributes"]; assert len(w["props"]) == 14 and all(p["ccd"] == "swept" and p["world_state"] is False for p in w["props"])
    assert c["packages"][0]["version"] == "1.2.3" and "${packages.archive.dishwasher-loading-scene}/stage.usdc" == w["usd_stage"] and c["services"][0]["model"] == "me:mod:loading"


def test_machine_json_is_the_script_output():
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_config.py")], capture_output=True, text=True, check=True).stdout; assert out == (ROOT / "machine.json").read_text()
