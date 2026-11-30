# SYS_OpenWorld: freedom, needs and the living world

Status: design, ready to implement. Owner: open-world systems.
Code paths are relative to `Source/DragonFlight/` unless stated. Line numbers were checked against `main` @ 64aabd5.
Other design docs own these areas, and this doc only defines the interfaces it needs from them:
- **STORY:** names, plot, the dragon's in-fiction name and species, chapter gating.
- **HUNTERS:** perception, capture and the Heat response.
- **UI:** HUD, menus, map and input remapping.

This doc says "the dragon" throughout. Every place name below is a working label.

---

## 0. What the code tells us (facts that shape this design)

| Fact | Where | Consequence |
|---|---|---|
| All 451 village plots are on **Hearthholm**. No other island has a settlement. | `Data/World/World.json` `village` (counted per nearest island) | The "villages that react" system needs a settlement bake for 6-9 more islands (§10.1). |
| `ADragonVillage` throws away per-plot identity: it groups by mesh into ISMs. | `DragonVillage.cpp:58-89` | Keep a plot → settlement → transform table before grouping. |
| Wind and weather have **no effect on the pawn**. Only `ADragonFX` reads `GetWind` (`DragonFX.cpp:121`). | grep | Weather-as-gameplay is all new work and needs no retuning of existing behaviour. |
| Sky latitude is 64°, but declination is fixed at 18° (always early summer). | `DragonSky.h:81-85`, `DragonSky.cpp:272-273` | Seasons are possible for almost nothing: drive declination from a calendar. |
| Speed ladder: cruise 55 m/s, burst 335 m/s, turbo 715 m/s (1,600 mph). | `DragonFlightModel.h:83-86` | Burst crosses the 45 km world in about 2 min. That conflicts with "super realistic" and with any needs economy. See Decision D1. |
| Flight costs nothing. Knife edge has a 3 s bar (`KNIFE_HOLD`); burst and turbo are free. | `DragonFlightModel.h:107` | A "Wind" stamina pool is the cheapest way to add realism and to make terrain (ridges, thermals) matter. |
| Health regenerates 7/s after 6 s. `Respawn()` spirals up to 1,150 traces. | `DragonPawn.cpp:546-576` | Replace this with Condition, injuries and a Downed state. Never do trace spirals again (use `HeightAt`). |
| Pawn state is a set of loose flags. `GetModeName` derives the label from them. | `DragonPawn.cpp:1617-1633` | Climb, Perch, Underwater, Feed, Rest and Carry need a locomotion enum. |
| Swimming is surface-only (`BUOYANCY 2.5`, `Submerged` 0..1). | `DragonPawn.cpp:50, 879-885, 1062` | Diving under means a buoyancy override, an air timer and an underwater view. |
| Ground walls block above `STEP_MAX 1.1 m`. | `DragonPawn.cpp:43, 1046-1058` | Climbing is a new mode, not a tweak. |
| Trees never collide. Rocks collide only near the camera. | runtime map §12 | Perching is limited to rock, buildings and baked perch points, not tree tops. |
| No animal or people assets exist. No anim assets exist. No recorded audio exists (all synthesised). | content pipeline §2 | The art and audio pipeline is the critical path (Decision D4). |
| 284 waterfalls, 151 rivers, 58 lakes, 9 glacier fronts, `windBearing` 2.15 rad. | World.json | These are ready-made sites: salmon falls, bear contests, glacier calving, the ridge-lift map. |
| `ADragonScatter` owns the masks privately. | `DragonScatter.h:107-113` | Move mask sampling into `UDragonWorldSubsystem` (one copy) so that wildlife, people and perception can share it. |

**Dragon scale (from the rig constants).** Half-span is 7.4 m (`DragonPawn.cpp:51`), so the wingspan is about 15 m. Hips are 1.25 m. Walk is 5.5 m/s and run is 15 m/s.

A grounded mass for a flier with a 15 m wingspan is **about 260 kg** (Quetzalcoatlus-class, 10-11 m span, about 250 kg). All the carry and prey numbers below use **260 kg**:
- sustained carry up to 35% of mass (90 kg);
- a short lift up to 60% (155 kg).

---

## 1. Pillars

1. **A real animal in a real place.** He eats, tires, heals and shelters. The world runs whether he watches or not. Nothing respawns in front of the camera.
2. **Nature is the UI.** Gannets diving mark a herring shoal. Ravens circling mark a carcass, and hunters read the same sign. Smoke means people. Bells mean fear. Map pins are the fallback, never the first signal.
3. **Needs push you into risk.** The best food is near people. The best lairs are far from food. Storms ground the hunters but also ground the fish. Every need is a reason to cross the hunters' world.
4. **No killing of people, ever. Everything is reversible.** People are never harmed. A capture is a setback, not a death. A lost hoard can be stolen back. A frightened village can be won over.
5. **Freedom with memory.** Any island and any order. The world remembers what he did: a broken pen, a returned lamb, a scorched roof.

**Anti-pillars**:
- no checklist icons;
- no XP numbers;
- no crafting menus;
- no fast travel by menu;
- no survival chores that interrupt flight more than once per in-game day.

---

## 2. Time: day, season, calendar

`ADragonSky` already has `Hours` and `DayLengthMinutes=48` (`DragonSky.h:73-77`).

- **Calendar.** Add `UDragonWorldStateSubsystem::DayIndex` (int, starts at 1). It increments when `Hours` wraps past 24 (detect it in `ADragonSky::Tick`, `DragonSky.cpp:288-291`).
- **Seasons** (Decision D2). The year is **4 seasons × 6 game days = 24 days**, which is 19.2 real hours of play at 48 min per day.
  - Declination follows `23.4·sin(2π(day−6)/24)`, so day 1 is the spring equinox minus about 6 days.
  - At latitude 64° that gives roughly 20 h of daylight in midsummer and 4.5 h at midwinter. This is the real Nordic feel, and it matters to stealth.
  - Write `Declination` each day in `ADragonSky::Apply`.
  - The story can pin the season per chapter. Free roam cycles.
  - Setting: "Seasons: Story / Fixed summer / Cycle".
- **Snow line by season.** Add `SnowShiftM` (−250 m in winter, +150 m in summer) to `UDragonWorldSubsystem::SnowLineAt` (`DragonWorldSubsystem.h:85`) and push it into `MPC_Weather` as a new scalar `SnowShift`. The landscape HLSL (`LandscapeShader.inl`) gets one `+ SnowShift` term, and scatter's ice acceptance reads the same value.
- **Seasonal biology** drives wildlife (§5):

| Season | Events |
|---|---|
| Spring (days 1-6) | Seal pups on beaches; seabirds return to cliffs; lambing in the farms |
| Summer (7-12) | Salmon runs at the falls; whales and orca inshore; shielings occupied (people take sheep to high summer huts) |
| Autumn (13-18) | Red deer rut (roaring stags audible 2 km away); herring shoals; slaughter month in the farms (hunters resupply) |
| Winter (19-24) | Reindeer come down to the coast; aurora nights; ice on lakes; boats hauled out (no boat events); 4.5 h days, so long stealthy nights |

---

## 3. Needs: Fed, Rest, Wind, Condition

All four live in a new **`UDragonNeedsComponent`** (an ActorComponent on the pawn).
- It ticks in `ADragonPawn::Tick`, after `TickHealth` (`DragonPawn.cpp:344`), which it replaces.
- It does not tick while `bPanelOpen`.
- Its outputs are a `FDragonNeedMods` struct that the flight model and pawn read:
  - `SpeedCap01`, `BurstAllowed`, `TurboAllowed`, `ClimbMul`, `RechargeMul` (plasma), `BankBias` (wing injury), `LimpL/R` (gait).

**Difficulty.** "Needs: Off / Gentle / Natural" (Decision D3). Gentle is the default: Gentle halves every drain. Off pins Fed and Rest at 80.

### 3.1 Fed (0-100)

- **Drain**:
  - base 1.6/real-min, i.e. full to empty in about 62 real min (1.3 game days);
  - ×1.5 while bursting;
  - ×2.0 in turbo;
  - ×0.6 while resting.
  - Gentle halves the drain.
- **States and effects.** Never lethal.

| Fed | State | Effects |
|---|---|---|
| > 70 | Sated | Wind regen +15%; injury heal +20% |
| 35-70 | Fine | none |
| 15-35 | Hungry | Stomach rumble (audible to hunters at 25 m when still); plasma recharge 2.6→3.2 s (`RECHARGE_TIME`, `DragonPawn.cpp:64`); Wind regen −20% |
| < 15 | Starving | No turbo; burst cap 70%; Rest drains ×1.5; the HUD condition strip pins open |

- **Food values** (one item fills from the current level and is capped at 100):

| Food | Fed | Eat time | Source |
|---|---|---|---|
| Herring / mackerel (per plunge) | 6 | 2 s, swallowed in flight | shoals (§5) |
| Salmon | 12 | 4 s | falls in season, rivers after rain |
| Cod / pollock | 10 | 4 s | deep water off headlands |
| Grey seal | 55 | 35 s | haul-outs |
| Red deer hind / reindeer | 50 | 40 s | herds |
| Sheep (domestic) | 40 | 30 s | farms: consequences (§10) |
| Feral goat | 30 | 25 s | sea cliffs |
| Carrion (whale stranding, winter-kill) | 20 per feed | 20 s | events |
| Village offering (fish basket) | 25 | 10 s | Friendship tier (§10.3) |
| Cached food at lair | as stored | 10 s | §6.3 |

- **Depiction** (Decision D5). A catch is a grab and a carry-off. Feeding is a head-down, wings-mantling pose (mantling is real raptor behaviour), with crunch audio and no gore decals.
  - The kill itself is never shown: prey is "taken", with a cut when the dragon mantles.
  - A setting "Diet: All / Fish & carrion only" removes mammal prey for players who want that.

### 3.2 Rest (0-100)

- **Drain**: 1.0/real-min (about 100 real min, 2 game days); ×1.4 at night if not resting; ×1.5 when Starving.
- **Restore** by sleeping:

| Where he sleeps | Rest restored | Saves the game? | Exposure |
|---|---|---|---|
| Owned lair | +100 over the sleep; skips to the chosen time (dawn, noon, dusk, night) | Yes | none |
| Open ground ("Curl up", hold Interact 1.5 s) | +60 | No | the hunter sleep check (below) |

  - **Hunter sleep check** (open ground only): if the region's Heat is above 40 **and** a patrol route is within 1.2 km, there is a 25% chance he wakes snared. That chance uses the HUNTERS sleep-ambush entry point.
  - **Rest cutscene**: a 3 s fade, the time-lapse sky (`ADragonSky::Hours` accelerated ×600 while faded) and a one-line journal note.
- **Effects when low**:

| Rest | Effects |
|---|---|
| < 30, Tired | Knife-edge hold 3.0→2.0 s (`KNIFE_HOLD`); heavier wingbeat audio; camera sway amplitude +40% |
| < 10, Exhausted | No zoom climb; Wind max 60 |

### 3.3 Wind (flight stamina, 0-100)

The realism lever. It is shown only when below 100, as a thin arc around the reticle (UI doc owns the look).

| Activity | Rate per second |
|---|---|
| Burst | −9 |
| Turbo | −24 (blocked below 30) |
| Hover (`ActiveSpeed < 3`) | −3.5 |
| Zoom climb | −6 |
| Climbing (§7.1) | −4 |
| Swimming under (§7.4) | −2, plus the separate Air timer |
| Barrel roll | −12 one-off (replaces nothing; `ROLL_COST` stays on the knife bar) |
| Level cruise ≤ 70 m/s | +8 |
| Glide or descent | +14 |
| Soaring in lift (§7.5) | +22 |
| Perched / standing | +25 |

- **Empty**: forced out of burst (`Flight.bBursting=false`). There is no stall penalty: realism without punishment.
- **Implementation**: `FDragonFlightModel` gains `float BurstCap01=1, TurboCap01=1` inputs read where burst and turbo engage. Defaults of 1 keep web parity, and `-NoNeeds` restores it.

### 3.4 Condition and injuries (replaces Health)

`Health` (`DragonPawn.h:91`) becomes **Condition = 100 − Σ injury severity·weight**. The HUD shows Condition plus injury glyphs.

| Injury | Caused by | Effect at severity s (0..1) | Heals (s per game day) |
|---|---|---|---|
| Wing tear (L or R) | net or bola hit, lightning near miss, hard scrape | top speed −18%·s; `BankBias ±0.08·s` (pulls to that side); climb −25%·s; visible tear on the membrane MI (new scalar `TearL/TearR` in `M_Membrane`, used by the Fulo wing MIs) | 0.35 resting in lair, 0.15 otherwise |
| Bruising | `Impact` (`DragonPawn.cpp:531-544`) closing speed | Condition only; walk limp on the side hit (`LimpL/R` into the web-rig gait as a stance-phase scale) | 0.6 |
| Rope galls | escaping a capture (HUNTERS) | Wind max −20·s | 0.5 |
| Singed | lightning within 60 m | 2 s screen ring and stun (no input); a small Condition hit | 1.0 |
| Exhaustion | struggling in nets | Wind regen −50%·s | 2.0 (sleep clears it) |

- **Heal multipliers**: Sated ×1.2; lair with moss bed ×1.25; warm (volcanic) lair ×1.3; sea-water soak 30 s in a sheltered bay ×1.1 (folklore-flavoured, harmless).
- **Downed** (Condition ≤ 0): replaces `Respawn()`.
  - In flight, a forced glide-down (`Flight.Snare` style sink with no shake-off) to the nearest dry ground. The search uses `WS->HeightAt` in a 64-sample spiral: **no traces**.
  - On the ground, he lies 8 s.
  - Then HUNTERS decides: if hunters are within 800 m and aware, **Capture** starts (their system). Otherwise he wakes with Condition 25 and a journal line.
- **Code**:
  - delete the 7/s regen at `DragonPawn.cpp:550`;
  - route `Impact()` return values into `Needs->AddInjury(EInjury::Bruise, ...)`;
  - add a non-terrain entry `ADragonPawn::TakeHit(const FDragonHit&)` for HUNTERS (bola, net, dart) beside `Impact`.

---

## 4. Feeding and hunting verbs

All of these go in a new **`UDragonForageComponent`** on the pawn, plus a **`UDragonGrabComponent`** for carrying.

### 4.1 Snatch (talons, in flight)

- **Conditions**:
  - AGL < 5 m;
  - speed 12-70 m/s;
  - target within a 3.5 m capsule along the feet path, projected 0.4 s ahead.
- **Assist**: within 60 m and ±25° of heading, the flight model gets a gentle steer (`Flight.Heading` nudge at 0.4 rad/s max) and a sink trim so that the feet path crosses the target. It is switchable: "Snatch assist: On / Light / Off".
- **Input**: hold Grab (§12) during the pass. The feet extend 0.35 s before contact. The web rig's hanging-legs pose (commit 13e0753) is the start pose.
- **Success**: the prey attaches to the midpoint between the two hind-foot bones (`WebRig` already exposes foot positions for the gait), and the carry rules apply.
- **Prey escape chance**: `p = clamp(0.15 + 0.5·(speed−40)/30 + 0.3·(1−assist), 0, 0.7)`. A miss scatters the herd.

### 4.2 Plunge (fishing)

Uses the existing sea plunge in `FlightFloor` (`DragonPawn.cpp:461-483`).
- **Trigger**: hitting the water at a path angle steeper than 35° within 8 m of a shoal agent catches 1 fish (2 for a shoal of more than 200).
- He resurfaces in 0.8 s with spray (`WaterSpray`, `DragonPawn.cpp:1129`). Herring is swallowed in flight; anything bigger is carried.
- **Without a shoal**: 10% chance of a lone cod near rocky headlands, from the "fishing spot" places (§8.6).

### 4.3 Pounce (on foot)

- **Stalk**: hold Crouch while walking. Walk speed ×0.5, and his noise radius drops to the hunters' "below 3 m/s = 0" bracket.
- **Pounce**: with Grab within 14 m, a leap at 18 m/s with an arc peak of 2.5 m. He takes the prey if it has not bolted (a herd's flight-initiation distance halves while he stalks unseen).

### 4.4 Snap (wading or at the falls)

Standing at a fall lip (a `falls` entry with salmon in season), a salmon jumps every 4-9 s. Pressing Grab within ±0.25 s of the apex catches it. The jaw open is already driven for fire (`DragonWebRigFulo` gape), so reuse it.

### 4.5 Carry

| Mass carried | Effect |
|---|---|
| ≤ 90 kg | climb ×0.7, max speed ×0.85, no burst |
| 90-155 kg | climb ×0.35, max speed ×0.7, Wind −3/s, sink when Wind is empty |
| > 155 kg | cannot lift (seal bull 250 kg: drag it on foot at 1.5 m/s, or feed where it lies) |

- Drop with Grab. A drop from more than 15 m onto land "breaks" fragile cargo (eggs or offering baskets in story beats).
- **Carry also serves non-food objects**: hoard items, a lost lamb (alive), driftwood logs for a burnt house (village favour), a capsized person (only in the rescue event: a scripted gentle hold).

### 4.6 Eating

- **Where he eats**: anywhere grounded, or perched with prey.
- **Interrupt**: any input cancels it and keeps the remainder (a partial carcass, which re-attaches).
- **Remains**: eating in the open leaves a "kill site" for 1 game day. That site:
  - attracts ravens in 60 s (visible sign within 1.5 km);
  - later draws an eagle, wolves or a fox;
  - is a **Sign** that hunter trackers find (HUNTERS interface `ReportSign(Location, ESign::Kill, Strength 0.6)`).
- Eating at a lair or on a sea stack leaves no Sign.

---

## 5. Wildlife ecology

### 5.1 Species roster (realistic for 64°N North Atlantic islands)

The numbers are the cap per island-sized region. Flee distance is the distance at which an animal bolts when it sees the dragon approaching: low air = AGL < 80 m.

| Species | Group | Habitat (mask or terrain) | Flee distance (low air / ground) | Role |
|---|---|---|---|---|
| Red deer | herds 6-20, stags solo | woodland edge, moorland (`SampleMask3` woodland or moor), slope < 0.6 | 220 / 90 m | main land prey; autumn rut roars |
| Reindeer | herds 20-60 | cold islands (`ColdAt` > 0.5); winter coast | 180 / 70 m | winter prey; migration event |
| Sheep (domestic) | flocks 15-60 | farm infield and pens near settlements; summer shielings | 120 / 50 m (pen: bunch) | consequences (§10) |
| Feral goat | 4-12 | sea cliffs (slope mask > 0.7, < 300 m from coast) | 80 / 40 m (they climb) | cliff-climbing prey |
| Grey seal | haul-outs 10-40 | flat rock or beach, `HeightAt` < 3 m, sheltered | 150 / 60 m, rush to water | big prey; pup season |
| Harbour porpoise | 2-6 | coastal sea | n/a | ambience, shoal sign |
| Orca | pods 3-7 | open sea, follows seals | none (curious) | emergent: hunt seals; he can steal |
| Humpback / minke / fin whale | 1-3 | open sea > 2 km offshore | none | blows visible at 4 km; breach; stranding event |
| Atlantic salmon | runs of 30-120 | rivers (151) and falls (284), summer and after rain | n/a | falls fishing |
| Herring / mackerel | shoals of 200-2,000 | open sea; moves 0.5 m/s; bait balls | split on plunge | gannets mark them |
| Cod / pollock | loose | headlands, depth > 15 m | n/a | plunge fishing |
| Gannet | flocks 20-200 | colonies on outer cliffs; dive on shoals | scatter 60 m | **shoal marker** |
| Puffin / kittiwake / guillemot | colonies 500-5,000 | cliff faces | wave-scatter 150 m | **scatter gives his position away** |
| White-tailed sea eagle | pair per large island | coast cliffs, high perches | none (territorial) | rival: robs his fish; soars in thermals (lift marker) |
| Raven | 2-12 | everywhere near carcasses and settlements | 30 m | carcass sign; companion (§13.6) |
| Grey wolf | packs 4-8 | large wooded islands (≥ 2 with woodland biome) | stand-off at 40 m | rival for kills; threat displays; raid flocks |
| Brown bear | 1 per large wooded island | woodland and falls | stand-off at 25 m | contest at the salmon falls |
| Red fox, mountain hare, ptarmigan, otter | 1-4 | moor, snow, shore | 40 / 20 m | life and ambience; not food (too small to matter, flavour only) |
| Walrus | 6-20 | glacier island floe edges (`glacierFronts`) | 60 m | spectacle (too big to lift) |

### 5.2 Ecology rules (the "living" part)

- **Populations per cell.** The world is split into 1 km cells (45 × 45, but only land and coast cells within the ±24 km box: about 1,300 live cells). Each cell stores `{species → count, depletion 0..1}`.
- **Depletion.** Taking prey from a herd sets that cell's `depletion += 0.15` per animal.
  - It recovers at 0.1 per game day.
  - Herds avoid cells with depletion above 0.4 (wariness), so the game tells the player to roam, realistically.
- **Predator-prey links** (each one is a single rule):
  - orca pods steer toward seal haul-outs within 6 km;
  - wolves track deer herds within 3 km;
  - eagles shadow the dragon while he fishes (within 400 m; 30% chance to dive at his catch in the first 2 s, so a barrel roll or climb shakes them);
  - ravens converge on kill sites;
  - gannets converge on shoals;
  - shoals rise toward the surface at dawn and dusk.
- **Reaction to the dragon** goes through a shared **`IDragonStartle`** interface:
  - `Startle(FDragonStimulus{Pos, Kind: Sight/Sound/Plasma/Roar, Strength})`;
  - plasma impacts call it with radius 160 m;
  - the dragon's own sound radius reuses HUNTERS' hearing model.
- **Herd motion.** Boids-lite, all in metres in the XY plane:
  - cohesion 0.6, separation 2.5 m, alignment 0.4;
  - flee vector away from the threat, with a slope penalty from `HeightAt` gradients (deer will not run up slopes over 0.7);
  - edges: the coast (`HeightAt` < 1 m) is a wall for land species and the goal for seals.
- **Emergent food chains seen from the air**:
  1. Gannets diving lead to herring, and the herring draw porpoise and orca.
  2. Ravens and an eagle over a ridge mark a winter-kill reindeer.
  3. A wolf howl at dusk means the pack is moving toward a flock, and that leads to a village event (§11).

### 5.3 LOD'd simulation: three tiers

`ADragonWildlifeDirector` (one actor, spawned in `ADragonGameMode::StartPlay` next to Vents and SurfSpray, `DragonGameMode.cpp:70-72`).

| Tier | Range from camera (and dragon) | What exists | Update | Ground query |
|---|---|---|---|---|
| **C: Abstract** | everywhere | per-cell counts; herd "tokens" (centroid, heading, count) move on a 0.2 Hz schedule along habitat gradients | 0.2 Hz, 64 herds per frame round-robin | `HeightAt` only |
| **B: Crowd** | 250 m - 1.6 km (whale blows to 4 km) | each herd member is an **instance** in a per-species HISM using vertex-animation-texture (VAT) materials; birds and fish are HISM with WPO flap/swim | 10 Hz steering; transforms via `BatchUpdateInstancesTransforms`; anim phase in per-instance custom data, so no CPU skinning | `HeightAt` |
| **A: Agent** | < 250 m (seals and herds), < 120 m (small animals), the 3 herds nearest the dragon always | `ADragonAnimal` actors from a pool: `USkeletalMeshComponent` + native `UDragonAnimalAnimInstance` (no AnimBP; it plays imported `UAnimSequence`s and one commandlet-made 1D BlendSpace: idle→walk→trot→gallop) | 30 Hz steering; anim via URO | `HeightAt` + 1 downward trace for the nearest 8 agents (for collision against rocks and buildings) |

- **Promotion and demotion** are hysteresis bands: promote at 230 m, demote at 290 m. When an agent promotes, its Tier B instance is hidden that frame (custom data alpha 0), so there is no pop. The `ADragonFX` dust puff covers any snap.
- **Determinism.** Herd token seeds are `hash(cell, species, DayIndex)`, so a revisited place has "the same" herd with persistent depletion. This matches the determinism ethos of `ADragonScatter` (`DragonScatter.cpp:441-513`).
- **Pools** (Medium preset; scaled per preset in §15):
  - Tier A: **48 animal agents** + 2 bears/wolves packs;
  - Tier B: **2,400 instances** for land animals and seals, **6,000** for birds and fish.
- **Birds.** Colonies are HISM "dots" beyond 600 m. Inside 600 m there is a CPU flock: up to 800 birds for the nearest colony, each a 3-float boid at 20 Hz, about 0.25 ms on an M4 core.
  - Startle is a wave front travelling 40 m/s from the nearest point to the dragon. **Each colony startle calls `HUNTERS::ReportSign(colonyPos, ESign::Birds, 0.4)`.** Wheeling birds are the most readable "he is here" signal in the game, and stealth players learn to avoid cliffs.
- **Whales.** Tier C token. Tier B is a single animated mesh within 4 km (it surfaces every 40-90 s with a blow) plus an `ADragonFX` spout puff; the puff struct is at `DragonFX.h:24-42`.
  - Breaches use `ADragonWake::Disturb` with radius 1,800 cm and depth −1.2.
  - Orca: Tier A within 300 m, swimming under (§7.4) with him.
- **Why not Mass Entity?** MassEntity, MassCrowd and StateTree would fit Tier B. But they need plugin enablement, data assets and editor authoring, and this codebase generates everything from C++ and commandlets. This plan is plain C++ with HISM and is portable to Mass later. Keep the `FDragonHerd` and `FDragonAnimalState` structs POD so that a later port is mechanical.

### 5.4 Wildlife data

- `Data/Wildlife/Species.json`: per species, the mesh path, anim set, speeds, flee distances, habitat weights, group sizes, season multipliers, food value and mass.
- `Content/WorldData/Habitat.json`: baked by a new `Tools/WorldBake/habitat.py`. It writes the per-cell base counts and the haul-out, colony, falls-salmon, rut-ground and denning points.
- Copy both in `CopyRuntimeData` (`DragonArchipelagoBuilder.cpp:83-98`) and stage them NonUFS like WorldData.
- The **cooked folder** `/Game/Wildlife` must go into `DirectoriesToAlwaysCook` (`DefaultGame.ini:15-18`).

---

## 6. Lairs: picked and furnished by the player

### 6.1 Sites

- **Bake.** `Tools/WorldBake/places.py` finds **18 candidate lair sites**. Each site must have:
  1. a shelf of at least 14 × 10 m with slope < 0.25;
  2. a face behind it steeper than 0.9 (slope mask) and at least 25 m tall;
  3. an elevation of at least 30 m;
  4. a bearing that faces away from `windBearing` ±60°;
  5. no settlement within 2.5 km;
  6. at least 2 sites per biome (volcanic, woodland, moorland, ice, coast).
- **Hand-picked sites.** Add 4 authored "signature" lairs:
  - a sea-cave behind a waterfall (uses `falls`);
  - a hollow broch (Iron Age dry-stone tower, roofless: he perches inside the drum);
  - a geothermal vent hollow on the volcanic island (uses `ADragonVents`);
  - a glacier ice-cave at a `glacierFronts` entry.
- **Meshes.** The heightmap cannot make overhangs, so each lair gets a **rock-shelter kit mesh** (overhang arch, back wall, side buttresses) from a Blender script, `Tools/LairKit/build_lair_kit.py` (same pattern as `Tools/VillageKit/build_kit.py`). It has 6 variants, Nanite, and complex-as-simple collision. The builder places them as static actors at bake time (in `BuildLevel`, beside Scatter, `DragonArchipelagoBuilder.cpp:2153`).

### 6.2 Claiming and owning

- **Claiming.** At an unclaimed site he lands, walks under the shelter, and holds Interact for 2 s ("Make this place yours").
  - The site is marked on the chart. It becomes a save point and a sleep point.
  - Owned lairs are limited to **5**, to keep the choice meaningful. Abandoning one keeps its furnishings stored "in memory" (Decision D6: furnishings can move between lairs).
- **No fast travel** (Decision D1 interacts with this). Waking at a lair puts him there, and the world is crossed by flight.

### 6.3 Furnishing (socket-based, robust and cheap)

Each lair has **16 sockets** defined in the kit (named empties in the Blender script):

| Socket | Count | Accepts | Effect |
|---|---|---|---|
| Bed | 1 | heather bundle (moor), moss mat (woodland), driftwood + kelp (coast); no furs (nothing is killed for comfort) | Rest rate: bare ×1.0; heather ×1.25; moss ×1.25 and heal ×1.25 |
| Warmth | 1 | nothing / sun-stone slab (dark basalt, heats by day) / vent (signature lair only) | heal ×1.3; Rest +10% in winter |
| Cache | 1 | none | stores up to 3 food items; spoilage 3 days in cold (`ColdAt` > 0.5), 1 day otherwise |
| Lookout | 1 | must be a rock spur within 20 m, auto-detected | while resting there, the map shows hunter boats and patrols within 3 km (HUNTERS `QueryVisible`) |
| Hoard | 8 | any hoard item (§8) | cosmetic plus the Hoard journal; a 6+ item hoard gives a subtle golden bounce light (one point light, 0 shadows) |
| Trophy | 4 | story trophies (auto-placed): e.g. a snapped net-launcher arm, a hunter's signal horn | cosmetic; a memory line when he looks at it |

- **Placement**: carry the item (§4.5) under the shelter. The nearest free compatible socket highlights, and dropping it snaps the item there (a 0.3 s ease).
- **Gathering materials**: heather and moss bundles are "grab" items that spawn on moor and woodland near lairs (12 per biome cell, deterministic). Driftwood is on beaches.

### 6.4 Lair exposure (systemic tension)

- **`Exposure`** (0..1) per lair.
  - +0.12 per sleep while the region's Heat is above 50.
  - +0.25 if seen landing there by a hunter.
  - Decays 0.05 per day.
- **At 1.0** the lair is **found**. HUNTERS places snares at the approach and a watch post on the ridge. Owner sees: smoke from a watch fire, visible from 3 km.
  - Clearing it (scaring off the watch, burning the snares with plasma) resets Exposure to 0.3.
- **Raided while he is away** (Heat above 80, Exposure 1.0): up to 3 hoard items are taken to the nearest hunter camp's store. There they are physically visible in a crate, and they can be stolen back: a side activity. **Never permanently lost.**

---

## 7. Traversal verbs

New **`EDragonLocomotion`** enum on the pawn:
- `Fly, Approach, Ground, Swim, Underwater, Climb, Cling, Perch, Feeding, Resting, Downed, Captured`.

The existing flags map onto it: `bGrounded`, `bApproach`, `bSwimming`, `bFlaring` (`DragonPawn.cpp:1617-1633`). The flags become derived accessors so that existing code keeps compiling. `Tick` (329-395) dispatches on the enum instead of `if (bGrounded)` at 341-342.

### 7.1 Climb (scramble)

- **Entry**: walking into ground whose local slope is between 0.75 and 1.6 (37-58°), on rock (slope mask above 0.6 or no forest), for more than 0.3 s, at walk speed above 2 m/s.
  - Today that case hits the wall test at 1046-1058.
- **Movement**:
  - speed 2.0 m/s up and 3.0 m/s across;
  - Wind −4/s;
  - body pitch follows the heightmap normal (`HeightAt` central differences at ±1.5 m), up to 58°;
  - the gait IK gets a tilted ground frame. `FDragonWebRigInput::GroundAtM` already supplies a height function (`DragonPawn.cpp:372`); add a `GroundUp` vector.
- **Exit**: reaching a slope below 0.6 (top), Space (leap off, wings open: `TakeOff(true)`), or Wind empty (slide back to the last flat point at 4 m/s, with dust).

### 7.2 Cling (cliff face)

- **Faces**: steeper than 58°. The heightmap stores these as steep ramps, and the cliff pass (`cliffs.mjs`) makes them sharp.
- **Entry**: in flight, slower than 25 m/s, within 6 m of a face (a 3-ray fan at body height), holding Land.
- **Pose**: wings half-spread, hooked on the face; the body hangs vertical; the camera pulls out 4 m.
- **Uses**:
  - hide: hunters' `LOOK_UP` penalty applies, and he counts as "on the ground, not moving", so `0.45` motion;
  - wait for a patrol to pass;
  - launch: a free 40 m/s drop-start; Wind +10/s while clinging; scan.
- Moving along the face: 1 m/s lateral only.
- **Honest scope**: the web-rig gait assumes upright legs. The first version poses Cling as a static grip with procedural micro-adjusts (wing-hook bones on the face plane). A true vertical walk is out of scope.

### 7.3 Perch

- **Perch points** come from a bake list of about 600, in `places.py`:
  - local maxima of `HeightAt` in a 7×7 window at 8 m resolution;
  - prominence of at least 6 m;
  - top area at least 6 m²;
  - plus authored sites: standing stones, broch walls, sea stacks, ridge tors, settlement roofs (hall ridges only, flagged `roof`), and the hunter towers' roofs (HUNTERS provides their sockets).
- **Assist**: within 25 m and slower than 30 m/s, the prompt reads "Perch" (hold Land). He flares (existing `bFlaring`) to the point with a guided 1.2 s arc, and the feet snap to the top.
- **While perched**:
  - Wind +25/s;
  - **Survey**: hold Aim to scan. Wildlife and people in his view cone within 1.5 km get a soft outline for 8 s; uses HUNTERS' `IDragonSurveyTarget`.
  - **viewpoints** (§8.3) lift map fog;
  - **roof perches** change village Regard: in Fear and below −3 (panic); Wary and above +1 per day (familiarity).

### 7.4 Dive under and swim under

- **Entry**: swimming, then hold Sink (Ctrl / C / LT). Or plunge into water steeper than 50° at more than 30 m/s: he goes under for up to 2.5 s, then rises.
- **Physics**: `BUOYANCY` 2.5 is overridden to 0.95 while the input is held, and 0.6 for a "deep" mode.
  - Max depth: `SeaAtM − 18 m` or the bed (`HeightAt` + 1.5 m), whichever is shallower.
  - Speed 5 m/s and 8 m/s with sprint. Wings stay half-folded and serve as fins (new web-rig input `bUnderwater`: wingbeat at 0.35 Hz, amplitude 0.5).
- **Air**: 60 s (90 s when Sated). Below 15 s there is a vignette and he auto-rises at 0 s. No drowning.
- **Gameplay**:
  - hunters cannot see him under the surface beyond 3 m depth (visibility ×0, apart from a bubble trail within 40 m);
  - pass under hunter harbour net-booms;
  - chase salmon in pools;
  - swim with orca.
- **Rendering**: when the camera Z is below `SeaAtM` + 0.2 m:
  - an underwater post-process material `M_Underwater` (built in `CreateMasterMaterials`): exponential fog of 14 m green-blue in coastal sea, 22 m in open sea, plus caustic light shafts;
  - the sea surface seen from below needs `M_Sea` to render back faces with a total-internal-reflection fudge.
  - **Risk: medium.** The sea is a custom grid (`ADragonSea`), and back faces must be enabled on the near ring only.
- **Camera**: the boom shortens to 9 m and occlusion uses `HeightAt` only.

### 7.5 Soaring: ridge lift and thermals

`ADragonSky::GetWind()` (`DragonSky.h:119`) is currently ignored by the pawn.
- **Ridge lift** at the dragon: `w_ridge = max(0, dot(Wind_xy, ∇h)) · k` with `k=0.9`. The gradient is sampled 60 m upwind, and the lift is applied only within 250 m above the ground.
- **Thermals**: daytime only (sun elevation above 15°) and in Clear or Fair weather. Sources are baked per cell from dark ground (volcanic or moor masks):
  - each thermal is a column of radius 80-160 m with a core of 2-4 m/s;
  - it drifts with the wind and has a 10-20 min life;
  - sea eagles and gulls circle in them (Tier B birds pinned to the thermal), so the birds are the signpost.
- **Flight model**: a new input `FDragonFlightModel::UpdraftMS` is added to vertical velocity in Level mode, and its magnitude feeds the Wind regen (§3.3).
- **Wind drift**: ground velocity += `Wind_xy · 0.6`. Strong headwinds cost Wind (+30% drain when burst into a wind above 12 m/s).
- Behind `-WebParity` all of this is 0.

### 7.6 Wade

- **Trigger**: on foot in water with a bed depth below 1.2 m. Walk speed ×0.6, wake ripples (existing `ADragonWake::Disturb` at 1084-1093).
- **Snap fishing** (§4.4) and river crossings.
- **Sound** is suppressed for hunters in rain, because rushing water masks it (HUNTERS hearing ×0.5 near rivers within 30 m).

---

## 8. Exploration rewards

All of these are data in `Content/WorldData/Places.json`, from `places.py` with hand-authored overrides in `Data/World/PlacesAuthored.json`.
- **Runtime class**: `ADragonPlaces`, one actor holding one ISM per discoverable mesh plus a spatial hash on a 500 m grid.
- **Proximity**: checks run at 4 Hz against `PosM`.
- **Prompt**: through the new prompt queue (§12.3).

| Kind | Count | Interaction | Reward |
|---|---|---|---|
| **Saga stones** (rune stones in Younger Futhark; Ogham-edged pillar stones in the Gaelic south) | 40 (about 1 per 0.75 islands, 7 clustered at "old places") | land within 8 m, Aim at the stone, hold Interact 3 s ("trace the carving") | Journal entry: painted vignette + 3-6 lines of the world's own legend (STORY writes the text). Sets of 5 complete a "saga" chapter, which reveals a **hidden site** on the chart. |
| **Hoards** (raiders' caches) | 24 | find by sign (a disturbed cairn, a raven-picked barrow, a sea-cave tide line); dig with Interact 4 s | 1 hoard item (an original object: bronze arm-ring, silver brooch, amber string, walrus-ivory gaming piece, glass bead necklace, iron-banded chest, carved whalebone plaque, ship's weathervane). Each goes into the lair hoard socket. |
| **Viewpoints** | 33 (1 per island, highest perchable point) | perch | lifts chart fog in an 8 km radius (`fog-of-war` in UI doc); names the islands seen; +1 to the "Wayfinder" instinct |
| **Ancient sites** | 18 authored | land and explore | stone circle (aurora event focus); broch (signature lair candidate); souterrain (a tunnel to the hoard); boat burial mound; standing-stone avenue (a flight "gate"); drowned forest stumps (low tide only, §11 tide); beehive-cell hermitage (one hermit: a unique NPC, a STORY hook) |
| **Natural wonders** | about 30 | fly through or over | sea arches (8, auto-detected where `HeightAt` has a gap below 30 m between two higher ridges at the coast; plus authored), waterfalls over 40 m (from `falls`), glacier fronts (9), geyser vents (`ADragonVents`), the whale bone beach, bioluminescent bay (night, summer) |
| **Shed antlers, eagle feathers, sea-glass** | 120 | grab | lair decor; codex completion |

**Discovery chain design** (no checklist):
- the chart shows only **discovered** places;
- undiscovered saga stones are hinted by the journal ("a stone that faces the dawn on the island of three waters");
- each completed saga set reveals one site.

**Codex / Bestiary**:
- observing each species unnoticed for 8 s within 150 m adds an entry with an illustration and behaviour notes;
- a second tier unlocks after witnessing the species' signature behaviour (rut, breach, bait ball, wolf hunt).

---

## 9. Weather as gameplay

`EDragonWeather {Clear, Fair, Overcast, Rain, Storm, Fog}` (`DragonSky.h:17-25`). `FDragonWeatherState` has `Cover`, `Fog`, `Rain` and `Wind` multipliers.

| Weather | Flight | Hunters (multipliers the HUNTERS doc consumes) | Wildlife | People |
|---|---|---|---|---|
| Clear | thermals on | sight ×1.0 | normal | fishing boats out |
| Fair | thermals ×0.7 | ×1.0 | normal | normal |
| Overcast | no thermals | sight ×0.85 | deer graze in the open longer | normal |
| Rain | gusts ±4 m/s; plasma unchanged | sight ×(1−0.35·Rain), hearing ×0.7; **unroofed braziers fail at Rain > 0.6, one per 90 s per camp** | salmon run after 2 h of rain; birds grounded | indoors 60%; boats stay at Rain > 0.6 |
| Storm | gusts ±10 m/s lateral (a Perlin wind field, 3 s period); lightning hazard above 450 m AGL: one strike per 60-120 s within 400 m, and if within 60 m he is Singed (§3.4); the sea state raises swim drag ×1.6 | patrols ×0.3 (shelter); boats never sail; **a capture attempt in a storm is impossible** (nets are useless in this wind) | herds shelter in woodland; seals in the water | everyone indoors; shipwreck event chance (§11) |
| Fog | landmarks vanish beyond `Fog` distance; compass only | sight haze ×0.45 (the web value) | flee distances ×0.5 (they don't see him either) | horns sound in harbours every 40 s (a navigation cue) |

- **Night**: `ADragonSky::IsNight` (`DragonSky.h:126`) plus moon phase. Add `MoonPhase` (a 6-day cycle tied to `DayIndex`); moonlight ×(0.2 + 0.8·phase) feeds HUNTERS' `MOON` term.
  - New-moon nights are the stealth window.
  - Aurora nights: Clear + Night + `ColdAt` + 20% chance in winter, 5% in autumn.
- **Wet**: after rain, `Wetness` (exists, `DragonSky.h:176`) makes ground footprints persistent: tracking Sign for hunters on soft ground lasts ×2 while wet.
- **Snow cover** (winter, ground above the season snow line): footprints are Sign for 1 day (an evidence trail). This is a real seasonal stealth shift.
- **Gating** (pitfall): the debug weather and time page (`DragonHUD.cpp:521-573`) and F3/F4 are hidden in story mode. They remain in free roam and photo mode.

**Tide** (cheap and grounded):
- a 12.4 h period (about 25 real min);
- ±1.6 m sea level offset, added to `SEA_LEVEL` consumers via `UDragonWorldSubsystem::SeaLevelNow()`, the sea shader through `MPC_Weather.Tide`, and `ADragonSea::SurfaceM`.
- It reveals the drowned forest and tidal causeways, and moves seal haul-outs.
- **Risk**: every sea-level-0 assumption in the pawn (`SEA_LEVEL` at `DragonPawn.cpp:36`, plunge, spray). Gate behind a flag; ship it in a late milestone.

---

## 10. People: villages, schedules and Regard

### 10.1 Settlements (new bake)

`Tools/WorldBake/settlements.py` adds settlements to islands other than Hearthholm, with names from STORY. Placement uses `pads` logic: flat, at least 8 m above sea, coastal for fishing settlements.

| Type | Count | Plots | People (day) | Notes |
|---|---|---|---|---|
| Home port (Hearthholm, existing 451 plots) | 1 | 451 | 260 | the main town |
| Fishing hamlets | 4 | 12-30 | 25-50 | boats, fish racks, net sheds |
| Farmsteads (infield and outfield) | 8 | 3-6 | 6-12 | sheep, a byre, a hayfield |
| Summer shielings | 5 | 2-3 | 2-4 (summer only) | shepherds with flocks on high pasture |
| Market town | 1 | 60-90 | 120 | market day every 4th day |
| Hermitage (beehive cells) | 1 | 4 | 1-3 | unique NPC |
| Hunter camps and the Base | HUNTERS doc | | | Heat source |

- **World.json `village` entries** gain `settlement` (an id) and `role` (house / byre / boatshed / hall / workshop).
- `ADragonVillage` keeps `TArray<FDragonPlot>` with the settlement id and transform (`DragonVillage.cpp:58-76`) before grouping into ISMs. It exposes `GetPlots(SettlementId)` and per-instance index maps, so that a house can show **visible state**: smoke from the roof hole, lit door lamp, shutters closed (all as attached ISM props and `ADragonFX` smoke puffs, at 1 puff per 2 s per chimney within 1.5 km).

### 10.2 Villagers: schedules without simulation

- **Roles**:
  - farmer, shepherd (with a dog), fisher, smith, weaver, child, elder;
  - watchman: only in Fear and Terror; he carries a horn, not a weapon;
  - skald: in the market town and Hearthholm.
- **Deterministic schedule.** A villager's activity at time *t* is a pure function, `Activity(villagerSeed, role, settlementState, DayIndex, Hours, Weather, Season)`. It returns `{slot, action, path progress}`.
  - Nobody is simulated far away. When a villager comes within 300 m of the camera, it spawns already mid-activity at the right place: "Schedule as function of time". This scales to a 45 km world.
- **Day plan** (base; fear, weather and events modify it):

| Time | Activity |
|---|---|
| 05:30 | wake; hearth smoke starts |
| 06:00-07:00 | byre: milking and feeding |
| 07:00-14:00 | boats out in Clear/Fair/Overcast; peat cutting, hay, weaving, smithing; children herd geese and play on the shore |
| 12:00-13:00 | meal (inside 60%) |
| 14:00-18:00 | boats return, gutting at the racks, net mending, market (market days) |
| 18:30-21:30 | evening meal; story by the hearth; summer: outside on benches |
| 22:00-05:30 | inside; door lamps; a watchman in Fear and below |

  - Children are never placed in the dragon's direct path in events. They flee first in Fear, and they approach first in Tolerance.
- **Rendering LOD** (people detail is owned by the CHARACTERS/HUNTERS doc; this doc sets the counts):
  - Near, under 80 m: full characters, maximum **24 villagers**, with skeletal anim and cloth sim off beyond 30 m.
  - Mid, 80-400 m: a simplified skeletal LOD3, or VAT crowd instances, maximum **160**.
  - Far: no people. Smoke, lamps, boats (boats are always Tier B ISMs with simple bob from `ADragonSea::SurfaceM`, up to 40) and sound beds (market chatter, a smithy clang) carry life to 2 km.
- **Movement**: along settlement paths baked as polylines in `settlements.py` (the house door → byre → rack → boat graph). No navmesh is needed. Avoidance is a 0.6 m separation along the path. Fleeing uses a precomputed "nearest door" per path node.

### 10.3 Regard: fear → tolerance → friendship

- **`Regard`** per settlement runs from −100 to +100 and lives in `UDragonWorldStateSubsystem`.
  - Starting values are set by STORY: the home port is −45, others −30, the hermitage 0.
- **Tiers and behaviour**:

| Tier | Regard | On sight (dragon within 1.2 km, low) | Close (< 150 m) | Hunters |
|---|---|---|---|---|
| Terror | −100..−60 | bell or horn; everyone indoors in 20 s; livestock driven into the byres; doors barred | people throw stones or brandish torches from doorways (no damage; Startle on livestock) | **Tip-off**: Heat +12 per sighting, and a runner or boat sent to the nearest camp (visible, interceptable: scare the boat back to shore) |
| Fear | −60..−20 | shouts; children pulled inside | flee to doors; a watchman blows his horn | Heat +5 per sighting |
| Wary | −20..+20 | stop and stare; dogs bark | keep 50 m; adults stand in front of children | no reports |
| Tolerance | +20..+60 | carry on; children follow along the shore at 30 m | approach to 15 m; boats toss a fish when he circles below 60 m (1 per boat per day) | refuse to help hunters (Heat from the region ×0.8) |
| Friendship | +60..+100 | wave; a horn pattern "all's well" | children touch his snout if he lies still for 6 s; an **offering stone** gets a basket at dawn (Fed 25) | **Shelter**: warning horn when hunters come within 2 km (HUD threat cue); villagers misdirect trackers (Heat decay ×2 in the region); his lair Exposure within 5 km decays ×2; a storm barn is a sleep point |

- **Regard deltas** (per settlement; a "seen" event needs a villager or watchman to have line of sight, using HUNTERS' perception at ATTN 0.6):

| Action | Seen | Unseen (discovered later) |
|---|---|---|
| Takes a sheep from a pen or flock | −15 | −6 (missing next morning; dog tracks) |
| Plasma impact within 40 m of a person | −20, and people dive and flee; **plasma never harms people**: bolts that would hit a person are proximity-fused 6 m short, with a flash and a startle | — |
| Scorches a building or boat (plasma on a plot) | −25; a visible scorch for 3 days, then rebuilt (a "rebuilt" visual, after the DESIGN_NOTES rule) | — |
| Lands in the settlement (once per day) | −3 in Terror/Fear; +1 in Wary and above | — |
| Drives wolves off the flock (wolf event) | +12 | +4 (shepherd finds tracks and his) |
| Returns a lost lamb or child's lost goat | +8 | — |
| Rescues capsized fishers (event) | +25 (and +8 to every settlement within 10 km after 1 day) | — |
| Breaks hunters' snares near the farm | +4 | +2 |
| Accepts an offering | +2 | — |
| Lets children approach (lie still) | +6 (once per 2 days) | — |
| Brings a whale carcass to the shore during the hunger-winter event | +18 | — |
| Frees livestock or wildlife from a hunter cage | +5 if a local animal | — |
| Is captured in front of them (HUNTERS) | −5 (fear proven "right") | — |

- **Memory**:
  - Regard drifts toward a **floor** that rises as Friendship deeds accumulate (`Floor = −45 + 0.4·sum(positive deltas)`, capped at +20). Once won, a village never falls back to Terror from one sheep.
  - Positive drift 0.5 per day toward the floor; negative never drifts up by itself.
- **Gossip**: 25% of any delta propagates to settlements within 10 km after 1 game day (boats). The home port listens to the market town at 40%.
- **Story gates** (STORY can read tiers): e.g. "a village at Tolerance or above will hide him during the manhunt chapter".

---

## 11. Emergent events

**`UDragonEventDirector`** (a UWorldSubsystem, ticks at 1 Hz).
- **Candidates**: every 30 s it scores candidate events within 0.8-6 km of the dragon by time, season, weather, region Heat, Regard, depletion and cooldown.
- **Budgets**:
  - at most 1 **major** and 2 **minor** events live;
  - a major event every 6-10 real minutes of free roam (not during story beats unless the beat allows it);
  - each event has a 2 game-day cooldown per region.
- **Announcement**: only through the world (sound, smoke, birds, horns) plus an accessibility caption ("Distant horns to the north-east") in the HUD caption line. Never a quest pop-up.

| Event | Class | Trigger | What happens | Player options |
|---|---|---|---|---|
| Whale stranding | major | storm aftermath, coast cell | a dead whale on a beach for 3 days; ravens, eagles, wolves, a fox; villagers come to flense | feed (carrion 20 × many); stay or yield to villagers (Regard ±); hunters may stake it out as bait (HUNTERS ambush) |
| Shipwreck / capsize | major | Storm or Rain > 0.6 with boats out (the first 30 min of a storm) | a fishing boat swamped 300-900 m off a hamlet; 2-4 fishers in the water for 120 s | carry each to shore (a gentle carry) or push the hull ashore (Grab and drag); Regard +25 |
| Wolves on the flock | major | dusk or night; wolf token within 3 km of a farm | the pack circles a flock; the shepherd's dog barks; at 2 min, sheep lost | scare the wolves (roar, or plasma near them, never on them); Regard +12. Or join in (−15) |
| Salmon run | minor | summer, after rain, on a river with falls | 60-120 salmon at the falls for 1 game day; a bear may come | Snap fishing; contest the bear (stand-off: the bigger display wins, he shares or takes the lip) |
| Orca hunt | minor | orca token near a seal haul-out | orca herd seals off the rocks | watch (codex), steal a seal, or warn the seals by landing (they rush to the water: the orca feed) |
| Bait ball | minor | Clear/Fair, morning, open sea | gannet storm, porpoise; a fishing fleet converges | plunge fishing ×3 catch; the fleet sees him (Regard check) |
| Rut | minor | autumn dusk | stags roar and clash on rut grounds | watch; take a hind |
| Reindeer crossing | major | winter, cold island | a herd of 200 crosses a frozen strait or a tidal causeway | hunt or herd them; spectacle |
| Glacier calving | minor | any time at `glacierFronts` | an ice wall collapses; a wave (`ADragonWake::Disturb` 2,500 cm, −1.6 m) | flight spectacle; seals scatter |
| Lightning fire | major | Storm then dry (Fair); moor cell | a heath fire burns for 30-60 min, spreading downwind across moor cells (a 64 m grid, `ADragonFX` smoke and fire puffs in a separate pool); deer stampede; a farm is threatened | **wing-beat the fire line**: hover at under 8 m AGL over the flame front; the downwash (existing mist downwash) puts out 1 cell per 4 s; Regard +15 if the farm is saved |
| Lost in fog | minor | Fog; shepherd or child at a shieling | a voice calling or a bleat in the fog (positional audio) | find and guide them: land near, then walk; they follow at 10 m; Regard +8 |
| Market day | minor | every 4th day, market town | crowd, music, livestock pens | a Tolerance+ settlement leaves him fish; otherwise panic |
| Feast or bonfire night | minor | every 6th day, any town at Wary+ | a beach bonfire, music audible at 800 m | perch and listen: a skald line about him (changes with Regard); Rest +20 |
| Hunter supply convoy | major (HUNTERS) | Heat > 30 | 2-3 boats with crates between camps | scare them back (plasma in the water ahead of the bow), cut tow-lines, steal crates (nets and bolas destroyed reduce the camp's capture ability for 2 days) |
| Trapped animal | minor (HUNTERS) | near a camp | a snared deer or wolf in a hunter cage on a cart | burn the lock (plasma) and free it; HUNTERS Heat +; Regard +5 if a local animal |
| Eagle robbery | minor | while carrying a fish | a sea eagle stoops at his catch | roll or climb to keep it |
| Aurora night | minor | §9 | villagers outside watching; wildlife calm (flee ×0.6); stone circles glow (a hand-made emissive) | photo moment |

---

## 12. Interfaces, classes and hooks (implementation map)

### 12.1 New runtime classes

| Class | Type | Owns | Hooks into |
|---|---|---|---|
| `UDragonWorldStateSubsystem` | UGameInstanceSubsystem | calendar (`DayIndex`, season, moon, tide), Regard per settlement, Heat per region (HUNTERS writes it), discoveries, codex, hoard, lairs, depletion cells, event cooldowns | `ADragonSky::Tick` (day rollover, `DragonSky.cpp:288-291`); save/load (§13.7) |
| `UDragonRegistry` | UWorldSubsystem | cached pointers to Sky, Sea, Wake, FX, Scatter, Village, Places and the directors | replaces the per-call `TActorIterator` in every `Get()` (pitfall: the pawn calls them many times per frame) |
| `UDragonNeedsComponent` | ActorComponent on the pawn | Fed, Rest, Wind, injuries, `FDragonNeedMods` | replaces `TickHealth`/`Respawn` (`DragonPawn.cpp:546-576`); `Impact` (531-544) feeds injuries; flight-model caps |
| `UDragonForageComponent` | ActorComponent | snatch, plunge, pounce, snap, eat | `FlightFloor` plunge (461-483); `TickGround`; `IDragonPrey` |
| `UDragonGrabComponent` | ActorComponent | carried object, mass, attach to the feet midpoint | WebRig foot positions; `FDragonFlightModel` climb and speed muls |
| `EDragonLocomotion` + `TickClimb/TickCling/TickPerch/TickUnderwater` | in the pawn | the modes in §7 | `Tick` dispatch (341-342); `GetModeName` (1617) |
| `ADragonWildlifeDirector` | Actor (spawned in `StartPlay`) | species table, herd tokens, Tier B HISMs, Tier A pool, flocks | `DragonGameMode.cpp:70-72` pattern; `UDragonWorldSubsystem` masks |
| `ADragonAnimal` | Pawn-less Actor | Tier A agent: skeletal mesh, steering, `IDragonPrey`, `IDragonStartle`, `IDragonBlastReactor` | pool owned by the director |
| `UDragonAnimalAnimInstance` | native UAnimInstance | speed → BlendSpace, one-shot slots via `PlaySlotAnimationAsDynamicMontage` (a montage at runtime from C++, no AnimBP needed for single-slot) | — |
| `ADragonFlock` | Actor | CPU boids + HISM (birds and fish) | `M_Flock` WPO material in `CreateMasterMaterials` |
| `ADragonSettlementDirector` | Actor | schedules, villager pool, house state (smoke and lamps), Regard reactions | `ADragonVillage` plot table (`DragonVillage.cpp:58-76`) |
| `ADragonVillager` | Actor | near-tier person | the character tech from CHARACTERS/HUNTERS |
| `ADragonPlaces` | Actor | discoverables ISMs, perch points, viewpoints, lair sites | `Places.json` |
| `ADragonLair` | Actor (one per owned or candidate lair) | sockets, cache, exposure, sleep | the lair kit meshes placed by the builder |
| `ADragonHoardItem` | Actor (grabbable) | item id, mesh | `UDragonGrabComponent` |
| `UDragonEventDirector` | UWorldSubsystem | §11 | all directors |
| `ADragonPhotoMode` | Actor + camera | §14 | `SetViewTarget` pattern (`DragonPhotoDirector.cpp:738-765`) |
| `UDragonSaveGame` | USaveGame | §13.7 | `ADragonGameMode::StartPlay` (65-110), `SpawnDefaultPawnFor` (112-128) |

### 12.2 Interfaces

- **`IDragonStartle`** (animals, villagers): `void Startle(const FDragonStimulus&)`.
- **`IDragonBlastReactor`**: called from `ADragonPlasma::Explode` (`DragonPlasma.cpp:159-187`).
  - It runs a sphere overlap of radius 26 m on a new object channel `ECC_DragonReact`, which villagers, animals, braziers, snares, nets, cages and locks use.
  - Bolts must **proximity-fuse** near people: in the sub-step trace loop (`DragonPlasma.cpp:95-123`), a capsule check against `ADragonSettlementDirector::PeopleNear(seg)` detonates the bolt 6 m short.
- **`IDragonPrey`**: `CanBeTaken(MassKg)`, `OnTaken()` (returns FoodValue and FeedTime), `GetGrabPoint()`.
- **`IDragonInteractable`**: `GetPromptText()`, `HoldSeconds()`, `OnInteract()`. Saga stones, hoards, lairs, sockets and offering stones implement it.
- **To HUNTERS**: `ReportSign(Pos, ESign{Kill, Birds, Tracks, Roar, Plasma, Scorch}, Strength)`, `AddHeat(Region, Amount, Reason)`, `GetVisibilityMultipliers(Weather, Moon)`, `IsHunterNear(Pos, R)`. **From HUNTERS**: `QueryVisible(Pos, R)` for the Lookout socket, `OnCaptured` / `OnEscaped`.

### 12.3 Prompt priority queue (pitfall fix)

Replace `FString Prompt` (written at `DragonPawn.cpp:340, 678-687, 1111`) with `FDragonPrompt { Text, Key, Priority, HoldProgress, bBlocked }` collected per frame. The HUD shows the highest priority.

Priorities:

| Priority | Prompt |
|---|---|
| 100 | capture struggle |
| 80 | story |
| 60 | interact |
| 40 | perch, land |
| 20 | world edge |
| 10 | hints |

### 12.4 Input actions this doc needs

The UI doc owns EnhancedInput and remapping. The suggested defaults use the free keys from runtime map §5 and assume the debug hotkeys (T, F3, F4) are gated:

| Action | Keyboard | Pad |
|---|---|---|
| Grab / Drop / Eat | T (hold to eat) | Y (FaceButton_Top) |
| Interact (hold) | T in context (shares Grab; context decides) | Y |
| Crouch / Stalk (on foot) | C (on foot only; C is sink in flight) | L3 on foot |
| Roar / Call | 3 | D-pad up (move "face camera" to G/H only) |
| Survey (while perched) | Aim (RMB / 2) | LT |
| Photo mode | F7 | View/Select |
| Journal | Backspace (J is already burst), or the pause menu | Start, then Journal |

---

## 13. Side activities and progression

1. **Fishing log**: species and a size record (a Gaussian size per fish; record weights in the journal).
2. **Hoard**: 24 hoard items + 120 small finds. Furnishing the lairs.
3. **Sagas**: 40 stones in 8 sagas. Each completed saga reveals a hidden site and adds a legend fragment (STORY).
4. **Wind runs** (time trials without rings): 10 natural courses, each marked by a cairn at both ends. Examples:
   - a sea-arch chain;
   - a gorge to a waterfall;
   - stack to stack;
   - storm-front surfing.

   Rules:
   - the run starts when he passes the start cairn at under 30 m AGL;
   - the best time is recorded;
   - an optional ghost (a recorded `PosM` and attitude at 10 Hz, about 14 KB per minute) replays as a translucent dragon silhouette.
5. **Codex**: 18 species × 2 tiers, 9 weather/sky phenomena and 18 sites.
6. **Raven companion**: feed a raven at a kill site 3 times (leave food: drop a fish near ravens) and it follows him.
   - It flies within 60 m and perches with him.
   - It **caws when a hunter within 400 m becomes Suspicious** (an early warning, diegetic).
   - It can be sent (Roar while aiming) to land at the aimed point. The raven is a noise lure for HUNTERS (`noise(at, r=60)`).
   - It never dies: it flees and returns.
   - STORY names it.
7. **Instincts** (practice-based, no XP UI; a journal line on a rank-up):

| Instinct | Earned by | Rank effects (×3) |
|---|---|---|
| Snatch | successful talon catches 5 / 15 / 40 | assist window +15% per rank, escape chance −0.05 per rank |
| Wayfinder | viewpoints 5 / 15 / 33 | chart fog lift radius +2 km per rank |
| Soarer | 2 / 10 / 30 min in lift | lift ×1.15 per rank |
| Shadow | hunters bypassed unseen within 60 m, 5 / 20 / 60 | stalk noise −15%, cling Wind regen +5 |
| Deep breath | time under water, 2 / 10 / 30 min | Air +20 s per rank |
| Steady wings | storm flight 5 / 20 / 60 min | gust effect −15% per rank |

### 13.7 Save data (shared with STORY and HUNTERS)

`UDragonSaveGame` v1 fields:
- **Dragon**: slot meta (name, playtime, chapter, day); pawn `PosM`, heading, locomotion; needs.
- **World**: calendar and weather; Regard and floor per settlement; Heat per region; depletion cells (about 1,300 bytes); lairs (owned, sockets, cache, exposure); hoard; places found; codex bits; instincts; raven state; event cooldowns; HUNTERS blob; STORY blob.

Size is about 40 KB. Saves happen on lair sleep, every 5 real minutes (autosave ring of 3), on quit, and at story beat start. Write to `Saved/SaveGames/`. **Never** upload saves through the ntfy report path.

---

## 14. Photo mode

**`ADragonPhotoMode`**:
- **Entry**: F7 or pad Select, from flight or the ground. It pauses the world: `SetGamePaused` is already used in `SetScreen` (`DragonGameMode.cpp:140-150`). The photo actor ticks when paused.
- **Free camera**:
  - orbit or free-fly within **60 m** of the dragon;
  - collision against `HeightAt` + 1 m and `SeaAtM` + 0.3 m;
  - speed 2-20 m/s;
  - roll ±45°; FOV 10-120°.
- **Lens**: focus distance (auto-focus on the dragon's head bone), aperture f/1.4-f/22 (the cinematic DoF of `FPostProcessSettings`), exposure ±3 EV, vignette, grain, chromatic aberration 0-1.
- **Looks**: 6 LUT presets generated as 256×16 PNG strips by `Tools/WorldBake/ui_art.py`:
  - Natural, Peat Smoke (warm, low saturation), Sea Glass (teal shadows), Vellum (sepia), Iron (B&W high contrast), Northlight (aurora-boosted cool).
- **Scene**:
  - time-of-day scrub ±6 h (sky only, re-paused);
  - weather override among the 6 presets;
  - hide the dragon, hide wildlife, hide people.
- **Dragon pose** (the web rig must keep posing while paused, `CustomTimeDilation` trick): wings spread, half fold, folded, roar (jaw gape), head look at camera (the existing head aim with the target set to the camera), blink off.
- **Frames**: 4 borders built from the existing UI art (`Knot.png`, `Corner.png`, `Rule.png`); aspect masks 1:1, 4:5, 16:9, 2.39:1.
- **Capture**: `FScreenshotRequest::RequestScreenshot` with `HighResScreenshot` ×2 on PC and ×1.5 on Mac. Files go to `~/Pictures/<GameName>/` (Mac) or `Pictures\<GameName>` (Win). **No upload.**
- **Codex hook**: a photo of an unobserved species counts as observation.

---

## 15. Performance plan

**Targets**:
- **Mac mini M4 Pro**: 60 fps at the "High" preset at 1440p output with TSR at about 67% (render around 960p). That matches the current render-height logic (`DragonGameMode.cpp:448-488`, 810/1080).
- **Windows PC**: 60 fps "Epic" at 1440p on an RTX 3070-class GPU (assumed, Decision D7). 1080p 60 at "High" is the floor on a GTX 1660-class GPU.

### 15.1 Game-thread budget for the new systems (at 60 fps, measured on the M4 Pro P-core)

| System | Budget | How |
|---|---|---|
| Needs, forage, grab, traversal | 0.10 ms | scalar maths; climb uses `HeightAt` only |
| Wildlife Tier C | 0.05 ms | 64 tokens per frame round-robin |
| Wildlife Tier B steering + instance update | 0.45 ms | 10 Hz, time-sliced; `BatchUpdateInstancesTransforms` with dirty ranges only; ≤ 2,400 land + 6,000 bird/fish instances |
| Wildlife Tier A | 0.50 ms | 48 agents at 30/15/5 Hz by distance (significance buckets); URO on skeletal meshes; `VisibilityBasedAnimTickOption=OnlyTickMontagesWhenNotRendered` |
| Flocks (CPU boids) | 0.25 ms | ≤ 800 birds in the nearest colony, spatial hash with a 4 m cell |
| Settlements + villagers | 0.45 ms | schedule evaluation only on LOD-in; ≤ 24 near (30 Hz) + 160 mid (5 Hz path progress) |
| Places, lairs, events, world state | 0.10 ms | 4 Hz proximity on the spatial hash; events at 1 Hz |
| **Total new GT** | **≤ 1.9 ms** | enforced by `FDragonBudget` (a shared time slicer like `ADragonScatter::BudgetMs`); overruns defer work and are logged in `Perf:` |

**Traces.** The rule is no `SolidAtM` outside the pawn (each one is a 4.8 km multi-trace, runtime map §12). Wildlife and people use `HeightAt`, with at most 8 short (10 m) traces per frame in total for Tier A rock contact.

**Fixes this plan depends on** (they pay for the new systems):
- `UDragonRegistry` removes `TActorIterator` from `Get()`. Today it costs several per frame; it should be about 0.1-0.3 ms back.
- `AimPointM` (about 150 `SolidAtM` per frame while aiming, also for head aim at `DragonPawn.cpp:368`): march `HeightAt` first, and do one confirming trace. Expect 0.5-1.5 ms back while aiming.

### 15.2 Render budget and caps per preset

| Cap | Low | Medium | High (M4 Pro target) | Epic (PC target) | Cinematic |
|---|---|---|---|---|---|
| Tier A animals | 16 | 32 | 48 | 64 | 96 |
| Tier A range (m) | 150 | 200 | 250 | 300 | 400 |
| Tier B land instances | 600 | 1,400 | 2,400 | 3,600 | 6,000 |
| Bird/fish instances | 1,500 | 3,500 | 6,000 | 9,000 | 14,000 |
| Near villagers (full detail) | 8 | 16 | 24 | 32 | 48 |
| Mid villagers | 40 | 100 | 160 | 240 | 400 |
| Shadowed dynamic lights (village/camp) | 0 | 2 | 4 | 6 | 10 |
| Unshadowed lights within 600 m | 8 | 16 | 24 | 32 | 48 |
| Shadows on Tier B | off | < 200 m | < 400 m | < 600 m | all |
| `ADragonFX` pools | 700 shared | 700 + 300 world | 700 + 500 world | 700 + 800 world | 700 + 1,500 world |

**How the caps are met**:
- **Meshes**:
  - Tier A animals: Nanite skeletal meshes on Windows where 5.8 supports them, otherwise 4 LODs (40k / 12k / 4k / 1k triangles).
  - Tier B: VAT static meshes at about 2-4k triangles, Nanite off (WPO with Nanite is costly), `bEvaluateWorldPositionOffset` only within 600 m.
  - Birds: 120-triangle cards with WPO flap; beyond 1 km, `ADragonFX` sprite dots.
- **Textures**: 2k albedo, normal and ORM per species, packed; 1k for Tier B. Wildlife + villager texture pool about **450 MB** (High). The M4 Pro mini has at least 24 GB unified memory, which is fine; on 8 GB Windows GPUs at Epic this is the first thing to drop a mip.
- **Lights**: the near-light registry (port of the web's 7-light pool) assigns real lights to the nearest emitters. Every other flame is an emissive mesh + an `ADragonFX` glow puff + a light-pool decal (the web trick).
- **Lumen** on Mac: software Lumen at "High" (as today); hardware RT stays off on Mac. On Windows, HW Lumen at Epic if the card supports it. Thousands of fire flicker lights are never Lumen-relevant: flicker the emissive, not the light, beyond 100 m.
- **Audio**: the animal and village sound beds are **recorded** CC0 sounds (Decision D4).
  - Concurrency: 32 voices total.
  - Per-species group limit 3.
  - Colony and market beds are one looping emitter per site (not per animal), with distance-based layering (far murmur vs near detail).
  - Synthesised SFX stay for the dragon.

### 15.3 Platform notes

- **Mac (Metal, M4 Pro)**:
  - VAT reads in vertex shaders are fine on Apple GPUs;
  - avoid more than 8 per-instance custom floats (Metal argument limits on some paths; keep 4);
  - the shader-permutation growth from new materials must be prewarmed by the existing PhotoDirector waits (it waits on shader compiles);
  - no MetaHuman groom on Mac at the near tier: cards only.
- **Windows (DX12/SM6)**: Nanite skeletal and HW Lumen optional; DLSS/FSR via plugin (UI doc). PSO caching: run the `-Bench` flight once per build to record (`-BenchProfile`).
- **Verification**: extend `-Bench` legs (`DragonBench.cpp`) and `-AutoShot` (`DragonPhotoDirector.cpp:122+`) with:
  - `village_dusk` (Hearthholm 20:30, 24 near villagers, smoke, lamps);
  - `seal_colony` (Tier A 48, orca pod);
  - `bird_cliff_startle` (scripted pass, 800 boids);
  - `herd_stampede` (2 herds fleeing at 60 m);
  - `storm_lightning`;
  - `underwater`.

  Acceptance: each leg's avg frame time is ≤ the baseline + 1.5 ms on the M4 Pro at High. The `Perf:` log line gains `wild=`, `ppl=`, `inst=` counters.

---

## 16. Milestones (honest scope; every step compiles blind and is tested on the mini)

| # | Milestone | Content | Code risk | Asset dependency |
|---|---|---|---|---|
| OW0 | Foundations | `UDragonRegistry`, `UDragonWorldStateSubsystem`, calendar and seasons, `UDragonSaveGame`, locomotion enum, prompt queue, mask sampling moved into the world subsystem | low-med (pawn refactor) | none |
| OW1 | Needs v1 | Fed, Rest, Wind, injuries, Downed; flight caps; ridge lift and thermals; weather multipliers exported | med (flight parity flag) | membrane tear mask |
| OW2 | Fish first | shoals (flock HISM), gannets, plunge catch, eating, carry, eagle robbery | low | fish and bird meshes (simple; Blender-scriptable) |
| OW3 | Places | `places.py` bake (perches, viewpoints, stones, hoards, lairs, arches); lair kit; perch, cling, claim, sockets, hoard | med | lair kit (Blender script); stone and hoard props |
| OW4 | Wildlife land | herd tokens, Tier B VAT, Tier A pool, deer, seals, sheep, startle; codex | **high** | rigged animated animals (D4) |
| OW5 | Settlements | `settlements.py`, plot table, house state, schedules, Regard, offering stone | **high** | villager characters (CHARACTERS doc) |
| OW6 | Events | director + the first 8 events (stranding, wolves, capsize, salmon, bait ball, calving, fog search, bonfire) | med | wolves, bear, boats |
| OW7 | Traversal+ | climb, underwater (post-process + sea back faces), wade snap | med-high | underwater material |
| OW8 | Photo mode, raven, wind runs, instincts | | low | LUT strips, raven mesh |
| OW9 | Tide, lightning fire, reindeer crossing, aurora | | med | — |

OW0-OW3 are fully code-and-script work that can start immediately.

OW4 and OW5 are gated by real art. Without sourced animated meshes, the plan falls back to Blender-scripted low-poly stand-ins with procedural VAT gaits. Those are good at Tier B distances but below the AAA bar up close.

---

## 17. Naming notes (working labels; STORY decides)

The baked names `Vanaheim` (Norse mythology), `Odin's Rest` (a deity), `Glacier Island` and `Exile's Rock` lean on the HTTYD fan-map. Rename them in World.json via the bake, never in code.

Suggested original replacements from Old Norse and Gaelic elements:

| Baked name | Suggested name | Meaning |
|---|---|---|
| Vanaheim | **Lyngey** | heather isle |
| Odin's Rest | **Hrafnsker** | raven skerry |
| Glacier Island | **Jǫkulsey** | glacier isle |
| Exile's Rock | **Útsker** | the outer skerry |

Settlement names come from STORY. Saga-stone scripts use historical Younger Futhark and Ogham, and the carved texts are original.

---

## 18. Decisions needing the user

- **D1, Speed realism.** Keep the web speed ladder (burst 335 m/s, turbo 715 m/s) and let Wind stamina limit it? Or rescale to plausible animal speeds (cruise 22-30, burst about 55, dive about 90 m/s), which makes the 45 km world feel 4-6× bigger but crossings take 8-15 min?
  - Recommended: keep the ladder, gated by Wind; offer a "Realistic speeds" option; no fast travel.
- **D2, Seasons.** A full 24-day year in the story (winter nights as stealth chapters), or a fixed season?
- **D3, Needs default.** Off, Gentle or Natural? Recommended: Gentle.
- **D4, Art and audio sourcing.** AAA-looking animals and people cannot be generated by script. Is there a budget for Fab packs (rigged animals with animations, roughly $50-300 per pack) and recorded CC0 audio, or must everything stay free and scripted?
- **D5, Predation.** The dragon catches and eats deer, seals and sheep, never shown graphically. Is that OK with "no killing", or fish and carrion only?
- **D6, Lairs.** Up to 5 owned. Can hunters find a lair and take hoard items, which can always be recovered?
- **D7, Windows PC GPU and RAM.** Needed to set the Epic caps.
