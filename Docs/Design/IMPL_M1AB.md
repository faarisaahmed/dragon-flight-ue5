# IMPL_M1AB: game state, save, prompt bus, story runner, scenes and dialogue

Status: implementation spec for ROADMAP **M1A** and **M1B**. It is the contract that the work packages (§11) code against and the integrator follows (§10).
Inputs: `ROADMAP.md` Part A and M1A/M1B, `SYS_Tech.md` §5-8 and §16, `SYS_UI.md` §3.5, §5.4, §5.9-5.13 and §14.4, `STORY_BIBLE.md` §4.3, §5.3, §10, §11.4.
Paths are relative to the repo root; `Public/` and `Private/` mean `Source/DragonFlight/Public|Private/`.

**The headers are written.** Every public header named here already exists with full declarations and doc comments. A package implements the `.cpp` behind them. A package may add **private** members and helpers to a header it owns; it must not change a public signature without saying so in its report, because other packages code against it.

---

## 0. What "done" means

| Acceptance (ROADMAP) | Where it comes from |
|---|---|
| `make -C Tests/Core` passes | §8.1. Every Core `.cpp` has a `Tests/Core/test_*.cpp` |
| `Tools/check_includes.py` clean | §9.2 |
| `Automation RunTests DragonFlight.Save` PASS (round-trip of every blob, v0→v1 migration) | §8.2, package P3 |
| `[Save] wrote saga=1 kind=auto bytes=… ms=…`, under 5 ms of game thread | §4.4 |
| AutoShot 40-44 pixel-stable | §3.4: the shims change nothing when no story and no saga are active |
| F8 includes `save.json`; `DF.LoadDump` restores place and hour | §4.6, §10 edit G |
| `validate.py` passes, writes a Graphviz chart and a minimum-path estimate | §9.1 |
| `Automation RunTests DragonFlight.Story` autoplays `ch00_test` to its end | §6.9, §8.2, package P5 |
| `-StoryTrace` logs every enter, exit and hint | §6.10 |
| AutoShot `scene_test_*`: 3 deterministic frames; `DF.StoryReload` | §7.1, §10 edit I |

Not in this milestone: `Data/Input` and `FDragonActions` (M1C), the Kokoro TTS tool (lines are subtitles only, plus an optional wav), Slate (the canvas HUD draws the new view-models), removing `Health`/`Respawn()` (M2).

---

## 1. Architecture

```
                 UE-free core (Public/Core, Private/Core)  ── Tests/Core (clang++, dev Mac)
  DragonJson  DragonCsv  DragonCalendar  DragonRegard  DragonSaveBlob  DragonPromptQueue
  DragonCondEval  DragonStoryModel  DragonStoryRunner  DragonDialogueCore  DragonSceneCore
        ▲ used by (values held inside UObjects; std types never cross into the UI)
  ┌────────────────────────── UGameInstance lifetime (survives map loads) ──────────────────┐
  │ UDragonGameInstance   UDragonWorldStateSubsystem   UDragonSaveSubsystem               │
  │ UDragonStoryDirector (+ FDragonStoryWorld, FDragonStoryActionSink)   FDragonIds (static)│
  └──────────────────────────────────────────────────────────────────────────────────────────┘
  ┌────────────────────────── UWorld lifetime (rebuilt per map) ─────────────────────────────┐
  │ UDragonRegistry  UDragonPromptBus  UDragonMarkerSubsystem  UDragonDialogueSubsystem      │
  │ ADragonSceneDirector (actor, spawned on demand)                                          │
  └──────────────────────────────────────────────────────────────────────────────────────────┘
        ▼ read-only view-models
  ADragonHUD (canvas, integrator edits): prompt pill, objective, subtitles, letterbox, fade, skip ring
```

- `DragonCoreBridge.h` (complete, header-only) converts `FString` ↔ UTF-8 `std::string`, `FVector` ↔ `Vec3`, and reads files as raw UTF-8. Every UE wrapper crosses through it.
- Units: **metres on UE axes** everywhere in story, save and scene data (`ADragonPawn::GetPosM()` frame: X east, Y south, Z up; compass north = −Y). Multiply by `DragonUnits::M` for world centimetres.
- Ids are stable strings from `Content/UI/Strings/Places.csv` (`isle_vardey`, `place_vardvik`, `npc_mor`); display names never enter data or saves.

### 1.1 New files and owners

| File | Package |
|---|---|
| `Public/Core/DragonCoreTypes.h`, `DragonJson.h`, `Private/Core/DragonJson.cpp`, `Public/DragonCoreBridge.h`, `Tests/Core/dtest.h`, `dtest_main.cpp`, `Makefile`, `test_json.cpp` | **architect (done)** |
| `Public/Core/DragonCsv.h`, `DragonCalendar.h`, `DragonRegard.h`, `DragonSaveBlob.h`, `DragonPromptQueue.h` → `Private/Core/DragonCsv.cpp`, `DragonCalendar.cpp`, `DragonRegard.cpp`, `DragonSaveBlob.cpp`, `DragonPromptQueue.cpp`; tests `test_csv`, `test_calendar`, `test_regard`, `test_save_schema`, `test_prompts` | P1 Core |
| `Public/DragonGameInstance.h`, `DragonWorldStateSubsystem.h`, `DragonRegistry.h` → `.cpp`s | P2 |
| `Public/DragonSaveGame.h` → `Private/DragonSaveGame.cpp`, `Private/DragonSaveConsole.cpp`, `Private/Tests/DragonSaveTest.cpp` | P3 |
| `Public/DragonPrompts.h`, `DragonIds.h` → `.cpp`s; `Content/UI/Strings/Places.csv`, `WorldKeys.csv`, `DragonUI.csv` | P4 |
| `Public/Core/DragonCondEval.h`, `DragonStoryModel.h`, `DragonStoryRunner.h` → `Private/Core/DragonCondEval.cpp`, `DragonStoryModel.cpp`, `DragonStoryRunner.cpp`; tests `test_conds`, `test_story_model`, `test_story_runner`; `Public/DragonStoryTypes.h`, `DragonStoryDirector.h` → `Private/DragonStoryDirector.cpp`, `DragonStoryConds.cpp`, `DragonStoryActions.cpp`, `Private/Tests/DragonStoryTest.cpp` | P5 |
| `Public/Core/DragonDialogueCore.h`, `DragonSceneCore.h` → `Private/Core/DragonDialogueCore.cpp`, `DragonSceneCore.cpp`; tests `test_dialogue`, `test_scene`; `Public/DragonSceneDirector.h`, `DragonDialogue.h`, `DragonMarkers.h` → `.cpp`s | P6 |
| `Data/Story/**`, `Tools/Story/validate.py`, `Tools/check_includes.py`, (optional) `Tools/nightly.sh` + `Tools/com.dragonflight.nightly.plist` | P7 |

---

## 2. Core rules (UE-free code)

The Core compiles twice: inside the UE module (with UE's shared PCH force-included) and in `Tests/Core` with Apple clang. Hence:

1. **Standard C++17 only.** No UE header, no `Dragon*.h` outside `Core/`. Include Core headers as `"Core/DragonX.h"`.
2. **No exceptions, no RTTI.** UE builds with `-fno-exceptions`: no `throw`, `try`, `std::stoi/stod/stol` (they throw); use `strtod`/`strtol`. No `dynamic_cast`, `typeid`.
3. **No identifier a UE macro eats:** `PI`, `check`, `verify`, `ensure`, `TEXT`, `IN`, `OUT`, `OPTIONAL`, `DELTA`, `SMALL_NUMBER`, `KINDA_SMALL_NUMBER`, `BIG_NUMBER`, `MAX_FLT`, any `UE_*`, any `MAX_int32`-style name. Use `DragonCore::Pi`.
4. **Warning-clean under `-Wall -Wextra -Wshadow -Wundef -Werror`** (the Makefile's flags; UE treats shadowing and undefined macros as errors). No `#if SOME_MACRO` on a macro that may be undefined.
5. Everything lives in `namespace DragonCore` (sub-namespaces `Calendar`, `Save`). Never `using namespace DragonCore` in a UE file (the short names `Json`, `Vec3` would collide).
6. Plain data: Core objects hold no pointers into UE, no callbacks into UE except through the `StoryContext`/`StoryActions` interfaces and `StoryFileReader`.
7. File I/O stays out of Core: the UE side reads bytes (`DragonBridge::ReadFileUtf8`), tests use `std::ifstream`. Core parses strings.
8. Each Core `.cpp` has its tests in `Tests/Core/test_<area>.cpp`.

---

## 3. Lifetimes, GC, ticking

### 3.1 Which object lives where

| Class | Kind | Why |
|---|---|---|
| `UDragonGameInstance` | `UGameInstance` (`GameInstanceClass` in DefaultEngine.ini) | holds the pending save, the active saga and the boot-ready flag across map loads |
| `UDragonWorldStateSubsystem` | `UGameInstanceSubsystem` + `FTickableGameObject` | saga state survives travel; ticks playtime |
| `UDragonSaveSubsystem` | `UGameInstanceSubsystem` + `FTickableGameObject` | calm-autosave clock; async writes finish under the menu (ticks when paused) |
| `UDragonStoryDirector` | `UGameInstanceSubsystem` + `FTickableGameObject` | the story continues across a map load; ticks on game time, not when paused |
| `FDragonIds`, `FDragonStrings` | static, lazy | read-only tables |
| `UDragonRegistry`, `UDragonPromptBus`, `UDragonMarkerSubsystem` | `UWorldSubsystem` | per-world caches and per-frame state |
| `UDragonDialogueSubsystem` | `UTickableWorldSubsystem` | subtitles age on game time, pause with the game |
| `ADragonSceneDirector` | `AActor`, one per world, spawned on first use | owns an `ACameraActor` view target; ticks on real time, also when paused |

World subsystems override `ShouldCreateSubsystem` to return true only for `EWorldType::Game` and `EWorldType::PIE` worlds (the editor builder and preview worlds get none). `UTickableWorldSubsystem` subclasses call `Super::Initialize`/`Super::Deinitialize`.

### 3.2 GC and pointer rules

- A `UObject*` member of a `UObject` is a `UPROPERTY() TObjectPtr<>` (owning) or a `TWeakObjectPtr<>` (observing). No raw `UObject*` members, except the story adapters' `Owner` back-pointer (the director owns the adapters by value, so it cannot dangle).
- Game-instance subsystems refer to world things (pawn, sky, world) **only** through `TWeakObjectPtr`, and re-bind in `OnWorldStarted`.
- Core types are held **by value** inside UObjects (`DragonCore::StoryRunner Runner;`). Every member of a UCLASS must be default-constructible (UHT generates a vtable-helper constructor): that is why the adapters take their owner through `SetOwner`, not a constructor.
- Async work (save writes) captures copies of bytes and a `TWeakObjectPtr` to the subsystem, never a `UObject*` or `this`. Completion is marshalled to the game thread (`AsyncTask(ENamedThreads::GameThread, …)`).
- Procedural sound waves: created with `NewObject<USoundWaveProcedural>(this)` and held in a `UPROPERTY` while playing (dialogue), or handed to an audio component as `DragonSfx` does.
- Save objects in flight are held in `UPROPERTY` members (`InFlight`, `Waiting`).

### 3.3 Tick order and frames

One engine frame: actors tick (the pawn in `TG_PrePhysics`) → tickable objects tick (story director, world state, save, dialogue) → the viewport draws (`ADragonHUD::DrawHUD`) → `GFrameCounter++`. So a prompt pushed by the pawn or the story director is visible in the same frame's HUD. The prompt bus keys entries by `GFrameCounter` (§3.4).

### 3.4 The no-regression rule (AutoShot pixel stability)

`UDragonGameInstance::IsUnattendedRun()` is true under `-AutoShot` or `-Bench` with none of `-Saga`, `-Story`, `-LoadSave`, `-LoadDump`. Then, and also in ordinary free flight:
- the calendar is inactive: **nothing writes `ADragonSky::Declination`** (it stays 18);
- no story, no saves, no autosave clock, no thumbnail captures;
- the prompt bus has exactly one source (the pawn), and the HUD draws the bus's primary text, which is the pawn's own string, byte for byte;
- the HUD draws objective/subtitles/letterbox only when they exist (none exist).

The pawn edit pushes its prompt on **every** tick, including the early-out when `Dt <= 0` (a held pawn), so a frame never loses the prompt the old code would have drawn (§10 edit F).

---

## 4. Save

### 4.1 Slots

Three player sagas (1-3) plus a test saga (9, used by tests and `-SaveSelfTest`, deleted after). Each saga: `auto` ×3, `rest` ×5, `manual` ×5. Slot names: `saga{N}_{kind}{i}` (`saga1_auto0`). "Latest" is not a file: it is the newest slot of the saga (`FindLatestSlot`). Ring choice: first empty index, else the oldest (`DragonCore::Save::NextRingIndex`). The save subsystem caches each slot's time stamp after one scan, so choosing a slot never loads files.

Files: `UGameplayStatics` slots, i.e. `Saved/SaveGames/<slot>.sav` (Mac: `~/Library/Application Support/Epic/DragonFlight/Saved/SaveGames`).

### 4.2 The file

`UDragonSaveGame : USaveGame` = `FileVersion` (1) + `FDragonSaveHeader` (UI §3.5 fields + a 480×270 JPEG) + `TMap<FName, FDragonSaveBlob>`. A blob is `{Version, Json}`: compact UTF-8 JSON in an `FString`. UE's tagged serialisation versions the container; **the blobs version themselves** through `DragonCore::Save::Upgrade` (one registered step per version bump). A blob newer than the build refuses to load.

### 4.3 Blob schemas (version 1)

**World** (`WorldStateData`; owner `UDragonWorldStateSubsystem`)

```json
{ "clock":    { "day": 3, "hours": 7.25, "playtimeS": 812.5 },
  "weather":  { "preset": 5, "auto": false, "lock": 5 },
  "calendar": { "chapter": "ch00_test", "seasonShift": 0 },
  "regard":   { "place_vardvik": { "v": 12.5, "pos": 12.5 }, "...": "all 12, canonical order" },
  "flags":    { "test_cairn_found": 1 },
  "hoard":    [ "hoard_test_feather" ],
  "discovered": [ "isle_vardey" ],
  "pose":     { "posM": [120.5, -5300.25, 64.0], "yawDeg": 90.0, "grounded": true, "swimming": false } }
```
`weather.preset` is `EDragonWeather` as an int (0 Clear … 5 Fog); `lock` −1 = not held. `clock.held: true` appears only while a beat's sky `hold` freezes the clock (absent = running; a hold outlives the beat that set it, so the save carries it like `lock`). `pose` is absent when there is no dragon. `hoard`/`discovered` sorted. Unknown members are ignored on read.

**Story** (`StoryStateData`; owner `UDragonStoryDirector` via `StoryRunner::Snapshot/Resume`)

```json
{ "active": true, "chapter": "ch00_test", "beat": "b04_recon", "beatTimeS": 12.4,
  "local": { "marked": [true, false, false], "dwell": [0, 0.6, 0], "hint": 0, "fallbackDone": false },
  "visited": ["b01_inspect", "b02_search", "b03_approach", "b04_recon"],
  "choices": { "b05_choice": "north" }, "said": ["d.test.001"], "scenesSeen": ["test_scene"],
  "journal": ["j.test_runner"], "complete": false, "ending": "" }
```

**Hunt, Atlas, Needs**: `{}` at version 1. No owner yet; `UDragonSaveSubsystem` writes `{}` when it has nothing carried, and carries whatever the last loaded save held.

**World version 0** (never shipped; it is the migration test fixture, `WorldV0Example()`): SYS_Tech §5's first shape:
```json
{ "dragon": { "x": 120.5, "y": -5300.25, "z": 64.0, "yaw": 90.0, "grounded": true, "health": 80, "shots": 4 },
  "sky": { "hours": 7.25, "days": 3, "weather": 5, "auto": false },
  "trust": { "place_vardvik": 12.5, "place_hagey": -30 } }
```
0→1: `dragon` → `pose` (health and shots dropped), `sky` → `clock` + `weather` (lock −1), `trust` → `regard` (`v` = value, `pos` = max(0, value)), everything else default. `WorldV0ExampleExpected()` is the exact result.

**Header** (`HeaderData`, JSON only in dumps): `saga, kind, index, reason, label, chapter, beat, chapterTitle, region, day, hours, playtimeS, unixTime, difficulty, completionPct, buildId, fileVersion`.

### 4.4 Saving

```
RequestSave(kind, reason)
  ├─ IsSaveBlocked? → log "[Save] skipped kind=auto reason=checkpoint why=<why>" and return false
  │     blocked when: no saga | -NoSave | unattended | no pawn | a scene plays |
  │                   story: beat noSave, Holding/Advancing | (M2: roused, bound, taken)
  ├─ slot = ring choice (auto/rest) or manual index
  ├─ BuildSave(): header + World (WorldState::CaptureData) + Story (Director::CaptureData)
  │               + Hunt/Atlas/Needs (carried or {})                       ── timed: gatherMs
  ├─ thumbnail: hide the HUD one frame, FScreenshotRequest, scale to 480×270, JPEG 80
  │             (OnScreenshotCaptured like DragonReport; 1 s timeout → no thumbnail)
  ├─ SaveGameToMemory on the game thread                                    ── timed: serializeMs
  └─ thread pool: UGameplayStatics::SaveDataToSlot(bytes, slot) → game thread: FinishWrite
        log "[Save] wrote saga=1 kind=auto slot=saga1_auto0 reason=checkpoint bytes=12345 ms=1.8"
        (ms = gatherMs + serializeMs: the game-thread cost; the acceptance bar is < 5 ms)
```
One write in flight; a later request while one is in flight replaces the waiting one. The `[Save] wrote` line is always logged (it is cheap); `-DragonTelemetry` adds a breakdown line.

Triggers: beat entry (the story runner calls `Checkpoint`, after the beat's enter actions; when they start a scene, or a `checkpoint` action runs while saving is blocked — an exit list mid beat change, a noSave beat — the runner keeps the request and makes it at the first tick that may save, e.g. the first tick after the opening scene), calm autosave (300 s of unpaused saga play since the last save, retried each tick while blocked), `DF.Save`, and quit (`UDragonGameInstance::Shutdown` → `BuildSave` + `WriteSync`, skipped when the world is already gone).

### 4.5 Loading (always in place in M1)

```
ApplySave(save, world)
  1. every blob: parse + Upgrade to current; World or Story failing → abort, nothing applied
  2. a playing scene is cancelled (no "finished" reported) and dialogue stopped: they belong to the game being replaced
  3. reason dump → GI->SetReplayingDump(true): saving is off for the run, so a tester's F8 state never lands in
     this machine's slots (a real save or a fresh saga clears it); save.Header.Saga valid (1-3, 9) →
     GI->BeginSaga(saga, bFresh=false); saga 0 (a free-flight dump) leaves the mode alone
  4. WorldState->RestoreData(world, bApplyPose=true): sky hours + weather (+lock) + clock hold, calendar,
     regard, flags, hoard, discoveries; pose: grounded → ADragonPawn::PhotoGround,
     else PhotoPose + PhotoSpeed(0)
  5. Story: active → Director->RestoreFromSave (loads data if needed; Runner::Resume re-enters the beat,
     replaying markers/sky (not its hour or hold: the World blob has them) and the enter list's lines/scenes
     not yet in said/scenesSeen); inactive → StopStory + Runner::RestoreIdle (the saved history and ending are adopted)
  6. Hunt/Atlas/Needs → CarriedBlobs
  log "[Save] loaded slot=saga1_auto0 saga=1 chapter=ch00_test beat=b04_recon day=3 hours=7.25"
```
Pending loads (`-LoadSave=`, `-LoadDump=`): `UDragonGameInstance::Init` reads the file into `PendingSave`; `ADragonGameMode::SpawnDefaultPawnFor` spawns the pawn at the pending pose (§10 edit E); `StartPlay` → `GI->OnWorldStarted` → `ApplyPending` sets everything exactly. Title-screen travel loads arrive with M1C and will reuse `SetPendingSave` + `OpenLevel`.

### 4.6 Dumps

`DF.SaveDump [path]` (default `Saved/SaveDump.json`) writes `DragonCore::Save::WriteDump`: the header plus every blob **embedded as JSON** (readable and editable). F8 attaches the same text as `save.json` (works in free flight too: saga 0, with pose and hour). `DF.LoadDump <path>` and `-LoadDump=<path>` read it back and apply in place, which is how an F8 report is reproduced on the mini.

---

## 5. Data formats

### 5.1 Where data is read from

`UDragonStoryDirector::DataDir()`: `<Project>/Data/Story` when `story.json` exists there (editor and `-game` runs; `Tools/mini.sh sync` already copies `Data/Story` to the mini), else `<Content>/StoryData` (the builder's staged copy in a packaged game). This is the reverse of `UDragonWorldSubsystem::DataDir()`, on purpose: a stale staged copy must never shadow edited data during development.
Strings: `<Content>/UI/Strings/*.csv` (staged NonUFS with `UI`). Voice: `<Content>/Audio/<line.audio>` (staged NonUFS as `Audio`; nothing there in M1B).

All JSON is strict (Python `json` and `DragonCore::Json` agree: no comments, no trailing commas, no duplicate keys). Notes go in a `"_note"` member, which every loader ignores.

### 5.2 `Data/Story/story.json`

```json
{ "format": 1, "id": "gestr", "title": "@story.title",
  "start": "ch00_test",
  "chapters": [
    { "id": "ch00_test", "file": "chapters/ch00_test.json", "act": 0, "number": 0, "title": "@ch00.title",
      "calendar": { "declination": -2.0, "seasonShift": 0.0, "startDay": 0, "label": "@cal.test" },
      "next": "" } ],
  "dialogue": [ "dialogue/{lang}/test.json" ],
  "scenes": [ "scenes/test_scene.json" ],
  "endings": "endings.json",
  "pacing": { "cruise": 55, "flatOut": 335 } }
```
A chapter's `calendar.declination` is optional (default by act: prologue −2, I +20, II +10, III −2).

### 5.3 `Data/Story/chapters/<id>.json` and beats

```json
{ "id": "ch00_test", "title": "@ch00.title", "start": "b01_inspect",
  "points": { "lair": [120, -5300], "cairn": [900, -4100, 0], "seal": [-600, -3400] },
  "beats": [ { "...": "beat" } ] }
```
Points: `[x, y]` or `[x, y, z]` in metres, UE axes. Data refers to them as `"pt:<name>"`; also `"home"`, `"spawn"` (World.json) and `"isle:<id>"` (island centre). **Every point used by the test chapter must be on land or shallow shore of Varðey (centre (0, −5850), radius 4.8 km)** so autoplay can stand on it; P7 checks heights against `Data/World/Heightmap_4033.r16`.

A beat:
```json
{ "id": "b02_search", "type": "search",
  "objective": "@ch00.b02.obj", "sub": "@ch00.b02.sub", "directions": "@ch00.b02.dir",
  "sky": { "hour": 6.5, "weather": "fog", "lockWeather": true },
  "params": { "at": "pt:cairn", "r": 60, "aglMax": 120,
              "warmth": [ { "r": 600, "word": "@warm.close" }, { "r": 250, "word": "@warm.closer" } ] },
  "enter": [ { "say": "d.test.010" } ],
  "trigger": { "grounded": true },
  "hold": 0.35, "advance": 1.4,
  "hints": [ { "after": 30, "compass": true, "sub": "@hint.compass" },
             { "after": 60, "preciseMarker": true, "say": "d.test.011" } ],
  "fallback": { "after": 180, "actions": [ { "say": "d.test.012" } ], "complete": true },
  "exit": [ { "flag": { "test_cairn_found": 1 } } ],
  "next": [ { "if": { "flag": "test_shortcut" }, "goto": "b04_recon" }, { "goto": "b03_approach" } ],
  "noSave": false, "incidents": [] }
```
- `next` may also be a string (`"next": "b03_approach"`), or a rule with `"end": "auto"` (endings.json decides), `"end": "end_test"`, or `"end": ""` (on to the chapter's `next`). No matching rule = end of chapter with `"auto"`.
- `trigger` on a non-custom beat is ANDed with the archetype's own completion test.
- Conditions: grammar in `DragonCondEval.h`. Actions: grammar in `DragonStoryModel.h`. Both reject unknown keys.

**Archetype parameters** (the parser rejects params that do not belong to the type):

| type | params | done when |
|---|---|---|
| `custom` | — | `trigger` holds |
| `search` | `at`, `r`, `aglMax`, `warmth` | within `r` (horizontal) and below `aglMax` |
| `approach` | `at`, `r`, `speedMax`, `scareR`, `scareSpeed`, `onScare` | within `r` at ≤ `speedMax`. Faster than `scareSpeed` inside `scareR` startles it: `onScare` runs, the hold timer resets, `local.scares++` |
| `recon` | `points`, `r`, `dwell`, `need`, `showMarks` | `need` (0 = all) points each lingered in for `dwell` s within `r` |
| `liberate` | `points`, `r`, `need`, `hold`, `grounded`, `prompt` | `need` targets freed, each by holding interact `hold` s within `r` (on his feet when `grounded`) |
| `escape` | `from` (point or `"start"`), `distance`, `timeLimit`, `failGoto` | ≥ `distance` from `from`. Time out → `failGoto` (or restart the beat) |
| `choice` | `options` [{`id`, `when`, `goto`, `prompt`}], `default` | the first option whose `when` holds; recorded in `choices`, its `goto` replaces `next` |
| `interact` | `at`, `r`, `hold`, `grounded`, `prompt` | interact held `hold` s within `r` |
| `inspect` | `points`, `r`, `restAt`, `restR`, `rest` | every point visited on foot within `r`, then still (< 0.5 m/s) on foot within `restR` of `restAt` for `rest` s |
| `deliver` | `at`, `r`, `aglMax`, `requireFlag` | within `r`, below `aglMax`, flag set (if given) |
| `listen` | `at`, `r`, `lines`, `still`, `gap` | every line said in order while he is on his feet within `r` and slower than `still`; leaving pauses between lines (a line already started finishes) |

### 5.4 `Data/Story/dialogue/<lang>/<name>.json`

```json
{ "format": 1, "lang": "en",
  "speakers": { "npc_mor": { "colour": 2, "role": "@role.mor" }, "dragon_gestr": { "wordless": true } },
  "strings": { "story.title": "Gestr", "ch00.title": "A Test of the Runner", "ch00.b01.obj": "…" },
  "lines": { "d.test.001": { "speaker": "npc_mor", "text": "…", "audio": "VO/en/d.test.001.wav",
                             "mood": "calm", "dur": 0, "priority": 1, "interrupt": false, "ambient": false, "tag": "" } } }
```
Text rules (validator): at most 2 lines × 42 characters per card (longer text becomes several cards), no HTTYD names, no "plasma" (the breath is "spark").

### 5.5 `Data/Story/scenes/<id>.json`

```json
{ "format": 1, "id": "test_scene", "duration": 9.0, "skipTo": 9.0, "letterbox": true,
  "anchor": { "at": "home", "yaw": 0 },
  "sky": { "hour": 17.5, "weather": "fair" },
  "dragon": { "mode": "air", "at": [0, 600, 180], "yaw": 90, "speed": 0 },
  "shots": [
    { "t": 0.0, "dur": 3.0, "rail": { "from": [-60, 560, 190], "to": [-40, 580, 185] }, "lookAt": "dragon", "lookOffset": [0, 0, 2], "fov": [55, 45], "ease": "inout" },
    { "t": 3.0, "dur": 3.0, "orbit": { "centre": "dragon", "radius": 22, "height": 5, "from": 200, "to": 260 }, "fov": 40 },
    { "t": 6.0, "dur": 3.0, "static": { "at": [30, 640, 210] }, "lookAt": [0, 600, 180], "fov": 35 } ],
  "events": [ { "t": 0.4, "say": "d.test.scene_01" }, { "t": 3.2, "say": "d.test.scene_02" },
              { "t": 8.2, "fade": { "to": 1, "dur": 0.6 } }, { "t": 8.9, "fade": { "to": 0, "dur": 0.4 } } ] }
```
Shot and dragon positions are **anchor-local** metres (X along the anchor's yaw, Y right, Z up). `anchor.at`: `"dragon"` (his position and heading at start), `"home"`, `"spawn"`, `"isle:<id>"`, or `[x,y,z]`. `fov`: a number or `[from, to]`. Events: `say`, `fade` {`to`, `dur`}, `letterbox` {`to`, `dur`}, `log`. `dragon.mode`: `keep` (frozen where he is), `air`, `ground`.

### 5.6 `Data/Story/endings.json`

```json
{ "format": 1,
  "thresholds": { "kinHigh": 9, "kinMidMin": 5 },
  "endings": [
    { "id": "end_test", "title": "@end.test", "when": { "flag": "test_complete" } },
    { "id": "end_peace", "title": "@end.peace", "when": { "kinCount": { "ge": 9 } } },
    { "id": "end_coffer", "title": "@end.coffer", "when": { "flag": "chose_coffer" } },
    { "id": "end_kings_hall", "title": "@end.kings_hall", "when": { "flag": "taken_to_hall" } } ],
  "default": "end_hunted" }
```
First match wins. The four story endings are placeholders whose conditions the content milestones will replace (STORY_BIBLE §10).

### 5.7 String tables (`Content/UI/Strings/`, UTF-8)

- `Places.csv`: `id,kind,display,ascii,gloss`. Every id of STORY_BIBLE §11.2-11.4: 33 `isle_*`, the 12 settlements `place_*` (C15 order), `place_logberg`, stacks and landmarks of §11.3 (`stack_*`), the cast (`npc_mor`, `npc_solvi`, `npc_ragnfridr`, `npc_kolbeinn`, `npc_ylva`, `npc_toki`, `npc_thrandr`, `npc_gauti`, `npc_asdis`, `npc_gormlaith`; gloss = role line), animals (`animal_fonn`, `animal_thoka`, `animal_bjornunginn`), ships, laws, `dragon_gestr`, and the endings (`end_peace`, `end_coffer`, `end_hunted`, `end_kings_hall`, `end_test`).
- `WorldKeys.csv`: `world_key,id`: the 33 names `Data/World/World.json` still uses → `isle_*` (from STORY_BIBLE §11.2's "current UE name" column).
- `DragonUI.csv`: `id,text,notes`. Must contain at least the keys the code itself uses:
  `warm.lower`, `warm.close`, `warm.closer`, `warm.here`; `dir.n` … `dir.nw` (8); `hint.compass` ("{dir}" placeholder); `ui.prompt.interact`, `ui.prompt.free`, `ui.prompt.hold_still`; `ui.scene.skip`; `ui.save.saving`; `ui.subtitle.distant`; `ui.chapter.eyebrow` ("{n}", "{title}"); `ui.story.weather_held`; `toast.journal`, `toast.hoard`, `toast.discovery`; `story.scared`.

`"@key"` resolution order (`UDragonStoryDirector::ResolveText`): dialogue `strings` → `DragonUI.csv` → `"[key]"` on screen plus one warning. Text without `@` is literal.

---

## 6. Story flow

### 6.1 Starting

`-Story=ch00_test` (or `DF.StoryStart ch00_test`, or the automation test) → `UDragonGameInstance` notes the chapter (and saga 1 if none) → `OnWorldStarted` → `UDragonStoryDirector::StartChapter`: `LoadAll()` if needed (hands the calendar to WorldState), `GI->BeginSaga`, `WorldState->SetChapter` (declination now pinned), `Runner.StartChapter` → `ApplyCalendar` → enter the `start` beat.

### 6.2 The beat machine (`DragonCore::StoryRunner`)

```
Enter(beat, bResume):
  Visited += beat (not on resume); BeatT = 0 (resume: saved); Conds.Reset; local = {} (resume: saved)
  sky (if any) → SetSky
  enter actions (resume: only IsReplayedOnResume ones: marker, unmarker, sky without hour/hold, unlockWeather;
                 plus say/scene whose id is not yet in said/scenesSeen: cut off by the save, played again)
  archetype markers (ids "<beat>.target", "<beat>.p<i>")
  objective → ShowObjective
  Trace "enter chapter=… beat=… t=…"
  not resume and not noSave → Checkpoint("checkpoint"), or kept pending while a scene plays (made at the next tick that may save)
Active, each Tick(Dt) unless a scene plays:
  BeatT += Dt; archetype update (progress in local); trigger evaluated (Held timers advance)
  hints whose `after` ≤ BeatT, in order → HintLevel, sub-line / precise marker / say; Trace "hint …"
  fallback.after ≤ BeatT (once) → its actions; complete → done; Trace "fallback …"
  done → Holding
Holding: done must stay true HoldS (else back to Active) → exit actions, remove the beat's auto markers,
  Trace "done …" → Advancing
Advancing: AdvanceS later → first matching Next (choice: the chosen option's goto) → Enter, or End
End: ending = rule's id | "auto": first endings.json entry whose `when` holds, else default
  → ChapterEnded(chapter, ending); chapter.next set → StartChapter(next) else Complete; Trace "end …"
```
Conditions are evaluated with `CondEnv {World, Story state, chapter Points, BeatT}`. `Held` timers live in one `CondState` per beat (slots assigned at load).

### 6.3 Beat-local progress (`local` in the Story blob)

Common: `hint` (level reached), `fallbackDone`. Per type: approach `scares`; recon `marked` [bool], `dwell` [s]; liberate `freed` [bool], `hold` (s on the current target); escape `from` [x,y,z] (resolved at entry, so a resume measures from the same place); interact `hold`; inspect `seen` [bool], `rest` (s); listen `line` (next index), `gap` (s). Search, choice, deliver, custom: none.

### 6.4 Guidance (SYS_UI §5.4)

- Objective: `Line` = beat `objective`, `Sub` = beat `sub`, `Directions` = beat `directions`, `ChapterTitle` = chapter title. Target: the archetype's point (search: an area circle of radius max(3r, 150 m) centred 1.5r off the true spot until hint level 2 or a `preciseMarker` hint, then precise).
- Warmth (search only): the narrowest `warmth` band he is inside replaces `Sub`; inside `r` but above `aglMax` → `@warm.lower`.
- Compass hint: `Sub` = the hint's `sub` with `SubArg` = `CompassPoint(bearing to target)`; the director substitutes `{dir}` with the `dir.<x>` string.
- Default hints when a search beat lists none: 30 s compass, 60 s precise marker.
- Prompts: interact and liberate push `ShowPrompt` each tick while he is in range (hold progress 0..1), at Story priority; out of range, nothing.

### 6.5 Never soft-lock

Every `search` beat must have `fallback.after` (validator error otherwise). Choice beats: when no option is taken by `fallback.after` (default 240 s), the `default` option is taken. Escape without `failGoto` restarts on time-out. Listen waits only while he is away; lines never need a second trigger.

### 6.6 Scenes inside beats

`{"scene": id}` → `ADragonSceneDirector::Play`. While it plays: the runner does not advance and `BeatT` stands still; saves are blocked; the pawn is frozen. At the end (or skip) the director calls `NotifySceneFinished` → `scenesSeen`. A beat waiting for it uses `{"sceneDone": id}`.

### 6.7 Resume

`Runner.Resume(state)`: chapter and beat restored, `local` and `BeatT` restored, only replayed actions run (plus enter-list lines and scenes the save never heard finish, so a `said`/`sceneDone` trigger on them cannot soft-lock), no checkpoint. The beat's sky comes back without its hour or hold (the World blob restored the clock first). Hints already shown are not re-said (level restored, its sub-line shown again). `Runner.RestoreIdle(state)` adopts a save with no running chapter (complete or not), so its history and ending survive the next save.

### 6.8 Endings and the calendar

`ApplyCalendar(date)` → `WorldState->SetChapter` → `ADragonSky::Declination` (only in Saga mode). Endings as §5.6.

### 6.9 Autoplay

`StoryRunner::GetAutoplayGoal` turns the current beat into a goal; the director carries it out for real each tick:

| type | goal |
|---|---|
| search | `at`, on his feet if `aglMax` < 40 else hovering at min(aglMax/2, 30) m |
| approach | `at`, on foot, still (never trips the scare) |
| recon | the next unmarked point, hovering at 40 m, still |
| liberate | the next unfreed target, on foot, interact held |
| escape | a point `distance` + 50 m from `from` (away from it along from→dragon, or +X), hovering at 60 m |
| choice | the `default` option's first `near` point (from its `when` tree); interact/grounded if the tree asks |
| interact | `at`, on foot, interact held |
| inspect | the next unseen point on foot, then `restAt`, still |
| deliver | `at`, on foot when `aglMax` ≤ 20, else low |
| listen | `at`, on foot, still; then wait |
| custom | the first `near` point in `trigger`; grounded/interact if asked; else wait |

Carrying out: if he is more than `max(2 m, r/3)` from the goal, teleport (`PhotoGround` with Z from the ground; or `PhotoPose` at ground + AglM, then `PhotoSpeed(0)`), then `SetScript({bOn=true})` so stray keys do nothing; interact via `FDragonStoryWorld::bAutoInteract`. Scenes are skipped 1 s in. Pass: the chapter completes; the result line
`[Story] AUTOPLAY PASS chapter=ch00_test beats=11 ending=end_test s=74.2`. Fail: 90 s of beat time without the beat completing, or 600 s in total → `AUTOPLAY FAIL chapter=… beat=… why=…`. With `-StoryAutoplayQuit` the game exits after the line (exit code 0 pass, 1 fail).

### 6.10 Trace (`-StoryTrace` or `df.StoryTrace 1`)

Lines, all prefixed `[Story] ` (mini.sh greps them):
`enter chapter=ch00_test beat=b02_search t=0.00` · `hint beat=b02_search level=1 t=30.00` · `fallback beat=… t=…` · `done beat=b02_search t=41.20` · `exit beat=b02_search next=b03_approach t=42.95` · `action say d.test.010` · `end chapter=ch00_test ending=end_test`. Without the flag only errors, chapter start/end and the autoplay verdict are logged.

### 6.11 The test chapter `ch00_test` (P7 writes it)

Twelve beats, eleven on the autoplay path, every archetype once:

| # | id | type | notes |
|---|---|---|---|
| 1 | `b01_inspect` | inspect | enter: `scene test_scene`, a line; 2 objects near the lair, rest at the lair 3 s |
| 2 | `b02_search` | search | the cairn ~1.5 km away; warmth bands; 30/60 s hints; fallback 180 s |
| 3 | `b03_approach` | approach | the seal on the shore; `onScare` says a line |
| 4 | `b04_recon` | recon | three points over the bay, dwell 1.5 s, need 3 |
| 5 | `b05_choice` | choice | `north` (near pt A) → 6a, `south` (near pt B) → 6b; default `north` |
| 6a | `b06a_listen_north` | listen | two lines from `npc_mor` |
| 6b | `b06b_listen_south` | listen | two other lines (not on the autoplay path) |
| 7 | `b07_liberate` | liberate | three nets, need 2 |
| 8 | `b08_escape` | escape | from `start`, 600 m, 60 s limit |
| 9 | `b09_interact` | interact | hold 1 s at a stone |
| 10 | `b10_deliver` | deliver | land at the lair, requires flag set in b09's exit |
| 11 | `b11_rest` | custom | `{"all":[{"grounded":true},{"held":2}]}`; exit sets `test_complete`; next `{"end":"auto"}` → `end_test` |

Legs between beat targets stay under 4.9 km (90 s at 55 m/s) so the pacing check passes without incidents. Lines are original prose in the bible's register (Mór as the speaker; no franchise names).

---

## 7. Scenes and dialogue

### 7.1 `ADragonSceneDirector`

Play → (stop any other) → resolve anchor (dragon: his position and heading; else the reference) → sky (hour, weather instant) → dragon pose (`air`: `PhotoPose` + `PhotoSpeed`, `ground`: `PhotoGround`; both `SetScript({bOn=true})`, dilation 1; `keep`: dilation 0) → camera = view target, `PrevViewTarget` remembered → letterbox in → `UDragonDialogueSubsystem::ResetSceneCards`. Tick (real time): `T += dt`, camera = `EvaluateCamera(T)`, events in (T0, T1] fire, fades/letterbox animate, skip input read. End: letterbox out, view target back, dilation back, `SetScript({})`, `NotifySceneFinished`.

`SeekAndHold(scene, T)`: Play, then advance to T firing only `fade`/`letterbox` events (and `say` events whose line would still be on screen at T, so the subtitles in the frame are right), pose the camera, freeze (`bHeld`). AutoShot shots `scene_test_a/b/c` hold T = 1.0, 4.5, 7.5 s.

### 7.2 `UDragonDialogueSubsystem`

`Say(id)` → line from the director's `DialogueTable` → `SubtitleQueue.Push(id, max(SubtitleSeconds(text), voice length or dur), interrupt)` → voice: `Content/Audio/<audio>` if the file exists → `ParseWav` → `USoundWaveProcedural` 2D. Tick: `Queue.Tick(dt)` → finished ids → `UDragonStoryDirector::NotifyLineFinished` → visible lines rebuilt (`SplitCards`, speaker name `FDragonIds::Display`, colour, distance tag beyond 35 m). Speaker card on the first line of each named speaker since `ResetSceneCards` (3.5 s; role from the speaker's `role` key, else `FDragonIds::Gloss`).

---

## 8. Tests

### 8.1 Tests/Core (dev Mac)

`make -C Tests/Core` compiles each `Private/Core/*.cpp` alone (a broken one is reported, the rest still run), archives them, and links each `test_*.cpp` into its own binary with `dtest_main.cpp`. Framework: `Tests/Core/dtest.h` (`TEST_CASE`, `CHECK`, `REQUIRE`, `CHECK_EQ`, `CHECK_EQ_STR`, `CHECK_NEAR`, `CHECK_MSG`). `DF_REPO_ROOT` is defined for tests that read repo files (e.g. `DF_REPO_ROOT "/Data/Story/story.json"`); such a test **skips with a printed note** when the file is not there yet. Required test files: `test_json` (done), `test_csv`, `test_calendar`, `test_regard`, `test_save_schema` (every blob round-trips through JSON text; World v0→v1 equals `WorldV0ExampleExpected()`; newer-than-current refused; slot names; ring choice; dump round-trip), `test_prompts`, `test_conds`, `test_story_model`, `test_story_runner` (a fake `StoryContext`/`StoryActions` world that teleports instantly: an inline fixture chapter covering every archetype, Held, hints at 30/60 s, fallback, resume mid-beat from a snapshot; and, when present, autoplay of the real `Data/Story` to `end_test`), `test_dialogue`, `test_scene`.

### 8.2 UE automation tests (mini)

`Private/Tests/*.cpp`, inside `#if WITH_DEV_AUTOMATION_TESTS`, flags `EAutomationTestFlags::ClientContext | EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter` (if UE 5.8 rejects that form, use `EAutomationTestFlags_ApplicationContextMask | EAutomationTestFlags::ProductFilter`). They find the running game world through `GEngine->GetWorldContexts()` (Game or PIE type) and wait for the pawn with `ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand(...))`.

| Test | What |
|---|---|
| `DragonFlight.Save.Blobs` | every blob with non-default values → `UDragonSaveGame` → `SaveGameToMemory` → `LoadGameFromMemory` → equal, header and thumbnail bytes included |
| `DragonFlight.Save.Migration` | World v0 fixture stored at version 0 → `GetBlob` → equals the expected v1; a version-99 blob is refused |
| `DragonFlight.Save.Dump` | `ToDumpJson` → `FromDumpJson` → equal blobs |
| `DragonFlight.Save.Disk` | `WriteSync` to `saga9_manual0` → `LoadSlot` → equal; `DeleteSaga(9)` |
| `DragonFlight.Save.InPlace` (latent) | capture, move the dragon 500 m and change the hour, `ApplySave` → back within 0.5 m and 0.01 h |
| `DragonFlight.Story.Data` | `LoadAll` without errors; every line, scene and `@key` the chapters use resolves |
| `DragonFlight.Story.Autoplay` (latent, ≤ 600 s) | saga 9, `StartChapter("ch00_test")`, autoplay → `GetAutoplayResult() == 1`, ending `end_test`, ≥ 1 checkpoint written; cleans up saga 9 |

Run on the mini (integrator only): `Tools/mini.sh test DragonFlight.Save save` and `Tools/mini.sh test DragonFlight.Story story`.
Fallbacks if `Automation RunTests` is unavailable in `-game`: `Tools/mini.sh game selftest -SaveSelfTest` (logs `[Save] SELFTEST PASS|FAIL`) and `Tools/mini.sh game autoplay -Story=ch00_test -StoryAutoplay -StoryAutoplayQuit -StoryTrace -Saga=9`.

### 8.3 Other evidence

- `Tools/mini.sh game savetel -Saga=1 -Story=ch00_test -DragonTelemetry` → `[Save] wrote …` lines.
- `Tools/mini.sh shot 40+41+42+43+44 regress` before and after: identical PNGs (compare with `cmp`; any difference is a regression to explain).
- `Tools/mini.sh shot scene_ scene` twice: three frames each, same framing.
- F8 then `DF.LoadDump`: same place and hour.

---

## 9. Tools (dev Mac, Python 3 standard library only)

### 9.1 `Tools/Story/validate.py`

`python3 Tools/Story/validate.py [--dot OUT_DIR] [--strict]`, exit 1 on any error. Checks:
1. **Schema** of story.json, every chapter, dialogue, scene and endings file (the formats of §5, unknown keys are errors, per-archetype params).
2. **Reachability**: every beat reachable from `start`; no dead ends (every beat has a way to the chapter end); every `goto`/`failGoto`/option `goto`/`start`/`next` resolves.
3. **Keys**: every `say`, `lines` entry and scene `say` exists in every language directory; every `@key` exists in dialogue `strings` or `DragonUI.csv`; every speaker id exists in `Places.csv`; subtitle text fits the 42-character rule (warning when it needs more than one card).
4. **Sites**: `site:` references are errors until `Data/Sites/<id>.json` exists (M4).
5. **Bounds**: every point within ±22 km (inside the world-edge current).
6. **Fallbacks**: every search beat has `fallback.after`; every choice beat has a `default` that names one of its options.
7. **IP grep** (every file under `Data/Story` and `Content/UI/Strings`): franchise names as whole words, case-sensitive: Night Fury, Light Fury, Toothless, Hiccup, Stoick, Astrid, Gobber, Fishlegs, Snotlout, Ruffnut, Tuffnut, Valka, Drago, Grimmel, Berk, Gronckle, Nadder, Zippleback, Monstrous Nightmare, Hookfang, Meatlug, Stormfly, Cloudjumper, Bewilderbeast, Dagur, Viggo, Ryker, Hooligan, Barbaric Archipelago. Player-facing text (dialogue `text`/`strings`, `Places.csv` display/gloss, `DragonUI.csv` text) also may not contain: plasma, Hearthholm, Trapper, Windfree (STORY_BIBLE §11.4). `WorldKeys.csv` is exempt from the second list only (it maps the bake's old names).
8. **Pacing** with cruise 55 m/s and flat-out 335 m/s: the straight distance between consecutive beat targets on every path; above 90 s at cruise without `incidents` on the arriving beat → error.
Outputs: `Saved/Story/<chapter>.dot` (beats as nodes coloured by type, gotos as edges, the autoplay path in bold) and a printed minimum-path estimate (travel at cruise + holds + advances + line times + scene durations, default choices).

### 9.2 `Tools/check_includes.py`

`python3 Tools/check_includes.py [paths]` (default `Source/`), exit 1 on findings. Unity builds are off, so a missing include is the most likely blind-compile failure. Checks:
1. A table of symbol → acceptable headers (at least: `TActorIterator`→`EngineUtils.h`; `UGameplayStatics`→`Kismet/GameplayStatics.h`; `FJsonObject`→`Dom/JsonObject.h`; `FJsonSerializer`→`Serialization/JsonSerializer.h`; `FFileHelper`→`Misc/FileHelper.h`; `FPaths`→`Misc/Paths.h`; `IFileManager`→`HAL/FileManager.h`; `FCommandLine`/`FParse::Param`→`Misc/CommandLine.h`; `UCanvas`→`Engine/Canvas.h`; `APlayerController`→`GameFramework/PlayerController.h`; `UGameInstance`→`Engine/GameInstance.h`; `GEngine`→`Engine/Engine.h`; `UWorld`→`Engine/World.h`; `IConsoleManager`/`FAutoConsoleCommand*`/`TAutoConsoleVariable`→`HAL/IConsoleManager.h`; `USaveGame`→`GameFramework/SaveGame.h`; `ACameraActor`→`Camera/CameraActor.h`; `UCameraComponent`→`Camera/CameraComponent.h`; `USoundWaveProcedural`→`Sound/SoundWaveProcedural.h`; `UAudioComponent`→`Components/AudioComponent.h`; `IMPLEMENT_SIMPLE_AUTOMATION_TEST`/`FFunctionLatentCommand`→`Misc/AutomationTest.h`; `FTickableGameObject`→`Tickable.h`; `UWorldSubsystem`/`UTickableWorldSubsystem`→`Subsystems/WorldSubsystem.h`; `UGameInstanceSubsystem`→`Subsystems/GameInstanceSubsystem.h`; `Async(`/`AsyncTask(`→`Async/Async.h`; `FPlatformTime`→`HAL/PlatformTime.h`; `FImageUtils`→`ImageUtils.h`; `IImageWrapperModule`→`IImageWrapperModule.h`; `FScreenshotRequest`→`UnrealClient.h`; `FApp`→`Misc/App.h`). A symbol counts as covered if the file includes a listed header, or includes a project header that does (one level, project headers only).
2. Every header with `UCLASS`/`USTRUCT`/`UENUM` includes `<Name>.generated.h`, last, matching its file name.
3. Every `.cpp` under `Private/` includes its own header first when one exists.
4. Core purity (`Public/Core`, `Private/Core`): no UE include, no non-Core `Dragon*.h`, no `throw`/`try`/`catch`, no `std::sto*`, no `dynamic_cast`/`typeid`, no identifier from the §2 macro list.
5. No `using namespace DragonCore` outside `Private/Core` and `Tests/`.
Prints `path:line: message`; ends with `check_includes: clean` or a count.

### 9.3 `Tools/nightly.sh` (optional, lowest priority)

The ROADMAP's nightly loop (pull → build → tests → AutoShot subset → summary). The mini is low on disk: the script keeps only the last 3 nights of `Saved/Screenshots/Auto` and logs, and never runs the full gallery. Installing the launchd agent is a human step and is **not** done in this milestone.

---

## 10. Integrator: edits to existing files

Do these after all packages land, then build on the mini (`Tools/mini.sh build`). Each edit is small; nothing here changes flight behaviour.

**A. `Config/DefaultEngine.ini`**, section `[/Script/EngineSettings.GameMapsSettings]`:
```ini
GameInstanceClass=/Script/DragonFlight.DragonGameInstance
```

**B. `Config/DefaultGame.ini`**, under the packaging section:
```ini
; Story data (Data/Story, copied to Content/StoryData by the builder) and voice files.
+DirectoriesToAlwaysStageAsNonUFS=(Path="StoryData")
+DirectoriesToAlwaysStageAsNonUFS=(Path="Audio")
```

**C. `Source/DragonFlightEditor/Private/DragonArchipelagoBuilder.cpp`**, end of `CopyRuntimeData()`:
```cpp
	// Story data: Data/Story -> Content/StoryData, staged NonUFS like WorldData. The game prefers
	// Data/Story itself when it exists (editor and -game runs); a package has only this copy.
	{
		const FString StorySrc = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT("Data/Story"));
		const FString StoryDst = FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir() / TEXT("StoryData"));
		FM.DeleteDirectory(*StoryDst, false, true);
		TArray<FString> Files;
		if (FM.DirectoryExists(*StorySrc)) FM.FindFilesRecursive(Files, *StorySrc, TEXT("*.json"), true, false);
		for (const FString& F : Files)
		{
			FString Rel = F;
			FPaths::MakePathRelativeTo(Rel, *(StorySrc + TEXT("/")));
			FM.MakeDirectory(*FPaths::GetPath(StoryDst / Rel), true);
			FM.Copy(*(StoryDst / Rel), *F);
		}
	}
```

**D. `.gitignore`**: add `Content/StoryData/` and `Tests/Core/build/`.

**E. `Source/DragonFlight/Private/DragonGameMode.cpp`** (includes: `DragonGameInstance.h`, `DragonSaveGame.h`, `DragonSceneDirector.h`, `DragonStoryDirector.h`):
- `SpawnDefaultPawnFor_Implementation`, first thing:
```cpp
	// A save waiting to be applied (-LoadSave=, -LoadDump=): start where it was. ApplyPending
	// (StartPlay) then sets him down exactly, on his feet or hovering.
	if (const UDragonGameInstance* GI = UDragonGameInstance::Get(this))
	{
		FVector PosM; float YawDeg = 0.f; bool bGround = false;
		if (GI->GetPendingPose(PosM, YawDeg, bGround))
		{
			FActorSpawnParameters P;
			P.Instigator = GetInstigator();
			P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
			const FVector At = PosM * DragonUnits::M + FVector(0.0, 0.0, bGround ? 300.0 : 0.0);
			return GetWorld()->SpawnActor<APawn>(GetDefaultPawnClassForController(NewPlayer), At, FRotator(0.f, YawDeg, 0.f), P);
		}
	}
```
- `StartPlay`, last line:
```cpp
	// Saga mode: the calendar, a pending save, the story. Nothing at all in free flight or -AutoShot.
	if (UDragonGameInstance* GI = UDragonGameInstance::Get(this)) GI->OnWorldStarted(GetWorld());
```
- `PlayerTick`, the Esc line: Esc skips a cutscene instead of opening the menu:
```cpp
	if (WasInputKeyJustPressed(EKeys::Escape) && !ADragonSceneDirector::IsScenePlaying(this)) SetScreen(Screen == 0 ? 1 : 0);
```
- `PlayerTick`, F8 block, before `DragonReport::SendSnapshot(Where)`; change the comment above it to "sent to the developers":
```cpp
		if (const UDragonStoryDirector* SD = UDragonStoryDirector::Get(this); SD && SD->IsRunning()) Where += TEXT(", story ") + SD->DescribeForReport();
		FString SaveJson;
		if (UDragonSaveSubsystem* SS = UDragonSaveSubsystem::Get(this)) SaveJson = SS->DumpCurrent(GetWorld());
		DragonReport::SendSnapshot(Where, SaveJson);
```

**F. `Source/DragonFlight/Public/DragonPawn.h` + `Private/DragonPawn.cpp`** (the prompt shim; flight untouched):
- `DragonPawn.h`, private, next to `FString Prompt;`: `uint8 PromptPriority = 2;   // EDragonPromptPriority of Prompt` and `void PushPrompt();`.
- `DragonPawn.cpp` include `DragonPrompts.h`; in `Tick`: replace `if (Dt <= 0.f) return;` with `if (Dt <= 0.f) { PushPrompt(); return; }`; after `Prompt.Reset();` add `PromptPriority = (uint8)EDragonPromptPriority::Movement;`; after `TickFire(Dt, In);` add `PushPrompt();`.
- `CheckLanding`, the two edge lines (≈686-687): set `PromptPriority = (uint8)EDragonPromptPriority::WorldEdge;` together with each `Prompt = …`.
- New function:
```cpp
// The prompt bus (DragonPrompts.h) shows the most important prompt of any system. The pawn still
// writes its one FString (last writer wins inside the pawn, as before) and offers it every tick.
void ADragonPawn::PushPrompt()
{
	if (Prompt.IsEmpty()) return;
	if (UDragonPromptBus* Bus = UDragonPromptBus::Get(this))
		Bus->PushText(TEXT("pawn"), FText::FromString(Prompt), (EDragonPromptPriority)PromptPriority);
}
```

**G. `Source/DragonFlight/Public/DragonReport.h` + `Private/DragonReport.cpp`**:
- `void SendSnapshot(const FString& Where, const FString& SaveJson = FString());`
- in `SendSnapshot`, after `PostText(...)`: when `SaveJson` is not empty, `PostFile(TEXT("F8 save"), TEXT("floppy_disk"), TEXT("Game state at the screenshot"), TEXT("save.json"), <UTF-8 bytes of SaveJson>)`.
- Messages without a name: "Screenshot sent to Faaris - tell him what you saw" → "Screenshot sent - tell the developers what you saw"; "a crash report was sent to Faaris" → "a crash report was sent"; "Sending it to Faaris..." → "Sending it..."; header comment "on Faaris's machines" → "on the developers' machines". Add a comment that F8 must be compiled out of a public release (M11).

**H. `Source/DragonFlight/Private/DragonSky.cpp`** (includes `DragonWorldStateSubsystem.h`, `DragonRegistry.h`):
- `BeginPlay`, last line: `if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this)) WS->OnSkyBegin(this);`
- `Tick`, the clock block:
```cpp
	if (DayLengthMinutes > 0.f)
	{
		const float Prev = Hours;
		Hours = FMath::Fmod(Hours + DeltaSeconds * 24.f / (DayLengthMinutes * 60.f), 24.f);
		if (Hours < 0.f) Hours += 24.f;
		// Midnight: the saga's day count and Regard's daily drift (nothing in free flight).
		if (Hours < Prev && GetWorld() && GetWorld()->IsGameWorld())
			if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this)) WS->OnDayRolledOver();
	}
```
- `ADragonSky::Get`: before the iterator, `if (const UDragonRegistry* R = UDragonRegistry::Get(World)) if (ADragonSky* S = R->GetSky()) return S;`. Same one line at the top of `ADragonSea::Get`, `ADragonWake::Get`, `ADragonFX::Get` (behaviour identical; they keep their fallbacks).

**I. `Source/DragonFlight/Public/DragonPhotoDirector.h` + `Private/DragonPhotoDirector.cpp`** (includes `DragonSceneDirector.h`, `DragonStoryDirector.h`):
- `FShot` gains:
```cpp
		FName SceneId;               // scene_ shots: hold this scene at SceneT (letterbox and subtitles drawn)
		float SceneT = 0.f;
		FName StoryChapter;          // story_ shots: start this chapter and jump to StoryBeat first (none in M1B's gallery)
		FName StoryBeat;
		bool bUiFake = false;        // M1C: -UiFake view-models
```
- `PlanShots`, just before `// The chase again, last`:
```cpp
	// Cutscenes (M1B): three moments of the test scene, held still. Deterministic: the camera is a
	// pure function of the scene time.
	{
		const float Ts[] = { 1.0f, 4.5f, 7.5f };
		const TCHAR* Ns[] = { TEXT("a"), TEXT("b"), TEXT("c") };
		for (int32 i = 0; i < 3; ++i)
		{
			FShot Sc; Sc.Name = FString::Printf(TEXT("scene_test_%s"), Ns[i]);
			Sc.SceneId = TEXT("test_scene"); Sc.SceneT = Ts[i]; Sc.bPanel = true; Sc.SettleS = 6.f;
			Shots.Add(Sc);
		}
	}
```
- `Frame`, at the top: `if (ADragonSceneDirector* Sd = ADragonSceneDirector::Get(this); Sd && Sd->IsPlaying() && S.SceneId.IsNone()) Sd->Stop();`. After the controller block (`DPC->SetScreen(...)`), before `bFired = false;`:
```cpp
	if (!S.SceneId.IsNone())
	{
		UDragonStoryDirector* SD = UDragonStoryDirector::Get(this);
		if (SD && !SD->IsLoaded()) SD->LoadAll();
		const DragonCore::SceneData* Data = SD ? SD->FindScene(S.SceneId) : nullptr;
		ADragonSceneDirector* Dir = ADragonSceneDirector::GetOrSpawn(GetWorld());
		if (Data && Dir) Dir->SeekAndHold(*Data, S.SceneT);
		else UE_LOG(LogDragon, Warning, TEXT("[Photo] %s: scene %s not found"), *S.Name, *S.SceneId.ToString());
		return;   // the scene owns the camera, the sky and the dragon
	}
	if (!S.StoryChapter.IsNone())
		if (UDragonStoryDirector* SD = UDragonStoryDirector::Get(this); SD && SD->StartChapter(S.StoryChapter) && !S.StoryBeat.IsNone()) SD->JumpToBeat(S.StoryBeat);
```

**J. `Source/DragonFlight/Public/DragonHUD.h` + `Private/DragonHUD.cpp`** (includes `DragonPrompts.h`, `DragonStoryDirector.h`, `DragonDialogue.h`, `DragonSceneDirector.h`, `DragonSaveGame.h`):
- Prompt: replace `const FString Prompt = P->GetPrompt();` with
```cpp
	const UDragonPromptBus* Bus = UDragonPromptBus::Get(this);
	const FString Prompt = Bus ? Bus->GetPrimaryString() : P->GetPrompt();
```
- `DrawHUD`: the flight HUD hides during a scene; story and cinema layers drawn after it:
```cpp
		const bool bScene = ADragonSceneDirector::IsScenePlaying(this);
		if ((!PC || PC->bShowHud) && !bScene) { DrawFlight(P, PC, Dt); DrawStory(Dt); }
		DrawCinema(Dt);   // letterbox, subtitles, skip ring, fade: also with the HUD off (accessibility)
		if (PC && PC->Screen == 1) DrawMenu(PC);
```
- New private methods (declare in the header). Positions follow the current HUD (compass at y = 28·U); adjust by eye on the first `23a_hud` shot.
```cpp
void ADragonHUD::DrawStory(float Dt)
{
	const UDragonStoryDirector* SD = UDragonStoryDirector::Get(this);
	if (!SD || !SD->IsRunning()) return;
	const FDragonObjective& O = SD->GetObjective();
	if (!O.IsVisible()) return;
	const float W = Canvas->ClipX;
	float Y = 92.f * U;
	if (!O.Chapter.IsEmpty()) { Txt(UpperSpaced(O.Chapter.ToString()), W * 0.5f, Y, EFace::Cond, 14.f, Bronze, 0.5f); Y += 22.f * U; }
	Txt(O.Line.ToString(), W * 0.5f, Y, EFace::Title, 26.f, O.bDone ? Ember : Frost, 0.5f);
	Y += 36.f * U;
	const FText& Sub = O.Directions.IsEmpty() ? O.Sub : O.Directions;
	FString SubS = Sub.ToString();
	if (O.bHasTarget && O.Directions.IsEmpty())
		if (const ADragonPawn* P = Cast<ADragonPawn>(GetOwningPawn()))
			SubS += FString::Printf(TEXT("   ·  %.1f km"), FVector::Dist2D(P->GetPosM(), O.TargetM) / 1000.0);
	if (!SubS.IsEmpty()) Txt(SubS, W * 0.5f, Y, EFace::Body, 18.f, Mist, 0.5f);
}

void ADragonHUD::DrawCinema(float Dt)
{
	const float W = Canvas->ClipX, H = Canvas->ClipY;
	const ADragonSceneDirector* Sc = ADragonSceneDirector::Get(this);
	const bool bScene = Sc && Sc->IsPlaying();
	float Base = H * 0.86f;   // subtitle block bottom
	if (bScene)
	{
		const float Bar = 0.11f * H * Sc->GetLetterbox01();
		if (Bar > 0.5f) { Rect(0, 0, W, Bar, FLinearColor::Black); Rect(0, H - Bar, W, Bar, FLinearColor::Black); Base = H - Bar - 24.f * U; }
	}
	if (const UDragonDialogueSubsystem* D = UDragonDialogueSubsystem::Get(this))
	{
		static const FLinearColor SpeakerColours[6] = { Bronze, Plasma, FLinearColor(0.62f, 0.80f, 0.56f, 0.95f), FLinearColor(0.85f, 0.70f, 0.90f, 0.95f), Mist, FLinearColor(0.95f, 0.85f, 0.55f, 0.95f) };
		const TArray<FDragonSubtitle>& Lines = D->GetVisible();
		float Y = Base;
		for (int32 i = Lines.Num() - 1; i >= 0; --i)   // newest at the bottom
		{
			const FDragonSubtitle& L = Lines[i];
			TArray<FString> Rows; L.Text.ToString().ParseIntoArray(Rows, TEXT("\n"));
			const float RowH = 30.f * U;
			Y -= Rows.Num() * RowH + 14.f * U;
			float MaxW = 0.f;
			for (const FString& R : Rows) MaxW = FMath::Max(MaxW, (float)Measure(R, Font(EFace::Medium, 22.f * U)).X);
			const FString Who = L.Speaker.IsEmpty() ? FString() : L.Speaker.ToString() + TEXT(":  ");
			const float WhoW = Who.IsEmpty() ? 0.f : (float)Measure(Who, Font(EFace::Medium, 22.f * U)).X;
			const float BoxW = MaxW + WhoW + 24.f * U;
			Rect(W * 0.5f - BoxW * 0.5f, Y - 6.f * U, BoxW, Rows.Num() * RowH + 12.f * U, FLinearColor(0.f, 0.f, 0.f, 0.55f * L.Alpha));
			for (int32 r = 0; r < Rows.Num(); ++r)
			{
				const float X0 = W * 0.5f - BoxW * 0.5f + 12.f * U;
				if (r == 0 && !Who.IsEmpty()) Txt(Who, X0, Y + r * RowH, EFace::Medium, 22.f, WithA(SpeakerColours[FMath::Clamp(L.ColourIdx, 0, 5)], L.Alpha));
				Txt(Rows[r], X0 + WhoW, Y + r * RowH, EFace::Medium, 22.f, WithA(Frost, L.Alpha));
			}
		}
		if (const FDragonSpeakerCard* C = D->GetSpeakerCard())
		{
			const float A = FMath::Clamp(FMath::Min(C->Age / 0.3f, (C->Duration - C->Age) / 0.4f), 0.f, 1.f);
			Txt(C->Name.ToString(), W * 0.5f - 300.f * U, Y - 70.f * U, EFace::Title, 22.f, WithA(Frost, A));
			Txt(C->Role.ToString(), W * 0.5f - 300.f * U, Y - 42.f * U, EFace::Body, 15.f, WithA(Mist, A));
		}
	}
	if (bScene && Sc->ShowSkipPrompt())
	{
		const float CX = W - 70.f * U, CY = H - 60.f * U, R = 14.f * U, Fill = Sc->GetSkipHold01();
		Txt(FDragonStrings::Get(TEXT("ui.scene.skip")).ToString(), CX - 26.f * U, CY - 10.f * U, EFace::Cond, 16.f, Mist, 1.f);
		for (int32 k = 0; k < 24; ++k)
		{
			const float A0 = -HALF_PI + k / 24.f * 2.f * PI, A1 = -HALF_PI + (k + 1) / 24.f * 2.f * PI;
			Line(CX + R * FMath::Cos(A0), CY + R * FMath::Sin(A0), CX + R * FMath::Cos(A1), CY + R * FMath::Sin(A1), (k + 0.5f) / 24.f <= Fill ? Ember : Faint, 2.f * U);
		}
	}
	if (const UDragonSaveSubsystem* SS = UDragonSaveSubsystem::Get(this); SS && SS->ShouldShowSavingKnot())
		Img(TexKnot, W - 64.f * U, H - 200.f * U, 24.f * U, 24.f * U, Bronze, FVector2D(0, 0), FVector2D(1, 1), FMath::Fmod(Clock * 60.f, 360.f));
	if (bScene && Sc->GetFade01() > 0.001f) Rect(0, 0, W, H, FLinearColor(0.f, 0.f, 0.f, Sc->GetFade01()));
}
```
(`DragonHUD.cpp` also needs `#include "DragonIds.h"`.)

**K. `Install.ps1`** (≈ line 129), the rebuild-hash inputs: add `'Data\Story', 'Data\Input', 'Data\Sites'` to the list.

**L. `Source/DragonFlight/DragonFlight.Build.cs`**: no change expected (`Engine` has `USaveGame`, `USoundWaveProcedural`, `FImageUtils`; `ImageWrapper` is already a dependency). Add a module only if the build says so.

**M. Order of integration**: P1 + P5's Core + P6's Core first (`make -C Tests/Core` green), then `python3 Tools/check_includes.py` and `python3 Tools/Story/validate.py` green, then the edits above, then one `Tools/mini.sh build`, fix, then §8.2 and §8.3 on the mini.

---

## 11. Work packages

Seven packages, all parallel. Each creates only the files listed in §1.1 (and nothing else), never edits an existing file, and never runs `Tools/mini.sh build|game|shot|test` (only the integrator builds; the mini is serialized and low on disk). Every package that writes Core code runs `make -C Tests/Core` (a test that needs another package's code fails to link on its own until that package lands: that is expected; say so in the report). Every package runs `python3 Tools/check_includes.py` on its own files once P7's tool exists, or reviews against §9.2 by hand. Reports list the files written, any public signature change, what was tested and what could not be.

## 12. Risks and open points

- **Blind UE compile.** The UE-side `.cpp` files cannot be compiled here. Mitigation: the Core carries the logic and is tested; the UE side is thin; `check_includes.py`; the headers were written once by one hand.
- **`Automation RunTests` in `-game`.** If the automation controller is not loaded in a `-game` run, the `-SaveSelfTest` and `-StoryAutoplay … -StoryAutoplayQuit` fallbacks give the same verdicts as log lines.
- **Thumbnail capture.** A screenshot per save is cheap on the mini, but it hides the HUD for one frame. If that flicker is visible, M1C's Slate HUD can render the thumbnail from a scene capture instead.
- **Quit save timing.** `UGameInstance::Shutdown` may run after the world is gone; the quit save is then skipped (logged). The calm autosave and checkpoints carry progress.
- **World.json names.** Islands are mapped to ids through `WorldKeys.csv` until the bake is renamed (STORY_BIBLE §11.4). That file is exempt from the soft name grep only.
