"""The loading service: knows which dish goes where, watches all of them and scores the job.

It only reads the poses of the dishes and puts them back. scripts/inline_source.py joins this file and layout.py into the one file an inline module needs."""
import asyncio
import time
from collections import Counter
from typing import ClassVar, Mapping, Sequence, Tuple

import numpy as np
from typing_extensions import Self
from viam.components.generic import Generic as GenericComponent
from viam.proto.app.robot import ComponentConfig
from viam.proto.common import ResourceName
from viam.resource.base import ResourceBase
from viam.resource.easy_resource import EasyResource
from viam.resource.types import Model, ModelFamily
from viam.services.generic import Generic
from viam.utils import ValueTypes, struct_to_dict

import layout as L

SAME_MM, SAME_DEG, REST_S, ALL_RATE, HOT_RATE, HOT, SCORE_RATE = 1., .5, 1., 6., 2., 2, 12.   # what counts as not moving; reads a second (the world answers about 15)
BOWL_AIM = .003                                                        # test_fill puts bowls down this much to the basket side: there is no room the other way
CALL_S = 10.                                                           # longest wait for one answer of the world
OUTCOMES = ("racked", "reversed", "wrong_row", "not_racked", "in_sink", "on_counter", "loose", "broken", "in_transit")
WAITING = ("racked", "on_counter", "in_sink")                           # nothing wrong with these


def lowest(kind, p, R):
    """Height of the lowest point of a dish."""
    q = np.array([v for sec in (L.KINDS[kind]["disc"], *L.KINDS[kind]["rings"]) for v in sec]) / 1e3; nz = R[2, 2]; return float(p[2] + (q[:, 1] * nz - q[:, 0] * np.sqrt(max(0., 1 - nz * nz))).min())


def middle(kind, p, R):
    return p + R[:, 2] * L.KINDS[kind]["H"] / 2


def in_rack(kind, p, R):
    """How a dish stands in the rack: which part of the rack it is in, its place there if it is in line with one, and what is wrong with it."""
    q, m, n = p - L.RACK, middle(kind, p, R) - L.RACK, R[:, 2]; part = "dinner" if m[1] < (L.ROWS["dinner"]["y"] + L.ROWS["side"]["y"]) / 2 else "bowl" if m[0] < L.ROWS["side"]["first"] - .029 else "side"; out = dict(part=part, place=None, faces=True, bad=[])
    if abs(n[2]) > .77:
        out["bad"] = ["bowl stands with its opening up" if n[2] > 0 else "bowl stands with its opening straight down"] if kind == "bowl" else ["lies flat"]; return out
    if kind != "bowl":
        away = n[0] > 0; f = -n if away else n; lean = float(np.degrees(np.arctan2(f[2], -f[0]))); turn = float(np.degrees(np.arctan2(-f[1], -f[0]))); out["faces"] = not away
        if part == "bowl":
            out["bad"] = ["not between two tines"]; return out
        w = L.ROWS[part]; z = w["length"] / 2; at = []
        for y in (w["y"] - w["tine"], w["y"] + w["tine"]):              # which gap does the middle of the plate pass through, at each line of tines, half way up
            x = m[0] - (n[1] * (y - m[1]) + n[2] * (z - m[2])) / (n[0] if abs(n[0]) > 1e-3 else 1e-3); at.append((x - z * np.tan(np.radians(L.TILT)) - w["first"]) / L.PITCH + (.15 if away else -.15))      # a plate stands .13 to .16 of a slot off its middle, on the side it leans to
        i, j = (int(np.clip(round(float(v)), -9, 99)) for v in at)
        if i != j or not 0 <= i < w["n"] or abs(turn) > 40:
            out["bad"] = ["not between the same two tines in front and behind"]; return out
        out["place"] = i
        if part == kind:
            lo, hi = L.LEAN_WRONG[kind] if away else (0., L.LEAN[kind]); up = L.between(kind, float(np.clip(lean, -30, 40)), -1 if away else 1)[0]
            out["bad"] += ["leans towards the basket"] if lean < lo - L.LEAN_TOL else ["leans too far"] if lean > hi + L.LEAN_TOL else []; out["bad"] += ["not down on the wires"] if abs(q[2] - up) > L.UP_TOL else []; out["bad"] += ["turned"] if abs(turn) > L.TURN_TOL else []; out["bad"] += ["not in the middle of its row"] if abs(q[1] - w["y"]) > L.DEPTH_TOL else []
        return out
    down, turn = float(np.degrees(np.arcsin(np.clip(-n[2], -1, 1)))), float(np.degrees(np.arctan2(n[1], n[0]))); c = q + n * L.KINDS[kind]["H"]; u = np.array([0, 0, 1.]) - n * n[2]; low = c - u / np.linalg.norm(u) * L.KINDS[kind]["R"] * L.GROW - [0, L.BOWL_Y, L.R_WIRE]      # lowest point of the rim
    if part == "bowl":
        i = int(np.argmin([abs(low[0] - x) for x in L.BOWL_X])); out["place"] = i; off = low[0] - L.BOWL_X[i]
        out["bad"] += ["opening not tilted down and away from the basket"] if not L.BOWL_DOWN[0] <= down <= L.BOWL_DOWN[1] or abs(turn) > L.BOWL_TURN else []; out["bad"] += ["rim not on the wire behind the stop"] if abs(off) > L.BOWL_X_TOL or abs(low[2]) > L.BOWL_Z_TOL or abs(low[1]) > L.BOWL_Y_TOL else []
    return out


def where(kind, p, R):
    """The place a dish is in: (place, details). The first that fits counts, so there is always exactly one."""
    m, low = middle(kind, p, R), lowest(kind, p, R); q = m - L.RACK; x0, x1, y0, y1 = L.SINK
    if 0 < q[0] < L.ROOM_X and 0 < q[1] < L.ROOM_Y and 0 < q[2] < L.ABOVE_RACK:
        return "rack", in_rack(kind, p, R)
    if x0 < m[0] < x1 and y0 < m[1] < y1 and low < L.COUNTER_Z - .01 and m[2] > L.SINK_Z:
        return "sink", {}
    return ("counter" if low > L.COUNTER_Z - .01 and m[2] < L.COUNTER_Z + .25 and any(a < m[0] < c and b < m[1] < d for a, b, c, d in L.COUNTERS) else "loose"), {}


class Dish:
    """What is known about one dish."""

    def __init__(self, spec):
        self.name, self.kind = spec["name"], spec["kind"]; self.clear()

    def clear(self):
        self.pose, self.anchor, self.since, self.seen, self.broken, self.place, self.info = None, None, 0., 0., False, "moving", {}

    def see(self, p, R, now):
        """Take in one reading. A dish rests when it keeps its pose, within 1 mm and 0.5 degrees, for a second. One reading at the floor is enough to break it."""
        turn = lambda A, B: np.degrees(np.arccos(np.clip((np.trace(A.T @ B) - 1) / 2, -1, 1))); self.pose, self.seen = (p, R), now
        if self.anchor is None or np.linalg.norm(p - self.anchor[0]) * 1e3 > SAME_MM or turn(self.anchor[1], R) > SAME_DEG:
            self.anchor, self.since = (p, R), now
        place, self.info = where(self.kind, p, R); self.place = place if now - self.since >= REST_S else "moving"; self.broken |= lowest(self.kind, p, R) < L.FLOOR_Z

    def spot(self):
        """The place of the rack it stands in, right or wrong."""
        return (self.info["part"], self.info["place"]) if self.place == "rack" and self.info["place"] is not None else None

    def verdict(self, mates):
        """Outcome and reasons. mates: other dishes in the same place of the rack."""
        i = self.info
        if self.broken:
            return "broken", ["was on the floor"]
        if self.place != "rack":
            return {"moving": "in_transit", "sink": "in_sink", "counter": "on_counter"}.get(self.place, "loose"), []
        if i["bad"][:1] and i["bad"][0].startswith(("lies flat", "bowl stands")):
            return "not_racked", i["bad"]
        if i["part"] != self.kind:
            return "wrong_row", [f"stands where a {L.KINDS[i['part']]['label']} belongs"]
        if mates:
            return "not_racked", ["more than one dish in the place", *i["bad"]]
        return ("not_racked", i["bad"]) if i["bad"] else ("racked", []) if i["faces"] else ("reversed", ["eating side away from the basket"])


class Loading(Generic, EasyResource):
    """Commands: plan | status | score | reset | test_fill {"n"}"""
    MODEL: ClassVar[Model] = Model(ModelFamily("example", "loading"), "loading")

    @classmethod
    def validate_config(cls, config: ComponentConfig) -> Tuple[Sequence[str], Sequence[str]]:
        a = struct_to_dict(config.attributes); return [str(a.get("world", "sim-world"))], []

    @classmethod
    def new(cls, config: ComponentConfig, dependencies: Mapping[ResourceName, ResourceBase]) -> Self:
        self = super().new(config, dependencies); a = struct_to_dict(config.attributes); self.setup(dependencies[GenericComponent.get_resource_name(str(a.get("world", "sim-world")))]); self.task = asyncio.ensure_future(self.watch()); return self

    def setup(self, world):
        self.world, self.dishes, self.lock, self.task, self.error, self.turn, self.now = world, [Dish(s) for s in L.stock()], asyncio.Lock(), None, None, 0, time.monotonic

    async def close(self):
        if self.task:
            self.task.cancel()

    # --- talking to the world
    async def ask(self, command):
        """One command, with a time limit and a second try."""
        try:
            return await asyncio.wait_for(self.world.do_command(command), CALL_S)
        except Exception:  # noqa: BLE001
            await asyncio.sleep(.2); return await asyncio.wait_for(self.world.do_command(command), CALL_S)

    async def read(self, dish):
        r = (await self.ask({"command": "get_prop_pose", "prop": dish.name}))["pose"]; dish.see(np.array(r["position"], float), L.rot(r["orientation_wxyz"]), self.now())

    async def round(self, rate):
        for p in self.dishes:
            t = self.now(); await self.read(p); await asyncio.sleep(max(0., 1 / rate - (self.now() - t)))

    async def step(self):
        """One reading: a dish that was moving if one is due, otherwise the next dish in turn."""
        hot, now = [p for p in self.dishes if p.place == "moving" and p.pose is not None], self.now(); due = min(hot, key=lambda p: p.seen, default=None)
        if due and now - due.seen >= max(1 / HOT_RATE, len(hot) / (HOT * HOT_RATE)):
            await self.read(due)
        else:
            self.turn = (self.turn + 1) % len(self.dishes); await self.read(self.dishes[self.turn])

    async def watch(self):
        while True:
            try:
                async with self.lock:
                    await self.step()
                self.error = None; await asyncio.sleep(1 / ALL_RATE)
            except asyncio.CancelledError:
                raise
            except Exception as x:  # noqa: BLE001   the world may still be starting; keep trying
                self.error = f"{type(x).__name__}: {x}"[:200]; await asyncio.sleep(2)

    # --- the job
    def verdicts(self):
        n = Counter(p.spot() for p in self.dishes); return [(p, *p.verdict(p.spot() is not None and n[p.spot()] > 1)) for p in self.dishes]

    def full(self):
        """Places that hold the right dish the right way: {(part, place): name}"""
        return {p.spot(): p.name for p, k, _ in self.verdicts() if k == "racked"}

    def report(self):
        v = self.verdicts(); n = Counter(k for _, k, _ in v); block = [dict(dish=p.name, outcome=k, **({"place": L.places().index(p.spot()) + 1} if p.spot() else {}), **({"reasons": bad} if bad else {})) for p, k, bad in v if k not in WAITING]
        return dict(done=n["racked"] == len(self.dishes), racked=n["racked"], total=len(self.dishes), counts={k: n[k] for k in OUTCOMES}, blocking=block)

    def free(self):
        """Places that nothing stands in or lies over."""
        full = self.full(); names = set(full.values()); lying = [(p.kind, middle(p.kind, *p.pose) - L.RACK) for p in self.dishes if p.name not in names and where(p.kind, *p.pose)[0] == "rack"]
        def clear(kind, i):
            m = middle(kind, *L.seat(kind, i)) - L.RACK; return not any(abs(q[0] - m[0]) < L.KINDS[k]["R"] + .04 and abs(q[1] - m[1]) < L.KINDS[k]["R"] + L.KINDS[kind]["R"] for k, q in lying)
        return [s for s in L.places() if s not in full and clear(*s)]

    async def do_command(self, command, *, timeout=None, **kwargs) -> Mapping[str, ValueTypes]:
        c = dict(command); what = c.get("command")
        if what == "plan":
            f = self.full(); return dict(places=[dict(place=k + 1, row={"dinner": "front", "bowl": "bowls", "side": "back"}[q], takes=L.KINDS[q]["label"], x_mm=round((L.RACK[0] + L.slot_x(q, i)) * 1e3), y_mm=round((L.RACK[1] + (L.BOWL_Y if q == "bowl" else L.ROWS[q]["y"])) * 1e3), holds=f.get((q, i), "")) for k, (q, i) in enumerate(L.places())])
        if what == "status":
            r = self.report(); r.pop("done"); return dict(**r, error=self.error, note="from the last readings; score reads every dish again")
        async with self.lock:
            if what == "score":
                t = self.now(); await self.round(SCORE_RATE); await asyncio.sleep(max(0., REST_S + .1 - (self.now() - t))); await self.round(SCORE_RATE); return self.report()
            if what == "reset":
                await self.ask({"command": "park_props", "props": [p.name for p in self.dishes]}); [p.clear() for p in self.dishes]; return dict(ok=True)
            if what == "test_fill":
                n = c.get("n", len(self.dishes)); n = int(min(max(n, 0), 99)) if isinstance(n, (int, float)) and n == n else 0
                await self.round(SCORE_RATE); await asyncio.sleep(REST_S + .1); await self.round(SCORE_RATE); free, moved = self.free(), []
                for p in [p for p in self.dishes if p.place in ("counter", "sink") and not p.broken][::-1]:      # the last of a kind first: it lies on top
                    s = next((s for s in free if s[0] == p.kind), None)
                    if s and len(moved) < n:
                        a, R = L.seat(*s, up=.001); a = a - [BOWL_AIM, 0, 0] if p.kind == "bowl" else a; await self.ask({"command": "set_prop_pose", "prop": p.name, "position": [round(float(v), 5) for v in a], "orientation_wxyz": [round(float(v), 7) for v in L.quat(R)]}); p.anchor, p.place = None, "moving"; free.remove(s); moved.append(p.name)
                return dict(ok=True, moved=moved)
        return dict(ok=False, reason="unknown command", commands=["plan", "status", "score", "reset", "test_fill"])
