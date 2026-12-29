#!/usr/bin/env python3
"""Print the machine config. Without arguments it holds placeholders, as in machine.json.
usage: build_config.py [--scene ORG_ID/PACKAGE] [--version V] [--service MODULE_ID:MODEL] [--load 1|2|3] [--compact] [--patch]
--patch prints only the change to sim-world that gives another load, for update_machine_config_item."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import layout as L  # noqa: E402

VIEWS = {"view-kitchen": ((1.55, -2.05, 1.95), (.42, .05, .62), 62), "view-rack": ((.33, -.95, 1.25), (.33, -.29, .27), 48), "view-counter": ((.48, -.42, 1.98), (.48, .30, .88), 66), "view-side": ((-.75, -1.00, .95), (.33, -.28, .30), 45)}


def load(n):
    """Start poses of all dishes: a recorded load on the counter and in the sink, and the four in the rack."""
    d = json.loads((ROOT / "loads.json").read_text())["loads"][str(n)]; return {s["name"]: d[s["name"]] for s in L.stock()}


def config(scene="YOUR_ORG_ID/dishwasher-loading-scene", version="YOUR_VERSION", service="YOUR_NAMESPACE:YOUR_MODULE:loading", n=1):
    name = scene.split("/")[1]; pk = "${packages.archive.%s}" % name; mod = ":".join(service.split(":")[:2]); at = load(n)
    props = [{"name": s["name"], "type": "usd", "usd_path": f"{pk}/{s['kind']}_{s['look']}.usdc", "position": at[s["name"]][0], "orientation_wxyz": at[s["name"]][1], "world_state": False, "ccd": "swept"} for s in L.stock()]
    cams = [{"name": v, "api": "rdk:component:camera", "model": "viam-labs:isaac-sim:camera", "frame": {"parent": "world", "translation": {k: round(q * 1e3, 1) for k, q in zip("xyz", p)}}, "attributes": {"world": "sim-world", "target": list(to), "fov_deg": fov, "width": 1280, "height": 720}} for v, (p, to, fov) in VIEWS.items()]
    world = {"headless": True, "livestream": False, "world_state_store": "", "camera_idle_sec": .5, "real_time": True, "physics_dt": 1 / 120, "rendering_dt": 1 / 15, "usd_stage": f"{pk}/stage.usdc", "props": props}
    return {"modules": [{"type": "registry", "name": "isaac-sim", "module_id": "viam-labs:isaac-sim", "version": "0.0.8", "first_run_timeout": "2h0m0s"}, {"type": "registry", "name": mod.split(":")[1], "module_id": mod, "version": "latest"}],
            "packages": [{"name": name, "package": scene, "type": "archive", "version": version}], "components": [{"name": "sim-world", "api": "rdk:component:generic", "model": "viam-labs:isaac-sim:world", "attributes": world}, *cams],
            "services": [{"name": "loading", "api": "rdk:service:generic", "model": service, "attributes": {"world": "sim-world"}}]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--scene", default="YOUR_ORG_ID/dishwasher-loading-scene"); ap.add_argument("--version", default="YOUR_VERSION"); ap.add_argument("--service", default="YOUR_NAMESPACE:YOUR_MODULE:loading"); ap.add_argument("--load", type=int, choices=(1, 2, 3), default=1); ap.add_argument("--compact", action="store_true"); ap.add_argument("--patch", action="store_true")
    a = ap.parse_args(); c = config(a.scene, a.version, a.service, a.load); c = {"attributes": {"props": c["components"][0]["attributes"]["props"]}} if a.patch else c; print(json.dumps(c, separators=(",", ":")) if a.compact else json.dumps(c, indent=1))
