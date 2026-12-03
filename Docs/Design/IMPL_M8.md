# IMPL_M8 (M8a): Chapter VI "Fuglabjarg", the heather fire, the fowlers' ropes, the storm, Kolbeinn's rope

Status: **M8a implemented** (Act II's first chapter and the systems it needs). **M8b** (Ch VII "The Hood", Ch VIII "Three
Nights": henbane smoke, the drive, the scripted capture, the hooded captivity, the Great Mew) is not started: §12.
Inputs: `ROADMAP.md` M8; `STORY_BIBLE.md` §2 (nobody dies), §7.4 Kolbeinn, §7.6 Tóki, §8 VI, §9 (heather fires); `IMPL_M6.md`
§11/§22 (the hunt's API for M8), `IMPL_M5.md` (story runtime, scenes, refs), `IMPL_M4.md` §10-11 (flocks, the creel carry),
`IMPL_People2.md` (the skeletal people), `FIX_Pass2.md`.
Paths are relative to the repo root; `Public/` and `Private/` mean `Source/DragonFlight/Public|Private/`.

**The hard rules, as before.**
1. **Parity.** No flight-model code changed. `-HuntSelfTest` prints `golden PASS fnv=5b00a2d3104d0978` with and without
   `-NoNeeds`. Everything new is inert until the story (or a shot, the bench, a test) asks for it: the Act II subsystem does
   not tick, spawn or touch the hunt otherwise.
2. **The dragon's look is not touched.** No `DragonLook`, mesh, colour, fin, spark or sound change. (In the shots his wings read
   dark against the storm and pale-bellied with the red fin in the low sun: his own colours under different light.)
3. **Nobody dies, nobody is hurt, no animal is harmed.** The turf-cutters' fire never touches anyone: if it reaches their huts
   they beat it out at the walls with wet sacks (the roofs scorch). Kolbeinn lives on every branch: saved by hover, saved by
   pluck, or hauled out half-drowned by his own crew. The kittiwakes burst and wheel; nothing hits them.
4. **Licences.** Nothing downloaded or bought. New geometry is engine basic shapes (the ropes on the hunt kit's `prop_cord`
   material) and the existing kits (`gear_sinkers`, the creel carry's torso and head, the IMPL_People2 bodies).

---

## 1. What M8a delivers

| Scope | Where | Evidence |
|---|---|---|
| Heather fire on a 64 m grid: spread with the wind, fuel (heather, peat bog, rock, water), wetness and rain; smothered by downwash, doused by wet wings | `Public/Core/DragonFireCore.h` (UE-free), `Public/DragonFire.h` + `Private/DragonFire.cpp` (`ADragonHeatherFire`) | `Tests/Core/test_fire.cpp` (10 fire cases); `DragonFlight.Story.Ch06Fire` (in the game); `[Fire] ...` (§2) |
| Mýrey: the turf-cutters fire the heather round him with tar-brands; the fire runs inland toward their huts | `Data/Sites/myrey.json`, `Private/DragonActTwo.cpp` (`myrey:brands`) | `[Fire] Mýrey: the turf-cutters fire the heather round him with tar-brands (3 of 3 fires caught ...)` |
| Fuglabjarg: the capelin run, five fowlers braced on ropes down the face (Tóki refusing to swing), the lag-leader on the top, Kolbeinn on his own rope | `Data/Sites/fuglabjarg.json`, `Private/DragonActTwo.cpp` | `[Fowl] the hired fowlers are on their ropes ...`, `[Fowl] he skims past the ropes ...: the fowlers swing their nets; Tóki will not swing his` |
| A forced storm with lightning reveals on the cliff | `ADragonSky::StrikeNear` (new), `UDragonActTwoSubsystem::TickStorm` | `[Storm] lightning reveal at (...), 360 m from him: the face and the colonies lit white` |
| The surf-height run through the colonies: Fuglabjarg's two colonies at 400 kittiwakes each (800 boids), with a distance LOD | `Data/Wildlife/Species.json`, `Private/DragonFlock.cpp` (colony LOD) | bench `cliff_storm`: `fuglabjarg birds=800 kittiwakes drawn max=800 flocksGT avg=0.290` |
| Kolbeinn's rope parts: he falls into the surf; hover (take his weight), pluck (rescue carry, the short-lift band) or leave; Ketill Regard | `Public/Core/DragonRescueCore.h` (UE-free), `ADragonCreel::SetRescue` (the M4 creel carry), `Private/DragonActTwo.cpp` | `test_fire.cpp` (4 rescue cases); `DragonFlight.Story.Ch06Hover`; `[Story] flag kolbeinn_saved=1 → ketill_regard +6 (...)` |
| The net-sinker Hoard item | `sinker:wash`, ch06 b13 (`hoard_net_sinker`, strings existed since M4b) | the saga tests: `HasHoard(hoard_net_sinker)` |
| Chapter VI story data | `Data/Story/chapters/ch06.json`, `dialogue/en/ch06.json`, `scenes/ch06_{brands,cliff,rope,saved}.json`; `story.json` links ch05 -> ch06; `endings.json` closes ch06 | `Tools/Story/validate.py` pass; Story autoplay through Ch VI twice (§5.3) |
| Music: Tension and Hunt states (hooks for the music rewrite; existing cues only) | `DragonMusicDirector.*` | `[Music] state tension (story)`, `[Music] mus_tension has no render yet (tension): held in silence` |
| Bench `cliff_storm` | `Private/DragonBench.cpp` | §7 |
| AutoShots `story_ch06_cliff_storm`, `story_ch06_kolbeinn_rope`, `story_ch06_heather_fire`, `story_ch06_fowlers_ropes` | `Private/DragonHuntShotsM8.cpp` | §8 |

---

## 2. The heather fire (`DragonFireCore.h`, `DragonFire.h`)

### 2.1 The grid (UE-free)
`DragonCore::Fire::Grid`: Nx x Ny cells of 64 m, each with **fuel** (what is left to burn, 0..1), **wetness** (0..1, and its
own floor `Damp`: a bog stays wet), **heat** (preheat 0..1) and a **flame** (0..1 while burning).
- **Spread.** Each burning cell heats its 8 neighbours each second by `SpreadPerS (0.012) x flame x windMul x (1 - wet)`
  (diagonals x0.707), where `windMul = max(0.12, 1 + 0.16 x the wind speed along the spread direction)`: with the story's 7 m/s
  inland wind a fire runs downwind about 2.1x faster than in calm air and creeps upwind at 0.12x. At heat 1, and drier than
  0.55, a cell catches.
- **Burning.** The flame grows toward its peak (`min(1, fuel x 1.5 + 0.1) x (1 - 1.05 x wet)`) over 8 s and eats fuel over
  120 s at full flame; out of fuel the cell is **burnt** (never again in that fire).
- **His counters.** `Douse(x, y, r, water)` wets the cells and knocks their flame down (x2.2 per unit of water); `Smother(x, y,
  r, strength, dt)` knocks the flame down by 0.42/s at full downwash. A cell knocked under 0.05 is **put out**: unburnt again,
  wet, with the fuel it had left, so it can catch again once it dries. A fire is put out by working its front, not one cell.
- **Rain** wets every cell (a minute of storm soaks a fire out). Each `Tick` sub-steps at 0.25 s, so 3 fps offscreen burns like
  60 fps (`test_fire`: "a third of a second a frame burns like 60 fps"); NaN input is ignored.
- **Events**: Ignited, PutOut, BurntOut, Reached (the watched cell: the huts).

### 2.2 The actor (`ADragonHeatherFire`)
Gives the grid its wind and the weather's rain (storm 1, rain 0.6), and lets him fight it every frame:
- **Smother**: `ADragonPawn::GetDownwash` over 0.15 within 24 m of the ground smothers a 20 m disc at the wash centre.
- **Douse**: a fresh soak (his `GetWet01` rising past 0.3: a skim, a plunge, a swim) is one load of water; passing under 30 m
  over burning cells spends it (0.45/s, 1.2/s while he shakes) into a 14 m disc, with spray coming off him.
- **Draw** (reworked in the polish pass, §14): a ragged flame curtain along the front (the edges between burning and unburnt
  cells), taller and leaning on the downwind side, with a burning line on the ground and a smoulder band behind it; charred
  ground over every cell that has caught; sparks, embers and smoke (lit orange at its base, leaning downwind) along the front
  (the hunt FX channel, raised to 540 sprites while it burns); past 1.2 km a single glow (and the smoke) reads across the sound.
- **Flags**: `fire.burning` (cells now), `fire.putout` (cells he put out), `fire.out` 1 (out, and he put cells out),
  `fire.burntout` 1 (it burned itself out), `fire.roofs` 1 (it reached the huts: the cutters beat it out at the walls).

### 2.3 Mýrey (`Data/Sites/myrey.json`, `Tools/WorldBake/hunt_sites.py --m8`)
The cliff-ledge (-7000, -11340, 55 m) over a 106 m sheer drop to the sea on its north-east side (the best ledge on the isle
scored on the bake: a sheer drop one side, gentle peat ground behind); three turf-cutters on the banks 31-38 m inland; the three
tar-brand fires 18 m inland of the ledge; a 16 x 16 grid (1 km) whose cells take their fuel and wetness from the ground (212
heather cells, bog by the low shore, rock, sea); the wind blowing inland (7 m/s); the huts' cell 450 m inland downwind.

---

## 3. Fuglabjarg (`Data/Sites/fuglabjarg.json`, `Private/DragonActTwo.cpp`)

### 3.1 The site
Written by `hunt_sites.py --m8` from the bake. The fowlers' stretch is the sheer wall under the second kittiwake colony (the
flocks' `FindSeaCliffs` puts `colony_fuglabjarg_2` there, 258 m, looking east): at 150 m up the face runs as one wall for 35 m,
and four ropes hang on it 8 m apart, a fifth on the spur 20 m south. Each rope: the **anchor** on the top (the highest ground
within 60 m), the **lip** (where the rope comes over the edge: the top of the sheer part straight above the man), the **hang**
(the man braced 1.2 m off the rock at 146-160 m), the cliff **foot**. Tóki is on `rope_3`. Kolbeinn's rope is further north
over the surf (hang 34 m up), and his **fall** goes 14 m out past the foot into the swell. Also: the low storm-beach **ledge**
(-4670, -17666, 4 m) he can be set down on, the **sinker**'s spot on it, his crew's boat, two harpoon færings, three
fleyg-frames on the top, the capelin boil 260 m offshore, and the surf-height **run**: 8 points 45 m out along the face's foot,
north to south, ending under Kolbeinn's rope.

### 3.2 The fowlers
`fowlers:on` casts the five fowlers (IMPL_People2 Tíund bodies) at their hang points, off the ground
(`UDragonSettlementDirector::SetCastHang`, new: a story person's feet at a set height), braced (`EHuntAct::Brace`), facing the
rock; the lag-leader (`tiund_hornman`) on the top over Tóki's rope pointing; Kolbeinn (`tiund_lagleader`) on his. Ropes are
engine cylinders with the hunt kit's `prop_cord` material: anchor -> lip draped over the ground (6 pieces), lip -> man.
Skimming past within 60 m of Tóki: the four others wind up and throw their nets toward him (`WindUp` then `Throw`, 3 s), Tóki
stays braced, the lag-leader points; once: `toki.refused` and the log line. Since §15 the other four cast real nets (the
hunt's hand fleyg-net projectile) when he is within 50 m and out from the face.

### 3.3 The colonies (800 boids) and their LOD
`Species.json`: Fuglabjarg's two colonies at 400 kittiwakes each (was 180). The flocks' colony draw now has a distance LOD
(`ADragonFlocks::ColonyWingsM` 900 m: past it a bird is one body instance, not body and two wings - under a pixel there anyway;
`ColonyHalfM` 1.8 km: every second bird). The sim is the M4b colony (its own skittish rule starts the startle wave on his loud
or close pass; the shots and the bench startle both colonies). Bench: `flocksGT avg=0.290 max=0.477 ms` with all 800 in the
air within 300 m.

### 3.4 The storm and the lightning reveal
`storm:on` locks the weather to Storm (`UDragonWorldStateSubsystem::LockWeather`) and, while he is within 3 km of the run,
a reveal every 7-12 s: `ADragonSky::StrikeNear(ground)` (new) - the bolt from the cloud base (`ADragonFX::LightningBolt`: a
forked, jagged channel since the polish pass, §14), the
sky's cold directional flash (by day x30, so it out-shines the storm deck), a 2.5 km point flash at the stroke, and the thunder
at the speed of sound. Strokes go into the sea 350-800 m ahead of him (or where a shot asks).

### 3.5 The run
Run points passed in order under 30 m (within 80 m): flag `run.points`, `[Fowl] the surf-height run: point n of 8 ...`. The
beat's trigger is the run's end at surf height (`near run_end r 150` and `aglMax 30`).

---

## 4. Kolbeinn's rope (`DragonRescueCore.h`, `ADragonCreel::SetRescue`)

`DragonCore::Rescue::Swimmer`: Hanging -> Falling (exact constant-gravity fall, stable at any frame time) -> InSurf (drifting
toward the cliff foot at 0.35 m/s; a 75 s window) -> one of:
- **Held -> Saved by hover**: he hovers within 9 m of him, 2-14 m up, slower than 7 m/s, for 7 s in all (losing 0.5 s of hold a
  second away): his crew get a second line on him and haul him up onto the ledge. While held the game draws the trailing rope
  from his claws and puts the 138 kg on his wings (`UDragonNeedsComponent::SetCarryLoad`: the short-lift band, Wind drained 3/s).
- **Carried -> Saved by pluck**: under 5 m up, within 4.5 m, slower than 16 m/s, claws free: the game spawns an `ADragonCreel` in
  **rescue mode** (no basket; Kolbeinn's torso and head hanging under the grip, held under the arms; 138 kg = `KolbeinnKg`,
  inside `DragonCore::Carry::LimitsFor`'s 90-155 kg band: no burst, climb x0.35, Wind drain) and `UDragonGrabComponent::PickUp`s
  it: the M4 creel carry, with its passenger comfort. He sets him down by landing (the grab's own set-down): saved where he
  landed (on the ledge if he landed in the sea).
- **Hauled (left)**: the window closes; his crew boathook him into their færing (he is cast sitting in it).
Saved: `kolbeinn_saved` 1, `kolbeinn.how` 1 (hover) or 2 (pluck), Ketill's harbour (`place_ketilshofn`: "his crew are Ketill
men", STORY_BIBLE §6) **Regard +6**, and the telemetry line `[Story] flag kolbeinn_saved=1 → ketill_regard +6 (place_ketilshofn
0.0 -> 6.0: his crew are Ketill men; by pluck)`. Left: `kolbeinn_left` 1, `[Story] flag kolbeinn_left=1 → ketill_regard +0`.
A toast ("Kolbeinn is in the sea": the three ways) when he hits the water.
Autoplay (`kolbeinn:auto`): a real pluck (the dragon posed low and slow over him, the grab, carried 1.5 s, posed on the ledge,
the grab's set-down) or, with `-Ch06Leave` or the world flag `autoplay.leave_kolbeinn`, the window closes.

---

## 5. Chapter VI: Fuglabjarg (`ch06`, mid-August, 15:00, fair then storm)

### 5.1 The story's M8a hunt commands
`{"hunt":"..."}`: `myrey:brands|off`, `fire:douse` (autoplay: works the front with the real Douse/Smother) and `fire:off`,
`fowlers:on|off`, `capelin:on|off`, `storm:on|off`, `kolbeinn:part|auto`, `sinker:wash`, `act2:off`. Known to the model
(`DragonStoryModel.cpp`), the validator and the Core saga's fake (which sets the flags as the game does). Routed by
`UDragonHuntSubsystem::StoryCommand` to `UDragonActTwoSubsystem::StoryCommand` after M6b's. New cast acts: `brace`, `lying`,
`cower`. New music values: `tension`, `hunt`.

### 5.2 Beats
| Beat | Type | What happens |
|---|---|---|
| b01_north | custom | north to Mýrey's ledge; landed and still 2 s within 45 m |
| b02_brands | custom | `myrey:brands`, music tension, scene `ch06_brands` ("Brands! Fire the heather round it! Drive it over!") |
| b03_scramble | escape | 150 m off the ledge (autoplay: out over the sea) |
| b04_fire | choice | out (`fire.out`) -> b05a; burnt out (`fire.burntout`) or 2.6 km away -> b05b; default burnt (fallback 480 s); autoplay `fire:douse`; Lore "Heather fire" |
| b05a_out / b05b_left | custom | a cutter's line ("It put our fire out." / "Wet the roofs!"); `myrey:off` |
| b06_capelin | search | `capelin:on`, `fowlers:on`; the boil under Fuglabjarg (warmth; compass at 60 s, precise at 150 s) |
| b07_cliff | custom | scene `ch06_cliff`: the ropes down the face; Tóki: "It's only fishing." Lore "Fowlers' ropes" |
| b08_toki | custom | music hunt; skim the ropes (within 55 m of Tóki, airborne); "Swing it, Tóki! ... Swing!" |
| b09_storm | custom | Tóki: "I'm not swinging at it."; `storm:on`; the run to its end at surf height |
| b10_fall | custom | `kolbeinn:part`, scene `ch06_rope` ("His rope! Kolbeinn!") |
| b11_choice | choice | `kolbeinn:part` again (a no-op unless a checkpoint resumed here); saved (`kolbeinn_saved`) -> b12a / left (`kolbeinn_left`) -> b12b; autoplay `kolbeinn:auto`; fallback 150 s |
| b12a_saved / b12b_left | custom | scene `ch06_saved` (he lies coughing, says nothing) / "The hook! Get the hook in his belt! Pull!" |
| b13_sinker | custom | `sinker:wash`; on foot by the sinker 1 s: `hoard_net_sinker` |
| b14_words | custom | storm off, fowlers off; "Did you hear what it did at Fuglabjarg?"; `act2:off`, `ch06_complete` -> `end_to_be_continued` |

Bodies: turf-cutters `islander_oldman`/`islander_woman`; fowlers `tiund_netthrower`/`tiund_thrownetter` (Tóki
`tiund_netthrower`); the lag-leader `tiund_hornman`; Kolbeinn `tiund_lagleader` (IMPL_People2's nine until M7).
Pacing (validator): **Ch VI 49.6 min** (the bible's "about 60"); the saga from New Saga 304.7 min.

### 5.3 Results
See §10.

---

## 6. Music
`EDragonMusicState::Tension` and `Hunt` (story cues `tension`/`hunt`, or `mus_tension`/`mus_hunt`). They look for their cue's
render like Explore and Wonder do; until the rewrite delivers one, entering them fades out what was playing and holds silence
(logged once). `Tools/Music` and `MUSIC.md` are untouched.

---

## 7. Bench `cliff_storm`
`-Bench -BenchOnly=cliff_storm`: hovering 30 m over the swell 100 m off Fuglabjarg's sheer east face under the second colony,
facing the wall, 15:00, Storm; both colonies startled (800 kittiwakes in the air), the fowlers on their ropes, lightning reveals
every 7-12 s. Extra line: `cliff_storm flocksGT avg=... act2GT avg=... fuglabjarg birds=800 kittiwakes drawn max=...`.
**Budget: cliff_storm <= 33.0 ms average frame, flocksGT <= 1.0 ms, act2GT <= 0.5 ms** (the hunt_camp class of view; the
colonies' game thread is the new cost). Final build: **28.4 ms** (35.2 fps), flocksGT 0.271 ms (max 0.42), act2GT 0.001 ms, 800
birds, all 800 drawn (inside 900 m: bodies and wings).

---

## 8. AutoShots (`Tools/mini.sh shot story_ch06 TAG`; planned with the hunt gallery by `DragonHuntShotsM8`)
| Shot | Staging | What it shows |
|---|---|---|
| `story_ch06_cliff_storm` | 18:00, storm; 250 m off the colony's wall, pitched up; both colonies startled; a run of strokes into the sea in front of the wall | the wall in silhouette against the storm sky, the bolts, the dragon at surf height with the surf at the foot |
| `story_ch06_kolbeinn_rope` | 16:00, rain; 40 m out over the swell; Kolbeinn held 22 m up mid-fall | the frayed end hanging off the lip high on the face, Kolbeinn falling 18 m under it with the parted end, the dragon diving in |
| `story_ch06_heather_fire` | 17:30, fair; Mýrey after 70 s of fire (8 cells), from the seaward side over the ledge | flame tongues along the front, smoke leaning inland on the wind, the dragon low over the fire, the turf-cutters on the bank |
| `story_ch06_fowlers_ropes` | 14:30, overcast; 30 m out from Tóki on the one clear bearing | three fowlers braced on their ropes down the wall (Tóki in the middle), a fourth rope, kittiwakes in the air |

Camera positions were found over the bake's heights (clear sight lines past the ragged face). Honest reads in §10.

---

## 9. Tests
- `Tests/Core/test_fire.cpp` (14 cases): spread faster downwind, even in calm, a wet strip stops it, a soaked cell does not catch,
  douse puts a cell out and leaves it wet, downwash smothers a small fire in under 8 s, a patch burns out, the watched cell
  reports once, rain soaks it out, 3 fps = 60 fps and NaN-safe; the rescue: the fall at any frame rate, left = hauled (he lives),
  hover saves (and drifting off loses the hold), pluck needs low, close, slow and free claws and saves when set down.
- `Tests/Core/test_story_saga.cpp`: New Saga autoplays to the end of Ch VI (7 chapters; the fire put out, Kolbeinn saved,
  Regard +6, the sinker); and Ch VI alone with `autoplay.leave_kolbeinn` reaches its end (left, no Regard, the sinker).
- `DragonFlight.Story.Saga` (extended through Ch VI), `DragonFlight.Story.Ch06Left`, `DragonFlight.Story.Ch06Fire`,
  `DragonFlight.Story.Ch06Hover` (new; named under Story so they run after the hunt scenarios, `Private/Tests/DragonActTwoTest.cpp`, `DragonStoryTest.cpp`).
- **`DragonFlight.Hunt.Scenario.*`: the engine ensure.** On 2026-12-03 `Hunt.Scenario.Curtain` began failing on the mini on
  UE 5.8's renderer ensure `!Geometry->IsEvicted()` ("Dynamic ray tracing instance skipped because geometry 'Sheet6' is
  evicted": the curtain's net sheet on its first visible frame) although its scenario passed (`[Scenario] curtain PASS`). It
  is **not M8a's**: the committed build (HEAD's `Source/` and `Species.json`, every source file touched so the mini rebuilt
  it all, 123 s) fails the same way (`Bracketing` Success, `Curtain` Fail on the same 'Sheet6' ensure; log `bisH`). The scenario
  tests now take the downgrade DragonFlight.Story.Autoplay has had since FIX_Pass2 (§1 item 9): that one engine ensure
  (header, condition, "is evicted" line, stack) is logged as info; any other error or ensure still fails them.
  (Bisect note: rsync keeps a file's old mtime, so after putting older sources on the mini touch them, or UBT keeps the newer
  objects - an earlier attempt here was invalid for that reason, and it left a mixed build that failed Ch06Left/Saga until
  the tree was touched and rebuilt.)

---

## 10. Results (mini, the final build: gates `g_*`, shots `*_m8fin2`, regression `*_m8reg2`)

| Gate | Result |
|---|---|
| `-HuntSelfTest -NoSound` | `[HuntTest] golden PASS frames=600 fnv=5b00a2d3104d0978`, `[HuntTest] ALL PASS` |
| `-HuntSelfTest -NoSound -NoNeeds` | `[HuntTest] golden PASS frames=600 fnv=5b00a2d3104d0978`, `[HuntTest] ALL PASS` |
| `test "DragonFlight."` | **36/36** Success, `TEST COMPLETE. EXIT CODE: 0` (33 before + `Story.Ch06Fire`, `Story.Ch06Hover`, `Story.Ch06Left`). `Story.Saga`: `AUTOPLAY PASS chapter=ch06 beats=14 ending=end_to_be_continued s=364.7` (New Saga through Ch VI) |
| `-HuntAutoplay -HuntAutoplayLoops=2` | `[HuntAuto] PASS t=476s ensures=0 knocks=2 (46.0-46.9) shoves=36 safe` |
| Story autoplay Ch VI, saved (`-Story=ch06 -StoryAutoplay`) | `[Story] flag kolbeinn_saved=1 → ketill_regard +6 (place_ketilshofn 0.0 -> 6.0: his crew are Ketill men; by pluck)`, `[Story] AUTOPLAY PASS chapter=ch06 beats=14 ending=end_to_be_continued s=41.2` |
| Story autoplay Ch VI, left (`... -Ch06Leave`) | `[Story] flag kolbeinn_left=1 → ketill_regard +0 (place_ketilshofn 0.0)`, `[Story] AUTOPLAY PASS chapter=ch06 beats=14 ending=end_to_be_continued s=41.3` |
| Bench `hunt_camp` (<= 33.6 ms) | 30.9 fps (**32.4 ms**); huntGT 0.248 ms PASS, peopleGT 0.147 PASS |
| Bench `vardvik_village` (<= 30.9 ms) | 34.3 fps (**29.2 ms**); villageGT 0.308 ms |
| Bench `kettle_night` (<= 36.7 ms) | 28.3 fps (**35.3 ms**); huntGT 0.106 ms |
| Bench `cliff_storm` (new; <= 33.0 ms, flocksGT <= 1.0, act2GT <= 0.5) | 35.2 fps (**28.4 ms**), 1% low 32.3 fps; `flocksGT avg=0.271 max=0.423 act2GT avg=0.001 max=0.064 fuglabjarg birds=800 kittiwakes drawn max=800` |
| `make -C Tests/Core` | ALL PASS (33 binaries: + `test_fire`, 14 cases; `test_story_saga` + the Ch VI left run) |
| `ip_grep`, `check_includes`, `check_ui_strings`, `Story/validate.py` | clean (527 files), clean (442 files), clean (1359 keys), pass (5 warnings: four first legs from the assumed spawn, one two-card subtitle) |
| Regression 40-44 (`*_m8reg2` vs `*_p2g`) | meanAbs 40 11.9, 40b 9.1, 41 6.9, 41b 2.5, 42a 7.4, 42b 9.0, 42c 5.6, 43 5.0, 43b 8.1, 44 11.7 (the run-to-run band is 3-19); side by side the same shores and the same dragon (dark wings, red fin) |

In-game evidence of the two counters (`DragonFlight.Story.Ch06Fire`, `Ch06Hover`):
```
[Fire] Mýrey: the turf-cutters fire the heather round him with tar-brands (3 of 3 fires caught, 18 m inland of the ledge; the drop behind him is 55 m)
[Fire] he put out a cell at (-6995, -11281): 2 still burning                      (his downwash, hovering 6 m over the front)
[Rescue] Kolbeinn swings out with the frame-net; his rope frays over the lip and parts: he falls 34 m into the surf in his mail (138 kg)
[Rescue] Kolbeinn is in the surf at (-4692, -17800), 14 m off the cliff foot: 75 s before his crew can reach him (...)
[Rescue] he takes Kolbeinn's weight on the trailing rope, hovering 8 m over him (138 kg: the short-lift band)
[Needs] fed=79.2 wind=63.4 ...                                                     (Wind draining while he holds him)
[Rescue] Kolbeinn saved by hover: on the ledge at (-4670, -17666), coughing; he looks at Gest for a long time and says nothing
[Story] flag kolbeinn_saved=1 → ketill_regard +6 (place_ketilshofn 0.0 -> 6.0: his crew are Ketill men; by hover)
```
The pluck (autoplay, `ch06` saved run):
```
[Carry] grab DragonCreel_1 (a passenger in it, 138 kg): no burst, climb x0.35, wind -3/s
[Rescue] he plucks Kolbeinn from the surf in his forefeet (138 kg in mail: the short-lift band, climb x0.35)
[Carry] set down (landed) at (-4670, -17665): the passenger's comfort 100 (worst 100)
```
The fowlers and the storm: `[Fowl] he skims past the ropes 24 m off ...: the fowlers swing their nets; Tóki will not swing his (his
lag-leader shouts at him)`, `[Storm] a storm rolls in from the west over Fuglabjarg ...`, `[Storm] lightning reveal at (-4669,
-18026), 360 m from him: the face and the colonies lit white`.

**Shots, honestly.** All four were looked at (`Saved/mini/shots/story_ch06_*_m8fin2.png`):
- `story_ch06_cliff_storm`: reads - the wall's jagged silhouette against the storm sky, a bolt into the sea in front of it, the dragon
  dark at surf height, rain. The 800 kittiwakes are not legible at 250 m in the storm light (§12).
- `story_ch06_kolbeinn_rope`: reads, small - the frayed end hanging high on the face, Kolbeinn falling below it with the parted end,
  the dragon's dark wings diving in at the left. Kolbeinn is a small figure on a huge wall.
- `story_ch06_heather_fire`: reads as a heather fire from 100 m - rows of flame tongues across the moor, smoke columns leaning
  inland, the dragon low over it, the cutters on the bank. The flames are sprite tongues, not a close-up blaze.
- `story_ch06_fowlers_ropes`: the best of the four - three fowlers braced on their ropes down the sheer wall, a fourth rope, birds.

## 11. Logs
`[Fire] myrey: a 16x16 grid ...`, `[Fire] myrey lit at ...`, `[Fire] Mýrey: the turf-cutters fire the heather ...`, `[Fire] myrey
burning n cells ...` (10 s), `[Fire] he put out a cell at ...`, `[Fire] myrey out: he put it out|it burned itself out (...)`,
`[Fire] the fire reached the turf-cutters' huts ...`; `[Fowl] sites: ...`, `[Fowl] the hired fowlers are on their ropes ...`,
`[Fowl] he skims past the ropes ...`, `[Fowl] the surf-height run: point n of 8 ...`, `[Fowl] the capelin run ...`,
`[Fowl] Kolbeinn's net-sinker bandolier tore loose ...`; `[Storm] a storm rolls in ...`, `[Storm] lightning reveal at ...`;
`[Rescue] Kolbeinn swings out ...: he falls 34 m into the surf ...`, `[Rescue] Kolbeinn is in the surf at ...`, `[Rescue] he takes
Kolbeinn's weight on the trailing rope ...`, `[Rescue] he plucks Kolbeinn from the surf ...`, `[Rescue] Kolbeinn saved by
hover|pluck ...`, `[Rescue] left: his crew haul Kolbeinn out ...`; `[Story] flag kolbeinn_saved=1 → ketill_regard +6 (...)`.

---

## 12. What is left for M8b, and risks
**Left (M8b and polish):**
- **Ch VII and Ch VIII** entirely: henbane smoke (`DragonSmoke.*`), the Reach 3 drive, the scripted capture and the pegged net,
  the hooded captivity (`DragonCaptivityHood.*`), the Great Mew site, sites `glodfell_ovens.json` and `ketill_mew.json`, music
  states Captive and Escape, Dawn Raid unlocked after Ch VIII, the lair relocation. `endings.json` closes ch06 until then.
- ~~Nets at Fuglabjarg are poses, not projectiles~~: real casts since §15. Still not there: "rolling under nets thrust from
  ledges" during the storm run itself (the run is at surf height, 130 m under the ropes; no fowler reaches it), and the story
  autoplay never flies within reach of a fowler (it teleports onto Tóki's point; `DragonFlight.Story.Ch06Nets` covers the nets).
  The fleyg-frames on the top, the harpoon færings and Kolbeinn's crew boat before the fall are site points only (no props).
- **Kolbeinn's falling pose** is the people's `Lying` act in mid-air (no fall animation); in the surf he floats `Lying`.
- **The colonies in the storm shot** are too small to read at 250 m against the storm sky; the bird cliff reads (the guano
  ledges and the burst near the fowlers), not "clouds of wings" round him. A nearer burst would need a dedicated local flock.
- **Sparks lighting heather in free roam** (STORY_BIBLE §3: "it lights dry tinder") and Mýrey's §9 side event (lightning fires)
  are not wired: the fire exists only in Ch VI. A creel spilling sea water is not a douse (only wet wings and downwash).
- **The fire's look** (after the §14 polish): a continuous flame line, charred ground and smoke from 100 m; still not a
  close-up blaze (the curtain is a camera-independent strip, thin seen edge-on), and the char is an unlit sheet (no relief
  shading of its own).
- **The sun disc** shows through the storm deck when the camera faces it (the sky's storm preset).
- Hover rescue and downwash smothering are proven by automation tests that pose him; neither has been flown by a person.
- **Checkpoints inside Ch VI** restore the beat, not the set: a save resumed mid-fire has no fire (the choice then falls back
  after 480 s), one resumed in the storm run has no storm until the next beat. The choice beat b11 re-asks `kolbeinn:part`
  (a no-op if he is already in the sea or the choice is made) so a checkpoint there still puts him in the surf.

**Risks**
- Kittiwake cost scales with the colonies in sim range (Fuglabjarg's 800 within 2.6 km): 0.29 ms here; fine for the mini.
- The heather fire's spread rate (0.012) and the 75 s surf window are first guesses; playtest.

---

## 13. API for M8b
| For | Use |
|---|---|
| Act II's set | `UDragonActTwoSubsystem::Get(World)`: `StoryCommand(Cmd)` (the §5.1 commands; returns false if not ours), `GetPoint(FName)` (ledge, cutter0-2, brand0-2, roofs; rope0-4, anchor0-4, toki, kolbeinn, fall, cliff_ledge, sinker, boat, capelin, run0-7, lagleader), `GetKolbeinn()`, `DebugStrike(&At)`, `DebugHoldFall(Z)` |
| A fire anywhere | spawn `ADragonHeatherFire`, `Setup(Id, Origin, Nx, Ny, Cell, Fuel, Wet, Watch, Wind)`, `IgniteAt`; `DragonCore::Fire::Grid` for any other burning (Ch X's fire-marks, Glóðfell's ovens: a grid of one cell) |
| Smoke that downwash clears (henbane) | reuse the Smother pattern: `ADragonPawn::GetDownwash(Centre)` over 0.15 within 24 m |
| A person carried | `ADragonCreel::SetRescue(true)` + `UDragonGrabComponent::PickUp` (mass from `DragonCore::Rescue::KolbeinnKg`; another mass: add a field) |
| A story person off the ground | `UDragonSettlementDirector::SetCastHang(Id, true, Z)`, `SetCastPose(Id, At, Yaw, Act)` (quiet move, any `EHuntAct`) |
| A stroke of lightning | `ADragonSky::StrikeNear(GroundCm, Flash01)` |
| Flags for Ch VIII | `kolbeinn_saved` / `kolbeinn_left` (Kolbeinn's pin), `kolbeinn.how`, `toki.refused`, `myrey_fire_out` |
| Music | `{"music":"tension"}`, `{"music":"hunt"}` (Captive and Escape go beside them) |
| Shots and bench | `DragonHuntShotsM8` (stage ids `m8_*`), bench `cliff_storm` |

---

## 14. Polish: the fire's front and the forked bolt (presentation only)
The `m8fin2` shots showed the heather fire as dozens of separate candle-like sprites dotted over green grass, and the lightning as one
straight white beam. Both are redrawn here. The fire simulation (`DragonCore::Fire`), its flags and every `[Fire]`/`[Storm]` log are
unchanged, and so are `StrikeNear`'s signature, its timing and its random draws (the same `FMath::FRand` calls, so nothing seeded moves).
All new randomness is hashed (`Fire_Unit`, `Fire_Noise`) or comes from `ADragonFX`'s own LCG.

**The fire** (`ADragonHeatherFire::Draw`, `DrawFront`, `DrawChar`, `BuildChar`, `FrontEdge`):
- **The front** is every edge between a burning cell and unburnt fuel. Along each edge there is a point every 2 m, moved by a
  displacement field over the ground (`Fire_Disp`: ±7 m at 23 m, ±2 m at 6 m). The field depends only on position, so corners
  shared by two edges get the same point and the line stays joined. A `UProceduralMeshComponent` (rebuilt about 12 times a
  second) draws three sections on `M_FxGlow`, with u held at 0.5 and v across, so the sprite's radial falloff becomes a soft band:
  a **flame curtain** (each point its own height, a jagged crown re-drawn about 8 times a second, under a swell that moves
  downwind; 4.5 m on the flanks, up to 12.5 m at the head where the edge faces downwind, 1.5 m at the back; leaning with the wind,
  scaled by the cell's flame), a **burning line** on the ground (3-5.5 m across), and a dull red **smoulder band** 16 m back into
  the burnt side.
- **Charred ground**: every cell that has caught gets a draped sheet (17 x 17 points, 4 m apart, 1.2 m over the ground). Its points
  are moved by the same field, so the black ends where the flame line stands and meets its burnt neighbours exactly. The sheets
  are two layers of `M_FxSmoke` in charcoal (colour 0.022, Fade 1.8; the UVs sit in the sprite's opaque middle, so only its noise
  holes show) with different seeds and orientations, so the holes seldom meet. Quads steeper than 5 m in 4 m are skipped, so no
  sheet hangs down the ledge's cliff. The sheets sort under the flames and smoke (translucent sort priority -1). Built once per
  newly caught cell. (Decals on `M_Scorch` were tried first: on this terrain only their emissive shows, and their base colour does
  not darken the ground, so they are not used.)
- **Sprites** along the front, each 0.2 s: 5 flame tongues, 8 sparks thrown up and downwind, 8 ember specks lying in the
  just-burned band, 6 smoke puffs for the column (dark off dry heather, whiter when wet; rising, leaning downwind), 3 base puffs
  lit orange from the flames, and one glow of fire-light. The hunt channel goes to 540 while it burns (was 480). The far glow is
  unchanged.

**The bolt** (`ADragonFX::LightningBolt`, `BoltPulse`; `ADragonSky`):
- **The channel** is built by midpoint displacement over 9 levels (512 segments). The displacement is gentle at the top levels (8%
  of the span) and rough at the small scales (30%), so a stroke 120 m away still kinks every few metres. It has 2-4 branches: one
  low, in the bottom 14%, so a near stroke's fork is in frame; one in the lower half; the rest anywhere. Each branch wanders on its
  own and thins from 0.55 to 0.06 of the core's width; 60% of them get a twig. A branch ends just above the ground.
- **The look**: camera-facing ribbons in one of two bolt slots (`UProceduralMeshComponent`, on `M_FxGlow` with u held at 0.5): a
  white-hot core (1.25 x width) and a violet halo (10 x width). The cloud base is lit where the channel leaves it (one glow).
- **The flicker** is `ADragonFX::BoltPulse(t, Floor)`: three return strokes at 0, 0.1 and 0.2 s (1, 0.85, 0.6, each dying in about
  0.05 s), and nothing after 0.36 s. The channel stays at 22% between strokes; the sky's directional flash (`ADragonSky::Tick`, which
  replaces the old two-step envelope) stays at 30%. The point flashes from `LightningBolt` and `StrikeNear` flicker with the
  strokes (`ADragonFX::Flash(..., bBoltPulse)`).
- `StrikeNear`'s cloud point is now 1.15-1.4 km up (the volumetric deck's base is 1.2 km; it was 1.2-1.6 km), within ±120 m
  horizontally. The storm shot strikes every 0.25 s (was 0.15 s), so one fork reads at a time.

**Shots** (`Saved/mini/shots/story_ch06_heather_fire_pol7.png`, `story_ch06_cliff_storm_pol7.png`; looked at):
- `story_ch06_heather_fire`: reads as a moorland fire from 100 m. A continuous ragged flame line along the head of the fire, with a
  red-brown smoulder band, charcoal ground behind it over the whole burnt patch, green heather ahead, and grey smoke drifting off
  the line. Weak: the char is a flat unlit veil (the relief shows through it only faintly); the smoke is thin by day; and the
  flame curtain reads as a line rather than a blaze. The dark patch raises the auto-exposure, so the dragon reads paler than
  in `m8fin2` (his mesh and materials are untouched).
- `story_ch06_cliff_storm`: a forked, jagged bolt from the top of the frame into the sea in front of the face, a thinner branch
  dying out toward the cliff foot, and the sea lit white under the stroke. It reads as lightning. The wall is lit a little less than in
  `m8fin2` (the shot catches a random moment of the flicker).

**Gates** (mini, the final build; logs `Saved/mini/p_*.log`): `-HuntSelfTest -NoSound` golden PASS frames=600 fnv=5b00a2d3104d0978,
the same with `-NoNeeds`; `test "DragonFlight."` 36/36, `TEST COMPLETE. EXIT CODE: 0`; `-HuntAutoplay -HuntAutoplayLoops=2`
`[HuntAuto] PASS t=485s ensures=0`; benches `hunt_camp` 31.2 fps (32.1 ms, <= 33.6), `vardvik_village` 34.3 fps (29.2 ms, <= 30.9),
`kettle_night` 28.3 fps (35.3 ms, <= 36.7), `cliff_storm` 35.1 fps (28.5 ms, <= 31; 1% low 32.1). Local: `make -C Tests/Core` ALL PASS
(33), `ip_grep`, `check_includes`, `check_ui_strings` clean, `Story/validate.py` pass (0 errors, 5 warnings as before).


---

## 15. The fowlers' nets fly (`Private/DragonActTwo.cpp` `TickFowlNets`)
§12 listed the gap: the fowlers wound up and "threw" as a pose and nothing flew. Now the four hired fowlers (every rope but Tóki's)
cast the hunt's own **hand fleyg-net** (`FDragonHuntProjectiles::Launch(EHuntGear::HandNet, ...)`, 26 m/s, the 6 m round net of M2/M6)
with `Director::LeadThrow`'s lead on his flight, from the hand held out from the rock at the top of the swing. Nothing about the net
is new: it flies, opens 0.45 s short of him with the snap, and hits geometrically exactly as a hunt net does; the hunt subsystem hands
the hit to the restraint component (Bind 24 on a wing, the snare, "forces a glide"), and a roll (Bind < 35) sheds it; a miss (past,
short, a bundle that bounced, or split by his spark) falls under verlet toward the sea. Non-lethal as every net: it is thrown, it
never harms. With `-NoHunt` the old pose-only swing stays.

**Who casts, and how often (fair):**
- a fowler casts when the dragon is airborne, **within 50 m** of his hang and **at least 4 m out from the face** (along the rope's
  anchor-to-hang line, so nobody throws into the rock); the nearest ready fowler winds up (`EHuntAct::WindUp`, 0.6 s), then
  `Throw` and the net leaves (if he has gone out of reach or into the lee meanwhile, the man holds his net: 1.5 s);
- **three nets** on each man's belt, **9 s** between one man's casts, **2.5 s** between any two casts, **one** fowler's net in the
  air at a time, and **none while he is already netted** (two hand-nets would be Bind 48: no roll could shed them);
- **Tóki never casts** (his rope is skipped); the refusal beat, `toki.refused`, the lag-leader's pointing and the
  `[Fowl] he skims past the ropes ...` line are as before.
- Story autoplay: if a fowler's net ever holds him, he rolls it off 3.2 s later (past the hit's snare) as a player's double tap of
  the knife key (retried every 1.2 s while bound). The Ch VI autoplay (saved and `-Ch06Leave`) is teleported onto Tóki's point and
  never comes out from the face within reach, so it sees no casts; its behaviour and timing are unchanged.

**Flags and logs:** `fowl.casts`, `fowl.hits`, `fowl.misses`, `fowl.sheds` (counters); `UDragonActTwoSubsystem::GetFowlCasts/Hits/Misses/Sheds`,
`GetLastFowlNet`. Lines: `[Fowl] npc_fowler_N casts a fleyg-net off rope_N at him D m out (26 m/s, he at V m/s; tti T s, net=I, n left on
his belt)`, `[Fowl] npc_fowler_N's net hits: it drapes his left wing D m off the face ... (bind 24; a roll sheds it)`, `[Fowl]
npc_fowler_N's net misses (by X m): it falls away toward the sea` (or `split by his spark, it burns as it falls`), `[Fowl] he sheds
npc_fowler_N's net (bind now 0): it falls toward the sea`, `[Fowl] autoplay: he rolls to shed the net (bind B)`.

**Test** `DragonFlight.Story.Ch06Nets` (`Private/Tests/DragonActTwoTest.cpp`): fowlers on; he hovers 34 m out from Tóki's rope (rope_2,
rope_4 and rope_5 within reach) until a fowler's net drapes him; then flies out to sea and, past the snare, rolls (the knife key's
double tap) until the net is off. Checks a cast, a hit with bind > 0, a shed with bind back to 0, `toki.refused`, and no cast while
he was netted. (Sets `hunt_capture` for its run, since a saga before Ch V lets no net bind, and restores it.)

**Shot** `story_ch06_fowl_net` (`DragonHuntShotsM8`, stage `m8_fowlnet`): the hunt is unfrozen for it, the fowlers go on the ropes on
the dragon's clock, he hovers 36-38 m out from rope_4 and rope_5, and the first net to open (Bloom >= 0.35) is held in the air for
the shutter (only the projectiles are frozen).
Looked at (`Saved/mini/shots/story_ch06_fowl_net_nets1.png`): the four fowlers on their ropes down the face, rope_4's man in the
throw pose with his arm out from the rock; the first net (it missed him by 0.1 m) falling as a sagging tarred mesh over the surf at
the cliff foot; the dragon hovering out from the wall. The held net in flight (bloom 0.42, about 2.5 m across, 10 m short of him)
**does not read**: dark cords against dark basalt at 40 m, it is a faint grey smudge under his tail. A net in flight wants a camera
below it against the sky, or a later bloom; the falling miss reads better than the cast.

**What is still weak:** the hand-net's flight is the hunt's (a 26 m/s low arc), so from 150 m up a cast at a dragon level with the
man is nearly flat, not a looping fowler's throw; the fowler pose is the people kit's `WindUp`/`Throw` with no net in the hand
(the net appears at the hand on release); the story autoplay never meets a net (the test does); the hit rate at a fast skimming pass is
not measured (the test and the shot hover him; the lead is the hunt's `LeadThrow` at accuracy 0.8, plus its 0.10 floor); and nothing yet sends nets during the
storm run itself (§12).

**Gates** (mini, the final build; logs `Saved/mini/g8_*.log`): `-HuntSelfTest -NoSound` golden PASS frames=600 fnv=5b00a2d3104d0978,
the same with `-NoNeeds` (ALL PASS); `test "DragonFlight."` **37/37** (+ `Story.Ch06Nets`), `TEST COMPLETE. EXIT CODE: 0`, `Story.Saga`
`AUTOPLAY PASS chapter=ch06 beats=14 s=361.4`; Ch VI autoplay with `-Ch06Leave` `AUTOPLAY PASS ... s=42.2` (`kolbeinn_left=1`);
`-HuntAutoplay -HuntAutoplayLoops=2` `[HuntAuto] PASS t=473s ensures=0`; benches `cliff_storm` 34.9 fps (28.7 ms, <= 31; act2GT avg
0.002 ms), `hunt_camp` 30.8 fps (32.5 ms, <= 33.6), `vardvik_village` 34.0 fps (29.4 ms, <= 30.9), `kettle_night` 28.1 fps (35.6 ms,
<= 36.7). Local: `make -C Tests/Core` ALL PASS (33), `ip_grep`, `check_includes`, `check_ui_strings` clean, `Story/validate.py` pass
(0 errors, 5 warnings as before).
