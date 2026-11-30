# SYS_UI: HUD, menus, maps and front end

Design and implementation spec for the AAA interface pass on `dragon-flight-ue5` (UE 5.8, C++ only, no uassets authored by hand).

Status: design, not yet built. Every number here is a starting value. It can be tuned live through `Content/UI/Tune.json` (see §14.6).

Naming: the story design owns the game's title, the dragon's name, his species name, the hunters' faction name, the archipelago name and every place name. This document uses the placeholders `{TITLE}`, `{DRAGON}`, `{HUNTERS}` and `{ISLES}`. Sample strings inside ASCII mock-ups are layout filler only. No UI string, icon or screen may use "Night Fury" or any other franchise term. The tail-fin picker keeps generic names ("Black", "Bare frame", ...).

---

## 0. What exists today (read from source)

`Source/DragonFlight/Private/DragonHUD.cpp` (888 lines) and `Public/DragonHUD.h`:

- **The whole UI is immediate-mode `UCanvas` in `ADragonHUD::DrawHUD`.**
  - Scale is `U = ClipY/1080`, clamped to 0.6-2.4.
  - The widget helpers are `Txt` (a Slate font measured and drawn through `FCanvasTextItem`, with a `UFont` used only as the carrier), `Rect`, `Line`, `Img`, `Diamond`, `Panel` (glass, a bronze hairline, knotted corners), `Button`, `Segmented`, `Slider`, `Toggle`.
  - It is mouse-only. There is no focus or gamepad navigation.
- **Screens.** `PC->Screen` is 0 for flight, 1 for the menu (Settings / Weather & Time / Controls) and 2 for the chart.
  - The menu panel is a fixed 980×770.
  - Clicking outside the panel resumes the game.
- **Flight HUD.**
  - Top band: island name plus distance on the left, a compass in the centre (640 px span, 110°, the knotted `Rule.png` under it), the clock, weather and key hints on the right.
  - Bottom-left: a bronze stem with the knot, 6 plasma diamonds, the mode name, MPH (64 px), ALT and GROUND.
  - A health line appears below 99.5.
  - Also: the aim ring, one prompt line at 0.76H, an arrival banner, and an "F1 Controls" hint for the first 40 s.
- **Chart.**
  - A square `Map_4096.jpg`, zoomable from 1× to 8× with drag pan.
  - Island labels have a halo and hover info. Also drawn: the home knot, the dragon arrow with a pulse, the rose (`Ring.png` plus `Knot.png`) and a scale bar.
  - There are no markers, no fog, no legend and no pins.
- **Pointer.** There are three cursor sources: the PC, Slate geometry, and CoreGraphics on a fullscreen Mac. A software arrow is drawn under `-GamePointer`. The Mac fullscreen cursor bug was hard to fix and must not regress.
- **Art in `Content/UI`.** It is all white on transparent and tinted in code. `Tools/WorldBake/ui_art.py` produces:
  - `Knot.png` 256²: a triquetra with real over/under weave.
  - `Rule.png` 1024×64: a tapered hairline with a central knot.
  - `Corner.png` 128²: hairlines meeting at a small interlaced loop.
  - `Ring.png` 512²: a ring with an interlace band.
- **The map.** `Map_4096.jpg` comes from `map.py`. It is a *modern* shaded-relief sea chart: ink-blue sea, natural land colours and a NW hillshade. Its docstring says: "No parchment, no fake runes." **This design keeps that intent** (§8.1).
- **Fonts.** `MarcellusSC-Regular` (titles), Barlow Regular/Medium/SemiBold, and Barlow Condensed Medium/SemiBold, all OFL.
- **Palette** (`DragonHUD.cpp:34-41`): Frost, Mist, Faint, Bronze, BronzeDim, Glass, Plasma (cold blue) and Ember (red, used for hurt).

The current look is restrained and good: frost type, bronze hairlines, sparse interlace. **This spec keeps that DNA and scales it up.** It does not replace it with a theme-park "Viking" skin.

---

## 1. Decisions

### 1.1 UI technology: Slate (C++) for everything; Canvas retired after parity

| Option | Verdict |
|---|---|
| **Canvas** (today) | It is proven on the user's Mac, cheap, and good for per-frame instruments. It has **no clipping, no text wrapping or rich text, no focus or navigation, no inline glyphs, no blur, and no localisation layout.** Journals, settings lists, save slots and rebinding would all need a hand-built GUI toolkit. We would end up rewriting Slate badly. |
| **UMG** | Its strengths (designer, Widget Blueprints, UMG animations) all depend on `.uasset` authoring, which this project does not do. UMG built from C++ (`WidgetTree->ConstructWidget`) is Slate with extra UObject overhead and nothing gained. |
| **CommonUI** | Its input routing, action widgets and styles are driven by data tables and assets (`UCommonInputActionDataBase`, style classes, a controller data asset per platform). That is too heavy for a code-only project. We take the *ideas* (an activatable screen stack, input-type glyph switching, an action bar) and implement them directly. |
| **Slate (C++)**, chosen | Built for code: `SNew`/`SAssignNew` layouts, real focus and gamepad navigation (`FNavigationConfig`), `SScrollBox`/`SListView`, `SRichTextBlock` with custom decorators (inline button glyphs), `SBackgroundBlur`, clipping, text wrapping, DPI scaling, `FSlateFontInfo` from TTF paths (already used), and `OnPaint` leaf widgets for immediate-mode drawing. It runs while the game is paused. It also renders on the MoviePlayer loading thread. |

How the pieces are arranged:

- **Front end and full-screen pages** are composed Slate widgets: title, menus, hub tabs, settings, journal and slots.
- **Flight HUD and chart** are `OnPaint` leaf widgets (`SDragonHudLayer`, `SDragonChart`). They use an immediate-mode painter, `FDragonPainter`, which ports `ADragonHUD`'s `Txt/Rect/Line/Img/Diamond` one to one onto `FSlateDrawElement`. The existing drawing code moves across almost verbatim, and gains clipping, rotation and proper fonts.
- **`ADragonHUD`** shrinks to a debug overlay during migration. It is removed once `SDragonHudLayer` reaches parity, which the AutoShot gallery checks (§14.5).

**Risk gate (Phase 0, half a day, on the mini):** test Slate mouse input in **windowed and fullscreen** on the Retina Mac, plus pad navigation and the MoviePlayer boot screen.

- If Slate's cursor goes stale in fullscreen, as the PC's did, add `FDragonPointerBridge`. It reads the CoreGraphics pointer, which `GetOsPointer` already does, and injects `FPointerEvent`s through `FSlateApplication::ProcessMouseMoveEvent` and `ProcessMouseButtonDown/UpEvent`. Slate widgets then work unchanged.
- The `-GamePointer` raw-delta pointer feeds the same bridge.
- If the spike fails outright, the fallback is the Canvas toolkit with immediate-mode focus: a rect registry each frame and spatial D-pad navigation. The screen specs below do not depend on which technology is used.

### 1.2 Art direction: "Sky, Hall, Codex"

There are three material registers. Each screen belongs to exactly one.

| Register | Used for | Material language |
|---|---|---|
| **Sky** | Flight HUD, world markers, prompts, subtitles | There are no panels. Frost type with a 1 px dark outline sits straight on the world. Structure comes from bronze hairlines **incised** like lines cut in bone or antler. Ornament is limited to the triquetra knot and the knotted rule. Contextual fade is the default. |
| **Hall** | Title, main menu, pause hub, settings, slots, photo mode | Smoked dark glass (`Glass`) over a blurred, dimmed world, with bronze inlay hairlines and Borre ring-chain corners (the existing `Corner.png`). Each focused element has a single ember accent. |
| **Codex** | Chart (Ink style), saga, folk, wildlife, lore | Vellum leaves with deckled edges, iron-gall ink, and three historical pigments: **woad** blue, **ochre** and **madder** red. Text is set in a book serif. Illustrations are "sketches" that the game makes from frames the player actually saw (§10.3). |

Ornament vocabulary. All of it is historical North Atlantic material, and all of it is original drawing done in `ui_art.py`:

- the triquetra (exists);
- Borre-style ring chain (corners, exists);
- an Urnes-style ribbon beast, used only as a title-screen frame and on chapter cards, drawn once as a long S-curve with an interlaced tail;
- Pictish symbol-stone shapes (crescent and V-rod, double disc) as the basis for the codex category icons;
- a Gotland picture-stone "keyhole" silhouette as the chapter-card frame.

**Ornament rules:**

1. **Runes are never information and never fake.** Younger Futhark appears only on in-world runestone lore entries, as a real transliteration with its translation, set in Noto Sans Runic. This honours `map.py`'s "no fake runes".
2. **At most one ornament per panel edge.** The knot marks focus, the centre or north, never decoration for its own sake.
3. **The HUD never shows a texture behind text.** It uses the gradient bands that already exist and an outline.
4. **No weapon iconography in the UI.** This is a no-kill game. Hunter kit is shown by tool (net, bola, cage, horn), not by blade.

### 1.3 Colour tokens

Defined once in `FDragonUIStyle`. Values are sRGB hex with alpha.

**Hall / Sky (dark)**

| Token | Value | Use |
|---|---|---|
| `Night` | `#05080C` | full-screen backgrounds |
| `Glass` | `#030508` @ 0.86 | panels (today's value) |
| `Scrim` | `#000306` @ 0.62 | dim behind the hub |
| `Frost` | `#EDF2F5` @ 0.96 | primary text and numerals |
| `Mist` | `#B8C4CC` @ 0.78 | secondary text |
| `Faint` | `#B8C4CC` @ 0.42 | tertiary text and hints (≥ 15 px only) |
| `Bronze` | `#CCA36B` @ 0.95 | structure, rules, selected state |
| `BronzeDim` | `#CCA36B` @ 0.45 | hairlines |
| `Ember` | `#FF9A4D` | **"this is the thing"**: focus, objective, waypoint. Only one ember element should dominate the screen at a time |
| `Plasma` | `#8FB3FF` | the dragon's fire: charges, aim |
| `Amber` | `#F0B44A` | suspicion |
| `Madder` | `#D9503A` | alert, danger, hurt (replaces today's `Ember` red) |
| `Rope` | `#C9B48A` | bind and entanglement |
| `Moss` | `#9CC48A` | success, freed, safe |
| `Woad` | `#5D86B8` | discovery and information toasts |

**Codex (light)**

| Token | Value | Use |
|---|---|---|
| `Vellum` | `#E8DCC2` | page |
| `VellumShade` | `#D6C6A3` | page edge and gutter |
| `Ink` | `#2A2219` | body text (12.6:1 on Vellum) |
| `InkFaded` | `#5B4C3B` | secondary text (6.9:1) |
| `WoadInk` | `#2F4E73` | headings, links, sea hatching |
| `MadderInk` | `#9C3B2A` | hunter heat, warnings |
| `OchreWash` | `#C79A4A` @ 0.5 | highlights and land wash |
| `Verdigris` | `#4F8A7A` | water bodies on the Ink chart |

**Colour-blind remaps.** A setting swaps three tokens, and threat state is *also* always encoded by shape (§6.6).

| Mode | Amber | Madder | Moss |
|---|---|---|---|
| Protan / Deutan | `#FFD84F` | `#FF4FD8` | `#4FB3FF` |
| Tritan | `#FF9AB0` | `#E0302A` | `#7FE0A0` |

**Contrast floor:** text must reach 4.5:1 against the *worst-case* background. HUD text gets `FFontOutlineSettings` (1 px, black @ 0.45) plus the gradient bands.

### 1.4 Typography

**Faces**

| Face | Status | Use |
|---|---|---|
| Marcellus SC | exists | display and titles |
| Barlow / Barlow Condensed | exist | UI and numerals |
| **EB Garamond** Regular, Italic, Medium (OFL) | **add** | prose: subtitles, saga, codex, loading lines |
| **Noto Sans Runic** (OFL) | **add** | runestone lore only |

All load from `Content/UI/Fonts` as `FCompositeFont` (`FTypefaceEntry` with `EFontLoadingPolicy::LazyLoad`). Sizes are in **1080p reference pixels**. Slate's DPI curve handles scaling (§14.2).

| Style | Face | px | Tracking (1/1000 em) | Line height | Use |
|---|---|---|---|---|---|
| `Display` | Marcellus SC | 72 | 60 | 1.0 | title wordmark (when not an image) |
| `Banner` | Marcellus SC | 54 | 40 | 1.0 | region arrival, chapter card |
| `H1` | Marcellus SC | 40 | 30 | 1.1 | screen titles |
| `H2` | Marcellus SC | 28 | 20 | 1.15 | panel titles, objective line |
| `H3` | Marcellus SC | 20 | 40 | 1.2 | tabs, list headers |
| `Eyebrow` | Barlow Cond SemiBold | 14 | 240, UPPER | 1.2 | section labels, chapter eyebrow |
| `Body` | Barlow Regular | 18 | 0 | 1.35 | UI copy |
| `BodyStrong` | Barlow Medium | 18 | 0 | 1.35 | buttons, prompts |
| `Small` | Barlow Regular | 15 | 10 | 1.3 | hints, metadata |
| `Micro` | Barlow Cond Medium | 13 | 120, UPPER | 1.2 | unit labels (MPH, ALT); the floor, never smaller |
| `Numeral-XL` | Barlow Cond SemiBold | 64 | 0 | 1.0 | speed |
| `Numeral` | Barlow Cond SemiBold | 19-30 | 0 | 1.0 | altitude, clock, distances |
| `Prose` | EB Garamond | 21 | 0 | 1.45 | saga and codex text, max 68 characters per line |
| `ProseItalic` | EB Garamond Italic | 21 | 0 | 1.45 | quoted speech in the saga, loading lines |
| `Subtitle` | EB Garamond Medium | 30 (S 26 / M 30 / L 36 / XL 44) | 0 | 1.3 | subtitles |

- **Numerals never jitter.** Slate cannot switch on OpenType `tnum`, so `FDragonPainter::Digits()` lays out each digit in a fixed cell (the widest digit's advance, measured once per face and size) and aligns right.
- Readouts update at most 10 times a second, with the shown value eased at a rate of 12/s.
- **UI text scale** is a setting from 80 to 150%, applied on top of DPI scale. Layouts use `SBox` minimums and wrapping, so 150% must not clip. The AutoShot gallery checks this (§14.5).

### 1.5 Motion

Base ease is `EaseOutCubic`-like `cubic-bezier(.2,.8,.2,1)`. Exits use `EaseInQuad`. **There is no bounce and no overshoot, scale never goes above 1.04, and nothing spins faster than one turn every 6 s.**

| Token | ms | Use |
|---|---|---|
| `Micro` | 120 | hover, focus tint, toggle |
| `Small` | 200 | button press, list item in |
| `Panel` | 280 | panel or tab content swap (crossfade plus a 12 px slide in the direction of travel) |
| `Screen` | 420 | screen push/pop (scrim fade plus a 0.98→1 scale on the panel) |
| `HudIn` / `HudOut` | 180 / 900 | contextual HUD fade (fast in, slow out) |
| `Banner` | 600 in / hold / 1200 out | region and chapter cards |

Signature motions:

- **Ink draw.** Rules and hairlines draw outward from their knot. `Rule.png` is drawn with a UV window widening from the centre over 360 ms. The knot leads by 60 ms.
- **Knot turn.** A focused item's knot rotates 1/6 of a turn (60°) over 280 ms. The triquetra's 120° symmetry means no visible "end".
- **Rise.** Text enters at +6 px and alpha 0, reaching 0 px and alpha 1 over 200 ms. Lists stagger by 40 ms per item, capped at 8 items (320 ms).
- **Breathe.** The objective ring scales 0.92↔1.0 and fades alpha 0.7↔1.0 on a 2.4 s sine. The threat "alert" glyph pulses at 2 Hz, and at 6 Hz in the last 0.6 s before a ballista release.
- **Reduce Motion** (accessibility) replaces every slide, scale, rise and draw with a 120 ms crossfade. Breathing and pulsing become static; the colour change stays. Camera shake and UI flashes are turned off.

### 1.6 UI sound

All UI sound is procedural, using new `DragonSfx::Ui(EUiSfx)` presets. There are no assets. Each sound is a short synthesis recipe in `DragonSfx.cpp`.

| Sound | Recipe |
|---|---|
| `Focus` | wood knock: 1.2 kHz sine, 25 ms exponential decay, plus 3 ms of noise; -24 dB |
| `Accept` | bone click (2.4 kHz, 15 ms) plus a low "thum" (140 Hz, 120 ms); -18 dB |
| `Back` | the accept recipe reversed and pitched 0.85× |
| `Tab` | page swish: noise band-passed 2-5 kHz, 90 ms, swept |
| `MapOpen` | vellum unroll: noise through a band-pass sweeping 600 Hz→3 kHz over 380 ms, plus 3 crackle ticks |
| `Toast` | bronze ping: partials 880 and 1320 Hz, 300 ms decay; -22 dB |
| `Discovery` | slow swell: 110 Hz plus 165 Hz plus air noise, 1.4 s; sidechains the ambience by 3 dB |
| `Saved` | soft double tick |
| `Danger` | **not a UI sound.** Hunter horns are diegetic (gameplay side); the UI adds only the incoming-projectile whoosh (§6.6) |

A UI volume slider controls all of these. They play while paused through `USoundWaveProcedural` with `bIsUISound=true`.

---

## 2. Screen map and flow

```
Boot (MoviePlayer veil) ──► Title / attract ──► Main menu
                                                  ├─ Continue ─────────────┐
                                                  ├─ New Saga (4 steps) ───┤
                                                  ├─ Load (slots) ─────────┤
                                                  ├─ Chapters ─────────────┤
                                                  ├─ Open Skies (free flight)
                                                  ├─ Settings
                                                  ├─ Credits
                                                  └─ Quit
                                                                           ▼
                                                    Veil (stream wait) ──► Play (HUD)
Play ──Esc/Start──► Hub [Journey | Chart | Saga | Folk | Wildlife | Lore | Settings]
Play ──Tab/M/View─► Hub @ Chart          Play ──N──► Hub @ Saga
Play ──F7 / hold View 0.5 s──► Photo mode
Play ──capture──► Taken card ──► Captivity (gameplay) │ Return to last rest
Hub/Journey ──Quit to title──► Veil ──► Title (same map; no level travel)
```

There is one map (`/Game/Maps/Archipelago`), and **the title screen lives in it.** The game never travels between levels. That avoids the stale function-local statics noted in the runtime map (§12): pacer, perf, `DragonReport` and others.

### 2.1 Screen stack (replaces `int Screen` / `MenuPage`)

```cpp
UENUM() enum class EDragonScreen : uint8 {
  None,          // flying: HUD only
  Boot, Title, MainMenu, NewSaga, Slots, Chapters, Credits,
  Hub,           // tabbed: EDragonHubTab
  Photo, Taken, Veil, Modal
};
UENUM() enum class EDragonHubTab : uint8 { Journey, Chart, Saga, Folk, Wildlife, Lore, Settings };
```

`UDragonUISubsystem` (a `ULocalPlayerSubsystem`) owns:

- a `TArray<FDragonScreenEntry>` stack, with `Push`, `Pop`, `Replace` and `ShowModal(confirm text, options)`;
- the pause rule: anything except `None`, `Photo` and `Veil` pauses through `SetGamePaused`;
- input mode: `FInputModeUIOnly` with widget focus for menus, `GameOnly` for flight; the existing `CapturePointer`/`ReleasePointer` and Mac CoreGraphics warps are kept;
- the cursor rule: hidden when the last device was a pad;
- `ADragonPlayerController::SetScreen(int)`, kept as a thin shim so the photo director still works, mapping 0→None, 1→Hub@Journey, 2→Hub@Chart.

**Focus loss** (`DragonGameMode.cpp:342-365`) pushes the Hub at Journey only while `None` is active. Never on the title screen.

### 2.2 Global keys

Defaults; everything can be rebound (§12). These keys avoid the pawn's map in the runtime map's §5.

| Action | KB/M | Xbox | DualSense | Notes |
|---|---|---|---|---|
| Pause hub (Journey) | Esc | Menu | Options | in menus it acts as Back |
| Chart | Tab, M | View (tap) | Create (tap) | |
| Saga | N | — | — | reached from the hub on pad |
| Photo mode | F7 | View (hold 0.5 s) | Create (hold 0.5 s) | |
| Glance (show the full HUD for 4 s) | Left Alt / Option | Y (tap, when no prompt) | Triangle | |
| Interact (context hold) | R (grounded) | Y (hold) | Triangle (hold) | R is still "land" in the air |
| Cycle HUD mode | F6 | — | — | already exists |
| Report (opt-in only) | F8 | — | — | §11.9 |
| Dev: quality, time, weather, res | F2-F5 | — | — | **compiled out in Shipping, ignored in Saga mode** |
| Menu: tabs | Q / E | LB / RB | L1 / R1 | the game is paused, so flight keys don't conflict |
| Menu: sub-tabs and chart zoom | Z / C, wheel | LT / RT | L2 / R2 | |
| Menu: accept / back | Enter, Space, LMB / Esc, Backspace, RMB | A / B | Cross / Circle | Circle-confirm swap setting for JP users |
| Menu: secondary / tertiary | X / F | X / Y | Square / Triangle | shown in the action bar |
| Menu: navigate | Arrows, WASD | D-pad, LS | D-pad, LS | WASD is turned off while a text field has focus |

---

## 3. Front end

### 3.1 Boot veil (MoviePlayer)

- `UDragonGameInstance::Init` binds `FCoreUObjectDelegates::PreLoadMap` and calls `GetMoviePlayer()->SetupLoadingScreen` with `bAutoCompleteWhenLoadingCompletes=false`, `MinimumLoadingScreenDisplayTime=1.5` and the widget `SDragonLoadingScreen`.
- Config: `GameInstanceClass=/Script/DragonFlight.DragonGameInstance`. Build.cs gains `MoviePlayer`.
- The widget is loading-thread-safe. It uses only `SImage`, `STextBlock` and a knot that animates in its own `Tick`; it touches no UObjects after construction.
- It stays up until `ADragonGameMode::StartPlay` reports that the world is ready. "Ready" means the scatter is not busy, the shader compile queue is below 50 and at least 1.5 s has passed. The photo director's wait logic already checks these.
- The first-run hardware benchmark (StartPlay) shows "Tuning for this machine…" with the knot spinning.

```
┌──────────────────────────────────────────────────────────────────────────┐
│                                                                          │
│                                                                          │
│                              (knot, 64px, weaving: stroke reveal loop 2.4s)
│                                                                          │
│                     "Sample proverb line in italic garamond,             │
│                      two lines at most, from the story team."            │
│                                                                          │
│                                                                          │
│   ─────────                                                ─────────     │
│   Tip: Double-tap a wing key to roll clear of a thrown snare.            │
└──────────────────────────────────────────────────────────────────────────┘
 Night background · proverb in ProseItalic 24 Mist · tip in Small Faint · no % bar (load time is unknown)
```

### 3.2 Veil (in-game "loading")

It is used for Continue/Load teleports, quitting to the title, chapter select and resting.

1. Fade to `Night` over 450 ms.
2. Teleport, apply the sky and story state, and wait: scatter `!IsBusy()`, shader queue below 50, at least 800 ms and at most 20 s. The 20 s timeout logs and continues.
3. Show the region name (Banner style) and a proverb.
4. Fade out over 700 ms.

The pawn is frozen with `CustomTimeDilation=0` throughout.

### 3.3 Title and attract (live flyover)

**World.**

- The sky is locked at hour 19.6 (golden), weather Fair, wind 4 m/s.
- If a save exists, use **the save's island and hour** so the title shows where you left off.
- The pawn flies an `FDragonScript` loop (scripted input already exists): an 1,100 m-radius orbit at 140 m AGL over a coastline next to the home settlement, banking 18°, with a 6 s skim over water every lap.
- `ADragonTitleCamera` (an `ACameraActor` tickable while paused, entered through `SetViewTargetWithBlend`) cycles shots every 14 s with 2.5 s blends:
  1. Wide crane: 420 m back, 60 m above, 28 mm FOV equivalent.
  2. Side track: 90 m abeam, 85 mm.
  3. Low water chase: 2 m above the sea, 35 m behind.
  4. Silhouette against the sun: the camera on the sun bearing, the dragon crossing the disc.

**Stage A: press any key.**

```
┌──────────────────────────────────────────────────────────────────────────┐
│                                                                          │
│                                                                          │
│                             {TITLE}   (Display 72 / or wordmark PNG)     │
│                       ══════════════◆══════════════  (rule ink-draw)     │
│                           a saga of the {ISLES}  (Eyebrow, Mist)         │
│                                                                          │
│                                                                          │
│                     Press any key   (BodyStrong 18, alpha breathe 2.4s)  │
│                                                                          │
│                                                                          │
└──────────────────────────────────────────────────────────────────────────┘
```

**Stage B: main menu** (any key starts it; the logo moves to the left column over 420 ms).

- The left 46% gets a horizontal scrim (black, alpha 0.78→0 at 46%) so the flyover stays clear on the right.
- Items stagger in at 40 ms each.

```
┌──────────────────────────────────────────────────────────────────────────┐
│  {TITLE}                                                                 │
│  ════════◆════════                                                       │
│                                                                          │
│  ◆ CONTINUE                                    (live flyover continues)  │
│    Chapter III · Sample Title  ·  Sample Isle                            │
│    Day 6 · 7 h 12 m played · saved 2 h ago                               │
│                                                                          │
│    NEW SAGA                                                              │
│    LOAD                                                                  │
│    CHAPTERS                                                              │
│    OPEN SKIES                                                            │
│    SETTINGS                                                              │
│    CREDITS                                                               │
│    QUIT                                                                  │
│                                                                          │
│  build 64aabd5                              [A] Select   [B] Back        │
└──────────────────────────────────────────────────────────────────────────┘
 Items: H3 20 px, tracking 120, row 52 px, left x = 96 px, first item y = 380 px.
 Focus: ember diamond left, text Frost, a 1 px bronze underline ink-draws to the text width.
 Unfocused: Mist. Continue's meta lines (Small, Mist) show only while it is focused.
```

- **Attract mode:** after 90 s idle on Stage B, the menu fades out (900 ms) and the camera cycle keeps going with no UI. Any input brings it back.
- **Crash prompt:** if `CheckPreviousCrash` found one, a modal appears on the first entry to the title. "The last flight ended badly. Send a report to help fix it?" with Send / Don't send / [ ] Always send. **It does not post silently** (§11.9).

### 3.4 New Saga (four steps, one screen, a stepper along the top)

```
┌──────────────────────────────────────────────────────────────────────────┐
│  NEW SAGA            ① The Hunt ─ ② Guidance ─ ③ Display ─ ④ Begin       │
│  ════════◆════════                                                       │
│  ┌────────────────────────┐   ┌────────────────────────────────────────┐ │
│  │ ◆ GENTLE               │   │ WATCHFUL                               │ │
│  │   WATCHFUL  (default)  │   │ The hunters see what a careful eye     │ │
│  │   RELENTLESS           │   │ would see. Snares sting; a bad landing │ │
│  │   CUSTOM…              │   │ among them ends in ropes.              │ │
│  │                        │   │                                        │ │
│  │                        │   │ Sight ▮▮▮▮▮▯▯   Aim ▮▮▮▮▯▯▯            │ │
│  │                        │   │ Grip  ▮▮▮▮▯▯▯   Pursuit ▮▮▮▮▮▯▯        │ │
│  └────────────────────────┘   └────────────────────────────────────────┘ │
│                                 [A] Choose  [B] Back  [Y] Details        │
└──────────────────────────────────────────────────────────────────────────┘
```

1. **The Hunt** (difficulty). These are perception and capture multipliers the gameplay design defines.
   - Gentle: sight 0.7, accuracy 0.6, bind gain 0.6, alarm 9 s.
   - Watchful: 1.0 on everything, alarm 14 s.
   - Relentless: sight 1.25, accuracy 1.2, bind gain 1.3, alarm 20 s.
   - Custom: four sliders, 0.5-1.5.
   - It can be changed later in Settings, with no lockout.
2. **Guidance.**
   - **Marked** (default): world marker, compass pin and chart ring.
   - **Told**: no markers. The objective gives *spoken-style directions* ("North of the twin falls, where the cliff bends") written by the story team for each objective (`FUiObjective::Directions`). The chart shows only the area circle after a 60 s grace period, which matches the web game's anti-softlock rule.
3. **Display.** HUD mode is Contextual (default), Full or Minimal, with a **live preview**: the right pane shows the flyover behind a sample HUD at each mode.
4. **Begin.** Slot pick (§3.5) if slots 1-3 are all used, then the Veil, then the opening.

### 3.5 Slots (Load)

There are **3 Sagas** (journeys). Each one holds Latest, 3 rolling autosaves, 5 rolling rest-saves and 5 manual saves. Data comes from `FDragonSaveHeader`, which the save system owns:

- slot, kind, chapter id, beat id, chapter title;
- region name, day, hour, playtime;
- real date, difficulty, completion %;
- a 480×270 JPEG thumbnail, made by the same next-frame capture path as `DragonReport`, with the HUD hidden for one frame.

```
┌──────────────────────────────────────────────────────────────────────────┐
│  LOAD                         SAGA I  ·  SAGA II  ·  SAGA III   (LB/RB)  │
│  ════════◆════════                                                       │
│  ┌──────────────┐  Latest · Ch. III Sample Title · Sample Isle · Day 6   │
│  │  [thumb]     │  ───────────────────────────────────────────────────   │
│  └──────────────┘  ◆ Latest            Sample Isle        2 h ago        │
│                      Rest · Sample Lair                    Yesterday      │
│  Chapter III         Auto                                   2 h ago       │
│  Day 6 · 7 h 12 m    Auto                                   3 h ago       │
│  Watchful · 38 %     Manual · "before the camp"             Sat 14:02     │
│                                                                          │
│  [A] Load   [X] Delete   [Y] Rename (manual)   [B] Back                  │
└──────────────────────────────────────────────────────────────────────────┘
```

- Deleting needs **hold A for 0.8 s** in a modal.
- The list is `SListView`, virtualised; rows are 44 px.
- The thumbnail crossfades on focus change over 200 ms.

### 3.6 Chapters (replay)

- A horizontal strip of **picture-stone cards**: keyhole-silhouette frames, 300×420, with the art clipped to the stone shape. LB/RB or the D-pad moves along the strip.
- Card art comes from `Content/UI/Chapters/ChNN.jpg`, rendered by a `-AutoShot` run of planned chapter vistas (§14.5). There is no hand art.
- Each card shows: the numeral (Marcellus, Roman: "III"), the title, a one-line blurb that is **hidden until the chapter is reached**, and a status. Locked is a ring-chain glyph with the art desaturated to 0 and darkened to 35%. The others are Played and Done (Moss knot).
- Each card counts lore, wildlife and folk entries found in that chapter (e.g. "Lore 4/7").
- Replaying asks: "Replay keeps your Saga's discoveries; story choices in replays do not change your Saga."

### 3.7 Open Skies (free flight)

- The existing sandbox. It has no hunters unless the "Hunters roam" toggle is on.
- The **Weather & Time page lives only here** (in Journey) and in photo mode. It is gone from Saga mode, which fixes the "debug cheats ship" pitfall.
- It has its own fog of war and discovery, kept separately from the Sagas.

### 3.8 Credits

- A vertical scroll at 40 px/s. Hold A for 4×. B exits.
- Sections are separated by the rule.
- Must list:
  - Fulonimation Studios (dragon model and rig; moved here from Settings);
  - Poly Haven (CC0 assets);
  - the Barlow, Marcellus, EB Garamond and Noto fonts (OFL);
  - Unreal Engine.
- After the final chapter, the credits roll over the flyover, then return to Journey with "Fly on".

---

## 4. Pause hub (Hall register)

The hub is one screen with 7 tabs. The world is paused, blurred (`SBackgroundBlur` strength 8, or 0 on Low quality) and dimmed by `Scrim`.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│ [LB]  JOURNEY   CHART   SAGA   FOLK   WILDLIFE   LORE   SETTINGS  [RB]  Day 6 · 18:20 │
│ ─────────────────◆──────────────────────────────────────────────────────────────── │
│                 (knot slides under active tab, 280 ms)                              │
│                                                                                    │
│                         content area 1680 × 820 (safe-area inset)                  │
│                                                                                    │
│ ────────────────────────────────────────────────────────────────────────────────── │
│ [A] Select  [B] Resume  [X] …  [Y] …                       (action bar, per page)  │
└──────────────────────────────────────────────────────────────────────────────────┘
 Tabs: H3 20 px, gap 44 px, centred. Active: Frost with the bronze knot under it; inactive: Mist.
 New-content dot: a 6 px Woad diamond after the tab name, until that tab is opened.
```

### 4.1 Journey (the pause page)

```
┌───────────────────────────────┬──────────────────────────────────────────────┐
│ ◆ RESUME                      │  CHAPTER III · SAMPLE TITLE   (Eyebrow)       │
│   SAVE                        │  Follow the smoke to the shore   (H2)         │
│   LOAD                        │  The cookfires along the bay. (Prose italic)  │
│   RESTART FROM CHECKPOINT     │  ─────────────                                │
│   REST (at a lair only)       │  CONDITION                                    │
│   OPEN SKIES: SKY & TIME *    │  Vigour ▮▮▮▮▮▮▮▮▯▯  Bind ▯▯▯▯▯▯▯▯▯▯          │
│   DRAGON (appearance)         │  Torn membrane (left) · heals in 2 h rest     │
│   QUIT TO TITLE               │  ─────────────                                │
│   QUIT TO DESKTOP             │  THIS SAGA   Day 6 · 7 h 12 m · charted 38 %  │
│                               │  Folk 11 · Wildlife 14/31 · Lore 9/40         │
└───────────────────────────────┴──────────────────────────────────────────────┘
 * Open Skies only.
```

- **Save** is refused, with a reason, when hunters are roused, while bound or in captivity, or during a cutscene: "You can't save while you're being hunted."
- **Rest** works only at a lair. It shows a dial: Dawn / Noon / Dusk / Night. The Veil plays a 4 s time-lapse, saves a rest-save and heals injuries.
- **Dragon** holds the tail-fin picker (it moves here from Settings) and any other cosmetics the story unlocks.
- Both Quit options confirm with a modal that shows how long ago the last save was.

### 4.2 Settings (the hub tab, also reachable from the main menu)

The left list holds the categories and the right pane holds the rows.

- **Each row has a description** (Small, Faint) at the bottom of the pane while it is focused.
- **Pad-first controls:** `SDragonChoice` (◄ value ►) replaces the segmented buttons. Sliders step 5% on the D-pad (1% while holding X). A changed row shows a "Reset" chip.
- Rows are 52 px tall, and the value column starts at 60% of the pane width.

| Category | Rows (default) |
|---|---|
| **Gameplay** | The Hunt (Watchful) and Custom sliders · Guidance (Marked / Told) · Snare struggle (Alternate / Hold-assist / Auto) · Landing assist (On) · Aim assist (Light) · Camera auto-trail delay (0.7 s, 0.3-3) · Camera distance (100%, 70-140%) · Units (§16 Q5) · Clock (24 h / 12 h) |
| **HUD** | HUD mode (Contextual / Full / Minimal / Off) · Per element (Compass, Objective, Instruments, Condition, Hunter markers, Threat ring, Prompts, Minimap): Auto / Always / Never · Minimap (Off) · Compass (Auto) · Hunter vision cones on foot (On) · Exposure eye (Auto) · Reticle (Aim only / Always / Dot) · UI scale (100%, 80-150) · HUD safe area (100%, 85-100) · Ultrawide HUD (Full width / 16:9) |
| **Display** | Quality preset (the existing five) · Render resolution (existing) · Upscaler (TSR) · Frame limit (Auto pacer, 30, 60, 120, Off) · VSync · Field of view (90°, 70-110) · Motion blur (50%) · Camera shake (100%) · Film grain (Off) · Brightness calibration screen · Fullscreen mode |
| **Audio** | Master · Music · Effects · World · Voices · UI (0-100%) · Dynamic range (Wide / Night) · Mono · Subtitle sound cues ([wingbeats], [horn]) |
| **Controls** | Device tabs KB/M and Gamepad. Rebinding table (§12), mouse sensitivity (existing), invert Y (existing, per device), stick dead zones (inner 0.12, outer 0.95), trigger threshold, take-off trigger point 0.6, double-tap window 0.32 s, Toggle/Hold per hold-action (land, aim, sprint, interact), vibration (100%), button-prompt style (Auto / KB / Xbox / PlayStation), confirm button (Cross / Circle) |
| **Accessibility** | Subtitles (On) · size (M) · background (55%, 0-100) · speaker names (On) · speaker colours (On) · direction arrows (On) · ambient chatter subtitles (Near only) · Colour-blind mode (Off / Protan / Deutan / Tritan) · High-contrast HUD · Reduce motion · Reduce flashes (lightning flash ×0.3, no full-screen flashes) · Hold-to-press → Toggle (all) · Slow time on snare (Off / 50%) · Menu narration (Off; stretch §16) · Text scale (100%) |
| **Data & privacy** | Send crash reports (**Off** by default) · F8 reports (Off) · Clear the chart's fog (dev) · Credits |

**Brightness calibration** (first launch and on demand): three knot images at 1%, 5% and 12% luminance. The player adjusts exposure bias (`r.TonemapperGamma` / an auto-exposure bias on the camera's post process, ±1 EV) until the faintest one is just visible.

---

## 5. Flight HUD (Sky register): `SDragonHudLayer`

### 5.1 Layout at 1920×1080

The safe area is 64 px left and right and 44 px top and bottom, multiplied by the safe-area setting.

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ Sample Isle                  W ·|· NW ·|·· N ··|·· NE ·|· E      ◇ 2.4 km     06:40      │
│ ─────◆ overhead              ═════════════◆═════════════  (640)              Fair  ≋    │
│                                       014                                              │
│                         ── CHAPTER III · SAMPLE TITLE ──                               │
│                          Follow the smoke to the shore                   ┌ toast ──────┐│
│                       the cookfires along the bay   ·  2.4 km            │ ◆ Discovered ││
│                                                                          │ Sample Falls ││
│                                                                          └──────────────┘│
│        (world: hunter eye marks · objective ring · pins)                                │
│                         ╭─ threat ring r = 0.22 H (only when threatened) ─╮            │
│                                         ·  (reticle when aiming)                       │
│                                     ‿‿‿‿‿‿  stamina arc                                 │
│                                                                                        │
│                               ┌ prompt pill ───────────────┐                           │
│                               │ ◆ Hold [R] Land            │                           │
│                               └────────────────────────────┘                           │
│                  ASA: "Did you see that, over the water?"  (subtitle, 2 lines max)      │
│  ✦ ◆◆◆◆◆◇  GLIDE                                                      VIGOUR ▮▮▮▮▮▮▮▯ │
│  │ 142 MPH                                                            BIND ╳╳╳▯▯▯▯▯▯▯ │
│  │ ALT 420 m   GROUND 88 m                                        ⟨torn⟩ ⟨bruised⟩     │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

Vertical bands, in reference pixels:

| Element | Position |
|---|---|
| Region, compass, clock | y 28-90 |
| Objective block | y 112-190, centred, max width 820 |
| Toasts | right column, x from 1520, starting at y 230 |
| Prompt | baseline y 0.74H (800) |
| Subtitles | bottom of block at y 0.905H (977), width ≤ 1000, centred |
| Instruments | bottom-left, x 64-430, y 886-1036 |
| Condition | bottom-right, x 1500-1856, y 930-1036 |

### 5.2 Context fade ("minimal diegetic")

Each element has a *presence target* from 0 to 1 that the context table sets. Alpha eases toward the target: up at `HudIn`, down at `HudOut`, after a hold delay.

| Context (highest wins) | Compass | Objective | Instruments | Condition | Threat UI | Notes |
|---|---|---|---|---|---|---|
| Cutscene / dialogue focus | 0 | 0 | 0 | 0 | 0 | subtitles only |
| **Bound** (snared, pinned) | 0.4 | 0 | 0.6 | 1 | 1 | struggle widget, centre |
| **Hunted** (any hunter alert, or a projectile in flight) | 1 + tint | collapsed line | 1 | 1 | 1 | |
| Near people (< 600 m of a hunter or settlement) | 0.8 | collapsed | 0.7 | if not nominal | eye marks | exposure eye |
| Aiming | 0.5 | 0 | 0 | 0.6 | as is | plasma ticks round the reticle |
| Manoeuvring (Δspeed > 15% in 1 s, AGL < 60 m, a roll or knife edge, stamina use, mode change) | 0.8 | collapsed | 1 (hold 6 s) | if not nominal | — | |
| Grounded / walking | 0.6 | collapsed | ground set | if not nominal | — | the ground set drops MPH and shows the gait name only |
| Objective changed (8 s) or within 1 km of the objective | 1 | full | — | — | — | |
| **Calm cruise** (none of the above for 6 s) | 0.35 → 0 after 20 s (Minimal: 0) | hidden after 30 s | 0 | 0 | — | Glance or any context brings them back |

Two rules govern "nominal":

- **Condition** is nominal when vigour > 99%, bind is 0 and there are no injuries. In that state the cluster is not drawn at all.
- **Instruments** are always drawn while plasma is below 6 or recharging.

The HUD modes reshape this table:

- **Full:** every target is at least 0.85.
- **Minimal:** compass, objective and instruments are capped at their context value with calm at 0.
- **Off:** only the struggle widget, prompts, subtitles and the threat ring are drawn.

### 5.3 Compass ribbon

- Centred, y=28. Span 640 px for 110° (5.82 px per degree). The edges fade quadratically, as today.
- The `Rule.png` base is tinted Bronze @ 0.85.
- Ticks every 15°. Intercardinal labels are 17 px CondBold. Cardinals are 27 px Marcellus, with N in Bronze.
- The heading reads as 3 digits under the ribbon (17 px).
- **Markers ride above the rule** at y=8. Icons are 14 px.

| Marker | Rule |
|---|---|
| Objective | Ember ring, plus a distance pill underneath ("2.4 km"; metres under 1 km, km to one decimal otherwise). An ▲ or ▼ caret when |Δh| > 80 m |
| Tracked custom pin | Ember diamond |
| Places within 3 km | Woad dot plus a hover name when centred ±4° |
| Lairs | knot glyph, Bronze |
| **Hunter threat** | a Madder tick at the bearing of every alert hunter or source of incoming fire. Heard-only threats (horns, shouts) leave a 10 s fading Amber tick |

- Off-range markers clamp to the ribbon end with a ‹ or › caret, sorted by priority. At most 2 per side.
- **Wind:** a 22 px streamer on the ribbon at the wind bearing (`ADragonSky` wind), in Mist @ 0.5, shown only when wind is above 6 m/s. Useful, and quiet.
- **Roused tint:** when the local alarm is up, the ribbon rule turns Madder and a 120 px timer hairline under the heading drains over the alarm time (14 s default).

### 5.4 Objective tracker (three layers: why, what, how)

- **Full** (8 s after a change, or within 1 km): the ones shown below.
- **Collapsed:** the line alone at H2×0.8, alpha 0.7.
- **Hidden:** under calm cruise.
- **Complete:** the line turns Ember, a ✓ knot draws on, it holds 1.4 s, then collapses into the next objective's slide-in.
- **Told guidance:** the distance pill is replaced by the `Directions` line in ProseItalic 19, and the objective never shows a distance.

```
                ── CHAPTER III · SAMPLE TITLE ──          Eyebrow 14 · rules ink-drawn either side
                 Follow the smoke to the shore             H2 28 Frost
             the cookfires along the bay   ◇ 2.4 km        Prose italic 19 Mist · distance pill
```

**Hint escalation** (from the web game's search beats). The story director drives the data; the HUD only renders it.

| After | Behaviour |
|---|---|
| 30 s searching | the sub-line gets a compass-side hint |
| 60 s | the marker (or, under Told, the chart circle) moves onto the true spot |
| any time | warmth words replace the sub-line: "Lower", "Close", "Somewhere under this wood" |

### 5.5 World markers (projected)

Positions are projected in `UDragonUISubsystem::Tick` (game thread, before Slate paints) with `ULocalPlayer::GetProjectionData` and `ProjectWorldToScreen`.

- **Objective ring.** 24 px, breathing, Ember.
  - The distance label sits under it (Numeral 17).
  - Hidden within 40 m, or when its radius covers the camera.
  - **Off-screen:** it pins to the safe box (64 px sides, 150 px top and bottom) **along the ray from the screen centre**, with a rotated chevron. The label hugs inward. This is the web game's rule.
- **Pins and places:** 14 px icons. They appear only when within 1.5 km and inside the camera's FOV ±10°. Distance fade runs from 1.0 at 300 m to 0 at 1.5 km.
- **Hunter awareness marks:** §6.6.
- **Occlusion:** a marker behind terrain (checked with `WS->HeightAt` ray-march, 12 steps, once every 0.2 s per marker) draws at 35% alpha with no label. **Never `SolidAtM`** (pitfall: trace cost).
- **Budget:** 24 hunter marks plus 16 other markers at most. Nearest first.

### 5.6 Instruments (bottom-left)

The current block is kept, with these changes:

- The plasma diamonds show **recharge progress**. The next empty diamond fills bottom-up in Plasma @ 0.5 over the 2.6 s recharge.
- When all 6 are spent, the row flashes Madder once (200 ms), and the reticle ring shows the same.
- **The speed unit follows the Units setting.** The unit label is Micro 13.
- When burst or turbo is active, the speed number tints Ember and the mode reads "FLAT OUT".
- The mode name comes from `GetModeName()`.
- ALT and GROUND stay. GROUND turns Amber below 20 m when not landing.
- The "Esc Menu / Tab Chart" hint and the "F1 Controls" hint are **removed**. They become first-run tutorial prompts (§7.3).

### 5.7 Stamina (wing stamina: knife edge, roll)

- A 160 px arc, 3 px thick, centred under the screen centre at y=0.585H. It spans 140°, opening upward like a smile under the dragon.
- Frost when full, draining toward Bronze, and **Madder when spent** (blinking at 2 Hz until 25%).
- It appears when stamina drops below 100%. It hides 1.2 s after refilling.
- Arc length is proportional to the 3 s pool. A roll's 0.85 s cost reads as a visible bite.

### 5.8 Reticle (aim)

- The current 4-arc ring at 18 px, plus a dot.
- When aiming, **6 plasma ticks** sit outside the ring at radius 26 px, at 60° steps, filled to match the charges.
- If `AimPointM` lands on a person, the ring shows a Madder inner dash with "No" semantics, and **plasma does not fire at people** if the gameplay design keeps a no-harm rule. Otherwise it shows a Moss "stun" mark. The gameplay doc decides; the UI shows both states.

### 5.9 Prompts (priority queue)

`FUiPrompt { Text, Action, Hold 0..1, bBlocked, Reason, Priority }`. Priorities:

| Priority | Kind |
|---|---|
| 0 | Struggle (owned by the struggle widget) |
| 1 | Story interact |
| 2 | Landing / take-off / swim |
| 3 | Tutorial |
| 4 | World edge |

- **One primary pill** shows at y=0.74H. A secondary prompt shows at 70% scale under it.
- The pawn's existing `GetPrompt()` becomes a priority-2 source.
- **Pill:** Body 19, `[glyph] verb`, with 18 px horizontal padding, on black @ 0.32 with Bronze diamond end-caps (as today).
- **Hold progress:** an Ember hairline fills along the bottom edge.
- **Blocked:** Mist text with a Madder left cap. The reason is shown with the key that fixes it, e.g. "Too fast to land: slow down [S]".

### 5.10 Toasts

- A right-hand column of up to 3 visible. Each is 4 s (8 s for Discovery). The width is 336 px.
- **Duplicates merge** with a ×N counter. With more than 2 queued, each toast's display time shrinks to ≤ 0.9 s.
- They slide in from +24 px over 200 ms and fade out over 400 ms.

| Kind | Left knot colour | Line 1 (H3 18) | Line 2 (Small) |
|---|---|---|---|
| Discovery | Woad | place name | gloss, "Added to the chart" |
| Saga | Bronze | "The Saga grows" | entry title · [N] |
| Wildlife / Folk / Lore | Moss / Bronze / Woad | entry title | "New entry" or "Entry updated" |
| Condition | Madder | "Torn membrane" | "Slower climbs until you rest" |
| Freed | Moss | "3 of 12 cages open" | — |
| Hint | Mist | the text | — |

**Autosave** is never a toast. It shows as a 24 px knot spinning one turn per 6 s, bottom-right above the condition cluster, with Micro "SAVING". It shows for at least 1.2 s.

### 5.11 Region and chapter banners

- **Region (first visit):**
  - the name in Banner 54 at y=0.20H;
  - the gloss (e.g. "the seal skerry", from the story team's `Places.csv`) in ProseItalic 22;
  - the rule ink-draws in;
  - a "Discovered" eyebrow, plus `Discovery` sound, plus a chart reveal stamp.
  - It runs 600 ms in, holds 3.2 s and takes 1.2 s out.
- **Region (repeat visit):** 40 px, no gloss, 2.5 s. It is suppressed if the region was visited within the last 10 minutes.
- **Chapter card:** the letterbox bars come in, then "CHAPTER III" (Eyebrow, with letter-spacing collapsing from 600 to 240 over 1.6 s) and the title in Banner, which fades up through a 6 px blur (an `SBackgroundBlur`-free fake: three offset copies at 0.2 alpha converging). It runs 4.2 s in total. The objective is hidden while it shows.

### 5.12 Subtitles and speaker cards

The dragon never speaks. People do. There are **no dialogue choices**: interaction with people is behavioural (approach, wait, lower the head, back away) and goes through prompts.

- **Block:** centred, at most 2 lines and 1000 px wide. Lines split at 42 characters.
- **Text:** Subtitle face. The speaker name prefix is in the speaker's colour, from a 6-colour set that avoids the threat tokens.
- **Background:** black at the chosen opacity (55%), with 12 px padding, 4 px radius.
- **Direction:** when the speaker is off-screen, a ‹ or › chevron appears at the block's edge.
- **Distance:**
  - beyond 35 m, lines are tagged *[distant]* in Faint;
  - beyond 80 m, ambient chatter shows only if "Ambient chatter subtitles" is set to All;
  - story lines always show.
- **Timing:** each line shows for `max(1.6 s, 0.065 s per character + 0.6 s)` or the voice-clip length, whichever is longer. There are no voice assets yet, so the length is computed.
- **Queue:** at most 2 lines on screen. The oldest line is pushed up and fades out over 300 ms.
- **Speaker card:** shown the first time a named character speaks in a scene. It sits above the subtitle block, left-aligned, 420×72.
  - The character's sigil (a 40 px icon from `Icons.png`), the name in H3 22 and a role line in Small (e.g. "Net-maker of Sample Bay").
  - It holds 3.5 s.
  - Each new name also opens a Folk entry.
- **Sound captions** (accessibility): [distant horn], [wingbeats], [snare whistling], [rope creaks], shown in brackets in Faint italic.
- **Language:** if the story uses an in-world tongue, lines carry a tag such as `*in the old tongue*` before the translation. The UI supports a `Tag` field.

### 5.13 Letterbox and cutscene furniture

- Bars take 11% of H each and slide in over 600 ms (Reduce Motion: fade).
- **Hold to skip:** the prompt appears bottom-right 0.9 s in. Hold Space, Esc, Enter or A for 0.55 s; a ring fills around the glyph.
- Subtitles move up to sit inside the frame, at the bar edge minus 24 px.

---

## 6. Hunt UI: threat, awareness, capture

All of this reads from `FUiHuntView`, which the hunter director fills every frame (§14.4).

### 6.1 Awareness marks over hunters

The mark is an **almond-eye glyph** (an original Pictish-style eye with a lid line) at head height plus 0.6 m. It is 18-28 px depending on distance (28 px at ≤ 40 m, 18 px at ≥ 300 m) and shown within 480 m, up to 24 at once.

| State | Shape | Colour | Motion |
|---|---|---|---|
| Calm | not drawn (or a 6 px Faint dot within 60 m when on foot) | — | — |
| Suspicious (0.3 ≤ awareness < 1) | an eye outline whose **iris fills bottom-up** with awareness | Amber | none |
| Investigating / searching | half-lidded eye plus a sweeping arc above it, rotating ±40° | Amber | arc sweeps at 0.8 Hz |
| Alert | open eye with 6 outward spikes ("!") | Madder | pops in at scale 1.25→1, then pulses at 2 Hz |
| Knocked down / scattered (non-lethal) | closed eye with 3 small diamonds circling it | Mist | slow 0.5 Hz breathe |
| Ballista crew aiming | the alert eye plus a **bolt line** from the crew toward the dragon | Madder | flashes at 2 Hz, then 6 Hz in the last 0.6 s |

- Shape carries the meaning by itself, so the marks still read in colour-blind modes.
- A mark behind terrain draws at 35% alpha.

### 6.2 Threat ring (off-screen awareness)

- An invisible ring at radius 0.22H around the screen centre. It appears only while a hunter with awareness ≥ 0.3 is off-screen or behind.
- Each such hunter adds an **arc segment** at its screen-space bearing, 4 px thick.
- The segment's length is 8° plus 22° × awareness.
- Its colour follows the state (Amber or Madder) and its alpha is `0.4 + 0.6 × awareness`.
- Segments within 12° of each other merge. At most 8 show.

### 6.3 Incoming fire (bola, net, dart, ballista net)

For each projectile aimed at the dragon with time-to-impact (TTI) ≤ 2.5 s:

- A **chevron** sits on the threat ring at its bearing. A **closing ring** around the chevron shrinks from 48 px to 12 px as TTI goes from 2.5 s to 0.
- Colour: Madder for bolas and nets, Amber for darts.
- On-screen projectiles get a thin Madder hairline lead, 0.4 s ahead of the projectile.
- The **first ever** incoming shot pauses into a tutorial prompt: "Double-tap [Q] or [E] to roll clear" (slow motion at 30% for 1.2 s, the only time-dilation tutorial).
- Audio: a spatialised whoosh (gameplay side). Rumble: light, 0.15, ramping to TTI.

### 6.4 Exposure eye (stealth read)

- **Where:** a small 30 px eye to the right of the plasma row. It is shown only in the "Near people" context or while on foot within 600 m of a hunter.
- **What it shows:** the dragon's *exposure*, a measure that does not depend on any viewer: light × size × motion × cover, the same terms the hunter perception model uses minus field of view and distance.

| Exposure | Eye | Meaning |
|---|---|---|
| < 0.15 | closed | Hidden |
| 0.15-0.45 | lidded | Shadowed |
| 0.45-0.8 | open | Seen if watched |
| > 0.8 | open with rays | Lit |

- A small flame tick appears beside it when the dragon stands within a light source's radius. That is the cue that snuffing lights helps.
- **Vision cones on foot** (setting on by default): ground fans 30 m long in front of up to 24 hunters within 90 m. They are pale blue-grey when calm, Amber when suspicious and Madder when alert. These are world decals, so the gameplay system draws them; the UI owns only the colours.

### 6.5 Condition cluster (bottom-right): vigour, bind, injuries

- **Vigour** replaces health: exhaustion, not death.
  - A bar 220×4 in Frost, with a **ghost bar** (Madder @ 0.5) that holds 0.6 s and then drains at 40%/s.
  - Below 30% it turns Madder and the label reads "SPENT".
  - While regenerating, a "mending" Moss hairline shimmer runs along it.
- **Bind** (entanglement from bola, net and dart hits) has 10 segments, drawn as **crossed cords** (a ╳ glyph per segment) in Rope.
  - At 8 segments or more they tighten (the segments slide closer by 2 px each) and turn Madder.
  - At 100 the dragon is pinned, which triggers capture.
  - It decays when he is free (rate set by gameplay; 6/s after 5 s without a hit).
- **Injuries:** a row of 24 px glyphs, each with a radial timer.

| Glyph | Effect shown in the tooltip (Journey and condition panel) |
|---|---|
| Torn membrane (wing with a notch) | −15% max speed, −30% climb |
| Bruised (cracked circle) | slower stamina refill |
| Dazed / sedated (spiral) | input lag plus a screen-edge blur. The post-process effect is gameplay's; the UI shows the glyph |
| Soaked (droplet) | after a long swim; slower take-off |

### 6.6 Struggle widget (snared and pinned)

**Snared** (bound wings in flight, 4 s base):

- A **rope ring** 120 px across at y=0.62H, centred, with 3 knots spaced on it.
- The remaining snare time drains the ring clockwise.
- The input chip under it shows `[A] ◄ ► [D]` (pad: `LS ◄ ►`). The side that is *expected next* glows Ember at the reversal moment.
- Each successful reversal (each one removes 0.62 s) **unties a knot**: the knot unravels into 3 fibre lines over 200 ms, with rumble (0.25 low, 80 ms) and a rope-creak click.
- When the snare ends, the ring snaps open and fades out over 300 ms.
- Accessibility modes: **Hold-assist** (hold either turn key to struggle at 50% efficiency) and **Auto** (struggles by itself at 40%).

**Pinned** (grounded under nets in a camp; the gameplay doc defines the counters):

- A **200 px rope ring** with a tightening bind arc (Madder) that shows how close capture is.
- Up to 3 action chips around it, e.g. `Thrash ◄►`, `Spit fire [LMB] to scatter`, `Heave [Space]`. Each chip has its own cooldown arc.
- The rest of the HUD drops to 0.4 alpha.

### 6.7 Taken (capture is not death)

1. On capture the screen desaturates to 20% over 1.2 s through the camera post process.
2. A **rope-vignette** border (`RopeEdge.png`) closes from 0 to an 18% inset, with a heartbeat (synthesised 50 Hz thump).
3. Then a fade to `Night` over 0.8 s.

The card:

```
┌──────────────────────────────────────────────────────────────────────────┐
│                                                                          │
│                              TAKEN                   (Banner 54, Frost)  │
│                       ══════════◆══════════                              │
│        "Sample prose line from the story team, one or two lines,         │
│         about rope and iron and the slot of sky above."  (Prose italic)  │
│                                                                          │
│                ◆ BREAK FREE           (continue into the captivity escape)│
│                  RETURN TO LAST REST  (hold 0.6 s; loads the rest-save)   │
│                                                                          │
│                  Times taken this saga: 2                (Small, Faint)  │
└──────────────────────────────────────────────────────────────────────────┘
```

**Captivity HUD:** the "Captive" context. There are no flight instruments. It shows the struggle and attempt chips, guard awareness marks, prompts and the exposure eye.

---

## 7. Tutorials and onboarding

### 7.1 First minute

There are no text walls. Prompts teach each verb when it first becomes relevant:

- **Climb:** "Hold [Space] to climb", shown at AGL < 40 m in the first 60 s.
- **Speed:** "[W] faster", shown if speed stays under cruise for 10 s.
- **Land:** "Hold [R] to land", the first time `CheckLanding` would have allowed it.

Each prompt retires after the action has been done 3 times.

### 7.2 Hunt verbs

These are taught at the first instance in the story: roll on the first incoming shot, struggle on the first snare, snuffing lights at the first camp at night, the exposure eye at the first approach on foot.

### 7.3 "Controls" reference

This is a Settings → Controls page, not a separate screen. The tables are **generated from the action map** (§12), so they can never drift from the real bindings again. Today `DragonHUD.cpp:578-598` is a hand-kept copy.

---

## 8. The Chart (Codex register): `SDragonChart`

### 8.1 Two styles: Ink (default) and Eagle

- **Ink** (new, baked by `map.py --style ink` → `Map_Ink_4096.jpg`). It is a working sea chart *inked on vellum*, built from the real heightfield:
  - vellum base with fibre noise;
  - sea in Verdigris-tinted wash with **wavy hatching** every 21 px (3-sine rules, ported from the web game's map.js);
  - land as an Ochre wash in five elevation bands with a NW hillshade at 2.6× exaggeration;
  - marching-squares contours at 0, 260, 560 and 820 m, with hand-wobble hashed by position;
  - coastline ink pooling (3 strokes);
  - peak glyphs on local maxima;
  - glaciers as blank vellum with blue-ink stipple.
  - **No runes, no cartouche, no "here be dragons" gags.** Ornament is only the frame and the rose.
- **Eagle** (the existing `Map_4096.jpg`, the modern shaded relief). It is presented as "as he sees it from high above", and toggled with [Y] in the legend. The intent of the current `map.py` survives as an option.

`map.py` also writes `Map_Blank_1024.png`, a blank vellum sheet with faint cloud whorls, used for fog (§8.2).

**Memory.** `ImportFileAsTexture2D` makes uncompressed BGRA with no mips, so a 4096² map costs **64 MB of VRAM**. Map textures therefore move to **cooked assets**:

- `BuildArchipelago -UiOnly` imports them into `/Game/UI/` as DXT1 with mips (~11 MB each), with `LODGroup=UI`.
- `/Game/UI` is added to `DirectoriesToAlwaysCook`.
- Loose-file import stays as the fallback when the asset is missing (editor-less dev).

### 8.2 Fog of war ("what he has seen")

`UDragonAtlasSubsystem` (a GameInstance subsystem) holds:

- **Explored** `uint8[1024²]` (44 m per texel) and **Sighted** `uint8[512²]`;
- the stamping logic, which runs **every 0.25 s**:
  - Explored radius `Re = clamp(350 + 1.8·AGL, 350, 3000) m`, with a soft edge over its outer 30%, max-blended.
  - Sighted radius `Rs = clamp(2500 + 8·AGL, 2500, 14000) m`, with values up to 160 of 255.
  - Both are multiplied by visibility: fog ×0.4, rain ×0.75, night ×0.6 (a moon term if the sky exposes one).
- **Rendering:** draw the map, then the fog overlay. The overlay is a `UTexture2D` of 1024² BGRA:
  - its RGB is the blank vellum, copied once;
  - its A is `1 − max(Explored, 0.45·Sighted)`, smoothed with a 3×3 blur when stamped;
  - only the dirty rectangle is re-uploaded (`UpdateTextureRegions`, typically ≤ 96×96 texels).
- **The effect:** sighted land shows faintly through a vellum veil, a "ghost sketch". Explored land is fully inked. The unknown is blank vellum.
- **Persistence:** zlib-compressed in the save (~40-120 KB). Open Skies keeps its own atlas.
- **Island names** are drawn only once the island is *discovered* (the arrival trigger). Before that, a sighted island is labelled "Unknown isle" in InkFaded italic.

### 8.3 Hunter-activity heat

- **Grid:** 64² cells (~700 m each), `float` heat.
- **Sources,** and only what the dragon has witnessed:

| Event | Heat |
|---|---|
| Hunter seen | +0.15 per hunter per minute |
| Alert or attack | +0.6 |
| Trap or snare found | +0.4 |
| Horn heard | +0.2 at the estimated bearing and distance |
| Camp scouted | 1.0, held (no decay) while the camp is active |

- It decays with a half-life of **2 in-game days**.
- **Rendering:** a CPU composite into a 1024² BGRA texture on chart open, when dirty (~8 ms on a worker). The heat is bilinearly upsampled, thresholded into 3 levels, and multiplied by a **cross-hatch** pattern (`Hatch.png`, 32 px) in MadderInk. Level 1 is single hatch, level 2 cross-hatch, level 3 dense hatch plus a stipple edge. It reads as an ink warning, not a game heat-map blob.
- It is drawn only over explored or sighted texels.
- The hover tooltip reads: "Hunters seen here 2 days ago · nets found".

### 8.4 Markers and the legend

Icons come from `Icons.png`, 64 px cells drawn in ink style. **On the Ink chart they are drawn in Ink and pigments; on Eagle they are drawn in Frost with a Night outline.**

| Layer (toggle) | Icons |
|---|---|
| Story | objective (Ember ring, breathing) · story place (keyhole stone) · search area (dashed Ember circle) |
| Places | settlement (three roofs) · lair / rest (knot in an arch) · standing stone · runestone · waterfall · hot vent · cave · wreck · tidal stack |
| Hunters | camp (unscouted "?", scouted tent-and-pole, disrupted the same with a slash, abandoned faded) · watchtower · trap or snare site (rope loop) · cage (bars; Moss when opened) · ballista (bolt) · last sighting (eye with a timestamp) · heat |
| Wildlife | per-species habitat glyphs (hoof, paw, feather, fin, seal) once the species is observed · fish shoals (seasonal) |
| Trail | dashed Madder breadcrumb: last 600 points at 2 s intervals (20 min), alpha fading with age |
| Pins | the player's own (§8.6) |
| Grid | a 5 km grid with letter and number labels (A-I / 1-9) for talking about places |

The legend is a right-hand panel listing each layer with its glyph, a show/hide toggle and a count ("Cages 5/12 opened").

### 8.5 Layout and controls

```
┌──────────────────────────────────────────────────────────────────────────────────────┐
│ [LB] JOURNEY  CHART  SAGA …                                          Day 6 · 18:20   │
│ ┌──────────────────────────────────────────────────────────┐ ┌─────────────────────┐ │
│ │  vellum sheet with deckled edge (InkEdge mask)           │ │ SAMPLE ISLE         │ │
│ │                                                          │ │ the seal skerry     │ │
│ │        ~~~~ hatched sea ~~~~      ◎ objective             │ │ Highest 612 m       │ │
│ │     ▲ peaks   ╱╲ contours          ⌂ settlement          │ │ 4.1 km · bearing 042│ │
│ │       ░░░ heat hatching          ✕ snare site            │ │ Hunters seen 2 d ago│ │
│ │   ◇ pin "nest?"                    ➤ dragon + heading     │ │ Wildlife: seals,    │ │
│ │                                                          │ │  ravens             │ │
│ │  (unexplored: blank vellum)          rose (Ring+Knot) ⊛  │ │ Saga: "The Salt..." │ │
│ │  ├── 2 km ──┤ scale                                       │ │ [Y] Track  [X] Pin  │ │
│ └──────────────────────────────────────────────────────────┘ ├─────────────────────┤ │
│                                                             │ LEGEND  (toggles)    │ │
│                                                             │ ◆ Story  ◆ Places …  │ │
│                                                             └─────────────────────┘ │
│ [LS] Cursor [RS] Pan [LT/RT] Zoom [A] Inspect [X] Pin [Y] Track [R3] Me [L3] Ink/Eagle │
└──────────────────────────────────────────────────────────────────────────────────────┘
 Sheet: square, side = min(H×0.80, W−520−margins). Side panel 380 px. On 21:9 the sheet stays square and the panel widens to 460.
```

**Zoom:** 1-8× (above 8× the 4096 bake is softer than 1.8 px per texel), smooth, at 1.25× per wheel notch. On a pad, the triggers zoom continuously at 1.8× per second. Zoom anchors on the cursor.

**Mouse:** drag to pan, as today.

**Pad cursor:**

- The left stick drives a virtual cursor at `380·d² px/s`, accelerating to 1100 after a 0.6 s hold.
- **Magnetism:** within 28 px of a marker the cursor runs at 50% speed and snaps to the marker on release.
- The right stick pans at 900 px/s at full deflection.

**Labels** are drawn live (crisp and localisable):

- Island names are sized by radius (15-30 px Marcellus) with an Ink halo, as today.
- Settlements are 14 px, shown at zoom ≥ 2×. Minor places are 12 px, at zoom ≥ 4×.
- A greedy collision pass hides labels that would overlap, keeping larger islands first.

**The dragon glyph:** an Ink arrowhead with a Bronze edge, a pulse ring and a heading needle, all kept from today. On open, the chart centres on the dragon at zoom 2× (today it opens at 1×).

**Readout** under the sheet (Small): "Over Sample Isle · heading 042 · alt 420 m · 4.1 km to objective".

### 8.6 Custom pins and waypoint

- **[X]** on empty vellum places a pin and opens a small radial picker: 8 shapes (stone, eye, knot, flame, tree, wave, question, cross) × 4 inks (Ink, Woad, Madder, Ochre).
- On KB/M, Enter or a click lets you type a label of up to 24 characters. The pad gets 8 preset labels ("nest?", "camp", "fish", "view", "cave", "come back", "danger", "rest").
- **Limit: 64 pins.** [X] on an existing pin removes it.
- **[Y] Track** makes the selected pin, place or story marker *the* tracked waypoint. That means an Ember marker in the world and on the compass, and the objective block shows "Tracking: nest?".
- One tracked item at a time. Story objectives re-take tracking when they change, unless the player has tracked something within the last 2 minutes.

### 8.7 Minimap (optional, off by default)

- A 200 px heading-up disc, top-right, cut from the active style. The clock and weather move under it.
- **Range law** (from the web game): ease toward `900 + min(1500, 9·speed + 2·AGL)` m in flight, or 480 m on foot.
- Shows: fog, markers, hunters within range as a dot plus a facing tick coloured by state, rotating N/E/S/W letters, and an off-disc objective pinned to the rim with its distance.
- Implementation: the same `SDragonChart` painter in disc mode, with `MakeCustomVerts` for a 64-segment circle fan sampling the map UVs, and the fog drawn the same way.

---

## 9. Saga (the journal) and the codex

**Layout for every codex tab:** a left list of 420 px, and a right **vellum leaf** of up to 1180×780. The leaf has `InkEdge.png` deckles, a 4 px shadow and a gutter shade. Text inside is Ink on Vellum, Prose 21, at most 68 characters per line, with `SScrollBox` pages.

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│ [LB] JOURNEY  CHART  SAGA  FOLK  WILDLIFE  LORE  SETTINGS [RB]                    │
│ ┌───────────────────────┐ ┌─────────────────────────────────────────────────────┐ │
│ │ I   Sample Title    ✓ │ │  ╭ sketch (640×360, ink-filtered capture) ╮         │ │
│ │ II  Sample Title    ✓ │ │  ╰────────────────────────────────────────╯         │ │
│ │◆III Sample Title      │ │  CHAPTER III · SAMPLE TITLE      (WoadInk eyebrow)   │ │
│ │   · The cookfires  ◆  │ │                                                     │ │
│ │   · A rope in the sea │ │  Past-tense saga prose, written in the voice of a   │ │
│ │ IV  ?                 │ │  teller, one entry per beat… (Prose 21, Ink)         │ │
│ │                       │ │                                                     │ │
│ │                       │ │  ── NOW ──                                          │ │
│ │                       │ │  Follow the smoke to the shore. [Y] Show on chart    │ │
│ └───────────────────────┘ └─────────────────────────────────────────────────────┘ │
│ [A] Read  [Y] Show on chart  [Z/C] Prev/next page  [B] Back                        │
└──────────────────────────────────────────────────────────────────────────────────┘
```

### 9.1 Saga tab

- Chapters, each containing beats. Each beat unlocks a prose entry, written by the story team, plus an optional sketch.
- The current beat ends with a **"Now"** box: the objective, the directions and a **"Show on chart"** link.
- A **"Previously"** summary (3 sentences) is shown as the first page after loading any save. It doubles as a recap card on Continue.

### 9.2 Folk tab

Sections: **Villagers**, **Hunters (people)** and **Hunters' kit**.

- **Person entry:**
  - a sketch (captured the first time they are seen within 40 m, framed on them);
  - name, role and home;
  - "What he knows of them": bullet facts that unlock;
  - an optional **trust** marker. It is a *relationships* progression; no shop, no upgrade trees. It is drawn as 5 knots filled in Ochre and is shown only for characters with a trust track in the story.
- **Hunters' kit** (net launcher, bola crew, dart-bow, ballista, hounds if any):
  - what it does, its tell (sound and silhouette), its range, and how to counter it;
  - a tactical reference, unlocked at the first encounter.

### 9.3 Wildlife tab (bestiary)

There is one dragon in the world, so this tab covers natural life only.

- **Entry:**
  - a sketch;
  - name, with an optional Old Norse or Gaelic folk name from the story team in italic;
  - habitat, with a "Show on chart" link that lights up its habitat glyphs;
  - behaviour notes;
  - a **3-step progress**: *Seen → Watched up close (approach without spooking) → Known* (a story or behaviour event, e.g. fed alongside it).
- The progress drives the Folk/Wildlife counters in Journey.

### 9.4 Lore tab

- **Places:** auto-filled on discovery, with a sketch, the gloss and a description.
- **Runestones:** the real Younger Futhark inscription (Noto Sans Runic, 28 px, WoadInk) above its transliteration and translation.
- **Objects and traditions.**
- A **"Found in"** link on each entry.

### 9.5 Records

A sub-page of Journey: days, distance flown, highest altitude, longest dive, time unseen in camps, cages opened, times taken, times escaped, places charted %.

### 9.6 New-entry flow

- Unread entries carry a Woad diamond, rolled up to the tab dot.
- Opening an entry marks it read.
- "Mark all read" is on [X].

---

## 10. Photo mode

**Entry:** F7, or hold View/Create for 0.5 s. It is allowed while flying or grounded, and refused while bound or in a cutscene ("Not now").

**World state:**

- The game is paused, using the global pause, which keeps the sky and FX state frozen.
- `ADragonPhotoCamera` (`ACameraActor`, `SetTickableWhenPaused(true)`) takes over through `SetViewTargetWithBlend(0)`. It starts at the current camera pose.
- The camera moves within **80 m** of the dragon. The minimum height is `WS->HeightAt + 1.5 m`, or the sea plus 1 m.

**Pad controls:** LS moves, RS looks, LB/RB go down/up, LT/RT roll, D-pad up/down changes FOV, A captures, Y hides the UI, B exits. KB/M: WASD, mouse, Q/E, wheel FOV.

```
┌──────────────────────────────────────────────────────────────────────────┐
│ ┌ PHOTO ─────────────┐                                       [grid 3×3]  │
│ │◆ Camera            │  FOV        ◄─────●─────►  48°                     │
│ │  Lens              │  Roll       ◄────●──────►  -4°                     │
│ │  Dragon            │  Distance   (free)                               │
│ │  Sky               │                                                  │
│ │  Grade             │                                                  │
│ │  Frame             │                                                  │
│ └────────────────────┘                                                  │
│  [A] Capture  [Y] Hide UI  [LS] Move  [RS] Look  [LB/RB] Down/Up  [B] Exit │
└──────────────────────────────────────────────────────────────────────────┘
 Panel 380 px wide, Hall glass, collapses to its tab list after 3 s without input on it.
```

| Page | Rows |
|---|---|
| Camera | FOV 10-110 · Roll ±45° · Speed |
| Lens | Focus distance (auto-picks the dragon's head) · Aperture f/1.4-f/22 (camera post-process DOF) · Exposure ±2 EV · Vignette 0-1 |
| Dragon | Expression: Neutral / Curious / Snarl / Eyes closed (the rig already drives jaw, eyes and blinks) · Wings: as is / spread / folded (grounded only) · Look at camera |
| Sky | Hour slider and weather, **restored on exit**. Re-evaluating the sky while paused needs an `ADragonSky::ApplyNow()` |
| Grade | None / Cold Sea / Peat Fire / Iron (mono, high contrast) / Vellum (sepia plus paper grain). Done with camera post-process colour grading. An "Ink" edge filter is a v2 commandlet-built PP material |
| Frame | Ratio overlay (free, 16:9, 2.39, 1.85, 4:5, 1:1) · knot border on or off · grid 3×3 / phi / off |

**Capture:** `HighResShot 2` with the UI hidden. It saves a PNG to `~/Pictures/{TITLE}/` on Mac or `Pictures\{TITLE}\` on Windows. The toast reads "Saved" with the file name. Capture is never uploaded.

### 10.3 Codex sketches (from what the player saw)

- **When:** the moment a codex subject is first framed: a person within 40 m and on screen, a species while watched, a place on discovery, or a beat end.
- **How:**
  1. Grab a 640×360 frame through the next-frame screenshot path with the HUD suppressed for that frame (the `DragonReport` mechanism).
  2. Filter it on a worker thread (`Async(EAsyncExecution::ThreadPool)`, about 15 ms): luminance → 3×3 Gaussian → Sobel edges → `ink = smoothstep(0.12, 0.35, edge)`; wash = luminance posterised to 4 levels × OchreWash.
  3. Composite onto vellum and add a deckle mask.
  4. Save a JPEG (q 85) to `Saved/SaveGames/<saga>/Sketches/<entry>.jpg`.
- **Display:** the codex loads sketches lazily as brushes and keeps at most 24 in an LRU.
- **Result:** every playthrough's journal is illustrated with *its own* moments. It needs no hand-drawn art and is unique to this game.

---

## 11. Smaller pieces

1. **Modal:** a centred Hall panel of 640×auto with a title, body and 2-3 buttons. Destructive actions need hold-to-confirm (0.8 s).
2. **Text entry** (pin labels, save names): `SEditableTextBox` styled as a hairline field. On a pad, the 8 presets are used instead. A platform virtual keyboard is out of scope.
3. **Rest dial:** see §4.1.
4. **World-edge notice:** a priority-4 prompt. "The current turns you back toward the isles."
5. **Day counter:** "Day N" comes from the story clock and is shown in the hub header and in Journey.
6. **Low-vigour feedback:** the screen-edge desaturation ramps over vigour 30→0%. It is a post-process effect (gameplay side); the UI only shows the bar and label.
7. **Discovery reveal:** on first discovery, the chart gets an "ink bloom" stamp the next time it opens. The region's fog fades out over 800 ms, and its label writes on letter by letter (25 ms per letter).
8. **Achievements-style feats:** none for now. Records cover this.
9. **Privacy:** F8 and crash uploads go to a **public ntfy topic**. Both default to **Off**, and turning them on shows a modal that says exactly what is sent.
   - The "Faaris" naming in toasts becomes generic: "Report sent".
   - The topic stays dev-only (`-Dev` or non-Shipping) unless the user decides otherwise (§16).

---

## 12. Input: action map, rebinding, glyphs

### 12.1 Action map (replaces raw-key polling)

`Public/DragonActions.h`:

```cpp
enum class EDragonAction : uint8 {
  Faster, Slower, TurnL, TurnR, Climb, Sink, Sprint, Burst, StrafeL, StrafeR,
  KnifeL, KnifeR, Land, TakeOff, Fire, Aim, FaceCamera, Recentre, BoomIn, BoomOut,
  CruiseReset, Interact, Glance, Pause, Chart, Saga, Photo, HudCycle, Count };
struct FDragonBinding { FKey Kb[2]; FKey Pad; };   // two KB/M keys, one pad key
class FDragonActions {
 public:
  static FDragonActions& Get();
  void Load(); void Save();                         // GGameUserSettingsIni [/Script/DragonFlight.DragonBindings]
  bool Down(APlayerController*, EDragonAction) const;
  bool Pressed(APlayerController*, EDragonAction) const;
  float Axis(APlayerController*, EDragonAction) const;  // analog for pad triggers and sticks
  const FDragonBinding& Binding(EDragonAction) const;
  EDragonAction Conflict(FKey, EDragonAction Ignore) const;
};
```

- The defaults copy today's pawn keys exactly: `DragonPawn.cpp:242-260` plus the alternative right-hand cluster.
- `GatherInput` and `PlayerTick` swap `IsInputKeyDown(EKeys::W)` for `Actions.Down(PC, EDragonAction::Faster)`.
- The flight model's double-tap detection still works, because it is fed the action edges.
- **Why not EnhancedInput:** its player-mappable settings need `UPlayerMappableKeySettings` and `UInputMappingContext` assets. A 200-line table gives rebinding with no assets and a small diff. EnhancedInput stays configured and unused.

### 12.2 Rebinding UI

- One row per action: name, KB 1, KB 2, Pad.
- [A] on a cell shows "Press a key… (Esc to cancel, Backspace to clear)" and captures the next key through an `IInputProcessor` (5 s timeout).
- **Conflicts** show a modal: "[Q] is used by Knife edge left. Swap?" with Swap / Cancel. Pause and Chart are protected and cannot be left unbound.
- "Reset all" is held for 0.8 s.

### 12.3 Device detection and glyphs

`FDragonInputPreprocessor : IInputProcessor` is registered with `FSlateApplication::RegisterInputPreProcessor`. It watches key, analog and mouse events:

- an analog value above 0.35 or any pad button means **Pad**;
- a key, a click or more than 4 px of mouse travel means **KBM**.

It switches after 100 ms of hysteresis and broadcasts `OnInputDeviceChanged`. **Pad family:**

- **Mac:** GameController's product category ("DualSense", "DualShock 4", "Xbox").
- **Windows:** XInput reports as Xbox. DualSense is detected only if UE's GameInput / RawInput backend exposes it. Otherwise the user sets "Button prompts: PlayStation" by hand.

`Glyphs.png` (1024×512 atlas, 64 px cells, white on alpha, drawn in `ui_art.py`) plus `Glyphs.json` (key → cell):

| Group | Glyphs |
|---|---|
| Keyboard | a blank keycap with the label drawn live in CondBold, in widths 1u, 1.5u, 2u and Space (6u) |
| Mouse | LMB, RMB, MMB, wheel up/down, move |
| Xbox | A/B/X/Y (letters in circles, monochrome, tinted), LB/RB, LT/RT, LS/RS (+ click), View, Menu, D-pad ×4 |
| PlayStation | cross, circle, square, triangle (outline shapes), L1/R1/L2/R2, L3/R3, Create, Options, touchpad, D-pad |
| Modifiers | Hold (a ring around the glyph), Double-tap ("×2" subscript), Mash/Alternate (◄►) |

- Glyphs are original drawings of generic shapes; **no platform logos**.
- Inline in text: an `SRichTextBlock` decorator `<input action="Land"/>` resolves to the current device's glyph through `FDragonGlyphDecorator` (an `ITextDecorator` that creates `SDragonGlyph`). The same markup is used by prompts, tutorials and the action bar, so every prompt updates the moment the device changes.

### 12.4 Gamepad navigation

- `FSlateApplication::SetNavigationConfig(MakeShared<FDragonNavConfig>())` maps:
  - D-pad and left stick to navigation, with an analog threshold of 0.5, a repeat delay of 0.35 s and a repeat interval of 0.09 s;
  - WASD and the arrow keys as well, except while a text box has focus;
  - Accept to A and Enter, Back to B, Esc and Backspace.
- Every screen sets its initial focus when it opens and restores the last-focused child when it is popped back to.

---

## 13. Accessibility checklist (acceptance criteria)

- [ ] Every screen is fully usable with keyboard only, mouse only, and pad only.
- [ ] No information is carried by colour alone: threat states have shapes, and bind uses cords.
- [ ] Subtitles: 4 sizes, background 0-100%, speaker names and colours, direction arrows, sound captions.
- [ ] Text at 150% scale does not clip on any screen at 1280×720 (AutoShot check).
- [ ] Reduce Motion removes all non-essential UI motion; Reduce Flashes caps lightning.
- [ ] Every hold action has a Toggle option; struggle has Hold-assist and Auto.
- [ ] The Hunt difficulty can be changed at any time with no penalty or lockout.
- [ ] Guidance Told mode has spoken-style directions for every objective (story team deliverable).
- [ ] Minimum text 13 px at 1080 (Micro), 15 px for anything sentence-like.
- [ ] Stretch: menu narration through the OS speech API (`NSSpeechSynthesizer` / SAPI). Not in v1.

---

## 14. C++ implementation plan

### 14.1 Build and config changes

- **`DragonFlight.Build.cs`:** add `"MoviePlayer"` and `"ApplicationCore"`. `Slate`, `SlateCore` and `UMG` are already present.
- **`Config/DefaultEngine.ini`:**
  - `[/Script/EngineSettings.GameMapsSettings] GameInstanceClass=/Script/DragonFlight.DragonGameInstance`;
  - `[/Script/Engine.UserInterfaceSettings] UIScaleRule=ShortestSide` plus a `UIScaleCurve` of 720→0.667, 1080→1.0, 1440→1.333 and 2160→2.0. Slate then lays out in 1080-reference units, so the `U` factor goes away;
  - `ApplicationScale` is driven by the UI-scale setting at runtime through `UUserInterfaceSettings::ApplicationScale`.
- **`Config/DefaultGame.ini`:** add `+DirectoriesToAlwaysCook=(Path="/Game/UI")`. `Content/UI` stays staged NonUFS for fonts, the JSON files and the fallback images.

### 14.2 Files

Everything goes under `Source/DragonFlight/`. There are no unity builds, so every file includes what it uses.

| File | Contents | Est. lines |
|---|---|---|
| `Public/UI/DragonUITypes.h` | `EDragonScreen`, `EDragonHubTab`, view-model structs (§14.4), `EUiSfx`, `EUiMarkerKind` | 250 |
| `Public/UI/DragonUIStyle.h`, `Private/UI/DragonUIStyle.cpp` | tokens, colour-blind remap, type styles (`FTextBlockStyle` set), font loading (composite fonts, lazy), brush cache over `UDragonUIAssets`, `Tune.json` hot reload | 450 |
| `Public/UI/DragonUIAssets.h`, `.cpp` | `UGameInstanceSubsystem` that keeps the textures rooted: cooked `/Game/UI/*` first, then loose `Content/UI/*.png/jpg`, plus the atlas tables from `Glyphs.json` and `Icons.json` | 200 |
| `Public/UI/DragonUISubsystem.h`, `Private/UI/DragonUISubsystem.cpp` | `ULocalPlayerSubsystem` + `FTickableGameObject` (tickable while paused): screen stack, input mode, pause, viewport root, per-frame view-model build and projection, toasts, subtitles, prompts queue, HUD context machine (§5.2) | 900 |
| `Private/UI/DragonPainter.h`, `.cpp` | `FDragonPainter` (`Txt`, `Digits`, `Rect`, `Line`, `Lines`, `Img`, `ImgUV`, `Diamond`, `Arc`, `Ring`, `Poly`, `Glyph`, `Panel`) over `FSlateWindowElementList`, the layer counter and geometry | 400 |
| `Private/UI/DragonInput.h`, `.cpp` | `FDragonActions` (§12.1), `FDragonInputPreprocessor`, `FDragonNavConfig`, `FDragonPointerBridge` (Mac fullscreen fallback) | 650 |
| `Private/UI/Widgets/*.h/.cpp` | `SDragonButton`, `SDragonChoice`, `SDragonSlider`, `SDragonToggle`, `SDragonTabBar`, `SDragonActionBar`, `SDragonKeyBindRow`, `SDragonGlyph` plus `FDragonGlyphDecorator`, `SDragonRule` (ink-draw), `SDragonKnotSpinner`, `SDragonPanel` (Hall), `SDragonLeaf` (Codex vellum), `SDragonModal`, `SDragonRestDial` | 1,600 |
| `Private/UI/Hud/SDragonHudLayer.h/.cpp` | the leaf widget, which calls modules in order | 200 |
| `Private/UI/Hud/HudModules.h` plus one `.cpp` per module | `FHudCompass`, `FHudRegion`, `FHudObjective`, `FHudWorldMarkers`, `FHudHuntMarks`, `FHudThreatRing`, `FHudInstruments`, `FHudStamina`, `FHudReticle`, `FHudCondition`, `FHudStruggle`, `FHudPrompts`, `FHudToasts`, `FHudSubtitles`, `FHudBanners`, `FHudLetterbox`, `FHudSaveSpinner`. Each has `Tick(const FHudCtx&, float Dt)` and `Paint(FDragonPainter&) const` | 2,000 |
| `Private/UI/Screens/*.h/.cpp` | `SDragonTitle`, `SDragonMainMenu`, `SDragonNewSaga`, `SDragonSlots`, `SDragonChapters`, `SDragonCredits`, `SDragonHub` (tabs), `SDragonJourneyPage`, `SDragonSettingsPage` (+ category panels), `SDragonCodexPage` (Saga/Folk/Wildlife/Lore templated on an entry provider), `SDragonPhotoPanel`, `SDragonTakenCard`, `SDragonVeil`, `SDragonLoadingScreen` | 2,800 |
| `Private/UI/Chart/SDragonChart.h/.cpp` | map painter (sheet, fog, heat, markers, labels with collision, dragon, rose, scale bar, cursor and magnetism, disc mode for the minimap) | 900 |
| `Public/DragonAtlasSubsystem.h`, `Private/DragonAtlasSubsystem.cpp` | fog masks and stamping, heat grid, breadcrumbs, pins, discovered set, textures (fog and heat composite), serialise | 600 |
| `Public/DragonMarkers.h`, `Private/DragonMarkers.cpp` | `UDragonMarkerSubsystem` (a `UWorldSubsystem`): `Add`, `Update`, `Remove`, `Query(Flags)`. Story, hunters, discovery and wildlife all register markers here, and the UI only reads them | 200 |
| `Private/UI/DragonSketch.h/.cpp` | frame grab, ink filter, JPEG write, LRU brush cache | 300 |
| `Public/DragonGameInstance.h`, `.cpp` | MoviePlayer hook, owner of the boot-ready flag | 120 |
| `Public/DragonPhotoCamera.h`, `Public/DragonTitleCamera.h` (+ `.cpp`) | camera actors | 450 |
| `Private/UI/DragonUIFake.cpp` | `-UiFake` view-model producer: objectives, threats, projectiles, subtitles, bind and injuries, codex entries. Lets the UI be built, shot and tested **before** the hunter and story systems exist | 350 |
| Edits | `DragonGameMode.cpp` (`SetScreen` shim, focus loss, key polling → actions, F2-F5 gated), `DragonPawn.cpp` (`GatherInput` → actions; `GetPrompt` → prompt source; `GetCondition()`), `DragonHUD.*` (shrinks to a debug overlay, then is deleted), `DragonSfx.cpp` (`Ui()` presets), `DragonPhotoDirector.*` (`FShot` gets `EDragonScreen`, `EDragonHubTab` and `bUiFake`), `DragonReport.cpp` (opt-in, generic text) | ~600 changed |

Total ≈ 13-14k new lines. That is large, but it is mostly declarative layout and a module-per-file split, which suits blind compiles.

### 14.3 Root and layering

`UDragonUISubsystem` adds a single `SDragonUIRoot` (an `SOverlay`) with `GameViewport->AddViewportWidgetContent(Root, 10)`. The overlay slots, bottom to top:

| Z | Slot |
|---|---|
| 0 | `SDragonHudLayer` (hit-test invisible) |
| 10 | letterbox |
| 20 | screen stack (`SWidgetSwitcher`-free: an overlay of live screens; only the top one is hit-testable) |
| 30 | subtitles (above menus during cutscenes, hidden in the hub) |
| 40 | toasts and modal |
| 90 | Veil |
| 100 | software cursor (`-GamePointer` / bridge) |

The root's `OnPreviewKeyDown` handles the global keys (§2.2) while UI is up. In flight they are polled through `FDragonActions` in `PlayerTick`.

### 14.4 View-model contracts

These are written by gameplay systems and read by the UI. The UI never calls into AI or story code directly.

```cpp
struct FUiObjective { FText Chapter, Line, Sub, Directions; TOptional<FVector> TargetM; float AreaRadiusM = 0;
                      bool bDone = false; uint32 Serial = 0; };
struct FUiHuntMark  { uint32 Id; FVector HeadM; float Awareness; EUiAwareness State; bool bBallistaAiming; float ReleaseIn; };
struct FUiIncoming  { uint32 Id; FVector PosM, VelMS; float TTI; EUiProjectile Kind; };
struct FUiHuntView  { TArray<FUiHuntMark> Marks; TArray<FUiIncoming> Incoming; float Exposure = 0; bool bInLight = false;
                      bool bRoused = false; float AlarmLeft = 0; TArray<float> HeardBearingsDeg; };
struct FUiCondition { float Vigour = 1, Bind = 0, Stamina = 1, SnareLeft = 0, SnareMax = 4; int32 Shots = 6; float ShotCharge = 0;
                      bool bPinned = false; TArray<FUiInjury> Injuries; };
struct FUiLine      { FText Speaker, Text, Tag; int32 ColourIdx; FVector SourceM; float Duration; bool bAmbient; };
struct FUiPrompt    { FText Text; EDragonAction Action; float Hold = -1; bool bBlocked = false; FText Reason; uint8 Priority = 2; };
```

Producers:

| Producer | Writes |
|---|---|
| Pawn | `FUiCondition` (from health/vigour, shots, flight-model snare and stamina) and prompts |
| Hunter director | `FUiHuntView` |
| Story director | `FUiObjective`, lines, chapter cards, codex unlocks |
| Atlas | discovery events |

Under `-UiFake`, `DragonUIFake.cpp` produces all of them.

### 14.5 Verification (blind dev on macOS 13.5, run on the mini or PC)

- **`-AutoShot -AutoShotOnly=ui_ -UiFake`** renders a gallery with these shots:

| Group | Shots |
|---|---|
| Front end | `ui_boot`, `ui_title_a`, `ui_title_b`, `ui_newsaga_1..4`, `ui_slots`, `ui_chapters`, `ui_credits` |
| Hub | `ui_journey`, `ui_settings_{gameplay,hud,display,audio,controls,access}` |
| Chart | `ui_chart_{ink,eagle}_{z1,z4}` |
| Codex | `ui_saga`, `ui_folk`, `ui_wild`, `ui_lore` |
| Photo and capture | `ui_photo`, `ui_taken` |
| HUD | `ui_hud_{calm,near,hunted,snared,pinned,aim,ground,subs,cutscene}` |

- Each shot is rendered at **1920×1080, 2560×1080 (21:9), 1280×800 (16:10), and 1280×720 at 150% text**: 4 × ~40 = 160 PNGs in `Saved/Screenshots/Auto/`.
- `-UiTrace` is kept and also logs focus changes.
- **`-UiNavTest`** runs scripted pad input that visits every screen and every focusable widget, then backs out to the title. It asserts that every screen can be entered and left, that focus is never null while a screen is up, and that no hidden widget is focused. It writes `Saved/UiNav.txt` with PASS/FAIL per screen.
- **Perf budget**, logged as `UI:` lines with the `Perf:` line:
  - HUD paint ≤ 0.25 ms on the game thread and ≤ 600 draw elements in the "hunted" state;
  - chart open ≤ 50 ms;
  - fog stamp plus upload ≤ 0.3 ms;
  - heat composite ≤ 10 ms, on a worker thread.

### 14.6 Live tuning (no Live Coding on the Mac)

`Content/UI/Tune.json` holds about 150 named floats: positions, sizes, timings, alphas and thresholds. In non-Shipping builds it is re-read whenever its mtime changes (checked once a second). Code reads `Tune("Compass.SpanPx", 640.f)`. Layout can then be iterated on the mini without recompiling, and the tuned values are committed back.

### 14.7 Art and data generation (all runnable on the dev Mac)

- **`Tools/WorldBake/ui_art.py`** additions, each a few dozen to ~200 lines of PIL/numpy in the style of the existing woven knot:
  - `Glyphs.png` + `Glyphs.json`, `Icons.png` + `Icons.json` (markers, codex categories, injuries, eye states, pin shapes);
  - `Hatch.png`, `InkEdge.png` (deckle mask), `RopeEdge.png` (vignette), `RopeRing.png`;
  - `Beast.png` (Urnes ribbon, 2048×256), `Keyhole.png` (picture-stone card mask), `Vellum_1024.jpg` (seamless).
- **`Tools/WorldBake/map.py`:** a `--style ink` option → `Map_Ink_4096.jpg` and `Map_Blank_1024.png`. The existing style stays as `Map_4096.jpg` (Eagle).
- **`BuildArchipelago -UiOnly`:** imports the maps and atlases into `/Game/UI` (`TC_Default` with mips for the maps, `TC_EditorIcon`/UI for the atlases).
- **Strings:** `Content/UI/Strings/DragonUI.csv`, loaded with `LOCTABLE_FROMFILE_GAME("DragonUI", "DragonUI", "UI/Strings/DragonUI.csv")`, plus `Places.csv` (island id → display name, gloss), owned by the story team. **The UI never shows World.json names directly**, so the IP-leaning bake names are not exposed.
- **Fonts:** add `EBGaramond-{Regular,Italic,Medium}.ttf` and `NotoSansRunic-Regular.ttf` with their OFL texts.

### 14.8 Phases (honest estimate: about 10 working days of UI work, gated on the mini)

| Phase | Days | Deliverable | Gate |
|---|---|---|---|
| **P0 Spike** | 0.5 | Slate root, one `SDragonButton` screen, `FDragonNavConfig`, MoviePlayer boot screen | Clicks work in windowed and fullscreen on the Retina mini, pad navigation works, the boot screen shows. Otherwise use the pointer bridge, or the Canvas fallback (§1.1) |
| **P1 Foundation** | 1.5 | style, assets, painter, widget kit, `FDragonActions` with the pawn and PC switched over (parity: the `-Bench` flight is unchanged), glyphs, string table, `Tune.json`, `-UiFake` | Bench parity, and the UI gallery builds |
| **P2 Flow** | 1.5 | title and attract, main menu, New Saga, Slots (with a stub save), Chapters, Hub shell, Journey, Settings (all), Credits, Veil, modal, crash opt-in | `-UiNavTest` passes |
| **P3 HUD** | 2.0 | `SDragonHudLayer` with every module, context machine, threat UI, struggle, Taken card | `ui_hud_*` gallery; `ADragonHUD` flight drawing deleted |
| **P4 Chart** | 1.5 | Ink bake, fog, heat, markers, pins, track, legend, minimap | `ui_chart_*`; fog survives save and load |
| **P5 Codex** | 1.0 | Saga, Folk, Wildlife, Lore, sketches | entries from `-UiFake`; sketch quality check |
| **P6 Photo** | 0.75 | camera, panels, capture | the `ui_photo` shot; capture files appear |
| **P7 Polish** | 1.25 | accessibility pass, 21:9 and 16:10, 150% text, perf budget, UI sounds | the §13 checklist, perf `UI:` lines |

**Dependencies:**

- The save system (`USaveGame` plus `FDragonSaveHeader`), the story director (objectives, lines, codex) and the hunter director (`FUiHuntView`) are other systems' work.
- `-UiFake` removes the *blocking* dependency.
- Integration needs each system to write its view-model.

### 14.9 Risks

| Risk | Mitigation |
|---|---|
| Slate pointer on a fullscreen Retina Mac | P0 gate; `FDragonPointerBridge` injects OS pointer events |
| Blind compiles (no UE on the dev Mac) | small files, explicit includes, `-UiFake` gallery as the first run; Slate API names checked against 5.8 headers on the mini before P1 lands |
| MoviePlayer on Mac or in a packaged build | boot falls back to the in-game Veil if `GetMoviePlayer()->IsMovieCurrentlyPlaying()` is false |
| Texture memory from loose imports | cooked `/Game/UI` assets (§8.1) |
| Scope creep (13k lines) | phases ship independently; P3 + P4 are the visible "AAA" wins; P5 and P6 can slip |
| Story or hunter systems change their data | the view-model boundary (§14.4) isolates the UI |

---

## 15. Originality and IP checklist for UI content

- No franchise names, logos, fonts or layouts. The glyphs are generic shapes.
- Place names come from `Places.csv` (story team), never from `World.json`. The current bake names include IP-leaning ones (runtime map §0).
- The credits keep the model credit. Settings no longer mentions the model's character.
- The tail-fin picker labels stay generic.
- Ornament is historical North Atlantic material, redrawn procedurally: triquetra, Borre ring chain, Urnes ribbon beast, Pictish symbol shapes, picture-stone frame. No modern game's HUD is reproduced.

---

## 16. Questions for the user

1. **Chart look:** **Ink** (vellum and ink, the new default in this spec) with today's modern relief as the alternate "Eagle" view, or the reverse? `map.py` currently says "No parchment". The Ink style here is a working chart, not a fantasy-parchment pastiche, but it is a change of taste.
2. **Guidance default:** Marked (waypoints, standard) or **Told** (spoken directions, no markers: more exploratory and suits "freedom", but harder)?
3. **HUD default:** Contextual (fades away in calm flight; recommended) or Full?
4. **Capture:** should the Taken card always offer "Return to last rest", or must capture always be played out as an escape sequence?
5. **Units:** today it shows MPH with altitude in metres. The options are imperial (mph / ft), metric (km/h / m), or keep the mix.
6. **Reports:** keep F8 / crash reports to the public ntfy topic at all in player builds (opt-in, default Off), or make them dev-only?
7. **Free-flight cheats:** is it fine that the weather and time controls leave Saga mode and live only in Open Skies and photo mode, plus Rest-at-lair in the story?
