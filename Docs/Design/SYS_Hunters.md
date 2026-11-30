# SYS_Hunters: the hunt, pursuit, capture and escape

Status: design, ready to implement. Target: UE 5.8, the `DragonFlight` runtime module, code only (no Blueprints).
Paths are relative to `Source/DragonFlight/` unless they say otherwise. Line numbers were checked against the tree at commit `64aabd5`.

Working names in this document (the faction, ranks and tool names) are **placeholders built from Old Norse / Faroese / Gaelic roots**. The story doc owns the final names. Nothing here comes from any franchise. In particular: no riders, no saddles, no named HTTYD-style hunter archetypes, no dragon cages full of other dragons (he is the only one), and no horned full-face helm.

---

## 0. Design pillars (the rules every number below serves)

1. **Alive is the whole point.** The hunters want him alive and whole. Their charter, pay and pride depend on it, and the story says why. So every tool they carry is a *holding* tool: cords, nets, clamps, chain, smoke, noise, fire-light. They never use bows or blades against him. This is fiction, not a rule bolted on: an injured catch is a failed catch to them.
2. **Nobody dies, and the player can feel the restraint.** The dragon can frighten, scatter, flatten, disarm, burn gear, sink a springald into the surf and drop a tower, but no person is ever hurt on screen (§8). Systems guarantee it: structures empty before they fall, knock-backs are clamped away from edges, and plasma never strikes flesh.
3. **Speed is double-edged.** Fast and high is safe from capture but loud and seen. Low and slow is quiet and hidden but catchable. Every tool has a speed window. A mist net tears above 140 m/s, bolas need him under about 60 m/s to lead him, and a springald needs him under 90 m/s and within 350 m. The player always has an out (climb, burst, roll), and it always has a cost (noise, heat, a lit beacon).
4. **Threat comes from his needs, not from ambushes in empty sky.** He has to come down to eat, drink, rest, heal, follow the story and explore. The hunters learn where he does those things (§4.4, the *habit map*) and wait there.
5. **Telegraph everything; nothing is random.** A capture attack always sounds and reads before it lands: the whirr of a bola, the clack of a springald winch, the horn call, the net-man's wind-up. Capture is an *outcome of an encounter you could have read*. It is never a die roll.
6. **Captured is a chapter, not a game over.** Capture starts a playable break-out of 3-8 minutes (§7). It can always be completed, never deletes progress, and changes the world afterwards.

---

## 1. The faction (working name: **the Hald**)

ON *hald* means "hold, custody, keeping". The Hald is a chartered hunting fellowship: Norse-Gael in make-up, part fowler, part whaler, part fur-trapper. They are not an army. They are professionals who have caught everything else that lives on these isles, and they intend to catch him. Their methods are taken from real North Atlantic practice, scaled up:

- **cliff-fowling** (Faroe, St Kilda): long-handled swing nets, ropework on cliffs;
- **mist nets** strung across flyways;
- **boat drives** that herd sea animals into a fjord with noise and a crescent of boats;
- **hound packs** and **tracking** (Gaelic *gille*, a hunting servant);
- **beacon chains** (*varða*, cairn and beacon) across islands.

Silhouette and dress (concept direction for the people doc; readable at 300 m first, detailed at 3 m second):
- oiled undyed wool, seal-skin and walrus-hide outer layers;
- rope-wound forearms (rope is their trade, so it is worn);
- quilted coats, with iron only where it pays: rings on a collar yoke and a riveted cap;
- spectacle-guard or open helms (historical), plus hoods and fur;
- a **role colour** in one dyed element (sash, hood lining or pennon) so the player can read a squad's make-up from the air: netter ochre, slinger madder red, smoke crew soot-black with a white hand-print, horn-men woad blue, Huntmaster undyed white fleece.

The person-level detail bar (layered leather, studs, stitched seams, worn edges) is the people/art doc's job. This doc only fixes **gear and silhouette per role** (table §2).

### Organisation tiers (deployed by story Act and by Heat, §4)

| Tier | In-world | Who appears | First seen (suggested, story doc decides) |
|---|---|---|---|
| T0 | Rumour | Farmers and fishers who look up, point and run. Villagers can report him (runner on foot, or a beacon). | Act I |
| T1 | Local snarers | Fowlers with poles, snare fields, a lone tracker and hound, tethered lure animals. | Act I-II |
| T2 | Hald camps | Squads (*sveit*, 6-10 people): trackers, slingers, netters, a horn-man; watchtowers; beacons manned. | Act II |
| T3 | The sea hunt | Netships with springalds, clamp boats, the **drive** tactic, mist nets across narrows, smoke crews. | Act III |
| T4 | The great hunt | Huntmasters (4 named lieutenants, §5.4), chain teams with winches, the fortified seat, the full beacon network. | Act III-IV |

The cap is `MaxTier = min(StoryTier, HeatTier)`. Story unlocks what *exists*, and Heat decides how much of it is *out looking for him right now*.

---

## 2. Roles and gear

Ranges are metres and speeds m/s, in the game's metre space (`DragonUnits`). **Window** is the dragon speed band in which the tool can connect. "Counter" lists his non-lethal answers.

| Role (working name) | Per squad | Gear | Range | Window | Behaviour | Counter |
|---|---|---|---|---|---|---|
| **Tracker** (*gille*) | 1-2 | staff, horn, sometimes a hound | sees spoor at 25 m | — | Follows spoor (§3.5), kneels to read tracks, points the squad. Low attention to the sky. | Swim (breaks spoor), rock, rain, fly. |
| **Hound** (*rakki*) | 0-3 | — | scent 400 m downwind, 60 m upwind | ground | Runs his scent trail; **bays** when within 40 m, a noise event that marks his position for every hunter within 300 m. Holds him at bay and never bites. | Roar (flees 30 s), downwash (scatters), thrown fish (distracted 20 s), water. |
| **Slinger** (*slyngvir*) | 2-4 | bolas (2 cords plus weights; 3 carried), and a torsion bola-launcher on towers or boats | hand 55 m; launcher 250 m | hand: dragon <25 m/s and AGL <20 m; launcher <60 m/s | The pin. Whirls 0.8 s (audible from 120 m), then throws with lead. Global stagger 0.55 s between throws. Never throws while he is already snared (see §6.1, "no chain-lock"). | Barrel roll (shifts 20-34 m), plasma the bola in flight, climb, speed. |
| **Netter** (*nótmaðr*) | 2-3 | weighted throw-net, 9 m spread, 2 carried | 14 m cast | grounded or hovering AGL <6 m | Closes under cover, upwind of his nose if possible, and casts when he is busy (eating, drinking, sleeping, stuck in another net). | Breath-burn (§8.3), downwash (blows a laid net away before it is cast), tail sweep. |
| **Clamp-man** (*festarmaðr*) | 0-2 (T3+) | short spear with a **barbless clamp head** (sprung jaws that bite a wing-spar or ankle over the scales and never pierce), chain or rope tether | hand 35 m; boat or tower launcher 200 m | <35 m/s | Fixes a **tether** to an anchor: a stake, tree, boat, winch or chain team (§6.2). | Plasma the anchor or winch, strain (rope only), bite the line (grounded). |
| **Chain team** | 4 men per line (T4) | a bight of iron chain, rope, gloves | — | while tethered | Hauls on a clamp line and shortens the tether 1.5 m/s when he isn't straining. Chants a 2-beat haul (the rhythm is the struggle cue in §7.1). | Scatter the team (downwash, roar, tail sweep); a scattered team drops the line, and it is then trailing, not anchored. |
| **Smoke crew** (*reykmenn*) | 0-2 (T3+) | clay pots of smouldering **henbane** and bog-myrtle (henbane is historically attested in Norse finds), and a censer on a pole | throw 35 m; censer cloud 10 m | ground, or hovering | Places smoke **upwind of him** so it drifts on the real wind (`ADragonSky::GetWind`). The pot bursts into a 10 m cloud lasting 25 s that drifts and spreads 0.3 m/s. Fills **Drowse** (§6.4). | Downwash blows it away. Fly out. Rain halves cloud life. Plasma on a pot ignites the cloud: a 1-second bright flash that clears it. |
| **Horn-man** (*lúðrsveinn*) | 1 | long birch-bark horn (*lur*) | heard 1.5 km (800 m in rain or storm) | — | Relays state as **horn calls** (§3.7): his squad acts faster and other squads converge. Runs to light a beacon on "rise". | Get to him first (knock down = silent 45 s); roar drowns a call; fly beyond 1.5 km. |
| **Fowler** (*fleygmaðr*) | T1 | 6 m swing-net on a pole (the Faroese *fleyg*, scaled up) | 6 m | <18 m/s, within 6 m (cliff edges, perches) | Waits flat on cliff ledges where he perches. The pole-net sweep is a single snare hit. | Perch elsewhere; land facing out; tail sweep. |
| **Watch** (tower sentry) | 1-2 per tower | lantern, horn, sometimes a bola-launcher | sight per §3 (+20% for height) | — | Never leaves the post (web rule: a man >2.2 m above ground stays). Lights the beacon or sounds the horn. | Snuff the lantern (downwash), drop the tower once empty (§8.4). |
| **Springald crew** | 3 on a netship or tower | torsion engine throwing an 18 m weighted net, or a clamp line | 350 m (net), 200 m (clamp) | net <90 m/s; clamp <35 m/s | Cranks 6 s (clack audible 400 m), traverses 0.6 rad/s, fires at the predicted intercept, reloads 14 s. | Plasma the engine (it breaks; crew flee first, §8.4), roll, speed, use the ship's mast as cover. |
| **Huntmaster** (T4, named) | 1 | per character (§5.4) | — | — | Runs the encounter director with a personal tactic bias, and *learns* from his escapes. | Out-think; there is no boss bar. |

Ships (`ADragonHuntShip`, §10):
- **clamp boat**: a 6-oar boat, 4 crew, a bow clamp-launcher;
- **netship**: a knarr-class hull, 12 crew, 1 springald, 1 chain winch, a 22 m mast and a woollen sail.

Ships are kinematic on `ADragonSea::SurfaceM`, at 4-7 m/s rowing or 6-11 m/s under sail. They can be crippled (sail burnt, oars dropped, springald smashed, rudder shot). They **never sink with anyone aboard** (§8.4).

Static traps (`ADragonHuntTrap`, one class, a `Kind` enum):

| Trap | Footprint | Trigger | Effect | Tell (what an observant player reads) |
|---|---|---|---|---|
| **Snare field** | 30-60 m patch, 12-30 ground snares | foot inside while grounded | legs bound (Bind +20 per leg, max 2); no leap take-off; walk ×0.4 | straight stake lines; trampled ring; often a lure animal |
| **Pit net** | 10 m, covered | step on it | drops him 3.5 m into a net; Bind +40; grounded-bound | odd flat turf patch; a fresh spoil heap nearby |
| **Mist net** | across a narrows, 40-260 m wide, 30-80 m tall | flying through it | `Bind = 20 + 0.35·v` if v ≤ 140 m/s; **tears harmlessly above 140 m/s** (loud: a heat event) | poles or stakes on both cliffs; gulls avoid that gap; visible in sense mode; nearly invisible at dusk and night |
| **Lure** | tethered sheep, goat or seal-calf, or a fish pile | he lands within 25 m | (nothing on its own) the hunters in the hide wake to Alert 0.6 | a lone tethered animal, a hide 40-80 m downwind |
| **Decoy fire** | a false beacon or hearth | he investigates it | ambush squad | a fire with no hall, no smoke trail to a settlement |

---

## 3. Perception

There is one model for every hunter, hound and beacon keeper. It starts from the web game's maths (proven, readable), corrected and extended for the UE world. It is **custom code, not `AIPerception`**: there is no AIModule in `DragonFlight.Build.cs:10-15`, and the term needs light, cover and silhouette, which AIPerception does not model.

### 3.1 The per-frame dragon sample (computed once, shared by all observers)

`FDragonStealthSample` is built once per frame in `UDragonHuntSubsystem::Tick` from the pawn's public getters (`DragonPawn.h`: `GetPosM`, `GetAGL`, `GetSpeedMS`, `IsGrounded`, `IsSwimming`, `GetFlight`) and the web rig (`GetWingAmp`, `GetDownstroke`, `GetGlide`). Each field and its source:

- **`Size`**: 1.3 flying with wings out, 0.9 hovering, 0.55 on the ground, 0.35 crouched (a new pawn input), 0.25 swimming (head only).
- **`Motion`**: on the ground `0.45 + 0.55·clamp(WalkSpeed/RUN_SPEED)`; in the air `0.85 + 0.15·SpeedRatio`.
- **`NoiseR` (m), loudest of**:

  | Source | Radius |
  |---|---|
  | wingbeat | `40 + 160·WingAmp·(1-Glide)` (a hover or hard climb reaches ~200 m) |
  | burst | 300 m |
  | turbo (wind roar) | 900 m |
  | gait | 0 below 3 m/s; 7 m trotting; 34 m running |
  | splash on landing in water | 150 m |
  | plasma shot (mouth) | 1,500 m |
  | plasma impact | 2,500 m (also a lure, §3.6) |
  | roar | 1,800 m |
  | mist net tearing | 600 m |

  Rain multiplies every radius by `1 - 0.4·Rain`; storm wind by ×0.6.
- **`Silhouette`**: §3.3.
- **`Light`**: the light on *him*, from the light registry (§3.4).
- **`Wet`** (0..1): new, from `TickWaterFlight` (`DragonPawn.cpp:1164`). Used to douse beacons and for scent (§3.5).

### 3.2 Sight per observer (10 Hz in the near tier, staggered; §9)

```
d      = |H - D|                      // flat-weighted 3D distance (m)
reach  = (air ? 420 : 340) · RoleSight · TowerBonus(1.2) · Difficulty
range  = reach · (0.12 + 0.88·AmbientLight(H→D)) · Haze
         Haze = Fog?0.45 : 1 - 0.15·Overcast - 0.35·Rain   (ADragonSky weather state: Fog, Rain fields, DragonSky.h:37-38)
near   = pow(1 - (d-10)/(range-10), air ? 1 : 1.4)     clamp 0..1
fov    = 1 inside ±49° (±63° if suspicious), 0.35→0 tapering to ±70° (±87°)
elev   = above 0.5 rad elevation a calm man's gain drops linearly to ×0.5 (air) / ×0.3 (ground) at 1.2 rad
         (the sky is a stealth lane, until someone is looking for him: suspicious or alert ignore this)
       within 5 m: fov = max(fov, 0.5)  ("he hears it breathe")
trans  = LOS transmission (§3.3), 0..1
dazzle = night && observer in own firelight > 0.55 && target light < 0.3 ? 0.4 : 1
seen   = Silhouette · fov · near · Size · Motion · trans · dazzle · elev
heard  = d < NoiseR ? 0.5·(1 - d/NoiseR) : 0       (direction only: puts the POI within ±15% of d)
vis    = (1.7·seen + heard·(los ? 1 : 0.6)) · Attention[act]
aware += vis · 1.35 · dt          (RATE)
aware -= 0.13 · dt (×0.6 while alert) when vis < 0.12   (FORGET)
```

The attention table is the web one: sleep 0, eat .32, sit .4, chat .38, work .42, tend .5, stoop .3, haul .55, walk .65, patrol .85, guard or roused 1.0. On top of it:
- Trackers get ×0.6 to sky attention and ×1.5 to ground.
- Watch on a tower gets ×1.2.
- Horn-men get ×0.9.

**Fixed from the web version:** bola accuracy uses the thrower's own `vis` (the web hard-codes 0.8 at `main.js:1536`).

### 3.3 Silhouette and line of sight (the UE upgrade)

The dragon is near-black (albedo about 0.05). What gives him away is **contrast with what is behind him from the observer's eye**, not light on him alone.

```
BG    = background luminance along the ray H→D, extended 2 km past D:
        - ray ends in sky (above terrain at every sample): SkyLum(elevation, SunElevation, Overcast)
              day clear: 0.85 near the horizon, 0.6 at zenith; overcast 0.7 flat;
              dusk: 0.3 (west) / 0.12 (east); night: 0.02, or 0.08 within 25° of the moon,
              0.15 under aurora, 1.0 during a lightning flash (0.3 s)
        - ray ends on terrain / sea: GroundLum(mask): snow/ice 0.8, sand 0.45, grass 0.25,
              rock 0.18, forest 0.08, sea 0.10 (0.35 in a sun-glitter lane) × daylight
DLum  = 0.05 · LightOnDragon + 0.6·PlasmaGlow (mouth glow while charging, after a shot: 2 s)
Silhouette = clamp( |BG - DLum| / max(BG, 0.08) , 0.05, 1 )
```

Results the player can learn:
- black against snow at noon: very exposed;
- against a clear sky at noon: exposed, unless directly up-sun (a ×0.3 dazzle inside 12° of the sun);
- low over a dark sea at dusk: almost invisible;
- a lightning flash: everyone within range sees him for 0.3 s;
- across the moon: a perfect silhouette;
- breathing fire at night: lit up.

The background classification uses the **same heightfield march** as LOS, so it costs nothing extra.

**LOS** (cost model and constants from `hunters.js:561-595`; the HeightAt and ForestAt paths are new code):
- March from H to D in 5 m steps (6-48 steps), on `UDragonWorldSubsystem::HeightAt` (`DragonWorldSubsystem.cpp:161-173`, bilinear CPU, no traces).
  - Terrain blocks with 0.4 m tolerance, or 1.6 m within the last 4 m.
  - Forest cover from `ADragonScatter::ForestAt` (`DragonScatter.h:84`) gives `trans *= exp(-c·k·seg)`: k = 0.06 below 2.6 m, 0.12 in the crowns, canopy top `5+13c`.
  - Undergrowth at the target gives ×(1-0.5c) when AGL < 2.6.
- **Buildings**: one `LineTraceSingleByChannel(ECC_Visibility)` from the eye to the chest, **only** for near-tier observers, **only** when the heightfield says clear, **only** within 400 m of a village plot (from the plot table, §10.8).
- LOS is re-cast every 0.25 s (near tier), 0.5 s (mid tier), never (far: heightfield-only at 1 Hz).
- **Never** call the pawn's `SolidAtM`: it is a 4.8 km multi-trace (pitfall: `DragonPawn.cpp:1308-1337`).
- **Rocks**: scatter rocks collide only near the camera, so they are invisible to far-away AI. `ADragonScatter` is deterministic, so expose `float RockCoverAt(x,y)` (from the same mask sampling, not from instances) and treat it like forest with k = 0.2 below 4 m.

### 3.4 Light (the stealth resource)

`UDragonLightSubsystem` (a WorldSubsystem) is a registry of **gameplay lights**: braziers (r 60 m), campfires (20 m), door torches (15 m), hand torches (14 m), lanterns (10 m), beacons (lit: 400 m), forges (95 m).

- `AmbientLight(p) = DayLight(SunElevation) · CloudDim + max over lights (1 - d/r)·intensity`, with moonlight 0.04.
- Lights register a position, radius, a `bLit` flag and a `Snuffable` kind. Real UE point lights are **pooled**: the 8 nearest lit emitters within 300 m of the camera get a real `UPointLightComponent`, and the rest are glow sprites from `ADragonFX` (a separate pool, see §9.4).
- **Snuffing**:
  - downwash within 14 m (hover, AGL < 18 m) snuffs torches and lanterns at once and braziers after 1.2 s;
  - a tail sweep tips a brazier;
  - rain (Rain > 0.6) puts out unsheltered torches over 60-180 s;
  - a snuffed light is noticed by anyone within 30 m (a suspicious POI);
  - patrols relight braziers on their loop.
- **Plasma lights things.** A bolt within 6 m of an unlit brazier, beacon or haystack *ignites* it. This is the deliberate trade-off: fire is his weapon and also his betrayer.

### 3.5 Scent and spoor (ground pursuit)

`FSpoorTrail` is a ring buffer of 2,048 points kept by `UDragonHuntSubsystem`.

**Laying spoor**
- Grounded, he lays a point every 4 m: `{Pos, TimeGame, Kind (track|scent|both), Strength}`.
- Flying, he lays nothing, except landings, take-offs and touch-and-goes (a strong "pad" point).
- **Track lifetime** by ground mask (the scatter masks: ice, firn, moorland and so on):

  | Ground | Track lifetime |
  |---|---|
  | snow / firn | 6 game-hours |
  | mud / moorland | 3 h |
  | sand | 2 h (wiped by the tide below 1 m) |
  | grass | 1 h |
  | rock / ice | none |
  | water | none |

  Rain divides lifetimes by 3.
- **Scent**: strength 1.0, half-life 1.5 game-hours, ×3 decay in rain. A wet dragon (Wet > 0.5) lays at ×0.4.
- Footprint decals (cosmetic) are pooled at 256 near the camera.

**Using spoor**
- **Trackers** read a track point within 25 m with chance `0.9·freshness`, then turn to the next by direction plus the spacing heuristic. A gap over 60 m (he flew) makes them search a 150 m ring for the take-off or landing point, then report "lost, went up" (heat +0.1) and mark his last landing on the habit map.
- **Hounds** follow scent if `Strength·exp(-age/τ) > 0.05` and they are within the scent cone `DownwindCone(wind, 400 m)`. Upwind they only find it within 60 m. The wind comes from `ADragonSky::GetWind()`.
- **His own nose** (sense mode, §11): he smells people upwind out to 500 m and hounds out to 700 m. The model is symmetric, so the player learns to approach from downwind.

### 3.6 Noise events (lures and alarms)

`UDragonHuntSubsystem::Noise(FVector PosM, float RadiusM, ENoiseKind, float Jitter)`.

**What it does**
- Every observer in radius sets suspicious with a POI jittered by `Jitter·d` (8% default).
- Sleepers react at half radius, waking 1.5-6 s later.

**Sources**
- plasma impacts: wired from `ADragonPlasma::Explode`, `DragonPlasma.cpp:159`;
- roar;
- a tearing mist net;
- hounds baying;
- falling trees and tower collapses;
- flushed bird flocks (from the wildlife doc);
- splash landings.

**The "throw a rock" distraction:** a plasma bolt into a cliff 200 m away pulls a camp's attention there. Cost: Heat +0.2 and a reason for the camp to search.

### 3.7 Horn language (diegetic, systemic, readable)

Horn calls are the hunters' radio and the player's best intelligence. Each call is a synthesised lur tone (sawtooth plus a formant filter in `DragonSfx`, so there is no asset pipeline), subtitled on the HUD as "Horn, NW: SIGHTED".

| Call | Pattern | Meaning | Effect |
|---|---|---|---|
| Sighted | one long (2.5 s) | alert | All squads within 1.5 km: suspicious, POI = caller's estimate (±10% d). |
| Converge | two short | to me | Squads within 1.5 km join the encounter (director, §5). |
| Down | three short | he is grounded or bound | Netters and chain teams sprint; ships close. |
| Away | long-short-long | he escaped | Stand down to Search for 60 s; Heat +0.3. |
| Rise | rising glide | light the beacon | The nearest keeper runs to the beacon (it takes him `dist/4.5` s plus 6 s to light it). |

Being heard: 1.5 km, 0.8 km in rain or storm (a call is heard if within that radius **and** the receiver isn't asleep; sleepers within 400 m wake).

### 3.8 Beacon relay (inter-island alarm)

- **Graph**: about 14 beacon sites (from `Data/World/Hunt.json`, §10.9). Edges join beacons < 9 km apart with a clear heightfield line between their tops (precomputed at load, about 90 marches).
- **Lit beacon**: a 400 m light, a 2 km smoke column by day and a glow by night. It also shows on the player's chart and compass once that beacon is *discovered*.
- **Relay**: each neighbour's keeper notices after `Delay = 30 s + 20 s·rand` (×2.5 at night if dozing, `Owl` keepers ×1). Chance to notice: 1.0 clear, 0.5 overcast, 0.2 fog. Tinder lights with chance 1 - 0.5·Rain.
- **A lit island**: Heat +1.5 (cap 5) for 20 game-minutes. Sentries double, torches are lit, ships are crewed, squads are deployed (§4).
- **Counters**:
  1. Reach the next beacon before the relay: knock the pyre down (tail sweep), blow it apart (downwash 4 s), or **douse it**. Skim the sea (Wet → 1), then hover over the pyre for 2 s.
  2. Take out the horn-man before "Rise".
  3. Plasma does the opposite: it *lights* an unlit pyre.
- The network is a puzzle the player can learn and **pre-emptively break**. Story missions can rely on it ("cut the beacon line before the drive").

---

## 4. Heat and notoriety

There are three time-scales, so the world remembers without nagging.

### 4.1 Alert (per encounter, seconds)
The web model: the island alarm lasts 14 s after the last sighting while anyone is alert. It is held by the encounter director (§5).

### 4.2 Island Heat `H[i]` ∈ [0, 5] (minutes to hours), one value per island (33 from World.json)

| Event | ΔH (island where it happened) |
|---|---|
| Glimpsed by anyone (≤1 per 60 s per island) | +0.3 |
| Confirmed Alert ("Sighted" horn) | +1.0 |
| Plasma heard (noise event, ≤1 per 30 s) | +0.2 |
| Gear destroyed (net, cart, boat sail) | +0.4 each, ≤1.2 per minute |
| Tower or springald destroyed | +1.0 |
| Livestock taken (from the survival doc) | +0.7, and the owning village's sympathy falls |
| Beacon lit (relay) | +1.5 per island reached |
| Escaped captivity here | +2.0, and Renown +10 |
| Decay | −0.35 per game-hour unseen on that island; ×2 at night when he's elsewhere; floor 0 |
| Story goodwill (villagers who shelter him) | −0.5 one-off; reporting suppressed at that village |

Heat tiers (the integer part):

| H | Name | What changes |
|---|---|---|
| 0 | Quiet | routine schedules (§5.1) |
| 1 | Talk | watches' sky attention ×1.3; fowlers out on known perches |
| 2 | Watch | night torches on every patrol; towers fully manned; beacons manned; snare fields laid on his top 3 habit cells (§4.4) |
| 3 | Hunt | trackers plus hounds work his freshest spoor; clamp boats patrol the coast; squads out by day |
| 4 | Drive | netships at sea; mist nets across the 2 nearest narrows on his habit flyways; smoke crews; the drive tactic is available |
| 5 | Great Hunt | Huntmaster in person (if unlocked); chain teams; all beacons lit on alert |

### 4.3 Renown `R` (global, 0..100)
This is the long arc. It raises the **Hald's tier budget** (how many squads exist world-wide) and the **counter-learning** (§4.5).
- Sources: story beats, escapes, spectacular sightings (turbo over a town = +3).
- It never decays, but story choices can reduce it ("the Hald loses men to desertion after the storm"; story doc).

### 4.4 Habit map (the hunters learn *where* he lives)

A 250 m grid over the playable ±24 km (192², 36 KB of floats).

**Scoring**
- **Landing** +1.0, **eating** +1.5, **sleeping** +3, **long perch** +0.5, **drinking** +0.5.
- Decays 10% per game-day.
- Hunters only "know" cells where an observer, a tracker or a villager report saw him: the update is gated by whether *anyone* witnessed it, or tracks were read there later.

**Use**
- At Heat ≥ 2, the top cells (by island) get **snare fields, lure animals and hides**.
- At Heat ≥ 4, mist nets go across the narrows that his flight log crosses most. A second 1 km grid of flyway crossings records his low passes (AGL < 80 m), witnessed only.

The player experiences *being learnt*: "they've staked my fishing rock". Changing habits pays.

### 4.5 Counter-learning (light nemesis, faction-level, honest scope)

The game keeps 6 counters in the save:
- escapes by barrel roll;
- escapes by plasma on the anchor;
- nets burnt;
- times he snuffed lights;
- beacons doused;
- approaches from the sea vs land.

When a counter passes a threshold (3, 6, 10), the Hald adapts, with one **visible** change each time:
1. **Rolls**: slingers lead his roll (their aim spreads across the roll axis, so 1 bola in 3 is thrown at the roll exit).
2. **Anchors**: switch to buried anchors with iron plates, which need 2 plasma hits.
3. **Burnt nets**: wet nets, which burn 2× slower.
4. **Snuffed lights**: lights move into lantern cages that downwash cannot snuff (only the tail sweep or plasma).
5. **Doused beacons**: pyres are roofed, so they are immune to dousing and must be torn down.
6. **Approach side**: watches face the sea or the land more.

A toast states each adaptation once: "The Hald have learned: nets are soaked now."

---

## 5. AI behaviour

### 5.1 Individual brain (per hunter)

There is one finite-state machine. Activities are an enum that drives animation (§9.3).

```
          ┌─────────── Routine (schedule: sleep/eat/work/haul/patrol/guard/tend) ───────────┐
          │                                  aware≥0.3                                      │
          ▼                                                                                 │
     Suspicious ──lost>1.8s & POI>4m──► Investigate (walk ×1.2 to where it WAS, ≤25 s) ──► Search (±1.5 rad, 4-7 s) ──► Routine
          │ aware≥1 & sees                                                                   ▲
          ▼                                                                                 │
        Alert ──► (joins Encounter; role behaviour from the director, §5.2) ──► Regroup ────┘ (14 s no sight, or "Away" horn)
          │
          ├──► Knocked (downwash/tail/blast-shove/fear-faint: 8-45 s; wakes aware 0.5 into a 6 s Search)
          ├──► Fleeing (fear: morale<0, or structure on fire: run 40-80 m away from the threat, then Regroup)
          └──► Bayed/Held (hounds only)
```

- **Routine** is the web game's schedule, kept as-is: night 22:00-05:30, meals at 06:00 / 12:00 / 18:30, crew and watch and patrol roles, 18% "owls" who stay up late, torches at night. It runs on **smart spots** (`FHuntSpot`: seat, work, pile, bed, post, fire; authored in Hunt.json) rather than UE SmartObjects, which avoids the plugin and its editor-asset config.
- **Turning rates**: calm 2.2 rad/s, alert 8 rad/s.
- **Morale** ∈ [-1, 1]: base 0.6 (Huntmaster nearby +0.3).
  - Losses: roar within 60 m −0.6; knocked down −0.3; squad-mate fled −0.15; structure burning nearby −0.2; dragon within 10 m and facing −0.25/s.
  - Recovery: +0.08/s out of contact.
  - Below 0: flees.
  - Hounds use the same model with a lower base (0.3); the roar sends them off at once.
- **Movement without a navmesh**: §9.5.

### 5.2 Encounter director (squad tactics)

`UDragonHuntEncounter` (a UObject; `UDragonHuntSubsystem` keeps up to 3 active).

**Lifecycle**
- **Created** on the first "Sighted" horn or alert.
- **Members**: every alert hunter within 1.5 km, plus squads that answer "Converge".
- **Stages**, re-evaluated every 0.5 s against the dragon's state:

| Stage | Entered when | Tactics (role → assigned behaviour) |
|---|---|---|
| **Shadow** | he is high (AGL > 150 m) or fast (> 90 m/s) | Nobody throws. The horn sounds "Sighted"; trackers note his heading; the beacon keeper goes to "Rise" if Heat ≥ 2. Ships turn to his projected landfall. (They can't catch a fast dragon, so they get ahead of him.) |
| **Herd** | he is low and moving at sea or along a coast, Heat ≥ 4, ≥ 2 boats | **The drive.** Boats form a crescent 300-500 m off his flank at 60° spacing, horns and drums (noise radius 400 m), closing at 6 m/s. A **cost field** pushes him toward the mapped narrows with a mist net or a netship. Fly over the crescent (climb) and the drive fails; break a boat (plasma the sail) and the crescent gaps. |
| **Pin** | AGL < 40 m and speed < 60 m/s within range | Slingers spread on a 40-80 m ring, choosing angles **away from his facing** (sample 12 slots, score = rear-ness 0.6 + cover 0.3 + distance-to-ideal 0.1). Volleys are staggered 0.55 s apart. **Priority throw on take-off attempt** (TakeOff detection, `DragonPawn.cpp:745`). Springalds and towers fire if their window is valid. |
| **Close** | grounded (any Bind), or Bind ≥ 40 airborne | Netters approach upwind under cover (tagged by ForestAt) to 14 m and cast when his head turns away or he is busy (eating, biting a line, struggling). Smoke crew places pots upwind so `wind·25 s` carries the cloud over him. Clamp-men go for wing-spars from behind. |
| **Bind** | ≥ 1 anchored tether, or Bind ≥ 70 | Chain teams take the clamp lines (each line: 4 men, a 6 m spread along the rope). The horn sounds "Down". Everyone not on a line keeps 20-40 m off and re-arms (keeping a 360° ring so he can't run in one free direction). |
| **Secure** | Bind ≥ 100 and capture conditions met (§7.1) | The last struggle, then captivity. |
| **Fallback** | morale collapse (≥ 50% fled or knocked), or he is > 1.5 km and unseen for 14 s | The horn sounds "Away"; Regroup; the island stays at Heat 4+ for 10 minutes. |

**Rules that keep it fair and fun**
- At most **2 projectiles in the air at him** at once.
- No throw within 0.55 s of another.
- **No restraint hit while a fresh snare is < 1.0 s old** (no chain-lock).
- **Mercy window**: after any restraint is shed, 2.0 s of grace with no new throws.
- **Never more than 3 tethers** at once.
- **Difficulty** scales throw cadence, accuracy, Bind gain and perception reach (§12).

### 5.3 Ships and towers

- **Ships** are their own encounter members with a role per mount. Movement: a waypoint path on sea cells (water mask A > 0.5 and depth > 3 m, using the heightmap) with a turning radius of 25 m (faering) or 60 m (knarr).
- A **burnt sail** drops the ship to oar speed (×0.5). A **smashed springald** removes that mount. Both are reversible by the next day (rebuilt; environmental storytelling).
- **Towers** have one fixed post and lantern, a bola-launcher at T2+ and a springald at T4+.

### 5.4 Huntmasters (T4, 4 named lieutenants; names by the story doc)

Each is a director bias plus a signature tool. This is **data, not code** (`FHuntmasterProfile`):

1. **The Fowler**:
   - prefers mist nets and cliff ambushes;
   - +40% habit-map weighting;
   - perches covered by fowlers;
   - weakness: open sea.
2. **The Drover**:
   - runs drives with 4-6 boats;
   - drums and horns;
   - herds toward a netship;
   - weakness: altitude (climb out).
3. **The Smoke-wife** (*reyk-kona*):
   - smoke crews ×2 with wind-reading;
   - lures with food;
   - weakness: a dry downwash, or storms.
4. **The Chainwright**:
   - clamp lines and winch-boats;
   - buried anchors;
   - patient;
   - weakness: anchors exposed to plasma; teams scatter to a roar.

A Huntmaster is never fought: he is out-flown, out-thought, made a fool of, or (story) persuaded. When present he raises morale by +0.3 and directs (+20% tactic speed). He shows on the map as a banner once scouted.

---

## 6. When he is hit: restraint physics

`UDragonRestraintComponent` (on the pawn) owns all **restraints**: `FRestraint {Kind, Attach (WingL|WingR|Neck|Legs|Tail|Body), Integrity 0..1, Weight, bTether, AnchorId, Length, Strain, Age}`.

### 6.1 Bind
```
Bind = clamp( Σ restraint.BindValue · restraint.Integrity , 0, 100 )
```

| Restraint | BindValue | Attach | Auto-sheds |
|---|---|---|---|
| Bola (hand or launcher) | 18 | random wing (60%) / legs (40%) | 8 s if not tethered (falls off) |
| Fowler pole-net | 22 | head plus one wing | 6 s |
| Throw-net | 30 | body plus both wings (grounded) | never |
| Springald net | 45 | both wings | never |
| Clamp line | 15 (+tether) | a wing-spar or ankle | never |
| Snare (ground) | 20 | legs | never |
| Pit net | 40 | body | never |
| Mist net | 20 + 0.35 v | both wings | never |

Each hit also calls the existing `FDragonFlightModel::Snare(Seconds)` (`DragonFlightModel.cpp:331-337`) with 2.5 s (bola) or 4 s (nets), so the established feel (×0.55 airspeed, rolls cleared, mode Level) is kept for the first moment. The new per-wing model then carries the sustained effect.

### 6.2 Flight effects (wired into `FDragonFlightModel::Update`)

**New input**: `FDragonFlightInput::Restraint`, of type `FDragonRestraintInput {float WingL, WingR; float LegBind; bool bTether; FVector AnchorM; float TetherLen; float Drowse;}`, filled by the restraint component each frame.

```
liftL = 1 - 0.8·WingL ; liftR = 1 - 0.8·WingR ; Lift = (liftL+liftR)/2 ; Asym = liftR - liftL
```

1. **Vertical**, step 8 (beside the existing snare block at `DragonFlightModel.cpp:205-209`):
   - Climb cap: `ClimbVel ≤ CLIMB_RATE_CAP · max(0, (Lift-0.5)·2)`.
   - Forced descent if `Lift < 0.5`: `ClimbVel → -24·(0.5-Lift)/0.5`. It is capped at **24 m/s, below `SAFE_CLOSING` 26** (`DragonPawn.cpp:54`), **so a bound dragon is never hurt by the ground it is dragged to.** This matches the web game's deliberate `SNARE_SINK == SAFE_CLOSING` design.
2. **Speed**: `Airspeed → min(Airspeed, 32 + 90·Lift)` at rate `SNARE_DRAG` 2.2.
3. **Yaw and roll**, step 6 (beside `DragonFlightModel.cpp:94-106`):
   - `YawRate += Asym · 0.45 rad/s`: he spirals toward the bound wing.
   - Roll target `+= Asym · 0.5 rad`.
   - Steer authority ×(0.35 + 0.65·Lift).
4. **Gates**:
   - burst disabled at Bind ≥ 40;
   - barrel roll disabled at Bind ≥ 35 (`StartRoll` gate at `DragonFlightModel.cpp:277`, extended);
   - knife edge disabled if any wing > 0.3;
   - zoom and dive manoeuvres refused while `Lift < 0.7`.
5. **Tether** (the pawn side, after `Flight.Update`, in `TickFlight` / `TickGround`):
   - If `|P - A| > Len`: project P back onto the sphere, remove the outward velocity component, and turn it into **tangential swing** (he arcs around the anchor: a pendulum feel and a visible rope).
   - `Strain += max(0, outwardPull)·dt`, where `outwardPull` is the speed he tries to carry outward.
   - A rope **parts at Strain 120** (about 2 s of burst-strength pull; burst is disabled at Bind ≥ 40, so rope breaking is only possible at low Bind, which is the intended reward for reacting quickly).
   - **Chain never parts**: only a broken anchor, a scattered team or a bitten clamp frees him.
   - A chain team **reels in** 1.5 m/s while `outwardPull < 2`.
   - A boat anchor drags: the boat is pulled at `0.4·his speed` while he pulls. Downwash on that boat's crew makes them drop the line.
6. **Ground effects**:
   - legs bound: `WALK_SPEED`/`RUN_SPEED` ×0.4, no leap take-off (`TakeOff(true)` refused with a prompt);
   - a body net: no take-off at all, walk ×0.25;
   - prompts use the blocked style ("Can't take off: netted. Hold FIRE close to burn it.").
7. **Rig** (`FDragonWebRigInput`, `DragonWebRigComponent.h:13-30`): new fields `WingBindL/R` (lerp the wings toward the fold pose; wingbeat amplitude ×Lift) and `bMuzzled` (jaw clamp; the gape on fire is suppressed). The fold pose already exists in `DragonWebRigData.inl`. Nets and cords are drawn as an **attached skinned net mesh** (a deformable plane with 4×4 bone-free morph on wings) at first, or as simple rope splines (`USplineMeshComponent`, segment pool 64) for tethers. `CableComponent` is a plugin that isn't enabled, so the cords use spline mesh.

### 6.3 Shedding restraints

| Action | Where | Effect |
|---|---|---|
| **Wrench** (alternate turn input past ±0.55) | flight | Existing mechanic (`SNARE_SHAKE` 0.62 s per crossing). Extended: each crossing also takes −0.12 Integrity off the **weakest bola/pole-net**. |
| **Barrel roll** | flight, Bind < 35 | Sheds all bolas at once; dodges incoming (shift 20-34 m > `HIT_R` 6.2). |
| **Bite** (hold Interact, aim at a line) | ground | 1.2 s per bola, rope or snare; 3.0 s per clamp; not a net. |
| **Breath-burn** (hold FIRE with no target / aim down) | ground | Burns every net and rope within 4 m in 1.5 s; costs 2 plasma shots. Wet nets (counter-learned) take 3 s. Never usable while muzzled. |
| **Plasma** | anywhere | Hits on anchors, winches, stakes, springalds or net piles destroy them (§8). |
| **Strain** (burst away) | tethered, rope only | Strain 120 parts the rope. |
| **Downwash / roar / tail sweep** | — | Scatter a chain team: the line drops to trailing (weight 30 kg; Bind stays until bitten off). |

### 6.4 Drowse (smoke)

- `Drowse` ∈ [0, 100]: +12/s inside a smoke cloud (×0.5 at its edge), −8/s outside.
- **Effects**:
  - Vigour regen ×(1 - Drowse/100);
  - wingbeat amplitude ×(1 - 0.4·Drowse/100);
  - camera: a gentle vignette and DOF from 40; desaturation from 70;
  - **no input lag by default** (accessibility toggle "drowse sway" off by default; when on, 0-80 ms of steering smoothing).
- At 100 he "fades": wings sag (Lift 0.4, a forced descent at the safe cap), and on the ground he is **slumped** for 6 s (helpless unless he mashes Wrench to rally: each press −6).

### 6.5 Vigour (replaces Health)

`Health` (`DragonPawn.cpp:546-552`) is renamed `Vigour`, 0..100. It means **exhaustion, never wounds**.
- **Drains**:
  - terrain and sea impacts (the existing `Impact` curve, `DragonPawn.cpp:531-544`);
  - scraping;
  - **each new restraint**: −6;
  - **straining a tether**: −4/s;
  - **burst while Bind > 0**: −3/s;
  - Drowse as above.
- **Regen**: 7/s after 6 s without drain (existing); ×0 while Bind > 0; ×2 when resting at the lair or asleep.
- At **Vigour 0**:
  - **with hunters within 60 m**: the capture check (§7.1) runs at Bind ≥ 60 instead of 100;
  - **with no hunters**: he "lies down". A 3 s fade, then he wakes where he lies, 2 game-hours later, at Vigour 40. This replaces the silent `Respawn()` teleport (`DragonPawn.cpp:554-576`), which also removes up to 1,150 traces in one frame. If he is in the sea, he drifts or swims to the nearest shore (the existing spiral search, run over **4 frames** on `WS->HeightAt`, not `SolidAtM`).

---

## 7. Capture → captivity → escape

### 7.1 The capture condition (never random)
All of these must hold for 1.5 s:
1. `Bind ≥ 100` (≥ 60 at Vigour 0);
2. grounded, **or** in the water within 40 m of a hunt ship;
3. **at least 3 un-knocked hunters within 25 m** (chain-team members count).

Without people there, nobody can take him: he lies bound and works free over time (Bind auto-decays 2/s when nobody is within 60 m).

### 7.2 The last struggle (a 6 s set piece, no menu)
- Letterbox (0.4 s in), with the camera low and tight. Men's haul chant on a 2-beat (synthesised drum, 0.9 s period).
- **3 pulses**: press Wrench on the "heave" beat, ±150 ms window (**accessibility: hold instead of time**, 1.2 s holds). Each success: −15 Bind and the men stagger.
- Bind < 85 at the end: he **throws them off** (all within 25 m knocked 4-6 m away from him, clamped away from edges), Bind −25 more, and 2 s of mercy. Then play resumes with a tense escape.
- Otherwise: **captured**. A fade to black with sound continuing: chains, the chant, the horn's three shorts.

### 7.3 Where he wakes (`ADragonHoldSite`, authored in Hunt.json)

The site depends on where he was taken:

| Taken… | Hold site | Break-out shape |
|---|---|---|
| on land, away from camps | **Haul-sled** on a track, drawn by 6 oxen (wildlife, unharmed), 8 escorts | Rock the cage at the ford (wrench rhythm ×4) to tip it into the river; or wait for night (time skip with a prompt) and slip the strap. |
| at sea | **Ship-cage** on a netship's deck, under sail to the seat | Wait for the third big wave (sea swell from `ADragonSea::SurfaceM`, telegraphed); throw his weight to the low side; the cage slides; break the lock with a muzzle-free plasma shot; dive overboard (swimming breaks pursuit; ships can't follow into shallows). |
| near a camp | **Pit-cage** in the camp | The full 4-step stealth version below. |
| story beat (Act III, once) | The Hald's seat (authored, story doc) | A bespoke sequence. |

The full version, at the pit-cage (each step 30-90 s):
1. **Wake.** Muzzled (`bMuzzled`: plasma at 0), wings strapped (`WingBindL/R = 1`), Vigour 30, Drowse 60 and falling. The camera sits at the bars and the HUD shows *nothing* but a prompt. Silence, then camp sounds.
2. **Muzzle.** Rub against a bar edge: hold Interact plus alternate turns (6 crossings) while the guard isn't looking. Each guard has a sight cone from §3, the cage's slats add `trans 0.5`, and the camp's routine runs. Being seen means the guard bangs the bars (Drowse +20) and walks off. Muzzle off: 1 plasma charge returns per 6 s.
3. **Cage.** Plasma the **hinge pin** (a weak point that glows in sense mode) or the lock: 2 hits. It is loud (noise 2,500 m), so it is better done when the guard is on the far side of the yard or at the meal bell. The door drops.
4. **Slip out.** Wings still strapped, so no flight. Grounded stealth across the yard: the full perception model, light registry, snuffable braziers (wings strapped means **tail sweep** only, no downwash) and smell-the-wind. Find the **strap-breaker**: any brazier (burn the strap, 2 s, lights him up) or a marked sharp rock edge outside the palisade (4 s, quiet). Then **take-off**, and a short chase out: towers have bola-launchers, beacons go "Rise", Heat 5 on that island for 10 game-minutes.

**Fail-forward**:
- seen during the slip-out with Bind 0 and wings strapped: a re-pin attempt (squad Close stage);
- if re-caught: back in the same cage with +1 guard and the strap-breaker brazier moved;
- **after 2 failures**, the guard on watch is an "owl" who has been up too long and dozes (attention ×0.3), a soft assist the player won't see as a handout;
- the game never soft-locks. A hard cap: after 4 failures, a storm comes and lightning breaks the palisade (a story-flavoured bail-out).

### 7.4 Consequences (the world changes; progress is never lost)
- **Time**: 6-14 game-hours pass (the sky clock advances; the weather may change).
- **Heat**: the island goes to 5; Renown +10; counter-learning ticks.
- **Gear**: whatever he carried (if the story doc gives him carried objects) is in the camp's **store tent**, a marked optional retrieval. Nothing is lost permanently.
- **Story**: the story doc can hook `OnCaptured(Site)` / `OnEscaped(Site, Method)` for unique beats (e.g. a sympathetic villager leaves the gate unbarred on the second capture).
- **Save**: an autosave on escape. The save holds Heat, the habit map, counters and Renown (save system doc; the struct is in §10.10).

---

## 8. How he beats the Hald, non-lethally

### 8.1 What plasma does to people: never touch them
**Proposed rule (needs the user's OK; see the questions at the end):**
- The bolt's sub-stepped trace (`DragonPlasma.cpp:95-123`) gets a **mercy fuse**. If the next segment would pass within 3 m of a person or hound (queried from the hunt subsystem's spatial hash, which is cheap, with no physics), the bolt **air-bursts early, 4 m short**.
- The burst is a concussive flash with no flame or scorch decal (`PlasmaBlast(..., bAir=true)` already exists, `DragonPlasma.cpp:166`).
- People within 10 m are **Knocked** (12-30 s, flat on their backs, then a groggy get-up animation), within 25 m **staggered** (morale −0.4). Hats, helms and spears fly; nobody burns.
- Plasma on gear, structures, boats and the ground is unchanged and explodes normally.

### 8.2 Movement-based (his body is the tool)
| Ability | Input | Effect | Cost / tell |
|---|---|---|---|
| **Downwash** | hover, AGL < 18 m (existing state) | Radius 14 m: knock down; 30 m: stagger. Snuffs torches; blows away smoke (clears clouds in 3 s) and laid-out nets (a net pile becomes "scattered", unusable for 60 s). Douses pyres when Wet. | Visible and loud (wingbeat noise to 200 m); hover = low and slow = in the bola window. |
| **Low pass** | burst at AGL < 12 m | Wake turbulence within 18 m of the flight line: knock down; hats fly; nets and tents flap off. | Heat +0.3; very loud. |
| **Tail sweep** | grounded, new key (e.g. N) | 6 m arc behind him: knock down, tip braziers, scatter piles, break stakes. | 1.4 s cooldown. |
| **Roar** | new key (e.g. Y), 20 s cooldown | Within 60 m, fear: morale −0.6 (hounds flee 30 s; most men drop what they carry and back off 20-40 m). Noise 1,800 m. | Everybody knows where he is. |
| **Pounce-and-loom** | grounded, close to one man | Plants himself over a fallen man, roars in his face: **faints** (Knocked 45 s), hilarious and humane. | Locks him in place 1.5 s. |

### 8.3 Plasma on things (every hunt object implements `IDragonBlastReactor`)

| Target | Hits | Result |
|---|---|---|
| Net pile, rope coil, stake line | 1 | Burns 20 s; the pile is gone (restocked next day). |
| Snare field | 1 per 15 m | Snares sprung and charred (readable from above as a dark patch). |
| Bola launcher, springald | 2 | Crew **flee first** (warned by the first hit: they bail in 1.5 s); the second hit smashes it into a physics debris burst. |
| Clamp anchor stake, winch | 1 (2 if buried) | Line freed. |
| Cage (holding wildlife: lures, seals, a bear) | 1 on the lock | Opens; the animal bolts (the wildlife doc gives these reactions). |
| Tower | 3 | First hit: lantern out, tower **on fire**, watch climbs down (3-5 s, uninterruptible). Further hits, once it is **empty**: it collapses. If still occupied, extra hits just add fire; it never falls with anyone on it. |
| Boat sail or oars | 1 sail, 1 per oar bank | Sail burns (speed ×0.5); ship drifts; crew douse. |
| Hull | — | **Never sinks** a crewed ship. Hull hits scorch only. Beached and empty boats can burn to the waterline (environmental). |
| Beacon pyre | 1 | *Lights it* (bad for him). |
| Village house (non-hunt) | — | Scorch only (the existing behaviour). The villagers doc owns any reaction. Houses never burn down. |

### 8.4 Safety invariants (enforced in code, asserted in development builds)
- `ADragonHuntStructure::CanCollapse()` returns false unless `Occupants.Num() == 0`.
- Knock-back direction is projected away from any heightfield drop > 2.2 m within 6 m (the same test as the web game's ledge refusal, `hunters.js:653-668`). If there is no safe direction, the knock-back distance is 0 and he just sits down.
- People in water: the hunt AI never pathfinds into water deeper than 0.8 m. A knock-back into water is clamped to the shoreline.
- Ships cannot sink with crew; crew never jump overboard.
- No blood, no burning people, no limp bodies: Knocked plays a *get-up* animation, always.

### 8.5 Stealth (the best non-lethal answer)
- The full perception model above, plus:
  - **Crouch / creep** on the ground (new): Size 0.35, gait noise 0, speed 2 m/s;
  - **Wing-cloak** perch: still on a cliff at night; motion 0.45 → a rock;
  - **Sense mode** (§11) shows wind, scent, spoor, nets and awareness.
- **Snuffing** lights turns a camp's night into his cover.
- **Distraction**: plasma into a far cliff (noise lure); flush birds (wildlife doc) on the far side; free a lure animal and the hounds chase it.

---

## 9. Performance budget

The target is the Mac mini M4 Pro at the High preset, with the existing adaptive 40-60 fps pacer (`DragonGameMode.cpp:265-305`). Hunt game-thread cost ≤ **1.8 ms** at 60 fps in a full camp encounter, ≤ **0.5 ms** in open-world flight.

### 9.1 Representation tiers (significance, recomputed at 4 Hz)
`Score = (Engaged ? 1000 : 0) + RoleWeight · 1e4 / max(d², 100) · (OnScreen ? 1.5 : 1) + (Alert ? 200 : 0)`, then sort and assign up to the caps.

| Tier | Distance (default) | Cap | Representation | Brain rate | LOS | Anim |
|---|---|---|---|---|---|---|
| **A** | < 200 m or engaged | 24 | `ADragonHunter` full skeletal (LOD 0-1), shadows | 10 Hz perception, 30 Hz movement | 4 Hz, + buildings trace | full rate |
| **B** | 200-800 m | 48 | same actor, LOD 2-3, `bEnableUpdateRateOptimizations` (URO) | 4 Hz | 2 Hz, heightfield only | 10-15 Hz via URO |
| **C** | 0.8-2.5 km | 160 | **no actor**: one `UHierarchicalInstancedStaticMeshComponent` per role with 3 baked poses (stand, walk mid-stride, sit) | 1 Hz | 1 Hz heightfield | none (pose swap) |
| **D** | > 2.5 km | ∞ (records) | none | schedule only: island-level abstract (who's where by the hour), Heat, beacons | — | — |

- A person at 1 km is about 3 px tall at 1440p and 70° FOV, so tier C costs almost nothing.
- **Promotion and demotion** are hysteretic (±15%) and pooled: ≤ 2 actor spawns per frame from a pool of 72 pre-spawned hidden actors.
- **Hounds**: the same tiers; caps A 8 / B 12.
- **Ships**: always actors when < 6 km (cap 10); beyond that, records.

### 9.2 Counts (world budget)
- Hunter records: ≤ 450 world-wide (about 50 in the seat, 8 camps × 20, towers, ships and patrols). Hounds: ≤ 40.
- Simultaneously simulated in detail (A+B): ≤ 72.
- Projectiles: a pool of 32 (bolas, nets, clamps, pots), simulated in the subsystem as plain structs and drawn as ISM instances. Hit tests are **geometric against the dragon** (he has no collision body, `DragonPawn.cpp` root is a SceneComponent): sphere 3.6 m on the body plus two wing capsules from `WebRig` wingtip positions (radius 1.5 m), and a 6.2 m bola cord sweep (web `HIT_R`). Swept in 7 m steps.
- Spoor points: 2,048 ring buffer; decals 256.
- Gameplay lights: ≤ 600 registered; 8 real point lights near the camera.

### 9.3 Animation
- Hunters use a **native `UAnimInstance` subclass** (`UDragonHunterAnim`, C++ only) with a small state blend: locomotion `UBlendSpace1D` (idle/walk/run, created by the commandlet with `UBlendSpaceFactoryNew`) plus up to 2 layered one-shot sequences through `Montage_Play` on a default slot.
  - **Caveat:** montage slots need an AnimGraph. Ship v1 with `UAnimSingleNodeInstance` per state (locomotion BS, or a single sequence with 0.2 s inertialisation via `PlayAnimation` swaps), and add a commandlet-generated AnimBlueprint later if blending reads badly.
- **Clip list** (~42): idle×3, walk, run, sprint, crouch-walk, look-up/scan, point-and-shout, horn blow, bola whirl and throw, net carry, net cast, clamp throw, rope haul (loop), brace, crank springald (loop), smoke-pot throw, censer walk, kneel-and-read-tracks, hound-handler hold, knocked-back fall, lie dazed (loop), get up ×2, faint, flee run, cower, stagger ×2, sit / eat / sleep / work ×6 (camp), carry crate, climb ladder down, beacon light, douse fire, row (seated loop), stand on deck sway.
- **Hound**: 14 clips (trot, gallop, sniff-track, bay, hold-bay, flee, idle, sit, lie).
- Sourcing is the people/art doc's problem; this list is the contract.

### 9.4 FX and audio
- **Do not** share `ADragonFX::MaxPuffs = 700` (`DragonFX.h:89`). Add an `ADragonFX` pool **channel**: hunt smoke and campfires get their own 300-puff budget, so plasma and spray stay crisp.
- Smoke clouds are a few big soft puffs plus a gameplay sphere list (not per-particle gameplay).
- **Audio**: new `DragonSfx::` one-shots (lur horn, bola whirr, net whoosh, chain rattle, springald clack and thunk, hound bay, haul chant drum), **all synthesised** in the existing pipeline (`DragonSfx.cpp`). Max 12 concurrent hunt voices with distance priority.

### 9.5 Movement without a navmesh (the 45 km world has none; `AIModule` / `NavigationSystem` are not linked)
- **Ground following**: `WS->HeightAt` each step (cheap). Within 30 m of a village plot, one downward `LineTraceSingle` (WorldStatic) for decks, stilts and stairs; tier A only.
- **Local steering**: 8 candidate headings scored by goal alignment, slope (refuse > 0.7 rise/run, and ledges > 2.2 m within 2.5 m), water (lake/sea masks), building circles (from the plot table and the Hunt.json structure footprints), other hunters (separation 1.2 m), and forest density (speed ×(1 - 0.4c)).
- **Global**: on demand, A* on a 16 m grid in a 2 × 2 km window around the start, time-sliced at **0.25 ms per frame** with ≤ 4 queued requests. Paths are cached by (from cell, to cell). Camp routines use **precomputed flow fields** baked at load for each camp (to fires, beds, gate, piles; 256 × 256 at 4 m).
- **Rocks**: use `RockCoverAt` (§3.3) as a soft obstacle.

### 9.6 Why not Mass (yet)
- MassEntity / MassAI / MassCrowd / ZoneGraph are plugins configured largely through editor data assets and traits, which breaks the code-only pipeline. Debugging it blind from a Mac that can't run UE is costly.
- ≤ 450 records in plain arrays of structs (cache-friendly SoA for position, state, aware and role) with time-slicing fits the budget.
- **Revisit** Mass if a later market town needs over 1,500 ambient people.
- UE's `SignificanceManager` plugin is likewise unnecessary: the score function in §9.1 is 20 lines.

### 9.7 Per-frame budget breakdown (full encounter, 72 detailed, 160 far)

| Item | GT ms |
|---|---|
| Dragon sample | 0.02 |
| Perception A (24 × 10 Hz, staggered) + B (48 × 4 Hz) + C (160 × 1 Hz) | 0.45 |
| LOS marches (≈60/s heightfield + 24 building traces/s) | 0.15 |
| Movement and steering (72 × 30 Hz / 15 Hz) + A* slice | 0.45 |
| Director(s) | 0.05 |
| Projectiles (≤32) | 0.05 |
| Restraint plus tether | 0.03 |
| Light registry queries | 0.05 |
| Spoor | 0.03 |
| Significance (4 Hz) | 0.05 |
| HUD markers (≤24) | 0.1 (render thread / canvas) |
| **Total** | **≈ 1.4 ms** (headroom to 1.8) |

Skeletal mesh render: 72 meshes of about 30k triangles at LOD 0 down to 2k at LOD 3. Nanite skinned meshes (experimental in 5.5+) are an option once the art arrives; they are not a baseline.

---

## 10. Code plan: classes, files, hooks

All new files go in `Source/DragonFlight/{Public,Private}/`. Every helper sits in an anonymous namespace (unity builds are off, `DragonFlight.Build.cs:9`). **Build.cs needs no new modules for v1** (Engine, UMG, Niagara and ProceduralMeshComponent already cover it). Add `"AnimGraphRuntime"` only if a generated AnimBP is adopted later.

| # | Class | Files | Purpose |
|---|---|---|---|
| 1 | `DragonHuntTypes` (enums and structs) | `Public/DragonHuntTypes.h` | `EHuntRole`, `EHuntState`, `EHuntAct`, `ERestraintKind`, `ERestraintAttach`, `ENoiseKind`, `EHornCall`, `FHuntSpot`, `FRestraint`, `FDragonRestraintInput`, `FDragonStealthSample`, `FHuntmasterProfile`, `FHuntSave`. |
| 2 | `DragonPerception` (free functions) | `Public/DragonPerception.h`, `Private/DragonPerception.cpp` | `MakeStealthSample(const ADragonPawn&)`, `SightGain(...)`, `MarchLOS(WS, Scatter, From, To, OutTrans, OutBgLum)`, `SkyLum`, `GroundLum`. Pure maths, so it is unit-testable (§13). |
| 3 | `UDragonLightSubsystem` (UWorldSubsystem) | `Public/DragonLightSubsystem.h`, `.cpp` | Gameplay light registry (§3.4), point-light pool of 8, glow sprites through the `ADragonFX` hunt channel, `Snuff`/`Relight`, `AmbientAt(p)`. |
| 4 | `UDragonHuntSubsystem` (UTickableWorldSubsystem) | `Public/DragonHuntSubsystem.h`, `Private/DragonHuntSubsystem.cpp` + `DragonHuntBrain.cpp` + `DragonHuntMove.cpp` + `DragonHuntSpoor.cpp` | Owns the hunter records (SoA), schedules, brains, tiers and pool, spatial hash (32 m cells), noise, horns, beacons, Heat, habit map, counters, projectiles, spoor, encounters, and loading `Hunt.json`. `SetTickableWhenPaused(false)`. Exposes `Noise`, `QueryPeopleNear`, `GetHeat(island)`, `GetThreats()` (for the HUD), `GetAwarenessMarkers()`. |
| 5 | `UDragonHuntEncounter` (UObject) | `Public/DragonHuntEncounter.h`, `.cpp` | The director in §5.2: stages, slot assignment, throw scheduler (stagger, cap, mercy), drive cost field. |
| 6 | `ADragonHunter` (AActor, **not** ACharacter) | `Public/DragonHunter.h`, `.cpp` | Visual body for tier A/B: `USkeletalMeshComponent` (blocks Visibility, so it occludes LOS but not bolts, because of the mercy fuse), carried prop `UStaticMeshComponent`, hand-torch light hook, optional `UTextRenderComponent` off. No CharacterMovement (cost). Pooled; reads its record each frame. |
| 7 | `UDragonHunterAnim` (UAnimInstance) | `Public/DragonHunterAnim.h`, `.cpp` | Native: `Act`, `Speed`, `LookYawPitch`, `OneShot`. Clip table by role; `PlayAnimation` swaps. |
| 8 | `ADragonHound` | `Public/DragonHound.h`, `.cpp` | As 6, quadruped; same record system (role Hound). |
| 9 | `ADragonHuntStructure` (base) and subclasses `ADragonWatchtower`, `ADragonBeacon`, `ADragonSpringald`, `ADragonHuntCage`, `ADragonHoldSite` | `Public/DragonHuntStructure.h`, `Private/DragonHuntStructure.cpp` (+ one .cpp per subclass) | Occupancy, fire state, `IDragonBlastReactor`, collapse (only when empty), registers its lights. Meshes from `/Game/World/Hunt/…` (cooked, since it is under `/Game/World`, `DefaultGame.ini:15-18`). |
| 10 | `ADragonHuntShip` | `Public/DragonHuntShip.h`, `.cpp` | Kinematic hull on `ADragonSea::SurfaceM`, sail state, mounts (springald, clamp launcher, winch), crew slots (records riding the deck). |
| 11 | `ADragonHuntTrap` | `Public/DragonHuntTrap.h`, `.cpp` | Snare field / pit net / mist net / lure / decoy fire; tests against `GetPosM()` geometrically each frame (cheap AABB first). |
| 12 | `IDragonBlastReactor` (UInterface) | `Public/DragonBlastReactor.h` | `OnPlasma(AtCm, Radius)`, `OnDownwash(AtCm, Radius, Strength)`, `OnRoar(AtCm, Radius)`, `OnTailSweep(...)`. |
| 13 | `UDragonRestraintComponent` (UActorComponent on the pawn) | `Public/DragonRestraintComponent.h`, `.cpp` | Restraints, Bind, Drowse, tethers (spline-mesh rope pool), shedding, capture check, last struggle; outputs `FDragonRestraintInput`. |
| 14 | `UDragonCaptivity` (UObject on the subsystem) | `Public/DragonCaptivity.h`, `.cpp` | Capture → fade → place at a hold site → stepwise escape state machine (§7.3), fail-forward, consequences, story hooks (`OnCaptured`/`OnEscaped` multicast delegates). |
| 15 | HUD additions | `Private/DragonHUDHunt.cpp` (new file, still `ADragonHUD` methods declared in `DragonHUD.h`) | `DrawThreats`, `DrawAwareness`, `DrawBind`, `DrawHeat`, `DrawHornSubs`, `DrawCaptivity`, plus map pins (§11). |

### Hooks into existing code (cited)
- **`ADragonGameMode::StartPlay`** (`DragonGameMode.cpp:65-110`): world subsystems auto-create; only spawn the always-present props there: `UDragonHuntSubsystem::Get(this)->SpawnStaticSites()` (towers, beacons, traps, ships from Hunt.json), in the pattern of the Vents / SurfSpray spawn at lines 70-72. Skip with `-NoHunt` (and when `-AutoShot` / `-Bench` say so).
- **`ADragonPawn::Tick`** (`DragonPawn.cpp:329-395`): just before `if (bGrounded) TickGround … else TickFlight` (lines 340-342) add `if (Captive) { TickCaptive(Dt, In); … return-ish }` and `Restraint->Tick(…)`, which fills `FlightInput.Restraint`. After movement, apply the tether projection. Pass `WingBindL/R` and `bMuzzled` into `FDragonWebRigInput` (built at lines 353-372).
- **`ADragonPawn::TickFlight`** (`DragonPawn.cpp:397+`): copy `Restraint->GetInput()` into `FI.Restraint`.
- **`FDragonFlightModel`** (`DragonFlightModel.h:81-200`, `.cpp:94-106, 205-209, 277, 331-337`): add the `Restraint` field to `FDragonFlightInput`; add the per-wing lift, yaw-bias and gate code beside the existing snare blocks. **Keep parity**: with zero restraint the update is bit-identical (unit check, §13).
- **`ADragonPawn::TickHealth` / `Respawn`** (`DragonPawn.cpp:546-576`): Health → Vigour; replace `Respawn()` with `Collapse()` (§6.5), spread over frames; keep `Impact` (531-544) and add `ApplyHuntHit(const FHuntHit&)` beside it.
- **`ADragonPawn::TakeOff`** (`:745`) and **`CheckLanding`** (`:648`): refuse a leap with leg or body restraint; notify the hunt subsystem of take-off attempts (priority throws) and landings (habit map).
- **`ADragonPawn::TickWaterFlight`** (`:1164`): expose `Wet01` and the downwash centre/strength (it already computes downwash for the water at ~1224); forward downwash to `IDragonBlastReactor::OnDownwash` via the subsystem's spatial hash (people, lights, smoke, nets).
- **`ADragonPlasma::Tick`** (`DragonPlasma.cpp:74-123`): before each sub-step trace, `HuntSubsystem->SegmentNearPeople(At, Next, 3 m)` → mercy fuse air-burst; `HuntSubsystem->SegmentHitsProjectile(...)` → shoot down bolas and nets.
- **`ADragonPlasma::Explode`** (`:159-187`): after the physics impulse loop, `HuntSubsystem->Noise(AtCm/M, 2500, Plasma)` and `HuntSubsystem->Blast(AtCm, BlastRadiusM)`, which dispatches `IDragonBlastReactor::OnPlasma` on structures, traps, ships and lights from its own registry (no new collision channel needed).
- **`ADragonSky`** (`DragonSky.h:111-126`): reads `IsNight`, `GetSunElevation`, the weather state (Fog, Rain), `GetWind`. Story beats that freeze time should also freeze `bAutoWeather` (existing pitfall). Lightning: add an `OnLightning` multicast for the 0.3 s reveal.
- **`ADragonScatter`** (`DragonScatter.h:84`): uses `ForestAt`; add a public `RockCoverAt`. Both are callable at 1-10 Hz.
- **`ADragonVillage::BeginPlay`** (`DragonVillage.cpp:58-76`): keep a `TArray<FVillagePlot>{Pos, Yaw, Radius, Island, Kind}` table (now discarded) for building LOS, steering obstacles and villager reporting.
- **`ADragonFX`** (`DragonFX.h:24-42, 89`): add a `Channel` to the puff struct with per-channel caps.
- **`DragonSfx`** (`Private/DragonSfx.cpp`): new synthesised voices (§9.4).
- **`ADragonPlayerController`** key routing (`DragonGameMode.cpp:366-384`) and pawn `GatherInput` (`DragonPawn.cpp:233-324`): new keys must avoid the used list. Suggested: **Interact / Bite = Enter or pad Y**, **Tail sweep = N**, **Roar = Y**, **Sense = 3 / pad L3-hold**, **Crouch = Backspace or C-hold on the ground** (C is "sink" in flight only). The input doc may move these to EnhancedInput.
- **`ADragonPhotoDirector::PlanShots`** (`DragonPhotoDirector.cpp:122+`): shots `hunt_camp_day`, `hunt_camp_night`, `hunt_alert`, `hunt_bola`, `hunt_net_ground`, `hunt_springald`, `hunt_capture`, `hunt_cage_wake`, `hunt_hud_threats`.
- **`DragonBench.cpp`**: a `HuntCamp` leg (hover over a camp of 40 at T4) records the hunt GT ms.

### 10.9 Data: `Data/World/Hunt.json`
- **Generated** by `Tools/WorldBake/hunt_sites.py`, run after `biomes.py`:
  - camps on flat sites (≤ 1.6 m variation over r 60 m), 2-8 km from home;
  - towers on headlands with view-shed scoring;
  - beacons on summits with clear lines to their neighbours;
  - narrows (sea channels 40-260 m wide between cliffs > 30 m) for mist nets;
  - ship lanes;
  - hold sites;
  - smart spots per camp.
- **Hand-tunable** (committed).
- **Copied** to `Content/WorldData` by `CopyRuntimeData`. Its file list is fixed (`DragonArchipelagoBuilder.cpp:93-97`), so add `Hunt.json` there.
- Add `Data/World/Hunt.json` (already in the hashed `Data/World`) and `Data/HuntKit` to the `Install.ps1:129-138` rebuild hash.
- **Structure meshes** come from `Tools/HuntKit/build_kit.py` (Blender, the same approach as `VillageKit`) and are imported by a new `ImportHuntKit` beside `ImportVillage` (`DragonArchipelagoBuilder.cpp:1734-1790`) into `/Game/World/Hunt`. Add a `-HuntOnly` commandlet flag (`BuildArchipelagoCommandlet.cpp:15-24`).

### 10.10 Save
`FHuntSave`:
- `Heat[33]`;
- `Renown`;
- `HabitMap` (192² half-floats, 72 KB, or RLE);
- `Flyways`;
- `Counters[6]`;
- `BeaconsLit`, `BeaconsDiscovered` (bitsets);
- destroyed-structure timers;
- camps scouted;
- Huntmasters met;
- capture count.

This goes into the save-system doc's `USaveGame`.

---

## 11. HUD, map and sense mode (hunt-specific; the HUD doc owns the style)

These are drawn on the existing Canvas HUD for now (`DragonHUD.cpp:275-407`, `DrawFlight`), in a new `DragonHUDHunt.cpp`.

- **Awareness markers**:
  - over each hunter within 480 m, up to 24 (projected from `GetAwarenessMarkers()`);
  - a small **knot-ring** that fills clockwise with `aware` (pale → amber at 0.3 → red at 1);
  - a pulse during investigate and search; a quick "snap" ring when alert;
  - hidden when that hunter's LOS to the camera is blocked and he is calm.
- **Vision fans**: ground decals (30 m, 24 max) only in **sense mode**, or while grounded at Heat ≥ 2. Pale, amber or red as in the web game.
- **Threat indicators**: one per incoming projectile, ≤ 6. These are arrowheads on a ring 140 px from the reticle, coloured by type (bola red, net ochre, clamp iron-grey, smoke green-grey). Each carries a **time-to-impact arc**, which fills in and flashes under 0.4 s. Paired with the audio whirr and clack. Off-screen launchers (a springald cranking) show as a chevron at the screen edge while cranking.
- **Bind meter**: rope segments wound around the reticle ring (0-100, 10 segments, each one a cord). Each restraint shows as a glyph at its attach point on a tiny **dragon silhouette** in the lower right (wing L/R, legs, neck), with its integrity draining as he wrenches. The tether is shown as a line with a strain colour.
- **Vigour**: replaces the health bar; the same position; "spent" styling at < 20.
- **Drowse**: a soft vignette; no bar unless > 30.
- **Heat**: a horn glyph with 5 notches next to the island name (top left, `DragonHUD.cpp:~300-326`), and a "HUNTED" eyebrow at H ≥ 3.
- **Horn subtitles**: low left: "Horn — north-west, close: SIGHTED". A bearing and a distance band (close < 400 m / near < 1 km / far).
- **Prompts**: the existing single `Prompt` string (`DragonPawn.cpp:340`) is last-writer-wins, so add a priority (hunt prompts like "Netted: hold FIRE to burn" are priority 2, above landing hints). Blocked style per the web game's design notes.
- **Sense mode** (hold):
  - world desaturates;
  - wind shown as drifting motes;
  - scent trails of people and hounds as faint ribbons (upwind only, ≤ 500 m);
  - spoor (his own tracks, so he knows what he's leaving);
  - nets, snares and mist nets outlined;
  - vision fans;
  - the cage hinge weak point.
  - Costs: none, but he can't fly fast while sensing (speed cap 40 m/s), so it is a ground and low-hover tool.
- **Chart** (`DrawMap`, `DragonHUD.cpp:629-770`, using the existing `ToScreen` lambda at 669):
  - **scouted** camps (banner pin);
  - towers;
  - beacons (unlit / lit, with relay lines once two linked beacons are discovered);
  - Heat as an island tint (5 steps);
  - mist-net narrows once seen;
  - Huntmaster banner;
  - "store tent" retrieval pin after capture;
  - legend entries for each.
- **Captivity HUD**: everything hidden except prompts and a breath-slow vignette; the escape step is shown as a single objective line ("Work the muzzle loose") with the guard's awareness ring.

---

## 12. Difficulty and accessibility

| Setting | Gentle | Standard | Relentless |
|---|---|---|---|
| Perception reach | ×0.75 | ×1 | ×1.2 |
| Awareness RATE | 1.0 | 1.35 | 1.7 |
| Throw cadence (stagger) | 0.9 s | 0.55 s | 0.4 s |
| Max projectiles at him | 1 | 2 | 3 |
| Bind gain | ×0.7 | ×1 | ×1.25 |
| Mercy window | 3 s | 2 s | 1.2 s |
| Heat decay | ×1.5 | ×1 | ×0.7 |
| Counter-learning | off | on | on, thresholds ×0.6 |

Accessibility:
- struggle QTEs as holds;
- drowse sway off by default;
- threat indicators always on (can be enlarged);
- horn subtitles on by default;
- a colour-blind palette for the awareness rings (shape + fill, not colour alone).

---

## 13. Verification (the dev Mac can't run UE: everything is blind until the mini or PC)

1. **`-HuntSelfTest`** (a headless log): runs `DragonPerception` on 40 canned cases and logs a table (`[HuntTest] case=snow_noon_air_300m vis=… expect≥…`). A Python reference `Tools/hunt_reference.py` computes the same table, so this Mac can check the maths before the mini compiles. Covered cases: noon snow, dusk sea, moon silhouette, forest 0.6 at 200 m, dazzle, elevation penalty, fog.
2. **Flight parity**: `-HuntSelfTest` also runs `FDragonFlightModel::Update` for 600 frames of scripted input with a zero restraint vs the pre-change behaviour (a golden position written to `Saved/FlightGolden.txt` on the first run), so a bit-identical result is required.
3. **Photo director shots** (§10, hooks) for every visual state.
4. **Bench leg** `HuntCamp` with a budget assert (hunt GT ≤ 1.8 ms, logged as `[Hunt] gt=…`).
5. **Safety asserts** (`ensureMsgf` in Development): no collapse while occupied; no knock-back over a > 2.2 m drop; no ship sink with crew; no bolt explodes within 3 m of a person.
6. **Cheats** (exec, Development only): `Hunt.Heat <island> <n>`, `Hunt.Tier <n>`, `Hunt.Spawn <role> <n>`, `Hunt.Capture`, `Hunt.Escape`, `Hunt.Off`, `Hunt.ShowLOS`, `Hunt.Sense`.
7. **Telemetry**: `-HuntTelemetry` writes 2 Hz `[Hunt]` lines (encounter stage, Bind, Vigour, projectiles live, tier counts, GT ms).

---

## 14. Scope and phasing (honest)

- **Phase H1, "the loop"** (the first code drop, a few days of work, compiles on the mini):
  - types, perception, light registry, hunt subsystem with A/B tiers;
  - **3 roles** (tracker, slinger, netter) plus horn calls;
  - a restraint component with Bind;
  - flight-model integration;
  - capture → **pit-cage** escape (4 steps);
  - HUD: markers, threats, Bind, Vigour, horn subtitles;
  - 1 camp from Hunt.json;
  - **placeholder people** (a Blender-scripted mannequin with role silhouettes, 6 clips from a CC0/Fab pack, or static poses).
- **Phase H2**: Heat, the habit map, beacons plus relay, hounds plus scent, towers, smoke and Drowse, spoor, sense mode, chart pins, save.
- **Phase H3**: ships, springalds, the drive, mist nets, clamp lines with tethers and chain teams, counter-learning, the haul-sled and ship-cage hold sites.
- **Phase H4**: Huntmasters, the seat (story), polish, final art at the reference bar.

**What can't be promised from code alone**: people at the reference image's detail level. That needs sourced character art (MetaHuman or Fab bodies plus armour, mocap clips), which this repo's pipeline can import (`ImportDragonFulo` pattern) but cannot invent. Until then the system plays and reads with placeholders. Silhouettes are designed to read at a distance either way.

---

## Decisions that need the user

1. **Plasma vs people.** Is the *mercy fuse* right (a bolt aimed at a person air-bursts 4 m short and knocks them flat, unhurt)? The alternative is a stricter "bolts pass harmlessly / he refuses to fire at people" (a blocked prompt when the reticle is on a person). Recommended: mercy fuse.
2. **Capture consequences.** Is "time passes, the island is at max Heat, carried items go to a store tent you can raid, **no lost progress**" right? The harsher alternative loses the last 10 minutes of progress. Recommended: as designed.
3. **Health → Vigour.** OK to replace health entirely with exhaustion plus Bind (nothing in the game can wound him)? Recommended: yes.
4. **Hunter voices.** The audio is all synthesised today. The barks are horn calls plus subtitles and no speech. Do you want real voice lines later (actors, or licensed TTS in an invented Norse-flavoured tongue)? It changes the audio pipeline.
5. **Character art source** for the people (shared with the people doc): MetaHuman plus Fab armour (closest to your reference, needs committed uassets or a ThirdParty zip) vs Blender-scripted bodies (pipeline-pure, lower detail).
6. **Difficulty default** ("Standard" proposed), and whether "Relentless" should be unlocked from the start.
7. **Tech level.** Grounded late-Norse-era tech (torsion springalds, iron chain, henbane smoke) is assumed, with **no gunpowder and no clockwork**. Confirm.
8. **Dragon IP** (outside this system, flagged by the pipeline audit): the hero mesh is a fan-made Night Fury. For an original release, it needs replacing or redesigning; the hunt system does not depend on which mesh is used.
