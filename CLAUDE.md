# CLAUDE.md

Guidance for a Claude session that sets this kitchen up in the Viam sim sandbox. Read README.md for the task.

## The task, short

Ten dirty dishes go from the worktop and the sink into the pulled-out lower rack of a dishwasher, beside the four that
are in it: dinner plates in the front row, side plates back right, bowls back left. The eating side of a plate faces the
cutlery basket, bowls open away from it, one dish to a place. A dish that was on the floor counts as broken. The
`loading` service scores the job; `done` is true when all 14 dishes stand right.

## Set it up (Viam MCP tools)

You need a Viam organization and location, the Viam MCP server and [`uv`](https://docs.astral.sh/uv/). Work in the
root of this repository and prepare the tools first:

```sh
uv venv --python 3.13 && uv pip install -r requirements.txt
```

1. **Machine.** `create_machine` in a location of your organization. Note the machine id.
2. **Scene File** `dishwasher-loading-scene`, version `0.0.1`. Use the public copy in the organization
   simulation-assets, `5abeed3c-7781-4841-997c-21dacf8f9837/dishwasher-loading-scene`. If it cannot be found, or to
   change the scene, build your own:
   ```sh
   .venv/bin/python assets/build_assets.py     # about 5 s
   .venv/bin/python scripts/pack_scene.py      # writes dist/dishwasher-loading-scene.tar.gz
   ```
   Upload it as a package of type `archive`: `begin_package_upload` with the exact size, PUT the file to the returned
   URL with the returned headers, then `finalize_package_upload`. Any package
   name will do: `--scene` in step 4 sets it.
3. **Inline module.** `create_machine_inline_module` with the name `dishwasher-loading` and the API
   `rdk:service:generic`, in Python. Note the returned module id (`namespace:name-xxxxxx`) and the model. Read the
   generated source (`read_inline_module_code`) and save two lines of it as `template.py`: the `class` line and the
   `MODEL:` line, without the line numbers but with their indentation. Note `version` (not `latest_version` or
   `module_version`); step 6 needs it.
4. **Config.** Generate it with your ids and put it on the machine:
   ```sh
   .venv/bin/python scripts/build_config.py --compact --scene ORG_ID/dishwasher-loading-scene --version 0.0.1 \
       --service NAMESPACE:MODULE_NAME:MODEL_NAME > my-machine.json
   ```
   `ORG_ID` is the organization that holds the File. `--service` is the whole model triple, for example
   `my-org:dishwasher-loading-1a2b3c:dishwasher-loading`. `--load 2` or `--load 3` gives another load. Set the config with
   `set_machine_config` (it replaces the whole config and needs the part's `revision` from `read_machine_config`, the
   one that is a time). For a Claude session that costs many tokens: the config is about 5 KB, and both tools return
   it twice. It is cheaper to have a person paste the file into the JSON view of the Viam app. The new config also
   replaces the service and the reload setting that step 3 added, so the module does not start until step 6.
5. **Start** with `start_simulation` and wait until `sim-world` answers `{"command": "status"}` with
   `booted: true`: one to two minutes. Before that the call fails with "no resource named sim-world". `loading` does
   not start yet; errors about it in the logs ("not registered", "config validation", "error adding modules") are
   normal until step 6. Always harmless: lines about downloading Python at error level, CUDA error 36, a failed
   `nvidia-smi`, a missing `scaling_governor`, "Unable to create PeerConnection with module", a Warp line about
   `cuDeviceGetUuid` and "commands are shadowed" from uv.
6. **Service source.** With the machine running, save the source with `update_inline_module_code`, passing the version
   from step 3 as `base_version` **and the machine id**. The machine id deploys it; without it nothing starts. The
   source is about 24 KB and is sent whole. `loading` is ready in under a minute: `{"command": "status"}` answers.
   ```sh
   .venv/bin/python scripts/inline_source.py template.py > service.py
   ```
   Saving also adds two reload settings to the module's entry in the config, which changes the config's revision.
7. **Check** now, and after every later boot. `booted: true` is not enough: a known start-up fault of the module
   can leave a component unbuilt. Search `read_machine_logs` for `StreamTerminatedError` and check that every
   component, and the service `loading`, is ready (`read_machine_status`). If one is not, stop and start the simulation.
   The log search covers a day, so look only at lines since this start.

### Choose another load

1. `stop_simulation`, and wait until `read_simulation` says `terminated`.
2. Print the change for that load, with the same `--scene` as in step 4 (about 3 KB; it holds the dishes only, not the cameras):
   ```sh
   .venv/bin/python scripts/build_config.py --compact --patch --load 2 --scene THE_SCENE_FROM_STEP_4
   ```
   Pass it as `patch` to `update_machine_config_item`, with the name `sim-world`.
3. `start_simulation` and do step 7 again. The service comes back by itself.

### Change the whole config later

If you set the whole config again with `set_machine_config`, the module does not start by itself after the next boot
("no resource named loading"). Save the source once more with a small change, for example a word added at the end of
the line that starts with `# uses:`. `grep -n '^# uses' service.py` gives its number. Use `edit_inline_module_code`
with the machine id and, as `base_version`, the version that your last save returned.

## Check that it works

Commands go to `loading` with `run_docommand`; pictures come from `read_machine_api`, method `GetImages`, on the camera.

| Step | Expect |
|---|---|
| `{"command": "score"}` | load 1: 4 `racked`, 9 `on_counter`, 1 `in_sink`; load 2: 4, 8 and 2; load 3: 4, 9 and 1. `done` false, nothing blocking |
| camera `view-counter` | stacks of dishes on the worktop left of the sink |
| `{"command": "test_fill"}`, then `score` | 10 moved; 14 `racked`, `done` true |
| camera `view-rack` | a row of dinner plates in front, three bowls and four side plates behind, all leaning away from the basket |
| `{"command": "reset"}`, then `score` | as in the first row |

`test_fill` is a helper for checks: it sets dishes down by pose. If a dish ends up wrong, `reset` and fill again.

The first picture after a boot can fail with "no frame available yet" or look blurred. Read it again.

The simulation is billed while it runs: `stop_simulation` when you are finished, and `read_simulation`
should then say `terminated`. It may also stop by itself after a long time without anything moving.

To use the kitchen again, `start_simulation` is enough: as long as the config was not set again, `loading` comes back
by itself. Do step 7 again after it.

## Working on this repository

- `layout.py` holds every size, place and tolerance. Assets, config, service and tests read it.
- `loads.json` holds the three loads. They were recorded in the sandbox: the dishes were stacked one by one from 5 mm above
  and their poses read once they lay still. Changing the shape of a dish or the friction means recording them again.
- `machine.json` is generated with placeholders: `scripts/build_config.py > machine.json`. Do not edit it by hand.
- Changing the shape of a dish, the pitch, tilt or friction of the rack changes how dishes seat. That has to be measured again in the sandbox.
- Tests: `.venv/bin/python -m pytest -q`, no simulator needed.
- Do not add third-party meshes or textures unless they may be passed on; list them in NOTICE.md.
