# peninsula-split-render-20261122

Task: owner report — rendering corruption on The Peninsula (MEDLY) in the
web build (green terrain bands over the road, full-screen curtains, ~3.1 mi).

Baseline: 20fb4c0 (clean tracked tree; no live sessions or claims found).

Owned/changed files:

- `src/course.hpp`, `src/course.cpp` — `RouteSample::window_countdown`,
  `window_threshold`; `window_threshold()` (0x00453b60 arithmetic).
- `src/course_scene.hpp`, `src/course_scene.cpp` — 0x00454890 for all
  two-half slices, 0x0043be80 mode 0 / 0x0043bb30 gap, 0x00443d70 cull and
  collapse; `other_road_limit_` (0x004734a0).
- `src/terrain_panels.hpp`, `src/terrain_panels.cpp` — join at height 0 when
  the countdown is 0.
- `src/track_ring.hpp` — `TrackRing::window_threshold()` accessor.
- `tests/course_scene_test.cpp` — MEDLY split regression, ring threshold
  equality on all five courses.
- `docs/PROGRESS.md`, `docs/VERIFICATION.md`, `docs/REVERSE_ENGINEERING.md`.

## Cause

`40829db` made a split record the real opposite branch as the second road
(previously both halves were the same branch). The scene had only ever been
exercised with merge windows, so at MEDLY's split (sample 1046):

1. the facing hills of each half were drawn across the other road;
2. the far half kept projecting at separations up to ~44,600 units, wrapping
   its Q16 screen coordinates (full-screen green curtains);
3. one sample before the second road is dropped, a route on half 1 paired
   the far-away half 0 with the single road (black block, terrain band).

## Evidence

- Reproduced with the live game: `rr-game --course 4 --autopilot --ticks
  8600..9150` screenshots (samples 1108–1125 curtains), and with a scene
  probe on `make_route(MEDLY, b)` samples 1040–1139 for both branches.
- Pre-split-ring baseline 7e37568 never drew the opposite branch.
- After the fix: live autopilot frames 8600–14200 ticks clean through the
  fork and the rest of the race; probe sweeps clean on both branches.
- Regression harness of the new test's render checks against the HEAD
  library: 20 sky + 41 road failures; fixed build: 0 + 0.
- Heuristic sweep (sky over the centre / pavement under the camera) over
  every sample within 33 of a dual stretch on all five courses, both
  branches: total flags fell from 725 (HEAD) to 357; the remainder are
  building/tunnel views also flagged at HEAD, the probe camera sitting on a
  half's edge, and the City building-split gap below.

## Remaining (recorded in PROGRESS.md)

- `0x0040c150` (building-terrain inner gap) unported: CITY dual stretches.
- Merge: only half 0's last strip joins the merged road.
- Event-4 seam far corners derived from the record layout, not captured.
- Sim ring slices lack 0x00454890's flattened inner heights/shoulders.
- No Wine capture of MEDLY's split; fidelity is traced, not measured.

## Resources

`../cdrom` was empty; for the disc-gated tests a symlink
`../cdrom/ROADRASH -> ~/Library/Application Support/RoadRashNative/RoadRash/game/ROADRASH`
(importer-verified, EXE SHA matches inventory) was created for the gate and
removed afterwards. Build dirs `build-agent-peninsula` (Release),
`build-agent-peninsula-debug` (gate). No Wine, Ghidra or device use.
