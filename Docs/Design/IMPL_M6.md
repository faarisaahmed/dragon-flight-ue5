# IMPL_M6 (M6a): Chapter III "Straight Lines", the stick-wall, the hounds, sense mode and free-roam hunts

Status: **M6a implemented** (Ch III, the Tíund's memory and doctrines, Reach tier 1, Gauti and his three elkhounds, scent
and sense mode, the Folk ▸ Tíund page and the chart's hunt layer, free-roam hunts at Reach 1). **M6b** (Ch IV-V,
gyrfalcons, hunt ships, the beacon relay, word-boats, fleyg-frames, the Ketill site kit) is §10.
Inputs: `ROADMAP.md` M6; `SYS_Hunters.md` §2 (Hound), §3.5 (scent and spoor), §4 (Heat, habit map, counters), §5.2 (fair
play), §11 (sense mode, chart), §12 (difficulty); `STORY_BIBLE.md` §2 (nobody dies), §6.4-6.6 (gear, the stick-wall,
doctrines, Reach), §7.4 Kolbeinn, §7.8 Gauti, §8 III, §14 (forest ground stealth); `SYS_OpenWorld.md`; `IMPL_M2.md` (the
hunt subsystem), `IMPL_M4.md` §10-11, `IMPL_M5.md` §10 (API for M6), `IMPL_People2.md` (the skeletal people),
`FIX_WorldRealism.md`, `FIX_Terrain.md` (Lundr's moor).
Paths are relative to the repo root; `Public/` and `Private/` mean `Source/DragonFlight/Public|Private/`.

**The hard rules, as before.**
1. **Parity.** No flight-model code changed. `-HuntSelfTest` prints `golden PASS fnv=5b00a2d3104d0978` with and without
   `-NoNeeds`. The wall, the hounds and free-roam parties stay out of unattended runs (`-HuntSelfTest`, `-HuntAutoplay`,
   `-Bench`, `-AutoShot`): Reach 0 there unless asked (`-HuntReach=`, a shot, `-HuntWallDemo`, `-HuntHoundDemo`).
2. **The dragon's look is not touched.** No `DragonLook`, mesh, colour, fin or spark change. Sense mode is a post-process
   over the whole view and ribbons in the world; it never retints him.
3. **Nobody dies, nobody is hurt.** Hounds bay and hold 9-16 m off (never closer, never a bite); a huff sends them off
   30 s; Gauti never comes nearer than 28 m; the doctrines are gear and watchfulness. Original story only (`ip_grep` clean).
4. **Licences.** Everything new is made here: the elkhound (Blender, from scratch), the measuring camp's kit (Blender),
   the fern layer reuses the M1 Poly Haven fern (CC0). No downloads, no purchases.

---

## 1. What M6a delivers

| Scope (M6a) | Where | Evidence |
|---|---|---|
| Island Heat, the stick-wall (habit map, flyways, counters), doctrines (Lantern Season, Curtains, Bracketing, Hides and Straw, Lures and Silver; Dawn Raid locked), Reach tiers | `Public/Core/DragonStickWallCore.h` (UE-free), `Private/DragonStickWall.cpp` (the hunt's glue) | `Tests/Core/test_stickwall.cpp` (8 cases); `[Hunt] doctrine=lantern_season threshold ... arrives day=2 ...` / `arrived ... after=48.0h knarr=...` (§2.5) |
| Doctrines in the world | Lantern Season: chained fire-baskets round every camp (downwash cannot snuff them), torches on every patrol after dark; Lures and Silver: a glimpse counts double; the rest are recorded for M6b's hardware | `hunt_doctrine_lanterns` |
| Hounds and scent: Gauti and three elkhounds (a rigged quadruped built from scratch), the scent trail, scent ribbons in sense mode, spoor, breaking the line in water | `Tools/Hound/build_hound.py`, `Public/DragonHound.h` (ADragonHound + the pack), `Public/Core/DragonScentCore.h`, `Private/DragonHuntSpoor.cpp` | `Tests/Core/test_scent.cpp` (7 cases); `hunt_hounds_close`, `hunt_hounds_track`, `story_ch03_hounds_bracken`; `-HuntHoundDemo` (§3.6) |
| Ch III content: the measuring camp, gear-read, the hounds, bracken lanes in the forced wood, the clay-cast choice, Reach 1 | `Data/Story/chapters/ch03.json`, `scenes/ch03_*.json`, `dialogue/en/ch03.json`, `Data/Sites/lundr.json`, `Tools/HuntKit` (5 new pieces) | `DragonFlight.Story.Saga` through Ch III; `test_story_saga`; `hunt_lundr_camp` |
| Sense mode; Folk ▸ Tíund; the chart's hunt layers | `Public/DragonSense.h`; `Private/DragonHuntFolk.cpp` (+ `SDragonCodexPage`); `DragonChartPainter` (Island Heat hatching, Reach hood-stamps) | `hunt_sense_scent`, `ui_folk_tiund`, `ui_chart_ink_z1_tiund` |
| Free-roam hunts at Reach 1 under the fair-play caps, with difficulty multipliers | `DragonCore::Hunt::Wall::PlanFreeRoam`, `UDragonHuntSubsystem::TickFreeRoam` | `test_stickwall` (the caps); `-HuntHoundDemo` |

---

## 2. The Tíund's memory: Heat, the stick-wall, doctrines, Reach (`DragonStickWallCore.h`)

### 2.1 Island Heat
`H[i]` in [0, 5] per island, as SYS_Hunters §4.2: glimpse +0.3 (one per 60 s per island), "Sighted" +1.0, a spark heard +0.2
(one per 30 s), gear destroyed +0.4 (at most 1.2 a minute), structure +1.0, livestock +0.7, beacon +1.5, an escape +2.0,
"lost him" +0.1, goodwill -0.5. Decay -0.35 per game hour unseen (x2 at night when he is elsewhere; on his own island only
while no stick was cut within the hour). Tiers are the integer part (0 Quiet .. 5 Great Hunt). All times are **absolute game
hours** (saga day x 24 + hour), so "two days" holds whatever the sky's speed or a long sleep.

### 2.2 The stick-wall
One notched stick per **witnessed** sign (STORY_BIBLE §6.5): sighting, landing, eating, sleeping, a long perch, drinking, a
low or flat-out pass, a roll under nets, a spark, a light snuffed, a net burnt, an escape, tracks read. Unwitnessed signs
cut nothing: the Tíund cannot know what nobody saw. Witnesses (`UDragonHuntSubsystem::IsWitnessedNow`): a hood-man aware
of him (>= 0.3), the islanders of the settlement he is in (the M4b watcher not Calm), a hound within 60 m, Gauti within
120 m. Sightings, passes, sparks and tracks cut at most one stick per 90 s per island. From the sticks:
- the **habit map** (192 x 192 cells of 250 m over +-24 km: landing +1, eating +1.5, sleeping +3, perch and drinking +0.5,
  tracks +0.5; -10 % a game day) and the 3 best cells (where snares and hides would go: M6b);
- the **flyways** (48 x 48 km cells of low and flat-out passes);
- the **reading**: sticks, night fraction, low/fast passes, the busiest flyway, rolls, sparks, the busiest roost, days
  unseen, the favoured hour (the Folk page and the doctrines read it).

### 2.3 Doctrines
| If he... | Doctrine | Threshold (x the difficulty's ThresholdMul) | In the world (M6a) |
|---|---|---|---|
| hunts mostly at night | Lantern Season | >= 6 sticks, >= 60 % at night | chained fire-baskets (5 a camp), torches on every patrol after dark; free-roam hounds work after dark |
| relies on gaps and speed | Curtains | >= 8 low/flat-out passes and one flyway cell used >= 4 times | recorded; the net-curtains are M6b |
| rolls to dodge | Bracketing | >= 5 rolls under nets | recorded; the paired frames are M6b |
| sparks freely | Hides and Straw | >= 10 sparks | recorded; hides and decoys are M6b |
| keeps one roost | Dawn Raid | >= 4 sleeps in one 250 m cell | **held** until `SetDawnRaidUnlocked` (after Ch VIII); then two days |
| stays unseen | Lures and Silver | >= 3 sticks, then >= 3 days with none while Reach >= 1 | a glimpse is worth more (the silver); lure-rings are M6b |

A threshold crossed logs `[Hunt] doctrine=<id> threshold day=D hh:mm (...) arrives day=D+2 hh:mm`; the news comes by boat
and lands **48 game hours later**: `[Hunt] doctrine=<id> arrived day=.. after=48.0h knarr=kaupangr_supply gear="..."`
and a toast ("The Tíund have learned"). No doctrine before Reach 1.

### 2.4 Reach
The story's tier (Ch III sets 1: `{"hunt":"reach:1"}`), and per island: the story tier where the Tíund are (Heat >= 1, a
camp, or a stick there), one less elsewhere. Free flight starts at Reach 1 (Act I's end), 0 in unattended runs,
`-HuntReach=N` overrides. Reach shows as the hood-stamp on the chart (§6.2) and on the Folk page.

### 2.5 The doctrine gate (`-HuntWallDemo`)
`Tools/mini.sh game walldemo -HuntWallDemo -HuntWallDemoQuit -HuntTelemetry -AllowStdOutLogVerbosity -NoSound`: six
witnessed night sightings at the camp (the real `Record` path), then the clock runs on 4 h a second until it lands.
Results: §9.

### 2.6 Free-roam hunts: the fair-play caps (`PlanFreeRoam`)
Checked once a second, in order; the first that holds keeps the party home (the reason is in the telemetry's `roam=`):
1. `reach`: his island at Reach 0. 2. `story`: a scene, a listen/approach beat, a cutscene, a live encounter or
captivity owns the moment, or the story's own pack is out. 3. `party_out`: one party at a time. 4. `sanctuary`: he is on
a lair's bed (within 30 m) or asleep, until Dawn Raid has arrived. 5. `night`: 22:00-05:00, until Lantern Season. 6.
`escape_grace`: 900 s after an escape. 7. `cooldown`: 600 s x HuntCooldownMul after the last party went home. 8. `heat`: his
island below the HuntHeatGate (SYS_Hunters §4.2 tier 3 "Hunt"). 9. `no_trail`: no spoor of his younger than 30 game minutes
within 1.5 km of a camp. A party at Reach 1 is Gauti and two hounds (three from Heat 4) and **no net-men**: a chase that
marks him (the bay), never a capture by itself. It goes home after two broken lines or 480 s without a bay.

### 2.7 Difficulty
| | Gentle | Watchful | Relentless |
|---|---|---|---|
| Heat gain | x0.8 | x1 | x1.2 |
| Heat decay | x1.5 | x1 | x0.7 |
| Doctrine thresholds | x1.5 | x1 | x0.6 (counter-learning, SYS_Hunters §12) |
| Free-roam spacing | x1.5 | x1 | x0.7 |
| Free-roam Heat gate | 3.5 | 3.0 | 2.5 |
| Hound speed / scent | x0.85 / x0.8 | x1 / x1 | x1.1 / x1.2 |

### 2.8 Save
The Hunt blob's new optional member `"wall"` (Heat, Reach, the Dawn Raid lock, the clocks, presence, the sticks, the habit
and flyway cells sparse, sleeps, the doctrines). `{}` and M5 saves read as a fresh wall (M2's stored `"heat"` is carried in).
The blob stays version 1; `test_stickwall` round-trips it and rejects wrong types.

---

## 3. Scent, spoor, the hounds (`DragonScentCore.h`, `DragonHound.h`)

### 3.1 His line
On his feet a point every 4 m (pads where he lands); scent 1.0, half-life 1.5 game hours, x3 decay in rain, x0.4 wet,
x0.25 on bare rock; **water lays nothing and breaks the run** (a burn waded, a lake or the sea), and so does flight (a gap
over 60 m). Tracks (what sense mode and, later, trackers read) last by ground: snow 6 h, moor 3 h, sand 2 h, grass and
bracken 1 h, rock and water never. Ground kinds come from the hunt's terrain (sea, lake and river depth; Lundr's bracken;
the perception's ground classes).

### 3.2 A hound's mind
Heel by Gauti; **Cast** for a line (downwind of a point it smells him 400 m off, in a ~35 degree cone, the reach scaling
with the wind; upwind only within 60 m); **Track** the run point by point (cutting corners, galloping on a line under 10
game minutes old); **Bay** when he is on the ground within 40 m: hold 9-16 m off, give tongue (noise 300 m: every hood-man
near marks him; a bark; a "tracks" stick); **Lost** where the run breaks (25 s nose-down round the last point, ground only
within 60 m), then **Recall**; **Flee** 30 s from a huff within 60 m. Exact bounded moves, 0.25 s sub-steps: the same chase
at 3 fps and 60 fps (`test_scent`). Each dog runs a little to one side of the line (Hríð on it, Él right, Þoka left).

### 3.3 Gauti
`npc_gauti` on the `tiund_hornman` body (the skeletal person and mocap of IMPL_People2; his own body is M7's): he walks the
dogs to where the man said he was until one owns the line, then follows 15-25 m behind the lead; when they bay he comes up
to ~35 m and points; **never nearer the dragon than 28 m**; he whistles them in (the horn pose) and walks home round deep
water.

### 3.4 The elkhound (`Tools/Hound/build_hound.py`)
Built from scratch in Blender 4.5: metaball anatomy (deep chest, tucked loin, croup, shoulders, a thick ruff, wedge head
with a stop and a tapering muzzle, pricked ears, slim legs, compact paws, the tail curled tight over the back), voxel
remesh, a ragged coat displacement longer at the ruff, breeches and tail, 15k triangles (LOD1 4.5k), smart UVs, and a coat
baked from a procedural material: mid grey with a darker saddle of black-tipped guard hairs, silver legs, belly, chest and
breeches, black muzzle, ears and tail tip, hair streaks along the lie of the coat and salt-and-pepper tips; ORM with baked
occlusion and a wet nose; a 34-bone armature (spine, neck, head, jaw, ears, four tail bones, scapula and three bones a
foreleg, three a hind leg, toes), bone-heat skinning. Imported by `builder -HoundOnly` onto its own skeleton with
`M_PersonOutfit` (Tint per dog: Hríð 0.62, Él a warmer 0.72, Þoka a darker 0.5). Gitignored output, `Tools/mini.sh
hound-assets` copies it; `Tools/Hound/hound_stats.json` is tracked.

### 3.5 Animated in code (`ADragonHound`, a poseable mesh: the dragon's own approach)
Walk (4-beat lateral, duty 0.62), trot (diagonal pairs, 0.5), rotary gallop (0.32), blended by speed on one phase; feet
planted in stance, swung in an arc; two-bone IK in the sagittal plane (thigh-shin to the hock with the stifle forward,
upper arm-forearm to the wrist with the elbow back), paws flat, each foot on the terrain under it; bob and pitch with the
gait, the spine flexing in the gallop; sniffing (nose to the ground, working), baying (head up, the jaw opening on each
bark), alert (head up), looking at a point across neck and head; the curled tail swaying and wagging. The body's axes are
read from the bones (whatever the import did); the FBX root's unit scale is respected.

### 3.6 The hound demo (`-HuntHoundDemo`)
Free flight at Lundr by day: he walks the east lane toward the camp, Lundr's Heat is raised to 3.4, the planner sends a
party, Gauti walks the dogs to where he was, they own the line and bay him, he wades the burn, the line is lost, the party
goes home. Results: §9.

---

## 4. Sense mode (`DragonSense.h`)
Hold Sense (Y) on the ground or below 40 m/s: the view greys and cools (saturation 0.3, a cool gain, a heavier vignette:
a 0.25 s blend); his own line as an ochre ribbon (brightest where freshest, broken where water or flight broke it); the
scent of people (woad) and hounds (madder) as faint ribbons of where they have been (12 s of history), for those upwind of
him within 500 m (hounds 700 m) or within 60 m; vision fans on the ground for hood-men within 120 m (+-49 degrees calm,
+-63 suspicious; pale, amber, red by how much they have him). Ribbons are procedural strips on `M_FxGlow` (u held at 0.5,
v across: the sprite's falloff becomes a soft band), crossed flat and upright. `Hunt.Sense 0|1`, `-HuntSense`.

---

## 5. Chapter III: Straight Lines

### 5.1 The story's hunt commands
`{"hunt":"..."}` (one new action, `DragonCore::ActionType::Hunt`; validator and Core tests know it): `reach:N`, `quiet` /
`wake` (the camp sleeps sound: perception reach x0.35, awareness x0.5), `kennel`, `hounds`, `recall`, `thoka` (the set
piece), `off`, `gear:<fleyg|harpoon|sinker>`. Replayed on resume: reach, quiet, wake, kennel. The autoplay now leaves a
"not near X" behind instead of walking to X (the choice "leave").

### 5.2 Lundr (`Data/Sites/lundr.json`)
- **The forced wood.** Lundr's bake marks it moorland, which had erased the forest mask's trees (FIX_Terrain (b)1) while the
  hunt's perception counted them. `ADragonScatter::AddForcedWood` lets the mask's trees stand (in the ordinary tree layer)
  within 200 m of (4205, 7215), south of the camp, at density 0.3, nothing within 150 m of the camp (the bench budget: §10).
- **Lanes** (east, south, south-east; 4.5-5.5 m half-width): no trees or saplings in the cut (`ADragonScatter::AddLane`),
  open sightlines for the hunt (`FHuntTerrain::LaneFactor`), bracken knee-high along both edges.
- **Bracken patches** (five, 8-13 m): a dense fern layer (the scatter's new `Bracken` layer, tiles skipped elsewhere) and
  low cover for a crouched dragon (`FHuntTerrain::BrackenCover`, 0.6 forest at the target: `x(1-0.5c)` in perception).
- **The measuring camp** (Blender kit, `Tools/HuntKit/hunt_parts.py`): `measure_table` (trestle table, three clay casts of
  his feet, the knotted cord, a tally stick), `pole_frame` (two poles bound at every ell, a cross-pole, a 30-ell cord pegged
  on the ground), and the gear he reads: `gear_fleyg` (a folded fleyg-net on its pole), `gear_harpoon` (barbless, the head
  a rolled-edge spade that cannot cut, a drogue), `gear_sinkers` (soapstone loom-weight sinkers). Spawned as camp props.
- **Gear-read**: on foot within 4 m of a tool and still (or the story's inspect beat): flags `gear.fleyg|harpoon|sinker`, a
  toast; in a saga the threat ring's time-to-impact ring and ticks show only for gear read (free flight knows it all).

### 5.3 Beats (`chapters/ch03.json`, the white night from 22:24, clear, held)
| Beat | Type | What happens |
|---|---|---|
| b01_lines | custom | the camp sleeps (`quiet`), the dogs at heel (`kennel`); fly to the wood on Lundr |
| b02_wrong | custom | scene `ch03_lines`: from high over the wood, straight lines: the lanes, the clearing, the road |
| b03_land | custom | land beyond the trees and walk in by the east lane (on foot, 2 s still at its edge) |
| b04_casts | inspect | the clay-cast table and the pole frame; Lore "The ell" |
| b05_gear | inspect | the net on its pole, the harpoon, the sinkers: gear-read (three flags, a toast) |
| b06_hounds | custom | `hounds`: Gauti's three own his line ("Hríð? What've you got, girl?"); break it (`hounds.lost`, set by the pack): the burn, the sea under the scarp, bare rock, the air |
| b07_bracken | custom | lie still in the bracken patch by the south lane, in the wood (5 s) |
| b08_thoka | custom | `thoka` + scene `ch03_thoka`: two hounds giving tongue down the lane, Þoka 11 m off looking straight at him; Gauti's whistle; she turns back |
| b09_back | custom | back to the camp's east edge; Kolbeinn (`tiund_lagleader`) at the table, the dogs kennelled |
| b10_overheard | custom | scene `ch03_overheard`: "Thirty ells, wingtip to wingtip." "She'll want the door wider." "Not yet, girls. Not yet." "Let it be a hunt. A hunt's no good if it's short." |
| b11_cast | choice | take the clay cast (interact 1.2 s at the table: `hoard_footprint_cast`, `cast_taken`) or leave (150 m away); default leave |
| b12a/b | custom | Kolbeinn misses it, or counts three |
| b13_dragroad | custom | scene `ch03_dragroad`: the road from the clearing over the moor to the ford and the shore |
| b14_reach | custom | `reach:1`, `wake`, `off`; toast "The Tíund's Reach: Measuring"; Lore "Reach"; `ch03_complete` -> `end_to_be_continued` |

Pacing (validator): Ch III minimum path **45.8 min**; the saga from New Saga 142.4 min (Prologue 12.2, I 41.1, II 43.2,
III 45.8). Act I's 260 +- 30 min arrives with M6b's Ch IV-V.

---

## 6. The Folk page and the chart
### 6.1 Folk ▸ Tíund (`DragonHuntFolk.cpp`)
Entries in the codex leaf's own layout: the Tíund (Reach N and what it means; where they are hottest for him, the three
hottest isles with their tiers; how many sticks the wall holds of him and his favoured hours), what they have learned and
what is coming by boat, the Hands met (Gauti and his hounds with the counterplay, Kolbeinn), the gear he has read.
### 6.2 The chart's Hunters layer
Island Heat hatched across each hot isle (madder on Ink, frost on Eagle; single hatching to tier 2, cross-hatching from 3,
denser with the tier) and the Tíund's hood-stamp (`legend.hunters`, "Reach N") where their Reach stands; M2/M3's camps and
witnessed-heat hatching stay.

---

## 7. Logs (`-HuntTelemetry`, `-AllowStdOutLogVerbosity` for the Log lines)
The 2 Hz `[Hunt] stage=...` line now ends `heat=<isle>:<h> reach=<n> sticks=<n> doctrines=<arrived> pack=<state>[modes]
breaks=<n> roam=<why>`. One-off: `[Hunt] stick ...`, `[Hunt] heat <isle> tier=...`, `[Hunt] doctrine=...`, `[Hunt] reach=`,
`[Hunt] hounds out ...`, `[Hunt] Hríð gives tongue ...`, `[Hunt] the hounds lose the line at ... (water or flight)`,
`[Hunt] hounds called in ...`, `[Hunt] free-roam party out ...`, `[Hunt] gear-read: ...`, `[Hound] rig bound: ...`,
`[Sense] on at ...`.

---

## 8. AutoShots
`Tools/mini.sh shot hunt_hounds+story_ch03+hunt_doctrine+hunt_sense+hunt_lundr TAG` (planned with the hunt gallery by
`DragonHuntShotsM6`; `story_ch03` also turns the hunt gallery on) and `Tools/mini.sh shot ui_chart_ink_z1_tiund+ui_folk_tiund TAG`.
Every one was looked at (fetched, `sips -s format jpeg`):

| Shot | Staging | What it shows |
|---|---|---|
| `hunt_hounds_close` | 10:30; the pack staged trotting (3.6 m/s) across the clearing toward a camera 7 m off at 1 m, 30 degrees | two elkhounds trotting at the camera past the lean-to, grey with the darker saddle, pricked ears, the tail curled over the back, legs in a diagonal trot, shadows on the turf; read as dogs |
| `hunt_hounds_track` | 10:30; galloping (9 m/s) down the south lane into the forced wood, side-on | the hounds galloping between the pines, a pool and ferns in the foreground (the camera sits low over the water: a nicer frame is a tweak) |
| `story_ch03_hounds_bracken` | 21:24 (the white night's dusk); he lies crouched by the south lane, `{"hunt":"thoka"}` staging, camera behind him | the dragon flat in the foreground under the pines, Þoka stopped in the clearing looking at him, Gauti on the slope beyond with the horn up; the bracken patch round him does not read (see §10) |
| `hunt_doctrine_lanterns` | 21:42; Lantern Season arrived (`DebugArriveDoctrine`), the camp live 2.2 s then frozen | the camp at dusk from 50 m: five chained fire-baskets lit round it, the braziers and hearth, hood-men with torches, the lean-tos, the pole frame |
| `hunt_sense_scent` | 19:12; sense forced on; his line laid down the east lane 14 minutes old; the pack staged on it; the chase camera | the world greyed and cooled with the vignette, his ochre line running away up the lane, the HUD (Lundr, "the grove") |
| `hunt_lundr_camp` | 09:36; Kolbeinn cast at the table, the dogs kennelled | the plank table with the three clay casts and the coiled cord, the pole frame, Kolbeinn (`tiund_lagleader`) beside it, the forced wood behind |
| `ui_chart_ink_z1_tiund` | the InkZ1 atlas fake + `DebugTiund` | Mór's chart with Varðey, Lundr and Hagey hatched in madder (Lundr cross-hatched: tier 3), the legend's Hunters row |
| `ui_folk_tiund` | `DebugTiund` + the saga filled | the Folk leaf: "The Tíund: Reach 1: Measuring...", "Where they are hottest for you: Lundr (3), Hagey (2), Varðey (1)", the wall's sticks, "What they have learned: Lantern Season" (5 entries) |

Best files: `Saved/mini/shots/*_m6fin2.png` (the final build).

---

## 9. Results (mini, the final build)
All on the final build (`*_m6fin2`; the Lundr wood's density was lowered from 0.4 to 0.3 afterwards, a data-only change,
and the hunt_camp bench re-run: `m6fin3_bench1-3`).

### 9.1 The doctrine gate (`-HuntWallDemo -HuntTelemetry`)
```
[Hunt] reach=1
[Hunt] doctrine=lantern_season threshold day=0 23:15 (sticks=6 night=100% rolls=0 sparks=0 lowfast=0 unseen=0.0d) arrives day=2 23:15
[Hunt] doctrine=lantern_season arrived day=2 23:15 after=48.0h knarr=kaupangr_supply gear="fire-baskets and chain" camps=1
[Hunt] doctrine=lantern_season in the world: 5 chained fire-baskets round 1 camp(s), torches on every patrol after dark
[Hunt] stage=none ... heat=isle_vardey:0.00 reach=0 sticks=6 doctrines=1 pack=off[] breaks=0 roam=reach
```
### 9.2 Chapter III (`DragonFlight.Story.Saga`; `-Story=ch03 -StoryAutoplay -StoryTrace`)
```
[Story] AUTOPLAY PASS chapter=ch03 beats=14 ending=end_to_be_continued s=221.2      (New Saga -> the end of Ch III)
[Story] autoplay inspect 1/2 -> (4256, 6991) on foot ... inspect 3/3 -> (4268, 6992) on foot
[Story] hunt gear:fleyg / hunt gear:harpoon / hunt gear:sinker
[Hunt] hounds out (story) from (4232, 6993): 3 dog(s) Hríð, Él, Þoka, Gauti behind; the line has 7 points (newest 1 min old)
[Hunt] Hríð gives tongue: he is 37 m off, on his feet
[Hunt] the hounds lose the line at (4265, 6992): water or flight (breaks=1)
[Hunt] reach=1
```
### 9.3 A free-roam party (`-HuntHoundDemo`)
```
[Hunt] hound demo: on foot in the east lane, Lundr's heat 3.3
[Hunt] hounds out (free_roam) from (4230, 6962): 2 dog(s) Hríð, Él, Gauti behind; the line has 2 points (newest 0 min old)
[Hunt] free-roam party out from (4230, 6962): 2 hounds, reach=1 heat=3.3 spoor 307 m / 0 min old
[Hunt] Él gives tongue: he is 40 m off, on his feet
[Hunt] Hríð gives tongue: he is 40 m off, on his feet
[Hunt] hound demo: he wades the burn at (4290, 6282)
[Hunt] the hounds lose the line at (4380, 6984): water or flight (breaks=1)
[Hunt] hound demo done: breaks=1 pack=2          (150 s: the party still casting; it goes home at 2 breaks or 480 s)
```
(An earlier build launched a second party the moment the first was called in: the cooldown now runs from the recall and
a party walking home still counts as out.)

### 9.4 Gates
| Gate | Result |
|---|---|
| `-HuntSelfTest -NoSound` | `[HuntTest] golden PASS frames=600 fnv=5b00a2d3104d0978` |
| `-HuntSelfTest -NoSound -NoNeeds` | `[HuntTest] golden PASS frames=600 fnv=5b00a2d3104d0978` |
| `DragonFlight.*` | **25/25** Success (`DragonFlight.Story.Saga` through Ch III: `AUTOPLAY PASS chapter=ch03 beats=14 ending=end_to_be_continued s=221.2`; Hunt.Data counts the site's props; Hunt.Save keeps M2's Heat exactly) |
| `-HuntAutoplay -HuntAutoplayLoops=2` | `[HuntAuto] PASS t=484s ensures=0 knocks=2 (51.5-57.2) shoves=36 safe` |
| Bench `hunt_camp` (M5 34.7 ms, budget 36.2) | final build 27.6 / 27.5 fps (36.3 / 36.4 ms); wood 0.3: 36.2 / 36.3 / 36.4 ms; huntGT avg 0.21 ms (budget 1.80) PASS, peopleGT 0.16 PASS. **At the edge**: the same code with no wood measured 34.7 ms once and 36.0 ms three times on the same day (§10) |
| Bench `vardvik_village` (M5 29.2 ms) | 34.4 fps (29.1 ms), villageGT 0.29 ms |
| `make -C Tests/Core` | ALL PASS (28 binaries: + `test_stickwall` 8 cases, `test_scent` 7 cases) |
| `ip_grep`, `check_includes`, `check_ui_strings`, `Story/validate.py` | clean, clean (411 files), clean (1357 keys), pass (Ch III 45.8 min; saga 142.4 min; one warning: the chapter's first leg from the assumed spawn) |
| Regression 40-44 (`*_m6reg2` vs `*_wrF`, meanAbs) | 40 24.8, 40b 19.6, 41 23.0, 41b 16.1, 42a 10.3, 42b 11.9, 42c 7.6, 43 9.0, 43b 8.0, 44 26.3. Two M6a runs against each other: 40 3.5, 41 6.2, 44 13.9. Looked at side by side: the same shores, rocks and dragon; the water shots (40, 41, 44) carry different clouds in their reflections |

---

## 10. What is left for M6b, and risks
(Done in M6b: §11b-§22 below; what remains after M6b is §21.)

**Left for M6b** (ROADMAP M6's rest): Ch IV-V; gyrfalcon spotters (the rigged bird, also the sea eagle); hunt ships
(net-knarr, harpoon færing) and the supply knarr the doctrines' news rides on (the log line names it; nothing sails yet); the
beacon graph and relay; word-boats and fouling the wall with false sign (the stick's `bFalse` is there, nothing sets it);
fleyg-frames, drop-nets, net-curtains, lure-rings, wet hides and straw decoys (the doctrines that call for them are recorded
and arrive, but only Lantern Season and Lures and Silver change the world in M6a); the Ketill site kit; Reach 2 (net-men in
free-roam parties, falcon patrols); trackers on foot reading tracks (the habit map's snares and hides); footprint decals.

**Risks and what to look at**
- **Bench `hunt_camp` is at its budget's edge**: two runs on the final build in §9. Runs of the same build swing about
  1.5 ms on the mini (34.7 to 36.5 ms with no wood at all, 36.0 to 36.4 with it). A forced wood round the camp cost 4-24 ms
  (any trees in the bench camera's eastward view; a separate shadowless layer cost more in components): the wood is
  therefore only south of the camp (r 200, density 0.3, nothing within 150 m of the camp), where the chapter's set piece is.
  A denser or wider Lundr wood needs a cheaper tree (a HISM-impostor LOD) first.
- **Bracken**: the fern layer grows along the lanes (visible in `hunt_hounds_track`), but the set-piece patch round him
  does not read in `story_ch03_hounds_bracken`; the hunt's cover (perception) is there regardless. Worth a look in the editor.
- **The forced wood is a runtime override of the bake's moorland** (FIX_Terrain (b)1) for one site; the ground shader
  still paints Lundr's moor.
- **The hounds are procedural**: they trot, gallop, sniff and bay convincingly in stills; turning on the spot and slopes
  steeper than ~20 degrees are untested; no fur cards (a baked coat with strands in the normal map).
- **Regression 40-44**: the flight shots differ from `*_wrF` by 6-26 meanAbs; side by side the geometry, the dragon and the
  shores are the same and the difference is the clouds and their reflections on the water (40, 41 and 44 are mostly water).
  Lundr's changes are 10+ km away from all of them.
- **Gauti** wears `tiund_hornman` until M7 gives him his own body; no props in his hand (the horn pose only).
- **Story pacing**: Ch III's minimum path is 45.8 min (target ~50); the validator warns that the chapter's first leg is a
  137 s flight from the spawn it assumes (in play he flies in from Varðvík, ~3 min with the gannet and kittiwake incidents).
- **Saves**: the wall rides in the Hunt blob's optional `"wall"` member (version unchanged); an M5 save's Heat is carried in.

---

## 11. API for M6b
| For | Use |
|---|---|
| The wall | `UDragonHuntSubsystem::GetWall()` (`DragonCore::Hunt::Wall::StickWall`): `Record`, `AddHeat`, `GetHeat`, `HeatTier`, `ReachAt`, `Arrived(Doctrine)`, `GetDoctrine`, `Progress`, `Read()`, `TopHabitCells`, `Flyway`; `RecordSign`, `AddIslandHeat`, `IsWitnessedNow`, `SetStoryReach`, `GetReachAt` on the subsystem |
| Doctrine hardware | `IsDoctrineArrived(D)`; Lantern Season's pattern: `UpdateLanternSeason` spawns camp structures once arrived (`FHuntStructureDef::bChained`) |
| Dawn Raid | `GetWall().SetDawnRaidUnlocked(true)` after Ch VIII (a threshold held until then arrives two days later) |
| Hounds | `StartPack(Origin, Why, N, bStory)`, `RecallPack`, `KennelPack`, `StagePack`, `GetHounds`, `GetHandler`, `GetPackBreaks`, `GetSinceBayS`; flags `hounds.out`, `hounds.lost`, `hounds.bayed`, `hounds.thoka` |
| Scent | `GetScent()` (`DragonCore::Hunt::Scent::Trail`), `ScentGroundAt`, `GetWindToM`, `GetRain01`; `Scent::Step` for any other nose (a seal, a fox) |
| Story | `{"hunt":"reach:2"}` for Ch V; `quiet`/`wake`; `hounds`/`recall`; new commands go in `StoryCommand` and the three parsers (model, validator, Core fake) |
| Free roam | `PlanFreeRoam` (add Reach 2's net-men and falcon patrols there; the caps stay) |
| Sense mode | `UDragonSenseSubsystem` (add nets, snares and mist nets as outlines; the cage hinge) |
| Sites | `Data/Sites/<site>.json`: `wood`, `lanes`, `bracken`, `props` (with `gear`), `kennel` (Ketill's kit goes here) |
| Shots | `DragonHuntShotsM6` (the stage ids `m6_*`) |


---

# M6b: Chapters IV and V, Ketill, the gyrfalcons, the relay, the boats, the set gear, the word-boats

Status: **M6b implemented** (Act I complete: New Saga plays itself to the end of Chapter V). What is left is §21.
Inputs as M6a's, plus `STORY_BIBLE.md` §6.4 (gear and counterplay), §6.5 (fouling the wall), §6.7 (Ketill, ships), §7.3 Ragnfríðr,
§7.5 Ylva, §7.10 Gormlaith, §8 IV and V; `SYS_Hunters.md` §2 (traps), §3.8 (the relay), §5.3 (ships).
**The hard rules hold**: no flight-model code changed (the golden is untouched; the harpoon's drag is wing bind and weariness
through the restraint component, never a flight term); the dragon's look is not touched; nobody is hurt (the harpoon head is a
rolled-edge spade that cannot cut, its line works loose, snaps or burns; the falcon only marks; the seal pup is a lure and is
never hurt; the boats never sink; Ketill's crew are watchmen who call and point); original story (`ip_grep` clean); every asset
built here from scratch (Blender: the gyrfalcon, the seal pup, Bersi, twelve Norse kit pieces). No downloads, no purchases.

## 11b. What M6b delivers

| Scope (IMPL_M6 §10) | Where | Evidence |
|---|---|---|
| Ch IV, The Kettle | `Data/Story/chapters/ch04.json`, scenes `ch04_*`, `dialogue/en/ch04.json` | §19; `test_story_saga`; `DragonFlight.Story.Saga` |
| The Ketill site kit | `Data/Sites/ketill.json` (from `Tools/WorldBake/hunt_sites.py`), `Private/DragonHuntSites.cpp`, `Tools/VillageKit/kit_tiund.py` | §12; shots `hunt_ketill_*`, `story_ch04_*` |
| Gyrfalcon spotters (rigged bird; the sea-eagle base) | `Tools/Falcon/build_falcon.py`, `Public/DragonFalcon.h`, `Public/Core/DragonFalconCore.h` | `test_falcon` (6 cases); `hunt_falcon_cloud`; `[Falcon] ...` |
| Ch V, The Lure | `chapters/ch05.json`, scenes `ch05_*`, `dialogue/en/ch05.json`, `Data/Sites/hagey_lure.json` | §19 |
| The beacon relay (Hestr -> Steðji -> Varpa -> Ketill, outrun and douse) | `Public/Core/DragonBeaconCore.h`, `Private/DragonHuntBeacons.cpp`, Hunt.json `beacons` | `test_beacon` (4 cases); `story_ch05_beacon_chain_dusk` |
| Hunt ships v1 (net-knarr, harpoon færing, supply knarr; the harpoon's line and drogue) | `Public/Core/DragonShipCore.h`, `Public/DragonHuntShip.h` | `test_ships` (5 cases); `hunt_net_knarr`; `[Ship] ...` |
| Set gear: drop-nets, net-curtains, fleyg-frames (Bracketing pairs), the lure-ring, wet hides, straw decoys | `Public/Core/DragonTrapCore.h`, `Public/DragonHuntTrap.h` | `test_traps` (6 cases); `story_ch05_frames_bloom` |
| Word-boats and false sign (`Stick::bFalse`), trackers reading tracks, footprints | `StickWall::RecordFalse`, `Private/DragonWordBoats.cpp` | `test_stickwall` (+1 case) |
| Reach 2: falcon patrols, the relay lit by a roused lag, lure-rings with Lures and Silver | `TickFalcons`, `TickBeacons`, `UpdateDoctrineHardware` | §17 |
| Bench `kettle_night` | `DragonBench.cpp` | §20 |

---

## 12. Ketill, the Kettle (`Data/Sites/ketill.json`, `DragonHuntSites.cpp`)
- **From the bake.** `Tools/WorldBake/hunt_sites.py` reads the game heightmap (never writes it) and writes the site: the pit (floor
  ~90 m at (13065, 17110); rim 200-250 m), the **north-north-east rim crag** (13164, 16549; 221 m: the highest ground on the
  rim between bearings 5° and 45°), and the **spiral road**: 129 points coiling west round the north wall and down the west
  wall to the works (210 m to 94 m, each point on the wall's contour for its gradient, inside the rim, never over water: the
  bowl is open to the sea at Sundit in the south-west and the pit lake lies south of the works), then across the floor. 16
  braziers evenly along it, 3.5 m off its outer edge. The tar-boilers by the far ends of the two rope-walks (plots 422, 423), the
  pit's fog (r 560 m, top 173 m), Hettuskáli's floor height for the chart, and an `authored` block copied through (Bersi's pen,
  the falcons' blocks, the chart's place on the porch wall, the austringers' places, camp_ketill's crew).
- **camp_ketill.** Read into the hunt's `Def` before the camps spawn (not in `-HuntSelfTest`/`-HuntAutoplay`: M2's single camp
  there): ten people, all **watch** (one horn-man) at posts on the road with torches and at the Great Mew, the pen and the
  tar-boiler: nobody at Ketill throws a net. The M2 brains give them `?` and `!`, the horn, the encounter's Hold/Watch duties.
  Structures: the 16 braziers (`ADragonBrazier`: downwash snuffs them in 1.2 s), two `tarboiler_a`, `bearpen_a`, `stickchart_a`
  on the hall floor (18.4 m) with a 12 m lamp.
- **The night** (`{"hunt":"ketill:night"}`): every brazier lit; the camp's auto-relight is held off for Ketill so a snuffed
  brazier stays dark (`ketill.snuffed` counts them: the story's flag); the pit's `ULocalFogVolumeComponent` thick (height
  extinction 0.024; 0.005 on other nights, off by day and beyond 6 km); `FogVisAt` = 70 m inside it (the falcon). Tar smoke: puffs
  every 0.35 s per boiler within 2.5 km (darkened at night) and `SmokeAt` (a cone 28 m wide at the foot, 70 m tall) that hides
  him from the falcon. Lit braziers past their flames' 250 m are glow sprites out to 4 km (sized with distance).
- **The kit** (`Tools/VillageKit/kit_tiund.py`, built by `kit_norse.py`, imported with the village: `-VillageOnly
  -VillageMeshes=...`): `bearpen_a` (dry-stone pen, oak gate, chain post), `tarboiler_a` (iron cauldron on sooted stones, tripod,
  casks), `stickchart_a` (the sealskin chart: the isles inked from their real positions, sticks pegged in clusters, a fresh pale
  cluster at Síldargrunn). Bersi (`white_bear.glb`, Blender) sways in his pen (the captive bear's weave, never still); five
  tribute gyrfalcons on blocks at the mews (`gyrfalcon_perched.glb`). The works themselves (Hettuskáli, six mews, the Great Mew
  going up, rope-walks, sling frames, net racks) are M3's `works_ketill` plots.

## 13. The beacon relay (`DragonBeaconCore.h`, `DragonHuntBeacons.cpp`)
Hunt.json's `beacons` (hunt_sites.py): Hestr (stack top), Steðji (stack top), Varpa (cairn_varpa), Ketill (the north rim; an owl
keeper), Lundr (the drag-road's bluff), Hagey (cairn_hagey); edges where two pyres see each other (< 12 km, the line clear of the
ground with the earth's curve): Hestr-Steðji 11.3 km, Steðji-Varpa, Varpa-Ketill, Hestr-Lundr. A post: Cold -> (a neighbour lit)
Noticing for 30 + 20·rand s (x2.5 at night unless an owl; the keeper sees it with chance 1 clear / 0.5 overcast / 0.2 fog, else
looks again 25 s on) -> Catching 10 s (the tinder; rain may put it out) -> Lit (its neighbours start noticing). **Douse**: within 14
m, below 22 m and 14 m/s, wet ≥ 0.55 (a skim first): 2 s over a cold or catching pyre, 5 s over a blaze: Doused, the chain stops.
A spark within 6 m lights a cold pyre. Lit at Ketill: the Tíund knows (`relay.ketill`) and net-knarrs come. The fires are
ADragonHearths' beacons (`AddBeacon` for posts that are not Places.json cairns; `cairn_b` meshes there) and big far glows (and a
smoke column by day) out to 20 km. Reach 2: a roused lag lights the nearest cold post within 2.5 km (20 min apart).

## 14. Boats (`DragonShipCore.h`, `DragonHuntShip.h`)
Kinematic: route over water at least `MinDepthM` deep (knarr 3 m, færing 1 m: `PlanRoute` straight or an A* over 60-120 m cells,
string-pulled), turn rate speed/radius (oars give a minimum), exact bounded speed changes, a depth probe ahead stops it at the
shallows. The body rides `ADragonSea::SurfaceM` at its waterline, pitched and rolled to the swell under bow, stern and beam, heeled
in turns; it never sinks. Kinds: **net-knarr** (`knarr_a`: 16.5 m clinker hull, high stems, half-decks, the net-pen in the hold,
the striped wadmal sail set, shrouds, two drop-net spars a side), **supply knarr** (`knarr_b`: casks, bales, crates), **harpoon
færing** (`sexaering_a`: six oars rowed in code round their tholes, the harpooner's rest with two barbless spade-harpoons, the
coiled line, two sealskin drogues), **word-boat** (M3's `faering_a`). Crews are IMPL_People2's skeletal people on their seats
(hood-men; islanders in a word-boat), rowers seated, the harpooner standing and throwing.
- **The chase** (`LaunchChase`): knarrs and færings from deep water near the start, re-routed every 4 s for the sea under his
  line of flight; lost when every boat is blocked, > 2.5 km off or has no route for 8 s, or he is over the skerries (< 3 m) and the
  knarrs cannot come (`boats.lost`; Heat +2 "escaped"; they row home).
- **The harpoon** (a færing within 45 m, he below 25 m, Bind live, 8 s between throws): a HandNet-kind hit on a wing at 0.6 bind
  (the head tangled in the webbing) and `Ship::Tether`: a 45 m walrus-hide line to a sealskin drogue dragged across the sea; taut,
  it tires him (weariness 0.35/s x its drag); a hard climb with the drogue lifted snaps it, a dive frees the head, a spark burns
  the line, it works loose after 75 s. Drawn as a sagging cord.
- **The supply knarr** (`ScheduleSupplyKnarr`): when a doctrine's threshold is crossed it sails from Kaupangr's harbour for the
  first camp's shore on the **game clock** (it departs at the threshold and makes harbour as the doctrine arrives, 48 game hours
  later: ~4 m/s in normal play), logged `[Ship] supply knarr kaupangr_supply sails ...` and `... made harbour ...`.

## 15. Set gear (`DragonTrapCore.h`, `DragonHuntTrap.h`)
- **Drop-nets** over the logged boil-sites (`{"hunt":"dropnets:on"}`: two at Síldargrunn, one at the Hagey boil): a 22 m square
  7 m over the sea between two moored spars (`dropspar_a`). A plunge inside it (or low under its edge) brings it down: a throw-net
  over his body (Bind live) or he slips it. The wet cords glint toward a low sun (`GlintAt`: drawn paler).
- **Net-curtains** (Curtains, arrived): across the busiest flyway cell, 280 m wide, 2-42 m up between two guyed posts
  (`curtainpost_a`); flown through below 140 m/s both wings take 20 + 0.35 v; above it tears, loud. Over it, or under it at sea level.
- **Fleyg-frames** (the M3 sling frame, `slingframe_a`): sight within 220 m (a clear line over the heightfield), wind 3.2 s (the
  crank-ratchet: `DragonStorySfx::FrameCrank`), throw a fleyg-net at his lead at 60 m/s (`Trap::Lead`, an arc added), reload 14 s;
  a broken line lets the wind-up down; a spark within 5 m jams the skein 45 s. **Bracketing** (arrived): the partner's net goes
  12 m to the side he would roll to.
- **The lure-ring** (`lure:arm`): the pup on the strand, the tether stake, frames hidden until cued, the herring boats idling in a
  crescent. He comes down inside 38 m: the frames are cued (`lure.sprung`). On foot at the stake he bites the tether through: the
  pup goes into the surf unhurt (`lure.cut`).
- **Wet hides and straw decoys** (Hides and Straw, arrived): four `hide_a` round each camp (a spark on a wet hide hisses; they dry
  in sun and wind over game hours), two `decoy_a` (straw body, sailcloth wings on poles) 150 m out.
- `bind.taken` / `bind.shed` flags count his Bind rising from 0 and falling to 0 (the story's "out of the net").

## 16. The gyrfalcon (`Tools/Falcon/build_falcon.py`, `DragonFalconCore.h`, `DragonFalcon.h`)
- **The bird** (Blender 4.5, from scratch): a female white-morph gyrfalcon, 0.58 m long, 1.28 m across. Body, head and trousers
  from metaballs (a deep breast, a round head, the cheeks) remeshed; the wings built as true airfoil shells from a falcon planform
  (broad at the base, long, tapering to a sharp point: no slotted fingers; 12 secondaries' and 10 primaries' tips notched into the
  trailing edge, camber and dihedral); the long, rounded tail a thin fan; a hooked raptor beak (the upper mandible curling over a
  point); yellow feet tucked. Plumage baked from a procedural material in the bird's own frame (1024): white, the back, upper
  wings and tail barred with slate dashes and arrowheads broken by a voronoi, sparse drops beneath, dark primary tips, a faint
  malar stripe, a horn-blue beak with a dark tip, a yellow cere and eye-ring, dark eyes; feather rows and vanes in the normal
  map. A 21-bone armature (root, pelvis, chest, neck, head, two tail bones; humerus, forearm, hand, primaries, thigh, foot a
  side) with analytic weights (span bands across the wing joints, two-bone blends on the body). `SK_Gyrfalcon` (LOD1 at 30 %)
  through `builder -HoundOnly` onto `M_PersonOutfit`. The **perched** bird is the same mesh folded in the script (the hand's
  primaries along the back to the tail, the arm tucked, the body raised 55° on its feet, the head brought back level), so it
  shares the plumage: `gyrfalcon_perched.glb` with the hunt kit. (The sea eagle, M8+, is this rig with another planform.)
- **Her body in the game** (`ADragonFalcon`, a poseable mesh): a falcon's quick, stiff beat (2.8-4.5 Hz by effort, the
  downstroke 58 % of it) driven at the humerus with the forearm, hand and primaries following later (the wave along the wing),
  the hand flicked back on the upstroke; a glide in slight dihedral with the hand flexing; the stoop with the arm swept back and
  the hand folded; the body pitched by the climb and banked into her circle; the head held level and turned toward him.
- **Her mind** (`Falcon::Step`, 0.1 s sub-steps, an exact exponential steer: the same flight at 3 and 60 fps): Block (on the fist
  or a block) -> Climb (cast off) -> **Mark** (waiting on: circling 70 m round and 55 m above where he is, led by his velocity;
  every crew within 2 km knows where he is: a noise at his place, a stick, Heat) -> **Lost** (unseen 5 s: rings up wider and
  higher over where she lost him for 25 s) -> Return (to the fist) -> Block. **Sight**: 2 km in clear air; in the cloud deck (he is
  above its base and the cover ≥ 0.55) only within 45 m, and she holds 25 m under the base; in thick tar smoke only within 25 m; in
  the pit's fog 70 m; under trees 40 m. A spark burst 3-30 m from her (never at her: the mercy fuse) **flushes** her home; she
  will not go up for 120 s. Belled: a synthesized jingle of two hawk-bells on each hard beat within 450 m.
- **In the world**: Fǫnn (`{"hunt":"falcon:fonn"}`: cast off Ragnfríðr's fist where the story has put her); Reach 2 patrols from
  a camp within 2.5 km of him when its isle's Heat ≥ 2 (15 min apart; never in unattended runs). Flags `falcon.up`,
  `falcon.marking`, `falcon.lost`, `falcon.home`; a marking falcon counts as a witness for the wall.

## 17. Hagey, word-boats, false sign, trackers, footprints, Reach 2
- **The lure on Hagey** (`Data/Sites/hagey_lure.json`): Hagey's own landing below the crofts on its south shore (-2600, 11100;
  the only low strand the isle has: its other shores are cliff), the pup 8 m up the strand, the stake beside it, the ring (r 38)
  round it reaching into the shallows, three frames 95-110 m up the rough ground behind facing the sea, the boil 140 m out, the
  five boats' crescent 150 m beyond it, the skerry field 1.5 km south (shallows 0.3-2.5 m), Gormlaith's croft 400 m above.
- **Word-boats**: every 3 game hours (once Reach ≥ 1) each Kin or Fearful settlement with a landing sends a færing (one islander)
  to its nearest Tíund camp by a route over the sea. On arrival a **Kin** isle's word is false: a beach on its own shore far
  from him (`RecordFalse`: Sighting and Landing, moving the habit map and the flyways, teaching no doctrine); a **Fearful** isle's
  is true (where he is). His own decoy **wing-marks** laid on a beach where the habit map is empty and nobody sees him are false
  sign too. The Folk page's stick count is true sticks; `Read().Fouled` counts the false (telemetry `false=`).
- **Trackers**: while Gauti is out, a readable track (the trail's ground life, rain thirds it) within 25 m of him becomes a
  "tracks read" stick, one every 20 s.
- **Footprints**: four decals a print (the pad and three toes, M_Scorch with its glow off) where the ground keeps a track, a ring
  of 24 prints, fading with the track's life, hidden beyond 350 m.
- **Reach 2** (`{"hunt":"reach:2"}`, Ch V's end): falcon patrols (§16), the relay lit by a roused lag (§13), lure-rings once Lures
  and Silver has come (§15), and M6a's free-roam hound parties. Net-men in free-roam parties are left for M8 (§21).

## 18. The Norse kit for M6b (`Tools/VillageKit/kit_tiund.py`) and the animals
Twelve pieces built by `kit_norse.py --only ...` on the village's own materials (plus three flat ones: undyed wadmal, madder red,
a soaked ox-hide): `knarr_a`, `knarr_b`, `sexaering_a`, `oar_a`, `bearpen_a`, `tarboiler_a`, `stickchart_a`, `hide_a`, `decoy_a`,
`dropspar_a`, `curtainpost_a`, `lurestake_a` (`Data/Village/*.glb`, gitignored; `kit_norse_stats.json` and
`kit_norse_sockets.json` tracked). Hulls are real overlapping clinker strakes on a knarr's lines (16.5 x 4.6 x 1.95 m, the sheer
rising 1.25 m to stems that curl in), ribs, the keel, half-decks, a steering oar on the starboard quarter, a bellied square
sail of eight cloths (every other one madder red) on its yard with roped seams. The fleyg-frames are M3's `slingframe_a`.
`Tools/Wildlife/build_m6b_animals.py`: the seal pup (a grey-seal pup in its white birth-coat, lying on its belly, head up, big
dark eyes, whisker pads) and Bersi (a big white bear standing four-square, the long low neck and small head, black nose and
claws), metaball bodies remeshed with a ragged fur displacement and a baked coat, into `Data/Hunt` (the hunt kit's import).

## 19. Chapters IV and V
### 19.1 The story's M6b hunt commands
`{"hunt":"..."}`: `ketill:night|day`, `snuff:N` (autoplay: the next N lit braziers on the road, through the light subsystem's own
snuff), `falcon:fonn|recall`, `dropnets:on|off`, `lure:arm|off|spring`, `relay:<post>` (its tinder lit) and `relay:off`,
`douse:next` (autoplay: the next post the fire would reach), `boats:chase|home`. Known to the model (`DragonStoryModel.cpp`), the
validator and the Core saga's fake (which sets the flags as the game does: Fǫnn lost on a climb above 1,200 m, the boats lost on a
long run with them out). Flags the game sets: `ketill.snuffed`, `falcon.up|marking|lost|home`, `intel.tithe` (the story),
`dropnet.fell`, `lure.sprung|cut`, `frames.loosed`, `bind.taken|shed`, `relay.lit|doused|ketill`, `harpoon.struck|free`,
`boats.out|lost`.

### 19.2 Chapter IV: The Kettle (`ch04`, June, low overcast, 23:06 on, weather held)
| Beat | Type | What happens |
|---|---|---|
| b01_kettle | custom | `ketill:night`; silence; to Steðji (the approach lookout) |
| b02_lookout | custom | on Steðji's top, still 3 s |
| b03_rim | custom | scene `ch04_lookout` (the Kettle's glow on the horizon SSE, telephoto); to the NNE rim crag, landed 2 s |
| b04_pit | custom | scene `ch04_pit`: the braziers coiling down into the fog, the watch's voices |
| b05_snuff | custom | four braziers on the road snuffed (`ketill.snuffed` ≥ 4; autoplay `snuff:4`) |
| b06_marks | recon | the Great Mew, the mews, Bersi's pen (r 40); Lore "The Great Mew", "Bersi" |
| b07_teach | listen | Ragnfríðr and Ylva at the mews: "You don't break a hawk. You wait it out." ... |
| b08_hall | custom | over the south rim to Hettuskáli's porch, on foot and still 3 s within 16 m |
| b09_wall | custom | scene `ch04_stickwall`: the chart by its lamp, the fresh cluster at the Shoal; `intel.tithe`; the toast "Tithe Intel"; Lore "The stick-wall" |
| b10_spotter | custom | Ylva shouts, Ragnfríðr casts Fǫnn (`falcon:fonn`, scene `ch04_fonn`); lose her (`falcon.lost`; autoplay: into the cloud deck at 1,400 m) |
| b11_out | escape | 2.2 km from the pit |
| b12_sticks | custom | scene `ch04_sticks`: "It snuffs lights." "And it goes high." "Then cut them deep." `ketill:day` |

### 19.3 Chapter V: The Lure (`ch05`, June, fair, 20:06 on; dusk from the relay)
| Beat | Type | What happens |
|---|---|---|
| b01_hunger | custom | `dropnets:on`; to the Shoal (autoplay: fed 35) |
| b02_glint | custom | scene `ch05_glint`: the drop-nets over the Shoal into the low sun, a net-man hanging them; Lore "Drop-nets" |
| b03_clean | search | `lure:arm`; gannets diving far off: Hagey's bay (warmth, compass at 60 s, precise at 150 s) |
| b04_pattern | recon | from high: the frames' straight lines, the boats' crescent, the ring's floats (2 of 3) |
| b05_bait | custom | `hunt_capture` set (Bind live); the pup on the strand: inside the ring (`lure.sprung`) or the tether cut (`lure.cut`) |
| b06_frames | custom | the toast "Bind"; the frames wind and throw; a net shed (`bind.shed`); Lore "Bind" |
| b07_relay | choice | dusk; `relay:hestr`, scene `ch05_relay`; doused (`relay.doused`, autoplay `douse:next`) or the Kettle lit (`relay.ketill`); Lore "The beacon relay" |
| b08a/b | custom | the keeper's line; `boats:chase` |
| b09_skerries | custom | lose the boats over the skerries (`boats.lost`; autoplay: low over the reefs) |
| b10_witness | custom | Gormlaith and her household at the croft, scene `ch05_witness` ("A Dhia! ... It drew them off the bay"); Regard Hagey +4 |
| b11_reach | custom | `reach:2`, the gear lifted, the toast "The Set"; `ch05_complete` -> `end_to_be_continued` (now closing ch05) |

Bodies (IMPL_People2's nine until M7): Ragnfríðr `islander_gaelwoman`, Ylva `islander_woman`, Gormlaith `islander_gaelwoman`,
her household `islander_woman` and `islander_oldman`, the keeper `tiund_watch`, the net-man `tiund_netthrower`.

Pacing (validator): Ch IV **58.7 min**, Ch V **54.1 min**; **Act I (Ch I-V) 242.9 min**; the saga from New Saga **255.2 min**
(Prologue 12.2, I 41.1, II 43.2, III 45.8, IV 58.7, V 54.1); no 90 s gaps (the long legs list incidents). Warnings: each
chapter's first leg from the assumed spawn; one two-card subtitle (Ragnfríðr's "three nights" line, the bible's own).

## 20. Results (mini, the final build: gates `fin_*`, tests `m6b_fin_test`, shots `*_m6bfin`, regression `*_m6breg`)

### 20.1 AutoShots
`Tools/mini.sh shot hunt_ketill+story_ch04+story_ch05+hunt_falcon+hunt_net_knarr TAG` (planned by `DragonHuntShotsM6b`; the
PhotoDirector's hunt gallery predicate now includes `story_ch04`/`story_ch05`). Every one was fetched and looked at:

| Shot | Staging | What it shows |
|---|---|---|
| `hunt_ketill_overview` | day; from above the NNE rim looking down into the pit | the works on the pit floor by the lake: Bersi's pen, the tar-boilers' smoke, the mews, the rope-walk |
| `hunt_ketill_marks` | 21:24; over the mews | Bersi's dry-stone pen and the tar-boiler's black smoke, the mews' huts, the Great Mew's frame, the rope-walk |
| `hunt_ketill_hall` | (check shot) Hettuskáli's porch | the hall's door and the chart's lamp |
| `story_ch04_braziers_fog` | 23:36, fog; the dragon posed on the road; camera off the road's outer edge | the spiral road's braziers lit down the pit wall in the dusk murk, the dragon on the road between two of them |
| `story_ch04_stickwall` | the chart by its lamp, the camera at the porch wall | the sealskin chart: the isles inked, sticks pegged in clusters (the fresh pale cluster at the Shoal) between the porch posts |
| `hunt_falcon_cloud` | the falcon posed against the cloud deck, camera below her | a white, slate-barred gyrfalcon from below, long pointed wings, the tail fanned |
| `story_ch05_frames_bloom` | 20:06; the ring, the dragon low over the strand, frames loosed | the dragon (his own colours) over Hagey's landing, fleyg-nets in the air, the frames on the ground behind |
| `story_ch05_beacon_chain_dusk` | 21:54; Hestr, Steðji and Varpa forced lit; from above Hestr | the near pyre with its smoke, two far beacons as glows across the sea under the red dusk |
| `hunt_net_knarr` | a net-knarr staged on the sea | a clinker knarr with its striped wadmal sail, stems, shrouds and crew |

Honest reads: the knarr, the chart, the beacon chain, the pen and the hall read well. `story_ch04_braziers_fog` reads as late
dusk murk more than fog, and the dragon is small in it. The falcon from below reads as a white long-winged raptor at
distance (closer, the barring and the hooked beak show; at this range it could pass for a large gull). In
`story_ch05_frames_bloom` the landing's ground ends in a hard-edged flat shelf at the waterline: the bake's heightfield at
Hagey's landing (not changed: the gameplay heightfield is out of scope).

### 20.2 Chapters IV and V (`DragonFlight.Story.Saga`: New Saga to the end of Ch V)
```
[Story] AUTOPLAY PASS chapter=ch05 beats=11 ending=end_to_be_continued s=330.1
[Hunt] ketill night on: 16 braziers on the spiral road, the pit's fog thick
[Hunt] ketill: 4 of 16 braziers on the road dark
[Falcon] rig bound: 20 bones, span bone 42.5 units (x1.00 to cm) ...
[Falcon] Fǫnn is cast off at (13128, 17641, 20), belled (the story)
[Falcon] Fǫnn has lost him in the cloud deck (he is at 1311 m; she rings up at 76 m)
[Hunt] ketill night off: 16 braziers on the spiral road, the pit's fog thin
[Hunt] drop-nets hung over 3 logged boil-site(s)
[Falcon] Fǫnn is home on the fist after 19 s up
[Hunt] relay: beacon_hestr's tinder lit (story)
[Hunt] relay: beacon_hestr doused (autoplay)
[Ship] chase out (story) from (-2441, 11310): 2 net-knarr(s), 2 harpoon faering(s)
[Ship] the boats have lost him (4 of 4 blocked by the reefs or left behind)
[Ship] the boats are called home (lost him)
[Hunt] drop-nets taken in over 3 logged boil-site(s)
[Ship] supply knarr kaupangr_supply sails from Kaupangr for camp_lundr with lures_and_silver's gear: 18.1 km, 1 legs, makes harbour in 48 game hours
```

### 20.3 The doctrine gate and the supply knarr (`-HuntWallDemo -HuntWallDemoQuit -HuntTelemetry`)
```
[Hunt] doctrine=lantern_season threshold day=1 23:15 (sticks=6 night=100% rolls=0 sparks=0 lowfast=0 unseen=0.0d) arrives day=3 23:15
[Ship] supply knarr kaupangr_supply sails from Kaupangr for camp_lundr with lantern_season's gear: 18.1 km, 1 legs, makes harbour in 48 game hours
[Ship] supply knarr kaupangr_supply made harbour off camp_lundr (lantern_season's gear ashore)
[Hunt] doctrine=lantern_season arrived day=3 23:15 after=48.0h knarr=kaupangr_supply gear="fire-baskets and chain" camps=2
[Hunt] doctrine=lantern_season in the world: 10 chained fire-baskets round 2 camp(s), torches on every patrol after dark
```
(`camps=2`: camp_ketill is a camp now; its watch carries torches like any patrol.)

### 20.4 Gates (the final build)
| Gate | Result |
|---|---|
| `-HuntSelfTest -NoSound` | `[HuntTest] golden PASS frames=600 fnv=5b00a2d3104d0978` |
| `-HuntSelfTest -NoSound -NoNeeds` | `[HuntTest] golden PASS frames=600 fnv=5b00a2d3104d0978` |
| `DragonFlight.*` | **25/25** Success, EXIT CODE 0 (`DragonFlight.Story.Saga` New Saga through Ch V: `AUTOPLAY PASS chapter=ch05 beats=11 ending=end_to_be_continued s=329.7`; Hunt.Data counts camp_ketill (no road) and M6b's extra structures) |
| `-HuntAutoplay -HuntAutoplayLoops=2` | `[HuntAuto] PASS t=480s ensures=0 knocks=2 (64.0-72.7) shoves=34 safe` |
| Bench `hunt_camp` (budget 36.4 ms) | 27.6 / 28.8 fps (**36.3 / 34.7 ms**); huntGT 0.266 / 0.259 ms (budget 1.80) PASS; peopleGT 0.160 / 0.165 PASS |
| Bench `vardvik_village` (budget 30.6 ms) | 34.6 fps (**28.9 ms**), villageGT 0.289 ms |
| Bench `kettle_night` (new; budget below) | 16.6 / 16.5 fps (**60.3 / 60.4 ms**), huntGT 0.162 / 0.155 ms (max 0.6), 18 people |
| `make -C Tests/Core` | ALL PASS (32 binaries: + `test_falcon` 6, `test_beacon` 4, `test_ships` 5, `test_traps` 6 cases; `test_stickwall` +1) |
| `ip_grep`, `check_includes`, `check_ui_strings`, `Story/validate.py` | clean (509 files), clean (430 files), clean (1357 keys), pass (4 warnings: three first legs from the assumed spawn, one two-card subtitle) |
| Regression 40-44 | `*_m6breg` vs `*_wrF` meanAbs: 40 11.0, 40b 14.3, 41 13.7, 41b 6.8, 42a 7.4, 42b 3.9, 42c 3.7, 43 2.9, 43b 7.6, 44 18.5 (all at or below M6a's own 24.8/19.6/23.0/16.1/10.3/11.9/7.6/9.0/8.0/26.3). Side by side: the same shores, rocks and dragon (red fin in 42a-c and 43b; in 43 the fin is edge-on at the captured frame, as in `43_walk_m5reg`); the water shots differ in cloud reflections |

**The `kettle_night` budget.** The same view with the hunt off (`-NoHunt`) is **57.4 ms**: ProfileGPU there puts 27.7 ms in
Nanite's main-pass HW rasterize (the pit's ground cover and works seen from 45 m) and 6.4 ms in the overcast's cloud shadow:
the world's cost, not M6b's. M6b's is **+2.5-3.0 ms** (60.3 ms) and the hunt's game thread 0.16 ms; the fog and the tar smoke are
inside the run-to-run noise (`-KettleNoFog` 60.0, `-KettleNoSmoke` 60.0, both 59.8 ms). Budget: **kettle_night ≤ the `-NoHunt`
run + 4 ms (≈ 61.5 ms) and huntGT ≤ 1.0 ms**. The world's 57 ms at Ketill is a risk for Ch VIII (§21).

## 21. What is left after M6b, and risks
**Left** (for M7/M8 or a polish pass):
- **Bodies**: Ragnfríðr, Ylva, Gormlaith and her household wear IMPL_People2's islander bodies until M7 gives them their own
  (no falconer's glove: Fǫnn is cast from where Ragnfríðr stands). The seal pup and Bersi are static meshes (the pup rocks
  and cries; Bersi sways in place: no walk cycle).
- **Net-men in free-roam parties** (Reach 2): not added; Reach 2 brings falcon patrols, the relay lit by roused lags and
  lure-rings, with M6a's hound parties. `PlanFreeRoam` is where they go (M8).
- **Sense mode** does not outline nets, curtains, drop-nets or frames yet (`UDragonSenseSubsystem`).
- **Hagey has no dunes**: the lure is on its south landing below the crofts (the only low strand); the chapter's `dunes`
  recon point is the strand's top. The beat text says "the rough ground behind".
- **Simplifications**: the drop-net/curtain/frame nets are flat procedural sheets (12 slots, one material) and a cord, not
  cloth; word-boats and the supply knarr sail on the game clock and are not simulated off-camera beyond their route; curtains
  go across the top flyway cell only; footprints use `M_Scorch` (glow off) as their decal; the harpoon's drogue is drawn as the
  line's end, not a mesh of its own.
- **The F8 free-roam capture report** (what caught him, where) is not done; capture in free roam uses M2's existing flow.
- **Ketill's works** (Hettuskáli, the six mews, the Great Mew's frame, the rope-walks) are M3's landmarks and plots: M6b adds
  the pen, the tar-boilers, the chart, the braziers, the falcons on their blocks and Bersi, but no new building.

**Risks**
- (**Pass 2**: the cause was the landscape grass - on the pit lake's bed, and seen from 45 m up; kettle_night is now
  ~35 ms: `FIX_Pass2.md` §2.)
- **Bench `kettle_night` is GPU-bound by the world, not M6b**: 57.4 ms with the hunt off (`-NoHunt`) at the bench's
  view over the pit floor; ProfileGPU puts 27.7 ms in Nanite's main-pass HW rasterize and 6.4 ms in the cloud shadow (the
  overcast). M6b adds 2.4-2.6 ms (60.0 ms), its fog and tar smoke within the run-to-run noise (`-KettleNoFog`,
  `-KettleNoSmoke`: 60.0 / 60.0 / 59.8 ms). The pit's ground cover (or the works' meshes) should be looked at in the editor
  before Ch VIII brings him back for a whole chapter.
- **Bench `hunt_camp`** stays at its edge (35.7 / 36.4 ms on the final build, budget 36.4): nothing M6b spawns is within its view
  (camp_ketill and Hagey are 13 km and 7 km away; the M6b tick is 0.0x ms there).
- **The relay's timing** (30-50 s a post, x2.5 at night) is tuned so the douse is possible but not easy on the default stamina
  of M4a's needs; with `-NoNeeds` it is easy. Untested by a person.
- **The falcon** reads as a white gyrfalcon in stills and flight; at very close range the wing's feather tips are notched
  geometry and a baked normal map, not cards.
- **Not exercised end to end by the automated runs**: the harpoon strike and its tether, the drop-net falling on a plunge,
  the net-curtain, Bracketing's paired frames, word-boat arrivals and Gauti reading tracks run in code (and their Core parts
  in `test_ships`/`test_traps`/`test_stickwall`) but the saga's autoplay drives the beats through their flags (`lure:spring`,
  `douse:next`, `bind.shed`), so none of them fired in a logged run. They need a person flying them.
  (**Pass 2**: all of them now run in the game under scripted scenarios, `DragonFlight.Hunt.Scenario.*` /
  `-HuntScenario=all`; the bugs they found are fixed: `FIX_Pass2.md` §1.)
- **Shots to improve**: `story_ch04_braziers_fog` (dusk, not night fog; the dragon small) and the falcon at distance (§20.1).
- **Story pacing**: Ch IV 58.7 and Ch V 54.1 min (targets ~50) on the minimum path: the snuff and the relay pars carry it; Act
  I 242.9 min (target 260 ± 30).

## 22. API for M8 (Act II)
| For | Use |
|---|---|
| A new site | `Data/Sites/<site>.json` written by `Tools/WorldBake/hunt_sites.py` (add a function; keep hand-placed parts in its `authored` block); read in `UDragonHuntSubsystem::LoadM6bSites` (a site's crew becomes a camp in `Def` before the camps spawn) |
| Points for shots and scenes | `GetM6bPoint(FName)` (pit, rim, great_mew, mews, bear_pen, hall, chart, ylva, ragnfridr, bay, pup, ring, boil, skerries, croft, frameN, road0/1), `GetKetillRoad()` |
| Ketill's night | `{"hunt":"ketill:night|day"}`, `IsKetillNight`, `GetKetillSnuffed`, `SmokeAt`, `FogVisAt` (Ch VIII's captivity and Ch XI's Thing reuse the site) |
| Falcons (and the sea eagle) | `LaunchFalcon(Id, From, bStory)`, `RecallFalcons`, `IsFalconMarking`, `GetFalcons`; `DragonCore::Hunt::Falcon` (another `Params` for a sea eagle: slower, broader circles); `ADragonFalcon` (a new planform: `build_falcon.py`'s `wing_outline`) |
| The relay | `IgniteBeacon(PostId, Why)`, `CountBeaconsLit`; Hunt.json `beacons` (add posts in `hunt_sites.py`; edges are recomputed); Ch IX's false codes: `Relay::Force` |
| Boats | `LaunchChase(From, Knarrs, Faerings, Why)`, `CallBoatsHome`, `CountShips(Role)`, `DebugSpawnShip`; `Ship::PlanRoute` / `Step` / `Tether` (the windlass line of Act III is a `Tether` anchored to a ship) |
| Set gear | `SetDropNets`, `ArmLure` / `SpringLure`, `UpdateDoctrineHardware` (Curtains, Bracketing, Hides and Straw, Lures and Silver); `DragonCore::Hunt::Trap` (mist nets across Fuglabjarg's narrows are a `Curtain`) |
| False sign | `StickWall::RecordFalse`, `Read().Fouled`, `GetFalseSticks()`; Ch VII's "caught fouling twice" reads the false sticks' islands |
| Flags | §19.1 |
| Shots | `DragonHuntShotsM6b` (the stage ids `m6b_*`) |
| Bench | `kettle_night` (`-Bench -BenchOnly=kettle_night`) |
