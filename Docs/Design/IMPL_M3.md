# IMPL_M3: world identity — names, Varðvík re-theme, settlements, Mór's Chart, the dragon's look

Status: implementation spec for ROADMAP **M3**. It is the contract the work packages (§10) code against and the integrator follows (§8, §9, §11).
Inputs: `ROADMAP.md` Part A (C15, C19, C20, C28, C30, C31, C35) and M3; `STORY_BIBLE.md` §3.3 (his look), §4 (the Brimeyjar, §4.2 Varðvík), §5.3-5.4 (Regard communities, Mór's deed-post and chart), §11 (names), §13 (IP guardrails), §14 (settlement kinds); `SYS_UI.md` §8 (chart, fog, heat, pins, minimap); `SYS_OpenWorld.md` §6.1, §7.3, §8, §10.1 (lairs, perches, places, settlements); `SYS_Tech.md`; `IMPL_M1AB.md` (save blobs, ids), `IMPL_M1C.md` (UI, shots), `IMPL_M2.md` (the parity golden, the hunt).
Paths are relative to the repo root; `Public/` and `Private/` mean `Source/DragonFlight/Public|Private/`.

**The headers are written** (§1.2). A package implements the files behind them and may add **private** members and helpers to a header it owns; it must not change a public signature without saying so in its report. The Core headers' comments are **normative** (`DragonAtlasCore.h` above all).

**Defaults for open questions** (the user: "keep going on defaults"): **Q13 = Mór's ink chart by default, Eagle relief as a toggle.** **Waypoint markers on** (Guidance = Marked, the tracked waypoint shows in the world and on the compass).

**Two hard constraints shape everything below.**
1. **Disk.** The dev Mac has ~21 GB free, the mini ~49 GB. Nothing regenerates or duplicates a heightmap. New generated data on this Mac stays under +3 GB (estimate §9.3: ~0.65 GB). Generated binaries stay out of git (`Data/Village/*.glb`, `Data/Dragon/Fulo/`); small JSON/CSV/JPG under 4 MB are tracked.
2. **Parity.** The flight model is untouched: `-HuntSelfTest` must still print `golden PASS fnv=5b00a2d3104d0978`; `-HuntAutoplay` PASS; every `DragonFlight.*` automation test passes; AutoShot 40-44 within the run-to-run band (`Tools/imgdiff.py`, meanAbs ~3-25).

---

## 0. What "done" means

| Acceptance (ROADMAP M3) | Where it comes from |
|---|---|
| Here: `ip_grep.py` clean | P1 `Tools/ip_grep.py` over the scopes of §6.1.3 (exit 0) |
| Here: Blender renders of the new kit kinds look right | P3 `Data/Village/Previews/norse_*.png` + `norse_sheet.png`, looked at |
| Here: `make -C Tests/Core` (atlas, places, terrain patch); `check_includes.py` clean; `validate_places.py` passes | §7.4 |
| Mini: AutoShot `vardvik_harbour_dusk` (Austrvarða cold), `vardvik_austrvarda_lit`, `vardvik_hall`, `world_skarfasker`, `world_hagey`, `ketill_pit`, `dragon_close_eyes`, `dragon_spark` | §7.1 (`DragonWorldShots.h`) |
| Mini: AutoShot `ui_chart_{ink,eagle}_{z1,z4}`, `ui_chart_charcoal`, `ui_minimap` | §7.2 (`DragonAtlasFake.h`, -UiFake) |
| Mini: the chart fog survives a save and load | `DragonFlight.Atlas.SaveRoundTrip` automation (§7.5) + a manual DF.SaveDump / DF.LoadDump |
| Mini: the HUD region line shows "Varðey" (and "Vardey" with `-AsciiNames`) | §7.3 |
| Mini: `-Bench` average within baseline + 1 ms with the new settlements | §7.6 (`-NoHearths` as the A/B) |
| Parity (M2): golden PASS fnv=5b00a2d3104d0978, `-HuntAutoplay` PASS, `DragonFlight.*` all pass, 40-44 in band | §11 step 6 |
| No inherited IP in any string or silhouette: no twin colossi, no village on the rock, no red fin with a white emblem, no green slit eyes, no blue-violet bolt, no shriek | §2, §5, §6.4, §7.1 |

Not in M3: villagers and schedules (M5), barred doors and Regard reactions (M5), the perch/lair/viewpoint *verbs* (M4: M3 only bakes the places and lets the atlas discover them by proximity), the Tíund chart layers beyond camps and heat (M6), Wildlife layer (M10), hoard, photo mode, the replacement mesh (M11), the 16k landscape.

---

## 1. Architecture

```
 Tools (dev Mac, Python 3 + numpy/PIL/scipy; Blender 4.5)                      Data (tracked unless noted)
 ip_grep.py ─ ip_allow.json                                                     Content/UI/Strings/*.csv
 WorldBake/rename.json ─ rename_stage.py ──► World.json (names → ids)  WorldKeys.csv (identity)
 WorldBake/vardvik_layout.py ──► World.json village (Varðvík re-laid)  TerrainPatches.json (Tier 2)
 WorldBake/settlements.py ──► World.json village (+11 settlements, camps, works)  Settlements.json
 WorldBake/places.py ──► Places.json (perches, viewpoints, stones, lairs, cairns, landmarks)
 WorldBake/map_ink.py ──► Content/UI/Map_Ink_4096.jpg, Map_Charcoal_2048.jpg, Map_Blank_1024.png, Hatch.png, ChartIcons.png/json
 VillageKit/kit_norse.py (Blender) ──► Data/Village/<kind>_<v>.glb (ignored) + Previews (ignored) + kit_norse_stats.json, kit_norse_sockets.json
 DragonModel/gestr_look.py (Blender+PIL) ──► Data/Dragon/Fulo/Textures/T_Gestr_*.png (ignored) ; Data/Dragon/look.json

 UE-free core (Public/Core + Private/Core) ── Tests/Core
 DragonAtlasCore (fog grids, veil, discovery, trail, pins, track, heat, Atlas blob)
 DragonPlacesCore (Settlements/Places/World plots index, 500 m hash)    DragonTerrainPatch (Tier 2 ops)

 GameInstance                                    World / actors                         UI (Slate)
 UDragonPlacesSubsystem ── Index ─────────────► ADragonHearths (smoke, lamps, beacons)
 UDragonAtlasSubsystem ── AtlasStateData ──────► fog/heat textures ──► FDragonChartPainter ─► SDragonChart (hub Chart tab)
     ▲ polls pawn, sky, hunt, world state                                                  └► FHudMinimap (FUiMinimapView)
     └ "Atlas" save blob (UDragonSaveSubsystem)   ADragonPlasma / ADragonFX ◄─ FDragonLook::SparkLook()
 FDragonLook (Data/Dragon/look.json) ──► the Fulo mesh's MIDs (eyes, hide, fins, glow, wet sheen)   DragonSparkSfx::Clap
 DragonWorldShots (vardvik_*, world_*, ketill_pit, dragon_*)   FDragonAtlasFake (ui_chart_*, ui_minimap)
```

- **No terrain is regenerated.** The re-theme works on the existing heightmap (Tier 1). The optional Tier 2 terrain edits (§6.4.2) are analytic ops applied *in memory* wherever a heightmap is read; they never write a heightmap.
- **Names come only through ids.** World.json island names become stable ids (`isle_vardey`); display names and ASCII fallbacks live only in `Places.csv` (FDragonIds). No code compares display names.
- **The flight model, the pawn's movement and the hunt are not edited** (the hunt is only *polled* by the atlas). Parity is structural.

### 1.1 Lifetimes

| Class | Kind | Notes |
|---|---|---|
| `UDragonAtlasSubsystem` | `UGameInstanceSubsystem` + `FTickableGameObject` (game time, conditional: a pawn exists and not paused) | owns the Atlas blob, the fog/heat `UTexture2D`s (transient UPROPERTYs) |
| `UDragonPlacesSubsystem` | `UGameInstanceSubsystem` | immutable index after `Initialize` (DF.Places.Reload rebuilds) |
| `ADragonHearths` | actor spawned by `ADragonGameMode::StartPlay` after the village | NotPlaceable; 4 Hz |
| `SDragonChart` | Slate leaf (hub Chart page) | gathers an `FDragonChartFrame` in Tick (game thread) |
| `FHudMinimap` | HUD module | reads `FUiHudFrame::Minimap` only |
| `FDragonLook` | static data (function-local static) | loaded on first use, game thread |

GC rules of IMPL_M1AB §3.2 apply. Brush pointers handed to Slate point into the atlas subsystem / UI assets, which outlive every widget.

### 1.2 Files

Headers (written by the architect; normative):

```
Public/Core/DragonAtlasCore.h       fog grids + veil + discovery + trail + pins + track + heat + Atlas blob (THE spec)
Public/Core/DragonPlacesCore.h      Settlements.json / Places.json / plot formats and the Index
Public/Core/DragonTerrainPatch.h    Tier 2 analytic terrain ops (TerrainPatches.json)
Public/DragonAtlasSubsystem.h       UDragonAtlasSubsystem, EDragonChartStyle, EDragonChartSheet, FDragonChartPlace
Public/DragonPlacesSubsystem.h      UDragonPlacesSubsystem
Public/DragonHearths.h              ADragonHearths
Public/DragonLook.h                 FDragonLook (+ slot/fin/spark looks)
Public/DragonSparkSfx.h             the clap
Public/DragonWorldShots.h           FDragonWorldShotSpec, DragonWorldShots::
Public/UI/Chart/SDragonChart.h      REWRITTEN (the M1C calls are kept)
Public/UI/Chart/DragonChartPainter.h  FDragonChartFrame, FDragonChartLabel/Mark, FDragonChartPainter, EDragonChartLayer
Public/UI/DragonUIMinimapTypes.h    FUiMinimapView (FUiHudFrame::Minimap)
Public/UI/Hud/DragonHudMinimap.h    BuildMinimapView, FHudMinimap
Public/UI/DragonAtlasFake.h         EDragonAtlasScene, FDragonAtlasFake
Public/UI/DragonPainter.h           + FDragonPainter::TexturedMesh (one declaration added)
```

Every `.cpp` includes its own header first and everything it uses (unity builds are off; `check_includes.py` rule 3). The old `Private/UI/Chart/SDragonChart.cpp` is **deleted by the integrator** (§8 W); P7 writes the new implementation in new files.

### 1.3 Switches

| Flag | Effect |
|---|---|
| `-AsciiNames` | sets `df.AsciiNames 1` at start (FDragonIds), so every name shows its ASCII fallback (§7.3) |
| `-AtlasReveal` | the whole chart explored and sighted (debug; the atlas logs it) |
| `-NoHearths` | no smoke, lamps or beacon fires (the Bench A/B) |
| `-OldLook` | the fan's colours, fins and bolt (A/B shots of the look) |
| `-WorldShots` / `-AutoShotOnly=vardvik+world_+ketill+dragon_` | the M3 world gallery (§7.1) |
| `-AutoShotOnly=ui_chart+ui_minimap -UiFake` | the chart gallery (§7.2) |
| `-DragonTelemetry` | adds `[Atlas] stamp ms=… dirty=WxH explored=…% heatMax=…` every 10 s and `[Hearths] chimneys=… lamps=… beacons=… ms=…` |

---

## 2. Canon as implemented

- **The archipelago is the Brimeyjar.** Every island, stack and landmark is a stable id (STORY_BIBLE §11; `Content/UI/Strings/Places.csv`, 102 ids today). World.json's `islands[].name`, `home.name`, `biomes` keys and the `cliffs.previews` island refs become ids (§6.1). `WorldKeys.csv` becomes the identity table (id → id) so no film-derived or interim name (Hearthholm, Trapper's Hold, Windfree, Nettle Hollow…) remains in shipped data.
- **The spark** is "spark" in every string; `Plasma*` stays an internal identifier only (C1, §11.1).
- **Mór's Chart (C30, Q13).** Ink by default. Until the world flag `chart_inked` is set (Ch I's end) in Saga mode the Ink style shows **charcoal**: bare hide, a soft charcoal smudge where *he* has flown (Explored only), **no labels, no symbols, no objective markers** (pins and the trail are his own and stay). Then Mór's ink takes over with a one-time reveal at the next chart open (ink spreads from Austrvarða along his charcoal, ~6 s). Free flight (no chapter: Open Skies) is always inked. **Eagle** (the existing relief) is a toggle on the legend and on [L3]/G.
- **Runic and Latin labels** (*superseded in critique round 1, §14: SYS_UI §8.1's "No runes" wins; the ink sheet is baked with `--labels none`*) (this milestone's brief overrides SYS_UI §8.1's "no runes"): `Map_Ink_4096.jpg` carries Mór's small **runic captions** (Younger Futhark transliterations of the Places.csv display names, Noto Sans Runic, ink) beside islands and cairns, baked; the **Latin names are drawn live** from Places.csv by the chart, so they stay crisp, honour discovery ("Unknown isle") and the ASCII fallback. No cartouche, no sea monsters, no "here be dragons".
- **Waypoints on.** A tracked pin or place is an Ember marker in the world and on the compass (`UDragonMarkerSubsystem`, kind Pin, id `atlas_track`), and the objective block reads "Tracking: nest?" (§8 K3). A new story objective takes the track back unless the player tracked something in the last 2 minutes.
- **Varðvík re-theme (STORY_BIBLE §4.2, §13).** One cairn — **Austrvarða** on the east headland's plinth, a 40 m dry-stone cone in broch courses with a spiral timber walkway and an iron fire-basket, **cold** until `austrvarda_lit`. The west headland's plinth carries **Vestrnaust** (a turf-roofed naust, a turf cap over the rock). **No twin colossi** (there are none in UE today: only the plinths, which the bake carved; they are reused, not mirrored). **No village on the rock:** every house on **Klakkr**'s crown goes; its ledges get sheep-walls, fish-drying racks and a lookout hut. **Stilt houses cut by 80 %** (105 → 21), replaced by **turf houses on walled garths**. **Fjallskáli** moves **300 m west** as a cluster (hall, byre, smithy round a walled yard) off the harbour axis; the old hall shelf becomes a hay-garth. **Varðfell** gets Mór's beacon hut, her small cairn (lit) and her **deed-post** (50 notches carved).
- **Settlements (C15).** The 12 Regard communities in `DragonCore::SettlementIds` order, plus the camps (`camp_lundr` from Hunt.json, `camp_jadarey`, `camp_varpa`) and the Tíund works in Ketill's pit (`works_ketill`: Hettuskáli with its stick-wall, mews, rope-walks, sling frames, the Great Mew under construction). No caves anywhere.
- **Lairs (C19).** Places.json holds the 3 story lairs (Mávastakkr, Snælda, Steðji) and up to 18 baked candidates (no caves; unlocked after Ch VIII, M8). M3 only bakes them.
- **Discoverables (C20).** 20 picture-stone sites, 33 viewpoints (one per island), ~600 perches, the cairn chain. No raider hoards.
- **The dragon's look (C35, STORY_BIBLE §3.3, §13).** Basalt hide with a green-bronze grazing sheen, glossy when wet; pale stroke-bars along each wing's leading edge; a pale mottled tide-mark throat; **peat-amber eyes with a dark ring and fixed round pupils**; **no prosthetic** (the metal and leather tail-fin sections are hidden; the fin cloth is natural basalt hide, no emblem, no red); the spine glow and the spark **white-gold with a copper fringe**; the launch is a **flat clap**, never a shriek. The fan's fin styles and their names ("Red (first film)", "Strike class") are removed from the game.

---

## 3. The atlas (P6)

### 3.1 The model (`DragonAtlasCore.h`, normative)

| Thing | Spec |
|---|---|
| Grids | Explored 1024² (43.9 m/texel), Sighted 512², max-blended; row 0 = north; = the map's UV |
| Stamp | every 0.25 game-s at the pawn: Re = clamp(350 + 1.8·AGL, 350, 3000), Rs = clamp(2500 + 8·AGL, 2500, 14000), × visibility (fog ×0.4, rain ×0.75, night ×0.6, compounding); soft outer 30 %; Explored peak 255, Sighted 160 |
| Veil | A = 255 − max(E, 0.45·S) (ink) or 255 − E (charcoal), 3×3 box blur, only over what changed (+1 texel) |
| Trail | ring of 600 points, ≥ 2 s and ≥ 4 m apart; alpha 1 → 0.15 over 20 min |
| Places | None → Sighted → Discovered (day kept), never back |
| Pins | ≤ 64, ids never reused, label ≤ 24 code points |
| Track | None / Pin / Place / Story; the story retakes it unless the player set theirs < 120 s ago |
| Heat | 64², +0.15/min per hood-man seen, +0.6 alert, +0.4 sign, +0.2 horn, held 1.0 while a scouted camp is active; half-life 48 game-hours; levels 0.15 / 0.5 / 1.0 |
| Blob | "Atlas" v1, `{}` = a blank charcoal chart; grids RLE+Base64 at 4 bits; typical 20-80 KB |
| Charted % | explored (≥ 128) land texels / land texels; land = heightmap > 0 m sampled at the Explored texel centres |

### 3.2 The subsystem (`DragonAtlasSubsystem.h`)

- **Visibility inputs:** `ADragonSky` weather (Fog = 1 when `EDragonWeather::Fog`, else 0; Rain01 = the sky's live rain), Night01 = `smoothstep(4°, −8°, SunElevation)`.
- **AGL:** `Pawn->GetPosM().Z − WorldSubsystem->HeightAt(X, Y) / 100` (clamped ≥ 0).
- **Discovery (1 Hz):**
  - islands: `UDragonWorldSubsystem::GetIslands()` — Sighted when `dist(centre) < Rs + radius`; Discovered when `FDragonIds::IslandAt(...)` returns the id with distance < 0 (over it). Mirror every Discovered id into `UDragonWorldStateSubsystem::AddDiscovery` (so the HUD's first-visit banner and story conditions agree; the HUD keeps its own trigger).
  - places (UDragonPlacesSubsystem, kinds viewpoint | picture_stone | cairn | landmark | story_lair, settlements' centres): Sighted within Rs; Discovered within 150 m (settlements: inside their radius). A viewpoint discovered → `RevealViewpoint` (8 km).
  - on load, union `WorldState.Discovered` into the set (older saves knew islands only there).
- **Ink (1 Hz):** in Saga mode, `WorldState->GetFlag("chart_inked") != 0 && !State.bInked` → bInked, InkedDay, bInkRevealPending, `Touch()`. Free flight: `bInked = true` from the start.
- **Heat (1 Hz, only with a hunt subsystem):** `GetAwarenessMarks(Marks, 480, 24)`: `+HunterSeenPerMinute/60` per mark not down with `bLos`; stage rising to `Pin` or above (compare `(uint8)GetStage()`) → `+Alert` at the pawn; `GetHornBusyS()` rising from 0 → `+HornHeard` at the nearest camp centre; a camp within 400 m (day) / 150 m (night) → `Hold("camp_<id>")`. Decay once per game hour from `ADragonSky::Hours` deltas (wrapping at 24).
- **Textures:** created on first `GetFogBrush()`: `UTexture2D::CreateTransient(1024, 1024, PF_B8G8R8A8)`, `SRGB = true`, `Filter = TF_Bilinear`, `MipGenSettings = TMGS_NoMipmaps`, `LODGroup = TEXTUREGROUP_UI`. RGB = `Map_Blank_1024.png` (loose load through `UDragonUIAssets::LoadLoose`, its pixels read once on the game thread with the image wrapper and kept in `FogPixels`), A = veil. Updates: `UpdateTextureRegions(0, 1, Region, Stride, 4, Data)` with a copied buffer freed in the cleanup lambda. Heat: on `GetHeatBrush()` when dirty: bilinear upsample 64 → 1024, level by threshold, multiply by `Hatch.png` (single / cross / dense columns of its 96×32 strip), only where veil < 200; ~8 ms on the game thread at chart open (acceptable: the hub is paused; move to a task if it measures over 12 ms).
- **Save:** `CaptureData()` → `State.ToJson()`; `RestoreData(J)` → FromJson, then `RebuildVeilAll()`, `ApplyTrackMarker()`, union discoveries, `Touch()`. `ResetForNewSaga()`: blank, `bInked = false`, `bSessionAtlas = false`.
- **Perf:** stamp + compose ≤ 0.15 ms typical (a ~70×70 Explored rect at cruise), upload ≤ 0.1 ms; telemetry measures it.

### 3.3 Story hooks (data only in M3)

- The flag `chart_inked` (set by Ch I's script, M5) flips the chart. `DF.Atlas.Ink 1` and the shots set it in M3.
- Actions for M5 (`DragonStoryActions.cpp`, later): `discover <id>`, `revealViewpoint <id>`, `lightBeacon <placeId>` (`ADragonHearths::SetBeaconLit`), `setFlag austrvarda_lit 1` (Ch I's hook; the hearths follow the flag).

---

## 4. The chart and the minimap (P7)

### 4.1 Sheets and art (P5 makes them; §6.6)

| Sheet | File | Cooked (`-UiOnly`) | Used |
|---|---|---|---|
| Ink | `Content/UI/Map_Ink_4096.jpg` (≤ 4 MB) | `/Game/UI/T_MapInk` DXT1 + mips | Ink style, inked |
| Charcoal | `Content/UI/Map_Charcoal_2048.jpg` (≤ 1.5 MB) | `/Game/UI/T_MapCharcoal` | Ink style before `chart_inked` |
| Eagle | `Content/UI/Map_4096.jpg` (existing) | `/Game/UI/T_Map` | Eagle |
| Blank | `Content/UI/Map_Blank_1024.png` (≤ 2 MB) | `/Game/UI/T_MapBlank` | under the sheet, the fog's RGB |
| Hatch | `Content/UI/Hatch.png` 96×32 (single, cross, dense) | loose | heat composite (CPU) |
| Chart icons | `Content/UI/ChartIcons.png` 1024×512 + `ChartIcons.json` (Icons.json's schema, 64 px cells) | `/Game/UI/T_ChartIcons` | marks and legend |

Chart icon cells (white on transparent, ink-drawn): `chart.settlement` (three roofs), `chart.cairn`, `chart.cairn_lit` (cairn with a flame), `chart.stone` (keyhole stone), `chart.viewpoint` (eye on a crag), `chart.lair` (knot in an arch), `chart.lair_story`, `chart.landmark` (tidal stack), `chart.camp_unknown` ("?"), `chart.camp` (tent and pole), `chart.camp_disrupted` (with a slash), `chart.objective` (ring), `chart.search` (dashed ring), `chart.track` (Ember chevron ring), `pin.stone`, `pin.eye`, `pin.knot`, `pin.flame`, `pin.tree`, `pin.wave`, `pin.question`, `pin.cross`, `legend.story`, `legend.places`, `legend.hunters`, `legend.trail`, `legend.pins`, `legend.grid`, `legend.ink`, `legend.eagle`. No bola, dart, ballista, cave or treasure icons.

### 4.2 The widget (`SDragonChart.h`) and painter (`DragonChartPainter.h`)

Behaviour is in the header comments. Notes for P7:
- **Gather** (`FDragonChartPainter::Gather`) runs in `SDragonChart::Tick` only when `UDragonAtlasSubsystem::GetSerial()`, the marker serial or the style changed, plus the dragon's pose every frame. Strings resolve there (no `FText` formatting in `OnPaint`).
- **Labels:** islands only when Discovered (Sighted → "Unknown isle" in InkFaded italic, `ui.chart.unknown_isle`); settlement names (`place_*`) at zoom ≥ 2; minor named places (stacks, landmarks, cairns with a `name`) at zoom ≥ 4; a greedy collision pass (tier, then radius). Fonts: Marcellus for islands (EB Garamond is already the composite's fallback, so ǫ renders), EB Garamond Italic for places.
- **Colours** (FDragonUIStyle tokens): Ink sheet — marks in Ink/Woad/Madder/Ochre, the objective Ember, the trail dashed Madder; Eagle — marks Frost with a Night outline, the trail Frost; Charcoal — the trail a soft charcoal stroke (Ink at 0.35, 3 px, feathered), pins in charcoal.
- **The dragon glyph and rose:** kept from M1C (the rose is baked into the Ink sheet's SE corner too; on Ink draw the live rose only at zoom ≥ 3 when the baked one is off-screen).
- **The ink reveal:** `ConsumeInkReveal()` on open; 6 s; any key skips; Reduce Motion: instant.
- **The side panel** card lines: title (display name), gloss, "Highest point 812 m" (islands), "4.1 km · bearing 042", "Tíund seen here 2 days ago" (heat level ≥ 1 at the point: `ui.chart.heat_seen` with the hold/decay age approximated from the level), "Cairn · lit" etc.
- **Pins:** the radial picker draws 8 shapes on a ring (stage 0), 4 ink swatches (stage 1), then the label (KB/M: an `SDragonTextField`-style inline entry handled in `OnKeyChar`, Enter commits, Esc cancels; pad: 8 presets `ui.chart.pin_preset.0..7`). [X] on a pin removes it (a 0.4 s hold, `HoldMark`).
- **Charcoal:** Places, Story and Hunters layers are forced off (their legend rows greyed with "Mór has not inked it yet", `ui.chart.charcoal_note`); Trail and Pins work.
- **Implementation files (P7):** `Private/UI/Chart/ChartView.cpp` (Construct, Tick/Gather, zoom, pan, input, actions, picker logic), `Private/UI/Chart/ChartPanel.cpp` (side card, legend, picker paint, OnPaint composition), `Private/UI/Chart/DragonChartPainter.cpp` (PaintSheet, PaintDisc, Gather, MToUV/UVToM, MinimapRangeTargetM), `Private/UI/Chart/DragonPainterMesh.cpp` (`FDragonPainter::TexturedMesh`), `Private/UI/Hud/HudMinimap.cpp` (FHudMinimap + BuildMinimapView), `Private/UI/Chart/DragonAtlasFake.cpp`, `Content/UI/Strings/UI/chart.csv`.

### 4.3 Strings (`Content/UI/Strings/UI/chart.csv`, P7; prefix `ui.chart.*`, new keys only)

`ui.chart.title_ink` (Mór's Chart), `ui.chart.title_eagle` (From high above), `ui.chart.unknown_isle` (Unknown isle), `ui.chart.charcoal_note`, `ui.chart.style.ink` (Mór's chart), `ui.chart.style.eagle` (From high above), `ui.chart.layer.{story,places,hunters,trail,pins,grid}`, `ui.chart.count` ({n} of {total}), `ui.chart.pin` (Pin), `ui.chart.unpin` (Remove pin), `ui.chart.track` (Track), `ui.chart.untrack` (Stop tracking), `ui.chart.inspect` (Inspect), `ui.chart.legend` (Legend), `ui.chart.style` (Ink / Eagle), `ui.chart.me` (Find him), `ui.chart.pin_shape.{stone,eye,knot,flame,tree,wave,question,cross}`, `ui.chart.pin_ink.{ink,woad,madder,ochre}`, `ui.chart.pin_preset.0..7` (nest?, camp, fish, view, come back, danger, rest, cairn) — **no "cave"** (C19), `ui.chart.bearing` ({km} · bearing {deg}), `ui.chart.heat_seen` (Tíund seen here {when}), `ui.chart.readout` (Over {place} · heading {hdg} · alt {alt} · {km} to the objective), `ui.chart.kind.{settlement,cairn,cairn_lit,stone,viewpoint,lair,landmark,camp,camp_unknown}`, `ui.hud.tracking` (Tracking: {label}), `ui.chart.ink_reveal` (Mór's ink). Plus `ui.set.minimap.desc_m3` (A small chart in the corner, turning with him.).
All pass `ip_grep.py` and `Tools/UI/check_ui_strings.py`.

### 4.4 The minimap (`DragonHudMinimap.h`, `DragonUIMinimapTypes.h`)

200 px disc top-right (Tune `Minimap.*`), heading-up, range law of SYS_UI §8.7, fog and marks from the same painter; hunters from `UDragonHuntSubsystem::GetAwarenessMarks(…, RangeM, 24)` coloured by state; the objective/track pinned to the rim with its distance (`FDragonUIFormat::Distance`). The setting row turns live (§8 M2). The clock block moves down by `Minimap.Size + 16` when it is on (§8 K2).

---

## 5. The dragon's look (P8)

### 5.1 `Data/Dragon/look.json` (tracked; P8 writes it)

```json
{
  "version": 1,
  "_note": "STORY_BIBLE §3.3; DragonLook.h. Colours linear RGB. Slots are SK_DragonFulo's material slot names.",
  "slots": [
    { "slot": "Body",  "texture": "T_Gestr_Body_D", "tint": [0.62, 0.64, 0.62], "sheenColour": [0.55, 0.66, 0.42],
      "sheenDry": 0.05, "sheenWet": 0.42, "roughMinDry": 0.62, "roughMinWet": 0.16 },
    { "slot": "Claws", "tint": [0.95, 0.92, 0.86] },
    { "slot": "Eyes",  "texture": "T_Gestr_Eye_D", "tint": [1, 1, 1] },
    { "slot": "Fin",   "texture": "T_Gestr_Fin_Basalt", "tint": [1, 1, 1], "sheenColour": [0.55, 0.66, 0.42], "sheenDry": 0.04, "sheenWet": 0.35 },
    { "slot": "EarBumps", "tint": [0.020, 0.022, 0.020] },
    { "slot": "Metal", "hidden": true }, { "slot": "Metal2", "hidden": true }, { "slot": "Material.016", "hidden": true },
    { "slot": "Main.001", "hidden": true }, { "slot": "Main.002", "hidden": true }, { "slot": "Main.005", "hidden": true },
    { "slot": "Lining.002", "hidden": true }
  ],
  "glow": { "texture": "T_Gestr_Body_Glow" },
  "fins": [
    { "id": "basalt",   "texture": "T_Gestr_Fin_Basalt",   "label": "ui.dragon.fin.basalt",   "swatch": [0.035, 0.038, 0.036] },
    { "id": "tideworn", "texture": "T_Gestr_Fin_Tideworn", "label": "ui.dragon.fin.tideworn", "swatch": [0.09, 0.09, 0.08] },
    { "id": "storm",    "texture": "T_Gestr_Fin_Storm",    "label": "ui.dragon.fin.storm",    "swatch": [0.02, 0.024, 0.03] }
  ],
  "spark": { "hot": [1.0, 0.95, 0.84], "core": [1.0, 0.80, 0.46], "fringe": [0.86, 0.42, 0.15],
             "light": [1.0, 0.83, 0.58], "glowColour": [3.6, 2.5, 1.2], "clap": true }
}
```
(The slot list is the glb's: Body, Claws, Fin, Metal2, Main.002, Material.016, Metal, Lining.002, Main.005, Main.001, Tongue, Teeth, Mouth, Eyes, EarBumps. Metal/Metal2/Material.016/Main.*/Lining.002 are the prosthetic tail-fin's hardware and straps, all at the tail's left side, z −3.1 … −4.8.)

### 5.2 Textures (`Tools/DragonModel/gestr_look.py`, P8; outputs ignored by git)

Run: `/Applications/Blender.app/Contents/MacOS/Blender -b -P Tools/DragonModel/gestr_look.py -- [--preview]` (reads `Data/Dragon/Fulo/SK_DragonFulo.glb` and `Textures/`; writes `Data/Dragon/Fulo/Textures/T_Gestr_*.png` 2048² (eye 1024²) and `Data/Dragon/Previews/gestr_*.png`).
- **T_Gestr_Body_D:** the Fulo body colour re-graded to wet basalt (luma kept, a cool grey-green cast, no lavender), plus two masks baked in UV space from the mesh: **stroke-bars** = vertices skinned mostly to the wing arm chain (`WArm.*`, `WElbow.*`, the first finger's bones; names in `FuloRig.json`) and within 8 cm of the leading edge (the arm's forward side in the wing's rest frame), cut into **9 bars per wing** along the arm's length (bar 6 cm, gap 9 cm, tally-notch ends), bone-grey (sRGB 168,162,150); **tide-mark** = vertices under the jaw/throat (`Head`/`Neck` weights, world normal pointing down, from the jaw hinge 0.25 m back along the neck) as a pale mottled patch (sRGB 150,146,134 with 2-octave noise, a ragged upper "high-water" edge). Bake by rasterising the UV triangles with per-vertex mask values (numpy; no Cycles bake needed).
- **T_Gestr_Eye_D:** procedural (PIL): peat-amber iris (sRGB 176,112,38 → 120,66,18 radial, fine radial fibres), a dark limbal ring (sRGB 30,20,12, 6 % of radius), **a round pupil** (black, 30 % of radius, soft 1.5 px edge) at the same centre and scale as `T_Fulo_Eye_D`'s pupil (measured from it).
- **T_Gestr_Fin_{Basalt,Tideworn,Storm}:** the `T_Fulo_Fin_Red` alpha (the fin's shape) filled with hide (from `T_Fulo_Body_D`'s scale detail tiled), **no emblem**, faint stroke-bars on the leading edge; Tideworn has paler salt-weathered edges, Storm darker with a blue-black cast.
- **T_Gestr_Body_Glow:** `T_Fulo_Body_Glow`'s luminance re-coloured white-gold at the core, copper at the falloff.
- **Previews (look at them):** UV sheets and a Cycles turntable of the head and the left wing at 1024 px: `gestr_head.png`, `gestr_wing.png`, `gestr_tail.png` (the prosthetic hardware hidden: confirm nothing floats).

### 5.3 Runtime (`DragonLook.h`, P8: `Private/DragonLook.cpp`, `Private/DragonSparkSfx.cpp`, `Content/UI/Strings/UI/look.csv`)

- `Apply` creates a MID per affected slot (`USkeletalMeshComponent::CreateDynamicMaterialInstance(SlotIndex)`), sets `BaseColorTex`, `Tint`, `SheenCol`, `Sheen`, `RoughMin`, `GlowTex` (Body), `GlowColor` (Body: `Spark.GlowColour`), and hides sections for hidden slots on every LOD (`ShowMaterialSection(MatIndex, Section, false, Lod)`, the loop `SetFinStyle` uses today).
- `ApplyWetness` every pawn tick through the web rig (§8 L2): `Sheen = lerp(dry, wet, Wet01)`, `RoughMin = lerp(dry, wet, Wet01)`.
- Fins: `look.csv`: `ui.dragon.fin.basalt` (Basalt), `ui.dragon.fin.tideworn` (Tide-worn), `ui.dragon.fin.storm` (Storm-dark), `ui.dragon.fin.desc_m3` (Three hides; the change is at once, and kept for next time.). The Journey ▸ Dragon page's choice reads `FDragonLook::NumFins/FinName` (§8 L3).
- Spark: `SparkLook()` returns the look's colours, or the fan's (`0.85,0.9,1` / `0.32,0.42,1` / `0.55,0.28,1`, light `0.45,0.55,1`, glow `0.2,0.6,4`, bClap false) under `-OldLook`.
- The clap (`DragonSparkSfx.h`): 48 kHz mono, 6 variants, ≤ 0.35 s, peak −3 dBFS, **no tonal component** (P8 checks it with an FFT in a small `-SfxDump` path or a Python twin: no bin > 12 dB above the median between 300 Hz and 6 kHz for longer than 20 ms).

---

## 6. World data (P1-P5)

### 6.1 Names (P1)

#### 6.1.1 `Tools/WorldBake/rename.json` (tracked)

```json
{
  "version": 1,
  "source": "STORY_BIBLE.md §11 (v2)",
  "region": { "id": "place_brimeyjar", "was": ["The Barbaric Archipelago", "Barbaric Archipelago"] },
  "islands": [
    { "id": "isle_vardey", "display": "Varðey", "ascii": "Vardey", "gloss": "the beacon isle",
      "was": ["Hearthholm", "Berk"], "x": 0, "z": -5850 }
  ],
  "landmarks": [
    { "id": "stack_snaelda", "display": "Snælda", "ascii": "Snaelda", "gloss": "the spindle", "was": [], "x": 8550, "z": -7200 }
  ],
  "terms": [
    { "was": "Night Fury", "now": "brimdreki", "scope": "player" },
    { "was": "plasma", "now": "spark", "scope": "player" }
  ]
}
```
- `islands`: all 33, keyed by stable id, `was` = every name World.json, `biomes.py`, `cliffs.mjs`, `glaciers.js` and `terrain.js` have used (the current UE name first, then the web/film key). `display/ascii/gloss` must equal `Places.csv` (the stage checks; Places.csv stays the single display source).
- `landmarks`: STORY_BIBLE §11.3 (stacks, Síldargrunn, Málsbúð, Vestrnaust, Austrvarða, Klakkr, Fjallskáli, Skálastigr, Varðfell, Lækr, the squares, Ketilshǫfn, Hettuskáli, Lǫgberg, Sundit) with their (x, z).
- `terms`: §11.1 plus the §13 list, each with `scope` = `player` (UI/story/save/config strings) or `all` (any string literal or data value).

#### 6.1.2 `Tools/WorldBake/rename_stage.py` (P1) — the bake's rename stage, run on World.json in place

```
python3 Tools/WorldBake/rename_stage.py [--world Data/World/World.json] [--check] [--write-keys] [--dry-run]
```
- Every string **value** in World.json that equals a `was` name becomes the id (`islands[].name`, `home.name`); every object **key** that equals one (`biomes`) becomes the id; `cliffs.previews` rows (`["hearthholm_north", "Hearthholm", …]`) get `"<ascii lower>_north"`-style file stems and the id. It adds `"id"` to every island (equal to `name`) and `"renamed": {"tool": "rename_stage.py", "table": "rename.json v1"}` at the top level. Idempotent.
- `--write-keys` rewrites `Content/UI/Strings/WorldKeys.csv` as the identity table (`isle_vardey,isle_vardey` …; header kept).
- `--check` exits 1 when any `was` name remains in World.json or WorldKeys.csv, or Places.csv disagrees with the table; prints each.
- Packages test on a **copy** (`--world <scratch>/World.json`); the integrator runs it on the real file (§9.1).
- `bake.mjs` keeps working: the integrator replaces its `RENAME` object with a read of `rename.json` (§8 T1), so a future full bake (M11, not now) writes ids directly.

#### 6.1.3 `Tools/ip_grep.py` + `Tools/ip_allow.json` (P1)

```
python3 Tools/ip_grep.py [--all] [--json] [paths...]     exit 0 clean, 1 findings
```
- **Terms** (case-sensitive whole words unless marked `i`): from STORY_BIBLE §13 — Night Fury, Nightwake, Hush, Toothless, Hiccup, Berk, Outcasts, Berserkers, Dragon Hunters, Grimmel, Viggo, Drago, Johann, Eret, Nettle, Skerryhold, Sigrún/Sigrun, Eyvi, Wrack, Halvard, Bellows, Kilnback, Freewing, riders (i, player scope); from §11.4 — Hearthholm, Trapper, Windfree, Barbaric; from C4 — bola, dart, ballista, springald (i, player scope); plasma (i, player scope); the fan fin names — "first film", "Strike class" (i). The list lives in `rename.json` `terms` + a built-in core so the tool works alone.
- **Player scope** (all terms): `Content/UI/Strings/**/*.csv` (the text columns), `Content/UI/*.json`, `Data/Story/**/*.json` (string values), `Data/Input/bindings.json` (labels), `Data/Dragon/look.json`.
- **All scope** (name terms only, not plasma/bola…): `Source/**/*.{h,cpp,inl}` **string literals only** (`TEXT("…")` and `"…"`; comments ignored), `Config/*.ini`, `Data/World/{World,Hunt,Settlements,Places,TerrainPatches}.json`, `README.md`, `Docs/World.md`, `Docs/Guides/*.md`.
- **Allowlist** `Tools/ip_allow.json`: `[{"path": "glob", "term": "…", "reason": "…"}]`. Ships with: `Tools/WorldBake/rename.json` (the mapping table), `Tools/ip_grep.py`, `Tools/UI/check_ui_strings.py`, `Tools/Story/validate.py` (ban lists), `Tools/WorldBake/terrain/*.js`, `Tools/WorldBake/cliffs.mjs`, `Tools/WorldBake/bake.mjs` (web source inputs of the terrain bake: re-keyed only when the full bake re-runs, M11), `Source/**` `/Game/DragonFulo/…` asset paths and the `"Fulonimation Studios"` credit literal in `DragonPawn.cpp` (attribution; the fan mesh leaves at M11), `Docs/Design/**` (design docs quote the banned list).
- Output `path:line: term "…" (scope) → suggestion` using `rename.json` `now`.

### 6.2 Settlements (P2: `Tools/WorldBake/settlements.py`)

```
python3 Tools/WorldBake/settlements.py [--world Data/World/World.json] [--res 8129] [--seed 7] [--dry-run] [--preview]
```
- Reads World.json (after rename and after `vardvik_layout.py`), `Heightmap_8129.r16` via `np.memmap` (never a copy), `Masks_4096.png` (water), `Masks2_4096.png` (slope), `Masks3_4096.png` (woodland/volcanic), `Hunt.json` (camp_lundr), `TerrainPatches.json` when present (through `terrain_patch.py`).
- Writes `Data/World/Settlements.json` (format: `DragonPlacesCore.h`) and **appends** plots to World.json `village` (each with `settlement`, `role`, optional `mesh`, `landmark`); Varðvík's plots are left to `vardvik_layout.py` and only collected (tag `place_vardvik`). Re-running removes its own previously appended plots first (`"by": "settlements.py"` on each), so it is idempotent.
- Placement: flat (slope < 0.18 across the footprint), ≥ 8 m above the sea for houses, nausts at the shore (ground 0.5-3 m, facing the water), no plot in lake water, ≥ 4 m between footprints, inside the island's radius, none within 600 m of a Hunt.json camp centre or 25 m of a Hunt.json road (the M2 hunt's ground stays exactly as it is); houses face downslope ±30°; roles per row below; the cairn on the highest open ground within 300 m that is visible from the sea (a coarse LOS test on the heightmap toward 8 compass points); paths: door → byre → rack → boat, a minimum spanning tree over the settlement's door nodes plus each door's nearest byre/rack/boat node, polylines sampled every 8 m with `h`.
- Previews (`--preview`): `Data/World/SettlementsPreview/<id>.png` 1024² top-down (hillshade + plots + paths), **ignored by git** (add the folder to `.gitignore`, §8 C2) and looked at.

| id | isle | type | plots (kit kinds) | notes |
|---|---|---|---|---|
| place_vardvik | isle_vardey | home_port | vardvik_layout.py | ~370 plots after the re-theme |
| place_skarfasker | isle_skarfasker | hamlet | 10-14: blackhouse ×6, naust ×3, netrack ×3, garth ×4, cairn_b | fowlers' crofts on the cliff-top side; Tóki's house is the westmost (`landmark: place_toki_house`) |
| place_hagey | isle_hagey | farmstead | 3 farms × (blackhouse, turf, byre=shed, garth ring) + cairn_b by the bay | Gormlaith's house (`landmark: place_gormlaith_house`); sheep pens (garth) |
| place_saetrey | isle_saetrey | shieling | bothy ×6, garth pens ×6, cairn_b | Varðvík's summer pastures, high ground 120-300 m |
| place_kaupangr | isle_kaupangr | market | 40-55: longhouse, shed, naust ×6, ropewalk_a, square_a (market), netrack, cairn_b | the Tíund depot = 4 sheds flagged `role: depot` |
| place_inis_chaorainn | isle_inis_chaorainn | gaelic | blackhouse ×8-10 in the wood's edge, garth, cairn_a | Gaelic households |
| place_inis_ghiuthais | isle_inis_ghiuthais | gaelic | blackhouse ×6-8 (clearings), cairn_a | thickest forest |
| place_hrimey | isle_hrimey | croft | blackhouse ×4-6, bothy, cairn_b ("winter cairn") | arctic; low and sheltered |
| place_hjallnes | isle_hjallnes | farmstead | 8-12 on terraces: turf, longhouse, garth; cairn_b (unlit) | the Tíund beacon tower is M6 |
| place_grasey | isle_grasey | shieling | bothy ×2-3, garth, cairn_a (minor) | sheep summering |
| place_lyngey | isle_lyngey | shieling | bothy ×6-8 round a square_b (fair), cairn_b | midsummer fair |
| place_ketilshofn | isle_ketill | hamlet | 16-24 at the harbour pad (13124, 17710): turf, longhouse, naust ×5, netrack | the Tíund's harbour families |
| works_ketill | isle_ketill | works | in the pit (floor ~70-90 m, found as the lowest dry basin inside the island's radius): stickhall_a = **Hettuskáli** at the hall pad (13131, 17632) (`landmark: place_hettuskali`), mew_a ×6, mew_b (the Great Mew under construction) on the pit floor (`landmark: place_great_mew`), ropewalk_a ×2, slingframe_a ×3, netrack ×4 | no smelter, no forge glow (§13) |
| camp_lundr | isle_lundr | camp | none (Hunt.json builds it) | the Measuring Camp; Settlements.json records its centre (4230, 6962) |
| camp_jadarey | isle_jadarey | camp | bothy ×2, netrack ×3 | the northern net-camp (M6 staffs it) |
| camp_varpa | isle_varpa | camp | bothy_b, cairn_b (`fireH`, unlit: the relay fire) | the picket post |

Places.csv rows the integrator appends (`id,kind,display,ascii,gloss`; P2 and P4 list theirs in their reports, P1's `rename_stage.py --check` verifies them):
`camp_jadarey,place,the Jaðarey net-camp,the Jadarey net-camp,the Tíund's northern camp` · `camp_varpa,place,the Varpa post,the Varpa post,the Tíund's picket` · `works_ketill,place,the Kettle works,the Kettle works,the Tíund's works in the pit` · `place_toki_house,place,Tóki's house,Toki's house,` · `place_gormlaith_house,place,Gormlaith's house,Gormlaith's house,` · `place_klakkr_lookout,place,the lookout on Klakkr,the lookout on Klakkr,` · `place_mor_hut,place,Mór's beacon hut,Mor's beacon hut,` · `place_deed_post,place,the deed-post,the deed-post,Mór's carved tally post` · `cairn_vardfell,place,Mór's cairn,Mor's cairn,lit every spring for fifty years`. Existing ids are reused (`place_austrvarda`, `place_vestrnaust`, `place_fjallskali`, `place_great_mew`, `place_hettuskali`, the squares).

### 6.3 Places (P2: `Tools/WorldBake/places.py`)

```
python3 Tools/WorldBake/places.py [--world …] [--res 8129] [--dry-run] [--preview]
```
Writes `Data/World/Places.json`. Rules:
- **perch** (~600): local maxima of height in a 7×7 window on the 8129 grid (5.5 m), prominence ≥ 6 m over the window's ring, top area ≥ 6 m² (≥ 2 samples within 1.5 m of the max), ≥ 40 m apart; plus `roof` perches on hall ridges (plots with role `hall`, ridge height from `kit_norse_sockets.json` / kit_stats bounds) flagged `roof` + `listen`.
- **viewpoint** (33): one per island: the highest perch whose 8 km radial view (16 rays, 64 steps) sees the most sea and land cells; id `view_<island ascii lower>`.
- **picture_stone** (20): authored anchors first — Hrímey's "Lost Valley" (a sheltered valley floor near the island's largest lake), Karlinn's foot (−3375, 4275 → the nearest flat shore ≥ 3 m), Kistan's east-face overhang shelf (the prologue stone, near the island's east cliff top) — then one per island in this order until 20: Varðey (Varðfell's saddle), Hagey, Sætrey, Lyngey, Skarfasker, Hjallnes, Grasey, Inis Chaorainn (`gaelic`), Inis Ghiuthais (`gaelic`), Eilean nan Eas (`gaelic`), Mýrey, Lundr, Skógey, Urðey, Selvær, Hamarsey, Hvítserkr; each on ground with slope < 0.2, 20-200 m from a settlement or path, facing (yaw) east ("faces the dawn"). Ids `stone_01..20`.
- **lair_candidate** (≤ 18): SYS_OpenWorld §6.1 rules 1-6 (shelf ≥ 14 × 10 m slope < 0.25; a face behind ≥ 0.9 slope and ≥ 25 m tall; elevation ≥ 30 m; facing away from `windBearing` ±60°; no settlement within 2.5 km; ≥ 2 per biome), never on Kistan (§4.1: not a lair) or Hellisey's caves. Ids `lair_c01..`.
- **story_lair** (3, `authored`): `isle_mavastakkr_lair` (the 104 m plateau's sheltered edge), `stack_snaelda_lair` (top), `stack_stedji_lair` (the 17 m shelf near the top).
- **cairn**: every settlement's cairn (from Settlements.json), `cairn_vardfell` (Mór's, `lit`, `fireH` 5.2), Austrvarða is a **landmark** (`place_austrvarda`, `fireH` 41.5, not lit). `fireH` from `kit_norse_sockets.json`.
- **landmark**: every `rename.json` landmark with its (x, z) snapped to the ground (stacks to their top), plus the settlement landmarks (`place_fjallskali`, `place_vestrnaust`, `place_toki_house`…) from World.json plots with `landmark`.
- Each place gets `isle` (nearest island id by the same edge-distance rule as `NearestIsland`).
- `Tools/WorldBake/validate_places.py` (P2): schema, counts (perch ≥ 400, viewpoint = 33, picture_stone = 20, story_lair = 3, lair_candidate 12-18, cairn ≥ 12), every `name` id exists in Places.csv, every settlement plot index valid, no plot in water (Masks A) or on slope > 0.35, no two footprints overlapping (kit_stats bounds), every Regard settlement present with the right `regard` index.

### 6.4 Varðvík (P4: `Tools/WorldBake/vardvik_layout.py`)

```
python3 Tools/WorldBake/vardvik_layout.py [--world …] [--res 8129] [--tier2] [--dry-run] [--preview]
```
Rewrites the Varðvík plots in World.json `village` (all 451 entries are Varðvík's today: x −807…731, z −2669…−1471) and tags every one `settlement: place_vardvik` with a `role`. Writes `Data/World/TerrainPatches.json` only with `--tier2`. Preview `Data/World/SettlementsPreview/place_vardvik.png` (before/after side by side; ignored by git).

#### 6.4.1 Tier 1 (required): on the existing terrain

| Change | Rule |
|---|---|
| Klakkr's crown | remove every plot within 70 m of (205, −2060) above h 200 (12 today); add `garth_a` sheep-walls ×6 following the 215-225 m contour, `netrack_b` fish racks ×4 on the ledges (h 120-200, slope < 0.3), `bothy_b` lookout hut on the crown (`landmark: place_klakkr_lookout`) |
| Stilts | keep 21 of the 105 `stilt` plots (the 21 with the steepest drop under them, spread ≥ 40 m apart); each removed stilt plot becomes a `turf` house if its levelled radius fits with slope < 0.25 (else dropped); every new turf house gets a `garth_a` ring (3-5 segments) on its downhill side = **terraced garths** stepping up from the shore |
| Austrvarða | the east plinth top (145, −1480; h ≈ 18.4): `austrvarda_a` (`role: landmark`, `landmark: place_austrvarda`, yaw facing the sea) |
| Vestrnaust | the west plinth top (−205, −1480; h ≈ 18.3): `naust_b` (`landmark: place_vestrnaust`) + a turf cap (`garth_b` turf-topped wall arc ×3 round the plinth edge) |
| Fjallskáli | a cluster at (−320, −2790): `longhouse_b` ×1.25 as the hall (`role: hall`, `landmark: place_fjallskali`), a byre (`shed_b`) and a smithy (`blackhouse_b`, `role: workshop`) round a yard walled with `garth_a`/`garth_b` (gate toward the stair); each building at its own footprint's mean ground, `sink` up to 0.8 m on the uphill side |
| The old hall shelf | (−20, −2790): a hay-garth (`garth_a` ring) + 2 `shed_a` barns; nothing monumental |
| Skálastigr | sheep-gates (`garth_b`) at the stair's bends (−34, −2490) and (−50, −2600); its flagstones are the existing carved stair (the switchback that bends west needs Tier 2's terrain; not in Tier 1) |
| Varðfell | Mór's beacon hut `bothy_a` (`landmark: place_mor_hut`), her cairn `cairn_b` (Places `cairn_vardfell`, `lit`), her deed-post `deedpost_a` (`landmark: place_deed_post`) on the summit plateau nearest (−60, −3480) with slope < 0.2 |
| Squares | keep the three (Naust-torg, Klakkr-torg, Brunnr) and tag them `landmark: place_naust_torg / place_klakkr_torg / place_brunnr` |
| Roles | cottage/turf/longhouse/tall/hallhouse/stilt → `house`; shed → `byre` (inland) or `boatshed` (≤ 6 m above the sea); square → `square` |

Varðvík totals after Tier 1: ~451 − 12 − 84 + (≤ 84 turf) + ~60 walls/props ≈ 450-490 plots (the Bench budget in §7.6 covers it: they are ISM instances of a few meshes).

#### 6.4.2 Tier 2 (optional, only with `--tier2`, §9.5)

Writes `Data/World/TerrainPatches.json` (format: `DragonTerrainPatch.h`) with exactly: `lower_disc` at the west plinth (r 40, blend 25, to 3.0 m: Vestrnaust's low turf skerry, the naust re-placed at 3 m); `lower_capsule` along Klakkr's saddle (330, −2085) → (430, −2110), r 45, blend 30, to 70 m; `flatten_rect` for Fjallskáli's shelf (−320, −2790), half 34 × 24, blend 20, to the footprint's median ground; and re-lays the affected plots on the patched heights. `Tools/WorldBake/terrain_patch.py` (P4) is the Python twin of `DragonTerrainPatch.h` and writes `Data/World/terrain_patch_cases.json` (40 sample points with expected heights) for `Tests/Core/test_terrain_patch.cpp` (P4).

### 6.5 The Norse kit (P3: `Tools/VillageKit/kit_norse.py`)

```
/Applications/Blender.app/Contents/MacOS/Blender -b -P Tools/VillageKit/kit_norse.py -- [--only a,b] [--no-render] [--no-export] [--samples N] [--sheet]
```
It imports `build_kit` (its `main` is guarded) and reuses `make_materials`, `mb_to_object`, `export_glb`, `setup_scene`, `make_field`, `frame_camera`, `render`, and `kit_geom`'s MATS (WOOD, GREY, STONE, TURF, GRASS); own recipes in `kit_norse.py` (+ `norse_parts.py` if it grows). Conventions as `build_kit.py`: metres, Z up, origin at ground centre, main door to local +X. Outputs: `Data/Village/<name>.glb` (ignored), `Data/Village/Previews/norse_<name>.png` + `norse_sheet.png` (ignored), `Data/Village/kit_norse_stats.json` and `Data/Village/kit_norse_sockets.json` (tracked). Budgets: ≤ 25 MB per glb (2K textures, reuse the village's), ≤ 400k tris (Nanite), `austrvarda_a` ≤ 900k.

| Mesh | What (STORY_BIBLE §4.2, §5.1, §6.7, §14) |
|---|---|
| `cairn_a` | a 2.5 m waymarker cairn of rounded field stones, a flat offering stone at its foot |
| `cairn_b` | a 5 m settlement cairn, dry-stone, a stone fire-pit on top (socket `fire` 5.2 m), a few soot marks |
| `blackhouse_a/b` | thick double dry-stone walls with an earth core, rounded corners, a low thatch roof roped down with stone weights, one low door, no chimney (smoke through the thatch: socket `smoke`); b is longer with an attached byre |
| `bothy_a/b` | the shieling bothy: tiny drystone hut with a turf roof, a peat stack by the door; b with a lean-to (the lookout / picket) |
| `ropewalk_a` | a 60 m rope-walk: a long low open-sided shed on posts with a turf-and-board roof, a spinning wheel frame at one end, rope on trestles |
| `netrack_a/b` | a = net-drying rack (poles, crossbars, nets hanging); b = fish-drying rack (hjallr: slatted, cod hung in pairs) |
| `mew_a` | a mew cage: oak posts and lashed slats, 4 × 4 × 3 m, a perch bar, a hooded door; no iron |
| `mew_b` | the Great Mew **under construction**: a 24 × 16 × 12 m oak cage frame, half-slatted, scaffolding and a shear-legs crane, timber piles |
| `slingframe_a` | the torsion sling frame (the fleyg-net frame's yard version): an A-frame of oak with twisted-rope skeins and a throwing arm with a net cradle; a crank; **no bolt, no trough, no spear** |
| `stickhall_a` | Hettuskáli: a long turf-and-timber hall, 30 × 10 m, a deep covered porch on the long side where the **stick-wall** (racks of tally-sticks and cords) is half visible; a hood-crest on the gable (a falcon hood, carved) |
| `naust_a/b` | the boathouse: stone side walls, turf roof, open to the shore; b broader with a færing inside |
| `austrvarda_a` | **Austrvarða**: a 40 m tapering dry-stone cone in broch courses (courses 0.25-0.4 m, batter ~12°, a base 24 m across, top 6 m), a timber walkway spiralling 2 turns round it on cantilevered beams with a rope rail, an iron fire-basket on a short mast at the top (socket `fire` 41.5 m), cold (no soot) — a single squat wide-based cone that holds nothing; no statue, no figure |
| `garth_a/b` | a = 8 m dry-stone garth wall segment, turf-topped; b = with a wooden sheep-gate |
| `deedpost_a` | Mór's deed-post: a 2.2 m oak post, 50 tally notches down one face, a few small carved scenes (a cairn, a boat, a fish) |

`kit_norse_sockets.json`: `{ "<mesh>": { "fire": [x, y, z], "smoke": [x, y, z], "door": [x, y, z], "ridgeH": h } }` (metres, local; the hearths and places.py read it).
Previews: a contact sheet with every kind beside a 1.8 m person silhouette for scale; **look at it** (§0) and check: one cairn reads as a cairn, not a tower or a statue; no horned or monstrous ornament; no metal cages.

### 6.6 Mór's hand (P5: `Tools/WorldBake/map_ink.py`)

```
python3 Tools/WorldBake/map_ink.py [--res 4096] [--labels runic|both|none] [--only ink,charcoal,blank,hatch,icons]
```
Reads `Heightmap_8129.r16` (memmap), the Masks, World.json (island centres and radii for the caption anchors; renamed or not: it maps names through `WorldKeys.csv`/ids), `Content/UI/Strings/Places.csv` (the runic captions) and fonts from `Content/UI/Fonts`. It bakes **cartography only**: every icon (cairns, settlements, stones) is drawn live by the chart so discovery and charcoal mode can hide it. The integrator adds a `--style ink` dispatch to `map.py` (§8 T2).
- **Map_Ink_4096.jpg** (quality 88): calfskin vellum (warm cream, fibre noise, faint hair-follicle stipple, uneven tanning blotches, a darker deckled margin of 40 px), sea in a verdigris-tinted wash with **wavy hatching** every 21 px (3-sine rules), land as an ochre wash in five elevation bands with a NW hillshade at 2.6×, contours at 0, 260, 560 and 820 m (marching squares, hand wobble hashed by position), coastline ink pooling (3 strokes, iron-gall brown-black), peak glyphs on local maxima, glaciers as blank vellum with blue-ink stipple, rivers as single fine strokes, a **compass rose of original design** in the SE corner (a ring of 32 tally-notches, long at the cardinals, with the north mark as the rune ᛏ standing on the ring; no fleur-de-lis), and runic captions (Younger Futhark long-branch transliteration of the display name; ð/þ → ᚦ, á/a → ᛅ…; a table in the script) beside each island's live-label anchor, offset below it. `--labels both` also writes Latin captions (for a press/still export, not used by the game).
- **Map_Charcoal_2048.jpg**: the same coast and hillshade as a soft charcoal sketch on the vellum (grey-black, smudged, no labels, no rose, no hatching).
- **Map_Blank_1024.png**: the vellum alone with faint cloud whorls (the fog's RGB).
- **Hatch.png**: 96×32, three 32-px tiles (single 45° hatch, cross-hatch, dense + stipple), white on transparent.
- **ChartIcons.png/json**: the cells of §4.1, drawn as ink glyphs (PIL vector drawing at 4× then downsampled), white on transparent.
- Writes a preview sheet `Data/World/MapPreview/ink_sheet.png` (ignored) with the four images and a 1:1 crop of Varðvík; look at it.
Original cartography only: no copied map style, no film map motifs (no dragon drawings, no Viking-ship cartouche, no "Here be dragons").

### 6.7 World.json after M3 (the plot fields)

```json
{ "x": 145, "z": -1480, "h": 18.4, "yaw": 0.0, "kind": "austrvarda", "s": 1, "r": 13, "stilt": false,
  "settlement": "place_vardvik", "role": "landmark", "mesh": "austrvarda_a", "landmark": "place_austrvarda",
  "sink": 0.6, "by": "vardvik_layout.py" }
```
`settlement`, `role` on every plot; `mesh` (explicit kit mesh), `landmark` (a Places.csv id), `sink` (metres, overrides `ADragonVillage::SinkM`) and `by` (the tool that wrote it) optional. Islands: `{ "name": "isle_vardey", "id": "isle_vardey", … }`.

### 6.8 Hearths (P4: `Private/DragonHearths.cpp`)

As `DragonHearths.h`. Ridge heights per kind (m, before scale): cottage 4.8, turf 3.6, longhouse 5.5, hallhouse 6.5, tall 7.5, stilt 9.5, shed 3.2, blackhouse 3.4, bothy 2.6, stickhall 7.0, naust 3.0 (no smoke), from `kit_stats.json`/`kit_norse_stats.json` bounds when present. Lamps only on house/hall/hut. Beacons: places with `fireH >= 0`.

---

## 7. Verification

### 7.1 World shots (`DragonWorldShots.h`, P4)

Cameras orbit a target: **camera = target + (bearing from the target, distance, height above the target)**, bearing as a compass bearing (0 north = −Y), camera Z clamped ≥ HeightAt + 15 m; the camera looks at the target.

| Shot | Target | Bearing / dist / height | Hours, weather | Flags, notes |
|---|---|---|---|---|
| `vardvik_harbour_dusk` | (−20, −1900) at 15 m | 180° / 1000 m / +30 m | 21.6, Fair | none: Austrvarða cold; lamps on (sun < 4°); hearths prewarmed; FOV 50 |
| `vardvik_austrvarda_lit` | `place_austrvarda` + fireH | 140° / 420 m / −5 m | 23.4, Fair | `austrvarda_lit`; FOV 45; settle 10 s (the fire's FX) |
| `vardvik_hall` | `place_fjallskali` + 8 m | 140° / 260 m / +45 m | 15.0, Fair | FOV 50 |
| `world_skarfasker` | `place_skarfasker` centre + 5 m | 200° / 350 m / +120 m | 14.0, Fair | FOV 50 |
| `world_hagey` | `place_hagey` centre + 5 m | 160° / 420 m / +140 m | 11.0, Fair | FOV 50 |
| `ketill_pit` | `works_ketill` centre + 10 m | 180° / 450 m / +160 m | 16.5, Overcast | FOV 55 |
| `dragon_close_eyes` | his head | portrait: CloseAim = the head bone (`Head.1`, else root + (540, 0, 160) cm) in his frame; CloseOffset = aim + (220, 150, 30) cm; FOV 24 | 10.0, Fair | grounded at (5400, 6100) facing 200°, the dragon shown; `-OldLook` A/B |
| `dragon_spark` | the bolt | side camera: SideOffset (600, 2400, 150) cm, SideAim (900, 0, 60) cm, FOV 40 | 17.0, Fair | hovering 60 m AGL over the sea at (−400, −700) facing south (yaw 90°); fires at a sea point 260 m ahead; FireLead −0.12 s (mid-flight) |

Run: `Tools/mini.sh shot vardvik+world_+ketill+dragon_ m3world`. Judge: the looks of §2 (no colossi, no village on the rock, Austrvarða one cone; amber round pupils; white-gold bolt) by eye, and re-runs with `imgdiff.py`.

### 7.2 Chart shots (`DragonAtlasFake.h`, P7; FDragonUIShots edit H)

`ui_chart_ink_z1`, `ui_chart_ink_z4`, `ui_chart_eagle_z1`, `ui_chart_eagle_z4`, `ui_chart_charcoal` (Hub at Chart, `FDragonAtlasFake::Apply`), `ui_minimap` (HUD Calm + minimap on over Varðvík's harbour mouth at 120 m). Names get the gallery's res tags (`ui_chart_ink_z1_1080`). Run: `Tools/mini.sh shot ui_chart+ui_minimap m3ui -UiFake -UiShotRes=1920x1080+1280x720@150`.

### 7.3 Names in the HUD and `-AsciiNames`

- `Tools/mini.sh shot ui_hud_arrival m3names -UiFake` → the banner reads **VARÐEY**; `… m3ascii -UiFake -AsciiNames` → **VARDEY**.
- Real data: `Tools/mini.sh shot 60_spot m3region -AutoShotSpots=0:-5850:300:0:14` (over Varðey, HUD on) → the region line "Varðey"; with `-AsciiNames` → "Vardey". The log shows `[Ids] … ascii=1`.
- `-AsciiNames` = `df.AsciiNames 1` from the command line (§8 E2). Every FDragonIds consumer already honours it.

### 7.4 Here (dev Mac)

- `make -C Tests/Core`: `test_atlas.cpp` (P6), `test_places.cpp` (P2: loads the real `Data/World/{Settlements,Places,World}.json` via `DF_REPO_ROOT` when present, else a fixture), `test_terrain_patch.cpp` (P4).
- `python3 Tools/check_includes.py`, `python3 Tools/ip_grep.py`, `python3 Tools/WorldBake/rename_stage.py --check`, `python3 Tools/WorldBake/validate_places.py`, `python3 Tools/UI/check_ui_strings.py`, `python3 Tools/Story/validate.py`.
- Blender previews (P3, P8) and the map sheet (P5), looked at with Read.

`test_atlas.cpp` must cover: the two radius laws at AGL 0/100/2000; VisibilityFactor products; a stamp's value at the centre (255), at 0.85 R (soft), at R (0); max-blend never lowers; a second identical stamp returns an empty rect; dirty rect bounds; Pack/Unpack round trip at q 4 (values on the level grid survive exactly; a random grid round-trips within 255/15/2); a corrupt Base64 fails cleanly; `{}` → defaults; a full blob round trip (`==`); ComposeVeil (ink vs charcoal; the 3×3 mean at an edge); ChartedFraction with a mask; DiscoverySet never regresses; Trail spacing, ring wrap at 600, AlphaForAge ends; PinBook limit 64, ids not reused after Remove, ClampLabel on multi-byte text ("Varðvík ǫ" to 3 code points); StoryMayRetake at 119/121 s; Heat half-life (48 h → 0.5), held floor, levels.

### 7.5 UE automation (mini; P6 `Private/Tests/DragonAtlasTest.cpp`, P2 `Private/Tests/DragonPlacesTest.cpp`)

- `DragonFlight.Atlas.SaveRoundTrip`: stamp a fake flight, add pins and a track, save through `UDragonSaveSubsystem::BuildSave`, load it into a fresh state, compare `GetData()` (==) and the veil buffer.
- `DragonFlight.Atlas.Charcoal`: `chart_inked` 0 → `SheetFor(Ink) == Charcoal`; set the flag, tick 1.1 s → Ink, `ConsumeInkReveal()` true once.
- `DragonFlight.Places.Load`: the index loads, 12 Regard settlements with the right regard indices, `SettlementAt` at Varðvík's square, `Query` returns perches near Varðfell.
- Existing: `DragonFlight.Save`, `.Story`, `.Hunt`, `.UI.*` must still pass.

### 7.6 Bench

`-Bench` all legs vs the last run (average within +1 ms), and `-Bench -NoHearths` as the A/B; `[Hearths] … ms=` ≤ 0.15, `[Atlas] stamp ms=` ≤ 0.25 in the telemetry.

---

## 8. Integrator: edits to existing files

Do these after all packages land, then build. Code is exact where given; "anchor" names the existing line to put it beside.

**A. Builder (`Source/DragonFlightEditor/`)**
- A1 `Public/DragonArchipelagoBuilder.h`, `FDragonBuildOptions`: after `bMaterialsOnly` add
```cpp
	/** M3: only import the UI art (Content/UI maps -> /Game/UI, DXT1 + mips) and copy the runtime data. */
	bool bUiOnly = false;
	/** M3: with -VillageOnly, import only the kit meshes that are not in /Game/World/Village yet. */
	bool bVillageMissingOnly = false;
```
  and in the class: `/** M3: Content/UI/{Map_4096,Map_Ink_4096,Map_Charcoal_2048,Map_Blank_1024,ChartIcons} -> /Game/UI/T_* (fresh each run). */ static int32 ImportUiArt();`
- A2 `BuildArchipelagoCommandlet.cpp` `Main`: `O.bUiOnly = FParse::Param(*Params, TEXT("UiOnly")); O.bVillageMissingOnly = FParse::Param(*Params, TEXT("VillageMissingOnly"));`
- A3 `DragonArchipelagoBuilder.cpp` `ImportUiArt()` (new function body, beside `ImportVillage`):
```cpp
int32 FDragonArchipelagoBuilder::ImportUiArt()
{
	// The chart's sheets as cooked textures: ImportFileAsTexture2D would make 64 MB uncompressed BGRA with
	// no mips per 4096² map; DXT1 with mips is ~11 MB (SYS_UI §8.1). The loose files stay as the fallback.
	struct FArt { const TCHAR* File; const TCHAR* Asset; bool bAlpha; };
	const FArt Arts[] = {
		{ TEXT("Map_4096.jpg"), TEXT("T_Map"), false }, { TEXT("Map_Ink_4096.jpg"), TEXT("T_MapInk"), false },
		{ TEXT("Map_Charcoal_2048.jpg"), TEXT("T_MapCharcoal"), false }, { TEXT("Map_Blank_1024.png"), TEXT("T_MapBlank"), false },
		{ TEXT("ChartIcons.png"), TEXT("T_ChartIcons"), true } };
	const FString Src = FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir() / TEXT("UI"));
	int32 N = 0;
	for (const FArt& A : Arts)
	{
		const FString Pkg = FString(TEXT("/Game/UI/")) + A.Asset;
		if (UEditorAssetLibrary::DoesAssetExist(Pkg)) UEditorAssetLibrary::DeleteAsset(Pkg);
		UTexture2D* T = ImportTexture(Src / A.File, TEXT("/Game/UI"), A.Asset, false, false);
		if (!T) { Log(FString::Printf(TEXT("! ui art %s missing"), A.File)); continue; }
		T->LODGroup = TEXTUREGROUP_UI;
		T->MipGenSettings = TMGS_SimpleAverage;      // the UI group defaults to no mips; zoomed-out sheets need them
		T->CompressionSettings = TC_Default;
		T->CompressionNoAlpha = !A.bAlpha;           // DXT1 for the opaque sheets, DXT5 for the icons
		T->SRGB = true;
		T->NeverStream = false;
		T->PostEditChange();
		UEditorAssetLibrary::SaveLoadedAsset(T, false);
		Log(FString::Printf(TEXT("ui art %s -> %s %dx%d"), A.File, *Pkg, T->GetSizeX(), T->GetSizeY()));
		++N;
	}
	return N;
}
```
- A4 `Build`: before `if (Options.bHuntOnly)` add
```cpp
	if (Options.bUiOnly)
	{
		const int32 N = ImportUiArt();
		CopyRuntimeData();
		Log(FString::Printf(TEXT("ui-only: %d textures imported, runtime data copied in %.0f s"), N, FPlatformTime::Seconds() - T0));
		return N > 0;
	}
```
  In the `bVillageOnly` branch and `ImportVillage()`: when `bVillageMissingOnly`, skip a `Base` whose `Dest` directory already exists (pass the flag as a parameter `ImportVillage(bool bMissingOnly = false)`; update the declaration). In the full build line add `ImportUiArt();` after `ImportHuntKit();`.
- A5 `CopyRuntimeData`: add `FString(TEXT("Settlements.json")), FString(TEXT("Places.json")), FString(TEXT("TerrainPatches.json"))` to the `for` list (missing files are skipped already), and after the input block:
```cpp
	// The dragon's look (M3): Data/Dragon/look.json -> Content/DragonData/look.json (staged NonUFS).
	{
		const FString LookSrc = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT("Data/Dragon/look.json"));
		const FString LookDst = FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir() / TEXT("DragonData"));
		if (FM.FileExists(*LookSrc)) { FM.MakeDirectory(*LookDst, true); FM.Copy(*(LookDst / TEXT("look.json")), *LookSrc); }
	}
```
- A6 (Tier 2 only, §9.5) `BuildLevel`, after `FMemory::Memcpy(Heights.GetData(), …)`: load `BakeDir()/TerrainPatches.json` with `DragonBridge::LoadFileToStd` → `DragonCore::Json::Parse` → `DragonCore::TerrainPatch::FromJson`; if not empty `DragonCore::TerrainPatch::ApplyToR16(P, Heights.GetData(), Res, SizeCm / 100.0, ZScale)` and `Log("terrain patch: %d ops")`. (Include `Core/DragonTerrainPatch.h`, `Core/DragonJson.h`, `DragonCoreBridge.h`; the editor module already depends on DragonFlight.)

**B. Dragon import (`DragonArchipelagoBuilder.cpp` `ImportDragonFulo`)**
- B1 after the fin texture loop: `for (const TCHAR* G : { TEXT("T_Gestr_Body_D"), TEXT("T_Gestr_Eye_D"), TEXT("T_Gestr_Fin_Basalt"), TEXT("T_Gestr_Fin_Tideworn"), TEXT("T_Gestr_Fin_Storm") }) Tex(G, false, false); Tex(TEXT("T_Gestr_Body_Glow"), false, false);` (missing files are logged and skipped).
- B2 in `M_FuloSurface`'s custom node: add an input `SheenCol` to `Ins[]` and change the sheen line so the fresnel term is multiplied by it (`… * Sheen * SheenCol`), and connect `Ve(TEXT("SheenCol"), FLinearColor::White, 1620)` → `SheenCol`. White = today's look exactly (the fan look is unchanged until FDragonLook applies).
- Re-run: `Tools/mini.sh builder m3fulo -DragonFulo` (the mesh is not re-imported without `-ReimportFulo`).

**C. Config and ignore**
- C1 `Config/DefaultGame.ini`: `+DirectoriesToAlwaysCook=(Path="/Game/UI")` after `/Game/DragonFulo`; `+DirectoriesToAlwaysStageAsNonUFS=(Path="DragonData")` after `InputData`.
- C2 `.gitignore`: add `Data/World/SettlementsPreview/`, `Data/World/MapPreview/`, `Data/Dragon/Previews/gestr_*` (Previews is already ignored; keep), `Content/DragonData/`.

**D. Village (`Private/DragonVillage.cpp`)**
- D1 `LoadKit`, `Kinds[]`: append `TEXT("cairn"), TEXT("blackhouse"), TEXT("bothy"), TEXT("ropewalk"), TEXT("netrack"), TEXT("mew"), TEXT("slingframe"), TEXT("stickhall"), TEXT("naust"), TEXT("austrvarda"), TEXT("garth"), TEXT("deedpost")`; and record every loaded mesh by its full name: change the signature to `TMap<FString, TArray<UStaticMesh*>> LoadKit(TMap<FString, UStaticMesh*>* OutByName = nullptr) const;` (header) and `if (M) { Kit.FindOrAdd(K).Add(M); if (OutByName) OutByName->Add(N, M); }`.
- D2 `BeginPlay`: `TMap<FString, UStaticMesh*> ByName; const TMap<…> Kit = LoadKit(&ByName);` and inside the plot loop, before `UStaticMesh* Mesh = …`:
```cpp
		// M3: a plot may name its mesh (Austrvarða, Fjallskáli's hall); else the kind's variant by index.
		FString MeshName;
		UStaticMesh* Named = P->TryGetStringField(TEXT("mesh"), MeshName) ? ByName.FindRef(MeshName) : nullptr;
		double Sink = SinkM; P->TryGetNumberField(TEXT("sink"), Sink);
```
  then `UStaticMesh* Mesh = Named ? Named : (*Meshes)[(Index * 7919) % Meshes->Num()];`, and use `Sink` instead of `SinkM` in the transform. The `if (!Meshes || Meshes->Num() == 0) continue;` check becomes `if (!Named && (!Meshes || Meshes->Num() == 0)) continue;`. Fallbacks: add `{ TEXT("blackhouse"), { TEXT("turf") } }, { TEXT("bothy"), { TEXT("turf") } }, { TEXT("naust"), { TEXT("shed") } }` to the `Fallback` table (a kit missing a kind never leaves a hole).

**E. Ids (`Private/DragonIds.cpp`)**
- E1 `FromWorldIsland`: before `const FName* Id = …`:
```cpp
	// M3: World.json names its islands by id (rename_stage.py); an id maps to itself.
	if (WorldJsonName.StartsWith(TEXT("isle_")) && Ids().Rows.Contains(FName(*WorldJsonName))) return FName(*WorldJsonName);
```
  (`Rows` is the id table's map; use whatever lookup `IsKnown` uses.) `ToWorldIsland` needs no change: WorldKeys.csv is the identity table after `rename_stage.py --write-keys`.
- E2 `Load`, after the CSVs load: `if (FParse::Param(FCommandLine::Get(), TEXT("AsciiNames"))) { CVarAsciiNames->Set(1, ECVF_SetByCommandline); }` and add `ascii=%d` (`UseAscii()`) to the `[Ids]` log line.

**F. The spark (`DragonFX.cpp`, `DragonPlasma.cpp`, `DragonSfx.cpp`)**
- F1 `DragonFX.cpp` lines 25-27: the three `const FLinearColor Plasma*` become references to the look, resolved at use: replace with
```cpp
	// M3: the spark is white-gold with a copper fringe (STORY_BIBLE §3.3); -OldLook restores the fan's.
	#define PlasmaHot (FDragonLook::SparkLook().Hot)
	#define PlasmaBlue (FDragonLook::SparkLook().Core)
	#define PlasmaViolet (FDragonLook::SparkLook().Fringe)
```
  (inside the anonymous namespace's place; `#include "DragonLook.h"`; `#undef` all three at the end of the file). Also the plasma flashes at lines ~341 and ~378: replace their first colour `FLinearColor(0.7f, 0.75f, 1.f)` / `FLinearColor(0.6f, 0.7f, 1.f)` with `FDragonLook::SparkLook().Light`. **Do not touch the lightning colours (lines ~520-545).**
- F2 `DragonPlasma.h`: `Colour` default stays (a UPROPERTY); `DragonPlasma.cpp` `BeginPlay`: before `Glow->SetLightColor(Colour);` add `Colour = FDragonLook::SparkLook().Light;` and after each MID's scalars add `CoreMID->SetVectorParameterValue(TEXT("Colour"), FDragonLook::SparkLook().Core);` / `SheathMID->SetVectorParameterValue(TEXT("Colour"), FDragonLook::SparkLook().Fringe);`.
- F3 `DragonPlasma.h` class comment: "violet-blue sheath … a shriek" → "a white-gold heart inside a copper-fringed sheath … a flat clap as it leaves" (comment only).
- F4 `DragonSfx.cpp` `PlasmaShot`: first line `if (FDragonLook::SparkLook().bClap) { DragonSparkSfx::Clap(Ctx, At); return; }` (+ includes); the header comment line "a shriek" → "a flat clap (DragonSparkSfx)".

**G. Game mode (`Private/DragonGameMode.cpp`)**
- G1 after the village spawn block: `if (!FParse::Param(FCommandLine::Get(), TEXT("NoHearths")) && !TActorIterator<ADragonHearths>(GetWorld())) GetWorld()->SpawnActor<ADragonHearths>();` (+ include).

**H. UI shots (`Public/UI/DragonUIShot.h`, `Private/UI/DragonUIShot.cpp`)**
- H1 `FDragonUIShotSpec`: `uint8 AtlasScene = 0;   // EDragonAtlasScene (M3 chart shots)`.
- H2 `Bases`, after `Hub(TEXT("ui_chart"), …)`:
```cpp
		// M3: Mór's Chart (FDragonAtlasFake): ink and eagle at zooms 1 and 4, charcoal, and the minimap.
		for (const TCHAR* Nm : { TEXT("ui_chart_ink_z1"), TEXT("ui_chart_ink_z4"), TEXT("ui_chart_eagle_z1"), TEXT("ui_chart_eagle_z4"), TEXT("ui_chart_charcoal") })
		{
			FDragonUIShotSpec& S = Hub(Nm, EDragonHubTab::Chart, nullptr);
			S.AtlasScene = (uint8)FDragonAtlasFake::SceneForShot(Nm);
			S.SettleS = 2.4f;
		}
		{
			FDragonUIShotSpec& S = Add(TEXT("ui_minimap"), EDragonScreen::None);
			S.Hud = EUiFakeScene::Calm;
			S.AtlasScene = (uint8)EDragonAtlasScene::Minimap;
		}
```
- H3 `Apply`: at its end `if (Spec.AtlasScene) FDragonAtlasFake::Apply(World, (EDragonAtlasScene)Spec.AtlasScene);`; `Finish`: first line `FDragonAtlasFake::Restore(World);` (+ include `UI/DragonAtlasFake.h`).

**I. Photo director (`Public/DragonPhotoDirector.h`, `Private/DragonPhotoDirector.cpp`)**
- I1 `FShot`: `int32 WorldShot = -1;   // M3: index into WorldShots`; members `TArray<FDragonWorldShotSpec> WorldShots;` (+ `#include "DragonWorldShots.h"`).
- I2 `PlanShots`, after the hunt gallery block:
```cpp
	// M3: the world gallery (Varðvík, settlements, Ketill, the dragon's look), only when asked for.
	if (DragonWorldShots::IsRequested())
	{
		DragonWorldShots::Plan(GetWorld(), WorldShots);
		for (int32 i = 0; i < WorldShots.Num(); ++i)
		{
			const FDragonWorldShotSpec& W = WorldShots[i];
			FShot Ws; Ws.Name = W.Name; Ws.Hours = W.Hours; Ws.Weather = W.Weather; Ws.WorldShot = i; Ws.SettleS = W.SettleS;
			if (W.bDragonClose) { Ws.bDragonClose = true; Ws.bPose = true; Ws.PoseM = W.PoseM; Ws.PoseYaw = W.PoseYawDeg; Ws.bPoseGround = W.bPoseGround; Ws.CloseOffset = W.CloseOffset; Ws.CloseAim = W.CloseAim; Ws.CloseFov = W.CloseFov; }
			else if (W.bChase) { Ws.bChase = true; Ws.bPose = true; Ws.PoseM = W.PoseM; Ws.PoseYaw = W.PoseYawDeg; Ws.bPoseGround = W.bPoseGround; Ws.PoseSpeed = W.PoseSpeed;
				Ws.bSide = W.bSide; Ws.SideOffset = W.SideOffset; Ws.SideAim = W.SideAim; Ws.SideFov = W.SideFov;
				Ws.bDragonFires = W.bFire; Ws.Target = W.TargetM * 100.0; Ws.PlasmaLead = W.FireLead; }
			else { Ws.Location = W.CamM * 100.0; Ws.Rotation = W.CamRot; Ws.CamFov = W.CamFov; Ws.PoseSpeed = -1.f; }
			Ws.Script.bOn = true;
			Shots.Add(Ws);
		}
	}
```
- I3 where the hunt shot is staged (`if (S.HuntShot >= 0 …) DragonHuntShots::Stage(…)`) add `if (S.WorldShot >= 0 && WorldShots.IsValidIndex(S.WorldShot)) DragonWorldShots::Stage(GetWorld(), WorldShots[S.WorldShot]);`; where `DragonHuntShots::Finish` is called add `if (S.WorldShot >= 0 && WorldShots.IsValidIndex(S.WorldShot)) DragonWorldShots::Finish(GetWorld(), WorldShots[S.WorldShot]);`.

**J. Save (`Private/DragonSaveGame.cpp`, `Private/DragonGameInstance.cpp`)**
- J1 `BuildSave`, the blob loop: after the `Hunt` line add `UDragonAtlasSubsystem* Atlas = K == BlobKey(DFSave::KeyAtlas) ? UDragonAtlasSubsystem::Get(World) : nullptr;` and `if (Hunt) …; else if (Atlas) Save->SetBlob(K, Atlas->CaptureData()); else if (…Carried…)`.
- J2 the load path, after step 5b:
```cpp
	// 5c. The chart (M3): fog, trail, pins, the track, heat, the ink; a save from before M3 starts a blank charcoal chart.
	if (UDragonAtlasSubsystem* Atlas = UDragonAtlasSubsystem::Get(World))
	{
		DragonCore::Json J;
		if (Save->GetBlob(BlobKey(DFSave::KeyAtlas), J)) { Atlas->RestoreData(J); NewCarried.Remove(BlobKey(DFSave::KeyAtlas)); }
		else Atlas->ResetForNewSaga();
	}
```
- J3 `DragonGameInstance.cpp` beside `WS->ResetForNewSaga();`: `if (UDragonAtlasSubsystem* Atlas = GetSubsystem<UDragonAtlasSubsystem>()) Atlas->ResetForNewSaga();`.

**K. HUD (`Public/UI/DragonUITypes.h`, `Private/UI/Hud/SDragonHudLayer.cpp`, `HudClock.cpp`, `DragonHudModel.cpp`, `DragonUISubsystem.cpp`)**
- K1 `DragonUITypes.h`: `#include "UI/DragonUIMinimapTypes.h"` after the hunt types include; in `FUiHudFrame` after `FUiHuntView Hunt;`: `FUiMinimapView Minimap;      // M3 (DragonHudMinimap.h)`. Add `Minimap` to `EHudElement`? **No**: the minimap uses the Compass element's presence (keeps the settings table unchanged).
- K2 `SDragonHudLayer.cpp`: `Add(new FHudMinimap(), Dim | Top);` after `Add(new FHudClock(), Dim | Top);` (+ include `UI/Hud/DragonHudMinimap.h`). `HudClock.cpp` `Paint`: `const float Down = Ctx.F().Minimap.bOn ? FDragonTuned(TEXT("Minimap.Size"), 200.f) + 16.f : 0.f;` added to the clock's and weather's Y.
- K3 `DragonHudModel.cpp` `BuildObjective`: when `UDragonAtlasSubsystem::GetTrack().Kind` is Pin or Place, set the view's sub line to `FDragonStrings::Format("ui.hud.tracking", {label})` and its distance/bearing to the track's position (the story objective still shows its line).
- K4 `DragonUISubsystem.cpp` after `if (FDragonUIFake::IsOn()) FDragonUIFake::FillHud(Frame, Frame.RealTime);`: `BuildMinimapView(W, FDragonUISettings::Get().bMinimap, RealDt, Frame.Minimap);` (+ include). The `ui_minimap` shot turns the setting on through `FDragonAtlasFake::Apply` (and restores it), so -UiFake needs nothing else.

**L. The dragon (`Private/DragonWebRigFulo.cpp`, `Public/DragonWebRigComponent.h`, the Journey ▸ Dragon page)**
- L1 after the Fulo rig is built (where `FinMaterial` is resolved), call `FDragonLook::Apply(Mesh); FDragonLook::ApplyFin(Mesh, FDragonLook::SavedFin());` and stop calling the fan `SetFinStyle` (keep the function for `-OldLook`: `if (FParse::Param(FCommandLine::Get(), TEXT("OldLook"))) SetFinStyle(SavedFinStyle());`).
- L2 in the rig's tick (or `ADragonPawn::Tick` after `TickWaterFlight`): `FDragonLook::ApplyWetness(Mesh, Pawn->GetWet01());`.
- L3 `FinStyleName`/`NumFinStyles`/`SavedFinStyle`/`SaveFinStyle` callers on the Journey ▸ Dragon page (`SDragonJourneyPage` dragon section) switch to `FDragonLook::NumFins/FinName/SavedFin/SaveFin/ApplyFin`; delete the fan names array `Shown[]` ("Red (first film)", "Strike class"…) and `GFinNames` stays only for `-OldLook`. Strings: `hub.csv` rows `ui.dragon.fin.{black,red,brown,blue,purple,flames,strike,bare}` are deleted; `ui.dragon.fin.desc` → the text of `ui.dragon.fin.desc_m3`.

**M. Settings (`Public/UI/DragonUISettings.h`, `Private/UI/DragonUISettings.cpp`, `Private/UI/Screens/DragonSettingsRows.cpp`, `settings.csv`)**
- M1 `FDragonUISettings`: `uint8 ChartStyle = 0;   // EDragonChartStyle: 0 Ink (Mór's chart, Q13), 1 Eagle` after `bMinimap`; persistence `AddEnum(Out, EG::Hud, TEXT("ChartStyle"), S.ChartStyle, NChartStyle);` with `static const TCHAR* NChartStyle[] = { TEXT("Ink"), TEXT("Eagle") };` (use `AddEnum`'s existing uint8 path).
- M2 `DragonSettingsRows.cpp`: the greyed minimap row becomes `AddControlRow(TEXT("minimap"), Toggle(&S::bMinimap, EG::Hud), Changed(&S::bMinimap), Reset(&S::bMinimap, EG::Hud));`; `settings.csv` `ui.set.minimap.desc` → "A small chart in the corner, turning with him."

**N. World subsystem (`Public/DragonWorldSubsystem.h`, `Private/DragonWorldSubsystem.cpp`)**
- N1 `FDragonIsland`: `UPROPERTY(BlueprintReadOnly) FName Id;   // isle_* (M3); None for an unknown name`; in `Load`: `I.Id = FDragonIds::FromWorldIsland(I.Name);` (+ include).
- N2 `/** The id of the island nearest a point (UE cm) and the distance to its edge (cm; < 0 over it). */ FName NearestIslandId(const FVector& Where, double& OutDistance) const;` implemented as `NearestIsland` returning the island's `Id`. `FDragonIds::IslandAt` uses it (`return WS->NearestIslandId(WorldCm, Distance);`).
- N3 (Tier 2 only) `LoadHeightmap`: after the samples load, apply `TerrainPatches.json` from `DataDir()` with `DragonCore::TerrainPatch::ApplyToR16` (same as A6), so `HeightAt` matches the landscape.

**O. UI assets (`Public/UI/DragonUIAssets.h`, `Private/UI/DragonUIAssets.cpp`)**
- O1 `EDragonTex` before `Count`: `MapInk,  // Map_Ink_4096.jpg: Mór's Chart (M3)`, `MapCharcoal,  // Map_Charcoal_2048.jpg`, `MapBlank,  // Map_Blank_1024.png`, `ChartIcons,  // ChartIcons.png + ChartIcons.json`.
- O2 `GTexInfo` rows: `{ TEXT("Map_Ink_4096.jpg"), TEXT("T_MapInk"), false }, { TEXT("Map_Charcoal_2048.jpg"), TEXT("T_MapCharcoal"), false }, { TEXT("Map_Blank_1024.png"), TEXT("T_MapBlank"), false }, { TEXT("ChartIcons.png"), TEXT("T_ChartIcons"), true }`.
- O3 `const FDragonAtlasCell* ChartIconCell(FName Name) const;` + `TMap<FName, FDragonAtlasCell> ChartIconCells;` loaded like `IconCells` from `ChartIcons.json` in `EnsureLoaded`.

**P. Hub chart page (`Private/UI/Screens/SDragonChartPage.cpp`)**
- P1 `HandleMenuAction`: first line `if (Chart.IsValid() && Chart->HandleAction(Action)) return true;` and delete the `MenuTertiary`/`MenuSecondary` cases (Track/Pin now); keep the Z/C zoom case.
- P2 `GetActionBar`: `Out.Add(BarItem(EDragonAction::MenuSubNext, …zoom…)); if (Chart.IsValid()) Chart->GetActionBar(Out);` (the chart adds Pin/Track/Style/Me per context).
- P3 the class comment in `SDragonChartPage.h` ("the sheet stays the relief chart in M1C") → "Mór's Chart (Ink) by default, Eagle as a toggle (M3)".

**Q. Story director (`Private/DragonStoryDirector.cpp`)**
- Q1 after `Objective = MoveTemp(O);` (≈ line 449): `if (Objective.bHasTarget) if (UDragonAtlasSubsystem* A = UDragonAtlasSubsystem::Get(this)) A->OnStoryObjectiveChanged(TEXT("story_objective"), Objective.TargetM);` (only when the serial advanced with a new target).

**R. Journey stats (`Private/UI/DragonUIData.cpp`)**
- R1 in the stats block: when `UDragonAtlasSubsystem::Get(WorldContext)` exists in Saga mode, `A.Add(TEXT("pct"), FText::AsNumber(FMath::RoundToInt(Atlas->GetChartedFraction() * 100.f)))` and use `ui.data.journey.stats_charted`.

**S. Places on the HUD region** — nothing: the region line already shows ids through FDragonIds (it shows "Varðey" as soon as World.json is renamed and E1 lands).

**T. Tools**
- T1 `Tools/WorldBake/bake.mjs`: replace the `RENAME` object literal with a read of the table, web key → id (the full bake is not re-run in M3; this keeps a future run from writing old names):
```js
// Names: Tools/WorldBake/rename.json (STORY_BIBLE §11), web/film key -> stable id. Display names live in Places.csv.
const RENAME = Object.fromEntries(
  JSON.parse(fs.readFileSync(path.join(HERE, "rename.json"), "utf8")).islands.flatMap((i) => i.was.map((w) => [w, i.id])));
```
  (`was` lists every key the current `RENAME` object has, verbatim, e.g. "Fireworm Island", plus the interim UE names.)
- T2 `Tools/WorldBake/map.py`: at the top of `main()`: `if "--style" in sys.argv and sys.argv[sys.argv.index("--style") + 1] == "ink": import map_ink; return map_ink.main()`.
- T3 `Tools/mini.sh` `sync`: after the Hunt.json line: `for f in Settlements.json Places.json TerrainPatches.json; do [ -f Data/World/$f ] && rsync -t Data/World/$f "$HOST:$RP/Data/World/"; done` and `[ -f Data/Dragon/look.json ] && rsync -t Data/Dragon/look.json "$HOST:$RP/Data/Dragon/"`; and a new subcommand `assets`: `rsync -t Data/Village/*.glb Data/Village/kit_norse_*.json "$HOST:$RP/Data/Village/"; rsync -t Data/Dragon/Fulo/Textures/T_Gestr_*.png "$HOST:$RP/Data/Dragon/Fulo/Textures/"` (big, run once per kit change).

**U. Docs** — `README.md` and `Docs/World.md`: replace every old island/region name with the new one (the `ip_grep.py` hits list them); `Docs/World.md` gains a "Names" paragraph pointing at `Places.csv` and `rename.json`. `Docs/STATUS.md`: M3 line.

**W. Delete** `Source/DragonFlight/Private/UI/Chart/SDragonChart.cpp` (replaced by P7's `ChartView.cpp`, `ChartPanel.cpp`, `DragonChartPainter.cpp`).

**X. `DragonFlight.Build.cs`**: nothing new (ImageWrapper is already used by the UI assets; RenderCore/RHI for `UpdateTextureRegions` are in `Engine`). Verify with the build.

---

## 9. Bake and builder procedure (with disk estimates)

### 9.1 On the dev Mac (integrator; in this order)

```
python3 Tools/WorldBake/rename_stage.py --write-keys            # World.json names -> ids; WorldKeys.csv identity
python3 Tools/WorldBake/rename_stage.py --check
/Applications/Blender.app/Contents/MacOS/Blender -b -P Tools/VillageKit/kit_norse.py -- --samples 64   # ~25-40 min
python3 Tools/WorldBake/vardvik_layout.py --preview             # Tier 1 (add --tier2 only per §9.5)
python3 Tools/WorldBake/settlements.py --preview
python3 Tools/WorldBake/places.py --preview
python3 Tools/WorldBake/validate_places.py
python3 Tools/WorldBake/map.py --style ink                      # = map_ink.py
/Applications/Blender.app/Contents/MacOS/Blender -b -P Tools/DragonModel/gestr_look.py -- --preview
python3 Tools/ip_grep.py && make -C Tests/Core && python3 Tools/check_includes.py
```
`vardvik_layout.py` before `settlements.py` (it reads the kit's footprints from `kit_norse_stats.json`; settlements.py collects Varðvík's tagged plots); `places.py` last (it reads both). Every script is idempotent (re-run safe) and reads the heightmap through `np.memmap` (no 126 MB copy in RAM beyond the pages touched, nothing on disk).

### 9.2 On the mini

```
Tools/mini.sh assets                     # Data/Village glbs (+0.45 GB), T_Gestr_* (~60 MB)   (§8 T3)
Tools/mini.sh build
Tools/mini.sh builder m3village -VillageOnly -VillageMissingOnly    # ~5-10 min: the 19 new meshes only
Tools/mini.sh builder m3fulo -DragonFulo                            # ~3-6 min: T_Gestr_* + SheenCol
Tools/mini.sh builder m3ui -UiOnly                                  # ~2 min: /Game/UI maps + CopyRuntimeData (renamed World.json, Settlements, Places, look.json)
```
then §11 step 5 onward. **No full builder run is needed for Tier 1**: the village is placed at runtime from World.json (ISM), the hearths and places are runtime, and the landscape is unchanged.

### 9.3 Disk

| Where | What | Size |
|---|---|---|
| Dev Mac | `Data/Village/*.glb` (19 new, ≤ 25 MB each; walls and posts far less) | ~0.35-0.45 GB |
| | `Data/Village/Previews/norse_*` | ~50 MB |
| | `Data/Dragon/Fulo/Textures/T_Gestr_*` (6 × 2K PNG) + previews | ~70 MB |
| | `Content/UI` maps + icons (tracked) | ~8 MB |
| | JSON (World.json +40 KB, Settlements ~0.3 MB, Places ~0.3 MB) | ~1 MB |
| | previews (settlements, map) | ~40 MB |
| | **total** | **~0.65 GB** (budget 3 GB) |
| Mini | `Data/Village` + `Data/Dragon` copies | ~0.5 GB |
| | `Content/World/Village/*` (Nanite import of 19 meshes) | ~1.0-1.5 GB |
| | `Content/DragonFulo` + `Content/UI` cooked | ~0.15 GB |
| | DDC growth (shaders, Nanite) | ~1-2 GB |
| | **total** | **~3-4 GB** of 49 GB |
| Tier 2 extra | the map package rewritten in place (same size, ~0.42 GB transient during save) | ~0.4 GB transient |

Scratch: packages write test copies under their scratchpad and delete them; no package writes a second heightmap.

### 9.4 Time on the mini

build ~6-10 min; builder village ~10 min, fulo ~5, ui ~2; shots: world ~8 min, chart ~6 min, `ui_` names ~3 min; automation ~6 min; `-HuntSelfTest` ~2, `-HuntAutoplay` ~6, `-Bench` ~10. About 1 h 15 min of machine time (the roadmap's "about 1 h").

### 9.5 What can be skipped (and the cost of skipping)

| Skip | When | Cost |
|---|---|---|
| **Tier 2 terrain** (`--tier2`, edits A6 + N3, a full `-NoModels -NoTextures` level rebuild ≈ 30-45 min at 8129) | Default: **skip in M3.** Do it only if Tier 1's `vardvik_*` shots pass and there is ≥ 1 h of mini time and ≥ 5 GB free | The west plinth stays an 18 m rock (turf-capped, Vestrnaust on it); Klakkr's saddle keeps its height; Fjallskáli sits on its natural slope with sinks; Skálastigr is the old straight carved stair with gates (STORY_BIBLE §4.2's switchback deferred, listed in §12) |
| A full builder re-run | always skipped | none (runtime placement) |
| Re-importing the 16 existing village meshes | always (`-VillageMissingOnly`) | none |
| `--labels both` Latin bake | always | none (live labels) |
| The 16321 landscape / heightmaps | never touched | — |
| `kit_norse` Cycles previews at 96 samples | use 64 (`--samples 64`) when time is short | noisier previews |

---

## 10. Work packages (new files only; no two touch the same file)

All parallel. No package edits an existing file or runs `mini.sh build|game|shot|test|builder` (the integrator does). Python packages test against a **copy** of World.json in their scratchpad. Each runs `python3 Tools/check_includes.py <its files>`; Core packages run `make -C Tests/Core`. Reports list files, any public signature change, what was tested, what could not be, and the Places.csv rows / string keys the integrator must add.

| Pkg | Creates | Notes |
|---|---|---|
| **P1 names + IP** | `Tools/ip_grep.py`, `Tools/ip_allow.json`, `Tools/WorldBake/rename.json`, `Tools/WorldBake/rename_stage.py` | §6.1. Report the full ip_grep hit list on the current tree (the integrator's to-do for §8 L3/U). |
| **P2 settlements + places** | `Tools/WorldBake/settlements.py`, `Tools/WorldBake/places.py`, `Tools/WorldBake/validate_places.py`, `Tools/WorldBake/places_lib.py` (shared heightmap/mask helpers, optional), `Private/Core/DragonPlacesCore.cpp`, `Tests/Core/test_places.cpp` (+ `Tests/Core/fixtures/places_*.json`), `Private/DragonPlacesSubsystem.cpp`, `Private/Tests/DragonPlacesTest.cpp` | §6.2-6.3; reads `kit_norse_stats.json` / sockets when present (else built-in footprints matching §6.5); the generated JSON is produced by the integrator's run (§9.1) |
| **P3 Norse kit** | `Tools/VillageKit/kit_norse.py` (+ `Tools/VillageKit/norse_parts.py`), `Data/Village/kit_norse_stats.json`, `Data/Village/kit_norse_sockets.json`, previews + glbs (ignored) | §6.5; Blender 4.5 here; look at every preview |
| **P4 Varðvík alive** | `Tools/WorldBake/vardvik_layout.py`, `Tools/WorldBake/terrain_patch.py`, `Private/Core/DragonTerrainPatch.cpp`, `Tests/Core/test_terrain_patch.cpp`, `Data/World/terrain_patch_cases.json`, `Private/DragonHearths.cpp`, `Private/DragonWorldShots.cpp` | §6.4, §6.8, §7.1 |
| **P5 Mór's hand** | `Tools/WorldBake/map_ink.py`, `Content/UI/Map_Ink_4096.jpg`, `Content/UI/Map_Charcoal_2048.jpg`, `Content/UI/Map_Blank_1024.png`, `Content/UI/Hatch.png`, `Content/UI/ChartIcons.png`, `Content/UI/ChartIcons.json` | §4.1, §6.6; run it here on the current (un-renamed is fine: it reads Places.csv for names) World.json; look at the sheet |
| **P6 atlas** | `Private/Core/DragonAtlasCore.cpp`, `Tests/Core/test_atlas.cpp`, `Private/DragonAtlasSubsystem.cpp`, `Private/DragonAtlasConsole.cpp`, `Private/Tests/DragonAtlasTest.cpp` | §3, §7.4-7.5 |
| **P7 chart + minimap** | `Private/UI/Chart/ChartView.cpp`, `Private/UI/Chart/ChartPanel.cpp`, `Private/UI/Chart/DragonChartPainter.cpp`, `Private/UI/Chart/DragonPainterMesh.cpp`, `Private/UI/Chart/DragonAtlasFake.cpp`, `Private/UI/Hud/HudMinimap.cpp`, `Content/UI/Strings/UI/chart.csv` | §4, §7.2; the old `SDragonChart.cpp` is the integrator's to delete (read it for the M1C behaviours worth keeping: Retina-safe hit tests, pad cursor feel) |
| **P8 the look** | `Data/Dragon/look.json`, `Tools/DragonModel/gestr_look.py`, `Private/DragonLook.cpp`, `Private/DragonSparkSfx.cpp`, `Content/UI/Strings/UI/look.csv`, textures + previews (ignored) | §5; Blender 4.5 + PIL here; look at the previews |
| **P9 M7 editor guide** | `Docs/Guides/M7_PEOPLE_EDITOR_STEPS.md` | the user's click-by-click MetaHuman/GASP session on the mini (brief in the package list) |

Link-time dependencies cross packages (the chart calls the atlas; the hearths and shots call the places subsystem); compile-time dependencies are the headers only.

---

## 11. Order of integration

1. P6 core + P2 core + P4 core → `make -C Tests/Core` green (atlas, places with fixtures, terrain patch).
2. Tools run (§9.1) → `rename_stage.py --check`, `validate_places.py`, `ip_grep.py` (with the README/World.md/fin-string hits left for step 3) → look at every preview.
3. All packages + edits A-X → `check_includes.py` → `ip_grep.py` clean → `Tools/mini.sh build` → fix.
4. Mini assets and builders (§9.2).
5. `Tools/mini.sh game m3golden -HuntSelfTest -AllowStdOutLogVerbosity` → **golden PASS fnv=5b00a2d3104d0978**; `Tools/mini.sh test DragonFlight m3tests` (all, including Atlas/Places); `Tools/mini.sh game m3auto -HuntAutoplay -SkipTitle -AllowStdOutLogVerbosity` → `[HuntAuto] PASS`.
6. Shots: `shot vardvik+world_+ketill+dragon_ m3world`; `shot ui_chart+ui_minimap m3ui -UiFake`; `shot ui_hud_arrival m3names -UiFake` and `… -AsciiNames`; `shot 60_spot m3region -AutoShotSpots=0:-5850:300:0:14` (± `-AsciiNames`); AutoShot `40+41+42+43+44` vs the pre-M3 frames with `imgdiff.py` (in band). Look at every frame.
7. `-Bench` vs the last run, and `-Bench -NoHearths`.
8. Save round trip by hand: `DF.SaveDump` after flying a while, `DF.LoadDump` → the chart's fog identical (also covered by the automation test).
9. Docs (§8 U), STATUS.md, commit by explicit paths (the user's `Docs/FlightModel_FromWeb.md` stays out).

---

## 12. Risks and open points

| Risk | Mitigation |
|---|---|
| The rename breaks a World.json consumer that compared names | ids are the names now and `WorldKeys.csv` is the identity map; every comparison already goes through `FDragonIds::ToWorldIsland` (checked: DragonPhotoDirector, DragonSceneDirector, DragonStoryConds, DragonUIFlow, DragonGameMode, DragonHUD debug); `rename_stage.py --check`; the region line shot |
| A stale `Content/WorldData/World.json` on the mini (the game prefers it) | `-UiOnly` runs `CopyRuntimeData` (§8 A4); the integrator runs it in the same step as the sync |
| Village plots on the unpatched terrain look perched (Tier 1) | per-plot `sink`, footprints chosen on slope < 0.25, garth walls hide plinths; Tier 2 exists if needed |
| ǫ in Marcellus/Barlow | the composite font already falls back to EB Garamond (DragonUIStyle.cpp); `-AsciiNames` as the last resort |
| Fog texture memory/upload | 4 MB BGRA, dirty-rect uploads ≤ 96² texels; one texture for the chart and the minimap |
| Cooked map import settings (UI group has no mips by default) | `MipGenSettings = TMGS_SimpleAverage` explicitly (§8 A3); loose fallback stays |
| The fan mesh's UVs make stroke-bars land in the wrong place | masks come from the mesh's own skinning and geometry, baked through its UVs; the previews are checked; the tint alone still reads if the bars disappoint (`look.json` can drop the texture) |
| Hiding the prosthetic leaves a gap at the tail | the fin cloth stays (as natural hide); `gestr_tail.png` preview checks the silhouette; if a strap root shows, hide by section index instead (P8 reports the section map) |
| Hearths cost on the Bench | ≤ 48 chimneys, 6 real lights, 4 Hz; `-NoHearths` A/B |
| The kit glbs exceed the disk estimate | ≤ 25 MB each (shared 2K textures); P3 reports sizes; delete Previews first if space runs short |
| The ordinary gallery's island shots are named from World.json (`30_fly_home_Hearthholm` → `30_fly_home_isle_vardey`) | compare 30-35 by position in the list, not by name; 40-44's names are fixed. If the home island's chosen coast frames Varðvík, 40-44 change with the re-theme: judge those against a `-NoHearths` run and by eye, and note it in the report |
| Austrvarða reads as a tower or a statue | one squat cone, base 24 m, batter 12°, no figure; P3's sheet and `vardvik_harbour_dusk` judged by eye (user approval in §Human) |

Open (user): approve Varðvík's look (ROADMAP M3 Human); Q13 is implemented as the default (Ink, Eagle toggle); Tier 2 terrain (default: deferred). Deferred items: Skálastigr's west-bending switchback (needs Tier 2 terrain), barred doors and villagers (M5), roof perch-and-listen verbs (M4), the replacement mesh (M11, Q1).

---

## 13. Integration notes (2026-12-01)

What the integration changed from the text above, and why:
- **Klakkr:** `vardvik_layout.py --clear-ledges` is used (the ledges' 17 houses go too), so no house stands on the rock.
- **Lakes:** `places_lib.Terrain.lake_at` also reads World.json `lakes2` (the lakes the game fills); Masks A missed Ketill's 86 m pit lake, so `works_ketill` had been baked under water (the pit floor is now found at (13061, 17046), h 98). `vardvik_layout.py` drops new kit plots in a `lakes2` lake (23: the deep basin east of Klakkr; some pre-M3 web-layout houses stand in it too, untouched).
- **B2:** `col = lerp(col, col*0.7 + 0.14*SheenCol, f)` with `SheenCol` default (0.4286, 0.5, 1) = the pre-M3 look exactly (P8's correction of §8 B2).
- **look.json:** the wet end toned down (`sheenWet` 0.24, `roughMinWet` 0.38, `sheenColour` [0.36, 0.44, 0.30]); the §5.1 values read light khaki in sun on the stand-in mesh.
- **Clearings:** the 14 non-Varðvík settlements and Fjallskáli's yard are scatter clearings (`ADragonGameMode::StartPlay`); Varðvík keeps its forest.
- **Hearths:** the far beacon light is off while the sun is above `LampSunDeg`.
- **Shots:** `vardvik_hall` from +130 m; `dragon_close_eyes` uses the gallery's 51g face framing; `dragon_spark` is a chase view (the side camera never caught the 600 m/s bolt; `52_fire_mouth_*` shows it leaving); `ui_minimap` uses the Objective fake scene (Calm fades the compass, which the minimap follows).
- **Extra edits:** `SDragonChartPage::HandleBack`, `SDragonUIRoot` IsTextEditing for pin labels, `check_ui_strings.py` OWNERS for chart.csv/look.csv, `map_ink.py` thins minor runic captions (one per 1.5 km), `DF.Atlas.Dump` resolves relative paths against the project, the legacy Canvas HUD's fin row and "Spark" label.

## 14. Critique round 1 (art director and UX lead, 2026-12-01)

What changed after the first art/UX critique, and why (the critique's numbering):
1. **Tail fins.** `Tools/DragonModel/gestr_fin.py` (new; python3 + numpy, no Blender) rebuilds `SK_DragonFulo.glb` from the fan export it keeps as `SK_DragonFulo_fan.glb`: the prosthetic's cloth and hardware sections are deleted, the natural right fin (the Body triangles whose corners all carry fin-bone weight) is mirrored across the tail's mid-plane (x = 0.011 m) and both fins become the `Fin` section on Body's UVs. The mirror is skinned to the rig's left rib bones `F3.R.001..009` (folded by the same AutoFolding action) by nearest prosthetic vertex. Skeleton, joint order and inverse binds are copied byte for byte. The builder's `Fin` slot now uses Body's maps; the three fin hides (`T_Gestr_Fin_*`) are Body-UV re-grades. Re-import: `builder -DragonFulo -ReimportFulo`.
2. **Hide.** The stand-in's paint is near-black (~0.005 linear), so the "olive-khaki" was its specular under a warm sun, not its colour: Body/Fin `specular` 0.10 (new look.json key), a cool tint [0.19, 0.28, 0.48], sheen [0.20, 0.26, 0.22] at 0.02 dry, slate `subsurfaceColour` (new key; the builder's red SubsurfaceTint made the throat a wound and the backlit wing tan).
3. **Stroke-bars** are set as an albedo (texture x Body tint = 0.028), 12 notches 2.4 cm wide in a 9 cm band, uneven depth, soft edges, the scales' grain through them.
4. **Eyes**: #B07A2A -> #5A3510, a 14 % limbal ring, the pupil 40 % of the iris (the iris 0.82 of the stand-in's), Eyes tint 0.32 and saturation 1.0 (it glowed under auto-exposure); a darker brow band over each eye; `Mouth` and `Tongue` slots dark slate-mauve (and the gums' pink in the body map). The ear-fin chains are drawn at 0.6 (DragonWebRigFulo.cpp, visual; `-OldLook` keeps them).
5. **Tide-mark**: grey-green mottle with a crisp salt "high-water" line; slate subsurface.
6. **Spark**: `ADragonFX::PlasmaStreak` draws a velocity-aligned white-hot core and copper fringe speed x 0.05 s long every tick; the muzzle is a 0.08 s flash, an air-shock ring and thin copper haze (no beige cloud); `dragon_spark` is a side camera ~0.08 s after the press. Flight untouched.
7. **Varðvík** (`vardvik_layout.py`): no building on a summit (ground lower all round 22 m out by > 2.5 m) or with > 15 m of drop within 10 m of its footprint (145 plots); stilts only as shore stages <= 6 m above the sea (none qualify); the old kit's log cabins, shingled halls and open sheds swapped for the Norse kit where they fit (`norse_kit_swap`); the new turf houses are `turfhouse_a/b` and blackhouses; the plots validate_places.py would fail are dropped. Fjallskáli's hall is `turfhouse_b` x1.3.
8. **Austrvarða** (`kit_norse.py`): 30 m base for 40 m, concave batter, irregular 0.18-0.55 m courses with wide joints, moss at the foot, a 1.5-turn 1.8 m walkway, a 2.5 m basket, a rubble skirt; DragonHearths gives its fire 1.9x flames and embers and its far light sits at the basket with a 32 m reach and shadows.
9. **Kit materials**: one pass in `norse_textures()`: dark stone (linear ~0.14) with orange and pale lichen, mottled green-brown turf, grey-brown thatch, silvered oak; new `turfhouse_a/b` (bow-sided turf longhouse with a kailyard and midden); Skarfasker gets nine cleits (bothy_a); settlements use the Norse houses.
10. **Ground**: rocks darkened at runtime (Tint 0.55 on the scan materials) and none on slopes over ~50 degrees. The landscape layers' hard green ribbons and tiling, the harbour's water seam and the soft white orbs are **not** addressed in this round (landscape material rebuild).
11-14. **Chart**: unknown isles are a faded "?" below zoom 2 and only the six nearest are named from zoom 2; the veil's edge gets a fixed ink-bleed noise (display only; VeilAlpha unchanged); Eagle's veil is dark cloud and its labels Frost with a 1 px Night outline; glyphs fold into the more important one nearby (with a "+n") below zoom 2 and minor landmarks wait for zoom 2; labels avoid glyphs and the rose; **no runes** (SYS_UI §8.1 settles the conflict); the sheet takes the page's height (title, readout and scale bar moved into the panel); the panel's inspector shows the isle he is over or the nearest; the live rose sits over the baked one; charcoal: heavier strokes, a smeared trail, the title with an "Unfinished" subtitle, the notice once.
15. **HUD**: minimap vellum x0.8 at 85 % with a bronze bezel; the region sub-line is the island's epithet and the tell reads "they call him ..."; under -UiFake the minimap's rim and the chart readout use the faked objective (`FDragonUIFake::ObjectiveDistanceM`).
Builder fixes found on the way: `-ReimportGestr` and the UI sheets now delete the stale `.uasset` from disk first (DeleteAsset loaded the old texture and ImportTexture re-saved it); `-VillageMeshes=a,b` re-imports just those kit meshes.


## 15. Critique round 2 (art director and UX lead, 2026-12-01)

What changed after the second critique, and why (the critique's numbering):
1. **Tail.** The mirrored pair of scalloped fins was the film species' healthy tail. `gestr_fin.py` now writes ONE crescent fluke (`crescent_fluke`, `FLUKE`): 1.2 m span (60 %), a convex leading edge swept back to two pointed tips, a smooth concave trailing edge with a shallow medial notch, no scallops. It is a new grid whose skin weights, UVs and colours are sampled from the pair at the matching chord position, so it folds and steers with the same rib bones; skeleton and binds untouched (golden unaffected). `--scalloped` writes the round-1 pair. The hip fins (the chains under `Bone.007`: m1-m3, mFin1*) are drawn at 0.3 and the ear-fins at 0.35, bone-space scale, visual only, full size under `-OldLook`.
2. **Charge cue.** No spine ever glows: look.json's glow texture is `T_Gestr_Throat_Glow` (the tide-mark mask as an ember, `bake_throat_glow`), and `FDragonLook::SetHeat` pulses it (`glow.heatPeak` 0.3 x an 11 Hz gular flutter) from 50 ms before the bolt leaves to 0.6 s after; `ThroatFull.1` flutters with it. (The fan's spine glow had in fact never been driven: `GlowAmount` was only ever 0.) The muzzle keeps its copper haze; a refraction heat-haze needs a distortion material (not done).
3. **Eyes.** Pupil 0.28 of the iris, iris #7A4E1C -> #3A2208, a hooded-lid shadow over the iris's top quarter (the texture's "up" fitted from the eyeballs' own UVs), Eyes slot specular 0.15 and RoughMin 0.45, tint 0.22 at saturation 0.8, eyeballs at 0.85 by default (`-FuloEyeScale=`; `-OldLook` 1.0). The nictitating blink is not done (the stand-in has no third-lid geometry).
4. **Stroke-bars.** 10 notches 4.5 cm wide, 15-19 cm deep, on the top of the leading edge only (fading out on the underside). Albedo **0.085**, not the 0.10-0.14 asked for: at 0.12 they read white on the folded wing in shade (`51g_face_front`, `52_fire_mouth_0`).
5. **Varðvík.** `vardvik_layout.py` round-2 pass: a shore band at Naust-torg (6 nausts open to the water, 10 beached færings `faering_a`, a 24 m stone jetty `jetty_a`, 5 hjallur racks); houses above 110 m, on slopes over 0.40 or perched go (57), the rest turn to lie along the contour, door downhill (60); the round-1 terraces are replaced by farmsteads (a turf longhouse on the contour inside a closed garth ring, 7 + 1 ringed existing house; the terrain is too rough for more without Tier 2); wall runs of fewer than 3 joined segments go. Every house in range smokes (`MaxChimneys` 96). The region line counts an isle's bays as the isle (`Region.BayM` 600 m; arrival and discovery keep the strict test). New world shot `vardvik_approach` (60, -950, 70 m, bearing 0, 11:00). Skálastigr's switchback still needs Tier 2 terrain. Varðvík has ~230 plots now (tests: >= 200).
6. **Austrvarða.** 48 m base for 37 m, a corbelled ledge every 6.2 m and alternate courses 10 cm proud, dark basalt (`M_Norse_Basalt`, linear ~0.07, grey-green lichen), fire at 38.5 m. Its beacon throws 8 tall flame tongues (stretched sprites along the wind) and a thicker, more frequent plume. glb 27.7 MB (over the 25 MB guide; 436k tris).
7. **Kit shading.** Every village slot now hangs off `M_VillageSurface` / `M_VillageSurface2S` (BaseColorTex x Tint, Specular 0.2, roughness = ARM.G clamped >= 0.75, AO from ARM.R; the colour map forced sRGB): `ImportVillage` re-parents the whole kit each run (idempotent, no re-import needed). Thatch slots are tinted 0.6. `-VillageSlotColours` paints each slot a flat colour by index and logs the slot names. Turf houses: herringbone turf courses between stone courses (`drystone_wall(course_fn=)`), grass over the turf roof and a fringe at the eaves.
8. **Layouts.** Closed rings (segments overlap a hand's breadth; validate_places already lets walls touch); Fjallskáli's whole steading ringed at 42 m (25 of 33 segments fit the slope) with 120 m of forest cleared; no boulder within 25 m of any plot (`ADragonScatter::AddRockClear`). The tún grass mask is not done (it needs the masks re-baked).
9. **Terrain** (`LandscapeShader.inl`, material only): rock from ~35 degrees; every top-projected layer sampled twice near the camera (the second copy turned by a per-layer non-45-degree angle) and blended by a world noise, the far copy turned again; macro octaves at ~37 m and ~211 m; a noise-perturbed layer threshold; the turf 25 % toward olive; brown-purple heath above ~120 m; the cliff streaks shortened (h/160, not h/900) and the crag scan turned off the vertical.
10. **Water and FX.** Lake planes 0.3 m below the level (gameplay level unchanged). Salt mist and the hover downwash mist are flat horizontal strips at <= 0.16-0.35 intensity; surf sheets narrower and fainter. Not done: SSR distance fade / Lumen water reflections (the dusk harbour's rim), a depth-fade lake (Single Layer Water has no opacity).
11. **Ink z1.** `map_ink.py`: ochre bands 0.30-0.70 from the shore up, hillshade at ~0.35 of its weight (no lift toward white), sepia (#3B2A1A) contours 2.6-3 px at 4096, a 3-stroke coast; `--labels none` is now the default. The fake chart sights an isle only where the fake flight's Sighted grid reaches it (as in the game), so the ghost coasts and the counts agree; no "?" marks; "Unknown isle" from zoom 2, 12-17 px by radius, every label clamped inside the visible sheet.
12. **Glyphs.** Places' glyphs only once found (Austrvarða's cairn once seen); minor landmarks from zoom 4; minor glyphs under the rose or on a pin (or its words) fold away; labels get a 2 px, 12-way vellum halo over the hatch; pin words move left of a pin when the rose is in the way. Camps keep their "?" when sighted (SYS_UI §8.3's sighted-camp mark).
13. **Charcoal / Eagle.** The charcoal trail is a grained, jittered 2.6 px line with a lighter second pass; the charcoal sheet is coast strokes plus light diagonal hatching (no rubbed grey blotches); the cloud whorls vary in size, turns, squash, tilt and weight; Mór's note card fills the empty panel (`ui.chart.mor_note.*`). Eagle's veil is cloud-white with a soft edge (8 x 2 faint offset copies); the relief sheet (`map.py`) no longer bakes its 2 km graticule (`--graticule` keeps it).
14. **Minimap.** An off-disc objective is an Ember chevron on the rim with its distance outside the bezel; the disc shows only settlements, camps, the objective and what he tracks; under -UiFake the rim pin is laid off the disc's own heading (`-UiMinimapHeading=` turns the disc for a heading-up check: `ui_minimap_*_r2h090b`).
15. **HUD.** Metric (km/h) is the default, and a settings file written with the old default moves once (`UnitsDefaultMetric`); soft 35 % radial scrims behind the objective, the arrival banner and the region block; the region sub-line is the book face's italic with a soft shadow.
Lower priority: the spark is a 12-15 m dart without the round head; the mouth tint 0.035. Not done: the head seam, the floating sticks, the portrait framing, Hagey's sapling spread.

## 16. Review fixes (code review round 2, 2026-12-02)

1. **Regard tell.** The model formats the sentence (`ui.hud.tell.format`); HudRegion shows it as given (`ui.hud.region.tell` removed: it read "they call him they call him the Stranger"). The -UiFake tell goes through the same format.
2. **Track labels.** `UDragonAtlasSubsystem::GetTrackLabel()` names a tracked place as the chart's card does (NameId, a known id, else the kind: "Viewpoint", "Picture stone", "Lair"; an unscouted camp is "A camp?"); the HUD's "Tracking:" line and the world marker use it. An unscouted camp's chart mark carries no name.
3. **Story track.** `OnStoryObjectiveLost` (the director, on a beat with no target or the chapter's end) and a 1 Hz `SyncStoryTrack` let a story-set track go, follow the objective after a load, and take the story marker's own id (the chart's tracked ring and untrack key match it). A player-chosen story marker that is gone lets go too.
4. **Discoveries.** `FlushPendingMirror` before every save; `RestoreData` mirrors the atlas's discovered ids back into the world state (saga).
5. **Chart.** Trail ages on the clock that laid it (`GetClockS`); the ink reveal is consumed only on the Ink sheet (Eagle keeps it for the first Ink view); sheet labels follow the Text scale; the minimap disc is clipped to the world square instead of clamping rim UVs; the ink bleed follows the veil's local alpha range (a 4-texel cross), so flat Sighted and viewpoint plateaus are clean.
6. **Legacy paths.** `-LegacyHud` chart, the report's "near …", `GoTo` (id, name or ASCII) and the Bench legs (`isle_vardey`, was `isle_isle_vardey`; M2 legs were bake names, `FDragonIds::ToWorldIsland` maps them) use ids and display names.
7. **ip_grep.** Proper nouns also match ALL CAPS, plurals, joined / `_` / `-` forms and CamelCase or `_` identifier edges; the DISTINCT set matches in any case; prose Source literals get the player terms. Allowlisted: README's prototype URL, `Data/Dragon/Fulo/**` attribution.
8. **Village iron.** The re-parent reads the glTF factors (BaseColorFactor, MetallicFactor, RoughnessFactor) for slots without textures (Tint, Metallic, RoughScale 0 + RoughMin, AOStrength 0), and fixes slots an earlier run moved (`builder -VillageOnly -VillageMissingOnly`: M_Norse_Iron now 0.045/0.040/0.036, metal 0.85, rough 0.62).
9. **Heat glow.** No throat-glow texture: GlowTex goes black and SetHeat drives nothing (never the stand-in's spine glow).
10. **Hearths.** Chimneys within a live hunt-channel budget: by day the M2 Bench's 165 puffs (48 chimneys), at dusk 300 − 60 reserve − 2 × lamps; past 600 m every second roof. Bench (home legs, isle_vardey) within noise of the pre-round-2 run.
11. **Terrain.** Each layer's near pair is fetched only inside 220 m, each of the two only where mixN weights it, the far copy only beyond 25 m (same result; `builder -MaterialsOnly`).
