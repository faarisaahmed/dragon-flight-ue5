# FIX_WorldRealism: basalt cliffs, sea stacks, Varðvík's ground, Mór's cairn

Status: **applied** on `aaa-upgrade` between M5 and M6 (2026-12-02). Builds on FIX_Terrain (hex tiling, the moor mosaic,
camp wear, `ClumpOrganic`); none of that is touched except the fell heath tint.

User feedback: the game should look *super realistic*. The AutoShots showed: sea stacks and cliffs as smooth stretched cones
with a dark furry smear and green caps; Varðvík's villagers standing on near-vertical slopes under a purple fell; white
chunks floating round Mór's cairn and Mór a lit blob; and the known debts (the lair's painted back wall, the creel's
invisible passenger, white hearth domes and a yellow fire blob).

## 1. Diagnosis

| Symptom | Cause |
|---|---|
| Cliffs a uniform dark, furry smear | The Cliff layer was Poly Haven `seaside_rock`: a flat, granular 2-3 m rock surface with no structure, triplanar at 14 m and 63 m (4-30x its real size). Its "crag" pattern and runoff streaks were sampled along the face's horizontal tangent `dot(pm.xy, tg)`: on any curved face (every stack) that coordinate spins with the normal (kilometres of texture per metre of rock), so the mips averaged it to a flat smear. |
| Cones | The stacks are cones in the 5.5 m heightfield (`Tools/WorldBake/cliffs.mjs` stage `stacks`). Reshaping them means a new bake and a landscape rebuild, and the lairs (Snælda stands on a stack), Places.json heights and the colonies are fitted to it: not done (see §5). |
| Villagers on 40-70 degree banks | `StageVillagers` put them on a ring round Naust-torg with no ground test; the ring round the 12 m shelf runs up 40-70 degree banks. Separately, 291 of Settlements.json's 993 path nodes lie on ground steeper than 34 degrees (straight runs up the faces between the shelves). |
| "Purple heath" | The fell heath tint (`fell`, above ~105 m) lerped to (0.15, 0.10, 0.12): violet under the summer night's pink sky. |
| White chunks round Mór | Scatter rocks wearing **snow caps**: `M_Surface`'s weathering put rock snow ~50 m lower than the ground shader's snow (`smoothstep(snowL-25, snowL+30, z)` against the ground's `smoothstep(snowL-40, snowL+60, h + nz*70)`, `nz` ~ -0.63). Varðfell's summit (500 m) is just over the 480 m line: every boulder there wore a white cap on bare turf, and against the black night ground they read as floating flakes. |
| Mór a blob, the cairn a dome | The camera stood 8 m up the summit knoll looking down past her: the knoll, lit by the beacon, filled the frame as a dome; she was at its edge, the built cairn (`cairn_b`, 5 m of coursed stone) out of the picture. |
| Lair back wall a painted plane | The cleft's ground-level back pieces are a `mountainside` scan stretched 1.7x wide and a `coastal_cliff_02` strip scaled 0.6 x 0.7: one flat, smeared plane behind the bed. |
| Creel passenger invisible | Not invisible: seated too low (chest 0.95 m, head 0.55 m under the grip; the rim's rolled border at 0.7 m): only the crown of his head cleared it. |
| White hearth domes, yellow blob | The kit's hearth ring is eleven smooth ellipsoids in a flat stone colour; the campfire's light hung 25 cm over the coals (the stones 0.8 m away took ~2000 lux under a night exposure); flames were round sprites a flame wide, merging into one ball. |

## 2. Changes

### 2.1 Cliffs: North-Atlantic basalt (`LandscapeShader.inl`, cliff block rewritten)
Everything a face shows is now a function of **world position only**, so it holds on any face however it turns:
- **Scans, triplanar, side planes upright** (image rows level, so the scans' strata lie level), UDN-blended into the surface
  normal (mirror-safe): Poly Haven **dark_rock_02** (a dark, fractured, stratified rock face) as the Cliff layer at 5 m,
  faded out past ~70-420 m; **marble_cliff_04** (a 12.6 m drone scan of a jointed, benched cliff) as macro structure at
  17 m (two placings crossfaded by a noise, so its strongest joints do not march across a long face) and 61 m, luminance
  and relief only (its colour is replaced by basalt grey, linear albedo ~0.035-0.05).
- **Lava flows**: bands 4-15 m thick from the warped height, each its own tone; each flow's rubbly reddish top weathers back
  into a **bench** (normal up, a dark recess under its lip) that holds and breaks off along the face, with turf (thrift and
  grass) on it. Each flow reads the scans from its own place along the face (no joint pattern repeats up a tall cliff).
- **Columnar jointing**: a Voronoi of the horizontal position is a set of vertical prisms; on near-vertical faces (> ~70°) the
  massive lower part of some flows shows joints straight down and each column's face turned a little (organ pipes).
  Restricted to near-vertical faces: cut through 50-65 degree slopes the prisms' outlines read as rows of chevrons.
- **Streaks** from a noise of the horizontal position (they run straight down any face): dark runoff and green algae;
  **lichen** crusts (sampled on the face, triplanar); **sea-bird cliffs**: guano on the benches and white streaks below
  them in colony patches along the sea faces (7-150 m), orange Xanthoria where the guano is; the **shore**: the black
  tar-lichen band above the splash zone (the wet black rock below it is the existing splash term).
- Fell heath (above ~105 m) is dark peat-brown, no longer purple-brown.
- Inputs: `CliffD/N/A` are bound to the basalt set (`/Game/World/Textures/Basalt`), new `CliffMD`/`CliffMN` to
  `/Game/World/Textures/CliffMacro` (builder: `ImportCliffTextures`, also run by `-MaterialsOnly`; missing, the parameters
  fall back to `Data/Defaults` and the material still compiles).

### 2.2 Silhouettes: scanned rock (`DragonScatter.cpp/.h`)
- **Sea stacks** (`BuildStackSkins`): each of World.json's 11 `cliffs.stacks` gets a ring of 5-16 `mountainside` scans round
  its foot, ~40% of the stack's height, from 3 m under the sea, set into the cone where its side passes their mid-height and
  standing 0.8-2.2 m proud: a sheer, wave-cut foot under the weathered upper stack. 97 pieces, one ISM, always present.
- **Crags** (new `EDragonScatterKind::Crag`, added at runtime like the icebergs): the angular `rock_face_01/02` scans set into
  the sheer faces of **sea cliffs' feet** (below 34 m, the sea within 30 m out from the face), placed piece by piece by
  `PlaceCrag`: only where the face is > ~55 degrees, goes on to either side, the hill rises behind it (back and top buried),
  and its foot is buried or in the sea. Not on the fells' faces: set all over a high face (behind Varðvík) the scans read as
  boulders glued to the hill. No crags in a lair's mouth (36 m) or in building rings. `-NoScatter=Crags` / `-NoCrags`.
- Both are **visual only** (no collision): the flight model, the hunt's traces and the golden see exactly the old ground.

### 2.3 Varðvík (`DragonSettlementDirector.cpp/.h`, `DragonPhotoDirector.cpp`)
- `FindStandSpot`: dry (> 0.6 m), under 22 degrees, and a 0.5 m sphere at chest height touching nothing but the landscape (not
  in a house, a wall or a rock); nearest first in 1.5 m rings. `StageVillagers` puts every staged villager on one (at least
  1.3 m apart). A staged, staring crowd holds its ground for 40 s (it bolted the moment it was staged).
- The **walkable path graph**: links with an end on ground steeper than 34 degrees are left out (`WalkLinks`, `WalkComp`);
  `Route` uses it when it joins the two nodes (else the full graph, as before), `PickWorkNode` prefers work reachable on it.
- `story_ch02_village`: from over the water west of the landing, 18 m up, a 46-degree lens looking east along the shore -
  the færings drawn up, sheds and racks, the jetty, the people on the level shingle, a house's fire on the shelf above, him
  over the square - at 22:12 (at 22:36 the dark basalt read black; settle 12 s).

### 2.4 Mór's cairn (`DragonArchipelagoBuilder.cpp` weathering, `DragonPhotoDirector.cpp`)
- Rock snow follows the ground's snow line (`smoothstep(snowL - 40, snowL + 60, z - 44 + noise)`): no white caps on bare turf.
- The shot: low, 8.5 m down the slope from her and a little to her right, looking up - her in the lower third, the built
  cairn and its fire on the skyline; she turns three-quarters to the camera; a warm, shadowless 1.6 cd fill (the beacon's
  light off the wet turf, which Lumen gives back weakly at night) lights her face and shawl.

### 2.5 Debts
- **Lair back wall** (`DragonLair.cpp`): for the three lairs, the kit's ground-level back pieces (local x < -10.5) give way to
  three unstretched `rock_face_01` scans (~13 m wide, ~9 m tall) in a shallow horseshoe at the toe of the hill's rise, at
  least 1.8 m behind the bed; visual only. Kistan's coffer keeps its own pieces.
- **Creel passenger** (`DragonGrabComponent.cpp`): chest 0.72 m and head 0.31 m under the grip (head and shoulders over the
  rim); `ADragonCreel::LogPassenger` logs where the parts are.
- **Hearth** (`DragonHuntStructure.cpp/.h`, `DragonLightSubsystem.cpp`): the kit's stones sooty-dark and twelve scanned field
  stones (`stone_01`, ~0.5 m, tipped, half sunk) round the ring; a campfire's light hangs 1.2 m up in its flames; flames are
  1.8x as many sprites, ~half the size, stretched up their rise (tongues, not a ball) - every fire (braziers, torches, beacons).
- **Scene cameras** (`DragonSceneDirector.cpp`): like a spring arm, a scene camera keeps a clear line to what it looks at -
  lifted up to 12 m to see over what is in the way, else drawn in in front of it.
- Kistan's coffer in `story_prologue_horns`: **not fixed** (see §5).

## 3. Assets (CC0 only)
| Asset | Licence | Where |
|---|---|---|
| Poly Haven `dark_rock_02` (4K diff / nor_gl / arm) | CC0 | `Data/Downloads/Textures/Basalt/T_Basalt_*.jpg` (34 MB) |
| Poly Haven `marble_cliff_04` (4K diff / nor_gl / arm) | CC0 | `Data/Downloads/Textures/CliffMacro/T_CliffMacro_*.jpg` (34 MB) |

`Data/Downloads/` is gitignored (as every other scan); recorded in `Data/Downloads/CREDITS.txt`. The in-game credits already
carry Poly Haven. Fetch: `https://dl.polyhaven.org/file/ph-assets/Textures/jpg/4k/<id>/<id>_<map>_4k.jpg`, saved as
`T_<Key>_<map>.jpg`. To the mini: `Tools/mini.sh world-assets`, then `Tools/mini.sh build` and
`Tools/mini.sh builder X -MaterialsOnly` (imports them and rebuilds `M_Archipelago`). The shader is compiled into the editor
module: **build before every `-MaterialsOnly`** after editing `LandscapeShader.inl`.

## 4. Verification (final build)

| Gate | Result |
|---|---|
| `-HuntSelfTest -NoSound` | `[HuntTest] golden PASS frames=600 fnv=5b00a2d3104d0978` |
| `-HuntSelfTest -NoSound -NoNeeds` | `[HuntTest] golden PASS frames=600 fnv=5b00a2d3104d0978` |
| `DragonFlight.*` | **25/25** Success (incl. `DragonFlight.Story.Saga`) |
| `-HuntAutoplay -HuntAutoplayLoops=2` | `[HuntAuto] PASS t=482s ensures=0 knocks=3 (51.7-71.2) shoves=37 safe` |
| Bench `hunt_camp` | 28.8 fps (34.7 ms; M5 34.6), `huntGT avg=0.184 ... PASS` |
| Bench `vardvik_village` | 34.3 fps (29.2 ms; M5 28.5), `villageGT avg=0.294 max=0.881 drawn=16 out=26` |
| `make -C Tests/Core` | ALL PASS (26 binaries) |
| `ip_grep`, `check_includes`, `check_ui_strings`, `Story/validate.py` | clean; validate pass (96.6 min) |
| Regression 40-44 (`*_wrF` vs `*_m5reg`, meanAbs) | 40 9.6, 40b 13.5, 41 13.4, 41b 8.7, 42a 3.6, 42b 7.8, 42c 5.1, 43 5.3, 43b 4.2, 44 15.1 (inside the 3-19 run-to-run band; looked at: only the cliffs in frame changed) |

Shots (`Saved/mini/shots/*_wrF.png`; side-by-sides, before left, in `Saved/mini/compare_worldrealism/`):
`colony_startle` (before `_m4bf`), `story_prologue_wake` (`_m5e`), `story_ch02_village` (`_m5c`), `story_ch02_mor_cairn`
(`_m5j`), `lair_mavastakkr_cleft` (`_m4bf`), `carry_creel` (`_wr0`), `story_ch02_deedpost` (`_wr0`: the snow-capped rock is
gone), `hunt_camp_day/night` (`_p3`), `vardvik_approach` (`_terr2`), `world_skarfasker` (`_r2a`); the whole story gallery
(`story_*_wrF`, before `story_*_wr0`); flyovers and stacks `60_spot_0..3_wrF` (`-AutoShotSpots=-3331:-6860:35:61:15.5+
-19183:-4288:45:0:15.5+7186:12039:300:45:15.5+-300:-1400:420:10:17`).

## 5. Still weak
- **Silhouettes above the foot.** The stacks' upper parts and the big coastal faces are still the heightfield's 50-70 degree
  cones and ridges; the material makes them read as rock, the stack skins give the stacks a sheer foot, but a true sea-stack
  or Faroese cliff profile (near-vertical walls, ledges you could stand on) needs the bake: reshape `cliffs.mjs`'s stacks to
  steeper profiles with a flat grassy top, rebake, rebuild the landscape, refit lairs/places/colonies, and re-prove the golden
  (Lundr is far from every stack, so the golden should hold, but it was not attempted here).
- **Night colour.** Varðvík at 22:00-22:40 is lit by a pink twilight sky with the dusk white balance (5600 K): the basalt and
  the turf take a mauve cast. That is DragonSky's global dusk grade, left alone (it would move every dusk shot).
- **Mór's knoll** is a smooth 30-40 degree heightfield pyramid, lit orange by the beacon; the cairn reads as built stone, but
  the knoll itself wants ground cover and stones.
- **Kistan's coffer** (`story_prologue_horns`): the scene's orbit sees him in the coffer's shade at dawn, black on dark
  rock; pulling the cameras out (tried) only showed more of the overhang. Needs the scene re-staged (time or camera
  path), not geometry.
- The general crags are kept to sea cliffs' feet; on the fells they read as glued boulders. Better crag meshes (angular
  basalt buttresses, made for it) would let them climb the faces.
