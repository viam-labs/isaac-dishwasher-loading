import asyncio
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "module"), str(ROOT / "scripts")]
import build_config  # noqa: E402
import inline_source  # noqa: E402
import layout as L  # noqa: E402
import loading as S  # noqa: E402

O, FLAT = np.array(L.RACK), np.eye(3)


class World:
    """Stands in for the sim: holds poses, answers the three commands the service uses."""

    def __init__(self):
        self.home = {n: (np.array(p, float), L.rot(q)) for n, (p, q) in build_config.load(1).items()}; self.at = dict(self.home); self.calls, self.fail = [], 0

    async def do_command(self, c, **_):
        self.calls.append(c["command"])
        if self.fail:
            self.fail -= 1; raise RuntimeError("busy")
        if c["command"] == "get_prop_pose":
            p, R = self.at[c["prop"]]; return {"pose": {"position": list(p), "orientation_wxyz": list(L.quat(R))}}
        if c["command"] == "set_prop_pose":
            self.at[c["prop"]] = (np.array(c["position"]), L.rot(c["orientation_wxyz"])); return {}
        if c["command"] == "park_props":
            self.at.update({n: self.home[n] for n in c["props"]}); return {"poses": {}}
        raise AssertionError(c)


@pytest.fixture(params=["file", "bundle"])
def job(request, monkeypatch, tmp_path):
    """The service on a made-up world and clock, once as it is in the repo and once as the joined file."""
    if request.param == "file":
        cls = S.Loading
    else:
        f = tmp_path / "joined.py"; f.write_text(inline_source.bundle('class Joined(Generic, EasyResource):\n    MODEL: ClassVar[Model] = Model(ModelFamily("a", "b"), "c%s")\n' % tmp_path.name.replace("_", "-"))); spec = importlib.util.spec_from_file_location("joined", f); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); cls = m.Joined
    clock = [0.]; j = cls.__new__(cls); j.setup(World()); j.now = lambda: clock[0]

    async def nap(s):
        clock[0] += s
    monkeypatch.setattr(asyncio, "sleep", nap); j.clock = clock; return j


def do(j, what, **kw):
    return asyncio.run(j.do_command({"command": what, **kw}))


def result(j, name, p, R):
    """Outcome and reasons of one dish after it was put somewhere."""
    j.world.at[name] = (np.array(p, float), R); r = do(j, "score"); assert not r["done"]; b = [x for x in r["blocking"] if x["dish"] == name]; return (b[0]["outcome"], b[0].get("reasons", [])) if b else ("fine", [])


def test_start(job):
    r = do(job, "score"); assert not r["done"] and r["racked"] == 4 and r["total"] == 14 and r["blocking"] == [] and r["counts"]["on_counter"] == 9 and r["counts"]["in_sink"] == 1


def test_plan(job):
    do(job, "score"); p = do(job, "plan")["places"]; assert [x["place"] for x in p] == list(range(1, 19)) and sum(bool(x["holds"]) for x in p) == 4 and [x["takes"] for x in p].count("bowl") == 3


def test_fill_then_done_then_reset(job):
    r = do(job, "test_fill"); assert len(r["moved"]) == 10; r = do(job, "score"); assert r["done"] and r["racked"] == 14 and not r["blocking"]
    do(job, "reset"); r = do(job, "score"); assert not r["done"] and r["racked"] == 4


@pytest.mark.parametrize("n,want", ((3, 3), (0, 0), (-2, 0), ("x", 0), (float("nan"), 0), (1e9, 10), (2.7, 2)))
def test_fill_takes_any_number(job, n, want):
    assert len(do(job, "test_fill", n=n)["moved"]) == want


def test_fill_leaves_blocked_places_alone(job):
    """A plate lies flat over the middle of the front row: the slots under it stay empty."""
    job.world.at["dinner_3"] = (O + [.30, .145, .115], FLAT); do(job, "test_fill"); r = do(job, "score"); assert not r["done"]
    for n, (p, R) in job.world.at.items():
        if n.startswith("dinner") and n not in ("dinner_3", *L.RACKED) and p[2] < .5:
            assert abs(p[0] - O[0] - .30) > .15


@pytest.mark.parametrize("name,kind,free", (("dinner_3", "dinner", (0, 1, 2, 5, 6, 7, 8, 9, 10)), ("side_2", "side", (0, 1, 3)), ("bowl_2", "bowl", (0, 2))))
def test_right_in_every_free_place(job, name, kind, free):
    for i in free:
        for lean in (None,) if kind == "bowl" else (0., 8., L.LEAN[kind]):
            assert result(job, name, *L.seat(kind, i, 77., .0005, lean)) == ("fine", []), (i, lean)


@pytest.mark.parametrize("name,kind", (("dinner_3", "dinner"), ("side_2", "side")))
def test_plate_the_wrong_way_round(job, name, kind):
    for lean in (6., 20., 32.):
        h, a, b = L.between(kind, lean, -1); p = O + [L.slot_x(kind, 1 if kind == "side" else 7) + (a + b) / 2, L.ROWS[kind]["y"], h]; assert result(job, name, p, L.on_edge(lean, -1))[0] == "reversed"


@pytest.mark.parametrize("name,kind", (("dinner_3", "dinner"), ("side_2", "side")))
@pytest.mark.parametrize("way", (1, -1))
def test_plate_pressed_against_a_tine_counts_in_its_own_slot(job, name, kind, way):
    lo, hi = (0., L.LEAN[kind]) if way == 1 else L.LEAN_WRONG[kind]; i = 1 if kind == "side" else 7
    for lean in np.linspace(lo, hi, 6):
        h, a, b = L.between(kind, lean, way)
        for x in (a - .0005, b + .0005):
            assert S.in_rack(kind, O + [L.slot_x(kind, i) + x, L.ROWS[kind]["y"], h], L.on_edge(lean, way))["place"] == i, (lean, x)


@pytest.mark.parametrize("name,kind", (("dinner_3", "dinner"), ("side_2", "side")))
def test_plate_that_leans_towards_the_basket(job, name, kind):
    assert result(job, name, *L.seat(kind, 1 if kind == "side" else 7, lean=-10.)) == ("not_racked", ["leans towards the basket"])


def test_wrong_rows(job):
    h, a, b = L.between("side", 10.); assert result(job, "side_2", O + [L.slot_x("dinner", 7) + a, .145, .080], L.on_edge(12.))[0] == "wrong_row"
    assert result(job, "dinner_3", O + [L.slot_x("side", 1) + .03, .385, .12], L.on_edge(10.))[0] == "wrong_row"; assert result(job, "side_3", O + [.10, .400, .10], L.on_edge(20.))[0] == "wrong_row"
    assert result(job, "bowl_2", O + [.25, .15, .09], L.on_edge(L.BOWL_TILT, -1))[0] == "wrong_row"


def test_flat_across_and_off_the_wires(job):
    assert result(job, "dinner_3", O + [.30, .145, .115], FLAT) == ("not_racked", ["lies flat"]); p, R = L.seat("dinner", 7)
    assert result(job, "dinner_3", O + [.27, .145, .125], L.rz(20) @ L.on_edge(0.))[0] == "not_racked"; assert result(job, "dinner_3", p + [0, 0, .008], R) == ("not_racked", ["not down on the wires"])
    assert result(job, "dinner_3", p + [.013, 0, .12], R)[0] == "not_racked"


def test_bowls(job):
    p, R = L.seat("bowl", 2); assert result(job, "bowl_2", O + [.21, .40, .05], FLAT) == ("not_racked", ["bowl stands with its opening up"]); assert result(job, "bowl_2", O + [.21, .40, .09], np.diag([1., -1, -1]))[0] == "not_racked"
    assert result(job, "bowl_2", p + [0, 0, .012], R)[0] == "not_racked"; assert result(job, "bowl_2", p, L.rz(90) @ R)[0] == "not_racked"; assert result(job, "bowl_2", p, L.rz(180) @ R)[0] != "fine"


def test_two_in_one_place(job):
    p, R = L.seat("side", 1); job.world.at["side_2"] = (p, R); got = result(job, "side_3", p + R[:, 2] * .0074, R); assert got[0] == "not_racked" and got[1][0] == "more than one dish in the place"
    p, R = L.seat("bowl", 1); assert result(job, "bowl_2", p + R[:, 2] * .013, R)[0] == "not_racked"


def test_broken_stays_broken(job):
    """One reading at the floor is enough, also while moving, until reset."""
    j = job; j.world.at["dinner_3"] = (np.array([1., -1., .001]), FLAT); d = next(p for p in j.dishes if p.name == "dinner_3"); asyncio.run(j.read(d)); j.world.at["dinner_3"] = L.seat("dinner", 7); r = do(j, "score"); assert r["counts"]["broken"] == 1 and r["blocking"][0]["reasons"] == ["was on the floor"]
    assert "dinner_3" not in do(j, "test_fill")["moved"]; assert not do(j, "score")["done"]; do(j, "reset"); assert do(j, "score")["counts"]["broken"] == 0


def test_other_places(job):
    assert result(job, "dinner_3", (.3, -.60, .16), FLAT)[0] == "loose"; assert result(job, "side_2", O + [-.03, .25, .10], FLAT)[0] == "loose"                       # on the door, on the basket
    assert result(job, "dinner_3", (2.3, -.3, L.COUNTER_Z), FLAT) == ("fine", []); assert result(job, "dinner_3", (2.3, -1., .93), FLAT)[0] == "loose"                  # second counter, range


def test_moving_dish(job):
    j = job; d = j.dishes[2]; asyncio.run(j.read(d)); assert do(j, "status")["counts"]["in_transit"] == 14; do(j, "score"); j.world.at[d.name] = (j.world.at[d.name][0] + [0, 0, .1], FLAT); asyncio.run(j.read(d)); assert do(j, "status")["counts"]["in_transit"] == 1


def test_one_failed_call_is_retried(job):
    job.world.fail = 1; assert do(job, "score")["racked"] == 4


def test_unknown_command(job):
    assert do(job, "fly")["ok"] is False


def test_outcomes_are_the_documented_ones(job):
    assert set(do(job, "score")["counts"]) == set(S.OUTCOMES)
