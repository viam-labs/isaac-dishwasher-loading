# Dishwasher loading

A simulated kitchen for the [`viam-labs:isaac-sim`](https://app.viam.com/module/viam-labs/isaac-sim) module. Dirty
plates and bowls stand in small stacks by the sink and have to go into the pulled-out lower rack of a dishwasher, each
between its own tines.

![The kitchen: stacks by the sink, the dishwasher open with its lower rack pulled out](docs/img/kitchen.jpg)

## The task

There are 14 dishes: 7 dinner plates, 4 side plates and 3 bowls. Two dinner plates, one side plate and one bowl are in
the rack already and show the pattern. The other 10 are on the worktop, and in some loads in the sink.

1. Take a dish off its stack or out of the sink.
2. Put it into a free place of its own part of the rack:
   - **Dinner plates** stand on edge in the front row, 11 slots.
   - **Side plates** stand on edge in the back row on the right, 4 slots.
   - **Bowls** lean in the back row on the left, 3 places, with the opening tilted down.
3. The **eating side of a plate faces the cutlery basket** on the left. Let go, a plate leans back a little, away from
   the basket. Bowls open away from the basket.

**Done:** all 14 dishes stand in the right part of the rack, the right way round, one to a place, and none was ever on
the floor. `score` returns this as one `done` value.

What makes it hard: the dishes are thin, and lie nested in each other. A plate has to be turned from flat to upright and
its 5 mm rim lowered between two rows of tines 32 mm apart, without touching the plates beside it.

![The lower rack: tines, cutlery basket, four dishes in place](docs/img/rack.jpg)

![The stacks on the worktop and the sink](docs/img/counter.jpg)

![All 14 dishes in the rack](docs/img/rack-filled.jpg)

## What is in the scene

- **14 dishes** that move. Everything else is fixed.
- **The dishwasher** with its door open and its lower rack pulled out. The rack has 18 places: 11 dinner plates, 3 bowls
  and 4 side plates, so 4 slots stay empty. Door and racks do not move.
- **Three different loads.** `scripts/build_config.py --load 1`, `2` or `3` chooses one when the machine is configured.
- **Surroundings:** a kitchen with sink, range, fridge, cabinets, window and table. The glasses in the upper rack and in
  the cabinet and the cutlery are scenery.

| Size | Value | |
|---|---|---|
| Dinner plate, diameter / height / mass | 270 / 25 mm / 0.69 kg | estimated |
| Side plate | 200 / 20 mm / 0.34 kg | estimated |
| Bowl | 150 / 64 mm / 0.32 kg | estimated |
| Slot to slot, plates / bowls | 32 / 79 mm | estimated |
| Wires and tines | 4 mm thick, tines tilted 10 degrees away from the basket | estimated |
| Worktop / rack wires above the floor | 0.90 / 0.22 m | estimated |
| Friction, glaze on glaze / glaze on coated wire | 0.25 / 0.35 | estimated |

The rack is our own design. The sizes are estimates from public footage of this kind of work. Every size is in
[`layout.py`](layout.py).

**Tolerance of the places,** measured in the sandbox with a dish lowered into its place, let go 5 mm above its seat, and
other dishes already beside it. A try counts only if the dish ends in the place aimed at and the others still stand right.

- **Slide plates in along their own plane,** at the lean of the plates already there: about 19 degrees for side plates, 15
  for dinner plates. 130 of 130 came to rest right and the plates beside them moved 0.6 mm at most. That includes 5 mm to
  the side, 8 mm in depth or 3 degrees turned, one at a time.
- **Do not lower side plates straight along the tines** (10 degrees) beside another plate. The plate beside leans into the
  way, with about 1 mm of room: 38 of 50 came to rest right, and none of 25 that leaned 19 degrees while they went down
  that way. Dinner plates have more room there: 50 of 50.
- **Lower bowls at 32 degrees, on the place or up to 2 mm to the basket side:** 79 of 79 came to rest right. 2 mm too far
  from the basket, the rim lands on the tines. From 3 mm to the basket side on, the bowl can push the one beside it: 2 of 8
  were right at 8 mm, and from 12 mm on it misses its place. One that is 4 degrees too flat jams between its neighbours.
- A plate let go too straight can stay leaning on its front, towards the basket. That does not count, since it blocks the
  next slot. A light push puts it right.

## The `loading` service

| Command | Does |
|---|---|
| `{"command": "plan"}` | the 18 places: row, kind, position in the world, dish in it |
| `{"command": "status"}` | counts from the last readings |
| `{"command": "score"}` | reads every dish twice, about 3 s, and returns the result with `done` and whatever blocks it |
| `{"command": "reset"}` | puts all dishes back where they started |
| `{"command": "test_fill"}` | test helper: puts the dishes that are left into free places; `"n": 5` moves only that many |

A dish is judged when it rests: the same pose, within 1 mm and 0.5 degrees, for a second.

| Outcome | Rule | Blocks `done` |
|---|---|---|
| `racked` | in a place of its own kind, alone, the right way round, down on the wires, leaning back between its tines, never on the floor. How it is rolled does not matter | |
| `on_counter`, `in_sink` | waiting | not finished |
| `reversed` | plate in a right slot, eating side away from the basket | yes |
| `wrong_row` | in a part of the rack for another kind | yes |
| `not_racked` | in the rack in any other way: flat, across the slots, not fully down, leaning on its front, two in one place, bowl with its opening up. The reasons are listed | yes |
| `broken` | was seen on the floor, until `reset` | yes |
| `loose` | at rest anywhere else | yes |
| `in_transit` | not at rest | yes |

The dishes are called `dinner_1` to `dinner_7`, `side_1` to `side_4` and `bowl_1` to `bowl_3`; `dinner_1`, `dinner_2`,
`side_1` and `bowl_1` start in the rack. Their poses come from `sim-world`
(`{"command": "get_prop_pose", "prop": "dinner_3"}`; its other commands are in the module's own documentation). The
origin of a dish is the middle of its foot, and its z axis points out of the eating side or the opening. The cameras
`view-*` give fixed views of the kitchen.

## Run it

[CLAUDE.md](CLAUDE.md) has the steps for the Viam sim sandbox. In short: create a machine, use the scene File, create
one inline module from `module/loading.py` and `layout.py`, set the generated config and start the simulation.

## Limits

- **Only poses are judged.** A dish that is held still in a right pose counts as `racked`, up to 4 mm above the wires.
- **Speed limit:** dishes move at 6 m/s at most, so that a dish that gets squeezed hard is not thrown away.
- **Speed:** real time at rest, and 0.98 of real time with one camera in use and a plate carried about (lowest 5 seconds 0.957).
  There is little to spare: more cameras or more moving components can make it slower. See
  [the sandbox test](docs/sandbox-test.md).
- **Dishes do not break.** A dish on the floor counts as broken, and stays so until `reset`. One picked up again within
  3 to 10 seconds may go unnoticed; the more dishes move, the longer it takes. A restart of the service forgets it; use `reset` after one.
- **The food is a picture.** It does not smear or come off, and the sink holds no water.
- **Door and racks are fixed,** and the upper rack is pushed in.
- **Collision shapes are 24-sided** in place of round, within 1.2 mm of the drawn dish. Dishes are solid at the foot.
- **Some detail is drawn only** and has no collision shape: cutlery, wheels, handles, the single wires of the rack
  sides. The rack sides and the basket are solid boxes, and so are the cabinets.
- **One command per loop:** the world runs at 120 Hz physics and 15 Hz rendering and answers about 15 commands a second.
  The service uses 6 of them, and 12 while it scores.
- **The dishes never fall asleep** in the physics engine (`sleepThreshold` 0), since one held still could otherwise hang
  in the air when it is let go.

## Assets and licence

Apache License 2.0. All geometry and textures are made by the code in `assets/`; no third-party models or textures are
used. See [NOTICE.md](NOTICE.md).
