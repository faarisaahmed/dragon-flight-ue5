# IMPL_M4: Gestr as an animal (needs, lift, fishing, drying, the locomotion enum)

Status: **M4a implemented** (this document's §1-§9); **M4b** (§10) is the API left for flocks, lairs, perch, carry and the ground verbs.
Inputs: `ROADMAP.md` M4 and Part A **C5** (the meters), **C6** (no input lag), C7 (fish only), C19 (lairs), C28 (the Needs blob); `STORY_BIBLE.md` §3.3-3.5 (cormorant sprawl, ridge and vent lift, the meters table), §4 (Síldargrunn, Glóðfell, Brennisteinsey), Ch I ("the herring", "wet wings", the beach at Kerlingin's foot); `SYS_OpenWorld.md` §3 (Fed, Rest, Wind), §4.2 (plunge fishing), §7.5 (ridge lift, thermals); `IMPL_M2.md` (the parity golden, DragonRestraintInput's rule).
Paths are relative to the repo root; `Public/` and `Private/` mean `Source/DragonFlight/Public|Private/`.

**The two hard rules, as in M2 and M3.**
1. **Parity.** `FDragonFlightModel` with a default input runs exactly its pre-M4 instructions: the new `FDragonFlightInput::Needs` (`DragonNeedsInput.h`) follows `DragonRestraintInput.h`'s rule (every needs term behind `bN`). `-HuntSelfTest` prints `golden PASS fnv=5b00a2d3104d0978`, with or without `-NoNeeds` (the golden drives the model with default inputs, so it cannot see the needs at all), and the needs component itself hands the flight model a *default* input whenever nothing would change (a full Wind, dry wings, no lift), so ordinary flight takes the old instructions too.
2. **The dragon's look is not touched.** No `DragonLook`, fin style, colour or mesh change. The only visual changes are behaviour: a slower wingbeat when weary, a light camera vignette when weary, and the wings spread out on the ground to dry.

---

## 1. What M4a delivers

| Scope (brief) | Where | Evidence |
|---|---|---|
| Needs: Fed, Wind, Wet wings, Weariness (C5/C6), Gentle by default | `Public/Core/DragonNeedsCore.h` + `Private/Core/DragonNeedsCore.cpp`; `UDragonNeedsComponent` | `Tests/Core/test_needs.cpp`; `[Needs] fed=... wind=... wet=... wear=...` |
| No input lag: weariness = slower wingbeats + light vignette | `FDragonWebRigInput::BeatRate`; the pawn camera's own vignette | test "C6, no input lag" |
| Persist in the save | the `Needs` blob (v1, C28) through `UDragonSaveSubsystem` | `[Needs] restored ...` on load |
| Locomotion enum + one dispatch | `EDragonLocomotion` in `DragonPawn.h`; `ADragonPawn::ResolveLocomotion` | parity golden, `DragonFlight.*`, HuntAutoplay |
| Flight-model hooks `UpdraftMS`, `BurstCap01`, `TurboCap01` (+ `ClimbScale01`) | `Public/DragonNeedsInput.h`, `DragonFlightModel.cpp` | golden `fnv=5b00a2d3104d0978` |
| `-NoNeeds` | `UDragonNeedsComponent::BeginPlay` | golden with `-NoNeeds` |
| Ridge lift and vent lift | `Public/Core/DragonLiftCore.h` | `Tests/Core/test_lift.cpp`; `[Lift] w=...` |
| Fishing plunge → catch over a herring shoal | `UDragonForageSubsystem` (`DragonCore::Forage`); `ADragonPawn::PlungeCatch` | `[Forage] catch=herring fed=+6` |
| Drying wings (sea, rain, sand, cairn, vents) | `DragonNeedsCore` Wet; `ADragonHearths::WarmthAt`; `ADragonVents` accessors; the pawn's sprawl | `[Needs] sprawl: wings out to dry` |
| UI: stamina arc = Wind, Fed and Wet glyphs | `DragonHudModel.cpp`, `HudCondition.cpp`, `hud.csv` | AutoShots with the HUD off; `check_ui_strings.py` |
| AutoShots `fish_plunge`, `lift_ridge`, `dry_sprawl` | `DragonNeedsShots.*` (riding `DragonWorldShots`) | `Saved/mini/shots/*_m4*.png` |

Not in M4a (M4b, §10): the visible herring and gannet flocks, seabird colonies and their startle, the 3 story lairs and rest-to-time, perch and perch-and-listen, approach gently, crouch-stalk, climb, grab and carry, shake spray, wing-drag marks, `DragonPlaces` proximity, `Data/Wildlife/Species.json`, the Hoard tab.

---

## 2. The needs (`DragonCore::Needs`, normative)

Units: game seconds; meters 0..100 except Wet 0..1. **Gentle halves every drain** (Natural = the table). Off pins Fed at 80 and Weariness at 0 (Wind and Wet still work). The model is integrated with clamps only (no state that can overshoot), so it is stable at the offscreen game's ~3 fps (test "stability": 0.33 s steps agree with 0.01 s steps; 1000 s steps stay in range).

| Meter | Rule (Natural; Gentle halves the drains) | Effects |
|---|---|---|
| **Fed** | −1.6/min; ×1.5 flat out, ×2 turbo, ×0.6 lying down; never while caged. A herring **+6**. | Sated > 70: Wind regen ×1.15. Hungry < 35: ×0.8 (the Fed glyph shows). Starving < 15: ×0.7, burst capped at 70 %, no turbo, chill ×1.5. Never lethal. |
| **Wind** | Drains: burst 9/s, turbo 24/s, hover (< 3 m/s) 3.5/s, zoom 6/s, a barrel roll 12 once; ×(1 + 0.25 Wet). Regen (only when nothing drains): standing or lying 25/s, swimming 10, soaring in lift ≥ 0.5 m/s 22, gliding down (climb < −2) 14, level cruise ≤ 70 m/s 8, faster pedalling 0; × the Fed factor × (1 − 0.3 Weariness/100). Ceiling 100 − 0.4·max(0, W − 50). | Empty: **spent** (latched until 25): no burst, no turbo. Below 8 the burst's reach shrinks (`BurstCap01 = Wind/8`). Turbo is not *started* below 30. |
| **Wet** | The sea soaks him (plunge or swimming 1, a wingtip through the water 0.7, feet trailing 0.35, wading ×1.5 of how deep); rain adds 0.02·Rain/s to a ceiling 0.5 + 0.3·Rain. Dries at 1/180 s (Gentle; Natural 1/300) × 1.4 in flight × (1 + Sun) × 2.5 sprawled, + 3·SandWarm + 5·CairnHeat + 5·VentHeat, × (1 − 2·Rain) (nothing dries in a downpour). | Heavier: `UpdraftMS −= 0.5·Wet` (Natural 0.9) and the climb target ×(1 − 0.2·Wet) (Natural 0.35). |
| **Weariness** | Sleep part: (hours awake − 20) × 2.5 (Natural: −16, ×4), clamped 0..100; an hour asleep pays off 3 awake. Chill: + 0.06·Cold·(0.5 + 1.5 Wet)/s (Gentle half; ×1.5 starving), − 0.05·(1 − Cold)·(1 + 2 warmth)/s (×2 lying down); warmth = 0.3 Sun + SandWarm + 1.5 Cairn + 1.5 Vent. Weariness = min(100, sleep + chill). | C6: **no input lag.** `BeatRate = 1 − 0.3·smooth(W, 30, 100)` (the wingbeat), `Vignette01 = 0.6·smooth(W, 40, 100)`; the Wind ceiling. |

- **One Weariness (C5).** The hunt's exertion Weariness lives in `UDragonRestraintComponent` (M2) and drives Bind and capture; the needs' Weariness (sleep and chill) lives here. They are **not summed** in M4a, so the hunt's capture rules are unchanged; what the player sees is **the worse of the two** (the HUD bar, the wingbeat, the vignette). Folding the needs' part into the capture rule ("Weariness full → capture at Bind 60") is M5/M6's call (risk §9).
- **Game hours** come from `ADragonSky::Hours` frame to frame; a jump of 15 min or more in one frame (a collapse's 2 h, a load, a story hold) is not counted as awake. A collapse calls `OnSlept(2)`.
- **The blob** (`"Needs"`, version 1): `{"fed","wind","wet","awakeH","chill","spent","tuning"}`; `{}` (every save before M4) is a fresh dragon (Fed 80, Wind 100, dry, 6 h awake); unknown members are ignored (M1A's placeholder `{"hunger":...}` reads as fresh); wrong types are errors; numbers are clamped. `-Needs=` on the command line wins over the saved tuning.

---

## 3. Lift (`DragonCore::Lift`, normative)

```
ridge  w = 0.9 · U · clamp(Wdir · ∇h, 0, 1.2) · fade(AGL; 1 to 120 m, 0 at 250 m), ≤ 8 m/s
       ∇h by central differences 30 m wide, sampled 60 m UPWIND of him; h = max(height, 0) (the sea is flat);
       AGL above the higher of the ground under him and at the sample. Lee slopes give nothing (no sink: Gentle).
vent   w = Strength · 5 · exp(−(r/70)²) · fade(rise; 1 to 360 m, 0 at 600 m); the column leans downwind
       U/4 metres per metre of rise; nothing more than 5 m below the vent's mouth.
       VentHeat01 = exp(−(r/70)²) · (1 − rise/80) · Strength  (drying and the chill, close and low only)
total  ridge + vent, ≤ 10 m/s
```
- Wind: `ADragonSky::GetWind()` (cm/s → m/s, horizontal): 6 m/s × the weather's multiplier, from yaw 123 by default.
- Vents: `ADragonVents` (M1's fumaroles on the volcanic isles, World.json `biomes`: **Glóðfell** and **Brennisteinsey**), read once through the new accessors (`NumVents`, `GetVentCm`, `GetVentStrength`, `IsReady`).
- The pawn feeds `UpdraftMS = lift − wet sink` to the flight model, which adds it to his height **in level flight only** (never during a zoom, stall, dive or pull-up, so the committed manoeuvres keep their shape) and not to `ClimbVel` (the climb input and the flight floor keep their meaning). Soaring in lift ≥ 0.5 m/s also regenerates Wind at 22/s: that is the gameplay of lift.
- Log: `[Lift] w=<total> ridge=<r> vent=<v> slope=<Wdir·∇h> agl=<m> wind=<m/s> z=<m> wet=<0..1> updraft=<m/s>` once a second while airborne in ≥ 0.3 m/s.
- Thermals over dark ground (SYS_OpenWorld §7.5) are **not** in M4a; sea eagles circling in them belong with the flocks (M4b).

---

## 4. Fishing (`DragonCore::Forage`, `UDragonForageSubsystem`)

- **The shoal field** (a `UWorldSubsystem`, built lazily once `UDragonWorldSubsystem` is loaded): **Síldargrunn** at (9360, 10440) m (radius 110 m, 2000 fish, wandering 150 m), then one shoal off each of `DefaultPick()` = Hagey, Varðey, Skarfasker, Lundr, Sætrey, Hjallnes, Grasey: along a bearing hashed from the isle id (FNV-1a), the first point from 1.05 R to 2.5 R with ≥ 6 m of water, pushed 150 m further out (radius 70 m, 400 fish, wandering 120 m on a 700-1100 s figure-of-eight). Deterministic for a given heightmap.
- **The catch.** `ADragonPawn::FlightFloor`'s existing sea plunge (struck at more than 7 m/s sinking) now also soaks him (Wet 1) and calls `PlungeCatch`: within 8 m of a shoal's disc, descending at ≥ 15° (Gentle; SYS_OpenWorld's 35° is Natural's job later), one fish is taken (`TakeCatch`; stocks recover at 0.2-1 fish/s) and **Fed +6**. Logs `[Forage] catch=herring fed=+6 now=<Fed> shoal=<id> steep=<deg>`; a miss says why (`no shoal here`, `too shallow`, `fished out`). With `-NoNeeds` nothing is caught.
- **API for M4b's flocks**: `NumShoals()`, `GetShoalPosM(i)` (now, game time), `GetShoalId(i)`, `GetShoalRadiusM(i)`, `ShoalAt(PosM, SlackM)`, `IsShoalAt(PosM)`, `TakeCatch(i)`; the Core's `ShoalField::PositionAt(i, t)` is pure, so a flock can be placed for any time.

---

## 5. The UE side

### 5.1 `UDragonNeedsComponent` (on the pawn)
Created in `ADragonPawn`'s constructor; ticked by the pawn **after it moved** (`ADragonPawn::TickNeedsFrame`, which builds an `FNeedsPawnFrame`). It samples the world for the model: lift (heightmap + wind + vents), rain and sun (`ADragonSky`: sun elevation 2-20°, `SunDim`, `Rain`), cold (`UDragonWorldSubsystem::ColdAt` × 0.7 + height over the snow line / 300 m + night), the warm shore (on his feet, ground 0.2-6 m above the sea, slope < 0.25, not a lake, not arctic: 0.35 + 0.65 Sun), a lit cairn (`ADragonHearths::WarmthAt`: 1 at a lit beacon falling to 0 at 25 m), a vent's heat. Its outputs: `GetFlightInput()` (next frame's; default when neutral), `GetBeatRate()`, `GetVignette01()`, the meter reads, `GetLift()`.

### 5.2 Flight model (`DragonNeedsInput.h`)
```
bBursting = In.bBurst && !(bR && ...) && !(bN && BurstCap01 <= 0)
bTurbo    = ... && !(bN && TurboCap01 <= 0)
SpeedTarget = !bN ? <the pre-M4 expression>
            : turbo ? Lerp(BURST_SPEED, TURBO_SPEED, TurboCap01) : burst ? max(Lerp(PEDAL_MAX, BURST_SPEED, BurstCap01), pedal) : pedal
VertTarget  = (bN && VertTarget > 0) ? VertTarget · ClimbScale01 : VertTarget
level flight: PosM.Z += ClimbRate·Dt; if (bN) PosM.Z += UpdraftMS·Dt
```

### 5.3 Drying, sprawled
On his feet (Ground or Perch), still (< 0.3 m/s, no walk input, not crouching, aiming, bound or being taken) for 1.5 s with Wet > 0.08, he **sprawls**: `bSprawled`, logged `[Needs] sprawl: wings out to dry (wet 0.97)`; the web rig's grounded fold target becomes `1 − 0.85·WingSpread01` from the rest pose (wings out), easing at 1.6/s; any movement or dry wings end it (`[Needs] sprawl ends`). The pawn's prompt reads "Drying his wings" when nothing else speaks. Sprawled ×2.5, warm sand, a lit cairn and a vent all speed the drying (§2).

### 5.4 C6 on screen
`FDragonWebRigInput::BeatRate` multiplies the wingbeat frequency (`UpdateWings`; 1 = the web game's, bit-for-bit). The camera's own post-process overrides only `VignetteIntensity` (0.25 + 0.7·Vignette01, i.e. at most 0.67) with blend weight 1 while it shows, and weight 0 otherwise (the old camera exactly). Both read the worse of the needs' and the hunt's Weariness.

### 5.5 HUD (Slate)
- **The stamina arc is Wind** (C5): `FUiFlightView::Stamina01 = min(knife charge, Wind / Wind ceiling)` (1 with `-NoNeeds`, so the arc behaves as before). Its existing spent latch and colours apply.
- **Fed and Wet glyphs** (`FHudCondition::PaintNeeds`): a row above the Weariness bar, right to left: the soaked glyph (`injury.soaked`) in a ring filling with Wet (Frost), and a herring (drawn: lens body, forked tail, eye) in a ring filling with Fed (Bronze; Madder when hungry), labels `ui.hud.cond.wet` / `ui.hud.cond.fed` (`Content/UI/Strings/UI/hud.csv`). Fed shows when hungry and for 4 s after he ate; Wet while Wet > 0.1. Either makes the condition cluster non-nominal (`FUiConditionView::IsNominal`), so the cluster fades in by the HUD core's existing rules.
- **One Weariness bar**: `FDragonHudHuntModel` writes `Vigour01 = 1 − max(hunt, needs)/100`.

---

## 6. The locomotion enum

`EDragonLocomotion { Fly, Approach, Ground, Swim, Plunge, Climb, Perch, Resting, Carry, Captured }` (`DragonPawn.h`, a `UENUM`). `ADragonPawn::ResolveLocomotion()` reads the flags in **the old if-chain's order** (CollapseLeft → Resting; Captive → Captured; bGrounded → Approach / Swim / Perch / Ground; bCarrying → Carry; PlungeT > 0 → Plunge; else Fly), and `Tick` dispatches with one `switch`:

| Locomotion | Tick |
|---|---|
| Resting | `TickCollapse` |
| Captured | `TickCaptive` |
| Approach, Ground, Swim, Climb, Perch | `TickGround` |
| Fly, Plunge, Carry | `TickFlight` |

So behaviour is identical (the same function runs in every state it ran in before). `GetLocomotion()` is recomputed after the move (for the needs, the HUD and M4b); `LocomotionName()` gives "fly", "approach"...; `GetModeName()` (the HUD's mode words) is unchanged. **Stubs:** `SetPerched(bool)` (only while grounded and not swimming; cleared on take-off) and `SetCarrying(bool)` are flags today; nothing enters Climb yet.

---

## 7. Switches and logs

| Flag | Effect |
|---|---|
| `-NoNeeds` | no needs anywhere: default flight input, no catch, no sprawl, BeatRate 1, no vignette, the arc = the knife charge, no Fed/Wet glyphs |
| `-Needs=off\|gentle\|natural` | the tuning (Gentle default; ROADMAP Q11 still open) |
| `-DragonTelemetry` | `[Needs] fed=... wind=... wet=... wear=... (awake ...h chill ...) lift=... sand=... cairn=... vent=... sprawl=... beat=...` every 2 s (also in scripted shots); `[Forage] shoal <id> at (x, y) m` once |
| always | `[Lift] w=...` (in lift), `[Forage] catch=herring fed=+6 ...`, `[Needs] sprawl: ...`, `[Needs] slept ...`, `[Needs] restored ...` |

---

## 8. AutoShots (`DragonNeedsShots`, riding the world gallery)

`Tools/mini.sh shot fish_plunge+lift_ridge+dry_sprawl TAG`. Planned by `DragonWorldShots::Plan` when `-AutoShotOnly` names `fish_`, `lift_` or `dry_`; staged by `DragonWorldShots::Stage` (needs set per shot), scripted every frame by the new `DragonWorldShots::Hold` (one director edit beside the hunt's), reset by `Finish`.

| Shot | Staging | Expect in the log |
|---|---|---|
| `fish_plunge` | 13:00 Fair; Fed 40. On release he is re-posed 30 m short of where Síldargrunn's shoal is *now*, 40 m up, 22 m/s, heading to it; the script holds sink until he is in the water, then climbs. A side camera behind-right. | `[NeedsShots] fish_plunge: in the water at t=...`, `[Forage] catch=herring fed=+6 now=46.0 shoal=shoal_sildargrunn` |
| `lift_ridge` | 16:00 Fair; Wind 50. 60 m over the best windward slope on Varðey for the sky's wind (searched at plan time with `DragonCore::Lift`), cruising along the contour at 35 m/s; the camera upwind on his right, the slope behind him. | `[NeedsShots] lift_ridge at (...) ridge lift ...`, `[Lift] w=...`, `[Needs] ... wind=` rising |
| `dry_sprawl` | 13:00 Fair; Wet 1. Standing on the nearest beach to Kerlingin (0.6-5 m above the sea, level within 1.6 m over 22 m, the sea within 50 m: the bake is mostly cliff, ~50 such spots; Kerlingin's own foot is cliff, so it is Lundr's south shore ~3.4 km away), side-on to the sea. | `[Needs] sprawl: wings out to dry (wet 0.9x)`, `[Needs] ... sand=0.9x ... sprawl=1` and wet falling |

| `dry_sprawl_hud` | `dry_sprawl` with the HUD (the world spec's new `bPanel`, captured with the Slate UI); Fed 28 (hungry), Wind held at 40, Weariness 85. | the Fed (Madder ring) and Wet glyphs, the Wind arc, the Weariness bar reading SPENT, `beat=0.74` |

**Every shot starts with a fresh dragon**: `ADragonPhotoDirector::Frame` resets the needs (`ResetForNewSaga`) before staging, so a skim's wet wings never sink the next shot's hover (found in the first regression run: `41_hover_water` sat at z 1.81 instead of 4.00 after `40_skim_knife` soaked him). The needs shots set their meters in `Stage`, after that.

Frames are not deterministic; judge with `Tools/imgdiff.py` against the band (the ordinary gallery 40-44 must stay inside it: the needs never change flight with Wind full, dry wings and no lift, and a shot pose is fresh).

### 8.1 Results (mini, Dec 2)

```
[Forage] catch=herring fed=+6 now=46.0 shoal=shoal_sildargrunn steep=77
[NeedsShots] fish_plunge: in the water at t=1.75 (shutter at 2.05)
[NeedsShots] lift_ridge at (1100, -4850, 234) m yaw -147, ridge lift 6.48 m/s in a 6 m/s wind from yaw 123
[Lift] w=6.48 ridge=6.48 vent=0.00 slope=2.41 agl=66 wind=6.0 z=241 wet=0.00 updraft=6.48
[NeedsShots] dry_sprawl on the shore at (5780, 4932) h 1.1 m, the sea at yaw 135
[Needs] sprawl: wings out to dry (wet 0.97)
[Needs] fed=69.9 wind=100.0 wet=0.76 wear=0.0 (awake 6.0h chill 0.0) lift=0.00 sand=0.97 cairn=0.00 vent=0.00 sprawl=1 beat=1.00
[Needs] fed=28.0 wind=40.5 wet=0.84 wear=84.4 (awake 6.0h chill 84.4) ... sprawl=1 beat=0.74      (dry_sprawl_hud)
```
Shots: `Saved/mini/shots/fish_plunge_m4b.png` (rising out of the splash ring), `lift_ridge_m4b.png` (over the ridge line against the sky), `dry_sprawl_m4c.png`, `dry_sprawl_hud_m4c.png`. Regression `*_m4reg2.png` vs `*_terr2.png`: meanAbs 40 25.3, 40b 20.1, 41 20.5, 41b 15.9, 42a 6.6, 42b 13.0, 42c 7.9, 43 10.1, 43b 10.8, 44 26.5, each inside that shot's own history (e.g. 40: 21-27, 44: 21-30 across m3mech..r2reg); the 41 and 41b poses match the baseline exactly at the shutter (z 4.00 and 18.00).

---

## 9. Risks and open points

- **The two Weariness values** (§2) are shown as one but not merged into the capture rule. Merging them changes the hunt's balance; decide in M5/M6 with the hunt tuning.
- **Gentle numbers are first guesses** (ROADMAP's "Human: a 20-minute play of fishing, drying and resting"; Q11). All in `DragonNeedsCore.cpp`'s anonymous namespace.
- **Wind drift on ground speed** (SYS_OpenWorld §7.5 "ground velocity += Wind_xy · 0.6") is **not** applied: it would move him in every frame of free flight and break "identical when neutral". If wanted, it is one more `FDragonNeedsInput` term.
- **Ridge lift and the flight floor.** Lift only raises him; the floor still keeps him clear of the slope. Over a steep windward cliff in a gale the cap (8 m/s ridge, 10 total) keeps it a lift, not a launch.
- **"Sand"** is a geometric guess (low, level, by the sea, not arctic): the world has no beach mask. M4b's `DragonWorldSubsystem` mask sampling (ROADMAP M4 "Change") can sharpen it.
- **The sprawl pose** is the rig's fold eased open to 0.15 from the rest pose on his feet: on the Fulo mesh that reads as wings half out and lowered, not yet a cormorant's full spread-eagle with the body down. A proper pose (body low, wings fully out, a slow fan) wants the M4b ground-verb pass (the same rig work as crouch and shake spray).
- **The wet take-off** ("slower takeoff from the water") and the louder hungry dragon (hunters' hearing) are not in M4a.

---

## 10. M4b: the API left for the second half

| M4b feature | What M4a left | Where it plugs in |
|---|---|---|
| **Flocks** (`DragonFlock.*`: herring HISM boiling at the surface, gannet rafts diving, kittiwakes, colonies with a startle wave) | `UDragonForageSubsystem::NumShoals / GetShoalPosM(i) / GetShoalId(i) / GetShoalRadiusM(i)`; `DragonCore::Forage::ShoalField::PositionAt(i, t)` (pure) | a flock actor per shoal reads the shoal's position each tick; gannets dive inside its radius. The catch already uses the same field, so the signal and the catch agree. Species data in `Data/Wildlife/Species.json`. |
| **Lairs** (`DragonLair.*`, `DragonHoard.*`: the 3 story lairs, bracken cleft, rest-to-time, rest-save) | `UDragonNeedsComponent::OnSlept(Hours)`; `EDragonLocomotion::Resting`; the Needs blob | a lair rest: set Resting (a new flag beside `CollapseLeft`), advance the sky (`UDragonHuntSubsystem::AdvanceClock`), `Needs->OnSlept(h)`, `UDragonSaveSubsystem::RequestSave(Rest, ...)`. |
| **Perch** and **perch-and-listen** (`DragonPlaces.*` at 4 Hz) | `ADragonPawn::SetPerched / IsPerched`, `EDragonLocomotion::Perch` (dispatches to `TickGround`; the needs count it as standing: Wind +25/s, sprawl allowed) | the perch verb snaps him to a Places.json perch and sets the flag; Listen beats read `GetLocomotion() == Perch`. |
| **Carry** (`DragonGrabComponent.*`, the creel, passenger comfort) | `ADragonPawn::SetCarrying / IsCarrying`, `EDragonLocomotion::Carry` (dispatches to `TickFlight`) | the carry's climb/speed limits are more `FDragonNeedsInput` terms (`ClimbScale01` exists; a speed cap would follow `BurstCap01`'s pattern behind `bN`); Wind −3/s heavy. |
| **Climb** (scramble) | `EDragonLocomotion::Climb` (dispatches to `TickGround`; nothing enters it) | the wall test in `TickGround` (the "ground itself as a wall" block) enters Climb; Wind −4/s is one more drain in `Needs::Frame`. |
| **Ground verbs** (approach gently, crouch-stalk, shake spray, wing-drag marks) | `UDragonNeedsComponent::GetWet01()` (shake spray sheds Wet; drag marks need Wet > 0.3), `IsSprawled()` / `GetSprawl01()` | shake spray = `Needs->Soak` in reverse: add `Model::Shed(x)`; the wing-drag decal is spawned on take-off when wet and sprawled. |
| **Thermals** | `DragonCore::Lift::Sample` (add a `ThermalMS` term) | daytime, Clear/Fair, over dark ground; birds circling in them are the sign. |
