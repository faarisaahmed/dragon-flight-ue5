# FIX_Pass2: Act I hardening and realism, pass 2

Status: **applied** on `aaa-upgrade` after M6b (2080eab), before M8. Three parts: M6b's untested gear driven for real by
scripted scenarios (and the bugs they found), Ketill's frame cost, and a second realism pass on the story shots.
The hard rules hold: no flight-model code changed (the golden is untouched), the dragon's look is untouched (the grade
changes only act with the sun under 10°; daylight shots keep his black hide and red fin), nobody is hurt (every tether
drags and slows, nothing cuts), no downloads (everything here is code, data and the project's own Blender tools).

---

## 1. M6b's gear in the running game: scripted scenarios

### 1.1 Why
The saga's autoplay finishes Ch IV-V's set pieces through flags (`lure:spring`, `douse:next`, `bind.shed`), so the harpoon's
strike and drogue, a drop-net falling on a plunge, the net-curtain, Bracketing's pairs, word-boat arrivals, Gauti reading
tracks and Reach 2's falcon patrols had only ever run in Core unit tests.

### 1.2 What
`Private/DragonHuntScenario.cpp` (members of `UDragonHuntSubsystem`, ticked from its own tick after `TickM6b`): eight small
state machines that put him in a scene and fly him through the pawn's scripted input (as `-HuntAutoplay` does), posing him
only to set a scene up or where an exact line is wanted (the harpoon færing's approach, the fishing plunge). They assert on
the game's own state and log every step as `[Scenario] <name> ...`. While one runs, free-roam parties stay home
(`roam=scenario`). Each ends with `ResetLive`, its regard/reach/doctrine changes undone.

| Scenario | Drives | Asserts |
|---|---|---|
| `harpoon` | a harpoon færing launched on open water (`LaunchChase`); held 30 m off it at 14 m until the harpooner throws; then away at 30 m/s, low; then a hard climb | strike (`harpoon.struck`), the line taut ≥ 5 s, drag > 0.1, the wing's hold grows with the drag, weariness rises; the climb snaps the line (`snapped`), bind 0, strain unchanged |
| `harpoon_roll` | the same strike, then a barrel roll | the hand-net comes off and the head and line with it (`shed`), bind 0 |
| `dropnet` | `dropnets:on`; a straight plunge down through drop_sildargrunn_a's square; then the land key and Interact (bite) | `dropnet.fell`, a body net (`bind.taken`), bitten through (`bind.shed`) |
| `curtain` | eight low passes cut into a sea flyway cell, `DebugArriveDoctrine(Curtains)`; flown through at 26 m/s, 20 m up; then rolls | the curtain goes up over that cell, both wings bound, a roll sheds both |
| `bracketing` | the lure set at Hagey with Bracketing arrived; a pass 140 m off the frames at 25 m | a crank, then the pair: one net at him from one frame, the partner's net at the roll side **from the partner frame**; he rolls clear |
| `wordboat` | one isle made Kin, one Fearful; the isles' word due now; the færings' voyages fast-forwarded to 60 m off their landings | a false sighting and landing (`Read().Fouled` +2), a true sighting (+1) |
| `hounds` | on foot down Lundr's east lane laying his line; `StartPack` from the camp; he stands while they bay; walks into the nearest water | a hound gives tongue; Gauti reads tracks; the line is lost at the water (`hounds.lost`); the pack whistled in; **nearest hound ≥ 8.5 m (rule 9), Gauti ≥ 27.5 m (rule 28)** |
| `falcon_patrol` | Reach 2, Lundr's Heat 2.6; circling 650 m off the camp at 80 m; then down into the wood | a patrol cast off (`falcon.up`), marking (`falcon.marking`), lost under the trees (`falcon.lost`), home on the fist (`falcon.home`) |

Run: `Tools/mini.sh test DragonFlight.Hunt.Scenario` (eight automation tests, `Private/Tests/DragonHuntScenarioTest.cpp`)
or in one game run: `Tools/mini.sh game scen -HuntScenario=all -HuntScenarioQuit -NoSound` (`all` or `a+b+c`).

### 1.3 Bugs found and fixed
| # | Bug | Fix |
|---|---|---|
| 1 | **The harpoon's line outlived its head.** The spade head is tangled in the hand-net on his wing; rolling or biting that net off left the tether on, the drogue dragging and tiring him for up to 75 s with nothing holding him. | `TickShips`: when the tether's restraint is gone the tether ends (`TetherEnd::Shed`, logged, `harpoon.free`). Proven by `harpoon_roll`. |
| 2 | **The drogue's drag never reached the wing.** `ShipCore` says the game turns `DragFrac` into wing bind and weariness; only weariness was applied (with a literal instead of `TetherParams::WearPerS`). | `Bind::Model::SetBindMul` (Core, unit-tested) / `UDragonRestraintComponent::SetRestraintBindMul`: while the line holds, the hand-net's hold is 0.6 + 0.6 × drag (at most 26.6 bind: still under the 35 a roll sheds). `harpoon`: hold 0.36 → 0.51 at drag 0.61. |
| 3 | **Bracketing's pair left one arm.** The Core frame emits both shots; the game launched both from the same frame at the same instant (the "partner" was never used). | `Trap::Shot::Target` (Core); `TickTraps` looses the partner's net from the partner frame (its own lead at the offset point), which then reloads; only a partner that is down leaves both to one arm. `bracketing`: two frames 77 m apart. |
| 4 | **Word-boats from isles whose færing lies ashore never left.** `Settlements.json` puts boats at the nausts; the route planner started on dry land and failed silently (Skarfasker never sent word). | Launched from the nearest water ≥ 1.5 m deep within 900 m; a second, wider route search round headlands; a log line when there is no route. |
| 5 | **Process-lifetime statics in M6b's ticks** (`LostSince`, `PrevBind`, the hides' `LastH`, the decoy marks' key, the tracker's clock, the falcon patrols' `NextPatrolS = 300`): they carried over between games and sagas (a patrol clock from the last saga; `bind.shed` edges from before a load). | Moved into `FHuntM6b`, reset by `ResetLive` (and a new saga). |
| 6 | **The doctrines' gear outlived the wall.** A new saga resets the stick-wall, but Lantern Season's baskets, a curtain, hides, decoys and the lure-ring stayed up (`bLanternsUp`, `bCurtainsUp`... never cleared). | `ClearDoctrineHardware()`, called by `ResetLive(..., bForgetSaga=true)`. |
| 7 | **The harpoon's cord stayed drawn after a load** (`ResetLive` cleared the tether, the net-sheet slot stayed visible). | Hidden in `ResetLive`. |
| 8 | **Gauti's reads were invisible and mostly wasted.** He reads every 20 s but the wall takes one "tracks" stick per isle per 90 s (and the hounds' bay takes it first); the line was at `Log` verbosity. | The read is logged at Display with the ground, the track's age and whether a stick was cut; counters `TracksRead` / `TrackSticks`. (Rate limit kept: the wall should not fill with one walk's tracks.) |

| 9 | **`DragonFlight.Story.Autoplay` failed on an engine ensure** once other tests had flown him about the map first (the scenarios run before it): UE 5.8's `!Geometry->IsEvicted()` (a lake's ray-tracing geometry streamed out) on a teleport, logged as errors. | The test's base class downgrades that one ensure's lines (header, condition, "is evicted", stack) to info; any other error or ensure still fails it. The scenarios also put him back where they found him and let the world settle 4 s before their verdict. |

Also found, **not changed** (flight-model territory, the golden): a dragon flying under a body net at the surface keeps
skimming at cruise speed (`floor=1`, z ≈ -0.5 m) until the player lands him; the bite needs him swimming or grounded. The
`dropnet` scenario lands him with the land key as a player would.

### 1.4 Results (log evidence)
From `DragonFlight.Hunt.Scenario.*` on the final build (`Saved/mini/fin_test.log` / `fin3_test.log`; the same lines in `-HuntScenario=all`):
```
[Ship] chase out (scenario) from (-2975, 11750): 0 net-knarr(s), 1 harpoon faering(s)
[Ship] harpoon_faering_6's harpoon: the spade head tangles in his right webbing (it cannot cut); the drogue drags (33 m off, he is 14 m up)
[Scenario] harpoon t=5.8: DRAG: taut 5.0 s, drag up to 0.61, the wing's hold 0.36 -> 0.51, weariness +1.06, 31.4 m/s while taut, drogue 42 m behind
[Ship] the harpoon line: snapped (he is 78 m up at 35 m/s)
[Scenario] harpoon PASS: strike -> taut drag -> climb (78 m up, climbing up to 34.9 m/s): the line snapped; bind 0.0, strain 0.0 -> 0.0 (nothing cut)
[Ship] harpoon_faering_7's harpoon: the spade head tangles in his left webbing (it cannot cut); the drogue drags (32 m off, he is 14 m up)
[Ship] the harpoon line: shed (he is 18 m up at 29 m/s)
[Scenario] harpoon_roll PASS: strike -> roll -> the net and the head shed (line: shed), bind 0.0, strain 0.0 (nothing cut)
[Hunt] the drop-net drop_sildargrunn_a comes down over him at (9322, 10447)
[Hunt] he is out of the net (bind 0)
[Scenario] dropnet PASS: plunge -> drop-net fell (dropnet.fell=1) -> body net (bind.taken) -> bitten through in the sea in 3.2 s (bind.shed), strain 0.0
[Hunt] he flies into the net-curtain curtain_flyway at 26 m/s: it wraps both wings
[Scenario] curtain PASS: Curtains -> curtain at sea -> flown through at 26 m/s: both wings (0.40 / 0.40) -> 1 roll(s): shed (bind.shed)
[Hunt] hagey_frame_1 winds (the crank-ratchet clacks)
[Hunt] hagey_frame_1 throws a fleyg-net at 59 m/s (tti 2.30 s) net=1
[Hunt] hagey_frame_2 throws a fleyg-net at 62 m/s (tti 2.87 s, the bracketing partner) net=2
[Scenario] bracketing PASS: frames winding (frames.loosed=2) -> the bracketing pair from two frames 77 m apart -> 1 roll(s): both nets missed, bind 0.0
[Hunt] word-boat out from place_vardvik (Kin) for camp_lundr: a false word
[Hunt] word-boat out from place_skarfasker (Fearful) for camp_lundr: true word
[Hunt] word-boat from place_vardvik reaches camp_lundr: a false sighting on isle_vardey at (84, -2330) (the wall holds 2 false sticks)
[Hunt] word-boat from place_skarfasker reaches camp_lundr: a true sighting on isle_skarfasker at (4168, 6862)
[Hunt] hounds out (scenario) from (4230, 6962): 3 dog(s) Hríð, Él, Þoka, Gauti behind; the line has 6 points (newest 0 min old)
[Hunt] Þoka gives tongue: he is 40 m off, on his feet
[Hunt] Gauti reads his tracks at (4306, 6942): grass, 0 min old, 19 m from him (the wall already has his tracks here this minute; 1 read this outing)
[Hunt] the hounds lose the line at (4181, 6870): a cold line (breaks=1)
[Scenario] hounds PASS: ... Gauti read 3 track(s) ... nearest hound 9.0 m (rule 9), Gauti 29.5 m (rule 28)
[Falcon] Reach 2 patrol from camp_lundr: he is 650 m off, isle_lundr's Heat 2.6
[Falcon] a gyrfalcon (patrol_camp_lundr) has lost him under the trees (he is at 173 m; she rings up at 294 m)
[Falcon] a gyrfalcon (patrol_camp_lundr) is home on the fist after 83 s up
[Scenario] falcon_patrol PASS: Reach 2 patrol up -> marked him -> he dropped into the wood -> lost him 5 s later -> home on the fist after 83 s up
```
First run (before the fixes): 6 of 8 passed; `dropnet` failed (he skimmed under the net at the surface and never got to bite:
the scenario now lands him, as a player would) and `wordboat` failed (bug 4: Skarfasker's færing lies ashore).

---

## 2. Ketill's frame cost

### 2.1 Diagnosis
`kettle_night` (night, overcast, 45 m over the pit floor looking at the works and the lake): **60.6 ms** (16.5 fps), GPU 59.5.
ProfileGPU: `Nanite::VisBuffer` 30.2 ms, of which **HW Rasterize (Triangles) 28.1 ms** in the main pass; `CloudShadow` 6.4 ms.
A/B at the same view:

| Run | render ms |
|---|---|
| base | 60.6 |
| `-NoScatter=` every scatter layer | 59.0 |
| `-NoHunt` | 57.5 |
| `grass.Enable=0` | **30.4** |
| all three | 28.0 |
| `grass.CullDistanceScale=0.5` | 40.7 |
| `grass.DensityScale=0.5` | 42.5 |

The landscape grass (`LGT_Meadow`: 11 masked, wind-bent clumps a square metre to 56 m at the mini's preset) is the cost:
at hunt_camp it is ~5 ms, at Ketill ~30 ms. Two reasons:
1. **Grass on the lake bed.** The grass map's `above` term only kept it off the sea; World.json's `lakes2` (the lakes the game
   fills) are not all in `Masks_4096` A - Ketill's pit lake is one of them - so the meadow grew in full on its bed, under the
   water, in the lower half of the bench's view. (5 ms.)
2. **Grass seen from above** is a texture on the ground and the costliest thing in the frame: the same picture with no grass
   at all (`compare_pass2/bench_kettle_night_before_after.jpg`: ~25 ms). A WPO collapse of the clumps under a high camera was
   tried first (degenerate triangles) and saved nothing: the cost is the instances' vertices in Nanite's programmable raster,
   not their pixels; and `grass.CullDistanceScale` flushes and rebuilds every grass component when changed.

### 2.2 Changes
- `Tools/WorldBake/lake_mask.py` writes **`Masks2_4096.png` A as "dry"** (0 on a `lakes2` cell or Masks A's lake water; 255 - the
  old, unused value - elsewhere, so a Masks2 without it means "no lakes"). `LandscapeShader.inl`: `above *=
  smoothstep(0.25, 0.55, MaskB.a)`. The builder re-reads kept masks (`ImportMaskTextures`, also run by `-MaterialsOnly`);
  `Tools/mini.sh sync` copies Masks2.
- `ADragonScatter::TickHighGrass`: the grass components' end-cull distances follow the camera's height over the ground, in
  bands with hysteresis (under 24 m: as built; 24-30 m: 48 m; 30-36 m: 40 m; above: 32 m). A band change touches each grass
  component once (`SetCullDistances`), new components are caught every 2 s. No grass map rebuild, nothing at the dragon's
  feet changes, and on the ground or in low flight the grass is exactly as before. `-NoHighGrassCull` turns it off.

### 2.3 Results
Mini, `-Bench -BenchOnly=hunt_camp+vardvik_village+kettle_night`, fps / avg frame ms:

| Build | hunt_camp (budget 36.4) | vardvik_village (budget 30.6) | kettle_night (target ≤ 45) |
|---|---|---|---|
| before (2080eab + scenarios, `p2_bench_base`) | 27.9 fps / 35.8 ms | 33.9 / 29.5 | 16.5 / 60.6 (GPU 59.5) |
| + grass off lake beds (`p2_bench_a`) | 27.8 / 35.5 | 33.9 / 29.4 | 18.1 / 55.0 |
| + high-camera grass bands (`p2_hg`) | 30.2 / 32.6 | 33.6 / 29.6 | 27.9 / 35.4 |
| **final build** (`fin3_bench1` / `fin3_bench2`) | **31.2 / 32.1, 30.7 / 32.5** | **34.2 / 29.2, 34.1 / 29.4** | **28.4 / 35.2, 28.3 / 35.4** (GPU 34.1-34.2) |

huntGT at Ketill 0.097-0.100 ms (max 0.26); hunt_camp huntGT 0.247-0.250 ms PASS, peopleGT 0.146-0.157 PASS; villageGT
0.31 ms. Pictures at the bench views before/after: `compare_pass2/bench_*_before_after.jpg` (Ketill: the same frame without the
cost; the night grade is the only visible change). What is left at Ketill is the ~6 ms cloud shadow of the overcast and the
works themselves: within 3 ms of hunt_camp.

---

## 3. Realism pass 2

### 3.1 Dusk and night grade (`DragonSky.cpp`)
Diagnosis: with the sun a few degrees under the horizon (a June night here never gets darker) the atmosphere's sky is a deep
rose-violet, and the real-time sky light lit every rock, field and wave with it; the night's white balance went back to the
warm 6900 K of noon as the dusk factor ran out below -8°; the low sun, reddened by the atmosphere, added crimson. Rose ×
violet = the mauve cast.
Changes (all zero above 10° of sun: daylight and the dragon's colours by day are untouched):
- the **sky light's colour** cools with the sun's height (toward (0.60, 0.84, 1.0), weight 0.6 at and below the horizon);
- the **low sun** loses a little red against green (toward (0.84, 1.0, 0.86) below 10°): rose turns to gold;
- the **white balance** settles on 5500 K in the twilight night (sun 3-9° under), 5600 K at dusk as before;
- **saturation** -22 % in the twilight night; **gain** R -0.10 / G +0.035 under the low sun.
Test switches: `-GradeSkyCool= -GradeSunGold= -GradeNightWB= -GradeDuskWB= -GradeGainR= -GradeNightSat=`.

### 3.2 The sea's lattice (`DragonArchipelagoBuilder.cpp`, M_Sea)
Diagnosis by elimination: the regular lattice over the mid-distance sea survived Lumen reflections off, reflection
downsample 1 and anti-aliasing off (`compare_pass2/sea_lattice_cvars.jpg`), so it is in the surface signal. Its cells (~15 px
at 1-2 km) match the **167 m macro ripple tile** repeated across the sea; the analytic Gerstner normals of trains a few
pixels long also beat against the pixel grid, and short trains sampled by the grid's 14-21 m vertices aliased into bumps.
Changes: the macro layer is two placings (167 m and 241 m, turned apart, drifting apart) cross-faded by the 211 m noise,
easing off past 400 m; each Gerstner train fades out below 6 pixels a wavelength (the footprint from the undisplaced plane:
a footprint from the displaced positions jumped across triangle edges and drew the grid's columns as rays); the
displacement drops trains shorter than three vertex spacings (`GridQuads`, set by `ADragonSea`). `ADragonSea::SurfaceM`
(boats, swimming) is unchanged.

### 3.3 Story shots
| Shot | Problem | Change |
|---|---|---|
| `story_ch02_hoodman` | near black: rain at 22:24, nothing lit | a scene **lamp** (new scene event `{"lamp": {at, cd, r, color}}` / `{"off": true}`, Core + validator + director, visual so it also fires on a seek): the lantern of "Hold the light still", held by his fellow just off camera |
| `story_ch02_empty_nets` | magenta, boats specks at 180 m | the grade; the camera 45 m off the boats |
| `story_ch02_night_boat` | the rower a speck from 95 m | the second shot along the old line from 40 m with a 30° lens |
| `story_prologue_horns` | Kistan's rocks crowd every camera at the mouth | **not fixed**: three stagings tried, each blocked by the shelter's rocks (§6); the M5 cameras kept |
| `story_ch04_braziers_fog` | dusk at 23:36, the dragon a speck (70° lens from 25 m) | 00:36 (the darkest of the June night), from behind him at 16 m with a 55° lens |
| `hunt_falcon_cloud` | from below: a white bird with black wing-tips - a gull | from above her flank at 4.5 m, gliding (the hand swept back 16° in the glide: a falcon's anchor outline), and **bolder barring** (`Tools/Falcon/build_falcon.py`: broader, bigger, darker slate marks on the back and upper wing; re-imported by `builder -HoundOnly`) |
| `hunt_ketill_overview` | 600 m off at the rim: a lake and a scatter of boxes | 150 m from the works, 60 m up, 52° |

### 3.4 Places
- **Mór's knoll** (`ADragonScatter::BuildDressings`): outcrops (boulder and moss-rock scans sunk ~half into the faces), a line of
  flat stones from below where she kneels to the cairn's foot, turf, heather and grass clumps between. Visual only.
- **Hagey's landing**: shore boulders along the shelf's seaward step (outside the lure ring), shingle inside it, dune grass on
  the shelf's top. Visual only; the heightfield is untouched.
- **Sea-stack silhouettes** (`BuildStackSkins`): two more tiers of scanned rock up each stack (from 30 % and 58 % of its height,
  set into the cone where its side passes each tier's mid-height): stepped near-vertical walls instead of a 50-70° cone above
  the foot. Visual only (no collision): the golden is unchanged. `-NoStackTiers` for the A/B.

### 3.5 Before/after
All in `Saved/mini/compare_pass2/` (before left, after right; `*_p2g` is the final build, `*_p2pre` the build before the visual
changes, `*_m6bfin` / `*_m6fin2` M6's finals for shots the old build could not retake). Each was looked at.

| Item | Side-by-side | Read |
|---|---|---|
| dusk / night grade | `story_ch02_village.jpg`, `story_ch05_beacon_chain_dusk.jpg`, `hunt_doctrine_lanterns.jpg`, `story_ch02_empty_nets.jpg` | Varðvík's basalt grey-brown, not rose; the beacon chain's sea dark grey-blue, the clouds still pink at the top; the lantern camp's sunset gold, not magenta |
| sea lattice | `story_ch05_beacon_chain_dusk.jpg`, `sea_lattice_cvars.jpg` (the elimination) | the mid-distance lattice is gone; waves read as uneven swell |
| hoodman | `story_ch02_hoodman.jpg` | black -> the hood-man kneeling in the lantern's light on the turf, the rain in it |
| empty nets | `story_ch02_empty_nets.jpg` | two færings large in the frame, the sea no longer magenta |
| night boat | `story_ch02_night_boat.jpg` | the rower in his færing a third of the frame (dark: rain at night) |
| braziers fog | `story_ch04_braziers_fog.jpg` | night: his black shape gliding large in the foreground over the road, a lit brazier, the fog grey beyond |
| falcon | `hunt_falcon_cloud.jpg` | from above: a white falcon barred with slate across back and upper wings, long swept pointed wings, long tail |
| Ketill overview | `hunt_ketill_overview.jpg` | the works fill the frame: the Great Mew, mews, Bersi's pen, tar smoke, rope-walks, the lake |
| Mór's knoll | `story_ch02_mor_cairn.jpg` | outcrops and turf on the knoll's faces under the cairn; still a pyramid in outline |
| Hagey's landing | `story_ch05_frames_bloom.jpg` | a shingle bank along the shelf's step; the step itself still there |
| sea stacks | `60_spot_0..2.jpg` (left `-NoStackTiers`, same build) | rock walls climbing the stacks above their feet |
| prologue horns | `story_prologue_horns.jpg` | unchanged (not fixed) |
| regression 40-44 | `40_skim_knife.jpg` ... `44_swim.jpg` | the same shores, dragon and red fin; meanAbs 3.5-16.9 vs `*_p2pre` (run-to-run band 3-19), the water shots carrying the sea changes and different clouds |

`story_prologue_wake.jpg` is a triptych (before, `p2f`, `p2g`): the chase camera in the shelter settles differently from run
to run (meanAbs 9.9 in one run, 39 in the next with the same code), so it is not a regression.

---

## 4. Gates (final build)
Final build = the tree as handed back (last code change: the Story.Autoplay test base; logs `Saved/mini/fin3_*`).

| Gate | Result |
|---|---|
| `-HuntSelfTest -NoSound` | `[HuntTest] golden PASS frames=600 fnv=5b00a2d3104d0978` |
| `-HuntSelfTest -NoSound -NoNeeds` | `[HuntTest] golden PASS frames=600 fnv=5b00a2d3104d0978` |
| `test "DragonFlight."` | **33/33** Success, `TEST COMPLETE. EXIT CODE: 0` (25 + 8 `Hunt.Scenario.*`); `Story.Saga`: `AUTOPLAY PASS chapter=ch05 beats=11 ending=end_to_be_continued s=329.5`; `Story.Autoplay`: `AUTOPLAY PASS chapter=ch00_test beats=11 ending=end_test s=46.1` |
| `-HuntAutoplay -HuntAutoplayLoops=2` | `[HuntAuto] PASS t=478s ensures=0 knocks=2 (45.3-72.8) shoves=37 safe` |
| Benches | §2.3 |
| `make -C Tests/Core` | ALL PASS (32 binaries; +1 case in test_bind, test_traps, test_scene) |
| `ip_grep`, `check_includes`, `check_ui_strings`, `Story/validate.py` | clean (511 files), clean (432 files), clean (1357 keys), pass (4 warnings, as before: three first legs from the assumed spawn, one two-card subtitle; saga 255.2 min) |
| AutoShots | §3.5 |

---

## 5. Files
Tracked (to commit):
- New: `Source/DragonFlight/Private/DragonHuntScenario.cpp`, `Source/DragonFlight/Private/Tests/DragonHuntScenarioTest.cpp`
  (and `Private/Tests/DragonStoryTest.cpp` modified: the Autoplay test's base),
  `Tools/WorldBake/lake_mask.py`, `Docs/Design/FIX_Pass2.md`.
- Hunt: `Private/DragonHuntShip.cpp`, `DragonHuntTrap.cpp`, `DragonWordBoats.cpp`, `DragonFalcon.cpp`, `DragonHuntSubsystem.cpp`,
  `DragonStickWall.cpp`, `DragonHuntM6b.h`, `DragonHuntShotsM6b.cpp`, `DragonRestraintComponent.cpp`; `Public/DragonHuntSubsystem.h`,
  `DragonRestraintComponent.h`.
- Core: `Public/Core/DragonBindModel.h` + `Private/Core/DragonBindModel.cpp` (`SetBindMul`), `DragonShipCore.h/.cpp`
  (`TetherEnd::Shed`), `DragonTrapCore.h/.cpp` (`Shot::Target`), `Private/Core/DragonSceneCore.cpp` (the `lamp` event);
  `Tests/Core/test_bind.cpp`, `test_traps.cpp`, `test_scene.cpp` (+1 case each).
- World and look: `Private/DragonScatter.cpp` + `Public/DragonScatter.h` (high-camera grass bands, dressings, stack tiers),
  `DragonSky.cpp` (grade), `DragonSea.cpp` (`GridQuads`), `DragonSceneDirector.cpp/.h` (the lamp);
  `Source/DragonFlightEditor/Private/LandscapeShader.inl` (grass off lake beds), `DragonArchipelagoBuilder.cpp` (sea, mask
  re-import in `-MaterialsOnly`).
- Data: `Data/World/Masks2_4096.png` (alpha = dry; RGB unchanged), `Data/Story/scenes/ch02_hoodman.json`, `ch02_night_boat.json`,
  `ch02_empty_nets.json`.
- Tools and docs: `Tools/Story/validate.py` (the lamp), `Tools/mini.sh` (sync Masks2), `Tools/Falcon/build_falcon.py` (bolder
  barring), `Docs/Design/IMPL_M6.md` (two pointers).

Not tracked (regenerable, gitignored): `Data/Falcon/*` (rebuilt by `build_falcon.py`, pushed with `Tools/mini.sh hound-assets`,
imported with `builder -HoundOnly`), `Saved/mini/**` (logs, shots, `compare_pass2/`). On a fresh mini: `Tools/mini.sh build`,
`builder X -MaterialsOnly` (masks, M_Archipelago, M_Sea), `hound-assets` + `builder X -HoundOnly` (the falcon).


## 6. Still weak
- **`story_prologue_horns`**: not fixed. Three camera stagings were tried (straight out over the drop at 31-62 m; 10-14 m
  out; a tighter orbit) and each was blocked by the shelter's rocks and drawn in against them by the scene camera's
  clear-line rule, so the scene keeps its M5 cameras (him small in the slot between the rocks). It needs the authored shelter
  pass IMPL_M4 §11.10 asked for (the coffer's rocks set back from the mouth), not a camera.
- **Sea-stack silhouettes** are better (stepped walls of scanned rock up to the top), not true: the cone is still there
  between the tiers' pieces from some bearings. The real fix is still the bake (`cliffs.mjs` stack profiles, a rebake and a
  re-proven golden).
- **Mór's knoll** reads as a rocky hill from the camera's side; it is still a regular pyramid in outline (the dressing breaks
  its faces, not its silhouette), lit hard by the beacon.
- **Hagey's landing**: the shelf's step is broken by a shingle bank and boulders but still reads as a step from low over
  the water; only a heightfield change (out of scope) removes it.
- **The gyrfalcon** reads as a barred white falcon from above at 4-5 m; at 30 m+ or from below she is still a white bird with
  dark wing-tips (that is the white gyr). The perched birds at the mews (`gyrfalcon_perched.glb`, the hunt kit) still carry
  the old, fainter barring until `builder -HuntOnly` re-imports the kit.
- **The grade** is tuned on the story's dusk and night shots; the clouds keep the atmosphere's pink at sunset (as real
  ones do) and the twilight sky's hue itself is the SkyAtmosphere's. Daytime is untouched by construction.
- **High-camera grass bands** are a runtime override of the grass system's per-component cull distances: a band change
  re-registers each grass component's render state once (a short hitch at 24/30/36 m; none measured in the benches).
  Grass in a far ring (40-56 m away) pops in as he comes down through 24 m.
- **A dragon netted at the surface** (a body net over the sea in flight) keeps skimming at cruise speed until landed
  (`floor=1`): flight-model behaviour, left alone (golden). Worth a design look: a body net should probably bring him down.
- **Gauti's reads** rarely cut a stick while the hounds are baying (the wall's 90 s "tracks" limit is shared); as designed,
  but the Folk page cannot tell his reads from the hounds'.
- The scenarios fast-forward the word-boats' voyages (a færing rows ~1.5 m/s: hours) and pose him for the harpoon's
  approach and the plunge; everything else is flown.

