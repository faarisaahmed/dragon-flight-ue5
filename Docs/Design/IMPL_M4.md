# IMPL_M4: Gestr as an animal (needs, lift, fishing, drying, the locomotion enum)

Status: **M4a implemented** (this document's §1-§9); **M4b implemented** (§11: flocks, lairs and the Hoard, perch and perch-and-listen, approach gently, the ground verbs; §10 was the API it started from).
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

---

## 11. M4b: flocks, lairs, perch-and-listen, approach gently, the ground verbs

Inputs as M4a, plus `ROADMAP.md` M4 ("Add" `DragonFlock.*`, `DragonLair.*`, `DragonHoard.*`, `DragonPlaces.*`, `DragonGrabComponent.*`, `Tools/LairKit/build_lair_kit.py`, `Data/Wildlife/Species.json`; the Hoard tab), `STORY_BIBLE.md` §3.3-§3.6 (the shake, perch-and-listen, the creel "like an osprey with a fish", passenger comfort, the bracken bed in a cleft, the Hoard as the journal), Ch I beats 2-5 (follow the birds, the herring, the wing-drag marks, the lair choice, first sleep), Ch II beats 3-5 (perch-and-listen, approach gently to Mór), the Prologue (Kistan's overhang); `SYS_OpenWorld.md` §4.3, §4.5, §5.2-§5.4, §6, §7.1, §7.3.
**The two hard rules hold.** No flight-model code changed: the carry's limits ride the existing `FDragonNeedsInput` terms (`BurstCap01`, `TurboCap01`, `ClimbScale01`, all behind `bN`), and only while something is in his claws. The dragon's look is untouched (no `DragonLook`, fin, colour or mesh change); his new postures are behaviour only (the body lowered when stalking or asleep, a shimmy of the attitude during a shake, wings out while asleep).

### 11.0 What M4b delivers

| Scope (brief) | Where | Evidence |
|---|---|---|
| Approach gently (the skittish rule), wildlife and islanders | `Public/Core/DragonApproachCore.h` (`Loudness`, `Classify`, `Watcher`, `Islander()`); `ADragonPawn::MakeStimulus` | `Tests/Core/test_animal.cpp` "approach"; `[Approach] place_vardvik islanders alert ...`; `DragonFlight.Animal.Approach` |
| Flocks: gannet rafts on the shoals, herring at the surface, kittiwake colonies with a startle wave | `Public/Core/DragonFlockCore.h` (`Colony`, `Raft`, `School`, `FindSeaCliffs`, `NestsOnFace`); `DragonFlock.*` (`ADragonFlocks`: ISMs); `Data/Wildlife/Species.json`; `Tools/Wildlife/build_wildlife_kit.py` | "flock" tests; `[Flock] built 8 rafts (300 gannets) ...`, `[Flock] colony ... startled ...`; `fish_gannet_raft`, `colony_startle` |
| 3 story lairs (+ the Prologue's shelter), bracken bed, Hoard shelf, rest-to-time, rest-save | `Public/Core/DragonLairCore.h`; `DragonLair.*` (`ADragonLair`), `DragonHoard.*`; `Tools/LairKit/build_lair_kit.py` -> `Data/World/LairKit.json` + `Data/LairKit/*.glb` | "lair", "hoard" tests; `[Lair] slept 8.5 h at lair_mavastakkr: 21.0h -> 5.5h (dawn) ...`; `lair_mavastakkr_cleft` |
| The Hoard tab (a list plus memory lines) | `SDragonCodexPage` (the Hub's Hoard leaf) via `DragonHoard::GetHeld`; strings `ui.hoard.<id>.name/.m1-.m3` | `DragonFlight.Animal.Strings` |
| Places at 4 Hz: perch, viewpoint, stone, cairn, lair proximity; the perch assist; perch-and-listen; ambient barks | `Public/Core/DragonPerchCore.h` (`PickPerch`, `ArcPoint`, `Probe`, `Listener`, `Barker`); `DragonPlaces.*` (`UDragonPlacesComponent` on the pawn); `ADragonPawn::BeginPerch` | "perch", "listen", "barks" tests; `[Places] perched on perch_0601 ...`, `[Listen] perch_0601 hall ui.listen.hall.5: ...`; `perch_roof_listen` |
| Ground verbs: crouch-stalk, climb (scramble), grab and carry (creel, passenger comfort), shake spray, wing-drag evidence | `Public/Core/DragonGroundCore.h` (`Climb`, `Carry`, `Shake`, `Evidence`); `ADragonPawn` (`TickClimb`, `ShakeSpray`, `LayDragMarks`); `DragonGrabComponent.*` (`UDragonGrabComponent`, `ADragonCreel`); needs `Shed`, climb and load drains | "climb", "carry", "shake", "evidence" tests; `[Carry] grab ...`, `[Verb] shake ...`, `[Evidence] wing-drag marks ...`, `[Climb] ...`; `carry_creel`, `verbs_shake_drag`, `verbs_climb` |
| Builder import and data | `-AnimalKitOnly` (`FDragonArchipelagoBuilder::ImportAnimalKit`, `CopyAnimalData`); `Tools/mini.sh animal-assets` | `[Build] animal kit gannet_body: 1 mesh(es), 4 slot(s) on M_VillageSurface` |

### 11.1 The flocks (`DragonCore::Flock`, `ADragonFlocks`)

- **Agents, not a boid soup.** Each bird owns an orbit slot (radius, height, phase, speed, direction; 85 % of a colony turn the same way) and relaxes its velocity toward the slot's tangent plus a pull onto it. That reads as a flock and costs O(N) (no neighbour pass). Every integrator is an exponential relaxation, speed-clamped, sub-stepped at 0.05 s (at most 8) with frames over 0.4 s clamped: test "stability" runs 30 s at 3 fps and at 50 fps and compares the wheel's extent; a 10 s hitch stays finite.
- **Pose.** Yaw from the velocity, pitch from the climb (±85°), roll from the turn (tan(bank) = v·ω/g, eased), the wing stroke `FlapDeg·sin(phase)` while flapping, a 6° dihedral while gliding, `SweepDeg = 80·Fold` for the folded or diving wing. A bird is three instances (the body and two wings turned at the shoulder: `Species.json` "shoulderM", which `build_wildlife_kit.py` prints and writes to `Data/Wildlife/kit_stats.json`), a fish one (rolled ±38° as it turns: the silver flash).
- **Rafts** (gannets over every shoal of `UDragonForageSubsystem`: 140 over Síldargrunn, 30 elsewhere): wheel 12-34 m up within 0.2-0.8 of the shoal radius; each bird tips into a plunge on its own timer (mean 12 s), steepening toward the vertical with the wings swept back, under the surface 0.7-1.5 s (a splash: `ADragonFX` spray + an `ADragonWake` ring when within 900 m of the camera), sits on the water (the raft) for ~9 s, patters off the water and rejoins the wheel. The raft rides the shoal as it wanders (birds on the water drift with it). It reads the same field as the catch, so the signal and the fish always agree.
- **Schools** (herring, 320 at Síldargrunn, 180 elsewhere): 3-4 bait balls 8-16 m across drifting inside the shoal's disc, fish milling 0.15-1.6 m under the surface, now and then one breaking it (the boil). Kinematic (a function of the clock): any Dt is stable. `ADragonFlocks::NotifyPlunge` splits the nearest ball for 3 s. Drawn only within 400 m of the camera.
- **Colonies** (kittiwakes; `Species.json` "colonies": Fuglabjarg ×2, Mávastakkr 200 birds, Skarfasker, Hellisey): `FindSeaCliffs` walks rings 0.4-1.4 R round the island for ground 25-300 m high that falls to the sea within 140 m outward, at least 30 m, steeper than 1:1, best by drop × slope, 400 m apart; `NestsOnFace` lays the ledges ±half-width along the face, 15-85 % of the way up, 0.5 m out from the rock, starting at the crest (a stack's rim can be a knife-edge with a hollow behind it). A few birds always wheel offshore and swap with sitters. The **startle wave**: when the colony's watcher bolts (he came close and loud), the front runs out from the ledge nearest him at 40 m/s; each bird lifts off as it arrives (drops off the face, beats out), wheels wider and higher than usual (×1.6, +15 m) across the height of its own ledges, and after `settleS` (35 s) and once he has gone, comes back to its own ledge in ones and twos.
- **Cost.** Groups further than 2.6 km from the camera do not tick; beyond 3.2 km they are not drawn. Plain ISMs (moving every frame: HISM's cluster tree would be rebuilt each frame for nothing), no collision, no shadows. All groups forced active (the shots): **0.4-0.7 ms** game thread for 300 gannets, 760 kittiwakes, 1580 herring.
- **Meshes** (`Tools/Wildlife/build_wildlife_kit.py`, Blender, from scratch): life-size low-poly northern gannet (264 + 2 × 52 tris; white, yellow-buff head, black primaries, blue-grey bill), black-legged kittiwake (240 + 2 × 44; grey mantle and wings dipped in black, yellow bill), Atlantic herring (165; blue-green back, mirror-silver flanks). One material slot per colour; the builder moves the slots onto `M_VillageSurface` with the glTF factors as the tint (the village's own shading path, already instanced-capable). ~40 KB of .glb in all.

### 11.2 The lairs and the Hoard (`DragonCore::Lair`, `ADragonLair`, `DragonHoard`)

- **Sites.** The three story lairs of Ch I's choice stand at Places.json's `story_lair` places (`isle_mavastakkr_lair`, `stack_snaelda_lair`, `stack_stedji_lair`; Mávastakkr is the default and `lair.home` 1), plus `shelter_kistan`, the Prologue's overhang (a place to sleep, never claimable: "Not a lair option"). On the bake those places sit on the knife-edge rims of ring-shaped stacks, so `ADragonLair::FitSite` moves each to the nearest level spot within 140 m (a 10 m disc within 1.2 m, dry, not a lake) with ground rising at least 10 m within 10-26 m of it, and opens the shelter away from that rise: each lands on the sheltered pad inside its stack's rim, the rim's wall at its back (`[Lair] lair_mavastakkr (cleft) built at (7786, 11439, 0.6) ...`, 0 plinth rocks). Kistan's overhang uses the table's spot on the coffer's east face.
- **The kit** (`Tools/LairKit/build_lair_kit.py`, Blender). The heightmap cannot overhang, so each shelter variant (cleft: Mávastakkr's horseshoe with a lip; needle: Snælda's ledge; anvil: Steðji's shelf under a deep overhang; coffer: Kistan's low overhang) is composed from the **photoscanned rocks the game already has** (Poly Haven CC0: `mountainside`, `coastal_cliff_02`, `coast_rocks_03`, `rock_moss_set_01/02`, `fern_02`, imported by the builder into `/Game/World/Models`), so no rock texture is duplicated: the script imports the source glTFs, places the pieces (walls by `wall()`, overhangs by `lip()`, bulk behind), renders Eevee previews (`Data/LairKit/Previews/`), and writes only the layout, `Data/World/LairKit.json` (piece mesh paths and Blender matrices; the bed; the shelf's eight sockets ray-cast onto the shelf rock). The game applies `S·M·S` (S = diag(1, −1, 1): Interchange brings Blender (x, y, z) back as (x, −y, z)), ×100. What the scans lack is modelled: the **bracken bed** (650 fronds of last year's russet bracken, each a stem and alternate leaflets, pressed flat where he lies and heaped at the rim, a little green; 15k tris), the **creel** and the nine **Hoard keepsakes** (lid, footprint cast, egg basket, tholepin, net-sinker, falcon bell, ring-pin, stone rubbing, wolf-grey tuft).
- **Rest-to-time.** On the bed (6 m), still: "Hold R to sleep until dawn/dusk" (1.5 s). He sleeps to the next of 05:30 or 20:30 at least 4 h away (`SleepHours`: 21:00 → 05:30, 06:00 → 20:30, 03:00 → 20:30, 17:00 → 05:30): `UDragonHuntSubsystem::AdvanceClock`, `UDragonNeedsComponent::OnSlept`, the restraint's `AfterCollapse`; the first rest at a story lair claims it (`lair.home` in the World flags, so it is saved); a **Rest save** is requested (`UDragonSaveSubsystem::RequestSave(Rest, Rest)`; outside a saga it is "not written (no saga)"). He settles for 4 s, body low, wings out on the bracken (STORY_BIBLE §3.6 "Settled: wings sprawled out on warm rock"), then wakes at the new hour.
- **The Hoard.** The World blob's Hoard set (story action `hoard`) is the journal. `ShelfLayout` puts each held item on a fixed socket in the catalogue's order (so a load restores every keepsake to its place); past the eighth they stand on the floor in front of the shelf. Only the home lair shows them. The Hub's **Hoard** leaf (`SDragonCodexPage`) now lists the held keepsakes, each with its name and three-line memory (`Content/UI/Strings/UI/animal.csv`), and its count line; empty, it keeps its old epigraph and "the shelf is bare" line.

### 11.3 Places, perch and perch-and-listen (`DragonCore::Perch`, `UDragonPlacesComponent`)

- **Probe (4 Hz):** the nearest perch, viewpoint, picture stone, cairn and story lair within 300 m, and the settlement he is in (+150 m).
- **Perch assist:** flying slower than 30 m/s within 25 m (horizontally) of a perch top that is no more than 6 m above him or 60 m below: the prompt "Hold R to perch"; holding Land 0.4 s flies a guided 1.2 s smoothstep arc with a 2.5 m lift onto the top (`TickPerchArc`, not the flight model), sets him down there (wings folding) and perched. Landing by hand on a perch's top (within its radius + 1.5 m, 2.5 m of its height) also perches him. Walking off the top (radius + 2.5 m) ends it.
- **Perch-and-listen:** perched on a `listen` roof (or any roof perch inside a settlement) and still, having arrived quietly: after 2.5 s a beat of three lines from the settlement's pool (harbour, hall for Fjallskáli's ridge, croft, fowler for Skarfasker, market, gaelic, tithe), one every 6.5 s, a 19.5 s pause between beats; the order rotates by the perch and the day so a second visit hears something else. Lines are subtitles through `UDragonDialogueSubsystem::SayText` (strings `ui.listen.<pool>.<n>`, the speaker in the line). A loud arrival hushes the house: "Inside, the talk stops. Someone bars the door." and no talk there for 60 s.
- **Barks:** near a settlement, low (< 60 m AGL) and slow (< 15 m/s), one of the village's own sounds every 25 s (`ui.bark.calm.*`); the moment the islanders bolt, an alarm (`ui.bark.alarm.*`).

### 11.4 Approach gently (`DragonCore::Approach`)

`Loudness` (0.35-4) = base × (1 + closing/12) × 2.5 for 8 s after a spark × (1 + (sink − 3)/4) for 4 s after a hard touch-down. Base: on foot 0.4 still, 0.45 stalking (crouched, < 2.5 m/s), 0.7 walking, 1.0 running; flying **0.45 a silent glide (< 15 m/s: heard, not seen coming, no closing term; STORY_BIBLE §3.4)**, 0.8 slow, 1.0 cruising, 1.8 flat out, 3.0 turbo, 1.3 hovering low (the downwash); swimming 0.6. A watcher alerts within `AlertM × L` and bolts within `FleeM × L`; Alert holds 4 s, Flee holds the species' `settleS` and until he is no longer close enough to bolt it again. Observers: gannets 120/45 m (they let a gliding dragon over the raft, scatter from a fast one), kittiwakes 170/95, islanders 90/30 (Mór: a soft landing at 40 m alerts her, a crouched creep to the cairn's heat at 16 m does not bolt her, a fast run in bolts her at 110 m: test "Mór lets him within 40 m"). The islanders watch from the nearest house (its plot) less a 6 m yard; on a roof, flaring onto one, or gliding silently over them he is heard, not seen (never nearer than 18 m). `[Approach] <settlement> islanders <level> (loudness, m, m/s)` on every change. M5's villagers and M6's hunters can read the same `Watcher`.

### 11.5 The ground verbs

- **Crouch-and-stalk:** the M2 crouch (C, ≤ 2 m/s) now lowers his body 0.35 m (the gait keeps the feet planted) and is the quietest walk for every watcher (0.45).
- **Climb (scramble):** walking into rock between 37° and 58° (the rise of the ground 2.9 → 5 m out along the walk he asks for, at least 0.6 m above him; the old wall test stops him from ~40° measured from his forefeet) for 0.3 s with ≥ 1 m/s of walk asked for, below 2.5 m/s, not crouched, not wet-swimming, not bound, with Wind left: `TickClimb` moves him kinematically along the heightfield's fall line under his forefeet (2 m/s up, 3 across, feet on the rock, pitched up to 58°, facing up the slope); Space leaps off (wings open), the top (< 0.6) ends it, a spent Wind slides him back to where he started at 4 m/s. Wind −4/s (Gentle −2) while climbing. `[Climb] scramble up from ...`, `[Climb] over the top ...`.
- **Grab and carry (the creel prototype):** a willow creel with an islander in it (the M2 rigid body's torso and head over the rim) stands on the shingle by Naust-torg (-NoCreel: none). On his feet within 6 m, hold R 0.6 s: it is in his claws (the grip loop under his chest); 76 kg = no burst or turbo and climb ×0.7 through the needs' flight input (SYS_OpenWorld §4.5; 90-155 kg would also cost Wind 3/s, > 155 kg cannot be lifted). It swings under him (an eased lean against his acceleration: stable at any frame rate). **Passenger comfort** 0-100 (STORY_BIBLE §3.5): drains with bank past 25° ((|roll| − 25) × 0.8 /s), roll rate past 45°/s, turns past 20°/s, climbs past 5 m/s, sinks past 9 m/s, felt g past 1.4 (× 40), flat out (5/s), a hard landing (25 at once); steady flight gives back 3/s; zero latches panic until he sets it down. Landing sets it down where he stands. `[Carry] grab ...`, `[Carry] comfort 100 (steady) roll -3 turn 10 deg/s ...`, `[Carry] set down ... comfort <c> (worst <w>)`.
- **Shake spray:** when he climbs out of the water onto his feet with Wet > 0.3 he shakes like a seal: Wet × 0.65 (at least −0.08) through the needs' new `Shed`, 1.1 s of spray flung out to both sides running head to tail and a 13° shimmy of his body, then 4 s before the next (`DF.Shake` forces one). `[Verb] shake: spray from head to tail, wet 1.00 -> 0.65`. A key for it is deferred to the bindings owner (a new action changes the input parity tests and the Controls page).
- **Wet wing-drag marks:** lifting off from the warm shore with Wet ≥ 0.3 after a sprawl, he leaves marks tip to tip: an `Evidence::DragMark` (where, his heading, the span the sprawl showed: 15.1 m fully out, day and hour) in a 16-entry log on the pawn (`GetDragMarks()`), for M6's Tíund to read ("a cord knotted at his wingspan"). Logged `[Evidence] wing-drag marks on the sand at ...`; not drawn yet (a decal wants its own material: §11.9).

### 11.6 Saves

No new blob: the home lair is the World flag `lair.home` (1-3), the Hoard was already the World blob's set. The needs blob is unchanged (`Shed` and the drains change values, not the schema). Flocks are deterministic from the bake and restart fresh; the drag-mark log and the creel's place are not saved yet (M6 decides what the Tíund keeps).

### 11.7 AutoShots (`DragonAnimalShots`, riding the world gallery)

`Tools/mini.sh shot fish_gannet_raft+lair_mavastakkr_cleft+perch_roof_listen+carry_creel+colony_startle TAG` (and the two checks `verbs_shake_drag+verbs_climb`). The flocks are forced active for the fish and colony shots.

| Shot | Staging | Expect in the log |
|---|---|---|
| `fish_gannet_raft` | 07:30 Fair: re-posed 60 m west of Síldargrunn's shoal as it is now, 55 m up, a silent glide east over the raft (12 m/s: the gannets let him over); the camera behind and above him, steeply down. | `[AnimalShots] fish_gannet_raft at the shutter: 140 gannets: wheel .., dive .., under .., on the water .., take-off .., scattered 0; .. plunges so far` |
| `lair_mavastakkr_cleft` | 21:00 Fair, the camera at the cleft's mouth: posed on the bed, `Rest` → sleeps to dawn, asleep through the shutter (05:30 light); three keepsakes shown. | `[Lair] slept 8.5 h at lair_mavastakkr: 21.0h -> 5.5h (dawn) ...`, `[Lair] lair_mavastakkr is his now (lair.home=1)`, `[Lair] lair_mavastakkr: 3 keepsakes on the Hoard shelf` |
| `perch_roof_listen` | 18:00 Fair, the HUD on: 16 m off Fjallskáli's ridge (perch_0601: roof, listen), 7 m above, 12 m/s, holding Land; the side camera level with the ridge. | `[Places] perch assist onto perch_0601 ...`, `[Places] perched on perch_0601 ...`, `[Listen] on perch_0601 (roof, listen) in place_vardvik: pool hall`, `[Listen] perch_0601 hall ui.listen.hall.N: ...` |
| `carry_creel` | 15:00 Fair: 45 m over the sea south of Varðvík, 26 m/s, a gentle bank, the creel picked up at the shot's start; the side camera on his right, below. | `[Carry] grab DragonCreel_0 (a passenger in it, 76 kg): no burst, climb x0.70`, `[Carry] comfort 100 (steady) ...` |
| `colony_startle` | 14:00 Fair: Mávastakkr's colony (200 kittiwakes on its 37 m sea face); he races along the face at 45 m/s 18 m out; the camera among the ledges, looking back along the face. | `[Flock] colony colony_mavastakkr_1 startled: 200 birds, the wave from (...) at 40 m/s; he was .. m off at 45 m/s (loudness 4.00)`, `[AnimalShots] colony_startle at the shutter: ... roosting .., lifting .., wheeling ..; the wave .. s old` |

### 11.8 Switches, console, logs, tests

| Flag / command | Effect |
|---|---|
| `-NoFlocks`, `-NoLairs`, `-NoCreel` | none of them spawned |
| `-FlockScale=N` / `DF.FlockScale N` (not Shipping) | draws the flocks N× life size (finding them in a frame) |
| `DF.Perch`, `DF.Shake`, `DF.Rest [lair id]`, `DF.Startle`, `DF.Creel` (not Shipping) | the perch assist onto the nearest top; a shake; onto a lair's bed and to sleep; the nearest colony's wave; a creel at his feet (or in his claws) |
| `-DragonTelemetry` | `[Flock] raft/colony ...` every 5 s per active group, `[Places] near perch=... view=... stone=... cairn=... lair=... in=...` on change, `[Carry] comfort ...` every 2 s |

Tests: `Tests/Core/test_animal.cpp` (20 cases: approach ×3, flock ×5, lair ×2, hoard, perch, listen ×2, barks, climb, carry, shake, evidence; they read the real `Species.json`, `Places.json` and `animal.csv`); UE `DragonFlight.Animal.Data` (Species.json and LairKit.json through the game's paths), `.Strings` (every listen, bark, lair and Hoard key through `FDragonStrings`; the Hoard's shelf order), `.Approach`.

### 11.9 Results (mini, Dec 2)

```
[Flock] built 8 rafts (350 gannets), 8 schools (1580 herring), 5 colonies (780 kittiwakes) in 5 ms
[AnimalShots] fish_gannet_raft at the shutter: 140 gannets: wheel 75, dive 4, under 6, on the water 39, take-off 16, scattered 0; 30 plunges so far
[AnimalShots] fish_gannet_raft: ... drawn: 335 gannets, 780 kittiwakes, 1580 herring; flocks 0.72 ms        (every group forced active)
[Lair] lair_mavastakkr (cleft) built at (7786, 11439, 0.6) opening yaw 518: 40 pieces (0 missing), 0 plinth rocks, bed at (7791, 11436), 8 shelf sockets
[Lair] slept 8.5 h at lair_mavastakkr: 21.0h -> 5.5h (dawn), weariness 0 -> 0; rest-save not written (no saga)
[Lair] lair_mavastakkr is his now (lair.home=1)
[Lair] lair_mavastakkr: 3 keepsakes on the Hoard shelf
[Places] perch assist onto perch_0601 from 15 m at 9 m/s
[Places] perched on perch_0601 at (-233, -2787, 176.6)
[Listen] on perch_0601 (roof, listen) in place_vardvik: pool hall, arrival loudness 0.40
[Listen] perch_0601 hall ui.listen.hall.5: A long silence. Then Sǫlvi again: "I haven't said yes."
[Approach] place_vardvik islanders alert (loudness 0.45, 18 m, 10 m/s)
[Carry] grab DragonCreel_0 (a passenger in it, 76 kg): no burst, climb x0.70, wind -0/s
[Carry] comfort 100 (steady) roll -3 turn 10 deg/s climb 0.0 m/s g 1.00 speed 26 m/s
[Flock] colony colony_mavastakkr_1 startled: 200 birds, the wave from (7798, 11595, 10) at 40 m/s; he was 82 m off at 45 m/s (loudness 4.00)
[AnimalShots] colony_startle at the shutter: colony_mavastakkr_1 200 birds: roosting 71, lifting 102, wheeling 27; the wave 1.6 s old (64 m out)
[Verb] shake: spray from head to tail, wet 0.89 -> 0.58
[Evidence] wing-drag marks on the sand at (11212, 1433): span 15.1 m tip to tip, wet 0.51, day 0 13.0h (1 kept for the Tithe)
[Climb] scramble up from (1853, -3108, 49.5) heading 22
[Climb] z=51.3 slope=1.38 speed=2.0 wind=96          (z 49.4 -> 56.9 in 4 s, Wind -2/s on Gentle)
```
Shots (`Saved/mini/shots/`): `fish_gannet_raft_m4bf.png`, `lair_mavastakkr_cleft_m4bf.png`, `perch_roof_listen_m4bf.png` (the HUD: PERCHED, the hall's line in the subtitles), `carry_creel_m4bf.png`, `colony_startle_m4bf.png`, the checks `verbs_shake_drag_m4bf.png` (the spray) and `verbs_climb_m4bj.png`.

Gates: `-HuntSelfTest` **golden PASS fnv=5b00a2d3104d0978**, also with `-NoNeeds`; `DragonFlight.*` **24/24** (21 + `DragonFlight.Animal.Data/.Strings/.Approach`); `-HuntAutoplay -HuntAutoplayLoops=2` **[HuntAuto] PASS** (t=485 s, ensures=0); `Tests/Core` 24 binaries all pass (`test_animal` 20 cases); `ip_grep`, `check_includes`, `check_ui_strings`, `Story/validate.py` clean.

Bench (full `-Bench`, before → after, frame ms / game-thread ms): sea_high 32.7 → 32.5 / 4.0 → 3.9; home_low 27.4 → 27.5; isle_vardey 28.8 → 29.2; isle_fuglabjarg (a colony site) 27.2 → 27.4 / 3.3 → 3.2; home_dusk 31.1 → 31.3; hunt_camp 33.3 → 34.4 (render side; game 4.3 → 4.4, huntGT 0.24 ms PASS). Every leg within baseline + 1.5 ms (worst +1.0); the game thread within ±0.3 ms. (home_ground 25.0 → 17.8 is the baseline's own hitch.)

Regression (`*_m4breg.png` vs M4a's `*_m4reg2.png`, meanAbs): 40 10.7, 40b 11.0, 41 7.6, 41b 1.6, 42a 4.7, 42b 4.1, 42c 4.5, 43 3.4, 43b 4.5, 44 7.2 (all below M4a's own run-to-run band); `vardvik_harbour_dusk` 20.3 vs `_terr2` (M3's consecutive runs: 16.5; sea and sky only).

### 11.10 What is left, and risks

- **The bracken bed and the shelters are a first pass.** The scanned rocks are pale beside the bake's dark cliffs; the bed is geometry (no alpha cards); the Hoard's keepsakes are 10-30 cm and too small to read from the cleft's mouth (a close "inspect" camera is M5's, with the memories on screen).
- **Lair sites are fitted, not authored.** `FitSite` puts Mávastakkr, Snælda and Steðji on the pads inside their stacks' rims; ROADMAP's 18 lair candidates and the claim-anywhere rules (SYS_OpenWorld §6.2-§6.4: claiming, furnishing sockets, exposure) are later work. Kistan's overhang is placed at the table's spot on the east face and wants an authored pass with the Prologue (M5).
- **The birds are life size**, so a raft at 150 m or a colony at 100 m is specks, as it is at sea. The shots frame them close; a far "white flicker" signal for Ch I's crossing (seen from km away) wants an impostor (a sprite flicker per raft) later. Colonies sit on the bake's terrain cliffs, whose stretched heightmap faces read poorly up close (Fuglabjarg's 300 m wall); cliff kit meshes on the colony faces would fix the look.
- **Shake has no key yet** (automatic on leaving the water; `DF.Shake`): a new input action touches the parity tests and the Controls page. The wing-drag marks are logged, not drawn (a decal material is a builder change).
- **The rigid passenger** in the creel is the M2 mannequin's torso and head; the skeletal people (a seated clip) and Gormlaith or Mór in it are M5's. The creel hangs from a fixed grip point under his chest; a claw IK onto the handles is the "creel carry IK on the fan rig" risk the roadmap names.
- **Islanders are a rule without bodies**: the watcher, the hush and the barks exist; the villagers who bar doors and stare are M5's settlement director, and they should read `DragonCore::Approach::Watcher` as it is.
- **Thermals** (§10) are not in M4b.
