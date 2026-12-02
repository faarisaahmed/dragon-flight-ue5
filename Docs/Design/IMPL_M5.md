# IMPL_M5: Prologue and Act I, part 1 ("The Coffer", "Herring Year", "The Lit Cairn")

Status: **implemented** (story content, runtime vocabulary, autoplay; the village, Regard reactions, music, codex
pages, sketches, story shots); §9 lists what is left.
Inputs: `ROADMAP.md` M5 and Part A (C15 Regard, C18 the chapter calendar, C19 lairs, C29 pacing, C30 the chart, C31 the
Hub tabs, C32 verbs); `STORY_BIBLE.md` §2 (tone: nobody dies), §3.6, §4.2-4.3, §5.3-5.4, §7.1-7.2, §7.6, §8 Prologue,
I and II; `SYS_OpenWorld.md` §10 (settlements), §12; `SYS_UI.md` §5.4, §5.10, the codex; `MUSIC.md` §4.2-4.3, §5;
`IMPL_M1AB.md` (the runner this extends), `IMPL_M4.md` §10-§11 (flocks, lairs, perch-and-listen, approach gently,
the ground verbs), `IMPL_People2.md` (the skeletal people), `IMPL_M2.md` / `SYS_Hunters.md`.
Paths are relative to the repo root; `Public/` and `Private/` mean `Source/DragonFlight/Public|Private/`.

**The hard rules, as before.**
1. **Parity.** No flight-model code changed. `-HuntSelfTest` prints `golden PASS fnv=5b00a2d3104d0978` with and without
   `-NoNeeds`; New Saga's story never runs in the golden, the hunt autoplay or the bench (they are unattended runs).
2. **The dragon's look is not touched.** No `DragonLook`, fin, colour or mesh change. The story only poses him
   (scenes, autoplay) and the HUD hides for the Prologue's first minutes.
3. **Nobody dies.** People bolt, bar doors and ring a bell; nobody is hurt. Original story only (`ip_grep` clean).

---

## 1. What M5 delivers

| Scope (ROADMAP M5) | Where | Evidence |
|---|---|---|
| New Saga starts the Prologue; the saga runs Prologue -> I -> II | `Data/Story/story.json` (`start` = `ch00_prologue`, `next` links), `FDragonUIFlow::NewSaga` (unchanged: it starts `start`) | `DragonFlight.Story.Saga`; `[Story] AUTOPLAY PASS chapter=ch02 ...` |
| Prologue (Kistan: wake, the picture stone, two horns, the drop, the charcoal chart) | `Data/Story/chapters/ch00_prologue.json`, scenes `prologue_*` | §4.1, shots `story_prologue_*` |
| Ch I (ice slot, follow the birds, the boil, Tóki, drying at Kerlingin's foot, the wing-drag marks, the lair choice, first sleep, Austrvarða lit, the ink hand-over) | `chapters/ch01.json`, scenes `ch01_*` | §4.2, shots `story_ch01_*` |
| Ch II (harbour run, three ways to eat with the herring drive, perch-and-listen on three roofs, Mór by approaching gently, the naming verse, the tar-pot lid, the hall, the hood-man's casts, the night boat, the first deed-post carving) | `chapters/ch02.json`, scenes `ch02_*` | §4.3, shots `story_ch02_*` |
| Scene/beat runtime additions | the M5 conditions and actions (§3) in `DragonCondEval`, `DragonStoryModel`, `DragonStoryRunner`; `DragonStoryRefs` | `Tests/Core/test_story_saga.cpp` (the real saga autoplayed on the dev Mac) |
| Chapter card, subtitles | the existing HUD (`FHudBanners` plays the card when the objective's chapter changes; `HudSubtitles`) | `ui_chapter_card`, `ui_hud_subs` |
| `DragonSettlementDirector` + villager pool (schedules, doors barring, alarm bell, dog barking; Varðvík at full density with skeletal bodies; smoke and lamps elsewhere) | `Public/DragonSettlementDirector.h`, `ADragonHearths::SetBarred` | `[Village] ...`, `story_ch02_village`, bench `vardvik_village` |
| Regard reactions + the deed-post | the director's `ReactToHim`; story `regard` / `deed` actions; the name banner (`DragonHudModel` tell) | `[Regard] place_vardvik ...` |
| Music director, Explore and Wonder | `Public/DragonMusicDirector.h` playing the composed `mus_x_sea_day` and `mus_title` | `[Music] ...` |
| Saga and Lore codex tabs; `DragonSketch` ink captures | `SDragonCodexPage` (Saga, Lore, Hoard leaves), `Public/DragonSketch.h` | `ui_saga`, `ui_lore`, `ui_hoard` |
| Herring drive into the cove | `Public/Core/DragonDriveCore.h` (+ `test_drive`), the director's `TickDrive` | `[Drive] ...` |
| Chapter calendar and story-locked weather | `story.json` calendars (-2° Prologue, +20° Act I), beats' `sky` with `lockWeather` (fog at Hvítserkr, drizzle over Varðvík) | `[Story] enter ...` with the sky's hour |
| `story_*` PhotoDirector shots | `DragonPhotoDirector::PlanShots` (scenes held, the hall roof live, the village staged) | §8 |
| `DF.StoryAutoplay ch00..ch02` and `-StoryTrace` timing | `UDragonStoryDirector` autoplay (per-chapter limit, the beats' `autoplay` assists), `DragonFlight.Story.Saga` | §6 |

---

## 2. Architecture in one picture

```
 Data/Story ──► DragonCore::StoryRunner (UE-free) ──► FDragonStoryActionSink::Perform (M5 actions)
                  │  conditions: perched, sprawled, need                ├─ ADragonHearths (beacons, barred doors)
                  │  refs: lair:<id>[.part], place:<id>  (DragonStoryRefs)├─ UDragonSettlementDirector (cast, villagers, drive)
                  │  beat "autoplay" actions, "par"                       ├─ UDragonMusicDirector (explore / wonder / silence)
                  ▼                                                       ├─ ADragonLair::Rest, ADragonPawn::BeginPerch
 ADragonSceneDirector: lair/place anchors; sfx, cast, uncast, beacon,     ├─ UDragonNeedsComponent::DebugSet (autoplay only)
                       music and dragon events                            └─ DragonSketch (ink captures), deed-post flags
 Game events -> world flags the story reads: fish.caught / fish.recent (a catch), evidence.dragmarks (wing-drag marks),
 lair.slept (a rest), lair.home (a claimed lair), herring.driven (the drive), chart_inked, austrvarda_lit, deed.*, sketch.*
```

---

## 3. The runtime vocabulary M5 adds

### 3.1 Conditions (`DragonCondEval.h`)
| JSON | True when |
|---|---|
| `{"perched":true}` | he is on a perch top (the perch assist or a hand landing; `ADragonPawn::IsPerched`) |
| `{"sprawled":true}` | wings out to dry on his feet (`ADragonPawn::IsSprawled`) |
| `{"need":{"name":"wet","le":0.3}}` | a needs meter compares: `fed`, `wind`, `wear` (0..100), `wet` (0..1) |

`StoryContext` gains `IsPerched`, `IsSprawled`, `GetNeed` with defaults (old fakes still link). Autoplay treats
`perched`/`sprawled` as "on his feet, still".

### 3.2 Actions (`DragonStoryModel.h`; carried out by `StoryActions::Perform`)
| JSON | The game does | Replayed on resume |
|---|---|---|
| `{"beacon":{"id":"place_austrvarda","lit":true}}` | `ADragonHearths::SetBeaconLit` (+ the flag `austrvarda_lit`) | yes |
| `{"chartInk":true}` | the flag `chart_inked`: `UDragonAtlasSubsystem` inks the chart (its reveal plays at the next open) | no |
| `{"rest":"home"\|"near"\|<lair id>}` | onto that lair's bed, `ADragonLair::Rest(true)` (sleep to dawn/dusk, the claim, the rest-save) | no |
| `{"music":"explore"\|"wonder"\|"silence"}` | `UDragonMusicDirector::StoryCue` | yes |
| `{"cast":{"id","at","yaw","act","body"}}` | `UDragonSettlementDirector::Cast` (a skeletal person; in a færing over water) | yes |
| `{"uncast":"npc_mor"\|"*"}` | removes story people | yes |
| `{"deed":"deed_herring"}` | a carving on Mór's deed-post: flags `deed.<id>` (its number) and `deed.count`, a toast | no |
| `{"sketch":"sk_kistan_stone"}` | `DragonSketch::Capture` (no HUD) + flag `sketch.<id>` | no |
| `{"needs":{"fed":40,"wet":1}}` | `UDragonNeedsComponent::DebugSet` (autoplay and shots only) | no |
| `{"perch":"perch_0601"\|""}` | `ADragonPawn::BeginPerch` onto that perch (or the nearest within 120 m) | no |

Beat fields: `"autoplay"` (an action list autoplay runs once, 0.3 s into the beat: a rest, a perch, the catch a
player would make: `StoryRunner::AutoplayAssist`) and `"par"` (seconds of player activity the validator adds to the
minimum-path estimate: fishing passes, drying, the slow approach; never read by the game).

### 3.3 World references (`Public/DragonStoryRefs.h`)
`"lair:<id>[.bed|.mouth|.shelf|.seep]"` (also `lair:home`, `lair:near`) from the built `ADragonLair` (bed, its Hoard
shelf, the lip 6 m out, the seep 3 m out and 5 m aside); `"place:<id>"` from Places.json. Used by conditions, actions
and scene anchors (a lair anchor adds the lair's facing to the scene's yaw; Z = the ground there). The validator
resolves them from Places.json and the lair table for pacing.

### 3.4 Scene events (`DragonSceneCore`)
`{"sfx":"horn_lyngey"}` (`DragonStorySfx`: islanders' herd-horns on D4/A4, the alarm bell, a dog, the ice calving, the
rush of the drop, the wings opening), `{"cast":{..., "to":[...], "speed":1.4}}` (anchor-local; walks or rows),
`{"uncast":...}`, `{"beacon":{...}}`, `{"music":"wonder"}`, and `{"dragon":{"mode":"air","at":[...],"speed":34}}`
(re-poses him mid-scene: the drop). A held scene (`SeekAndHold`, the shots) fires them all up to its moment.

### 3.5 Flags the game sets for the story
`fish.caught` and `fish.recent` (+1 a herring: `ADragonPawn::PlungeCatch`), `evidence.dragmarks` (+1:
`LayDragMarks`), `lair.slept` (+1: `ADragonLair::Rest`), `herring.driven` (the drive), `chart_inked`,
`austrvarda_lit`, `deed.*`, `sketch.*`, `hud.hidden` (the Prologue's opening: the HUD's Off mode while set),
`gestr_named` (the name banner says "Gestr" at Kin only after Mór names him).

---

## 4. The chapters

Pacing (validator, cruise 55 m/s, flat out 335; `par` for the player's own activity):
**saga from New Saga: minimum-path estimate 96.6 min** (Prologue 12.2, Ch I 41.1, Ch II 43.2); no leg over 90 s
without incidents. Every point was checked on `Data/World/Heightmap_8129.r16` (the game's heightmap).

### 4.1 Prologue: The Coffer (`ch00_prologue`, late March, declination -2)
| Beat | Type | What happens |
|---|---|---|
| b01_wake | custom | HUD hidden (`hud.hidden`), silence; scene `prologue_wake` (14 s, anchored on the shelter's bracken bed: frost light, the camera on his head, then out toward the lip) |
| b02_shelter | inspect | the seep and the fallen picture stone on the ledge (`lair:shelter_kistan.seep/.shelf`), then still at the lip; Saga + Lore entries; sketch |
| b03_horns | custom | scene `prologue_horns`: a herd-horn on Lyngey (D4 rising to A4), then one answering from Sætrey; his head comes up |
| b04_drop | custom | off the lip; scene `prologue_drop` (over his shoulder down the face, the cliff rushing past, the wings open ~30 m over the surf); the HUD back |
| b05_glide | deliver | wonder music; the chart toast (bare hide, charcoal); glide 4.8 km out toward the far white ice |
| b06_card | custom | scene `prologue_card` (fade): on to June; Ch I's card follows with its first objective |

On the M3 bake the shelter is 81 m up Kistan's east face (the summit 250 m slopes down to it), so the drop is ~85 m,
not the bible's 260 m.

### 4.2 Chapter I: Herring Year (`ch01`, June, declination +20)
| Beat | Type | What happens |
|---|---|---|
| b01_ice | recon | fog held; scene `ch01_ice` (into the east fjord; the ice front calves); the fjord mouth, middle, head and out past the front |
| b02_birds | search | no waypoint: warmth words ("Far off, birds turning white..."), compass at 45 s, precise at 120 s, fallback 420 s; 16.7 km to off Hagey (incidents: the gannet raft, kittiwake stream) |
| b03_follow | deliver | the birds in to Síldargrunn (10 km) |
| b04_herring | custom | a catch on the boil (`fish.recent` >= 1, the M4 plunge); autoplay sets the catch |
| b05_toki | custom | scene `ch01_toki`: Tóki standing in his færing at the boil's edge, talking to himself (seen, not met) |
| b06_dry | custom | at Kerlingin's foot (the only flat shore near the bake's low skerry), sprawled 6 s |
| b07_lift | custom | lifting off (the wet wing-drag marks are laid by `LayDragMarks` when he goes up wet from the sprawl) |
| b08_lair | choice | Mávastakkr, Snælda or Steðji (markers on all three; standing on a bed chooses; default Mávastakkr) |
| b09_sleep | custom | `lair.slept`: the first rest (claims the lair, rest-save) |
| b10_hook | custom | Austrvarða lit; scene `ch01_austrvarda` (dusk, the cairn burning, Mór rowing back across the harbour) |
| b11_ink | custom | `chartInk`; Lore "Mór's chart"; checkpoint |

### 4.3 Chapter II: The Lit Cairn (`ch02`, June, the short bright night under drizzle)
| Beat | Type | What happens |
|---|---|---|
| b01_harbour | recon | rain held at 23:00; low past Austrvarða, over Vestrnaust, into the cove (the village wakes: §5.1) |
| b02_hungry | custom | scene `ch02_empty_nets`: two boats idling at the harbour mouth, nets empty (the herd clue) |
| b03_eat | choice | **raid** the racks on Klakkr (interact 1.2 s: Regard -8), **fish** the Shoal (two catches), **herd** the herring off Gylta into the cove (`herring.driven`: Regard +12, the deed `deed_herring`, scene `ch02_boats_full`); default fish |
| b05-b07_roof_* | listen | three roofs (house plots 73, 7, 47; the new `roof_<plot>` perches): fishermen on the empty years; a mother and child on the summer-guests (Lore); two boys daring each other round Mjóstakkr |
| b08_firelight | search | wet, a fire on Varðfell; Mór cast at her cairn (the gaelwoman body), tending it |
| b09_mor | approach | land well off and walk in slowly (scare 18 m/s within 110 m: "Easy, now. I'm old and half deaf. I'm not daft.") |
| b10_heat | custom | sprawled at the cairn's heat 4 s |
| b11_verse | custom | scene `ch02_mor_verse` (40 s): Hávamál 2 in Old Norse, a Gaelic line, the English, the naming; the tar-pot lid in the Hoard; `gestr_named`; Regard +4; Saga, Lore (Grið), sketch |
| b12_hall | listen | perched on Fjallskáli's ridge: the hide-tax, two empty years, the stranger in the hood-stamped cloak, "watch", "I haven't said no." |
| b13_prints | custom | scene `ch02_hoodman`: a hood-man (tiund_watch) kneeling on the shingle pressing clay into his prints |
| b14_boat | custom | scene `ch02_night_boat`: Sǫlvi on the shingle, a færing rowing SSE for Lundr with half the tally and the casts |
| b15_deedpost | custom | the deed `deed_guest`; scene `ch02_deedpost` (dawn: Mór kneeling at her post, the first carving beside fifty notches); `ch02_complete` -> `end_to_be_continued` |

`endings.json` gains `end_to_be_continued` (the saga's end until M6 sets ch02's `next` to ch03).

---

## 5. Systems

### 5.1 The village (`UDragonSettlementDirector`)
26 villagers of Varðvík (3 night fishers) on its path graph (993 nodes: 70 doors, 47 work places): out of doors from
05:30-07:30 to 20:30-22:30 by seed, walking door -> racks / boats / squares / byres (breadth-first routes), dwelling
50-170 s at each (Work at racks, Tend or Work at boats, Tend at byres, Sit or Chat at the squares), home at night.
A pool of 16 `ADragonPerson` actors draws the nearest within 300 m with the **real skeletal islander bodies**
(`islander_woman`, `islander_oldman`, `islander_gaelwoman`; tier A within 60 m), at most 2 binds a frame. Reactions
read the M4b watcher (`UDragonPlacesComponent::GetIslanderLevel`): Alert -> those within 160 m stop, face him and some
point; a dog barks from the door nearest him; at night up to 5 come out of their doors to look. Flee -> those within
220 m run home and bar the door (`ADragonHearths::SetBarred`: its lamp goes dark, 120 s). Two bolts in 90 s, or a
flat-out pass under 80 m over the roofs, ring the alarm bell at Fjallskáli (everyone in, doors barred 180 s).
Regard: a bolt -1.5 (once a minute), the bell -3, seen calm on his feet and watched 20 s +1 (once a day).

### 5.2 The herring drive (`DragonCore::Drive`)
A shoal off Gylta (290, -1260) shies from him when he is under 30 m and within 140 m: straight away from him at up to
7 m/s (scaled by closeness and lowness), sliding along the shore (never into water shallower than 3 m), drifting back
home at 0.6 m/s when left alone; driven within 70 m of the cove (0, -2050). Drawn as a 120-herring bait ball (the
flocks' own `herring_body` mesh) with surface spray. So he must come round between it and the open sea. Exact bounded
steps (0.1 s sub-steps, a 2 s cap). `Tests/Core/test_drive.cpp` (channel drive, wrong side, too high, drift home,
never ashore, 3 vs 60 fps).

### 5.3 Music (`UDragonMusicDirector`)
One procedural stereo voice fed by the director (1.2 s ahead, 0.25 s chunks, per-sample gain ramps). Explore plays
`mus_x_sea_day` and Wonder `mus_title` (the composed renders: `Data/Audio/Music` via `Tools/mini.sh music-assets`, or
`Data/Downloads/MusicRenders/<cue>/deliver`), intro then loop, one pass (~166 s) per visit, then 90-300 s of silence.
Reasons for a visit: dawn and dusk, story cues; fog and storm none; ducks 6 dB under dialogue; off in unattended runs
and with `-NoSound`/`-NoMusic`. The music credits are now in `Content/UI/Credits.json` (MUSIC_CREDITS.md's required
lines). **Licence note:** the renders include Sonatina Symphonic Orchestra (CC Sampling Plus 1.0), as the music
pipeline decided (MUSIC_CREDITS.md); it is not CC0/CC-BY.

### 5.4 Story people and sounds
`Cast` puts a skeletal person at a point doing an act (idle, walk, tend, sit, work, kneel, point, chat, row, stand),
walking or rowing to a second point; over open water a færing (`faering_a`) carries them. `DragonStorySfx` synthesises
the islanders' herd-horns (D4/A4, never the Tíund's pitches), the alarm bell, a dog's bark, the calving slump.

### 5.5 Saga and Lore pages, sketches
The Saga leaf lists the journal's `j.*` entries in story order (title + paragraph), the deed-post line and the last
three ink sketches; the Lore leaf the `lore.*` entries; the Hoard leaf is M4b's. `DragonSketch` grabs the view
(no HUD) to `Saved/Sketches/saga<N>/<id>.png` and draws it as ink on vellum (Sobel edges, hatched shadows; 480x270).

### 5.6 Perch-and-listen on roofs
`DragonCore::Places::Index` adds a roof perch (`roof_<plot>`, roof + listen) on every house ridge of a home port
(Varðvík: 64 roofs). The ambient listen pool keeps quiet while a story Listen beat or a scene has the voices
(`UDragonStoryDirector::WantsQuietAmbient`). Perched and idle he now holds the top (a wet sprawl or the roof's pitch
slid him off the hall's ridge mid-listen).

---

## 6. Autoplay and trace

`DF.StoryAutoplay` / `-StoryAutoplay` now: a 600 s limit **per chapter**; each beat's `autoplay` actions run 0.3 s
in; ground teleports under an overhang go back to the floor (a lair's lip, Kistan's roof); a beat that wants him
perched is left to the perch assist (re-run after 3 s off the perch). `DragonFlight.Story.Saga` autoplays New Saga's
start chapter to `end_to_be_continued` in the test saga and checks the world's marks (Austrvarða lit, the chart
inked, a lair claimed, the name, the lid, the first carving). `Tests/Core/test_story_saga.cpp` does the same with the
UE-free runner on the dev Mac (and the M5 conditions and actions themselves).
`-StoryTrace` logs every enter/done/exit with beat time; the timings are in §7.

---

## 7. Results (mini, Dec 2, the final build)

### 7.1 The saga plays itself (New Saga -> the end of Chapter II)
```
[Story] start chapter=ch00_prologue
[Scene] play prologue_wake (14.0 s, anchor lair:shelter_kistan.bed)
[Lair] shelter_kistan (coffer) built at (-17890, 10955, 80.9) opening yaw 0: 10 pieces (0 missing), 2 plinth rocks, ...
[Story] enter chapter=ch01 beat=b01_ice t=0.00
[Cast] npc_toki (islander_oldman) at (9500, 10500, 0.3) stand in a faering
[Lair] slept 14.8 h at lair_mavastakkr: 5.7h -> 20.5h (dusk), weariness 0 -> 0; rest-save requested
[Cast] npc_mor (islander_gaelwoman) at (25, -1630, 0.3) row in a faering, to (-115, -1910) at 1.4 m/s
[Story] beacon place_austrvarda lit / chart inked: Mór's hand takes over the chart
[Village] Varðvík: 26 villagers (3 night fishers), 70 doors, 47 work places, 993 path nodes; skeletal bodies ready
[Village] a dog barks by a door 6 m from him; 4 come out to look
[Village] they bolt: 4 run home and bar the door (1 bolts in 90 s)
[Regard] place_vardvik -1.5 (they fled from him) -> -1.5 (wary)
[Village] the alarm bell rings at Fjallskáli (twice frightened): 24 run for their doors
[Regard] place_vardvik +1.0 (seen landing calmly) -> 1.0 (wary)
[Places] perched on roof_73 at (101, -2397, 44.8)
[Drive] the herring lie off Gylta at (290, -1260); the cove is at (0, -2050)
[Story] deed-post: carving 1, deed_guest
[Story] AUTOPLAY PASS chapter=ch02 beats=15 ending=end_to_be_continued s=165.7      (DragonFlight.Story.Saga)
```
(`-Story=ch02` alone: `AUTOPLAY PASS chapter=ch02 beats=15 ending=end_to_be_continued s=113.1`.)
Autoplay time is not play time: scenes are skipped 1 s in and the beats' `autoplay` actions stand in for the
flying; the validator's minimum path (§4) is the play-time estimate. `-StoryTrace` gives each beat's enter, done and
exit with beat time (e.g. `done beat=b06_dry t=7.91`, `done beat=b05_roof_a t=11.96`, `done beat=b12_hall t=32.91`).

### 7.2 Music
```
[Music] state wonder (story)
[Music] loaded mus_title: intro 165.0 s, loop 160.0 s (49 ms)
[Music] cue mus_title from its intro
[Music] state explore (story)
[Music] loaded mus_x_sea_day: intro 166.7 s, loop 160.0 s (45 ms)
```

### 7.3 Gates
| Gate | Result |
|---|---|
| `-HuntSelfTest -NoSound` | `[HuntTest] golden PASS frames=600 fnv=5b00a2d3104d0978` |
| `-HuntSelfTest -NoSound -NoNeeds` | `[HuntTest] golden PASS frames=600 fnv=5b00a2d3104d0978` |
| `DragonFlight.*` | **25/25** Success (24 + `DragonFlight.Story.Saga`) |
| `-HuntAutoplay -HuntAutoplayLoops=2` | `[HuntAuto] PASS t=490s ensures=0 knocks=4 (52.6-67.5) shoves=36 safe` |
| Bench `hunt_camp` | 28.9 fps (34.6 ms; M4b 34.4), game 4.7 ms; `huntGT avg=0.191 ... PASS`, `peopleGT avg=0.162 budget=1.00 PASS` |
| Bench `vardvik_village` (new) | 35.1 fps (28.5 ms), game 5.0 ms, `villageGT avg=0.320 max=0.833 drawn=16 out=26`; with `-NoVillagers` 36.0 fps (27.8 ms), game 4.5 ms: +0.7 ms |
| `make -C Tests/Core` | ALL PASS (26 binaries: + `test_drive`, `test_story_saga`) |
| `ip_grep`, `check_includes`, `check_ui_strings`, `Story/validate.py` | clean; validate pass, **saga minimum path 96.6 min**, no 90 s gaps |
| Regression 40-44 (`*_m5reg` vs M4b's `*_m4breg`, meanAbs) | 40 10.3, 40b 8.2, 41 9.5, 41b 3.3, 42a 7.6, 42b 7.5, 42c 5.5, 43 4.8, 43b 4.0, 44 9.0 (inside the run-to-run band) |

`DragonFlight.Story.Saga` does not fail on log errors: crossing the archipelago by teleport makes UE 5.8 log a
renderer ensure (`!Geometry->IsEvicted()`, a lake's ray-tracing geometry streamed out) with its callstack line by
line; the test fails on its own checks instead.

---

## 8. AutoShots

`Tools/mini.sh shot story_ TAG -Saga=9` (the story gallery: `DragonPhotoDirector::PlanShots`, only when asked for) and
`Tools/mini.sh shot ui_saga+ui_lore+ui_hoard+ui_chapter_card+ui_hud_subs TAG` (the interface gallery; `ui_saga`,
`ui_lore`, `ui_hoard` fill the saga to the end of Ch II with `UDragonStoryDirector::DebugFillSaga`).

| Shot | How | What it shows (looked at) |
|---|---|---|
| `story_prologue_wake` | chase camera, him on Kistan's lip at 06:24, turned back to the shelter | the original dragon (red tail fin) on the shelter's rocks high on the coffer's face, the sea beyond |
| `story_prologue_horns` | scene `prologue_horns` held at 11 s | the caption "Far off: Another horn answers it. From another island." over the face (weak: the coffer's rocks crowd every scene camera) |
| `story_prologue_drop` | chase camera, posed 30 m over the surf flying out | wings open over the sea, the face behind |
| `story_ch01_ice` | `ch01_ice` at 7.5 s | the fjord in morning fog, him small in it |
| `story_ch01_boil_toki` | `ch01_toki` at 9 s | Tóki standing in his færing at the boil's edge (long lens), his line in the subtitles |
| `story_ch01_austrvarda_hook` | `ch01_austrvarda` at 5.5 s | Austrvarða's cone on the headland at dusk with its fire lit |
| `story_ch02_empty_nets` | `ch02_empty_nets` at 7 s | the two boats idling at the harbour mouth, the fisherman's line (dark: 22:00 in rain) |
| `story_ch02_mor_cairn` | staged: Mór cast tending at her cairn, him at the heat, a fixed camera above her | Mór (the gaelwoman body, crotal brat) kneeling on Varðfell's steep shoulder by the lit cairn's mound |
| `story_ch02_hall_roof` | ch02 b12 with the perch assist onto Fjallskáli's ridge (as M4b's perch_roof_listen) | PERCHED on the hall's ridge in the rain, the chapter eyebrow, "they call him the Stranger", Sǫlvi's line |
| `story_ch02_hoodman` | `ch02_hoodman` at 9.5 s | the hood-man (tiund_watch) kneeling on the shingle at the prints, his line |
| `story_ch02_night_boat` | `ch02_night_boat` at 10 s | the cove at night; the rowing færing is small in the frame |
| `story_ch02_deedpost` | `ch02_deedpost` at 4 s | Mór kneeling at her deed-post at dawn, "Fifty notches for fifty springs. And now this one." |
| `story_ch02_village` | villagers staged on Naust-torg, him hovering above, a long lens from the cove | Varðvík's people (skeletal islanders: blue and red kirtles, a creel, a pole) on the shingle and the slope |
| `ui_saga`, `ui_lore`, `ui_hoard` | the hub's codex leaves, the saga filled | "21 entries" (The Coffer: "He woke thin under the overhang on Kistan..."), "4 entries" (The stone in the shelter...), "3 entries" (The lid of Mór's tar-pot...) |
| `ui_chapter_card` | the HUD's chapter card on the fake objective | the card ("Chapter III · Straight Lines" from -UiFake's sample data) over the flight view |
| `ui_hud_subs` | (existing) | subtitles |

---

## 9. What is left, and risks

- **Village favours** (the ram on Klakkr, the færing in a tide-race off Gylta) are **not built**: there is no sheep
  or ram model in the project (C8 allows sheep; one needs modelling), and towing a færing is a new verb (the grab
  component carries a creel, not a tow line). The Ch II beats do not mention them.
- **TTS for ch00-ch02 is not generated**: lines are subtitles only (the dialogue files have no `audio`). The Kokoro
  tool of M1B (`Tools/Voice/tts.py`) was never added to the repo; Mór's voice placeholder still needs the user's ear.
- **Bodies**: only three islander bodies exist (IMPL_People2). Mór is `islander_gaelwoman` (a crotal-brown brat, close
  to her hood); Tóki, Sǫlvi and the rowers are `islander_oldman` until M7 gives them their own; the hood-man is
  `tiund_watch`. No props in hand (Mór's tar-pot, the hood-man's lantern and clay).
- **The drop** is ~85 m on the bake (the shelter sits 81 m up Kistan's face), not 260 m.
- **Kerlingin's foot** is the bake's low skerry: he dries on its landward side; the Tíund reading the marks is M6's.
- **Perch-and-listen on roofs** uses perches synthesised on the house ridges (64 in Varðvík); roofs have whatever
  collision the village kit has. Perched and idle he now holds the top horizontally.
- **The minimum path is 96.6 min**, inside 115 ± 20 but at its low side, and leans on `par` (the player's own
  activity, author estimates). The user's first-hour playtest should retune `par` (and the `fallback.after` times).
- **Music** is the full mixes only (no stems, no layer logic, no section changes), Explore and Wonder only; the
  renders are 125 MB of WAV the mini gets from `Tools/mini.sh music-assets` (gitignored). SSO (CC Sampling Plus) is in
  the renders: see §5.3.
- **Sketches** are view grabs filtered to ink when the Saga page opens; they are skipped in unattended runs, so the
  `ui_saga` shot shows entries without drawings.
- **Regard** is live for Varðvík only (the village director); the word-boats and the other settlements' reactions
  are M10. The name banner reads the tier (Gestr only after the naming).
- **Kistan's shelter** (M4b's coffer variant at the table's spot) sits on a steep slope of the bake's east face, its
  scanned rocks crowding the bed: any scene camera inside or near it sees rock. The Prologue's scenes keep their
  cameras outside, and the `story_prologue_wake` / `_drop` shots use the game's own camera; `story_prologue_horns`
  (a held scene) is still weak. The shelter wants the authored pass IMPL_M4 §11.10 asked for.
- **Mór's cairn** sits on a steep, raised mound (the Tier 2 terrain patch): she kneels 17 m off it and the heat is
  felt 18 m off the other side (WarmthAt 0.3), so the sprawl still dries him. The verse scene's cameras were placed
  by numbers; `story_ch02_mor_cairn` is a staged portrait from above her.
- **The herring drive** is proven in Core (`test_drive`) and runs in game (the shoal, the push log, the bait ball),
  but no shot or autoplay drives it to the cove yet; tune `DragonCore::Drive::Params` on the playtest.
- **People's ground** is now a landscape trace (the drawn ground, so the village pads and patches hold them), one per
  moving person per tick (villageGT 0.32 ms with 26 villagers and 16 drawn).
- **Autoplay** stands in for skill: the catch, the drying, the perch and the rest are the beats' `autoplay` actions;
  the herring drive is tested in Core (`test_drive`) and by hand, not by the saga autoplay (its default is "fish").

---

## 10. API for M6

| For | Use |
|---|---|
| A new chapter | `Data/Story/chapters/ch03.json` and `story.json` (set ch02's `next` to `ch03`; drop `end_to_be_continued`'s use) |
| World points without copying coordinates | `"lair:home.bed"`, `"lair:near"`, `"place:<Places.json id>"` (conditions, actions, scene anchors) |
| People in scenes and beats | `cast` / `uncast` (actions, scene events; `to` + `speed` to walk or row; a færing over water) |
| The animal's state in triggers | `perched`, `sprawled`, `need` (fed, wind, wear, wet) |
| Things autoplay cannot fly | the beat's `"autoplay"` action list (`rest`, `perch`, `needs`, `flagAdd`) |
| Honest pacing | the beat's `"par"` (validator only) |
| Story music | `music` (explore, wonder, silence); M6 adds Tension/Hunt states to `UDragonMusicDirector` |
| Evidence for the Tíund (Ch III's measuring camp) | flags `evidence.dragmarks` and `ADragonPawn::GetDragMarks()`; the hood-man's casts (`ch02_hoodman`) |
| The village's fear | `UDragonSettlementDirector` (`IsAlarmRinging`, `NumBarred`, `StageVillagers`), Regard deltas in `[Regard]` lines; `UDragonPlacesComponent::GetIslanderLevel` |
| The deed-post and Saga | `deed` (flags `deed.<id>` = its number), `journal` ids `j.*` (Saga) and `lore.*` (Lore), `sketch` |
| The herring | `DragonCore::Drive` (any shoal, any cove), flags `herring.drive` / `herring.driven`; `fish.recent` counts catches since a beat reset it |
