# Sandbox test

Module `viam-labs:isaac-sim` 0.0.8 in the Viam sim sandbox, 29 December 2026. 120 Hz physics, 15 Hz rendering. The dishes
were moved by test equipment or by setting their pose. The rows about lowering, dropping and pressing used the rack and
dishes of the scene without the kitchen. In the rows about lowering, a try counts as right only if the dishes beside it
also still stand right; 9 tries with bowls are left out, since a bowl beside the place had already tipped over before the
start. During some of the tests a second simulation ran in the same organization, each on a machine of
its own.

| Test | Result |
|---|---|
| All three loads at rest, 10, 5 and 5 minutes | largest movement 0.13 mm |
| The same with a friction of 0.15 and 0.40 on the dishes, first load, 10 minutes | no measurable movement |
| All 14 dishes in the rack, 10 minutes | largest movement 0.01 mm |
| Taken off the stacks from the top, first load | 10 of 10 came free; the next dish moved 0.08 mm at most |
| Let go after hanging still, plates and bowls | 15 of 15 fell |
| Plates slid in along their own plane, side plates at 19 and 15 degrees, dinner plates at 15, one or two plates beside them | 60 of 60 right |
| The same, 5 mm to the side, 8 mm in depth, 3 degrees turned, or with a friction of 0.25 or 0.50 on the wires | 70 of 70 right |
| Largest movement of a plate beside them, both rows above | 0.54 mm |
| Side plates lowered along the tines (10 degrees) while leaning 10 or 15 degrees, plates beside them, a fifth of them with a friction of 0.50 | 38 of 50 right: they catch on the plate beside them or tip it over |
| Side plates lowered the same way while leaning 19 degrees | 0 of 25 right |
| Dinner plates lowered the same way | 50 of 50 right |
| Bowls 1 mm to the basket side in each of the three places, the others full; middle one also 5 mm in depth and with other friction | 50 of 50 right |
| Middle bowl, from the place itself to 2 mm to the basket side | 29 of 29 right |
| All bowls 3 mm; middle bowl 4 and 6 mm, and 8 mm to the basket side | 27 of 28; 14 of 19; 2 of 8 right: they push the bowl beside them |
| Middle bowl 3 mm to the basket side and 5 mm in depth at once | 3 of 9 right |
| Middle bowl, 2 mm too far from the basket; 12 and 16 mm to the basket side | 0 of 5; 0 of 10 |
| Middle bowl 4 degrees too flat, both neighbours in place | 0 of 25: it jams |
| Plates the wrong way round | 10 of 10 `reversed` |
| Two plates in one slot, flat, across the slots, in the wrong row, bowl with its opening up or turned by 90 degrees | all refused, with the right reason |
| Dropped from 0.3 and 0.6 m, flat, on edge, onto the tines and onto the side of the rack | none passed through a wire; overlap with a wire 0.6 mm at most, measured on the round shape of the dish |
| A bowl held flat and pressed down between two others, 38 times | nothing left the room; a bowl pushed out of the rack ends on the open door or the floor |
| Back to the start with `reset`: 5 times with 9 dishes thrown about, and one world reset | every dish within 0.05 mm; the world reset checked by `score` only |
| Speed at rest: stacks / full rack | factor 1.001 / 1.001, physics 30 / 22 ms of a 66.7 ms loop |
| Full activity, stacks: one camera at 2 Hz, 12 pose reads a second, a plate carried about without pause | factor 0.98, lowest 5 s 0.957, physics 52 ms |
| Full activity, full rack, nothing carried | factor 1.00, lowest 5 s 0.99, physics 37 ms |
| `reset` and `test_fill` in quick turns | 30 of 30 `done`. `test_fill` sets bowls down 3 mm to the basket side |

## Setup test

A fresh session set the kitchen up from CLAUDE.md alone, on a new machine in the organization simulation-assets, with
nothing but the contents of this repository. The scene came from a private copy of the archive. After the changes that
came out of it, the same session checked the service again on the same machine. One line that decides the slot of a plate
changed after that; fills, a plate the wrong way round and a start were repeated with it, not the other rows.

| Test | Result |
|---|---|
| Checks in CLAUDE.md, load 1 | all as described |
| Loads 2 and 3 | 4 `racked`, 8 `on_counter` and 2 `in_sink`; 4, 9 and 1; `done` after `test_fill` |
| `reset`, `test_fill` and `score` | 13 of 13 `done`; 4 of 4 after the last change of the service |
| One dish put wrong on purpose | `reversed`, `wrong_row`, `not_racked` (flat, opening up, two in one slot) and `broken` each reported as such; a bowl from the floor set in its place stays `broken` until `reset` |
| 8 dishes read before and after 10 minutes at rest | largest movement 0.007 mm |
| Speed at rest, and with one camera read a few times | factor 1.001 both times |
| Another load by the short way, and plain stop and start | `loading` comes back by itself |
| Ten starts | every component ready, no `StreamTerminatedError` |
