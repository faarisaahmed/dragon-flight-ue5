# IMPL_M2: the Tíund vertical slice — one net-lag, one camp, capture and escape

Status: implementation spec for ROADMAP **M2**. It is the contract the work packages (§11) code against and the integrator follows (§10).
Inputs: `ROADMAP.md` Part A (C4, C5, C6, C9-C14, C24-C26, C28, C32, C33) and M2; `SYS_Hunters.md` (perception, director, fair play, restraint flight, capture/escape, perf tiers); `SYS_UI.md` §6; `STORY_BIBLE.md` §2 (tone), §3.4-3.5 (body, meters), §6 (the Tíund: ranks, look §6.3, gear §6.4); `IMPL_M1AB.md` (save blobs, prompts, markers, dialogue); `IMPL_M1C.md` (HUD modules, input actions, Taken card, UI shots); the web game's `js/hunters.js` and `js/hunterbase.js` (mechanics and numbers only).
Paths are relative to the repo root; `Public/` and `Private/` mean `Source/DragonFlight/Public|Private/`.

**The headers are written.** Every public header in §1.2 exists with full declarations and doc comments; `Data/World/Hunt.json` exists. A package implements the files behind them. A package may add **private** members and helpers to a header it owns; it must not change a public signature without saying so in its report. The Core headers' comments are **normative** (`DragonPerception.h` above all: the Python reference and the C++ are ported from it independently).

**Engine API checks without a build.** Read the UE 5.8 headers on the mini (read-only, no lock): `Tools/mini.sh cmd "grep -n 'IsAllowedToTick' '/Users/Shared/Epic Games/UE_5.8/Engine/Source/Runtime/Engine/Public/Subsystems/WorldSubsystem.h'"`. (Checked by the architect: `UTickableWorldSubsystem` has `IsAllowedToTick() final`, `Tick`, pure `GetStatId`; do not override `IsTickable`.) `build`/`game`/`shot`/`test`/`builder` are for the integrator only.

---

## 0. What "done" means

| Acceptance (ROADMAP M2) | Where it comes from |
|---|---|
| Here: the C++ perception table matches `Tools/hunt_reference.py` for all 40 cases within 1e-4 | `Tests/Core/test_perception.cpp` reads `Data/Hunt/perception_cases.json` + `perception_expected.json` (§8.1) |
| Here: the director-rule unit tests pass (+ bind, safety, save blob) | `test_director_rules`, `test_bind`, `test_hunt_safety`, `test_hunt_state` (§8.1) |
| Here: `check_includes.py` clean; `validate_hunt.py` passes; `hunt_reference.py --check` passes; Blender kit renders | §8.1, §9 |
| Mini: `-HuntSelfTest` logs the case table; **the flight parity golden** (`Saved/FlightGolden.txt`, 600 frames, zero restraint) is identical | §8.2, §8.3 (`DragonHuntVerify.h`) |
| Mini: AutoShot `hunt_camp_day`, `hunt_camp_night`, `hunt_alert`, `hunt_net_bloom`, `hunt_net_drape`, `hunt_knockdown`, `hunt_capture`, `hunt_cart_wake`, `hunt_hud_threats`, `ui_hud_{near,hunted,snared,pinned}` (+ `ui_hud_captive`) | §8.5 |
| Mini: `-HuntTelemetry` 2 Hz `[Hunt] stage=… bind=… wear=… proj=… tierA=… gt=…`; **hunt GT ≤ 1.8 ms** on the Bench `hunt_camp` leg | §8.6, §8.7 |
| Mini: safety `ensure`s never fire across a 10-minute scripted encounter (no burst within 3 m of a person, no knock-back over a drop > 2.2 m, no collapse/tip while occupied) | §7, §8.4 (`-HuntAutoplay -HuntAutoplayLoops=2`) |
| Mini: the scripted autopilot flies in, is netted, struggles, is captured, wakes in the cart and escapes: `[HuntAuto] PASS` | §8.4 |
| Playtest with an F8 report at a capture: the report shows the stage, Bind and site | §10 edit E3 |
| Free flight with zero restraint is BIT-IDENTICAL; AutoShot 40-44 within the run-to-run band; `-Bench` other legs within 2 % | §8.2; `-NoHunt` A/B (§1.3) |

Not in M2 (SYS_Hunters H2-H4, later milestones): Heat beyond a stored number, the habit map, beacons and relay, hounds and scent reading, towers, smoke and Drowse, sense mode, chart pins (M3), the stick-wall and doctrines, ships, frame-nets, harpoons, drop-nets, tethers and windlass lines, Huntmasters, the knarr net-pen and the Great Mew, Strain's flight effects (torn webbing: M4 Needs), MetaHuman bodies (M7).

---

## 1. Architecture

```
  UE-free core (Public/Core + Private/Core)  ── Tests/Core (clang, dev Mac)  ── Tools/hunt_reference.py (40 cases)
  DragonHuntCore (enums, Tuning, Rng)  DragonPerception (sight, LOS, light, sky/ground lum, exposure, cases)
  DragonBindModel (restraints, gates, Weariness/Strain, capture clock, last struggle)
  DragonHuntDirector (Brain::Mind FSM, Morale, Director stages, ThrowScheduler, slots, LeadThrow)
  DragonHuntSafety (MercyFuse, SafeKnockback, CartTipClear)  DragonHuntState (Hunt save blob)
        ▲ by value inside the UE objects
  ┌─────────────────────────── UWorld lifetime (game/PIE worlds only) ─────────────────────────────────┐
  │ UDragonLightSubsystem   gameplay lights, AmbientAt, snuff/ignite, point-light pool 8, FX hunt channel│
  │ UDragonHuntSubsystem    Hunt.json, FHuntPerson records, tiers + ADragonPerson pool (24), FHuntTerrain, │
  │   ├ UDragonHuntEncounter   stages, duties, throw scheduler                                            │
  │   ├ FDragonHuntProjectiles verlet nets (pool 16) → ADragonHuntNetPool (procedural meshes)             │
  │   ├ UDragonCaptivity       Taken → cart → ford / night → free                                         │
  │   └ ADragonHuntStructure*  net rack, brazier, horn post, lean-to, cage cart (IDragonBlastReactor)     │
  └────────────────────────────────────────────────────────────────────────────────────────────────────────┘
        ▲ pawn hooks (§10 F)                       ▼ FUiHuntView (FDragonHudHuntModel, once per frame)
  ADragonPawn ── UDragonRestraintComponent ── FDragonRestraintInput ──► FDragonFlightModel (bit-identical when empty)
  ADragonPlasma ── SparkStep (mercy fuse) / Blast            SDragonHudLayer: HuntMarks, ThreatRing, Exposure, BindCords, Struggle
  UDragonHuntVerify (-HuntSelfTest / -HuntAutoplay)  DragonHuntShots (hunt_*)  DragonHuntBench (hunt_camp)
```

- **Records are authoritative** (C24): people are `FHuntPerson` structs in a `TArray` on the subsystem; `ADragonPerson` actors are pooled visuals bound by tier. No `ACharacter`, no CMC, no AIModule, no navmesh, no Mass, no SmartObjects. `DragonFlight.Build.cs` needs **no new module** (ProceduralMeshComponent is already in).
- **Geometric hits** (C25): nets test the dragon's body sphere and two wing capsules (`FHuntDragonGeometry`, from `ADragonPawn::GetWingFrameM`). No new collision channel. **People have no collision** (C9: the spark's trace passes them; the mercy fuse handles them).
- **Units**: metres on UE axes everywhere in the hunt (as `GetPosM()`); centimetres only at UE calls. Yaws in radians unless `Deg`.
- **Ticks**: the pawn ticks in `TG_PrePhysics`, then the tickable subsystems (light, hunt) on game time (no work while paused or frozen), then Slate paints. So a hit applied by the hunt in frame N reaches the flight model in frame N+1 (the restraint component ticks before the pawn moves) — one frame, invisible.

### 1.1 Lifetimes

| Class | Kind | Notes |
|---|---|---|
| `UDragonLightSubsystem` | `UTickableWorldSubsystem` | game/PIE only; owns a transient pool actor with 8 `UPointLightComponent`s |
| `UDragonHuntSubsystem` | `UTickableWorldSubsystem` | game/PIE only; `OnWorldBeginPlay` loads Hunt.json and registers clearings; `SpawnStaticSites` from `ADragonGameMode::StartPlay` |
| `UDragonHuntEncounter`, `UDragonCaptivity` | `UObject` (Transient), `UPROPERTY` on the subsystem | |
| `ADragonPerson` | actor, pool of 24 spawned hidden (2 per frame) | `NotPlaceable`; meshes NoCollision, no physics |
| `ADragonHuntStructure` + subclasses | actors spawned by the subsystem | register as reactors in BeginPlay |
| `ADragonHuntNetPool` | transient actor | 16 procedural meshes |
| `UDragonRestraintComponent` | component on `ADragonPawn` (constructor) | |
| `UDragonHuntVerify` | `UObject` + `FTickableGameObject`, `UPROPERTY` on the game mode | only under `-HuntSelfTest` / `-HuntAutoplay` |

GC rules of IMPL_M1AB §3.2 apply: owning pointers are `UPROPERTY() TObjectPtr`, observing ones `TWeakObjectPtr`; structs hold no raw `UObject*`.

### 1.2 Files

Headers (written by the architect):

```
Public/Core/DragonHuntCore.h          roles, states, acts, gear, restraints, stages, horns, verbs, Tuning, Rng
Public/Core/DragonPerception.h        THE perception spec (sight, LOS, light, lum, exposure, the 40 cases)
Public/Core/DragonBindModel.h         Bind::Model, Gates, Condition (Weariness/Strain), CaptureClock, Struggle
Public/Core/DragonHuntDirector.h      Brain::Mind + Step, Morale, Director::Evaluate, ThrowScheduler, slots, LeadThrow
Public/Core/DragonHuntSafety.h        S1-S5: MercyFuse, SafeKnockback, CartTipClear
Public/Core/DragonHuntState.h         the Hunt save blob (v1, {}-compatible)
Public/DragonHuntTypes.h              UE aliases + Hunt.json defs + FHuntPerson + hits/threats/marks/telemetry
Public/DragonRestraintInput.h         FDragonRestraintInput (the flight model's field)
Public/DragonBlastReactor.h           EDragonForce, FDragonForceEvent, IDragonBlastReactor
Public/DragonLightSubsystem.h         UDragonLightSubsystem
Public/DragonHuntSubsystem.h          FHuntTerrain, UDragonHuntSubsystem
Public/DragonHuntEncounter.h          UDragonHuntEncounter
Public/DragonHuntProjectiles.h        FDragonHuntProjectiles, ADragonHuntNetPool
Public/DragonPerson.h                 kit slots, IDragonPersonBody (the M7 seam), FDragonRigidBody, ADragonPerson
Public/DragonPersonAnim.h             procedural poses (the web table + M2 acts)
Public/DragonHuntStructure.h          ADragonHuntStructure, Prop, NetRack, Brazier, HornPost, CageCart
Public/DragonRestraintComponent.h     UDragonRestraintComponent
Public/DragonCaptivity.h              UDragonCaptivity
Public/DragonHuntSfx.h                synthesised hunt sounds
Public/DragonHuntVerify.h             golden, autopilot, hunt shots, bench leg, UDragonHuntVerify
Public/UI/DragonUIHuntTypes.h         FUiHuntView and its parts (replaces M1C's placeholder)
Public/UI/Hud/DragonHudHunt.h         the 5 hunt HUD modules, FDragonHudHuntModel, FDragonUIFakeHunt
Data/World/Hunt.json                  the Lundr camp and its drag-road
```

Implementation files and owners: §11. Every `.cpp` includes its own header first and everything it uses (unity builds are off; `check_includes.py` rule 3).

### 1.3 Switches

| Flag | Effect |
|---|---|
| `-NoHunt` (or `Hunt.Off`) | no camp, no people, no clearing in the forest, no subsystem work, no hunt HUD data: the world is exactly M1C's (the A/B for every regression) |
| `-HuntTelemetry` | the 2 Hz `[Hunt]` line (§8.7) |
| `-HuntSelfTest [-FlightGoldenWrite]` | §8.3 (quits when done) |
| `-HuntAutoplay[=capture\|struggle\|night\|evade\|defend\|rate] [-HuntAutoplayLoops=N] [-HuntAutoplayQuit=0] [-HuntAutoplayHour=H] [-HuntAutoplayWeather=W] [-HuntAutoplayAgl=M]` | §8.4, §15 (add `-SkipTitle`; `-AllowStdOutLogVerbosity` for the `[Hunt]` Log lines) |
| `-AutoShot -AutoShotOnly=hunt_` | §8.5; the hunt gallery is planned only when the prefix names `hunt_` (or `-HuntShots`), so the default gallery is unchanged |
| `-Bench [-BenchOnly=hunt_camp]` | §8.6 |

Under `-AutoShot` (not staging a hunt shot) and `-Bench` (not on `hunt_camp`) the camp exists, stays calm, and is 13 km from the 40-44 mechanics shots and the other legs.

---

## 2. Canon as implemented

- **Names** (C1): "the Tíund" / "the Tithe" / "hood-men" in every player-facing string; `Hunt*` is the code prefix. The spark is "spark" in UI (never "plasma"). `Tools/UI/check_ui_strings.py` already bans bola, dart, ballista, springald, plasma; the hunt strings pass it.
- **Gear** (C4, STORY_BIBLE §6.4): the **hand fleyg-net** (the bola slot: 55 m, dragon < 60 m/s, 0.8 s wind-up tell, blooms and drapes on a wing) and the **throw-net** (14 m, grounded or hovering AGL < 6 m, over his body). No bolas, darts, ballistae, springalds, spears or blades anywhere, in code names included.
- **Meters** (C5): Bind, **Weariness** (absorbs Vigour/Drowse/Rest), **Strain** (absorbs Health's injuries, 4 bands). `Health` and `Respawn()` are deleted; `GetHealth()` survives as a shim (`100 - Weariness`) for M1C callers. Fed, Wet wings, Wind and Passenger comfort are M4.
- **No input lag** (C6): Weariness shows as slower beats (the rig's amplitude) and the HUD; never as steering delay.
- **Spark vs people** (C9): mercy fuse at 4 m short (fuse radius 3.5 m, burst ≥ 3 m clear); within 10 m knocked flat **45-75 s**, visibly breathing, then a groggy get-up; within 25 m stagger. Plasma on gear and the ground is unchanged.
- **Capture** (C10, C11): Bind ≥ 100 (≥ 60 when Weariness is full), grounded, ≥ 3 un-knocked hood-men within 25 m, held 1.5 s → the 3-pulse last struggle (hold-assist and auto modes from `FDragonUISettings::Struggle`) → Taken. In Saga, only once the flag `hunt_capture` is set (Ch V); before that it is a chase.
- **Where he wakes** (C12): the **cage cart** on its drag-road; tip it at the ford, or slip out at night. Restraints are falconry ones: **hood, jesses, wing-hobble** — no muzzle.
- **Taken card** (C13): Break Free is the default and is always played out; Return to last rest only on Gentle.
- **People** (C24) records + pooled visuals; **hits** (C25) geometric; **nets** (C26) verlet in flight, held to the wing once they hit.
- **Verbs** (C32/C33): tail sweep (4), huff (3), crouch (C on foot), interact/bite (R on the ground), wing-buffet (= hover downwash). All already in `Data/Input/bindings.json`.
- **Look** (C3, STORY_BIBLE §6.3): iron cap with mail curtain or sealskin hood with the falcon-hood crest, felt smoke-mask (smoke-men; the lag-leader's kit carries one at the belt in M2), walrus-hide over quilted wadmal, rope-guard sleeves, drogue floats on the back, the fleyg-net pole, one dyed role element (net crews ochre, horn-man woad), the lag's wool tab (Rauðlag red). No horns on helmets, no full-face masks, no studs.

---

## 3. Data

### 3.1 `Data/World/Hunt.json` (written; schema)

```
{ "version": 1,
  "camps": [ { "id", "island" (Places.csv id), "lag" (tab colour id), "centre": [x, y], "radius",
               "clearingInner", "clearingOuter", "road", "netsStock",
               "spots": [ { "id", "kind": seat|work|pile|bed|post|fire|gate|slot|way, "x", "y", ["z"], ["yaw" deg],
                            ["act": work|tend|...], ["structure"] } ],
               "links": [ [spotId, spotId], ... ],
               "structures": [ { "id", "kind": netrack|brazier|hornpost|leanto|cagecart|prop, "mesh", "x", "y",
                                 ["yaw"], ["radius"], ["lit"] } ],
               "people": [ { "id", "role": lagleader|netthrower|thrownetter|hornman|watch|crew, "bed", ["post"],
                             ["owl"], ["torchAtNight"], ["kit"], ["seed"] } ] } ],
  "roads": [ { "id", "points": [[x, y], ...], "ford" (vertex index), "fordRadius", "fordDepth", "wakeBeforeFord", "speed" } ],
  "tuning": { "<Key>": number } }
```
Metres on UE axes (x = web x, y = web z, north = −y); z snapped to `HeightAt` at load unless given; yaw in UE degrees. `DragonHuntData.cpp` parses it with `FJsonSerializer`, logs `[Hunt] data camps=1 people=8 structures=9 roads=1` or each error with its path (`camps[0].spots[3].kind: unknown 'bench'`) and returns false (no camp, logged once; the game runs as `-NoHunt`).

The camp: Lundr's clearing. The web point (4190, 6953) is the west lip of a shelf (92-104 m, 4185..4285 × 6900..7030 on the 4033 heightmap); the camp is centred at (4230, 6962) so it fits on the flat. The forest mask covers it, so the camp registers a **clearing** (no trees within 40 m, the mask's cover back by 56 m; edit S in §10). The drag-road runs ~722 m north over the moor to the flat upper reach of World.json river 117, fords it at (4430, 6368) (vertex 12, ~609 m), and ends on the bluff above the shore (the night route's stop). He wakes 130 m short of the ford. Max slope along it 0.42 on the 11 m heightmap (validator limit 0.45).

Loading: `Data/World/Hunt.json` when it exists (dev, `mini.sh sync` copies it), else `Content/WorldData/Hunt.json` (a package; edit C copies it). `Hunt.Reload` re-reads it live (non-Shipping), resetting the camp.

### 3.2 `Data/Hunt/`

| File | Git | Writer |
|---|---|---|
| `perception_cases.json`, `perception_expected.json` | committed (small) | `Tools/hunt_reference.py` |
| `<name>.glb` (the kit, §9) | ignored (edit Q) | `Tools/HuntKit/build_kit.py` |
| `Previews/*.png`, `Previews/contact_sheet.png`, `Previews/readability_200m.png` | ignored | build_kit |
| `kit_stats.json` | committed | build_kit |

`mini.sh sync` already copies `Data/Hunt` and `Data/World/Hunt.json`. The builder imports the glbs (edit C).

### 3.3 Kit names (the contract between §9 and the game)

Structures (meshes at `/Game/World/Hunt/<name>/<name>`, Nanite on, complex-as-simple collision): `net_rack`, `brazier`, `leanto`, `horn_post`, `drogue_rack`, `chop_block`, `cage_cart_body` (bed + shafts), `cage_cart_cage` (bars, roof), `cage_cart_door`, `cage_cart_wheel` (one wheel, origin at its hub).
Person slots (Nanite off, no collision): `p_torso`, `p_torso_mail`, `p_head`, `p_arm` (one arm, origin at the shoulder, hanging −Z), `p_leg` (origin at the hip), `p_back_drogues`, `p_tab`, `p_role_sash`, `iron_cap` (with mail curtain), `sealskin_hood`, `smoke_mask`.
Props (no collision): `prop_fleyg_pole` (folded net on a forked 3.2 m pole, origin at the grip), `prop_throw_net` (folded bundle), `prop_horn`, `prop_torch`, `prop_cord`, `drogue_float`.
Captivity: `dragon_hood` (tarred sail-leather hood for his head, ~1.6 m long, origin at the eyes).
Missing meshes fall back to engine primitives (`/Engine/BasicShapes/{Cube,Cylinder,Sphere}` with `BasicShapeMaterial` tinted by a MID), so every package works before the kit is imported. Interchange may nest assets as `<name>/StaticMeshes/<name>`: `FDragonPersonKits::LoadKitMesh` tries both paths, as `ADragonVillage::LoadKit` does.

### 3.4 Strings (`Content/UI/Strings/UI/hunt.csv`, package P8; prefix `ui.hunt.*`)

Every hunt string a package needs, with these keys (the owner of the call site uses the key; P8 writes the text):
- Horn subtitles (P3, through `UDragonDialogueSubsystem::SayText(FName("hunt_horn"), …, 2.5 s)`): `ui.hunt.horn.format` "Horn, {dir}, {band}: {call}", `ui.hunt.horn.sighted` "SIGHTED", `.converge` "TO ME", `.down` "DOWN", `.away` "AWAY", `.rise` "RISE"; bands `ui.hunt.band.close` (< 400 m) / `.near` (< 1 km) / `.far`; `{dir}` from `dir.<x>` (existing compass keys).
- Restraint prompts (P7, bus source `restraint`, priority Struggle): `ui.hunt.prompt.netted_air` "Netted. Thrash [{left}] [{right}] or roll it off", `.netted_ground` "Netted. Spark down to burn it, or bite [{interact}]", `.cant_takeoff` "Can't take off: netted", `.cant_takeoff_hobble` "Can't take off: wings strapped", `.burning` "Burning the net…", `.biting` "Biting through…", `.struggle` "Heave! [{left}] [{right}] on the beat", `.struggle_hold` "Hold [{interact}] on the heave".
- Captivity (P7): `ui.hunt.cap.waking`, `.riding` "Wait for the ford", `.ford` "Throw your weight: [{left}] [{right}] on the haul", `.tipped_hood` "Shake the hood off", `.tipped_hobble` "Bite the wing-strap [{interact}]", `.night_hood` "Rub the hood off on the bars, unseen", `.night_pin` "Bite the door-pin [{interact}] while he looks away", `.night_slip` "Away, on foot. Find an edge or a fire for the strap", `.free` "Free. Fly.", `.seen` "Seen. The guard bangs the bars."
- HUD (P8): `ui.hunt.struggle.heave` "HEAVE", `.hold` "Hold", `.thrash` "Thrash", `.burn` "Spark down to burn", `.bite` "Bite", `ui.hunt.exposure.{hidden,shadowed,seen,lit}` (tooltips), `ui.hunt.tutorial.first_net` "Double-tap [{knife}] to roll clear" (SYS_UI §6.3's one slow-motion tutorial).
- Collapse (integrator, pawn literal kept as today's pawn prompts): "He lies down, spent."

### 3.5 Tune keys

HUD layout: `Hunt.*` in `Content/UI/Tune.json` (defaults in code; the integrator appends them, §10 U6). Gameplay overrides: Hunt.json `"tuning"` (`UDragonHuntSubsystem::GetWorldDef().Tune(Key, Default)`), for playtest dials: `HandNetBind`, `ThrowNetBind`, `HandNetRangeM`, `ThrowNetRangeM`, `WindUpS`, `SightMul`, `RateMul`, `CaptureStanding`, `KnockMinS`, `KnockMaxS` (clamped to 45..75 whatever the file says).

---

## 4. The dragon: restraint, flight, condition, capture, captivity

### 4.1 Restraints (DragonBindModel.h is normative)

| Kind | Bind | Attach | Snare(s) | Weariness | Shed by |
|---|---|---|---|---|---|
| HandNet | 24 | the hit wing | 2.5 | +6 | wrench (−0.12/crossing), barrel roll (Bind < 35, all at once), bite 1.2 s, ground burn 1.5 s, spark in flight before it lands |
| ThrowNet | 30 | Body | 4.0 | +6 | ground wrench (−0.06), bite 3 s, ground burn 1.5 s |
| Hobble / Jesses / Hood | 60 / 20 / 0 | Body / Legs / Head | — | — | captivity steps only |

Wing X = Σ(attach X) v/40 + Σ(Body) v/80; LegBind = Σ(Legs, Body) v/30 (v = BindValue × BindMul × Integrity). Gates: no burst at Bind ≥ 40; no roll at Bind ≥ 35; no knife if a wing > 0.3; no zoom/dive while Lift < 0.7; no take-off with a body net, the hobble, or LegBind ≥ 0.5; walk ×0.4 (legs) / ×0.25 (body net). Nobody within 60 m: integrity −0.02/s (Bind falls ~2/s).

One hand net on the left wing: WingL 0.6 → Lift 0.76, Asym 0.48: he can still fly at ≤ 100 m/s, spiralling left, no roll, no knife; two: Lift ≤ 0.6, no burst; a net on each wing: Lift 0.52 (barely holding); three: a forced glide down ≤ 24 m/s. That is STORY_BIBLE's "forces a glide".

### 4.2 Flight under restraint

`FDragonRestraintInput` (header comment is the spec) goes into `FDragonFlightInput::Restraint`. The edit (§10 A) puts every term behind `bR = In.Restraint.IsActive()`; with nothing on him the model executes exactly its old instructions. The hit's first moment keeps the established feel (`Flight.Snare(SnareS)`: ×0.55 airspeed, rolls cleared, Level); the per-wing terms carry the sustained effect. Forced sink ≤ 24 m/s < `SAFE_CLOSING` 26 (S5): a bound dragon is never hurt by the ground it is dragged to.

### 4.3 Shedding (the player's verbs while bound)

| Verb | Input | Where |
|---|---|---|
| Thrash (wrench) | alternate A/D past ±0.55 (the existing `SNARE_SHAKE` crossing) | air: hand nets; ground: any net |
| Roll | double-tap Q/E (Bind < 35) | air: sheds every hand net |
| Bite | hold Interact (R) on the ground or swimming | weakest first: hand net 1.2 s, jesses 2 s, hobble/throw-net 3 s |
| Burn | grounded, hold Fire with the camera pitched below −0.35 rad (or no aim target within 60 m): 1.5 s, costs 2 spark charges | every net within 4 m |
| Spark a net in flight | the bolt's step passes within 2 m of a blooming net | splits it (Burning), the bolt flies on |

### 4.4 Condition (C5)

Weariness 0-100 and Strain 0-100 (`Bind::Condition`). Impacts keep `ADragonPawn::Impact`'s damage curve but feed Strain ×0.6 (edit F). **Spent** (Weariness 100): both wings at least 0.6 (he can glide down, not climb) and capture needs only Bind 60. **Collapse** (Strain 100, or Weariness 100 with nobody within 60 m): he lies down where he is for 3 s ("He lies down, spent."), 2 game-hours pass (`UDragonHuntSubsystem::AdvanceClock`), Weariness 40, Strain one band less. At sea or in the air he is set down on the nearest dry, gentle ground found by the old `Respawn` spiral **run over 4 frames on `UDragonWorldSubsystem::HeightAt`** (steepness from 4 HeightAt samples at ±3.2 m; never `SolidAtM`, never `GroundAttitude`, which calls it). Strain heals 0.05/s when calm until M4's lair rest; its flight effects (torn webbing) are M4.

### 4.5 Capture and the last struggle

The restraint component runs `Bind::CaptureClock` each frame (needs `UDragonHuntSubsystem::CountStandingWithin(PosM, 25) >= 3` and `IsCaptureAllowed()`); on completion it calls `OnCaptureConditionsMet` → encounter stage Secure → `BeginStruggle`: letterbox 0.4 s (the scene director's letterbox through `ADragonSceneDirector`'s public furniture if available, else the HUD struggle ring alone), the 0.9 s chant drum (`DragonHuntSfx::HaulDrum`), 3 heaves. ThrewOff: everyone within 25 m is **knocked 4-6 m** (safe shoves), Bind −15 per win −25 more (`Model.Relieve`), 2 s mercy, the encounter goes back to Close. Captured: `UDragonCaptivity::BeginCapture`.

### 4.6 Captivity (DragonCaptivity.h is normative)

`Taking` 2.5 s (fade, rope, chant, three short horn blasts) → the UI pushes `EDragonScreen::Taken` (pauses) → **Break Free** → `ChooseBreakFree`: clock +8 h; the cart on the road 130 m short of the ford; 4 haulers + 2 escorts from the lag; the pawn captive in the cage (hood, hobble, jesses); `Waking` 4 s → `Riding` at 1.3 m/s (~100 s) → `Ford`: four on-beat weight throws in a row tip the cart **away from the haulers** (they let go and step clear first; S3) → `Tipped`: in the water, the hood snags off, bite the hobble 3 s and the jesses 2 s → `Free` → take off → once > 300 m from every person and unseen 14 s → "Away" → `Done`: Hunt blob `escapes++`, flag `hunt_escaped`, autosave (label "Escaped"), `OnEscaped(camp, "ford")`. Missing the ford → `Night` (the cart stops at the bluff, 23:00, one guard): hood (6 crossings unseen) → pin (4 s unseen) → slip out → strap (bite at a sharp rock 4 s, or burn at a brazier 2 s) → Free. Seen: bars banged, Weariness +20, that step resets; after 2 failures the guard dozes (attention ×0.3), after 4 a squall snaps the pin. Nothing soft-locks.

---

## 5. People and the director

### 5.1 Records, tiers, rates

`Significance = (engaged ? 1000 : 0) + RoleWeight · 1e4 / max(d², 100) · (on screen ? 1.5 : 1) + (Alert ? 200 : 0)` every 0.25 s; A: < 200 m or engaged (cap 24), B: < 800 m (cap 48), C: < 2.5 km (no actor), D: beyond. Hysteresis ±15 %. Pool of 24 `ADragonPerson`, ≤ 2 binds per frame. Rates: perception A 10 Hz / B 4 Hz / C 1 Hz (staggered by seed); LOS re-cast A 0.25 s, B 0.5 s, C 1 s (C: no background classification); movement A 30 Hz, B 15 Hz, C 2 Hz; `OwnLight` re-read every 0.8-1.2 s (web).

### 5.2 Perception

`DragonPerception.h` is the whole model. The stealth sample is built once per frame (`BuildSample`): `DragonState` from the pawn (`GetPosM`, `GetVelocityM`, `IsGrounded`, `IsSwimming`, `IsCrouching`, `GetFlight().GetSpeedRatio()`, `GetWalkSpeed`, `WebRig->GetWingAmp/GetGlide`, `Flight.bBursting/bTurbo`, `GetSinceSparkShot`, splash/huff timers from NotifyDragonEvent, `GetWet01`), `LightOn = UDragonLightSubsystem::AmbientAt(chest)`, `PlasmaGlow` 1 while a shot is pending then decaying over 2 s. Building occlusion (one `ECC_Visibility` trace eye→chest for tier A within 400 m of a village plot, only when the heightfield says clear) is the UE side's only addition; the Lundr camp has no village plots near, so M2 never traces.

### 5.3 The mind and the routine

`Brain::Step` is web `update()`'s state logic, verbatim (header). An alert man **shouts** (web `SHOUT` 150 m: others within get `Notice(dragon, 0.75)`; sleepers within 170 m wake 1.5-6 s later), and the encounter begins. The routine is web `plan()`: night 22:00-05:30 asleep in the lean-tos (owls by the fire until 01:00), meals 06:00/12:00/18:30 at the fire seats, by day work (mend at the rack, splice, tend the braziers), haul (pile → work, stoop), chat; the watch stands his post (sits 55 % of the night if a seat is near); the horn-man stays by his post; the watch carries a torch at night (a 14 m hand light). Braziers are lit at 19:30 by whoever passes, put out at 07:00.

### 5.4 The encounter (DragonHuntEncounter.h)

Stages by `Director::Evaluate` (0.5 s), duties per stage, the throw scheduler for the whole lag (Watchful: ≤ 2 in the air including wind-ups, 0.55 s stagger, no throw while the newest restraint is < 1 s old, 2 s mercy after any shed, none during the struggle or captivity). A hand-net throw: pick the standing net-thrower in his ring slot with `HandNetWindow` and the best own `Vis` → 0.8 s wind-up (`Act::WindUp`, `DragonHuntSfx::NetWhirr`, the HUD's WindingUp eye) → release from his right hand (`ADragonPerson::GetJointM(HandR)`, or chest + 0.8 m when no actor) at `HandNetSpeed` 26 m/s with `Director::LeadThrow` at `Accuracy(own vis, d, range, speedT, AimMul)`. A throw-net: the netter Approaches from behind (> 70° off his facing) to ≤ 14 m and casts (`ThrowNetSpeed` 12, nearly flat) when `ThrowNetWindow` holds; then Rearms at the rack (`ADragonNetRack::Take`; 6 per day). Priority throw on a take-off attempt (the next allowed throw goes at once). Morale per `Hunt::Morale`; below 0 a man flees 40-80 m, then regroups.

### 5.5 Forces on people (DragonHuntForces.cpp)

| Force | Knocked (45-75 s) | Staggered (1.5-3 s) | Morale | Other |
|---|---|---|---|---|
| Spark burst (ground or mercy air-burst) | < 10 m, shove 2-4 m away | < 25 m, shove 0.5-1 m | knocked −0.3 | noise 2,500 m; reactors; `Ignite` lights within 6 m; nets on the ground within 4 m burn |
| Downwash (hover AGL < 18 m, strength = the pawn's Wash) | only a hover HELD >= 2 s within 8 m at strength >= 0.5 (round 2); < 14 m after 0.6 s: a sprawl (4.7-7.7 s) | < 30 m | | snuffs lights (UDragonLightSubsystem); scatters the rack's laid nets 60 s |
| Tail sweep (6 m arc behind him, 1.4 s cooldown) | in the arc, shove 3 m | | | tips braziers |
| Huff (20 s cooldown) | | < 60 m | −0.6 | noise 1,800 m |
| Low pass (burst at AGL < 12 m) | < 18 m of his line | | | noise 300 m |

Every shove goes through `Safety::SafeKnockback` (S2) and is checked by `IsSafeShove` (ensure); every knock through `Brain::Knock` (S4). Knocked men lie on their backs breathing (`DragonPersonAnim` Lying), then a 2.2 s groggy get-up, then Search with awareness 0.5 (web). Nobody is ever "dead": there is no such state.

### 5.6 Horns

`SoundHorn(person, call)`: the horn-man (or, if he is down, the lag-leader's shout without a horn) blows for `DragonHuntSfx::HornSeconds(call)` (pose HornBlow; a call while he is still blowing, or within 0.4 s of the last, waits in his queue: round 2), the sound plays at his head, the subtitle is pushed (§3.4), and the call's effect applies (SYS_Hunters §3.7 within 1.5 km, 0.8 km in rain > 0.5 or storm): Sighted → everyone within range Notice(estimate ±10 %); Converge → members join; Down → netters sprint; Away → the encounter ends. M2 has one camp, so a call reaches only it.

### 5.7 Movement (DragonHuntMove.cpp)

Ground following on `HeightAt`. Local steering: 8 candidate headings scored by goal alignment, slope (refuse > 0.7 rise/run), ledges (refuse a 2.2 m drop within 2.5 m: web `walkToward`), water (`DepthAt` > 0.8 refused), structure footprints (`FHuntStructureDef::RadiusM` + 0.6), separation 1.2 m, forest density (speed ×(1 − 0.4 c)). Routine walks follow the camp's spot links (BFS over ≤ 40 spots). Speeds: walk 1.25-1.6 m/s by seed, investigate ×1.2, run 4.5 m/s, alert pursuit ×PursuitMul. People never enter water deeper than 0.8 m and never stand within 3 m of the cart's tip box while it rocks.

---

## 6. HUD (DragonHudHunt.h, DragonUIHuntTypes.h)

- **Modules and order**: header comment of `DragonHudHunt.h`. HuntMarks under Markers; ThreatRing above the reticle; BindCords and Exposure with the condition cluster; Struggle above the banners and under the prompts.
- **Presence**: HuntMarks use `Alpha(Markers)` raised to 1 while Hunted; Exposure `Alpha(Instruments)` raised to 1 while `bShowExposure`; ThreatRing and Struggle are always drawn (they survive HUD mode Off, SYS_UI §5.2) but not under a cutscene. Pinned dims the other general modules to 0.4 (the layer reads `Frame.Hunt.Struggle.Mode`). **Captive** draws only Prompts, Subtitles, Letterbox, Struggle (with the captive objective line), HuntMarks (the guard's) and Exposure.
- **Condition cluster**: the M1C `FHudCondition` is kept; `FDragonHudHuntModel::Build` feeds it real data (`Vigour01 = 1 − Weariness/100`, `Bind01`, Strain band 1 → Bruised glyph, 2+ → TornMembrane glyph) after `BuildCondition` ran.
- **Machine inputs**: `bHunted`, `bBound`, `bNearPeople` from `FUiHuntView` (edit U4).
- **The first net** ever thrown at him (per saga; settings flag `hunt_first_net`): 30 % time dilation for 1.2 s and the tutorial prompt (SYS_UI §6.3's only slow-motion tutorial).
- **Fake scenes** (`-UiFake=near|hunted|snared|pinned|captive`): `FDragonUIFakeHunt::Fill` (P8), deterministic at the frozen time.

---

## 7. Safety invariants (NOBODY DIES)

All checks route through `UDragonHuntSubsystem::SafetyFailed(Rule, Detail)`: `UE_LOG(LogDragon, Error, "[Hunt] SAFETY %s: %s")`, `ensureMsgf(false, ...)` in non-Shipping, `++EnsureCount` (in telemetry and the autoplay verdict, which FAILs on any).

| # | Rule | Enforced by | Asserted where |
|---|---|---|---|
| S1 | No spark bursts within 3 m of a person (knocked ones included) | `SparkStep` → `Safety::MercyFuse` (fuse 3.5 m, burst 4 m short, then stepped back until ≥ 3 m clear) before every sub-step trace | `ADragonPlasma::Explode` (edit H): `NearestPersonM(At) < 3` → SafetyFailed |
| S2 | No knock-back over a drop > 2.2 m, into water > 0.8 m, or to within 2.5 m of such a drop | `Safety::SafeKnockback` for every shove (spark, buffet, tail, throw-off) | after each shove: `Safety::IsSafeShove(start, end)`; per second for every knocked man: ground under him within 0.3 m of `HeightAt` |
| S3 | Nothing heavy comes down where people stand; no collapse while occupied | `ADragonCageCart::CanTip` (haulers released and clear, `Safety::CartTipClear` 3 m); `ADragonHuntStructure::CanCollapse` (nothing collapses in M2) | at the tip's start and end: CartTipClear again |
| S4 | A knock-down lasts 45-75 s, ends in a get-up, with visible breathing | `Brain::Knock` (Rng in [45, 75], Hunt.json can't widen it) | on every Knocked: `Safety::IsLegalKnock(KnockTotal)`; `ADragonPerson` while Lying: `Pose.ChestScale` must vary (the anim's breath) |
| S5 | A bound dragon never sinks faster than 24 m/s | `FDragonRestraintInput` → the flight edit's −24·(0.5 − Lift)/0.5 target | the restraint component: while `FlightInput.IsActive()` and no manoeuvre, `Flight.ClimbVel ≥ −26.5` after the first second of the hit (the Snare's own −26 sink is the established feel) |
| — | No ragdoll, no physics on people, no "dead" state, no blood | `ADragonPerson`: NoCollision, `SetSimulatePhysics` never called; enums have no death | code review + the self test's static check (`[HuntTest] people physics off`) |

---

## 8. Verification

### 8.1 Here (dev Mac)

- `make -C Tests/Core` (adds `test_perception`, `test_bind`, `test_director_rules`, `test_hunt_safety`, `test_hunt_state`). `test_perception` has hand cases (endpoints of Daylight/SkyLum/Silhouette; flat open LOS = 1; a ridge blocks; a 0.6 forest band attenuates exactly as `exp(-c k seg)`) and the 40-case table from `Data/Hunt/` (via `DF_REPO_ROOT`) within 1e-4. If the JSON files are absent it fails with "run Tools/hunt_reference.py" (not a silent skip).
- `python3 Tools/hunt_reference.py` writes the cases and the expected table; `--check` recomputes and compares with the committed expected (1e-9: same code). The 40 cases cover (≥ 1 each): noon snow (air, ground), noon grass, up-sun dazzle, dusk over dark sea (low), dusk west vs east, night open, night by a brazier (dragon lit), night observer in firelight (dazzle), moon silhouette, aurora, lightning flash, overcast, rain, fog, forest band 0.6 at 200 m, undergrowth (grounded in forest), ridge block, last-4 m grazing tolerance, keen vs calm FOV edge, behind (fov 0), within 5 m behind ("hears it breathe"), the elevation penalty air vs ground vs keen, heard only (no LOS), heard with LOS, crouched, swimming, hovering, burst noise, turbo, the tower watch (roleSight 1.2), each difficulty, plasma glow at night, the range edge (d just inside and outside range), exposure bands.
- `python3 Tools/HuntKit/validate_hunt.py` (P2): Hunt.json schema, ids unique, every spot/post/bed reference resolves, spots within `radius` of the centre, every spot's ground within 3 m of the camp median and slope < 0.35 (4033 heightmap), road slope ≤ 0.45, the ford within 6 m of a World.json river polyline, links connected, people roles legal, banned words (bola, dart, ballista, springald, spear) absent.
- `python3 Tools/check_includes.py` on every new file.
- Blender: `build_kit.py` renders previews and the 200 m readability sheet (§9).

### 8.2 The flight parity golden (procedure)

1. **Before** the flight-model edit (§10 A), integrate P9's `DragonFlightGolden.cpp` + `DragonHuntVerify.cpp` (they compile against the unedited `FDragonFlightInput`: the golden script never touches `Restraint`) and build.
2. `Tools/mini.sh game golden_write -HuntSelfTest -FlightGoldenWrite` → `Saved/FlightGolden.txt` on the mini; `Tools/mini.sh fetch Saved/FlightGolden.txt Saved/FlightGolden.pre.txt` keeps a copy here.
3. Apply §10 A (and everything else), build.
4. `Tools/mini.sh game golden_cmp -HuntSelfTest` → `[HuntTest] golden PASS frames=600 fnv=…` or `FAIL line 421: expected … got …`. Any FAIL stops the integration until the flight edit is fixed.
5. The golden stays on the mini; any later change to `DragonFlightModel.cpp` re-runs step 4 (the nightly does).

### 8.3 `-HuntSelfTest` (mini)

Waits 3 s of world time, then logs: the 40-case table (`[HuntTest] case=<name> trans=… bg=… sil=… range=… vis=… aware1s=… ok|DIFF`), `[HuntTest] perception 40/40 PASS`, the golden (8.2), Core smoke (`Bind 4 nets → gates`, `scheduler cap/stagger/mercy`), Hunt.json loaded and the camp spawned (`people=8 structures=9 road=722 m ford=609 m`), the mercy fuse against the live camp (a synthetic bolt aimed at each person: burst ≥ 3 m), `SafeKnockback` from each person's spot in 12 directions (all safe or zero), people physics off. Ends `[HuntTest] ALL PASS` / `FAIL n` and quits.

### 8.4 `-HuntAutoplay` (mini)

`Tools/mini.sh game hunt_auto -HuntAutoplay -SkipTitle -HuntTelemetry` → steps per `DragonHuntVerify.h` (`[HuntAuto] step=… t=…`), verdict `[HuntAuto] PASS t=412s ensures=0 knocks=3 (45.0-75.0) shoves=7 safe` (or FAIL with the step). `-HuntAutoplay=struggle` exercises the throw-off. The 10-minute safety soak: `-HuntAutoplay -HuntAutoplayLoops=2` (≈ 14 min, `DF_MAXSEC=1100`). Delete the autosave it makes (it writes only in a saga; under `-SkipTitle` there is none: free flight).

### 8.5 AutoShot `hunt_*`

`Tools/mini.sh shot hunt_ m2a` (and `shot ui_hud_ m2a -UiFake` for the HUD fakes). Shots (fixed camera unless chase):

| Shot | Stage | Camera |
|---|---|---|
| `hunt_camp_day` | 11:00 Fair, routine (seated at the fire, two mending, watch at post) | 70 m south-east, 25 m up, looking at the fire |
| `hunt_camp_night` | 23:00, braziers + fire lit, owl by the fire, watch with torch | same |
| `hunt_alert` | the dragon hovering 60 m north, AGL 30; everyone Alert (marks), horn-man blowing | chase, panel on |
| `hunt_net_bloom` | a hand net staged 9 m off his left wing at Bloom01 0.7, thrower in follow-through | side camera |
| `hunt_net_drape` | a hand net draped on the left wing, flying bound (spiralling), 40 m/s | side camera |
| `hunt_knockdown` | 3 men knocked at 6-9 m from a fresh air-burst (flash), one getting up | 25 m away at eye height |
| `hunt_capture` | grounded, two throw-nets, 4 men bracing, struggle letterbox | chase low, panel on |
| `hunt_cart_wake` | in the cart on the road (hooded), haulers on the rope, dusk | at the bars (chase disabled) |
| `hunt_hud_threats` | Pin stage, two nets incoming (TTI 1.6 and 0.9), marks, threat arcs | chase, panel on (Slate capture) |

Judge against run-to-run noise with `python3 Tools/imgdiff.py`.

### 8.6 Bench `hunt_camp`

`DragonHuntBench` (P9) + edit J. Bench.txt line `hunt_camp … huntGT avg=… p99=… max=… budget=1.80 PASS|FAIL`; the acceptance is avg ≤ 1.8 ms.

### 8.7 Telemetry

`-HuntTelemetry`, 2 Hz: `[Hunt] stage=pin st=3.5 bind=24 wear=12 strain=0 proj=1 wind=1 tierA=8 tierB=0 alert=6 down=0 gt=0.62 gtavg=0.71 ens=0`. Plus one-off lines: `[Hunt] encounter begin camp=camp_lundr`, `[Hunt] horn sighted by lundr_horn`, `[Hunt] throw handnet by lundr_thrower_1 d=48 acc=0.62 tti=1.9`, `[Hunt] hit handnet wingL bind=24`, `[Hunt] shed id=3 by roll`, `[Hunt] knock lundr_crew 61.2s shove=3.1m`, `[Hunt] capture`, `[Hunt] captivity phase=ford`, `[Hunt] escaped method=ford`.

### 8.8 UE automation (`Private/Tests/DragonHuntTest.cpp`, P9)

`DragonFlight.Hunt.Data` (Hunt.json parses, camp spawns, ids resolve), `DragonFlight.Hunt.Perception` (the 40 cases in-engine), `DragonFlight.Hunt.Golden` (compare when the golden exists, else skipped with a warning), `DragonFlight.Hunt.Save` (CaptureData/RestoreData round trip; `{}` loads). `Tools/mini.sh test DragonFlight.Hunt`.

### 8.9 F8

Edit E3 adds `hunt stage=<s> bind=<b> wear=<w> strain=<s> camp=<id> captivity=<phase>` to the report's Where line; the save dump carries the Hunt blob.

---

## 9. The hunt kit (`Tools/HuntKit/build_kit.py`, P2)

Blender 4.5 headless, the VillageKit pattern (`/Applications/Blender.app/Contents/MacOS/Blender -b -P Tools/HuntKit/build_kit.py -- [--only a,b] [--no-render] [--no-export] [--samples N] [--sheet] [--seed N]`): metres, Z up, origin at ground centre (props and limbs: at their grip/joint, §3.3), front = local +X, glTF export `export_yup=True` (UE Interchange brings it back X forward, Z up), one mesh object per file named like the file, materials embedded (simple PBR colours and procedural noise baked to small 256-512 px textures at most; no downloads needed). Helpers may live beside it (`hunt_geom.py`, `hunt_parts.py`, `hunt_people.py`).

- **Real-world sizes**: net rack 5 m long × 2.4 m tall (three poles, two rails, tarred nets hanging in folds, net-sinkers); brazier 1.5 m iron tripod + basket (coals as an emissive-ready separate material slot `M_Hunt_Coals`); lean-to 4.5 × 3 m, 2.2 m high, turf on hide over poles; horn post 2.4 m carved stake with a cow-horn on a thong; drogue rack (two sealskin floats on a pole); chopping block; the cage cart: a two-wheeled cart 4.8 m long with shafts and a drag-rope, the cage 4.2 × 2.6 × 2.8 m of oak bars and iron bands with a hide roof, a pinned door (separate), wheels 1.3 m (separate, hub origin); `dragon_hood` for his head.
- **People** (STORY_BIBLE §6.3, 1.78 m man): torso (walrus-hide jerkin over quilted wadmal; `p_torso_mail` for the lag-leader), head, arm with rope-guard sleeve wound with cord, leg with sealskin boot, `iron_cap` with a flared mail curtain, `sealskin_hood` with the stitched falcon-hood crest, `smoke_mask` (felt bag over the lower face with a horn spout), `p_back_drogues` (two sealskin drogue floats), `p_tab` (wool tab), `p_role_sash` (the dyed role element, white so the game tints it). Props: `prop_fleyg_pole` (3.2 m forked pole with the folded fleyg-net), `prop_throw_net`, `prop_horn`, `prop_torch`, `prop_cord`, `drogue_float`.
- **Readable at 200 m from the air**: silhouettes are exaggerated about 10 % where it reads (the curtain flare, the pole's length and fork, the drogues' bulk, the mask's spout); the role sash is wide. The script renders `Previews/readability_200m.png`: each person kit assembled in the standing pose at 200 m with a 55° camera (≈ 9 px tall at 1080p) beside the same at 30 m, so a human can judge it.
- **Budgets** (in `kit_stats.json`): structures ≤ 30k tris (the cart ≤ 40k with its cage), person parts ≤ 1.5k tris each (a whole person ≤ 8k), props ≤ 1k. No horns on helmets, no full-face masks, no studs, no weapons.
- Outputs to `Data/Hunt/` (§3.2). The builder's `ImportHuntKit` (edit C) imports them to `/Game/World/Hunt/<name>`.

---

## 10. Integrator: edits to existing files

Do these after all packages land (except §8.2 step 1), then build. Code is exact where given; "anchor" names the existing line to put it beside.

**A. `Public/DragonFlightModel.h` + `Private/DragonFlightModel.cpp`** (after the golden is written, §8.2)
- `.h`: `#include "DragonRestraintInput.h"` after `CoreMinimal.h`; in `FDragonFlightInput`, last member:
```cpp
	/** M2: what holds him (DragonRestraintInput.h). Default = nothing: Update runs exactly its pre-M2 instructions. */
	FDragonRestraintInput Restraint;
```
- `.cpp`, `Update`, after `if (In.bAlignRequest) AlignTarget = In.CamYaw + PI;`:
```cpp
	// M2: what holds him. Every restraint term below sits behind bR, so free flight executes the same
	// instructions as before (the parity golden, Saved/FlightGolden.txt).
	const FDragonRestraintInput& R = In.Restraint;
	const bool bR = R.IsActive();
	const float Lift = bR ? R.Lift() : 1.f;
	const float Asym = bR ? R.Asym() : 0.f;
```
- `bBursting = In.bBurst;` → `bBursting = In.bBurst && !(bR && R.bNoBurst);`
- `if (RollGate.bFired) StartRoll(RollGate.Dir);` → `if (RollGate.bFired && !(bR && R.bNoRoll)) StartRoll(RollGate.Dir);`
- after `if (RollDir != 0) KnifeWant = 0;` add `if (bR && R.bNoKnife) KnifeWant = 0;`
- after the closing brace of `if (Snared > 0.f) { … TurnInput *= SNARE_STEER; AlignTarget.Reset(); }` add `if (bR) TurnInput *= 0.35f + 0.65f * Lift;   // a bound wing steers badly`
- after `Heading += YawRate * Dt;` add `if (bR) Heading += Asym * 0.45f * Dt;   // he spirals toward the bound wing (+ = left)`
- `const bool bCommitted = Snared <= 0.f && VertGate.bArmed && VertGate.Held >= MANOEUVRE_HOLD;` → append `&& !(bR && R.bNoManoeuvre)`
- after the step-8 block `if (Snared > 0.f) { ClimbVel += …; Airspeed += …; }` add:
```cpp
	if (bR)
	{
		// Per-wing lift (SYS_Hunters §6.2): no climb past what the wings hold; under half lift a forced
		// glide, never faster than 24 m/s (under SAFE_CLOSING 26: the ground he is dragged to never
		// hurts him); and no more speed than the bound wings carry.
		ClimbVel = FMath::Min(ClimbVel, CLIMB_RATE_CAP * FMath::Max(0.f, (Lift - 0.5f) * 2.f));
		if (Lift < 0.5f) ClimbVel += (-24.f * (0.5f - Lift) / 0.5f - ClimbVel) * Damp(6.f, Dt);
		const float SpeedCap = 32.f + 90.f * Lift;
		if (Airspeed > SpeedCap) Airspeed += (SpeedCap - Airspeed) * Damp(SNARE_DRAG, Dt);
	}
```
- in step 11, `if (RollDir == 0) CurrentRoll += (TargetRoll - CurrentRoll) * Damp(BANK_LAMBDA, Dt);` → `if (RollDir == 0) CurrentRoll += ((bR ? TargetRoll + Asym * 0.5f : TargetRoll) - CurrentRoll) * Damp(BANK_LAMBDA, Dt);`

**B. `Config/DefaultGame.ini`**: nothing (Hunt.json rides in `Content/WorldData`, already staged NonUFS; the meshes are under `/Game/World`, already cooked).

**C. `Source/DragonFlightEditor/`** (builder)
- `DragonArchipelagoBuilder.cpp` `CopyRuntimeData`: after the `for (const FString& F : { … })` loop add
```cpp
	// The hunt's camps and roads (M2): Data/World/Hunt.json is hand-tuned, not baked: copy it beside World.json.
	{
		const FString HuntSrc = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT("Data/World/Hunt.json"));
		if (FM.FileExists(*HuntSrc)) FM.Copy(*(Dst / TEXT("Hunt.json")), *HuntSrc);
	}
```
- `ImportHuntKit()` beside `ImportVillage()` (declare in `DragonArchipelagoBuilder.h`: `/** The hunt kit: Data/Hunt/<name>.glb -> /Game/World/Hunt/<name>/ (structures Nanite + collision; person parts and props neither). */ static int32 ImportHuntKit();`): a copy of `ImportVillage` with `Src = Data/Hunt`, `Dest = /Game/World/Hunt/<Base>`, and per mesh: if `Base` starts with `p_`, `prop_`, or is `iron_cap`, `sealskin_hood`, `smoke_mask`, `drogue_float`, `dragon_hood`: Nanite **off** and `BS->CollisionTraceFlag = CTF_UseSimpleAsComplex` with no simple shapes (`BS->RemoveSimpleCollision()`), else exactly the village settings. Log `hunt kit %s: %d mesh(es)`.
- `Build`: `if (Options.bHuntOnly) { const int32 N = ImportHuntKit(); Log(…"hunt-only: %d models"…); return N > 0; }` before `bVillageOnly`; and `ImportHuntKit();` after `ImportVillage();` in the full build line.
- `FDragonBuildOptions`: `/** Only (re)import the hunt kit (Data/Hunt). */ bool bHuntOnly = false;` — `BuildArchipelagoCommandlet.cpp`: `O.bHuntOnly = FParse::Param(*Params, TEXT("HuntOnly"));`
- Run: `Tools/mini.sh builder huntkit -HuntOnly`.

**D. `Install.ps1`** rebuild hash list (≈129-138): add `Data/Hunt` and `Data/World/Hunt.json`.

**E. `Private/DragonGameMode.cpp` + `Public/DragonGameMode.h`**
- E1 `.h`: `class UDragonHuntVerify;` and on `ADragonGameMode`: `/** M2: -HuntSelfTest / -HuntAutoplay driver. */ UPROPERTY(Transient) TObjectPtr<UDragonHuntVerify> HuntVerify;`
- E2 `.cpp` includes `DragonHuntSubsystem.h`, `DragonHuntVerify.h`; in `StartPlay`, after the villages block and **before** the `AutoShot` photo-director block:
```cpp
	// The hunt (M2): the Lundr camp's structures and people from Data/World/Hunt.json (-NoHunt: none).
	if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this)) Hunt->SpawnStaticSites();
	if (UDragonHuntVerify::IsRequested())
	{
		HuntVerify = NewObject<UDragonHuntVerify>(this);
		HuntVerify->Start(GetWorld());
	}
```
- E3 `PlayerTick` F8 block, after the story line added in M1A:
```cpp
		if (const UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this))
			Where += FString::Printf(TEXT(", hunt stage=%s bind=%.0f wear=%.0f strain=%.0f captivity=%s"),
				ANSI_TO_TCHAR(DragonCore::Hunt::StageName(Hunt->GetStage())), Hunt->GetTelemetry().Bind, Hunt->GetTelemetry().Weariness,
				Hunt->GetTelemetry().Strain, Hunt->GetCaptivity() ? UDragonCaptivity::PhaseName(Hunt->GetCaptivity()->GetPhase()) : TEXT("none"));
```
(include `DragonCaptivity.h`.)

**F. `Public/DragonPawn.h` + `Private/DragonPawn.cpp`** (C5, the hooks)
- `.h` includes `DragonRestraintComponent.h` (it brings `DragonHuntTypes.h`); forward `class ADragonCageCart;`.
- Components (after `WebRig`):
```cpp
	/** M2: what holds him (nets, captivity straps), Weariness and Strain (C5: Health is gone). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Dragon") TObjectPtr<UDragonRestraintComponent> Restraint;
	/** M2: the captivity hood, shown while hooded, set on his head each frame. */
	UPROPERTY(VisibleAnywhere, Category = "Dragon") TObjectPtr<UStaticMeshComponent> HoodMesh;
```
- Public API (replace `GetHealth`'s body with an out-of-line declaration):
```cpp
	/** C5 shim for M1C callers: 100 - Weariness. There is no Health any more. */
	UFUNCTION(BlueprintPure, Category = "Dragon") float GetHealth() const;
	UDragonRestraintComponent* GetRestraint() const { return Restraint; }
	/** The restraint component took a net: the established first moment (Flight.Snare) and the snare ring. */
	void ApplyHuntHit(const FHuntHit& Hit, float SnareSeconds);
	/** C5: lies down where he is (3 s, then 2 game-hours); at sea or in the air, set down on the nearest dry ground. */
	void Collapse();
	bool IsCollapsed() const { return CollapseLeft > 0.f; }
	void SetCaptive(ADragonCageCart* Cart);
	void ReleaseCaptive(const FVector& NewPosM, float YawDeg, bool bInWater);
	bool IsCaptive() const { return Captive.IsValid(); }
	bool IsCrouching() const { return bCrouching; }
	float GetWet01() const { return Wet01; }
	/** Downwash under him this frame (0 = none); OutCentreM on the ground or water under him. */
	float GetDownwash(FVector& OutCentreM) const { OutCentreM = WashCentreM; return Wash01; }
	/** Side 0 left, 1 right: wing root, tip and the wing's up (m), from his attitude and fold (C25 hit volume, draped nets). */
	bool GetWingFrameM(int32 Side, FVector& OutRootM, FVector& OutTipM, FVector& OutUpM) const;
	FVector GetVelocityM() const { return bGrounded ? GroundVel : Flight.GetVelocity(); }
	/** Camera pitch relative to level (rad): the grounded burn wants it below -0.35. */
	float GetAimPitch() const { return -CamPitch; }
	bool ConsumeShots(int32 N);
	float GetSinceSparkShot() const { return SinceShot; }
	bool IsShotPending() const { return bShotPending; }
```
- `FDragonScript`: add `bool bInteract = false;`. `FFrameInput`: add `bool bInteract = false, bCrouch = false, bHuff = false, bTail = false;`.
- Private: delete `float Health = 100.f;`, `void TickHealth(float Dt);`, `void Respawn();`; add
```cpp
	void TickCondition(float Dt);
	void TickVerbs(float Dt, const FFrameInput& In);
	void TickCaptive(float Dt, const FFrameInput& In);
	void TickCollapse(float Dt);
	void UpdateDownwash(float Dt);
	FRestraintFrame MakeRestraintFrame(const FFrameInput& In) const;
	TWeakObjectPtr<ADragonCageCart> Captive;
	bool bCrouching = false;
	float Wet01 = 0.f;
	FVector WashCentreM = FVector::ZeroVector;
	float Wash01 = 0.f;
	float TailCooldown = 0.f, HuffCooldown = 0.f, SinceShot = 99.f, SnareStart = 0.f;
	float CollapseLeft = 0.f;
	int32 CollapseRing = -1;
	bool bCollapseFound = false;
	FVector CollapseBest = FVector::ZeroVector;
	int32 PrevRollDir = 0;
```
- `.cpp` includes: `DragonHuntSubsystem.h`, `DragonHuntStructure.h`, `DragonCaptivity.h`, `DragonHuntSfx.h`, `DragonPerson.h` (kit mesh), `Components/StaticMeshComponent.h`.
- Constructor (after `WebRig` is created): `Restraint = CreateDefaultSubobject<UDragonRestraintComponent>(TEXT("Restraint"));` and `HoodMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Hood")); HoodMesh->SetupAttachment(Feet); HoodMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision); HoodMesh->SetVisibility(false); HoodMesh->SetCastShadow(true);` In `BeginPlay`: `if (UStaticMesh* H = FDragonPersonKits::LoadKitMesh(TEXT("dragon_hood"))) HoodMesh->SetStaticMesh(H); else HoodMesh->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Sphere.Sphere")));`
- `GatherInput`, after `In.bRecenter = …`:
```cpp
	// M2 verbs (ROADMAP C32/C33). Reading them changes nothing in flight.
	In.bInteract = Act.Down(PC, EA::Interact);
	In.bCrouch = Act.Down(PC, EA::Crouch);
	In.bHuff = Act.Pressed(PC, EA::Huff);
	In.bTail = Act.Pressed(PC, EA::TailSweep);
```
and in the `Script.bOn` block: `In.bInteract = Script.bInteract; In.bCrouch = false; In.bHuff = false; In.bTail = false;`
- `Tick`: replace `if (bGrounded) TickGround(Dt, In); else TickFlight(Dt, In); TickHealth(Dt); TickFire(Dt, In);` with
```cpp
	SinceShot += Dt;
	// M2: what holds him decides what the wings and legs may do this frame. With nothing on him the
	// flight input stays default and flight is bit-identical (DragonRestraintInput.h).
	if (Restraint) Restraint->TickRestraint(Dt, MakeRestraintFrame(In));
	PrevRollDir = Flight.RollDir;
	if (CollapseLeft > 0.f) TickCollapse(Dt);
	else if (Captive.IsValid()) TickCaptive(Dt, In);
	else if (bGrounded) TickGround(Dt, In);
	else TickFlight(Dt, In);

	TickCondition(Dt);
	UpdateDownwash(Dt);
	TickVerbs(Dt, In);
	TickFire(Dt, In);
```
- Rig input, after `WI.bFlaring = bFlaring;`: `WI.WingBindL = Restraint ? Restraint->GetWingBind(0) : 0.f; WI.WingBindR = Restraint ? Restraint->GetWingBind(1) : 0.f; WI.bHooded = Restraint && Restraint->IsHooded();` After `Heave = WebRig->Animate(Dt, WI);`:
```cpp
		// The captivity hood sits over his eyes (the rig's mouth socket, pushed back along the head).
		const bool bHood = Restraint && Restraint->IsHooded();
		HoodMesh->SetVisibility(bHood);
		FVector MouthCm;
		if (bHood && WebRig->GetMouthWorld(MouthCm))
		{
			const float Hd = bGrounded ? WalkYaw : Flight.Heading;
			HoodMesh->SetWorldLocationAndRotation(MouthCm - F::Forward(Hd) * (60.f * DragonScale), FRotator(0.f, F::HeadingToYaw(Hd), 0.f));
			HoodMesh->SetWorldScale3D(FVector(DragonScale));
		}
```
- `TickFlight`, before `Flight.Update(Dt, FI, PosM);`: `FI.Restraint = Restraint ? Restraint->GetFlightInput() : FDragonRestraintInput();` After it: `if (Restraint) Restraint->SetSnareState(Flight.Snared, SnareStart);`
- `FlightFloor` scrape: `Health -= (Sp - 45.f) * 0.02f;` → `if (Restraint) Restraint->AddScrapeDamage((Sp - 45.f) * 0.02f);`
- `Impact`: `Health -= Dmg;` → `if (Restraint) Restraint->AddImpactDamage(Dmg);`
- Replace `TickHealth` and `Respawn` with:
```cpp
float ADragonPawn::GetHealth() const { return Restraint ? 100.f - Restraint->GetWeariness() : 100.f; }

void ADragonPawn::TickCondition(float Dt)
{
	HitGrace = FMath::Max(0.f, HitGrace - Dt);
	SinceHit += Dt;
	// C5: nothing wounds him. Strain and Weariness live in the restraint component; spent past bearing
	// (and nobody near to take him) he lies down where he is. No teleport, no traces.
	if (CollapseLeft <= 0.f && !Captive.IsValid() && Restraint && Restraint->WantsCollapse()) Collapse();
}

void ADragonPawn::Collapse()
{
	CollapseLeft = 3.f;
	CollapseRing = (bGrounded && !bSwimming) ? -1 : 0;   // on land he lies where he is; else find the shore
	bCollapseFound = false;
	CollapseBest = PosM;
	Flight.BleedSpeed(1.f);
	if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this)) Hunt->NotifyDragonEvent(EHuntDragonEvent::Collapsed, PosM);
}

void ADragonPawn::TickCollapse(float Dt)
{
	Prompt = TEXT("He lies down, spent.");
	// The old Respawn spiral, six rings a frame on the CPU heightfield (never SolidAtM's multi-trace,
	// never GroundAttitude, which uses it): dry, above the sea, not in a lake, gentle.
	if (CollapseRing >= 0 && CollapseRing < 24 && !bCollapseFound)
	{
		const UDragonWorldSubsystem* WS = GetGameInstance() ? GetGameInstance()->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
		auto H = [WS](float X, float Y) { return (float)(WS->HeightAt(X * M, Y * M) / M); };
		for (int32 Ring = CollapseRing; WS && Ring < FMath::Min(CollapseRing + 6, 24) && !bCollapseFound; ++Ring)
			for (int32 k = 0; k < 12 && !bCollapseFound; ++k)
			{
				const float A = k * PI / 6.f, R = Ring * 40.f;
				const float X = PosM.X + FMath::Cos(A) * R, Y = PosM.Y + FMath::Sin(A) * R;
				const float G = H(X, Y);
				const float Steep = FMath::Sqrt(FMath::Square(H(X + FOOT_R, Y) - H(X - FOOT_R, Y)) + FMath::Square(H(X, Y + FOOT_R) - H(X, Y - FOOT_R))) / (2.f * FOOT_R);
				if (G > SEA_LEVEL + 1.f && Steep < 0.5f && !WS->IsInLake(X * M, Y * M, G * M)) { CollapseBest = FVector(X, Y, G); bCollapseFound = true; }
			}
		CollapseRing += 6;
	}
	CollapseLeft -= Dt;
	if (CollapseLeft > 0.f) return;
	CollapseLeft = 0.f;
	if (CollapseRing >= 0) PhotoGround(bCollapseFound ? CollapseBest : PosM, F::HeadingToYaw(bGrounded ? WalkYaw : Flight.Heading));
	CollapseRing = -1;
	UDragonHuntSubsystem::AdvanceClock(this, 2.f);
	if (Restraint) Restraint->AfterCollapse();
}
```
- `TickGround`: at its top replace the take-off block with
```cpp
	if (In.bUpPressed || In.bPadUpTakeoff)
	{
		UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this);
		if (Hunt && In.bUpPressed && !bApproach) Hunt->NotifyDragonEvent(EHuntDragonEvent::TakeOffAttempt, PosM);
		FText Why;
		if (bApproach || !Restraint || Restraint->CanTakeOff(&Why))
		{
			// Mid-approach: go round. On the ground or in the water: leap (or haul) into the air.
			TakeOff(!bApproach);
			if (Hunt) Hunt->NotifyDragonEvent(EHuntDragonEvent::TookOff, PosM);
			return;
		}
		Restraint->NoteTakeOffRefused();   // netted or strapped: the blocked prompt says what fixes it
	}
```
then, after `const bool bInWater = …;`: `bCrouching = In.bCrouch && !bApproach && !bInWater;` and after `const float Gear = …;`:
```cpp
	// M2: the crouch (2 m/s, quiet, SYS_Hunters §8.5) and bound legs (x0.4, body net x0.25).
	const float GearM = (bCrouching ? FMath::Min(Gear, 2.f) : Gear) * (Restraint ? Restraint->GetWalkScale() : 1.f);
```
and use `GearM` instead of `Gear` in `WantV`.
- `TouchDown`, at the end: `if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this)) Hunt->NotifyDragonEvent(EHuntDragonEvent::Landed, PosM);`
- `FlightFloor`, where a plunge starts (`PlungeT = 1e-3f;`): `if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this)) Hunt->NotifyDragonEvent(EHuntDragonEvent::Splash, PosM);`
- `TickWaterFlight`: at its very top `Wet01 = FMath::Max(0.f, Wet01 - Dt / 120.f);` and wherever a wingtip or the feet are in the water (`Depth >= -0.25f` / `FeetDepth > -0.3f` branches) `Wet01 = 1.f;` (swimming sets it in `TickGround` too: `if (bSwimming) Wet01 = 1.f;`).
- `TickFire`: first line `if ((Restraint && Restraint->IsHooded()) || Captive.IsValid() || CollapseLeft > 0.f) return;`; when a shot is queued (`--Shots;`) add `SinceShot = 0.f; if (Restraint) Restraint->OnSparkShot(); if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this)) Hunt->NotifyDragonEvent(EHuntDragonEvent::SparkFired, PosM);`
- New functions (code given in full where the behaviour is the integrator's; the rest is short):
```cpp
FRestraintFrame ADragonPawn::MakeRestraintFrame(const FFrameInput& In) const
{
	FRestraintFrame R;
	R.bGrounded = bGrounded && !bSwimming; R.bSwimming = bSwimming; R.bCaptive = Captive.IsValid();
	R.Turn = In.Turn; R.bRollStarted = Flight.RollDir != 0 && PrevRollDir == 0;
	R.bBurst = !bGrounded && Flight.bBursting; R.bInteractHeld = In.bInteract; R.bFireHeld = In.bFire;
	R.bAimingDown = bGrounded && In.bFire && GetAimPitch() < -0.35f;
	R.bStillOnGround = bGrounded && FMath::Abs(WalkSpeed) < 0.3f;
	R.PosM = PosM; R.SpeedMS = GetSpeedMS(); R.Shots = Shots;
	return R;
}

bool ADragonPawn::ConsumeShots(int32 N)
{
	if (Shots < N) return false;
	Shots -= N;
	return true;
}

void ADragonPawn::ApplyHuntHit(const FHuntHit& Hit, float SnareSeconds)
{
	if (!bGrounded && SnareSeconds > 0.f) { Flight.Snare(SnareSeconds); SnareStart = SnareSeconds; }
	Shake = FMath::Max(Shake, 0.35f);
	DragonHuntSfx::NetThump(this, Hit.AtM * M);
}

void ADragonPawn::UpdateDownwash(float Dt)
{
	// The same wash TickWaterFlight blows on the sea, over any ground: hovering or slow and low.
	Wash01 = 0.f;
	if (bGrounded && !bApproach) return;
	const float S = DragonScale;
	const float Speed = (float)Flight.GetVelocity().Size();
	const float Under = (float)PosM.Z - Agl;   // TickFlight's ground-or-water this frame (no new trace)
	const float Alt = (float)(PosM.Z + BODY_CENTRE * S - Under);
	Wash01 = FMath::Square(FMath::Clamp(1.f - Alt / (18.f * S), 0.f, 1.f)) * (1.f - Smooth(Speed, 8.f, 30.f));
	WashCentreM = FVector(PosM.X, PosM.Y, Under);
	if (Wash01 > 0.02f)
		if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this)) Hunt->Downwash(WashCentreM, Wash01, Dt, Wet01 > 0.5f);
}
```
```cpp
void ADragonPawn::TickVerbs(float Dt, const FFrameInput& In)
{
	TailCooldown = FMath::Max(0.f, TailCooldown - Dt);
	HuffCooldown = FMath::Max(0.f, HuffCooldown - Dt);
	if (Captive.IsValid() || CollapseLeft > 0.f) return;
	UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this);
	if (In.bTail && bGrounded && TailCooldown <= 0.f)
	{
		TailCooldown = 1.4f;
		DragonHuntSfx::TailSweep(this, PosM * M);
		if (Hunt) Hunt->DragonVerb(EHuntVerb::TailSweep, PosM, F::HeadingToYaw(WalkYaw) * PI / 180.f);
	}
	if (In.bHuff && HuffCooldown <= 0.f)
	{
		HuffCooldown = 20.f;
		DragonHuntSfx::Huff(this, (PosM + FVector(0, 0, 1.6f * DragonScale)) * M);
		if (Hunt) Hunt->DragonVerb(EHuntVerb::Huff, PosM, F::HeadingToYaw(bGrounded ? WalkYaw : Flight.Heading) * PI / 180.f);
	}
}

void ADragonPawn::SetCaptive(ADragonCageCart* Cart)
{
	Captive = Cart;
	bGrounded = true; bApproach = false; bFlaring = false; bSwimming = false;
	WalkSpeed = 0.f; GroundVel = FVector::ZeroVector;
	Flight.ClearRoll(); Flight.Snared = 0.f;
	if (WebRig && WebRig->IsBound()) WebRig->SnapFold(1.f);
}

void ADragonPawn::ReleaseCaptive(const FVector& NewPosM, float YawDeg, bool bInWater)
{
	Captive = nullptr;
	PhotoGround(NewPosM, YawDeg);
	bSwimming = bInWater;
}

void ADragonPawn::TickCaptive(float Dt, const FFrameInput& In)
{
	ADragonCageCart* Cart = Captive.Get();
	if (!Cart) { Captive = nullptr; return; }
	// He rides in the cage: his feet on its floor, facing along it; the cart sways him.
	const FTransform T = Cart->GetCaptiveTransformM();
	PosM = T.GetLocation();
	WalkYaw = F::YawToHeading(T.Rotator().Yaw);
	GroundPitch = FMath::DegreesToRadians(T.Rotator().Pitch);
	GroundRoll = FMath::DegreesToRadians(T.Rotator().Roll);
	WalkSpeed = 0.f; GroundVel = FVector::ZeroVector; Agl = 0.f;
	if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this))
		if (UDragonCaptivity* C = Hunt->GetCaptivity())
		{
			FCaptiveInput CI; CI.Turn = In.Turn; CI.bInteractHeld = In.bInteract; CI.bClimbPressed = In.bUpPressed; CI.Dt = Dt;
			C->CaptiveInput(CI);
		}
}

bool ADragonPawn::GetWingFrameM(int32 Side, FVector& OutRootM, FVector& OutTipM, FVector& OutUpM) const
{
	// From the body's roll and the fold (as TickWaterFlight finds the tips): root 1 m off the spine,
	// tip at HALF_SPAN, both a little behind the shoulders; folded, the tip comes back along the flank.
	const float S = DragonScale;
	const float Hd = bGrounded ? WalkYaw : Flight.Heading;
	const FVector Fw = F::Forward(Hd), Ri = -F::Left(Hd);
	const float Rl = bGrounded ? GroundRoll : -Flight.CurrentRoll;
	const float Fold = (WebRig && WebRig->IsBound()) ? WebRig->GetFold() : (bGrounded ? 1.f : 0.f);
	const float Sg = Side == 0 ? -1.f : 1.f;
	const FVector Centre = PosM + FVector(0, 0, BODY_CENTRE * S) - Fw * (1.2f * S);
	const FVector Out = Ri * (Sg * FMath::Cos(Rl)) + FVector(0, 0, -Sg * FMath::Sin(Rl));
	OutRootM = Centre + Out * (1.0f * S);
	const FVector Open = Centre + Out * (HALF_SPAN * S);
	const FVector Folded = Centre + Out * (1.6f * S) - Fw * (3.0f * S) + FVector(0, 0, 0.4f * S);
	OutTipM = FMath::Lerp(Open, Folded, FMath::Clamp(Fold, 0.f, 1.f));
	OutUpM = FVector::CrossProduct(Fw, Out).GetSafeNormal() * -Sg;
	return true;
}
```

**G. `Public/DragonWebRigComponent.h` + `.cpp`**
- `FDragonWebRigInput`: `/** M2: bind on each wing 0..1 (beats shrink, SYS_Hunters §6.2.7) and the captivity hood. */ float WingBindL = 0.f; float WingBindR = 0.f; bool bHooded = false;`
- `UpdateWings`, after `TargetAmp = FMath::Min(A_MAX, TargetAmp);`: `if (In.WingBindL > 0.f || In.WingBindR > 0.f) TargetAmp *= 1.f - 0.55f * FMath::Max(In.WingBindL, In.WingBindR);   // a netted wing can't beat`
(The bound wing's own droop is carried by the flight model's roll toward it; per-wing fold poses are M3 polish.)

**H. `Private/DragonPlasma.cpp` + `Public/DragonPlasma.h`**
- `.h` private: `bool bMercy = false;   // M2: burst short of a person (ROADMAP C9)`
- `.cpp` include `DragonHuntSubsystem.h`. In `Tick`, before the sub-step loop: `UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this);` and as the first statement inside the loop, after `const FVector Next = At + Step / N;`:
```cpp
		// The mercy fuse (ROADMAP C9; IMPL_M2 S1): a bolt that would pass within 3.5 m of a person
		// bursts in the air short of him, at least 3 m clear of everyone. It also splits nets in flight.
		FVector BurstCm;
		if (Hunt && Hunt->SparkStep(At, Next, BurstCm))
		{
			if (ADragonFX* FX = ADragonFX::Get(this)) FX->PlasmaTrail(Start, BurstCm, Velocity);
			bMercy = true;
			Explode(BurstCm, FVector::UpVector, false);
			return;
		}
```
- `Explode`: `const bool bAir = Travelled > RangeM * M;` → `const bool bAir = bMercy || Travelled > RangeM * M;`; at the end of the function:
```cpp
	// The hunt: noise 2,500 m, knock-downs and staggers by the safety rules, structures, lights (M2).
	if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this))
	{
		const float Near = Hunt->NearestPersonM(AtCm / M);
		if (Near < 3.f) Hunt->SafetyFailed(TEXT("S1 spark burst"), FString::Printf(TEXT("%.2f m from a person at %s"), Near, *(AtCm / M).ToString()));
		Hunt->Blast(AtCm, BlastRadiusM, bAir, bWater);
	}
```
- The class comment's "with a shriek as it leaves" stays a code comment; no UI string changes.

**I. `Public/DragonFX.h` + `Private/DragonFX.cpp`** (pool channels, SYS_Hunters §9.4)
- `FDragonPuff`: `/** 0 = the dragon's (plasma, spray, dust), 1 = the hunt's (fires, braziers): separate budgets. */ uint8 Channel = 0;`
- `ADragonFX`: `/** The hunt channel's own budget (fires, braziers, burning nets), so plasma and spray stay crisp. */ UPROPERTY(EditAnywhere, Category = "FX") int32 MaxHuntPuffs = 300;` and private `int32 HuntLive = 0;`
- `Spawn`: replace the eviction block with
```cpp
	const bool bHunt = P.Channel == 1;
	const int32 Cap = bHunt ? MaxHuntPuffs : MaxPuffs;
	if ((bHunt ? HuntLive : Live.Num() - HuntLive) >= Cap)
	{
		// Make room in this channel only: its oldest (by share of life) goes.
		int32 Oldest = INDEX_NONE; float Most = -1.f;
		for (int32 i = 0; i < Live.Num(); ++i)
		{
			if ((Live[i].P.Channel == 1) != bHunt) continue;
			const float A = Live[i].P.Age / Live[i].P.Life;
			if (A > Most) { Most = A; Oldest = i; }
		}
		if (Oldest == INDEX_NONE) return;
		if (Live[Oldest].P.Channel == 1) --HuntLive;
		Release(Live[Oldest].Slot);
		Live.RemoveAtSwap(Oldest);
	}
```
and after `Live.Add(L);`: `if (bHunt) ++HuntLive;`. In `Tick` where a puff dies (`if (P.Age >= P.Life) { Release(…); Live.RemoveAtSwap(i); continue; }`) decrement first: `if (Live[i].P.Channel == 1) --HuntLive;`. With no hunt puffs this is today's behaviour exactly (channel 0 compares `Live.Num()` with `MaxPuffs`).

**J. `Private/DragonBench.cpp`** (include `DragonHuntVerify.h`)
- After `Legs.Add({ TEXT("home_rain"), … });`:
```cpp
		// M2: hover over the hunt camp with the lag and a bench crowd all roused (hunt GT <= 1.8 ms).
		{ FVector HP; float HY = 0.f, HA = 0.f, HH = 13.f; if (DragonHuntBench::GetLeg(GetWorld(), HP, HY, HA, HH)) Legs.Add({ TEXT("hunt_camp"), HP, HY, HA, HH, 1, false, 0.f }); }
```
- In the leg-start block, after `P->SetScript(Sc);`: `if (L.Name == TEXT("hunt_camp")) { Sc.Move = 0.f; Sc.Turn = 0.f; P->SetScript(Sc); DragonHuntBench::BeginLeg(GetWorld()); }`
- After `++Samples;`: `if (L.Name == TEXT("hunt_camp")) DragonHuntBench::SampleFrame(GetWorld());`
- Before `++LegIdx; LegT = -1.0;`: `if (L.Name == TEXT("hunt_camp")) Out += DragonHuntBench::EndLeg(GetWorld());`

**K. `Private/DragonPhotoDirector.cpp` + `Public/DragonPhotoDirector.h`** (include `DragonHuntVerify.h`)
- `FShot`: `int32 HuntShot = -1;   // M2: index into HuntShots (a hunt_ gallery shot)`; private `TArray<FDragonHuntShotSpec> HuntShots;`
- `PlanShots`, at the end: when `-AutoShotOnly=` contains a prefix starting `hunt_` (or `-HuntShots`): `DragonHuntShots::Plan(GetWorld(), HuntShots);` and for each spec `i` add an `FShot` with `Name`, `Hours`, `Weather`, `bPanel`, `HuntShot = i`, `SettleS`, and either `bChase = true; bPose = true; PoseM; PoseYaw = PoseYawDeg; bPoseGround; PoseSpeed` (spec.bChase) or `Location = CamM * 100; Rotation = CamRot` (fixed); `Script.bOn = true` (held still).
- `Frame(S)`: at the end, `if (S.HuntShot >= 0 && HuntShots.IsValidIndex(S.HuntShot)) DragonHuntShots::Stage(GetWorld(), HuntShots[S.HuntShot]);` For a fixed hunt shot, set the camera component's FOV to `CamFov`.
- `Tick`, while a shot settles: `if (Shots[Index].HuntShot >= 0) DragonHuntShots::Hold(GetWorld(), HuntShots[Shots[Index].HuntShot], Timer);`; after the shot's screenshot is written (where `Index` advances): `if (Shots[Index].HuntShot >= 0) DragonHuntShots::Finish(GetWorld());`

**L. `Public/DragonSfx.h` + `Private/DragonSfx.cpp`** (the public PCM entry the hunt's synth uses)
- `.h` in `namespace DragonSfx`: `/** Plays 48 kHz mono PCM at a place (bFar: the 6 km attenuation, else the 1.5 km one). The hunt's synth (DragonHuntSfx) uses it. */ void PlayPcm(const UObject* WorldContext, const TArray<int16>& Pcm, const FVector& At, float Volume, float Pitch, bool bFar);` and `/** The same, unspatialised (the captivity chant). */ void PlayPcm2D(const UObject* WorldContext, const TArray<int16>& Pcm, float Volume, float Pitch);`
- `.cpp`: `void DragonSfx::PlayPcm(…) { FBank& B = Bank(); PlayPCM(WorldContext, Pcm, At, Volume, Pitch, bFar ? B.Far : B.Near); }` and `PlayPcm2D` as `Thunder`'s 2D body with the given PCM.

**M. `Private/DragonSaveGame.cpp`** (include `DragonHuntSubsystem.h`)
- `BuildSave`, where Hunt is filled from `CarriedBlobs` or `{}`: `if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World)) Save->SetBlob(FName(DragonCore::Save::KeyHunt), Hunt->CaptureData());` (else the carried/empty blob as today).
- `ApplySave`, after the Story step: `if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World)) { DragonCore::Json J; if (Save->GetBlob(FName(DragonCore::Save::KeyHunt), J)) { Hunt->RestoreData(J); CarriedBlobs.Remove(FName(DragonCore::Save::KeyHunt)); } }`
- `IsSaveBlocked`, before the final `return false;`: `if (UWorld* W = GetGameWorld()) if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(W)) { FString HuntWhy; if (Hunt->IsSaveBlocked(&HuntWhy)) { if (OutWhy) *OutWhy = HuntWhy; return true; } }` (whys: "roused", "bound", "struggling", "taken").

**N. `Private/UI/Screens/SDragonTakenCard.cpp`** (include `DragonHuntSubsystem.h`, `DragonCaptivity.h`)
- Break Free's handler, before it pops: `if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(<world context>)) if (UDragonCaptivity* C = Hunt->GetCaptivity()) C->ChooseBreakFree();`
- Return to last rest's handler, before `LoadSlot`: `… C->Cancel();`
- `OnActivated`: `TimesTaken = Captivity ? Captivity->GetTimesTaken() : TimesTaken;`
- The captivity opens the card itself: `UDragonUISubsystem::Get(this)->Push(EDragonScreen::Taken)` at the end of Taking (P7).

**P. `Private/DragonHUD.cpp` + `Public/DragonHUD.h`**: delete `DrawFlight` and its call (≈275-407) and the health line, as ROADMAP M2 says, **after** §0's HUD acceptance has passed once (the canvas flight overlay is the A/B reference until then). `-LegacyHud` keeps its menus and chart.

**Q. `.gitignore`**: `Data/Hunt/*.glb`, `Data/Hunt/Previews/` (kit_stats.json and the perception JSONs stay tracked).

**S. `Public/DragonScatter.h` + `Private/DragonScatter.cpp`** (the camp clearing)
- `.h` public: `/** A clearing (m): no trees inside InnerM, the mask's own cover back by OuterM (M2 hunt camps). Call before tiles build; cleared with ClearClearings. */ static void AddClearing(const FVector2D& CentreM, float InnerM, float OuterM); static void ClearClearings(); static float ClearingFactor(double XM, double YM);   // 0 inside .. 1 outside`
- `.cpp`: a file-static `TArray<FVector4f> GClearings` (x, y, inner, outer); `ClearingFactor` = min over clearings of `smoothstep((d - In) / (Out - In))` (1 when none). In `Accept`, after `const float Forest = …;` → multiply: `const float Clear = ClearingFactor(XM, YM);` and for tree/shrub layers (`L.Kind` not Rock/Iceberg) `if (Rand > Clear) return false;` and in `ForestAt` return `SampleMask(…).X * ClearingFactor(X / 100.0, Y / 100.0)`. With no clearings `ClearingFactor` is 1 and `Rand > 1` never happens: unchanged. `UDragonHuntSubsystem::OnWorldBeginPlay` registers the camp's clearing (not under `-NoHunt`), before the first scatter tile builds.

**U. The HUD** (M1C files)
- U1 `Public/UI/DragonUITypes.h`: delete the M1C `struct DRAGONFLIGHT_API FUiHuntView { … };` and put `#include "UI/DragonUIHuntTypes.h"` in its place (FUiHudFrame::Hunt unchanged).
- U2 `Private/UI/Hud/DragonHudModel.cpp` (include `UI/Hud/DragonHudHunt.h`): in `Build`, after the condition is built: `FDragonHudHuntModel::Build(World, PC, ViewSize, RealTime, RealDt, Out.Hunt, Out.Condition);`
- U3 `Private/UI/Hud/SDragonHudLayer.cpp` (include `UI/Hud/DragonHudHunt.h`): register in this order: `Bands, HuntMarks, Markers, Reticle, ThreatRing, Stamina, Compass, Region, Clock, Objective, Instruments, Condition, BindCords, Exposure, Toasts, Banners, Struggle, Prompts, Subtitles, Letterbox, SaveKnot, Notice` (hunt modules `bCinema = false`). Add `TArray<bool> CaptiveModule` (true for HuntMarks, Exposure, Struggle, Prompts, Subtitles, Letterbox) and `TArray<bool> AlwaysModule` (ThreatRing, Struggle): in `OnPaint`, `const float A = Ctx.Frame->Hunt.bCaptive ? (CaptiveModule[i] ? 1.f : 0.f) : CinemaModule[i] ? 1.f : (AlwaysModule[i] && !Ctx.Frame->Cinema.bScene ? 1.f : GeneralShown.Value);` and multiply non-hunt general modules by 0.4 while `Frame->Hunt.Struggle.Mode == Pinned`. Update the class comment's order line.
- U4 `FeedMachine`: `In.bBound = Frame.Hunt.bBound; In.bHunted = Frame.Hunt.bHunted; In.bNearPeople = Frame.Hunt.bNearPeople;` (replacing the three `false` lines).
- U5 `Public/UI/DragonUITypes.h` `EUiFakeScene`: add `Near, Hunted, Snared, Pinned, Captive` before the end; `DragonUIFake.cpp`: names "near", "hunted", "snared", "pinned", "captive" in `ParseScene`/`SceneName`, and in `FillHud` after the scene switch: `FDragonUIFakeHunt::Fill(SceneName(GetScene()), RealTime, Frame);`; `DragonUIShot.cpp` `Plan`: bases `ui_hud_near`, `ui_hud_hunted`, `ui_hud_snared`, `ui_hud_pinned`, `ui_hud_captive` like `ui_hud_calm`.
- U6 `Content/UI/Tune.json`: append the `Hunt.*` keys with the defaults P8 lists in its report.

**V. `Private/DragonWorldStateSubsystem.cpp`**: nothing; flags `hunt_capture`, `hunt_escaped`, `hunt_taken` are plain flags (story actions set `hunt_capture` in Ch V's beat later).

**W. `Tools/check_includes.py`**: add symbols `UProceduralMeshComponent → ProceduralMeshComponent.h`, `UPointLightComponent → Components/PointLightComponent.h` if absent.

---

## 11. Work packages (new files only; no two touch the same file)

All parallel. No package edits an existing file or runs `mini.sh build|game|shot|test|builder` (the integrator does). Each runs `python3 Tools/check_includes.py <its files>`; Core packages run `make -C Tests/Core`. Reports list files, any public signature change, what was tested, what could not be.

| Pkg | Creates | Notes |
|---|---|---|
| **P1 core** | `Private/Core/DragonHuntCore.cpp`, `DragonPerception.cpp`, `DragonBindModel.cpp`, `DragonHuntDirector.cpp`, `DragonHuntSafety.cpp`, `DragonHuntState.cpp`; `Tests/Core/test_perception.cpp`, `test_bind.cpp`, `test_director_rules.cpp`, `test_hunt_safety.cpp`, `test_hunt_state.cpp` | UE-free rules (IMPL_M1AB §2). The perception port is from the header only; agreement with P2 is checked at integration. |
| **P2 kit + reference** | `Tools/HuntKit/build_kit.py` (+ `hunt_geom.py`, `hunt_parts.py`, `hunt_people.py`), `Tools/HuntKit/validate_hunt.py`, `Tools/hunt_reference.py`, `Data/Hunt/perception_cases.json`, `Data/Hunt/perception_expected.json`, `Data/Hunt/kit_stats.json` (+ the ignored glbs/previews) | Blender 4.5 here; Python 3 stdlib (+ numpy/PIL for the validator, as the WorldBake tools). The reference is an independent port of `DragonPerception.h`. |
| **P3 hunt subsystem** | `Private/DragonHuntSubsystem.cpp`, `DragonHuntData.cpp`, `DragonHuntTerrain.cpp`, `DragonHuntBrain.cpp`, `DragonHuntMove.cpp`, `DragonHuntSpoor.cpp`, `DragonHuntConsole.cpp` | the records, tiers, pool, minds, routine, movement, save blob, telemetry, cheats (`Hunt.Off`, `Hunt.Reload`, `Hunt.Alert`, `Hunt.Capture`, `Hunt.Escape`, `Hunt.Net [l\|r\|body]`, `Hunt.Reset`, `Hunt.Freeze`, `Hunt.Tune <key> <v>`). `AdvanceClock` here. |
| **P4 encounter + forces + nets** | `Private/DragonHuntEncounter.cpp`, `DragonHuntForces.cpp`, `DragonHuntProjectiles.cpp` | `DragonHuntForces.cpp` implements the subsystem's `SparkStep`, `Blast`, `NearestPersonM`, `Noise`, `SoundHorn`, `DragonVerb`, `Downwash`, `KnockDown`, `StaggerPerson`, `DispatchForce`, `OnLightChanged`, `SafetyFailed`, `RegisterReactor`/`UnregisterReactor` (member functions declared in `DragonHuntSubsystem.h`). |
| **P5 people** | `Private/DragonPerson.cpp` (+ `FDragonRigidBody`), `DragonPersonAnim.cpp`, `DragonPersonKits.cpp` | silhouette bodies, the pose table, kits by role, primitive fallbacks. |
| **P6 world objects + sound** | `Private/DragonLightSubsystem.cpp`, `DragonHuntStructure.cpp` (base, Prop, NetRack, Brazier, HornPost), `DragonCageCart.cpp`, `DragonHuntSfx.cpp` | |
| **P7 dragon side** | `Private/DragonRestraintComponent.cpp`, `DragonCaptivity.cpp` | prompts through the bus (§3.4 keys); captivity pushes the Taken card. |
| **P8 hunt HUD** | `Private/UI/Hud/HudHuntMarks.cpp`, `HudThreatRing.cpp`, `HudExposure.cpp`, `HudBindCords.cpp`, `HudStruggle.cpp`, `DragonHudHuntModel.cpp`, `DragonUIFakeHunt.cpp`, `Content/UI/Strings/UI/hunt.csv` | every `ui.hunt.*` key of §3.4; report the Tune keys. |
| **P9 verification** | `Private/DragonHuntVerify.cpp`, `DragonFlightGolden.cpp`, `DragonHuntAutopilot.cpp`, `DragonHuntShots.cpp`, `DragonHuntBench.cpp`, `Private/Tests/DragonHuntTest.cpp` | the golden must compile against the UNEDITED flight model (§8.2). |

Link-time dependencies cross packages (the subsystem calls the encounter, the HUD model reads the subsystem…); compile-time dependencies are the headers only.

## 12. Order of integration

1. P1 + P2's JSONs → `make -C Tests/Core` green (perception 40/40), `hunt_reference.py --check`, `validate_hunt.py`.
2. P9's golden files + edit E (StartPlay lines only) → build → **write the golden** (§8.2 steps 1-2).
3. All packages + edits A-W → `check_includes.py` → build → fix.
4. P2's kit: `Tools/mini.sh builder huntkit -HuntOnly`.
5. `-HuntSelfTest` (golden compare, the table) → `test DragonFlight.Hunt` → `-HuntAutoplay` (+ `=struggle`, + the 2-loop soak) → `shot hunt_` → `shot ui_hud_ -UiFake` → `-Bench -BenchOnly=hunt_camp` → `-Bench` (all legs vs the last run) → AutoShot 40-44 vs the pre-M2 frames (`imgdiff.py`) and the same with `-NoHunt` as the A/B.
6. Edit P (delete the canvas flight HUD) last, then rebuild and re-run the UI shots.

## 13. Risks and open points

| Risk | Mitigation |
|---|---|
| The flight edit breaks parity | every term behind `bR`; the golden before/after; the one changed expression (roll target) is value-identical when `!bR` |
| Compiler reorders FP across the new branches | clang does not reassociate without fast-math; FMA contraction is per expression and no existing expression changed; the golden would catch it |
| Perception C++ and Python disagree | one normative header written step by step; the table names the first differing term (`DIFF trans …`) |
| Blind compile size (~9k lines) | one concern per file, headers fixed, `check_includes.py`, engine headers read over `mini.sh cmd` |
| People look like mannequins | the kit gives silhouettes in STORY_BIBLE gear; the 200 m readability sheet; MetaHuman bodies are M7 behind `IDragonPersonBody` |
| The camp's ground is coarse (11 m heightmap) | spots validated against it; people snap to `HeightAt` each step; the clearing keeps trees out |
| Autopilot flakiness (seeded but real-time) | fixed `Rng` seeds, generous time limits per step, the variant flag, telemetry per step |
| Taken card pauses the game, autopilot must press Break Free | `UDragonHuntVerify` ticks when paused; it calls `ChooseBreakFree` and pops the card through `UDragonUISubsystem` |
| hunt GT over 1.8 ms on the bench crowd | tier rates and LOS caching per §5.1; the telemetry breakdown (`gt` per phase under `-HuntTelemetry=verbose`) |

Open (user): Q5 (mercy fuse: implemented as recommended), Q6 (Taken card: Break Free default, Return to last rest only on Gentle), the playtest verdict on fun and readability (Gentle and Watchful), the felt smoke-mask on the lag-leader in M2 (the smoke-men proper arrive with smoke in H2).

## 14. Playtest round 1 (tuning and fixes)

The proxy playtest's 15 problems, as applied (numbers in `Tuning` and Hunt.json, so the next round turns dials):

- **Cadence, not grip** (`Hunt::Tuning`): Gentle `BindMul` 1.0 (was 0.7: Bind stalled at 76), `Stagger` 1.2, `AimMul` 0.7; new fields `OwnCooldownS` (5 / 3 / 2.2), `GroundChainLockS` (4 / 2.5 / 1.5; air stays 1 s), `CastWindUpS` (1.4 / 1.0 / 1.0). `PinSettleS` 2 s.
- **Scheduler** (`ThrowScheduler::Check(…, Bind, bCaptureClock, bGrounded)`): `Refusal::Full` at Bind >= 100 or while the capture clock runs (a swing in progress is lowered); from Bind 70 one net in the air at a time. (Not "only below 85": at 96 that deadlocked.)
- **Bind-stage exit** (`Director::Evaluate`, `DragonView::SinceThrowS`/`bCaptureClock`): no throw for 15 s with every hand empty -> one man gleans a net from the rack (`ADragonNetRack::TakeScattered`); 25 s -> Fallback ("Away"), and with the lag no longer holding the ropes the nets decay.
- **Fallback**: Fled + 0.5 Down >= 60 % of the lag.
- **Relieve** rescales the nets so the raw sum is the clamped 100 before relief: a perfect struggle shows 30 on the HUD and in the model.
- **The throw-off** sprawls (`State::Sprawled`, 4.7-7.7 s incl. the get-up), not C9's 45-75 s knock-down.
- **Morale**: the brain no longer drains morale while its camp's encounter runs (it ran twice: -0.5/s); no loom at Bind >= 70; brace slots keep +-40 deg off his face; a netted dragon keeps the lag engaged (Notice) so nobody drifts back to work mid-capture.
- **Rings**: hand-netters hold 42 m (not 60) once he is down; the Bind stage holds 20 m (inside the capture's 25 m).
- **Tells**: the throw-net has a cast sound (`DragonHuntSfx::NetCast`, sinker clacks) and a grunt on release; every net's chevron shows from the start of its wind-up (hollow), nets are Ember arrowheads (eyes stay Madder) with 2 px halos; `Hunt.RingR` 0.32.
- **Perception**: wingbeat noise 90 + 160 amp (1 - glide), 300 hovering or climbing; hearing K 0.5 -> 0.8 by night (`Night01`); the watch flings a torch toward a sound in the dark. Sentries step their watch through four quarters (8-12 s) with a +-1.1 rad sweep; calm men glance round every 10-20 s; the horn post faces south.
- **People and camp**: kit colours sRGB on import (Interchange imported shared images as linear: the tan mannequins), hide/wadmal/seal darker, wider sash, finer rope-guard; camp radius 34 m (spots and structures x0.66 about the centre), a stone hearth and a smoke column (1.6 km); the day-meal 10:45-12:00; the knock sequence (sprawl, propped on an elbow with a hand to the head, sit-up attempts), breath 0.08, the cap off beside him, a calm comrade kneels by a man who is down.
- **Nets**: round (disc-mapped) with a 3x sinker rim that bells, bundled until 0.45 s from him then a 0.25 s snap, per-node drag, aft streaming and swinging sinkers on a wing, the throw-net resting on his back/wings/ground (not tented), 1.5 cm cords at albedo ~0.04, 8 x 8 nodes (the pool is on the heap).
- **Captivity**: he wakes 55 m short of the ford at dusk (21:00 when 6-14 h on), the haulers talk (`ui.hunt.banter.*`, speaker `hunt_hood`), the escorts are throw-netters with one net each, their grace 3 s from the tip.
- **Input/HUD**: pad Huff D-pad up, tail sweep D-pad down, crouch LS-click (FaceCamera keyboard-only by default, Recentre keeps RS-click); Pinned drops the prompt line under its chips; the thrash chip reads [A] < > [D]; no region/discovery banner while hunted.

## 15. Playtest round 2 (tuning and fixes)

The proxy playtest's 15 problems, as applied (numbers in `Hunt::Tuning`, Hunt.json and Tune.json):

- **Nets miss** (`Director::AimSpreadK` 0.09 -> 0.22 plus a floor `AimFloorK` 0.10 x d that no accuracy beats (accuracy saturates at 0.95 on a hovering dragon: without it the "rate" run netted a hover 8 of 8); a hand net is not thrown at a dragon it cannot reach in 3 s (a fleeing pass); `FHuntDragonGeometry`: the 3.6 m chest sphere -> a chest-to-hip capsule r 1.4 m; `CatchFrac` 0.6 -> 0.4; a net opens on its distance to the NEAREST catch volume, wings included). `[Hunt] miss <id> <gear> by=<m> (past|short|bundle) <thrower>`; the 2 Hz line ends `nets=<hits>/<thrown>`.
- **Perception telemetry**: `[Hunt] suspicious <id> d= vis= trans= fov= att= tier= act=` on crossing Notice 0.3; the 2 Hz line carries `maxAware=<a>@<id> vis= trans= d=`. The cause of the blind camp was the FOREST, not a bug: a 40/56 m clearing in 0.9-density forest puts the canopy line at ~15 deg above a man's eye, over a dragon at AGL 30-60 out to 400 m (Tools LOS probe on the 4033 heightmap + Masks_4096). The lag has felled its sightlines: `clearingInner` 60, `clearingOuter` 110 (seen at 300-420 m now). A man at the meal facing out already existed (seat_n faces south).
- **Horns** queue per caller (end + 0.4 s); the encounter's duplicate `HornT` countdown (it ran twice: every call was half length) is gone. `UDragonHuntSubsystem::GetHornBusyS()`.
- **First net** waits for the horns to end plus `Tuning::FirstNetDelayS` (Gentle 2, Watchful 1, Relentless 0). `GroundChainLockS` is documented as the code has it (Gentle 10 / Watchful 5 / Relentless 1.5); Watchful stays 5 (3.5 would make a passive capture FASTER, not the header's 30 s).
- **Downwash**: §5.5 above.
- **Captivity**: the cart wakes 175 m short of the ford (~135 s ride). On the road he rubs the hood off on the bars (Interact + alternate turns, 6 crossings) while no escort looks at the cage (each looks 3.5 s of every 13 s; their eyes on the HUD fill 1.2 s before they turn; seen: bars banged, Weariness +10, start again). Still hooded at the tip: 5 blind crossings in the water. In the water the throw-net escort wades to <= 9 m from 1 s after the tip and casts every 4 s (a 1.4 s swing: thrash in its last second to duck; else a net over him to bite off, 1.5 s, and the strap's bite starts again). The escorts are one throw-netter and one hand-net man; at Free the encounter gets a priority throw (the getaway's one long telegraphed throw). New strings `ui.hunt.cap.ride_hood/.watched/.ride_seen/.tipped_net/.tipped_jesses/.cast`.
- **Auto struggle**: `Tuning::StruggleAutoChance` Gentle 0.8 / Watchful 0.6 / Relentless 0.45 (throw-off 90 / 65 / 43 %; `Bind::Struggle::Start(..., AutoChance)`).
- **Autoplay variants** `night`, `evade`, `defend`, `rate` and the setup flags (DragonHuntVerify.h). `FDragonScript::bFireHeld` (the burn).
- **Nets drawn**: 12 x 12 nodes; a diamond mesh of cords, each knot-to-knot cord two segments with a 4 % sag; 0.8 cm near, ~1.3 px far; the sinker rim leads the bloom (a bell); the wing drape on the chord frame (leading row wrapped under the leading edge, over the top, off the trailing edge, within 0.8 m of the wing, streaming aft); the throw-net over him mapped to an ellipse 3.3 x 2.5 m and its rim pegged to the turf at 8 points.
- **HUD**: the lead line is a 1.5 px dashed Ember line at 60 % fading toward the net with an impact tick; marks 24 px at 50 m to 14 px at 200 m on a 6 px stem over the head, merged within 28 px (900 p) into one eye with a count; hunted below AGL 40 the chase camera rises 3 m and pitches 8 deg down (`ADragonPawn::HuntCamBlend`; 0 when calm: the old camera exactly); the struggle ring sits below him (StruggleY 0.80) at 60 % (PinRingPx 120, SnareRingPx 100), HEAVE in H3; compass, region and clock fade out while pinned or in the last struggle; the restraint's prompt line is dropped while the ring shows chips; the condition bar reads WEARINESS and fills as he tires; Bind is ten knots. The photo director turns the engine's on-screen messages off (the Lumen warning).
- **People**: an elbow (ElbowL/R joints, `p_arm` upper + `p_forearm` with a leather mitt; `FDragonPersonPose::ElbowBend`, `PropLean`); bracing is hands at the belt on the rope; the fleyg pole is carried slanted back over the shoulder; the hood has a pointed falcon crest; the drogue floats are pale bladders; the role dye is a hand-width band; albedos hide 0.09, seal 0.068, wadmal 0.18, breeks 0.085, iron 0.04 (metal 0.3); hair under the cap.
- **Knock-downs**: spine twist <= 25 deg, shoulder raise <= 100 deg; a beat every 4-8 s (hand to the head, knee drawn up, roll onto the elbow) with `DragonHuntSfx::Groan`; only an iron cap rolls off; the mercy air-burst flashes 0.15 s at its height (`UDragonHuntSubsystem::AirBurstFlash`).
- **Camp**: the hearth imported (the builder had not run since it was added); the lean-to's turf has a ragged edge, big tussocks and foot stones; the rack's nets are alpha-masked diamond mesh (glTF MASK); stone 0.15; braziers -40 % candelas / -25 % reach, the campfire -30 % / -20 %; the cart is dark oak with iron bands inside and out; `hunt_cart_wake` from 6 m behind and 3 m over the cage.


## 16. Review fixes (m2fix)

The code review's confirmed findings, as fixed:

- **Loads, new sagas and the title happen in place**, so the live hunt is the left game's: `UDragonHuntSubsystem::ResetLive(bCamp, bForgetSaga)` cancels the captivity (out of the cage), ends the encounter, drops nets in flight, `UDragonRestraintComponent::ResetAll` (no nets, no struggle, condition fresh), `ADragonPawn::ResetHuntState` (no cage, no collapse, no snare) and the escape's waiting autosave (`UDragonCaptivity::StopEscapeSave`; it also gives up if the active saga changed). Called by `ApplySave` step 2 (the camp follows the saved hour in 5b: `ResetCamp`, then the blob; no blob forgets the record), `UDragonGameInstance::BeginSaga(fresh)` (forgets the record: captures, escapes, scouted, stock), `StageTitleWorld` and Open Skies. `RestoreData` settles `StockDay` (the restored rack stock is no longer restocked a second after a load). Test: `DragonFlight.Hunt.LoadReset` (cage, nets far away, collapse, last struggle).
- **Free is the escape chase**, not captivity: nets land (`AddHit`, `IsCaptive`), the capture clock runs, `OnCaptureConditionsMet` can start a new struggle and `BeginCapture` a new capture (the autopilot goes round again). Taking/Card (`UDragonCaptivity::IsBeingTaken`) hold him: input masked to the camera, no take-off, no collapse.
- **Speed cap under restraint is hard**: the speed ladder aims at `min(target, 32 + 90 Lift)` under `bR` and burst is refused while bound or spent (`Lift < 1`); free flight is untouched (golden PASS).
- **S5** reads any sink input (`FRestraintFrame::Vertical < 0`, the pad's analog trigger) as his own.
- **Collapse in the air** sinks him toward what is below over the 3 s; with no shore in reach he is set down swimming at the surface, never on the bed.
- **S1 at the muzzle**: Fire is held (no charge spent, "Too close to loose a spark") with a person within 3.5 m of the mouth; `MercyFuse` returns `bFizzle` when the sub-step's start is within 3 m of someone and the bolt gutters out with no blast (`ADragonPlasma::Fizzle`).
- **S2 shoves** respect structures and fires (`Safety::ShoveRules`: footprints +0.3 m, hot +0.8 m, never nearer than he started) and a man knocked flat lies only on dry ground (`MaxLieDepthM` 0.05) clear of fires (`LieBodyM` 1.0, hot +0.3); with nowhere to lie he staggers instead. `FHuntTerrain::DepthAt` now sees rivers (the drawn ribbons, 64 m hash grid) and the roads' fords; the per-second knocked check uses the lying depth.
- **S3 brazier**: the tail's tip is refused (it rocks) with anyone within 3 m of the fall box.
- **C10**: no throws and no `AddHit` binding before capture is allowed; the Bind-stage give-up also fires at Bind 100 when the capture clock cannot run (not allowed, or swimming).
- **Throws**: a swing at the top of its wind-up is held through the mercy window and `HoldThrows`, and (grounded) while another net at him is in the air.
- **Structures**: `TearDownSites` and `ResetCamp` no longer edit `Structures` while iterating it (EndPlay unregisters); a cart parked off its spot is reset too.
- **Kit meshes** are preloaded at site spawn (`PreloadKitMeshes`, held in `KitMeshes`): no sync load on the first bind. `hunt_camp_night` settles 14 s (the torch's mid-shot load used to give the eye its time to adapt from the day shot).
- **Input parity test**: FaceCamera / Recentre expectations follow the M2 pad remap (§14).
