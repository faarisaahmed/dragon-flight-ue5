# IMPL_M1C: the Slate interface — root, screens, input actions, title, hub shell, flight HUD

Status: implementation spec for ROADMAP **M1C**. It is the contract the work packages (§11) code against and the integrator follows (§10).
Inputs: `ROADMAP.md` Part A (C22, C23, C28, C31, C33, C34) and M1C; `SYS_UI.md` §0-5, §11, §12, §14; `STORY_BIBLE.md` (names); `IMPL_M1AB.md` (save, story, prompts, dialogue, markers, ids, strings).
Paths are relative to the repo root; `Public/` and `Private/` mean `Source/DragonFlight/Public|Private/`.

**The headers are written.** Every public header in §1.2 exists with full declarations and doc comments. A package implements the `.cpp` files behind them. A package may add **private** members and helpers to a header it owns; it must not change a public signature without saying so in its report, because other packages code against it. If a Slate/engine signature in a header turns out wrong for 5.8, fix it in the header you own and report it.

**Engine API checks without a build.** Any package may read the UE 5.8 engine headers on the mini (read-only, no lock):
`Tools/mini.sh cmd "grep -n 'OnFocusChanging' '/Users/Shared/Epic Games/UE_5.8/Engine/Source/Runtime/SlateCore/Public/Widgets/SWidget.h'"`.
`build`/`game`/`shot`/`test` are for agents told they may build.

---

## 0. What "done" means

| Acceptance (ROADMAP M1C) | Where it comes from |
|---|---|
| P0 spike: Slate clicks work windowed and fullscreen on the Retina mini, pad navigation works, the boot screen shows | §3.6 pointer bridge, §5.4 nav config, §8.4 boot; the human runs it (`-SkipTitle` off, F11/fullscreen) |
| `-AutoShot -AutoShotOnly=ui_ -UiFake` renders the gallery at 1920×1080, 2560×1080, 1280×800, 1280×720 @ 150 % text | §9 (FDragonUIShots + photo director edit J) |
| `-UiNavTest` writes `Saved/UiNav.txt`, every screen PASS | §9.4 (FDragonUINavTest) |
| `-Bench` flight unchanged (avg frame time within 2 %) | §5.2 parity: the pawn reads the same keys through `FDragonActions` |
| AutoShot 40-44 within the run-to-run noise (`imgdiff.py`, meanAbs ~3-19) | §2.9: scene captures exclude Slate; unattended runs never leave `None` |
| `UI:` perf line: HUD paint ≤ 0.25 ms (and ≤ 600 elements) | §7.5 |
| Slots show real M1A saves; Continue returns to the saved place | §8.6, `FDragonUIFlow::Continue` (in-place `ApplySave`) |
| Here: `make -C Tests/Core` (adds `test_bindings`, `test_hud_core`), `check_includes.py` clean, `Tools/Input/validate_bindings.py` and `Tools/UI/check_ui_strings.py` pass | §11 |
| Mini: `Automation RunTests DragonFlight.UI` PASS (Core, InputParity, Screens) | §11 |

Not in M1C: the Ink chart, fog, heat, pins, legend and minimap (SYS_UI P4: the chart is ported at parity, §8.12); codex entries (P5); photo mode (P6); hunt HUD modules (M2); the crash-report opt-in modal (needs a `DragonReport` change; dev builds keep today's behaviour); TTS; menu narration.

---

## 1. Architecture

```
   ADragonPlayerController::PlayerTick ──TickFlightKeys──►┐            FDragonActions (bindings.json + user)
   ADragonPawn::GatherInput ──Down/Pressed/Axis──► FDragonActions ◄─── FDragonInputPreprocessor (device, capture)
                                                          │                FDragonNavConfig (Slate nav)
                                                          ▼                FDragonPointerBridge (Mac fullscreen)
  ┌──────────────────────── UDragonUISubsystem (ULocalPlayerSubsystem, ticks while paused) ─────────────────────┐
  │ screen stack (Push/Pop/Replace/ResetTo) · modal · veil queue · pause rule · input mode · focus guard          │
  │ FDragonHudModelBuilder::Build ──► FUiHudFrame (once per frame, game thread) ◄── FDragonUIFake::FillHud (-UiFake)│
  │ Tune.json hot reload · UI: perf line · AutoShot shot mode · -UiNavTest                                         │
  └───────┬─────────────────────────────────────────────────────────────────────────────────────────────────────────┘
          ▼ GameViewport->AddViewportWidgetContent(Root, 10)
  SDragonUIRoot (SOverlay)
     0  SDragonHudLayer ── modules (FHudCompass, FHudInstruments, ...) ── FDragonPainter ── FSlateDrawElement
    15  scrim + SBackgroundBlur
    20  screens: SDragonBootScreen · SDragonTitleScreen · SDragonMainMenu · SDragonNewSaga · SDragonSlots ·
                 SDragonChapters · SDragonCredits · SDragonSettingsScreen · SDragonHub(+pages) · SDragonTakenCard
    40  SDragonModal          90  SDragonVeil / boot        95  notice        100  software pointer
          ▲ data on open/activate
   FDragonUIData (saves, story, world state)  ·  FDragonUIFlow (Continue, NewSaga, Load, OpenSkies, QuitToTitle: veils)
   FDragonUIStyle (tokens, fonts, motion) · UDragonUIAssets (textures, atlases) · DragonUISfx (synth UI sounds)
```

- **One map, no travel.** The title lives in `/Game/Maps/Archipelago`. Loads are in place (`UDragonSaveSubsystem::ApplySave`), under a veil.
- **The UI reads view-models, never calls into gameplay while painting.** HUD: `FUiHudFrame` built once per frame in the subsystem's tick (the pawn has ticked in `TG_PrePhysics`, the tickables after it; Slate paints after both: same frame, as IMPL_M1AB §3.3). Screens: `FDragonUIData` when they open.
- **Fallback (ROADMAP C22).** `-LegacyHud` (or `df.ui.Legacy 1` read at start-up) turns every M1C piece off: no root, no preprocessor, the controller's old key block and `ADragonHUD` run exactly as today. This is the Canvas fallback if the P0 spike fails, and the A/B reference for parity.

### 1.1 Lifetimes

| Class | Kind | Notes |
|---|---|---|
| `UDragonUISubsystem` | `ULocalPlayerSubsystem` + `FTickableGameObject` | per local player; root attached lazily once `GEngine->GameViewport` exists, re-attached if the viewport widget is re-created; `IsTickableWhenPaused` |
| `UDragonUIAssets` | `UGameInstanceSubsystem` | textures rooted by `UPROPERTY`; created before `FDragonBootVeil::Install` |
| `FDragonActions`, `FDragonPointerBridge`, `FDragonUITune`, `FDragonUISettings`, `FDragonUIStyle` | static/singleton | game thread only |
| `FDragonInputPreprocessor`, `FDragonNavConfig` | `TSharedPtr` owned by the subsystem | registered in `Initialize`, unregistered in `Deinitialize` (and the engine nav config restored) |
| `ADragonTitleCamera` | actor, spawned by `FDragonUIFlow::StageTitleWorld` | destroyed by `End()` |
| Screens, pages, modal, veil | `TSharedPtr<SWidget>` held by the subsystem | covered screens stay alive; exits play 420 ms then drop |

GC rules of IMPL_M1AB §3.2 apply. Slate widgets hold `TWeakObjectPtr` to UObjects, never raw pointers. The MoviePlayer loading screen touches no UObject after construction.

### 1.2 Files (headers written by the architect)

```
Public/Core/DragonBindingsCore.h        UE-free bindings model (P2 implements, Tests/Core/test_bindings.cpp)
Public/Core/DragonHudCore.h             UE-free context machine, manoeuvre, readouts, edge pin (P4, test_hud_core.cpp)
Public/UI/DragonUITypes.h               enums, stack types, modal/veil specs, all view-models
Public/UI/DragonUIStyle.h               FDragonUIStyle (tokens, type, spacing, motion, title) + FDragonUIFormat
Public/UI/DragonUITune.h                FDragonUITune + FDragonTuned
Public/UI/DragonUIMotion.h              easing, FDragonTween, FDragonFade, stagger, rise (header-only)
Public/UI/DragonUISettings.h            FDragonUISettings (+ enums) and FDragonSettingsApply
Public/UI/DragonUIAssets.h              UDragonUIAssets, EDragonTex, FDragonAtlasCell
Public/UI/DragonUISound.h               DragonUISfx
Public/UI/DragonInput.h                 EDragonAction/Axis, FDragonActions, FDragonInputPreprocessor, FDragonNavConfig, FDragonPointerBridge
Public/UI/DragonPainter.h               FDragonPainter
Public/UI/DragonUISubsystem.h           UDragonUISubsystem
Public/UI/SDragonUIRoot.h               SDragonUIRoot
Public/UI/DragonUIData.h                FDragonUIData
Public/UI/DragonUIFake.h                FDragonUIFake
Public/UI/DragonUIShot.h                FDragonUIShotSpec, FDragonUIShots, EDragonUICapture
Public/UI/DragonUINavTest.h             FDragonUINavTest
Public/UI/DragonUIFlow.h                FDragonUIFlow, FDragonNewSagaChoices
Public/UI/DragonTitleCamera.h           ADragonTitleCamera
Public/UI/DragonBootVeil.h              FDragonBootVeil (MoviePlayer)
Public/UI/Widgets/DragonWidgetCommon.h  DragonWidgets:: helpers
Public/UI/Widgets/SDragon{Text,Button,MenuItem,Choice,Slider,Toggle,TabBar,ActionBar,Glyph,KeyBindRow,Rule,Knot,Panel(+Leaf),SettingRow,Stepper,Meter,ScrollBox,TextField}.h
Public/UI/Hud/DragonHudModel.h          FDragonHudModelBuilder
Public/UI/Hud/DragonHudModules.h        FHudCtx, FDragonHudModule, 17 modules
Public/UI/Hud/SDragonHudLayer.h         SDragonHudLayer
Public/UI/Chart/SDragonChart.h          SDragonChart (parity port of the canvas chart)
Public/UI/Screens/SDragonScreen.h       SDragonScreen base + FDragonScreenFactory
Public/UI/Screens/SDragon{LoadingScreen,BootScreen,Veil,TitleScreen(+Wordmark),MainMenu,NewSaga,Slots,Chapters,Credits}.h
Public/UI/Screens/SDragonHub.h          SDragonHubPage + SDragonHub
Public/UI/Screens/SDragonJourneyPage.h  Journey + SDragonSkyTimePage + SDragonDragonPage
Public/UI/Screens/SDragonChartPage.h    Chart page + SDragonCodexPage
Public/UI/Screens/SDragonSettingsPage.h Settings page + SDragonSettingsScreen + SDragonRebindPanel + SDragonBrightness
Public/UI/Screens/SDragonModal.h, SDragonTakenCard.h
```

Implementation files go under `Private/UI/` mirroring the folders (`Private/UI/Widgets/SDragonButton.cpp`, `Private/UI/Hud/HudCompass.cpp`, `Private/UI/Screens/SDragonSlots.cpp`...). **Unity builds are off: every `.cpp` includes what it uses, its own header first** (check_includes rule 3).

---

## 2. Decisions

### 2.1 Screen stack

- `Push(Screen, Args)` / `Pop()` / `PopTo(Screen)` / `Replace(Screen, Args)` / `ResetTo(Screen, Args)` / `OpenHub(Tab, Page)` on `UDragonUISubsystem`. One `FDragonScreenArgs` for every screen (tab, page, saga, slots mode, step, category, from-front-end).
- Only the top screen is `Visible`; the others are `HitTestInvisible` and keep their state. Covering remembers the focused widget (`FDragonScreenEntry::LastFocus`); uncovering restores it or `GetInitialFocus()`.
- Popped/replaced screens play their exit (420 ms; Reduce Motion 120 ms fade) then leave the root (`Exiting` list). A replace runs exit and enter **together**, which is how the title's wordmark appears to slide into the main menu.
- **Modal**: `ShowModal(FDragonModalSpec)` on its own layer (Z 40), never on the stack; `CloseModal(Choice)` runs `OnChoice`. One at a time (a second replaces the first after it closes; queue of 1).
- **Veil**: `RunVeil(FDragonVeilJob)` on Z 90; queued. `Job.After` is opened (ResetTo) under the veil before it fades out.
- **Pause rule**: the top screen's `GetPausePolicy()`: `Pause` (Hub, Taken), `NoPause` (Boot, Title, MainMenu, NewSaga, Chapters, Credits: the flyover must keep flying), `Inherit` (Settings, Slots, Modal: like the screen under it). Shot mode never pauses. The subsystem calls `UGameplayStatics::SetGamePaused` only when the wanted state changes, and only un-pauses what it paused itself (`bPausedByUI`).
- **The legacy `int Screen`**: `ADragonPlayerController::SetScreen(int, bPause)` forwards to `SetLegacyScreen` (0 → `ResetTo(None)`, 1 → Hub: `MenuPage` 0 → Settings, 1 → Journey ▸ `skytime`, 2 → Settings ▸ `controls`; 2 → Hub Chart). The controller's `Screen`/`MenuPage`/`bPanelOpen` become mirrors written by the subsystem (`SyncFromUI`), so the pawn's "panel open: no mouse look, no mouse fire" rule and the controller's cursor rules keep working untouched (see `GetLegacyScreen()` doc).

### 2.2 Focus and gamepad navigation

- Slate's own focus and navigation, configured by `FDragonNavConfig` (directions from the menu bindings + left stick at 0.5, repeat 0.35 s then 0.09 s; Accept/Back from `MenuAccept`/`MenuBack`, swapped on the pad by "Confirm: Circle"; WASD off while an `SEditableText` has focus).
- Input mode with a screen up: `ADragonPlayerController::ReleasePointer` (keeps the Retina fixes: no capture, no lock, Mac cursor re-associated and centred) and then **`FInputModeUIOnly` focused on `GetFocusTarget()`** (integrator edit E3). Screens that don't want a pointer (Boot, Title A) still use UIOnly (they must receive the "any key"), with the cursor hidden; the controller's existing park rule handles the hidden cursor.
- **Focus guard** (subsystem tick): while a screen is up, if user focus is null or outside the root, it is restored to `GetFocusTarget()`.
- **Hover = focus** while the device is keyboard+mouse (`DragonWidgets::HoverFocus`), so mouse and pad always agree; one ember accent shows focus.
- Cursor: visible when the top screen `WantsPointer()` and the device is keyboard+mouse; hidden on pad. `-GamePointer`: the software arrow at Z 100 (bridge).
- Global keys inside menus: `SDragonUIRoot::OnPreviewKeyDown` (Back/Pause → `HandleBack()` else `Pop`; Chart in the hub → close if on Chart else switch; ControlsRef → Settings ▸ Controls; `Report` and dev keys fall through to the controller, which still polls them).
- Tabs: `MenuTabPrev/Next` (Q/E, LB/RB) handled by the hub/slots via `HandleMenuAction`; sub-tabs `MenuSubPrev/Next` (Z/C, LT/RT).

### 2.3 How the HUD reads game state

`FDragonHudModelBuilder::Build` fills `FUiHudFrame` once per frame (table in `DragonHudModel.h`): pawn, world subsystem + `FDragonIds` (display names, never World.json's), world state (day, discoveries, regard tier), sky, story objective and toasts, markers (projected with the local player's projection data; pinned with `DragonCore::Hud::EdgePin`), prompt bus, dialogue, scene director, save knot, report notice. Modules read only the frame and `DragonCore::Hud::Machine`'s alphas.

### 2.4 `-UiFake`

`FDragonUIFake::FillHud` runs **after** the real build (real flight numbers stay unless the scene overrides them). `FDragonUIData` returns fake slots/sagas/chapters/journey when `IsOn()`. Scenes: `calm, objective, prompt, toasts, subtitles, cutscene, aim, ground, hurt, arrival, everything` (`EUiFakeScene`). Shots freeze the fake clock (`SetFrozenTime`) so each frame is repeatable. Shipping: `IsOn()` is always false.

### 2.5 AutoShot `ui_*` shots

`FDragonUIShots::Plan` (only when `-AutoShotOnly` names a `ui_` prefix or `-UiShots` is given) → `FDragonUIShotSpec` per (base shot × resolution variant), grouped by resolution. The photo director (edit J) maps each to an `FShot` with `UiShot = i`, calls `Apply` in `Frame`, waits for `IsReady`, and captures with `Capture` instead of `RequestScreenshot(File, false, false)`.

- **Selection**: screen + args + extra screens/modal + HUD scene + fake time + device/pad family + title camera shot.
- **Resolution**: `FSystemResolution::RequestResolutionChange(W, H, Windowed)`; ready when the viewport reports that size (or 4 s: then Composite at the requested size).
- **Text scale**: the shot overrides `FDragonUISettings::TextScale` in memory (never saved) and calls `FDragonUIStyle::Invalidate`; `Finish` restores.
- **Capture with UI, offscreen** (`EDragonUICapture`): **Window** = `FScreenshotRequest::RequestScreenshot(FString(), /*bShowUI*/true, false)` with `UGameViewportClient::OnScreenshotCaptured` bound: the engine calls `FSlateApplication::TakeScreenshot(window)` which forces `PrivateDrawWindows(window)` into a readback, so Slate is in the pixels under `-RenderOffscreen`; we receive the bitmap and write the PNG (`FImageUtils::PNGCompressImageArray`). Valid only if the root painted in the last 2 frames (`WasRootPaintedRecently`) and the size matches. **Composite** = the scene grab (`RequestScreenshot(false)` + delegate) with the root drawn by `FWidgetRenderer` (UMG) into a `UTextureRenderTarget2D` at the requested size (DPI from `UUserInterfaceSettings::GetDPIScaleBasedOnSize`), read back and alpha-composited; no background blur (logged). **Auto** (default) = Window, else Composite. `-UiShotCapture=window|composite|auto`.
- Files: `Saved/Screenshots/Auto/<base>_<restag><AutoShotTag>.png` (mini.sh fetches `*_<tag>.png`). Log: `[UI] shot <name> capture=window 1920x1080 ms=41`.

### 2.6 Tune.json

`Content/UI/Tune.json`: flat `"Group.Name": number` (and `"Color.<Token>": "RRGGBB[AA]"`). `FDragonUITune::F(Key, Default)`; `FDragonTuned` caches until the file changes. Non-Shipping: re-read on mtime change, checked once a second from the subsystem tick; `DF.UiTuneReload`, `DF.UiTuneDump` (→ `Saved/UiTuneUsed.json`). Every layout number in §7.2 has a key. P1 writes the initial file with every key at its default.

### 2.7 bindings.json

- Defaults: `Data/Input/bindings.json` (schema in `DragonBindingsCore.h`; table in §5.2). `mini.sh sync` already copies `Data/Input`. Packaged builds: the builder copies it to `Content/InputData/` (edit G), staged NonUFS (edit B). `FDragonActions::DefaultsPath()` prefers `Data/Input` (as story data does).
- If the file is missing or invalid: the **built-in copy** (compiled into `DragonInput.cpp`, generated from the same table) is used and the error logged. `validate_bindings.py --check-builtin` fails if the two disagree.
- Overrides: `Saved/Input/bindings.user.json` (only actions that differ, full lists per device; `DragonCore::Bindings::Diff`). Loaded leniently (a bad entry is skipped with a warning).
- Contexts: `air`, `ground`, `menu`, `global` (= air|ground for conflicts), `dev` (same, non-Shipping). `shares` lists deliberate overlaps (Land↔Interact on R, Glance↔Interact on pad Y).

### 2.8 Parity: the old HUD becomes a debug overlay

- `ADragonHUD` stays the `HUDClass` (edit F). With Slate UI on, `DrawHUD` draws **nothing** unless `df.ui.CanvasOverlay 1` (then the old flight HUD on top of the new one, for A/B checks); under `-LegacyHud` it runs exactly as today (menus, chart, pointer, everything).
- §7.3 maps every canvas element to its module, and §8 every menu page to its new home. Nothing visible is lost: Settings page rows → Settings (Display/Controls), Weather & Time → Journey ▸ Sky & Time (Open Skies), Controls → Settings ▸ Controls (generated), the tail fin → Journey ▸ Dragon, the model credit → Credits, the chart → Hub ▸ Chart, the pointer → bridge, the report notice → `FHudNotice` + the root's notice layer, "Esc Menu / Tab Chart" and "F1 Controls" → a first-flights Tutorial prompt.
- `ADragonHUD` is deleted in M2 once the hunt HUD has moved (ROADMAP).

### 2.9 Why AutoShot 40-44 and `-Bench` cannot move

- Unattended runs (`-AutoShot`, `-Bench`) never show the title (`FDragonUIFlow::ShouldShowTitle` false): the stack stays `None`, nothing pauses, the input mode is the controller's own `CapturePointer`.
- Scene captures (`RequestScreenshot(File, false, false)`) read the viewport render target **without Slate**, so the Slate HUD cannot appear in 40-44 (which are HUD-less already: `bPanel` false).
- The pawn's key reads are the same `IsInputKeyDown`/`WasInputKeyJustPressed` calls over the same key lists (§5.2), so scripted and keyed flight are identical; `DragonFlight.UI.InputParity` asserts the table.
- The canvas HUD's work disappears and the Slate HUD's (≤ 0.25 ms) replaces it.
- The `UIScaleCurve` ini change affects only Slate layout.

---

## 3. The subsystem in detail (P1)

### 3.1 Start-up order

1. `UDragonGameInstance::Init` → `Super::Init` (subsystems incl. `UDragonUIAssets`) → `FDragonBootVeil::Install(this)` (edit D).
2. Local player created → `UDragonUISubsystem::Initialize`: `FDragonUISettings::Load`, `FDragonUITune::Reload`, `FDragonActions::Get().Load()`, register the preprocessor (index 0) and the nav config, `FDragonSettingsApply::Apply(All)`. Under `-LegacyHud` it returns before any of this (`IsSlateUI()` false).
3. `ADragonGameMode::StartPlay` (last lines, edit C1) → `GI->OnWorldStarted` → `UI->OnWorldStarted(World)`: attach root + HUD layer, `FDragonUIFlow::Begin`.
4. `Begin`: `ShouldShowTitle()` false → stay `None` (fly). True → `Push(Boot)`; the boot screen waits for the world, stops the MoviePlayer, stages the title world, `Replace(Title)`.

### 3.2 Tick (real time, also paused)

Order: tune hot reload (1 Hz) → pointer bridge → exits → focus guard → `Builder.Build` (+ fake) into `Frame` → HUD layer cover (Hall screens fade the HUD) → UI toasts age → nav test → shot bookkeeping → perf line every 10 s:
`UI: hud paint avg 0.11 ms max 0.24 ms, elements max 212, screens 2 (Hub), device pad`.

### 3.3 `TickFlightKeys` (called by the controller when flying)

| Action | Effect |
|---|---|
| Pause | `OpenHub(Journey)`; ignored while a scene plays (Esc belongs to the skip; `ADragonSceneDirector::IsScenePlaying`) |
| Chart | `OpenHub(Chart)` |
| Saga | `OpenHub(Saga)` in Saga mode; nothing in Open Skies |
| SkyTime | `OpenHub(Journey, "skytime")` when `AreDevKeysAllowed`-style rule says Open Skies; nothing in Saga |
| ControlsRef | `OpenHub(Settings, "controls")` |
| HudCycle | `CycleHudMode()` |
| Glance | `Glance()` |
| Photo | nothing in M1C (logs once) |

Dev keys F2-F5 and F8 stay in the controller, gated by `FDragonUIFlow::AreDevKeysAllowed` (edit C4). Focus loss → `OnFocusLost()` (Hub at Journey only if `IsFlying()`).

### 3.4 Debug console (non-Shipping)

`DF.UiPush <screen> [tab|page]`, `DF.UiPop`, `DF.UiReset`, `DF.UiFake <scene>|off`, `DF.UiTaken`, `DF.UiModal <name>`, `DF.UiTuneReload`, `DF.UiTuneDump`, `DF.UiDevice kbm|pad|ps`, `DF.UiTextScale <0.8-1.5>`, `df.ui.CanvasOverlay 0|1`, `-UiTrace` (focus changes + bridge clicks to `Saved/UiTrace.txt`).

---

## 4. Style tokens

**Colour values are sRGB** (see `DragonUIStyle.h`; changed in UI polish round 1): `Token()` decodes the SYS_UI §1.3 hex through `FColor`, so Slate shows exactly the spec's colours. The first pass read the digits as linear to match the canvas HUD, which lifted Glass to slate and Vellum to near-white; the HUD was retuned to sRGB (Mist alpha 0.90, Faint 0.52, Glass `0A0E13` @ 0.90, Night `05080C`).

### 4.1 Colour

| Token | Value | Use |
|---|---|---|
| Night | `05080C` | full-screen backgrounds, veil |
| Glass | `0A0E13` @ 0.90 (0.94 when Low quality has no blur) | panels |
| Scrim | `000306` @ 0.62 | dim behind the hub |
| Frost | `EDF2F5` @ 0.96 | primary text, numerals |
| Mist | `B8C4CC` @ 0.90 | secondary text |
| Faint | `B8C4CC` @ 0.52 | tertiary, hints (≥ 15 px only) |
| Bronze | `CCA36B` @ 0.95 | structure, rules, selected |
| BronzeDim | `CCA36B` @ 0.45 | hairlines |
| Ember | `FF9A4D` | focus, objective, waypoint (one dominant per screen) |
| Plasma | `8FB3FF` | the spark's charges and aim |
| Amber | `F0B44A` | suspicion; GROUND < 20 m |
| Madder | `D9503A` | danger, spent, blocked |
| Rope | `C9B48A` | bind |
| Moss | `9CC48A` | success, done, mending |
| Woad | `5D86B8` | discovery, new-content dots |
| Vellum / VellumShade | `E8DCC2` / `D6C6A3` | codex page / edge |
| Ink / InkFaded | `2A2219` / `5B4C3B` | codex text |
| WoadInk / MadderInk | `2F4E73` / `9C3B2A` | codex headings / warnings |
| OchreWash | `C79A4A` @ 0.5 | highlights |
| Verdigris | `4F8A7A` | water on the Ink chart (later) |
| Shadow | `000000` @ 0.45 | text outline / shadow |
| Hairline | `FFFFFF` @ 0.10 | neutral rules |

Colour-blind remaps (Amber / Madder / Moss): Protan & Deutan `FFD84F` / `FF4FD8` / `4FB3FF`; Tritan `FF9AB0` / `E0302A` / `7FE0A0`. High contrast: Faint → `B8C4CC` @ 0.62, Mist @ 0.9, Glass @ 0.94, HUD outline 2 px. Speaker colours (6): Bronze, Plasma, `9ECC8F`, `D9B3E6`, Mist, `F2D98C` (today's set).

### 4.2 Type (1080-reference px; Slate pt = px × 0.75; × text scale)

| Style | Face | px | Tracking | Line | Case | Use |
|---|---|---|---|---|---|---|
| Display | Marcellus SC | 72 | 60 | 1.0 | | wordmark |
| Banner | Marcellus SC | 54 | 40 | 1.0 | | region arrival, chapter card, veil, TAKEN |
| H1 | Marcellus SC | 40 | 30 | 1.1 | | screen titles |
| H2 | Marcellus SC | 28 | 20 | 1.15 | | panel titles, objective line |
| H3 | Marcellus SC | 20 | 40 | 1.2 | | tabs, list headers |
| MenuItem | Marcellus SC | 20 | 120 | 1.2 | UPPER | main menu, Journey |
| Eyebrow | Barlow Cond SemiBold | 14 | 240 | 1.2 | UPPER | section labels |
| Body | Barlow Regular | 18 | 0 | 1.35 | | copy |
| BodyStrong | Barlow Medium | 18 | 0 | 1.35 | | buttons, prompts (HUD pill 19) |
| Small | Barlow Regular | 15 | 10 | 1.3 | | hints, metadata |
| Micro | Barlow Cond Medium | 13 | 120 | 1.2 | UPPER | MPH, ALT (the floor) |
| NumeralXL | Barlow Cond SemiBold | 64 | 0 | 1.0 | | speed |
| Numeral | Barlow Cond SemiBold | 24 (19-30) | 0 | 1.0 | | altitude, clock |
| Prose | EB Garamond | 21 | 0 | 1.45 | | saga text, ≤ 68 chars/line |
| ProseItalic | EB Garamond Italic | 21 | 0 | 1.45 | | quotes, loading lines |
| Subtitle | EB Garamond Medium | 30 (26/30/36/44) | 0 | 1.3 | | subtitles |

Composite fonts: every face falls back to EB Garamond (Latin Extended: ð, ǫ, Þ, á); U+16A0-16FF → Noto Sans Runic. Missing EB Garamond → fallback Barlow (logged once); `FDragonIds::UseAscii` still exists for the worst case. HUD numerals ignore the text scale (they are instruments).

### 4.3 Spacing

Hair 1 · XXS 4 · XS 8 · S 12 · M 16 · L 24 · XL 32 · XXL 48 · Gutter 64 (× safe area) · RowH 52 · ListRowH 44. Safe area: 64 px sides, 44 px top/bottom × the setting. Ultrawide "16:9" clamps the HUD to a centred 16:9 box.

### 4.4 Motion

| Token | ms | Use |
|---|---|---|
| Micro | 120 | hover, focus tint, toggle |
| Small | 200 | press, list item in, rise |
| Panel | 280 | tab/step swap (crossfade + 12 px slide), knot turn |
| Screen | 420 | push/pop (fade + 0.98→1 scale) |
| HudIn / HudOut | 180 / 900 | context fade |
| BannerIn / BannerOut | 600 / 1200 | region and chapter cards |
| InkDraw | 360 | rules draw from the knot (knot leads 60 ms) |
| Stagger | 40 | per list item, cap 8 |

Ease out: `1-(1-t)^4` (≈ cubic-bezier .2,.8,.2,1); exits ease-in quad. No bounce, no overshoot, scale ≤ 1.04, spin ≤ 1 turn / 6 s. Breathe 2.4 s. Reduce Motion: every slide/scale/rise/draw → 120 ms crossfade; breathing/pulsing static; colour changes stay.

### 4.5 UI sounds (`DragonUISfx`, P8)

Focus, Accept, Back, Tab, MapOpen, Toast, Discovery, Saved, Deny, Step: recipes in `DragonUISound.h`. 2D, `bIsUISound`, stopped by `FTSTicker` (world timers don't run paused). Volume = UI × Master. Same preset at most once per 40 ms.

---

## 5. Input

### 5.1 Actions and the pawn

`EDragonAction` (`DragonInput.h`) lists every action; `FDragonActions::Down/Pressed/Released(PC, Action, Devices)` and `Axis(PC, Axis)`. `EDragonDevices` filters reproduce the pawn's special cases exactly (panel open: keyboard and pad only; fire-pressed: keyboard+mouse only; boom: pad held vs wheel pressed).

### 5.2 Default table (= parity with `DragonPawn.cpp` GatherInput and the controller)

| id | group | contexts | kbm | pad | flags |
|---|---|---|---|---|---|
| Faster | flight | air, ground | W | | |
| Slower | flight | air, ground | S | | |
| TurnLeft | flight | air, ground | A | | |
| TurnRight | flight | air, ground | D | | |
| Climb | flight | air, ground | SpaceBar | | hold |
| Sink | flight | air | LeftControl, C, K | | hold |
| Sprint | flight | air, ground | LeftShift, RightShift | | hold |
| Burst | flight | air, ground | F, J, B | Gamepad_FaceButton_Bottom | hold |
| StrafeLeft | flight | air, ground | Z, O | Gamepad_FaceButton_Left | |
| StrafeRight | flight | air, ground | X, P | Gamepad_FaceButton_Right | |
| KnifeLeft | flight | air, ground | Q, L | Gamepad_LeftShoulder | |
| KnifeRight | flight | air, ground | E, Semicolon | Gamepad_RightShoulder | |
| Land | flight | air, ground | I, R | | hold; shares Interact |
| Fire | flight | air, ground | One, U, LeftMouseButton | Gamepad_RightTrigger | |
| Aim | camera | air, ground | RightMouseButton, Two | | hold |
| FaceCamera | camera | air, ground | G, H | Gamepad_DPad_Up | |
| Recentre | camera | air, ground | V, MiddleMouseButton | Gamepad_DPad_Down, Gamepad_RightThumbstick | |
| BoomIn | camera | air, ground | MouseScrollUp | Gamepad_DPad_Left | |
| BoomOut | camera | air, ground | MouseScrollDown | Gamepad_DPad_Right | |
| CruiseReset | flight | air | | Gamepad_LeftThumbstick | |
| Interact | verbs | ground | R | Gamepad_FaceButton_Top | hold; shares Land, Glance |
| Crouch | verbs | ground | C | | hold |
| Huff | verbs | air, ground | Three | | |
| TailSweep | verbs | ground | Four | | |
| Sense | verbs | air, ground | Y | | hold |
| Glance | global | global | LeftAlt | Gamepad_FaceButton_Top | shares Interact |
| Pause | global | global | Escape | Gamepad_Special_Right | protected |
| Chart | global | global | Tab, M | Gamepad_Special_Left | protected |
| Saga | global | global | N | | |
| SkyTime | global | global | T | | |
| ControlsRef | global | global | F1, Slash | | |
| Photo | global | global | F7 | | |
| HudCycle | global | global | F6 | | |
| Report | global | global | F8 | | |
| DevQuality / DevTime / DevWeather / DevRes | dev | dev | F2 / F3 / F4 / F5 | | rebind false |
| MenuAccept | menu | menu | Enter, SpaceBar | Gamepad_FaceButton_Bottom | protected, rebind false |
| MenuBack | menu | menu | Escape, BackSpace | Gamepad_FaceButton_Right | protected, rebind false |
| MenuTabPrev / MenuTabNext | menu | menu | Q / E | Gamepad_LeftShoulder / Gamepad_RightShoulder | |
| MenuSubPrev / MenuSubNext | menu | menu | Z / C | Gamepad_LeftTrigger / Gamepad_RightTrigger | |
| MenuSecondary / MenuTertiary | menu | menu | X / F | Gamepad_FaceButton_Left / Gamepad_FaceButton_Top | |
| MenuUp/Down/Left/Right | menu | menu | W,Up / S,Down / A,Left / D,Right | Gamepad_DPad_Up/Down/Left/Right | rebind false |

Axes: MoveY `Gamepad_LeftY`, TurnX `Gamepad_LeftX`, LookX `Gamepad_RightX`, LookY `Gamepad_RightY`, TriggerR `Gamepad_RightTriggerAxis`, TriggerL `Gamepad_LeftTriggerAxis` (southpaw swaps the sticks).

Label keys: `ui.act.<id lower>` in `Content/UI/Strings/UI/input.csv`. **UI text never says "plasma"** (STORY_BIBLE §11.1): Fire is "Spark", Burst "Flat out".

### 5.3 Device detection and glyphs

`FDragonInputPreprocessor`: pad if analog > 0.35 or a pad button; KBM if a key, a click or > 4 px travel; 100 ms hysteresis; `OnDeviceChanged`. Pad family: the Button-prompts setting when pinned, else `UInputDeviceSubsystem::GetMostRecentlyUsedHardwareDevice` (`HardwareDeviceIdentifier` containing "DualSense", "DualShock", "PS4", "PS5" → PlayStation), else Xbox. Glyphs: `Glyphs.png/json` (§9.6); keyboard keys are blank caps with the label drawn live (`FDragonActions::KeyLabel`).

### 5.4 Nav config and the pointer bridge

As documented in `DragonInput.h`. The bridge's modes: Off (windowed), OsFullscreen (Mac fullscreen viewport; `ADragonPlayerController::GetOsPointer` → window client pixels → Slate screen space, injected moves and deduped button edges), GamePointer (`-GamePointer`: raw deltas move a software arrow). `-PointerBridge=on|off` overrides. `-UiTrace` logs injected clicks with both positions.

---

## 6. Settings (P7 builds the page; P1 owns the struct)

### 6.1 Rows (SYS_UI §4.2, all of them)

| Category | Rows (control) |
|---|---|
| Gameplay | The Hunt (Choice: Gentle/Watchful/Relentless/Custom) · Sight/Aim/Grip/Pursuit (Sliders 0.5-1.5, Custom only) · Guidance (Marked/Told) · Snare struggle (Alternate/Hold-assist/Auto) · Landing assist (Toggle) · Aim assist (Off/Light/Strong) · Camera auto-trail delay (0.3-3 s) · Camera distance (70-140 %) · Units (MPH & metres / Metric / Imperial) · Clock (24 h / 12 h) |
| HUD | HUD mode (Contextual/Full/Minimal/Off) · per element (Compass, Objective, Instruments, Condition, Prompts, Reticle, Stamina, Markers): Auto/Always/Never · Minimap (Off, greyed: arrives with the chart) · Hunter vision cones · Reticle (Aim only/Always/Dot) · UI scale (80-150 %) · HUD safe area (85-100 %) · Ultrawide HUD (Full width / 16:9) |
| Display | Quality preset (Low…Cinematic) · Render resolution (Auto/720p/900p/1080p/1440p/Native, with today's "Now rendering at …" line) · Fullscreen (Toggle) · Frame limit (Auto pacer/30/60/120/Off) · VSync · Field of view (70-110) · Motion blur · Camera shake · Film grain · Brightness… (sub-page) |
| Audio | Master · Music · Effects · World · Voices · UI (0-100 %) · Dynamic range (Wide/Night) · Mono · Sound captions |
| Controls | device tabs · Mouse sensitivity (0.25-3×, today's) · Invert vertical look (mouse, today's) · Invert Y (pad) · Stick dead zone inner/outer · Climb on R2 · Take-off trigger point · Double-tap window · Toggle/Hold for Land, Aim, Sprint, Interact · Vibration · Button prompts (Auto/Keyboard/Xbox/PlayStation) · Confirm button (Cross/Circle) · Southpaw · the rebinding table · the controls reference |
| Accessibility | Subtitles · size (S/M/L/XL) · background (0-100 %) · speaker names · speaker colours · direction arrows · ambient chatter (Off/Near only/All) · Colour-blind mode · High-contrast HUD · Reduce motion · Reduce flashes · Hold → Toggle (all) · Slow time on snare (Off/50 %) · Text scale (80-150 %) |
| Data & privacy | Send crash reports (Off; Shipping only) · F8 reports (Off; Shipping only) · Credits (opens Credits) |

Every row has a description (`ui.set.<row>.desc`), shown at the bottom of the pane while focused.

### 6.2 What applies in M1C

Applies now: quality, render resolution, fullscreen, frame limit (Auto pacer = today's `TickPacer`), vsync, motion blur (`r.MotionBlur.Amount`), brightness (exposure bias), master and UI volume, mouse sensitivity/invert (through the controller), climb on R2 (`ADragonPawn::bPadClimbInvert`), UI scale (`ApplicationScale`), text scale, colour-blind, high contrast, reduce motion, HUD mode/elements/reticle/safe area/ultrawide, units, clock, subtitles (all rows), prompt style, confirm button, southpaw, bindings. Stored for later systems (shown normally): difficulty/hunt sliders, guidance, struggle, landing/aim assist, camera trail/distance, FOV, camera shake, film grain, vision cones, music/effects/world/voices volume, dynamic range, mono, captions, toggles for holds, vibration, dead zones (the pawn keeps its 0.10 shape until M2 reads them), snare slow time, crash/F8 (dev builds keep today's behaviour).

---

## 7. Flight HUD (P4)

### 7.1 Modules and order

Bands → Markers → Reticle → Stamina → Compass → Region → Clock → Objective → Instruments → Condition → Toasts → Banners → Prompts → Subtitles → Letterbox → SaveKnot → Notice. Declarations and behaviour: `DragonHudModules.h`.

### 7.2 Layout at 1920×1080 (local units; every number is a Tune.json key)

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ Varðey                       W ·|· NW ·|·· N ··|·· NE ·|· E      ◇ 2.4 km     06:40      │
│ ─────◆ overhead              ═════════════◆═════════════  (640)              Fair       │
│                                       014                                   Day 6      │
│                         ── CHAPTER III · STRAIGHT LINES ──                             │
│                          Follow the smoke to the shore                   ┌ toast ──────┐│
│                       the cookfires along the bay   ·  2.4 km            │ ◆ Discovered ││
│                                                                          │ Sample Falls ││
│        (world: objective ring · pins)                                    └──────────────┘│
│                                         ·  (reticle when aiming)                       │
│                                     ‿‿‿‿‿‿  stamina arc                                 │
│                               ┌ prompt pill ───────────────┐                           │
│                               │ ◆ Hold [R] Land            │                           │
│                               └────────────────────────────┘                           │
│                  MÓR: "Did you see that, over the water?"  (subtitle, 2 lines max)      │
│  ✦ ◆◆◆◆◆◇  GLIDE                                                      VIGOUR ▮▮▮▮▮▮▮▯ │
│  │ 142 MPH                                                                               │
│  │ ALT 420 m   GROUND 88 m                                                    ◌ SAVING  │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

| Element | Tune keys (defaults) |
|---|---|
| Bands | `Hud.BandTopH` 240, `Hud.BandTopA` 0.55, `Hud.BandTopExp` 1.5 (round 1), `Hud.BandBotH` 200, `Hud.BandBotA` 0.36 |
| Region | `Region.X` 64 (+safe; round 1), `Region.Y` 34, `Region.Px` 26, `Region.RuleW` 150, `Region.SubPx` 15 |
| Compass | `Compass.Y` 28, `Compass.SpanPx` 640, `Compass.RangeDeg` 110, `Compass.CardPx` 27, `Compass.InterPx` 17, `Compass.HeadingY` 52, `Compass.MarkerY` 8, `Compass.MarkerPx` 14, `Compass.WindMinMS` 6 |
| Clock | `Clock.Y` 30, `Clock.Px` 30, `Clock.WeatherPx` 18 |
| Objective | `Objective.Y` 112, `Objective.MaxW` 820, `Objective.FullS` 8, `Objective.DoneHoldS` 1.4 |
| Markers | `Markers.RingPx` 24, `Markers.PinPx` 14, `Markers.SideInset` 64, `Markers.TopBottomInset` 150, `Markers.MaxM` 1500 |
| Instruments | `Instr.X` 64 (round 1), `Instr.BaseY` 1036, `Instr.H` 150, `Instr.SpeedPx` 64, `Instr.DiamondR` 5, `Instr.DiamondGap` 17 |
| Stamina | `Stamina.Y` 0.585 (×H), `Stamina.W` 160, `Stamina.ArcDeg` 140, `Stamina.Thick` 3, `Stamina.HideAfterS` 1.2 |
| Reticle | `Reticle.R` 18, `Reticle.TickR` 26 |
| Prompts | `Prompt.Y` 0.74 (×H), `Prompt.Px` 19, `Prompt.PadX` 18, `Prompt.CapGap` 22, `Prompt.SecondaryScale` 0.7 |
| Toasts | `Toast.X` 1520 (from the left at 1920; right-anchored), `Toast.Y` 230, `Toast.W` 336, `Toast.Max` 3, `Toast.SlidePx` 24 |
| Subtitles | `Subs.BottomY` 0.905 (×H), `Subs.MaxW` 1000, `Subs.Pad` 12, `Subs.Radius` 4 |
| Condition | `Cond.X` 1856 (right edge), `Cond.Y` 1036, `Cond.BarW` 220 |
| Banners | `Banner.Y` 0.20 (×H), `Banner.Px` 54, `Banner.RuleW` 520, `Banner.HoldS` 3.2 |
| Letterbox | `Letterbox.H` 0.11 (×H), skip ring `Skip.R` 14 |
| SaveKnot | `Save.Px` 24, `Save.Y` 880 |

### 7.3 Parity map (canvas → module)

| `ADragonHUD` today | Now |
|---|---|
| top/bottom gradient bands | FHudBands (same alphas, one gradient each) |
| island name + rule + diamond + "Overhead"/"X · n km" (World.json names) | FHudRegion (Places.csv display names; tell line in Saga) |
| arrival banner (5.5 s) | FHudBanners (600/3200/1200, gloss, "DISCOVERED" on first visit) |
| compass (rule, ticks, N/E/S/W, NE…, heading) | FHudCompass (+ markers, carets, wind) |
| clock + weather + "Esc Menu Tab Chart" | FHudClock + the first-flights Tutorial prompt |
| stem, knot, 6 diamonds, mode, MPH, ALT/GROUND | FHudInstruments (+ recharge fill, flat-out tint, Amber GROUND) |
| health line < 99.5 | FHudCondition (vigour = health/100, ghost bar) |
| aim ring + dot | FHudReticle (+ charge ticks) |
| prompt pill (bus primary) | FHudPrompts (+ glyphs, hold hairline, blocked state, secondary) |
| "F1 Controls" first 40 s | the Tutorial prompt `ui.hud.tutorial.keys` ("[Esc] Journey   [Tab] Chart   [F1] Controls") for the first 40 s of the first 3 flights |
| DrawStory (eyebrow, line, sub/directions + km) | FHudObjective (+ collapse, completion, distance pill, Told) |
| DrawCinema letterbox, subtitles, speaker card, skip ring, saving knot, fade | FHudLetterbox, FHudSubtitles, FHudSaveKnot |
| report notice | FHudNotice (+ root notice layer over menus) |
| menu (Settings / Weather & Time / Controls) | Settings, Journey ▸ Sky & Time, Settings ▸ Controls |
| chart | Hub ▸ Chart (SDragonChart) |
| software pointer (`-GamePointer`) | root Z 100 via the bridge |

### 7.4 Context machine

`DragonCore::Hud::Machine` implements SYS_UI §5.2's table (Cutscene > Bound > Hunted > NearPeople > Aiming > Manoeuvring > Grounded > Objective > Calm) with M2-only inputs false. Rules: condition not drawn when nominal; instruments always drawn while charges < 6 or recharging; Full raises every target to 0.85; Minimal caps compass/objective/instruments at their context value with calm 0; Off keeps Prompts, Subtitles (and the letterbox). `PC->bShowHud == false` (the photo director's switch) hides everything but Letterbox/Subtitles, like today's DrawHUD.

### 7.5 Perf

`SDragonHudLayer::OnPaint` measures itself; budget 0.25 ms and 600 elements in `everything`. Cache measured strings per frame where a module draws the same text twice (outline + fill is one element with `FFontOutlineSettings`). Readouts update at 10 Hz (fewer text re-measures).

---

## 8. Screens (ASCII from SYS_UI; numbers are Tune.json keys `Screen.*`)

### 8.1 Boot (MoviePlayer + in-game twin)
```
┌──────────────────────────────────────────────────────────────────────────┐
│                     (knot, 64 px, weaving: stroke reveal loop 2.4 s)      │
│                "Sample proverb line in italic garamond,                  │
│                 two lines at most."           (ProseItalic 24, Mist)     │
│   ─────────                                                ─────────     │
│   Tip: Double-tap a wing key to roll clear of a thrown net. (Small Faint)│
└──────────────────────────────────────────────────────────────────────────┘
```
### 8.2 Veil
Night, 450 ms in; work; wait (0.8-20 s); region name (Banner) + gloss + rule + proverb; 700 ms out.

### 8.3 Title A / main menu (B)
```
┌──────────────────────────────────────────────────────────────────────────┐
│                             GESTR      (Display 72: FDragonUIStyle::GameTitle)
│                       ══════════════◆══════════════  (rule ink-draw)     │
│                     a saga of the Brimeyjar  (Eyebrow, Mist)             │
│                     Press any key   (BodyStrong 18, breathe 2.4 s)       │
└──────────────────────────────────────────────────────────────────────────┘
┌──────────────────────────────────────────────────────────────────────────┐
│  GESTR                                                                   │
│  ════════◆════════                                                       │
│  ◆ CONTINUE                                    (live flyover continues)  │
│    Chapter III · Straight Lines  ·  Varðey                               │
│    Day 6 · 7 h 12 m played · saved 2 h ago                               │
│    NEW SAGA / LOAD / CHAPTERS / OPEN SKIES / SETTINGS / CREDITS / QUIT   │
│  build 64aabd5                              [A] Select   [B] Back        │
└──────────────────────────────────────────────────────────────────────────┘
 left 46 % scrim (0.78 → 0); items MenuItem 20, row 52, x 96, first y 380; attract after 90 s idle.
```
**The title string lives in one place**: `Content/UI/Strings/DragonUI.csv` row `story.title` (today "Gestr"; ROADMAP Q3 open). Code reads `FDragonUIStyle::GameTitle()` only. Optional `Content/UI/Wordmark.png` replaces the drawn wordmark if the user ever supplies one.

### 8.4 New Saga, 8.5 Slots, 8.6 Chapters, 8.7 Credits
Layouts in the headers (`SDragonNewSaga.h`, `SDragonSlots.h`, `SDragonChapters.h`, `SDragonCredits.h`), lifted from SYS_UI §3.4-3.8.

### 8.8 Hub, 8.9 Journey (+ Sky & Time, Dragon), 8.10 Settings, 8.11 Modal, 8.12 Chart, 8.13 Codex tabs, 8.14 Taken
Layouts in `SDragonHub.h`, `SDragonJourneyPage.h`, `SDragonSettingsPage.h`, `SDragonModal.h`, `SDragonChart.h`, `SDragonChartPage.h`, `SDragonTakenCard.h`.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│ [LB]  JOURNEY  CHART  SAGA  HOARD  FOLK  WILDLIFE  LORE  SETTINGS  [RB]  Day 6 · 18:20 │
│ ─────────────────◆──────────────────────────────────────────────────────────────── │
│ ┌───────────────────────────────┬──────────────────────────────────────────────┐   │
│ │ ◆ RESUME                      │  CHAPTER III · STRAIGHT LINES                 │   │
│ │   SAVE                        │  Follow the smoke to the shore                │   │
│ │   LOAD                        │  The cookfires along the bay.                 │   │
│ │   RESTART FROM CHECKPOINT     │  ─────────────                                │   │
│ │   SKY & TIME *                │  CONDITION   Vigour ▮▮▮▮▮▮▮▮▯▯                 │   │
│ │   DRAGON                      │  ─────────────                                │   │
│ │   QUIT TO TITLE               │  THIS SAGA   Day 6 · 7 h 12 m · charted 38 %   │   │
│ │   QUIT TO DESKTOP             │                                               │   │
│ └───────────────────────────────┴──────────────────────────────────────────────┘   │
│ ────────────────────────────────────────────────────────────────────────────────── │
│ [A] Select  [B] Resume                                                             │
└──────────────────────────────────────────────────────────────────────────────────┘
```

Copy rules: player-facing strings use the story names (Brimeyjar, Varðey, Tíund/the Tithe, spark); no "plasma", "bola", "dart", "springald", "ballista", "Night Fury" (checked by `Tools/UI/check_ui_strings.py`).

---

## 9. Verification

### 9.1 Shot list (`FDragonUIShots::Plan`)

| Base | Screen / state | HUD scene | Notes |
|---|---|---|---|
| ui_boot | Boot held | — | in-game twin of the MoviePlayer veil |
| ui_veil | Veil held at its card over flight | — | |
| ui_title_a | Title stage A | — | title camera shot 0 (wide crane) |
| ui_title_b | MainMenu, Continue focused | — | title camera shot 2 (water chase) |
| ui_newsaga_1..4 | NewSaga step 1..4 | step 3 previews `objective` | flyover |
| ui_slots | Slots (Load), saga 1, row 2 focused | — | fake rows + thumbnail |
| ui_chapters | Chapters, card III focused | — | fake: I-III reached, IV-XI locked |
| ui_credits | Credits at scroll 900 | — | |
| ui_settings_front | Settings screen (front end), Gameplay | — | |
| ui_journey | Hub ▸ Journey (Saga) | — | |
| ui_journey_skies | Hub ▸ Journey (Open Skies) | — | |
| ui_skytime | Journey ▸ Sky & Time | — | |
| ui_dragon | Journey ▸ Dragon | — | |
| ui_chart | Hub ▸ Chart | — | |
| ui_codex | Hub ▸ Saga | — | |
| ui_settings_{gameplay,hud,display,audio,controls,access,data} | Hub ▸ Settings ▸ category | — | controls: KBM tab |
| ui_rebind | Settings ▸ Controls, capture overlay | — | |
| ui_modal | Hub + "quit to title" modal | — | |
| ui_taken | Taken card | — | |
| ui_hud_{calm,objective,prompt,toasts,subs,cutscene,aim,ground,hurt,arrival,full} | flying | that scene | chase view, 17 h |
| ui_hud_pad | flying, pad glyphs (Xbox) | prompt | |
| ui_hud_ps | flying, pad glyphs (PlayStation) | prompt | |

Resolution variants (`-UiShotRes`, default all): `1080` 1920×1080 · `uw` 2560×1080 · `1610` 1280×800 · `720t150` 1280×720 at 150 % text. ≈ 45 bases × 4 = 180 PNGs: run with `DF_MAXSEC=2400`, or one variant at a time (`-UiShotRes=1920x1080`). Base pose for HUD and hub shots: the `23_*` chase pose at 17 h (scatter settles once).

### 9.2 Legacy shots

`23_panel`, `23a_hud`, `23b_menu0..2`, `23c_chart`, `scene_test_*`, `60_spot_*`: every shot with `bPanel` now captures **with UI** through `FDragonUIShots::Capture` (Auto), so the HUD and menus still appear in them (edit J4). `23b_menuN` open Settings / Sky & Time / Controls through the legacy shim. 40-44 and every other HUD-less shot are untouched.

### 9.3 Judging regressions

`python3 Tools/imgdiff.py A B` on 40-44 (`-AutoShotOnly=40+41+42+43+44`) before/after: must stay in the run-to-run band (meanAbs ~3-19). UI shots have no baseline in M1C; from M1C on they are the baseline.

### 9.4 `-UiNavTest`

`FDragonUINavTest` (plan and asserts in its header) → `Saved/UiNav.txt`, `[UI] nav …` lines, `UiNav: PASS n/n`. Runs with `-UiFake` data, quits when done.

### 9.5 Tests

- `Tests/Core/test_bindings.cpp`: parse the real `Data/Input/bindings.json` (via `DF_REPO_ROOT`), the old GatherInput key lists as a parity table, overrides/diff round-trip, conflicts (Land/Interact allowed, a fake clash caught), protected rules.
- `Tests/Core/test_hud_core.cpp`: the §5.2 table per context and mode, fade timings, manoeuvre triggers, readout rate limit, edge pin on all four sides and behind.
- UE: `DragonFlight.UI.Core` (style tokens, tune reload, stack push/pop/replace/modal, pause rule, legacy shim mapping), `DragonFlight.UI.InputParity` (the same parity table against `FDragonActions` with FKeys), `DragonFlight.UI.Screens` (every screen from the factory under `-UiFake`: constructs, has initial focus, exits cleanly).

### 9.6 Art and data (`Tools/WorldBake/ui_art_m1c.py`, P8)

New script beside `ui_art.py` (which it imports for `zweave`/`trefoil`/`save`), white on transparent, 4× supersampled like the knot:

| File | Size | Content |
|---|---|---|
| `Glyphs.png` + `.json` | 1024×512, 64 px cells | blank keycaps 1u/1.5u/2u/space (+ label rects), mouse (LMB, RMB, MMB, wheel up/down, move), Xbox-style (A/B/X/Y letters in circles, LB/RB, LT/RT, LS/RS + click, View, Menu, D-pad ×4), PlayStation-style (cross/circle/square/triangle outlines, L1/R1/L2/R2, L3/R3, Create, Options, touchpad), modifiers (hold ring, ×2, ◄►). Generic shapes, **no logos** |
| `Icons.png` + `.json` | 1024×1024, 64 px | names in `DragonUIAssets.h` (markers, codex Pictish shapes: crescent and V-rod, double disc; injuries; eye states; lock chain; check knot; chevron; carets; 6 sigils). **No weapon, bola or dart icons** |
| `RopeEdge.png` | 1024² | rope vignette, laid three-strand twist round the frame |
| `Keyhole.png` | 300×420 | Gotland picture-stone silhouette mask |
| `Beast.png` | 2048×256 | Urnes-style ribbon beast, one long S with an interlaced tail |
| `KnotDraw.png` | 2048×256 | 8 frames of the triquetra drawn on stroke by stroke |

Atlas JSON: `{ "cell": 64, "size": [W, H], "cells": { "<name>": [col, row, wCells, hCells] }, "labels": { "<keycap>": [x0, y0, x1, y1] } }` (label rects in cap pixels).

Fonts: `Content/UI/Fonts/EBGaramond-Regular.ttf`, `-Italic.ttf`, `-Medium.ttf` (static instances), `NotoSansRunic-Regular.ttf`, `OFL-EBGaramond.txt`, `OFL-NotoSansRunic.txt`, and `Content/UI/Fonts/FONTS.md` (source URL, version, licence, SHA-256 of every TTF incl. the existing Barlow/Marcellus). Downloads go to a **new empty directory** first; `file`/magic-byte check (`00010000` or `true`), PIL opens each, then copy. Credits: `Content/UI/Credits.json`.

Strings: each package writes `Content/UI/Strings/UI/<area>.csv` (`id,text,notes`, UTF-8) with its own key prefix (§11). The loader picks up every CSV there (edit H). Existing `DragonUI.csv` keys stay where they are.

---

## 10. Integrator: edits to existing files

Do these after the packages land, then `Tools/mini.sh build`. Each edit keeps flight behaviour identical.

**A. `Source/DragonFlight/DragonFlight.Build.cs`**: add `"MoviePlayer"` and `"ApplicationCore"` to `PublicDependencyModuleNames` (`UMG`, `Slate`, `SlateCore` are there; `FWidgetRenderer` is UMG).

**B. `Config/DefaultEngine.ini`**:
```ini
[/Script/Engine.UserInterfaceSettings]
UIScaleRule=ShortestSide
UIScaleCurve=(EditorCurveData=(Keys=((Time=720,Value=0.666667),(Time=1080,Value=1.0),(Time=1440,Value=1.333333),(Time=2160,Value=2.0))),ExternalCurve=None)
```
**`Config/DefaultGame.ini`**, packaging section: `+DirectoriesToAlwaysStageAsNonUFS=(Path="InputData")`.

**C. `Public/DragonGameMode.h` + `Private/DragonGameMode.cpp`** (includes `UI/DragonUISubsystem.h`, `UI/DragonUIFlow.h`, `UI/DragonInput.h`):

C1. `StartPlay`, after the `GI->OnWorldStarted` line:
```cpp
	// The interface: boot -> title, or straight to flight in unattended runs (UI/DragonUIFlow.h).
	if (UDragonUISubsystem* UI = UDragonUISubsystem::Get(this)) UI->OnWorldStarted(GetWorld());
```
C2. Header, public: `void SyncFromUI(int32 InScreen, int32 InMenuPage);` Implementation: `Screen = InScreen; MenuPage = InMenuPage; bPanelOpen = InScreen != 0; bEnableClickEvents = bPanelOpen;`
C3. `SetScreen`, first lines:
```cpp
	if (UDragonUISubsystem::IsSlateUI())
		if (UDragonUISubsystem* UI = UDragonUISubsystem::Get(this)) { UI->SetLegacyScreen(NewScreen, MenuPage, bPause); return; }
```
C4. `ReleasePointer`: replace the `FInputModeGameAndUI` block with
```cpp
	if (UDragonUISubsystem* UI = UDragonUISubsystem::IsSlateUI() ? UDragonUISubsystem::Get(this) : nullptr)
	{
		// Slate screens take keys and pad through focus (UIOnly); the pointer stays free and unlocked.
		FInputModeUIOnly Mode;
		Mode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
		if (TSharedPtr<SWidget> Focus = UI->GetFocusTarget()) Mode.SetWidgetToFocus(Focus);
		SetInputMode(Mode);
	}
	else
	{
		FInputModeGameAndUI Mode;
		Mode.SetHideCursorDuringCapture(false);
		Mode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
		SetInputMode(Mode);
	}
```
(everything after it — viewport capture off, the Mac `CGAssociate`/warp — unchanged.)
C5. `PlayerTick`, the focus-loss block: in Slate mode call `UI->OnFocusLost()` instead of `MenuPage = 0; SetScreen(1);` (the condition `Screen == 0 && !AutoShot && !IsBenchmarking()` stays).
C6. `PlayerTick`, the key block (Esc … F6): wrap the old lines in `else` of:
```cpp
	UDragonUISubsystem* UI = UDragonUISubsystem::IsSlateUI() ? UDragonUISubsystem::Get(this) : nullptr;
	if (UI)
	{
		if (Screen == 0) UI->TickFlightKeys(this);
		const FDragonActions& Act = FDragonActions::Get();
		if (FDragonUIFlow::AreDevKeysAllowed(this))
		{
			if (Act.Pressed(this, EDragonAction::DevQuality)) if (UGameUserSettings* S = GEngine->GetGameUserSettings()) Quality((S->GetOverallScalabilityLevel() + 1) % 5);
			if (Act.Pressed(this, EDragonAction::DevTime)) if (ADragonSky* Sky = ADragonSky::Get(this)) Sky->Hours = FMath::Fmod(Sky->Hours + 3.f, 24.f);
			if (Act.Pressed(this, EDragonAction::DevWeather)) if (ADragonSky* Sky = ADragonSky::Get(this)) Sky->SetWeather((EDragonWeather)(((int32)Sky->Weather + 1) % 6));
			if (Act.Pressed(this, EDragonAction::DevRes)) RenderRes((GetRenderResMode() + 1) % 6);
		}
	}
	else { /* the old Esc/Tab/M/T/F1/F2-F6 lines, unchanged */ }
```
The F8 block below stays, with `WasInputKeyJustPressed(EKeys::F8)` → `(UI ? FDragonActions::Get().Pressed(this, EDragonAction::Report) : WasInputKeyJustPressed(EKeys::F8))`. Note: with a screen up the controller gets no keys (UIOnly); `SDragonUIRoot` forwards `Report` and dev keys by calling these same controller paths (`ADragonPlayerController::OnUiPassthroughKey(FKey)` — add as a public method that runs the F2-F5/F8 bodies for one key).
C7. `Quality()`'s last line (`ReleasePointer` when `Screen != 0`) stays: it now restores UIOnly focus too.

**D. `Private/DragonGameInstance.cpp`** (include `UI/DragonBootVeil.h`): `Init`, right after `Super::Init()`: `FDragonBootVeil::Install(this);`. `Shutdown`, first line: `FDragonBootVeil::Uninstall();`.

**E. `Public/DragonPawn.h` + `Private/DragonPawn.cpp`** (include `UI/DragonInput.h`; flight parity):
E1. New public getter, defined in the .cpp beside `GetModeName`: `float GetShotRecharge01() const;` → `return Shots >= 6 ? 0.f : FMath::Clamp(RechargeT / RECHARGE_TIME, 0.f, 1.f);`
E2. `GatherInput`: replace the key reads (lines ≈243-311) with the action reads below. Sticks/triggers, look, script and everything else unchanged:
```cpp
	const FDragonActions& Act = FDragonActions::Get();
	using EA = EDragonAction; using ED = EDragonDevices;
	const bool W = Act.Down(PC, EA::Faster), S = Act.Down(PC, EA::Slower), A = Act.Down(PC, EA::TurnLeft), D = Act.Down(PC, EA::TurnRight);
	In.Move = (W ? 1.f : 0.f) - (S ? 1.f : 0.f);
	In.Turn = (A ? 1.f : 0.f) - (D ? 1.f : 0.f); // + left
	In.WalkFwd = In.Move;
	In.WalkSide = (D ? 1.f : 0.f) - (A ? 1.f : 0.f);
	In.Vertical = (Act.Down(PC, EA::Climb) ? 1.f : 0.f) - (Act.Down(PC, EA::Sink) ? 1.f : 0.f);
	In.bUpPressed = Act.Pressed(PC, EA::Climb);
	In.bSprint = Act.Down(PC, EA::Sprint);
	In.bBurst = Act.Down(PC, EA::Burst);
	In.Strafe = (Act.Down(PC, EA::StrafeRight) ? 1.f : 0.f) - (Act.Down(PC, EA::StrafeLeft) ? 1.f : 0.f);
	const bool KL = Act.Down(PC, EA::KnifeLeft);
	const bool KR = Act.Down(PC, EA::KnifeRight);
	In.Knife = KR ? -1 : KL ? 1 : 0;
	In.bLand = Act.Down(PC, EA::Land);
	In.bFire = Act.Down(PC, EA::Fire);
	In.bFirePressed = Act.Pressed(PC, EA::Fire, ED::KeyboardMouse);
	In.bAim = Act.Down(PC, EA::Aim);
	In.bAlignDragon = Act.Pressed(PC, EA::FaceCamera);
	In.bRecenter = Act.Pressed(PC, EA::Recentre);

	// Gamepad sticks and triggers.
	const FVector2D LS = ShapeStick(FVector2D(Act.Axis(PC, EDragonAxis::TurnX), Act.Axis(PC, EDragonAxis::MoveY)));
	const FVector2D RS = ShapeStick(FVector2D(Act.Axis(PC, EDragonAxis::LookX), Act.Axis(PC, EDragonAxis::LookY)));
	const float R2 = ShapeTrigger(Act.Axis(PC, EDragonAxis::TriggerR));
	const float L2 = ShapeTrigger(Act.Axis(PC, EDragonAxis::TriggerL));
	// ... (unchanged lines) ...
	if (bPadClimbInvert) In.bFire = Act.Down(PC, EA::Fire, ED::KeyboardMouse);
	// ... panel open:
	if (DPC && DPC->bPanelOpen)
	{
		MX = MY = 0.f;
		In.bFire = Act.Down(PC, EA::Fire, ED::Keyboard | ED::Pad);
		In.bFirePressed = Act.Pressed(PC, EA::Fire, ED::Keyboard);
		In.bAim = Act.Down(PC, EA::Aim, ED::Keyboard);
	}
	// ...
	In.BoomDelta = (Act.Down(PC, EA::BoomOut, ED::Pad) ? 1.f : 0.f) - (Act.Down(PC, EA::BoomIn, ED::Pad) ? 1.f : 0.f);
	if (Act.Pressed(PC, EA::BoomOut, ED::KeyboardMouse)) In.BoomDelta += 6.f / FMath::Max(Dt, 1e-3f) / 22.f;
	if (Act.Pressed(PC, EA::BoomIn, ED::KeyboardMouse)) In.BoomDelta -= 6.f / FMath::Max(Dt, 1e-3f) / 22.f;
	if (Act.Pressed(PC, EA::CruiseReset)) Flight.CurrentForwardSpeed = F::SPEED_CRUISE;
```
Parity notes: old `bFire` without invert = keys + `Gamepad_RightTrigger` = `Down(Fire)` (all devices); with invert (default) = keys only = `Down(Fire, KeyboardMouse)`. `AnyDown`/`AnyPressed` stay (unused) or are deleted.

**F. `Private/DragonHUD.cpp`** (include `UI/DragonUISubsystem.h`, `HAL/IConsoleManager.h`): `DrawHUD`, after `if (!P || !Canvas) return;`:
```cpp
	// The Slate interface draws the HUD and menus (UI/). This canvas HUD is now a debug overlay:
	// df.ui.CanvasOverlay 1 draws the old flight HUD over the new one for side-by-side checks;
	// -LegacyHud runs the whole old interface (the C22 fallback).
	static IConsoleVariable* CV = IConsoleManager::Get().FindConsoleVariable(TEXT("df.ui.CanvasOverlay"));
	if (UDragonUISubsystem::IsSlateUI())
	{
		if (!CV || CV->GetInt() == 0) return;
		LoadArt(); U = FMath::Clamp(Canvas->ClipY / 1080.f, 0.6f, 2.4f);
		const float Dt = FApp::GetDeltaTime(); Clock += Dt;
		if (PC && PC->Screen == 0 && PC->bShowHud) { DrawFlight(P, PC, Dt); DrawStory(Dt); }
		return;
	}
```
(`df.ui.CanvasOverlay` is registered by P1 in `DragonUISubsystem.cpp`.) Update the class comment: "Debug overlay since M1C; deleted in M2."

**G. `Source/DragonFlightEditor/Private/DragonArchipelagoBuilder.cpp`**, end of `CopyRuntimeData()`: the story block again for `Data/Input` → `Content/InputData` (`*.json`).

**H. `Private/DragonIds.cpp`**, `FDragonStrings::Load`, before `T.bOk = true;`:
```cpp
	// M1C: every package's strings live in Content/UI/Strings/UI/<area>.csv (same columns).
	TArray<FString> Extra;
	IFileManager::Get().FindFiles(Extra, *(FDragonIds::StringsDir() / TEXT("UI/*.csv")), true, false);
	Extra.Sort();
	for (const FString& File : Extra)
	{
		DragonCore::CsvTable More;
		if (!ReadTable(TEXT("UI/") + File, More)) continue;
		const int MId = RequireColumn(More, *File, "id"), MText = RequireColumn(More, *File, "text");
		if (MId < 0 || MText < 0) continue;
		for (size_t r = 0; r < More.NumRows(); ++r)
		{
			const FString Key = DragonBridge::ToF(More.Cell(r, MId));
			if (Key.IsEmpty()) continue;
			if (T.Rows.Contains(FName(*Key))) { UE_LOG(LogDragon, Warning, TEXT("[Ids] %s: duplicate key '%s' (the first row wins)"), *File, *Key); continue; }
			FStringRow Row; Row.Text = DragonBridge::ToF(More.Cell(r, MText)); Row.AsText = FText::FromString(Row.Text);
			T.Rows.Add(FName(*Key), MoveTemp(Row));
		}
	}
```
(include `HAL/FileManager.h`; check `RequireColumn`'s parameter types and adapt.) Update `DF.ReloadStrings` help text.

**I. `Private/DragonSaveGame.cpp`**: none (thumbnails use `RequestScreenshot(false)`: Slate is never in them).

**J. `Public/DragonPhotoDirector.h` + `Private/DragonPhotoDirector.cpp`** (include `UI/DragonUIShot.h`, `UI/DragonUISubsystem.h`):
J1. `FShot` gains `int32 UiShot = -1;   // M1C: index into UiShots (a ui_ gallery shot)`; the class gains `TArray<FDragonUIShotSpec> UiShots; bool bUiCaptured = false; float UiSince = 0.f;`.
J2. `PlanShots`, at the very end:
```cpp
	// M1C: the interface gallery, only when asked for (-AutoShotOnly=ui_... or -UiShots).
	if (FDragonUIShots::IsRequested())
	{
		FDragonUIShots::Plan(UiShots);
		for (int32 i = 0; i < UiShots.Num(); ++i)
		{
			FShot U = Chase; U.Name = UiShots[i].Name; U.bPanel = true; U.Hours = 17.f; U.UiShot = i;
			U.SettleS = 2.f + UiShots[i].SettleS;
			Shots.Add(U);
		}
	}
```
(`Chase` is the base chase shot defined earlier in `PlanShots`; if it is out of scope there, copy its fields.)
J3. `Frame`: after the controller block, `bFired = false;` and before the camera branches:
```cpp
	UiSince = 0.f; bUiCaptured = false;
	if (S.UiShot >= 0 && UiShots.IsValidIndex(S.UiShot))
	{
		FDragonUIShots::Apply(GetWorld(), UiShots[S.UiShot]);
		if (UiShots[S.UiShot].bTitleCamera) return;   // the title camera owns the view and the dragon
	}
	else if (UiShots.Num() > 0) FDragonUIShots::Finish(GetWorld());   // leaving the UI shots
```
J4. `Tick`, the shutter: replace `FScreenshotRequest::RequestScreenshot(File, false, false);` with
```cpp
		if (S.UiShot >= 0 || (S.bPanel && UDragonUISubsystem::IsSlateUI()))
		{
			// Slate is not in a scene capture: UI shots and every HUD shot capture the window (or composite).
			UiSince += DeltaSeconds;
			const FDragonUIShotSpec Spec = S.UiShot >= 0 ? UiShots[S.UiShot] : FDragonUIShotSpec();
			if (S.UiShot >= 0 && !FDragonUIShots::IsReady(GetWorld(), Spec, UiSince)) return;
			TWeakObjectPtr<ADragonPhotoDirector> Self(this);
			FDragonUIShots::Capture(GetWorld(), Spec, File, [Self](bool, EDragonUICapture) { if (Self.IsValid()) Self->bUiCaptured = true; });
		}
		else FScreenshotRequest::RequestScreenshot(File, false, false);
```
and the "next shot" condition becomes `bShotRequested && Timer >= Settle + 1.5f && (bUiCaptured || !(S.UiShot >= 0 || (S.bPanel && UDragonUISubsystem::IsSlateUI())))`.
J5. When all shots are done (before `RequestExit`): `if (UiShots.Num()) FDragonUIShots::Finish(GetWorld());`.

**K. `.gitignore`**: `Content/InputData/`.

**L. `Tools/check_includes.py`** (optional, recommended): add symbols `SNew|SAssignNew` → `Widgets/DeclarativeSyntaxSupport.h`, `FSlateApplication` → `Framework/Application/SlateApplication.h`, `FSlateDrawElement` → `Rendering/DrawElements.h`, `UGameplayStatics` already there, `FWidgetRenderer` → `Slate/WidgetRenderer.h`, `GetMoviePlayer` → `MoviePlayer.h`, `UTextureRenderTarget2D` → `Engine/TextureRenderTarget2D.h`, `FImageUtils` → `ImageUtils.h`.

**M. `Install.ps1`**: nothing (`Data\Input` is already hashed).

After the build: `mini.sh test DragonFlight.UI`, `mini.sh shot ui_ m1c -UiFake -UiShotRes=1920x1080`, `mini.sh game navtest -UiNavTest -UiFake`, `mini.sh shot 40+41+42+43+44 m1c_mech` vs a pre-M1C run with `imgdiff.py`, `mini.sh game bench -Bench`.

---

## 11. Work packages (new files only; no two touch the same file)

| Pkg | Owns (creates) | Key prefix |
|---|---|---|
| **P1 core** | `Private/UI/DragonUIStyle.cpp` (+ `FDragonUIFormat`), `DragonUITune.cpp`, `DragonUISettings.cpp`, `DragonUISubsystem.cpp`, `SDragonUIRoot.cpp`, `Screens/SDragonScreen.cpp`, `DragonUIScreenFactory.cpp`, `Content/UI/Tune.json`, `Private/Tests/DragonUICoreTest.cpp`, `Content/UI/Strings/UI/core.csv` | `ui.core.*`, `ui.fmt.*` |
| **P2 input** | `Private/Core/DragonBindingsCore.cpp`, `Tests/Core/test_bindings.cpp`, `Private/UI/DragonInput.cpp` (+ built-in table), `DragonInputPreprocessor.cpp`, `DragonNavConfig.cpp`, `DragonPointerBridge.cpp`, `Data/Input/bindings.json`, `Tools/Input/validate_bindings.py`, `Private/Tests/DragonInputParityTest.cpp`, `Content/UI/Strings/UI/input.csv` | `ui.act.*`, `ui.key.*`, `ui.group.*` |
| **P3 widgets** | `Private/UI/DragonPainter.cpp`, `Private/UI/Widgets/{DragonWidgetCommon,SDragonText,SDragonButton,SDragonMenuItem,SDragonChoice,SDragonSlider,SDragonToggle,SDragonTabBar,SDragonActionBar,SDragonGlyph,SDragonKeyBindRow,SDragonRule,SDragonKnot,SDragonPanel,SDragonSettingRow,SDragonStepper,SDragonMeter,SDragonScrollBox,SDragonTextField}.cpp`, `Content/UI/Strings/UI/widgets.csv` | `ui.w.*` |
| **P4 HUD** | `Private/Core/DragonHudCore.cpp`, `Tests/Core/test_hud_core.cpp`, `Private/UI/Hud/{SDragonHudLayer,DragonHudModel,HudBands,HudRegion,HudCompass,HudClock,HudObjective,HudMarkers,HudInstruments,HudStamina,HudReticle,HudCondition,HudPrompts,HudToasts,HudBanners,HudSubtitles,HudLetterbox,HudSaveKnot,HudNotice}.cpp`, `Content/UI/Strings/UI/hud.csv` | `ui.hud.*` |
| **P5 front end** | `Private/UI/Screens/{SDragonLoadingScreen,SDragonBootScreen,SDragonVeil,SDragonTitleScreen,SDragonMainMenu,SDragonNewSaga,SDragonSlots,SDragonChapters,SDragonCredits}.cpp`, `Private/UI/DragonTitleCamera.cpp`, `DragonBootVeil.cpp`, `DragonUIFlow.cpp`, `Content/UI/Strings/UI/frontend.csv` | `ui.fe.*`, `ui.title.*`, `ui.slots.*`, `ui.newsaga.*`, `ui.chapters.*`, `ui.credits.ui.*`, `ui.veil.*` |
| **P6 hub** | `Private/UI/Screens/{SDragonHub,SDragonJourneyPage,SDragonSkyTimePage,SDragonDragonPage,SDragonChartPage,SDragonCodexPage,SDragonModal,SDragonTakenCard}.cpp`, `Private/UI/Chart/SDragonChart.cpp`, `Content/UI/Strings/UI/hub.csv` | `ui.hub.*`, `ui.journey.*`, `ui.sky.*`, `ui.dragon.*`, `ui.chart.*`, `ui.codex.*`, `ui.modal.*`, `ui.taken.*` |
| **P7 settings** | `Private/UI/Screens/{SDragonSettingsPage,DragonSettingsRows,SDragonSettingsScreen,SDragonRebindPanel,SDragonBrightness}.cpp`, `Private/UI/DragonSettingsApply.cpp`, `Content/UI/Strings/UI/settings.csv` | `ui.set.*` |
| **P8 art, data, gallery** | `Tools/WorldBake/ui_art_m1c.py`, `Content/UI/{Glyphs,Icons}.{png,json}`, `RopeEdge.png`, `Keyhole.png`, `Beast.png`, `KnotDraw.png`, fonts + OFL + `FONTS.md`, `Content/UI/Credits.json`, `Private/UI/{DragonUIAssets,DragonUISound,DragonUIData,DragonUIFake,DragonUIShot,DragonUINavTest}.cpp`, `Private/Tests/DragonUIScreensTest.cpp`, `Tools/UI/check_ui_strings.py`, `Content/UI/Strings/UI/data.csv` | `ui.data.*`, `ui.boot.*`, `ui.tip.*`, `ui.credits.*`, `ui.fake.*` |

Link-time dependencies cross packages (the factory includes every screen, the HUD calls the painter...), compile-time dependencies are the headers only, so all eight can be written in parallel. Every package:
- writes Allman braces, tabs, `LogDragon` with a `[UI]` prefix, why-comments (not what-comments), `Dragon*` names;
- includes what it uses (no unity build), its own header first; runs `python3 Tools/check_includes.py <its files>`;
- reads engine headers on the mini with `mini.sh cmd` when unsure of a 5.8 signature;
- gets every player-facing string from its CSV (no literals in code except logs and dev text);
- reports any public-header change.

---

## 12. Risks and open points

| Risk | Mitigation |
|---|---|
| Mac fullscreen pointer regresses (the hard-won fix) | the bridge (OS pointer → injected Slate events), `-PointerBridge=on|off`, `-UiTrace`; `-LegacyHud` fallback; P0 spike gate |
| UIOnly input mode loses focus to the viewport | `GetFocusTarget` in `ReleasePointer` + the subsystem's focus guard |
| Window capture under `-RenderOffscreen` shows no Slate | `WasRootPaintedRecently` check → Composite (`FWidgetRenderer`) |
| 2560×1080 larger than the mini's offscreen window allows | 4 s wait, then Composite at the requested size |
| MoviePlayer absent on Mac / offscreen | the in-game Boot twin; `IsMoviePlaying` false is fine |
| Blind compile size (~12k lines) | one file per widget/module, headers fixed, `check_includes.py`, engine headers checked over `mini.sh cmd` |
| UIScaleCurve affects existing Slate (none in game today) | only M1C widgets exist; the canvas HUD ignores it |
| EB Garamond static instances unavailable | static TTFs from the upstream EB Garamond project (OFL); else Barlow fallback, logged |
| Pad family on Mac | `UInputDeviceSubsystem` identifier; else the Button-prompts setting |

Open (user): the title (Q3, one string), units default (Q5: MPH kept), whether F8/crash stay in player builds (Q6: settings exist, Shipping-only).
