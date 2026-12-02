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
