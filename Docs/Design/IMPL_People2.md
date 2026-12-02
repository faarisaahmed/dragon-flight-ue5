# IMPL_People2: skeletal people in UE (real bodies, recorded human motion)

Status: **staged, not installed, not compiled.** The M3 workflow is building on the mini, so nothing here has touched `Source/`, `Config/` or `Content/`. The integrator applies this after M3 lands, in the same pass as `FIX_Terrain.md`.

The user's feedback was that the hunters "don't seem to be walking like humans at all". The M2 people were rigid silhouettes posed by sine waves (`DragonPersonAnim`), and this replaces them. The new bodies are the nine MakeHuman/MPFB bodies in `Data/People/`: one shared 53-bone skeleton, three LODs each, dressed to STORY_BIBLE §6.3 and §5.1. They play 78 clips retargeted from recorded human motion (CMU, ACCAD, 100STYLE; licences in `PEOPLE_CREDITS.md`). A native C++ anim instance drives them, with no Blueprint, and they sit behind the existing `IDragonPersonBody` seam. The rigid body stays as the fallback. M7 later swaps the meshes for MetaHumans on the same clip library (§9).

---

## 0. What "done" means

1. Every hunt person within tier A and B is a skinned human mesh playing mocap. No rigid parts show.
2. Walking feet plant. On the `people_walk_group_a..d` filmstrip, a planted foot stays on the same turf across the four frames.
3. The knock-down reads as a man blown over, winded and getting up. It never reads as a corpse (STORY_BIBLE §2.1, S4).
4. `hunt_*` and `people_*` AutoShots pass review.
5. `DragonFlight.People.*` and `DragonFlight.Hunt.*` tests pass.
6. Bench `hunt_camp`: `huntGT` stays within 1.8 ms and the new `peopleGT` is ≤ 1.0 ms average with 24 (or 32, §7) people bound.
7. With `Data/People` not imported, the game runs exactly as M2 (rigid bodies), with one log line.

---

## 1. Staged files

All new. Each mirrors its final path under `Staging/People/`. Copy them as they are.

| Staged file | Final path | What it is |
|---|---|---|
| `Staging/People/Source/DragonFlight/Public/DragonPeopleLibrary.h` | `Source/DragonFlight/Public/` | The runtime table (`people_runtime.json`) and assets. It solves the Blender→UE axis map from the imported skeleton. Includes `DragonPeopleLogic`, the locomotion and sequencing rules as pure functions. |
| `…/Private/DragonPeopleLibrary.cpp` | `Source/DragonFlight/Private/` | |
| `…/Public/DragonPersonAnimInstance.h` | `Source/DragonFlight/Public/` | `UDragonPersonAnimInstance` and its worker-thread proxy (all of §5.3–5.7). |
| `…/Private/DragonPersonAnimInstance.cpp` | `Source/DragonFlight/Private/` | |
| `…/Public/DragonPersonSkeletal.h` | `Source/DragonFlight/Public/` | `FDragonSkeletalBody : IDragonPersonBody`. The game-thread director, props, ground queries and significance. |
| `…/Private/DragonPersonSkeletal.cpp` | `Source/DragonFlight/Private/` | |
| `…/Public/DragonPeopleShots.h` | `Source/DragonFlight/Public/` | The `people_*` AutoShots (§8.1). |
| `…/Private/DragonPeopleShots.cpp` | `Source/DragonFlight/Private/` | |
| `…/Private/Tests/DragonPeopleTest.cpp` | `Source/DragonFlight/Private/Tests/` | `DragonFlight.People.Data`, `.Logic` and `.Assets`. |
| `Staging/People/Source/DragonFlightEditor/Private/DragonPeopleImport.cpp` | `Source/DragonFlightEditor/Private/` | `FDragonArchipelagoBuilder::ImportPeople` and `CopyPeopleData`. |

New tools in `Tools/People/` (not under Source, so already in place):

| Tool | What it does |
|---|---|
| `make_people_runtime.py` | Writes `Data/People/people_runtime.json` (162 KB) from `anims.json`, `cast_built.json`, `rig_spec.json`, the `anim_clips.json` role sets and `people_steps.json`. It validates as it goes: every gameplay state maps to clips, every gait point has an alternating L/R step cycle, every role has a body. `--check` only validates. |
| `measure_steps.py` (Blender) | Measures each locomotion clip's real ground speed: per step on the reference rig, and per body the way UE retargets it. This is what stride matching uses (§5.2). |
| `people_logic.py` | A line-for-line Python twin of `DragonPeopleLogic`. |
| `test_people_logic.py` | Checks the rules on the real table (round trips, stride matching, gait hysteresis, knock schedules). Run with `python3 -I Tools/People/test_people_logic.py`; currently 0 failures. |
| `ue_runtime_sim.py` (Blender) | Plays the rules on the real bodies and clips with UE's retarget model and root-motion-free movement, and measures stance-foot slide (§5.2 table). |
| `sim_sheet.py` | Builds the sim's contact sheet and the top-view footprint plot. |
| `ground_proxy.py` (Blender) | Writes `Data/People/ground_proxy.npz`: the six Tíund bodies' skinned surface (LOD0 vertices, weights, rest bones), which `retarget.py` uses to keep the knock-down clips on the ground on the real meshes (§10.11). Re-run it when a Tíund body changes, then re-run `retarget.py` for the knock-down clips. |

The sim evidence is in `Staging/People/sim/`: `walkgroup_sheet.png`, `walkgroup_feet.png`, `ramp_sheet.png`, `custom_metrics.json` (stride-matched) and `naive_metrics.json` (one clip at rate 1).

Regenerate in this order whenever the anims or bodies roles change their outputs:

```
python3 -I Tools/People/make_people_runtime.py                      # table (clip list, role sets)
python3 Tools/People/run_blender.py Tools/People/measure_steps.py    # per-step / per-body speeds (~1 min)
python3 -I Tools/People/make_people_runtime.py                      # merge the speeds
python3 -I Tools/People/test_people_logic.py                        # rules still hold
```

---

## 2. Architecture

```
FHuntPerson (record, authoritative)
   │  UDragonHuntSubsystem::TickActors -> ADragonPerson::UpdateFromRecord   (game thread, unchanged flow)
   ▼
ADragonPerson ── Body ──► FDragonRigidBody (M2, fallback)
                      └─► FDragonSkeletalBody (new)              game thread, per frame:
                            Decide: which clips/times/weights (acts, knock schedule, locomotion
                                    gaits + stride matching, idles, turns, fidgets)
                            Ground: HeightAt under both feet -> component space
                            Look:   smoothed look target; Aim: point_aim grid weights
                            Props:  hand props on the evaluated pose; off-hand grip target
                            -> UDragonPersonAnimInstance::SetFrame(recipe)
                                    │ PreUpdate copies it
                                    ▼
                         FDragonPersonAnimProxy::Evaluate        worker thread (parallel anim eval)
                            sample + blend (root held or carried) -> aim layer -> dead blend
                            -> CS: lean, stride warp, feet on ground + locks + pelvis, hands, look
```

Clocks:

- **Clip content runs on the hunt clock** (`In.Time`). A frozen AutoShot holds every person exactly, and a staged knock-down shows the moment its record says.
- **Blends and springs run on real time** (the world's delta), so a frozen shot still settles out of a transition.

Root motion is never extracted. The record moves the actor (ROADMAP C24: no CMC, no navmesh):

- Locomotion loops play with the root held (`EDragonRootMode::Strip`).
- Baked one-shots keep their root track (a fall travels, a turn turns). Their end delta is carried into what follows (`Carry`), so chained clips meet: `fall_back → lie_breathe` has a 0.2 cm gap in `anims.json` transitions.

---

## 3. Data: `people_runtime.json`

One table, loaded once at world start (`FDragonPeopleLibrary::Load` from `PreloadKitMeshes`). It is read-only after that, so the worker threads read it without locks.

- **Location.** Dev runs read `Data/People/people_runtime.json` first (mini.sh sync copies it), so a regenerated table takes effect without re-running the builder (§10.5). A package has no `Data/`, so it reads `Content/WorldData/People/people_runtime.json`; the builder copies the table there, and it is staged NonUFS with WorldData (no Config change). This is the same order as `DragonHuntData.cpp` (`Data/World/Hunt.json`, then WorldData), and the tests' `Lib()` uses it too. `ParseJson` resets every container first, so parsing twice never duplicates gaits or knock segments.
- **Contents:**
  - `clips` (78): asset name, loop, seconds, `speed_mps`, `root` (none/linear/baked), baked travel and turn, contact spans (seconds), the step `cycle` (alternating L/R plant times, wrap-joined from contacts: the sync markers carry a plant on frame 0 for every foot that is down, so they are not usable directly), `step_speed_mps`, capture `actor`, events (WindUp, Release, Impact, PointHold), props (rel_to_socket, root-space tracks, grips, IK weights, cord), and `aim_grid`.
  - `bodies` (9): mesh path, height, set, leg ratio, measured `clip_speed_mps`, `role_set` (idle, walk, alert), carried props.
  - `roles`: `lagleader … crew` → bodies. Crew is the smoke-man 62 % of the time and the watch body 38 %, picked by seed, so the crew is not one man cloned.
  - `gaits` (male: walk[slow, walk, fast] | jog | run; female: walk | run), `state_map`, `variants`, `prop_meshes` (HuntKit mesh + kit→prop axes), `prop_defaults`, `knocked_down`, `fidget`.
  - `skeleton.rest_heads_m`: Blender rest heads, used for the axis solve.
- **Axes are solved, not assumed.** `FDragonPeopleLibrary::SolveAxes` least-squares fits all 53 Blender rest heads to the imported skeleton's reference component space, snaps the result to a signed axis permutation, and logs it:
  `[People] axes: ue = [+1 +0 +0 | +0 -1 +0 | +0 +0 +1] * blender * 100, max residual 0.x cm`.
  Every Blender frame (tracks, sockets, rel_to_socket) is conjugated by that map, so a possible reflection never makes an improper rotation. The builder also prints its own `axis check` line against the expected (x, −y, z).

---

## 4. Import procedure (mini)

### 4.1 Put the data on the mini

`Tools/mini.sh` does not sync `Data/People`. Add a `people-assets` verb (exact text below; I did not edit `mini.sh`). It sends about 280 MB: the LOD FBX files (28 MB), `textures/` (182 MB), `Anims/` (69 MB) and the json. It does not send glbs, previews or reviews.

In `Tools/mini.sh`, after the `assets)` case:

```bash
  people-assets)
    # the skeletal people (IMPL_People2 §4.1): LOD FBX, textures, clips, the runtime table (~280 MB)
    cd "$ROOT"
    $SSH "mkdir -p $RP/Data/People/Anims $RP/Data/People/textures"
    rsync -t Data/People/*_LOD?.fbx Data/People/people_runtime.json Data/People/cast_built.json Data/People/rig_spec.json "$HOST:$RP/Data/People/"
    rsync -rt --exclude .DS_Store Data/People/Anims/ "$HOST:$RP/Data/People/Anims/"
    rsync -rt --exclude .DS_Store Data/People/textures/ "$HOST:$RP/Data/People/textures/"
    echo "people assets synced" ;;
```

and in `sync()` next to the Hunt.json line (small, so it travels with every sync):

```bash
  [ -f Data/People/people_runtime.json ] && { $SSH "mkdir -p $RP/Data/People"; rsync -t Data/People/people_runtime.json "$HOST:$RP/Data/People/"; }
```

### 4.2 Run the import

```
Tools/mini.sh people-assets
Tools/mini.sh build                       # with the §6 edits in
Tools/mini.sh builder people -PeopleOnly  # ~5-10 min: skeleton, 9 bodies x 3 LODs, 5 materials, 78 clips
```

Read `Saved/mini/people.log` for these lines:

- `[Build] [People] skeleton … 53 bones`
- `axis check: … OK`
- nine `body <id>: 3 LODs, N of N slots dressed`
- `done: 9 bodies, 78 clips (0 failed)`

### 4.3 What the import makes

| Asset | Path |
|---|---|
| Skeleton (the 1.78 m reference) | `/Game/People/SK_People_Ref/…` |
| Bodies | `/Game/People/<id>/<id>` |
| Textures and MIs | `/Game/People/<id>/Textures/`, `/Game/People/<id>/MI_<slot>` |
| Clips | `/Game/People/Anims/A_<clip>` |
| Materials | `/Game/People/Materials/M_PersonSkin`, `M_PersonOutfit`, `M_PersonOutfitMasked`, `M_PersonCard`, `M_PersonEye`, `SP_PersonSkin` |

- **Import route.** Interchange with a transient `UInterchangeGenericAssetsPipeline` passed as an override pipeline: onto the people skeleton, no physics asset, no morph targets, no Interchange materials.
- **LODs.** LOD 1 and 2 come from `<id>_LOD1/2.fbx` via `USkeletalMeshEditorSubsystem::ImportLOD`. Screen sizes are 1.0, 0.30 and 0.10, which aims for LOD1 at about 15 m and LOD2 at about 45 m. Verify them in `people_cast` with `r.VisualizeLODs` (or `r.ForceLOD`).
- **Retarget modes.** Translation retargeting is Root = Animation, pelvis = AnimationScaled, everything else Skeleton. This is the model the bodies and anims roles verified in Blender (`crit_render.py`). One clip set drives the 1.62 m watch and the 1.86 m net-thrower alike.
- **Materials:**
  - Every master: BaseColor × `Tint` (a per-person dye lot set at runtime), ORM (R occlusion, G roughness, B metal), and a normal map. The bodies bake OpenGL normals, so the import flips green.
  - `Wetness` darkens albedo and lowers roughness.
  - Skin: Subsurface Profile, built from `cast_built.json skin_shading` by reflection, so struct-layout changes only log.
  - Outfit: two-sided. The masked variant is the mail curtain at 0.5 clip.
  - Cards (hair, beard, brows, lashes): masked at 0.35, two-sided.
- **Clips.** `bEnableRootMotion = false`, linear interpolation.

### 4.4 If the axis check fails

The game keeps working: it solves the map itself. If the log says *NOT a clean axis map*, the FBX export axes changed. Re-export with `rig_spec.json export.options` (`axis_forward -Z`, `axis_up Y`, `Armature`).

---

## 5. Runtime design

### 5.1 What plays, by priority (`FDragonSkeletalBody::Decide`)

1. **Knocked / sprawled / getting up.** The `knocked_down` sequence runs on the knock clock: `fall_back | lie_breathe | lie_stir | lie_propped | lie_sink | lie_breathe | get_up`.
   - `KnockSchedule` stretches the holds so the 6.8 s `get_up` ends exactly when the gameplay's 2.2 s GettingUp ends. The visual get-up starts while the record is still Knocked.
   - Knocks under 52 s skip the propped beat and merge the two holds.
   - A sprawl (2.5–5.5 s) is the fall, then the get-up from part way in at up to 1.6×.
   - The carry at each segment is computed from the schedule, not accumulated, so a staged or frozen knock-down shows exactly its moment.
   - On a slope the whole mesh tilts onto the ground normal while down.
   - S4 (visible breathing) is unchanged: `ADragonPerson` still evaluates the procedural pose and checks `ChestScale`. The lie clips breathe on screen.
2. **Staggered.** `stagger_back/l/r` by seed, as a one-shot.
3. **Acts:**

   | Act | What plays |
   |---|---|
   | WindUp, Throw | `net_throw`, timed so its `Release` lands on the gameplay release, which is 0.8 s after the wind-up starts. The clip's whirl starts 0.3 s in. |
   | Cast | `net_cast` with `Release` on the act's first frame. A throw-netter on Approach within 18 m pre-rolls the cast's lead-in and holds at the swing, so the release is not a jump. |
   | HornBlow | `horn_blow` holds before its lowering while `HornT` runs. |
   | Point | `point_shout` holds at `PointHold`, plus the `point_aim` grid layered over the spine and right arm, aimed at the dragon. |
   | Brace; CartHaul standing | `rope_haul` |
   | Cower | `cower_in`, then `cower` |
   | Work | `work_coil` |
   | Tend | `kneel_down`, then `kneel_tend` |
   | Sit, Eat | `sit`, `eat` |
   | Stoop | `heave` |

   A one-shot plays out when the record simply goes back to standing. It is cut when he moves or something higher (down, stagger) takes over.
4. **Locomotion** (§5.2). Moving and carrying → `carry`; a throw-netter creeping in on Approach → `creep`; CartHaul moving → the walk with a 0.22 rad lean and both hands on the rope over the right shoulder (IK).
5. **Standing:**
   - Alert or Guard: the role's `alert` clip (`guard_net`, `look_scan`, `guard`, `idle_pole`).
   - Suspicious, Search, Investigate: `look_scan`.
   - Chat: `idle_wait` or `idle_b`.
   - Otherwise the role's `idle` (`role_sets`: each role stands on a different take).
   - Loops start at a random time per person and per entry, so a camp never sways together.
   - **Turning in place.** The actor's fast yaw-follow is held back as a debt in the carry. Only the yaw is compared (the actor's turn times the mesh yaw), so the down tilt onto a slope is never mistaken for a turn when he gets up. Over 55° of debt plays the `turn_90/180_l/r` whose measured component-space root turn best pays it back (no sign convention assumed). Smaller debts settle at 25°/s. While they do, the recipe sets `bSettleSteps`: a locked foot that is 7 cm off takes a real little step (0.32 s, lifted 5 cm on an arc), one foot at a time, instead of holding to the 20 cm limit and popping back.
   - **Acts face their target.** Entering an act (a throw, a cast, the horn, a point, a brace, a stagger) from standing, walking or a turn drops the held turn debt's rotation (the dead blend hides the snap). Without this a man 30–55° into a debt would throw or point that far off the dragon for the whole act. Chained acts (`cower_in → cower`, `kneel_down → kneel_tend`) keep their carry.
   - **Never the reference pose.** If nothing in the recipe was imported (a gait point, a knock segment, a turn), the body plays `idle` rather than an A-pose.
   - **Fidgets.** Every 8–20 s, never two people within 6 m at once. Clips that wander off their spot (`fidget_belt` walks 0.6 m) are skipped.

### 5.2 Locomotion: stride matching, sync groups, gaits

Gaits are listed per body set. Within a gait the points blend by speed, and every point is the same capture actor (CMU subject 16's walks). A role walk from another actor, or one with a prop (`walk_c`/`walk_m` ACCAD Male2, `walk_pole`, `walk_old`), is its gait's only point. Between gaits (walk | jog | run) the switch is a phase-aligned crossfade over 0.3 s, with hysteresis (down below 0.85× the threshold), at body-scaled thresholds of 2.25 and 3.6 m/s (women 1.95).

- **Speeds are measured per body** (`measure_steps.py`). `leg_ratio` alone is 3–5 % off for the women and the short men.
- **Play rate** is V divided by the blend's speed, within 0.80–1.25. Beyond that, **stride warping** (0.45–1.20) scales the feet about the pelvis along the travel, and the leg IK reaches them.
- **Sync groups:**
  - The heaviest clip leads at its own timing. The step phase (even = left plant, odd = right) is read back from its plants, and the others follow it.
  - My first version advanced the phase uniformly instead. That warped each clip's local speed wherever its steps are unequal (the jog's run 0.27–0.40 s), and the stance foot slid 40 cm/s. The sim caught it before any C++ was written.
- **Stopping** finishes the step in place (stride warped down to the next plant, at most 0.35 s), then stands with a 0.35 s dead blend.
- **Lean:** into acceleration (±0.1 rad), sprung.

Measured with `ue_runtime_sim.py` on the real bodies and clips: mid-stance foot slide, before any IK. The foot lock pins what remains.

| Person | Speed (m/s) | Stride-matched, median / p90 (cm/s) | One walk clip at rate 1, median / p90 (cm/s) |
|---|---|---|---|
| watch | 1.15 | 3.7 / 6.5 | 7.4 / 10.0 |
| throw-netter | 1.30 | 0.8 / 1.6 | 0.8 / 2.0 |
| lag-leader (walk_pole) | 1.42 | 0.5 / 1.0 | 0.5 / 1.2 |
| horn-man (walk_m) | 1.45 | 1.0 / 2.1 | 10.6 / 11.9 |
| net-thrower (walk_c) | 1.60 | 0.8 / 1.5 | 11.9 / 13.1 |
| smoke-man (jog) | 3.00 | 2.4 / 90* | 160 / 161 |
| smoke-man (run) | 4.50 | 2.9 / 8.8 | 310 / 311 |
| fisher-girl (walk_f) | 1.10 | 0.5 / 1.2 | 11.2 / 12.7 |
| old crofter (walk_old) | 0.80 | 0.9 / 1.8 | 42.7 / 48.4 |

\* The jog's p90 comes from toe-off frames the contact spans still mark as planted. The proxy's lock releases when the ball lifts more than 4 cm above rest, so those frames are not pinned.

`walkgroup_feet.png` (top view, every frame in contact) shows tight footprint clusters at regular ~0.7 m strides. `walkgroup_sheet.png` and `ramp_sheet.png` (0.3 → 4.5 → 0.3 m/s through walk, jog and run) show heel strike, toe-off, arm swing and the run's flight phase.

### 5.3 Inertialization (dead blending)

On every state change, the proxy extrapolates its last output pose with its per-bone velocity, decaying with a 0.08 s half-life, and blends that into the new pose over `TransitionS`:

| Transition | Blend (s) |
|---|---|
| Into locomotion | 0.3 |
| Out of locomotion | 0.35 |
| Into a throw | 0.18 |
| Between knock segments | 0.25 |
| Fidgets | 0.4 |

This is Holden's dead blending: inertialization without an anim graph. The history is kept pre-IK, so the controls are never extrapolated.

### 5.4 Feet

1. Stride warp.
2. Lift onto the ground under each foot. The body samples `FHuntTerrain::HeightAt` under last frame's feet, which is cheap and thread-free; with no hunt subsystem it falls back to a line trace.
3. **Foot lock.** A planted foot keeps its world position until the clip lifts it. Planted means the clip's contact AND the foot flat (ankle and ball both down). The lock pins the ankle, and the ankle only stays still while the foot is flat; from heel-off it rolls forward about the ball. If the lock drifts 20 cm, it lets go and eases back over 0.15 s. The release offset is clamped to those 20 cm. If the component jumps more than 1 m in one evaluation (`StagePerson`, `ResetCamp`, a shove's snap), every lock is dropped with no release, so a leg never reaches back toward the old spot.
4. **Pelvis** drops to the lower foot's ground, at most 35 cm, critically damped.
5. **Two-bone IK** per leg, with the knee kept in its animated plane and the planted foot turned onto the slope normal.

### 5.5 Hands and props

- **Socket-held props** (the pole carried, the horn) ride `hand_<s>` × socket × `rel_to_socket`. The socket comes from the reference pose, so it is convention-free.
- **Free props** (the hand-net's whirl, the throw-net between both hands, the planted pole, the creel) follow their root-space track. The whirl draws its 0.5 m cord as a stretched cylinder.
- **Two-handed props.** The off hand is pulled onto the grip (`grips_m_along_axis`) by two-bone IK, weighted by the clip's per-frame `ik_weight`. The proxy computes this from the pose it just evaluated, so there is no frame of lag.
- **HuntKit meshes** (`prop_fleyg_pole`, `prop_throw_net` (0.55× for the hand-net), `prop_horn`, `prop_torch`) are turned from the kit's frame into the anim's prop frame by `prop_meshes` (kit long axis → prop +X).
- **The night torch** goes in the left fist with the arm IK'd up and forward.
- **Hiding.** The hand-net vanishes at its `Release` (the projectile flies). A throw-netter out of nets shows empty hands. Everything is dropped while down.
- The bodies wear the rest of their kit in the mesh: caps, hoods, drogues, the horn at the hip, belts.

### 5.6 Look and aim

- **Look.** The record's look direction (the dragon when on him, the POI while wondering, else his `HeadYawRad`) becomes a world target, smoothed at 220°/s. It is spread over the chest (10 %), neck (35 %) and head (55 %), within ±70° yaw and −20..40° pitch.
- **Look weight by mode:**

  | Mode | Weight |
  |---|---|
  | Standing | 1 |
  | Walking | 0.7 |
  | Throwing, horn | 0.3 |
  | Pointing (the aim layer does it), down | 0 |

- **Aim.** `point_aim`'s 5×4 grid (yaw −90..90, pitch −10..70) is sampled bilinearly and layered by a bone mask over spine_02+, neck, head and the right arm.

### 5.6b Engine-side details (finisher round)

- **Transform pass.** `ADragonPerson::UpdateFromRecord` writes the RootScene's relative transform `_Direct`, which refreshes no `ComponentToWorld`, so the skeletal body does the same one-pass `UpdateComponentToWorld` as the rigid one: at the top of `ApplyPose` when the root moved, and at the end of `Build`. Without it the mesh stayed at the bind spot.
- **Gameplay joints are pose-independent.** `GetJointM` answers the hands (where a net leaves: `DragonHuntEncounter.cpp:895`, the wind-up threat, the torch light), and every joint when the mesh was not rendered in the last 0.2 s or on the first frame, with M2's rigid joints. These are computed from the procedural pose `ADragonPerson` still evaluates (`RigidJointM`: the same joint table, rotations and height scale as `FDragonRigidBody`). The hunt therefore plays as M2 whatever is on screen or under `-nullrhi`. Only the head and trunk come from the skinned pose, and only while drawn (the mark over the head is UI). The trade-off: a net can leave up to ~30 cm from the skinned fist. If that shows in `hunt_net_bloom`, M7 can add a deterministic clip-sampled hand instead.
- **Body swaps.** When a pooled actor gets a different mesh, `Build` empties the component's override materials and the tint MIDs first, because the slot layouts differ (the lag-leader has a beard at 4).
- **Bounds.** `SetBoundsScale(2)` while down. A lying man reaches well outside the standing bounds (no physics asset), and a culled one would stop ticking and freeze his breathing (S4).
- **Real time per evaluation.** The anim instance accumulates the body's per-frame deltas until an evaluation consumes them, so URO frame skipping and off-screen frames do not slow the blends and springs or overestimate the dead-blend velocities. A reset (a fresh bind) is kept until an evaluation consumes it. On the bind frame the body ticks and refreshes the mesh at once, so the first drawn frame is never the reference pose.
- **Eye height.** The eye height for the look is 0.935 × the body's own height.

### 5.7 What the body never does

- **No collision, no physics, no ragdoll** (C9; STORY_BIBLE §2.1). The meshes are `NoCollision` with `SkipAllBones`, and no physics asset is imported.
- **No Physical Animation on the fall.** The anims role suggested it, but it would put physics on a knocked man.

---

## 6. Exact edits to existing files

Apply them in this order. Line anchors are quoted from the current tree (commit 5486fb6 plus M3's working copy). Re-check them against M3's final state.

### A. `Source/DragonFlight/DragonFlight.Build.cs`

Before:
```csharp
			"DeveloperSettings", "ImageWrapper", "ProceduralMeshComponent", "HTTP",
```
After:
```csharp
			"DeveloperSettings", "ImageWrapper", "ProceduralMeshComponent", "HTTP",
			// IMPL_People2: two-bone IK for the skeletal people (TwoBoneIK.h)
			"AnimationCore",
```

### B. `Source/DragonFlightEditor/DragonFlightEditor.Build.cs`

Before:
```csharp
			"MeshDescription", "StaticMeshDescription", "MeshUtilitiesCommon", "RenderCore", "RHI"
```
After:
```csharp
			"MeshDescription", "StaticMeshDescription", "MeshUtilitiesCommon", "RenderCore", "RHI",
			// IMPL_People2: the people import (Interchange with our pipeline, LOD import)
			"InterchangeCore", "InterchangeEngine", "InterchangePipelines", "SkeletalMeshEditor"
```

### C. `Source/DragonFlight/Public/DragonPersonAnim.h`: `FPersonAnimInput`

Before:
```cpp
	FVector LookDirLocal = FVector::ForwardVector;   // toward the dragon / POI in the body frame (head and point aim)
};
```
After:
```cpp
	FVector LookDirLocal = FVector::ForwardVector;   // toward the dragon / POI in the body frame (head and point aim)
	// IMPL_People2: what the skeletal body needs beyond the procedural pose
	FVector VelM = FVector::ZeroVector;   // the record's velocity (world, m/s)
	uint32 Seed = 0;                      // the record's seed (idle start times, stagger and fidget choice)
	uint8 Duty = 0;                       // EHuntDuty (a throw-netter on Approach creeps and pre-rolls his cast)
	float DragonDistM = 1e6f;             // to the dragon (the cast's lead-in within 18 m)
	float KnockTotal = 0.f;               // the knock's whole length (the knock-down schedule)
};
```

### D. `Source/DragonFlight/Public/DragonPerson.h`

D1. Forward declarations. Before:
```cpp
class UMaterialInstanceDynamic;
```
After:
```cpp
class UMaterialInstanceDynamic;
class USkeletalMeshComponent;
```

D2. `FDragonPersonKit`. Before:
```cpp
	float Height = 1.78f;
	float Bulk = 1.f;
};
```
After:
```cpp
	float Height = 1.78f;
	float Bulk = 1.f;
	/** IMPL_People2: the skeletal body (Data/People cast id); None = by role and seed (FDragonPeopleLibrary::BodyForRole). */
	FName Body;
	uint32 Seed = 0;
};
```

D3. `ADragonPerson` members. Before:
```cpp
	UPROPERTY(Transient) TArray<TObjectPtr<UMaterialInstanceDynamic>> Tints;
```
After:
```cpp
	UPROPERTY(Transient) TArray<TObjectPtr<UMaterialInstanceDynamic>> Tints;
	/** IMPL_People2: the skeletal body's mesh and its hand props / cord (FDragonSkeletalBody makes them). */
	UPROPERTY(Transient) TObjectPtr<USkeletalMeshComponent> BodyMesh;
	UPROPERTY(Transient) TArray<TObjectPtr<UStaticMeshComponent>> BodyProps;
```

D4. Private members. Before:
```cpp
	TUniquePtr<IDragonPersonBody> Body;
```
After:
```cpp
	/** M2's rigid body (always there: the fallback) and the skeletal one (IMPL_People2), Body the one in use. */
	TUniquePtr<IDragonPersonBody> Rigid;
	TUniquePtr<IDragonPersonBody> Skeletal;
	FName SkeletalId;
	IDragonPersonBody* Body = nullptr;
	/** Shows one body's components and hides the other's. */
	void UseBody(bool bSkeletal);
```

### E. `Source/DragonFlight/Private/DragonPerson.cpp`

E1. Includes. After `#include "DragonHuntSfx.h"` add:
```cpp
#include "DragonPersonSkeletal.h"
#include "DragonPeopleLibrary.h"
#include "Components/SkeletalMeshComponent.h"
```

E2. Constructor. Before:
```cpp
	Parts.SetNum(NumSlots);
	Body = MakeUnique<FDragonRigidBody>();
}
```
After:
```cpp
	Parts.SetNum(NumSlots);
	Rigid = MakeUnique<FDragonRigidBody>();
	Body = Rigid.Get();
}

void ADragonPerson::UseBody(bool bSkeletal)
{
	Body = bSkeletal && Skeletal ? Skeletal.Get() : Rigid.Get();
	// the other body's components out of sight (pooled: they come back on a later bind)
	for (UStaticMeshComponent* P : Parts) if (P && bSkeletal) P->SetVisibility(false);
	if (BodyMesh && !bSkeletal) BodyMesh->SetVisibility(false);
	for (UStaticMeshComponent* P : BodyProps) if (P && !bSkeletal) P->SetVisibility(false);
}
```

E3. `BindRecord`. Before:
```cpp
	if (!Body) Body = MakeUnique<FDragonRigidBody>();
	// Every bind rebuilds the dressing: the kit's height, bulk and dyes vary per man even within a role.
```
After:
```cpp
	// IMPL_People2: a real body when the people are imported (else M2's rigid one, unchanged)
	const FName Want = !Kit.Body.IsNone() ? Kit.Body : FDragonPeopleLibrary::Get().BodyForRole(Kit.Id, Kit.Seed);
	const bool bSkel = FDragonSkeletalBody::CanUse(Want);
	if (bSkel && (!Skeletal || SkeletalId != Want))
	{
		Skeletal = MakeDragonSkeletalBody(Want);
		SkeletalId = Want;
	}
	UseBody(bSkel);
	// Every bind rebuilds the dressing: the kit's height, bulk and dyes vary per man even within a role.
```

A body swap (a pooled actor rebound to a different cast member) makes a fresh `FDragonSkeletalBody`. That body adopts the actor's existing `BodyMesh`/`BodyProps` (`EnsureComponents`), so components are never duplicated.

E4. `UpdateFromRecord`. Before:
```cpp
	In.Phase = Rec.Phase;
	In.Time = Time;
```
After:
```cpp
	In.Phase = Rec.Phase;
	In.Time = Time;
	In.VelM = Rec.VelM;
	In.Seed = Rec.Seed;
	In.Duty = (uint8)Rec.Duty;
	In.DragonDistM = DragonM.IsNearlyZero() ? 1e6f : (float)FVector::Dist(DragonM, Rec.PosM);
	In.KnockTotal = (float)Rec.Mind.KnockTotal;
```

### F. `Source/DragonFlight/Private/DragonPersonKits.cpp`: `ForRole`

Before:
```cpp
	K.TabColour = LagColour(Lag);
```
After:
```cpp
	K.TabColour = LagColour(Lag);
	K.Seed = Seed;
```

### G. `Source/DragonFlight/Public/DragonHuntSubsystem.h`

G1. After `struct FHuntShovePlan { … };` add:
```cpp
/** AutoShots (people_*): a person the brain, the routine and the movement leave alone. */
enum class EHuntScript : uint8 { None, Hold, Walk };
```

G2. Public, after the `StagePerson(...)` declaration:
```cpp
	/** people_* shots: hold a staged person as staged (Hold) or walk him straight along DirM at SpeedMS (Walk);
	 *  cleared by StagePerson and ResetCamp. */
	void StageScript(int32 Person, EHuntScript Mode, const FVector& DirM = FVector::ZeroVector, float SpeedMS = 0.f);
	double GetClock() const { return Clock; }
```

G3. `FHuntPersonRt`, after `double HornFreeAt = 0.0;`:
```cpp
		EHuntScript Script = EHuntScript::None;   // people_* shots (StageScript)
		FVector ScriptFromM = FVector::ZeroVector, ScriptDirM = FVector::ZeroVector;
		float ScriptSpeed = 0.f;
		double ScriptT0 = 0.0;
```

### H. `Source/DragonFlight/Private/DragonHuntSubsystem.cpp`

H1. Includes: add `#include "DragonPeopleLibrary.h"`.

H2. `PreloadKitMeshes`, after the `kit meshes preloaded` log line:
```cpp
	// IMPL_People2: the skeletal people's table, bodies and clips (blocking, once; rigid bodies when absent)
	FDragonPeopleLibrary::Get().Load();
```

H3. `ResetCamp`. Before:
```cpp
	for (FHuntPersonRt& T : Rt) T.HornFreeAt = 0.0;
```
After:
```cpp
	for (FHuntPersonRt& T : Rt) { T.HornFreeAt = 0.0; T.Script = EHuntScript::None; }
```

H4. `StagePerson`. After `T.WakeIn = -1.f;` add `T.Script = EHuntScript::None;`

H5. New function, after `StagePerson`:
```cpp
void UDragonHuntSubsystem::StageScript(int32 Person, EHuntScript Mode, const FVector& DirM, float SpeedMS)
{
	if (!People.IsValidIndex(Person)) return;
	FHuntPersonRt& T = Rt[Person];
	T.Script = Mode;
	T.ScriptFromM = People[Person].PosM;
	T.ScriptDirM = DirM.GetSafeNormal2D();
	T.ScriptSpeed = SpeedMS;
	T.ScriptT0 = Clock;
}
```

### I. `Source/DragonFlight/Private/DragonHuntMove.cpp`: `TickMovement`

Before:
```cpp
		FHuntPersonRt& T = Rt[i];
		T.MoveAcc += Dt;
```
After:
```cpp
		FHuntPersonRt& T = Rt[i];
		if (T.Script != EHuntScript::None)
		{
			// people_* shots: held as staged, or walked straight at a fixed speed (IMPL_People2 §8.1)
			FHuntPerson& P = People[i];
			if (T.Script == EHuntScript::Walk && T.ScriptSpeed > 0.f)
			{
				const FVector At = T.ScriptFromM + T.ScriptDirM * (T.ScriptSpeed * (Clock - T.ScriptT0));
				P.PosM = FVector(At.X, At.Y, Terrain.HeightAt(At.X, At.Y));
				P.VelM = T.ScriptDirM * T.ScriptSpeed;
				P.Speed = T.ScriptSpeed;
				P.bMoving = true;
				P.YawRad = P.HeadYawRad = FMath::Atan2((float)T.ScriptDirM.Y, (float)T.ScriptDirM.X);
				P.Act = T.ScriptSpeed > 2.5f ? EHuntAct::Run : EHuntAct::Walk;
			}
			continue;
		}
		T.MoveAcc += Dt;
```

### J. `Source/DragonFlight/Private/DragonHuntBrain.cpp`: `TickMinds`

Before:
```cpp
		if (P.HornT > 0.f) P.HornT = FMath::Max(0.f, P.HornT - Dt);
```
After:
```cpp
		if (P.HornT > 0.f) P.HornT = FMath::Max(0.f, P.HornT - Dt);
		if (T.Script != EHuntScript::None) continue;   // people_* shots: no thinking (IMPL_People2 §8.1)
```

### K. Builder

K1. `Source/DragonFlightEditor/Public/DragonArchipelagoBuilder.h`, `FDragonBuildOptions`, after `bool bHuntOnly = false;`:
```cpp
	/** IMPL_People2: only (re)import the skeletal people (Data/People -> /Game/People). */
	bool bPeopleOnly = false;
```

K2. Class statics, after `static int32 ImportHuntKit();`:
```cpp
	/** IMPL_People2: the skeletal people (DragonPeopleImport.cpp). */
	static int32 ImportPeople();
	/** Data/People/people_runtime.json -> Content/WorldData/People (CopyRuntimeData calls it too). */
	static void CopyPeopleData();
```

K3. `DragonArchipelagoBuilder.cpp`, `CopyRuntimeData`. Before:
```cpp
	CopyHuntData();
	// Story data: Data/Story -> Content/StoryData, staged NonUFS like WorldData. The game prefers
```
After:
```cpp
	CopyHuntData();
	FDragonArchipelagoBuilder::CopyPeopleData();   // IMPL_People2 (WorldData was just wiped)
	// Story data: Data/Story -> Content/StoryData, staged NonUFS like WorldData. The game prefers
```

K4. `Build`, after the `if (Options.bHuntOnly) { … }` block:
```cpp
	if (Options.bPeopleOnly)
	{
		const int32 N = ImportPeople();
		Log(FString::Printf(TEXT("people-only: %d assets imported in %.0f s"), N, FPlatformTime::Seconds() - T0));
		return N > 0;
	}
```

K5. The full build. Before:
```cpp
	if (Options.bModels) { Meshes = ImportModels(); ImportDragon(); ImportDragonFulo(); ImportVillage(); ImportHuntKit(); ImportUiArt(); }
```
After:
```cpp
	if (Options.bModels) { Meshes = ImportModels(); ImportDragon(); ImportDragonFulo(); ImportVillage(); ImportHuntKit(); ImportPeople(); ImportUiArt(); }
```

K6. `BuildArchipelagoCommandlet.cpp`, after `O.bHuntOnly = …;`:
```cpp
	O.bPeopleOnly = FParse::Param(*Params, TEXT("PeopleOnly"));
```

### L. `Config/DefaultGame.ini`

After `+DirectoriesToAlwaysCook=(Path="/Game/Dragon")` add:
```ini
+DirectoriesToAlwaysCook=(Path="/Game/People")
```
The people load by path, not by hard reference, so the cooker would otherwise leave them out. No staging change is needed: `people_runtime.json` lives under `WorldData`.

### M. AutoShots plumbing

M1. `Source/DragonFlight/Private/DragonHuntShots.cpp`:
- Add `#include "DragonPeopleShots.h"`.
- In `Plan`, before the final `UE_LOG(… "planned %d shots" …)`:
  ```cpp
  	if (DragonPeopleShots::IsRequested()) DragonPeopleShots::Plan(World, Out);
  ```
- In `Stage`, insert right after `GShot.StageId = Spec.StageId;`, so the people shots do their own reset and staging:
  ```cpp
  	if (DragonPeopleShots::Stage(World, Spec)) return;
  ```
- In `Hold`, first line:
  ```cpp
  	if (DragonPeopleShots::Hold(World, Spec, SinceS)) return;
  ```
- In `Finish`, first line:
  ```cpp
  	DragonPeopleShots::Finish(World);
  ```

M2. `Source/DragonFlight/Private/DragonPhotoDirector.cpp` (hunt gallery gating). Before:
```cpp
			for (const FString& K : Keep) bHuntShots |= K.StartsWith(TEXT("hunt"));
```
After:
```cpp
			for (const FString& K : Keep) bHuntShots |= K.StartsWith(TEXT("hunt")) || K.StartsWith(TEXT("people"));
```
Also `bool bHuntShots = FParse::Param(…"HuntShots") || FParse::Param(FCommandLine::Get(), TEXT("PeopleShots"));`.

### N. Bench: `Source/DragonFlight/Private/DragonHuntBench.cpp`

- Add `#include "DragonPersonSkeletal.h"`.
- Add `TArray<float> PeopleMs;` to the bench state struct.
- In `SampleFrame`, after `GBench.GtMs.Add(...)`:
  ```cpp
  	GBench.PeopleMs.Add((float)FDragonSkeletalBody::ConsumeFrameMs());
  ```
- In `EndLeg`, append to `Line`:
  ```cpp
  		double PSum = 0.0; for (const float V : GBench.PeopleMs) PSum += V;
  		const double PAvg = GBench.PeopleMs.Num() ? PSum / GBench.PeopleMs.Num() : 0.0;
  		Line += FString::Printf(TEXT("%-22s peopleGT avg=%.3f budget=1.00 %s\n"), TEXT("hunt_camp"), PAvg, PAvg <= 1.0 ? TEXT("PASS") : TEXT("FAIL"));
  ```
- In `BeginLeg`, reset `PeopleMs` with the others **and** drain the accumulator, so the first sample of the leg does not hold every `ApplyPose` millisecond since boot (`GApplyMs` accumulates from game start; `SampleFrame` only consumes it while `GBench.bActive`):
  ```cpp
  	GBench.PeopleMs.Reset();
  	FDragonSkeletalBody::ConsumeFrameMs();   // discard what accumulated before the leg
  ```
- In `EndLeg`, after building `Line`, reset `PeopleMs` with `GtMs` (`GBench.PeopleMs.Reset();`), so a second leg never averages the first leg's samples.
- GPU (not a gate yet, but measure it; §7.5): in `EndLeg` also print the leg's average GPU frame time next to `peopleGT`:
  ```cpp
  		double GSum = 0.0; for (const float V : GBench.GpuMs) GSum += V;
  		Line += FString::Printf(TEXT("%-22s gpu avg=%.2f ms\n"), TEXT("hunt_camp"), GBench.GpuMs.Num() ? GSum / GBench.GpuMs.Num() : 0.0);
  ```
  where the bench state gets a `TArray<float> GpuMs` (reset with the others) and `SampleFrame` adds `GBench.GpuMs.Add((float)FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles()));` (`#include "RHI.h"`; the module needs `"RHI"` in `DragonFlight.Build.cs` if it is not there already). Compare with the same leg run before the people were installed (the M2 `Bench.txt`), and record the difference.

Optional, for the 32-people gate: in `DragonHuntSubsystem.cpp`, `HuntSub_PoolSize = 24` → `32`. IMPL_M2 §5.1 caps tier A at 24. Raise it only if the bench passes at 32 (§7).

### O. `.gitignore` (I did not edit it)

```
# People pipeline outputs (regenerate with Tools/People/*): the runtime table and steps stay tracked
Data/People/*.glb
Data/People/*.fbx
Data/People/textures/
Data/People/Anims/
Data/People/Previews/
Data/People/MocapReview/
Data/People/smoke/
Data/People/rig_ref.blend
Data/People/ground_proxy.npz
Staging/People/sim/*_log.json
Staging/Terrain/proto/cache/
```

Commit `Data/People/people_runtime.json`, `people_steps.json`, `anims.json`, `cast_built.json` and `rig_spec.json`. They are small, and the game and the tests read them.

---

## 7. Performance budget and how to verify it

Target: 32 people at ≤ 1.0 ms game thread for the people. Evaluation runs on the worker threads.

Per person, game thread (`FDragonSkeletalBody::ApplyPose`):

| Item | Cost |
|---|---|
| Recipe | ~40 table lookups, ≤ 6 samples |
| Ground | ≤ 6 × `HeightAt` (bilinear CPU), only near and on screen |
| Props | ≤ 3 relative transforms |
| Look | 1 transform |

Estimate: 8–15 µs, about 0.5 ms for 32, plus the engine's skeletal mesh component tick (anim dispatch, bone buffer). URO and visibility-based ticking keep that bounded.

Significance tiers (`FDragonSkeletalBody`):

| Tier | Gets |
|---|---|
| **S0**: tier A, < 40 m, on screen | Everything: foot IK and locks, lean, hand IK, look, aim, cord. |
| **S1**: tier A, 40–120 m | Foot IK (no locks), look, hand IK. No lean, no cord. |
| **S2**: tier B, or > 120 m, or off screen | No IK, no ground queries. URO evaluates LOD1 every other frame and LOD2 every third, interpolated. |

`OnlyTickPoseWhenRendered` applies at every tier: an off-screen person costs nothing but the recipe.

Worker cost per evaluated person: 1–4 sequence samples (53 bones), dead blend and up to 5 small IK solves. Estimate 20–40 µs on the M4 Pro's efficiency cores, in parallel.

Verify on the mini:

1. `Tools/mini.sh game bench -Bench -BenchOnly=hunt_camp -BenchQuit`, then read `Bench.txt`. It needs `huntGT` avg ≤ 1.8 (the M2 gate; `ApplyPose` is inside it) and the new `peopleGT` avg ≤ 1.00. The bench spawns the 32-record crowd, but only 24 get actors with the M2 pool.
2. To gate 32: set the pool to 32 (§6 N) and re-run. If `peopleGT` > 1.0, first lower `NearFullM` (40 → 25 m), then make S1 skip the ground queries on alternate frames.
3. For the engine's own share: run the bench with `-trace=cpu,anim` and look at Unreal Insights → `USkeletalMeshComponent::TickComponent` (GT) and `ParallelEvaluateAnimation` (workers). Expect GT ≤ 0.4 ms for 24 people.
4. **GPU: shadows of skinned people (not in the game-thread budget above).** 24–32 tier-A skinned meshes cast shadows, and with Virtual Shadow Maps on the M4 every moving skinned mesh invalidates its cached shadow pages every frame. That cost is on the GPU and is not budgeted here. Measure it:
   - `stat gpu` / `-trace=gpu` on `hunt_camp` with and without the people imported (the bench's `gpu avg` line, §6 N), at the camp's day light and at dusk with torches (local lights also cache VSM pages);
   - `r.Shadow.Virtual.ShowStats 1` for the invalidated page count.
   If the people add more than ~1.0 ms GPU, in this order: (a) cast shadows only for S0/S1 people (within `NearIkM`, 120 m), not all of tier A, in `FDragonSkeletalBody::SetTier`/`ApplyPose`; (b) no shadow from LOD2; (c) lower `r.Shadow.Virtual.Cache.MaxPageAgeSinceLastRequest` only if the page stats show churn from elsewhere. Record the numbers in `Bench.txt` and in this section.
5. Flight regression: run the 40–43 flight shots with `Tools/imgdiff.py` against the baselines. The people are not in them, so this guards against a cook or material regression.

---

## 8. Verification

### 8.1 AutoShots (`Tools/mini.sh shot people_ p2`)

| Shot | Stage | Judge (like an animator) |
|---|---|---|
| `people_walk_group_a..d` | Five Tíund abreast at 1.15 / 1.30 / 1.42 / 1.45 / 1.60 m/s, live 1.0 / 1.1 / 1.2 / 1.3 s, side view 11 m | A planted foot stays on the same grass blades across a→d. Heel strike then toe-off. Pelvis bob and side shift. Shoulders counter-rotate against the hips. Arms swing opposite. The head stays steady. Five different gaits (`role_sets`), never in step. The lag-leader carries the pole, the net-thrower his hand-net. |
| `people_walk_feet` | The same from 7.5 m overhead at 1.3 s | Stride length grows with speed. The feet toe out slightly. No crossing, no skating. |
| `people_jog_run` | 3.0 m/s jog and 4.5 m/s run | Flight phase, forward lean, arm drive, no floating. |
| `people_turn_a/b` | The watch turned 100° by the record; frames at 1.0 s and 2.3 s into the turn | A turn clip (step-turn), not a pivot on locked heels. Ends facing the new way. The `idle_pole` pole leans with him. |
| `people_acts` | Wind-up (0.45 s), a cast, the horn (Sighted), the watch pointing | The hand-net on its cord over the right shoulder. Both hands on the throw-net. The horn level at the lips, never the 45° "drinking" tip. The point's aim layer on target. |
| `people_knockdown_getup` / `_high` | Five moments: 0.9 s (sitting into the fall), 1.6 s (back going down), 10 s (breathing), propped on an elbow (33 s), getting up (1.2 s and 0.3 s left) | Winded and alive at every moment: never limp, never a corpse. Lying on the ground, not floating or sunk (`body_lift_max_cm` was 8 cm in the fall clip's QA). Get-up via the side and the knees. |
| `people_camp_life` / `_close` | The 11:00 routine run live 8 s | Sitting, eating, coiling, chatting, the watch at his post, fidgets. Nobody in sync. Feet on the turf on the slope. |
| `people_cast` / `_dusk` | All nine bodies (the islanders too) idling, front view, 11:00 and 20:30 | Faces, skin SSS (no wax, no plastic), the mail curtain masked, hair cards, Tint variation, LODs at distance. |

Also re-run the existing `hunt_*` set:

- `hunt_alert`: everyone facing him with the look layer; the horn-man blowing.
- `hunt_knockdown`: three down and one getting up, from 22 m.
- `hunt_capture`: men bracing (`rope_haul`).
- `hunt_cart_wake`: haulers walking with the rope lean.
- `hunt_net_bloom`: the thrower in follow-through, the hand empty after the release.
- `hunt_camp_day/night`: the night torch in the left fist, held up.

These run with the terrain fix (FIX_Terrain), so judge the ground and the people together.

### 8.2 Logs to read

| Log | Look for |
|---|---|
| Game | `[People] axes: …` (clean, residual < 1 cm) and `[People] ready: 78 clips, 9 bodies`. No `[People] …` errors. No `[Hunt] SAFETY` lines. |
| Builder | `axis check … OK` and `done: 9 bodies, 78 clips (0 failed)`. |

### 8.3 Tests

`Tools/mini.sh test DragonFlight.People p2`:

The tests use the repo's flags (`ClientContext | EditorContext | ProductFilter`, as `DRAGON_HUNT_TEST_FLAGS`). With `EditorContext | EngineFilter` alone, `mini.sh test` (UnrealEditor `-game`) found 0 tests.

- **Data:** every gameplay clip name maps to clips, every role has a body, every gait point has an even step cycle.
- **Logic:** phase round trip; stride matching inside the windows; gait hysteresis; the knock schedule ends exactly at total + 2.2 s, contiguous.
- **Assets:** 78 clips on the skeleton with matching lengths; nine bodies with 3 LODs and no physics asset; clean axes.

Then `DragonFlight.Hunt` (S4 breathing still passes) and the hunt autoplay (`-HuntAutoplay`). The autoplay must still PASS with 0 ensures.

Here, without the engine: `python3 -I Tools/People/test_people_logic.py` (0 failures) and `ue_runtime_sim.py` (§5.2 numbers).

---

## 9. Hand-off to M7 (MetaHuman faces)

The seam stays where it is. `IDragonPersonBody` and `FDragonSkeletalBody` are body-agnostic: they need a skeletal mesh on the people skeleton, plus the clip table.

1. **The clip library is the asset.** M7 retargets the 78 `A_<clip>` sequences from `SK_People_Ref`'s skeleton to the MetaHuman body skeleton (UE5 mannequin-compatible names: `pelvis`, `spine_01..05`, `neck_01/02`, `head`, `thigh/calf/foot/ball`, `clavicle/upperarm/lowerarm/hand`).
   - Use an IK Retargeter between the two IK Rigs (chains: spine, neck/head, arms, legs, fingers).
   - Our 3-spine/1-neck chain maps onto their 5/2.
   - Export with `Tools/People` naming (`A_<clip>`) to `/Game/People/MH/Anims/`.
   - `people_runtime.json` does not change. Timing, contacts, plants, events and props are skeleton-independent seconds and root-space tracks.
2. **Re-measure the speeds** on the MetaHuman bodies. Add a body entry (`mesh`, `height_m`, `role_set`) for each MetaHuman and run `measure_steps.py` with the MetaHuman export (it only needs the armature and FK), so stride matching stays exact.
3. **Bodies:**
   - `FDragonPeopleLibrary` gains a `skeleton` override per body. The axis solve already copes with any FBX or axis convention.
   - The face rig (ARKit curves) gets a small additive layer in the proxy: blink, breath and a jaw on the horn and the shout, curves driven from the act.
   - Groom replaces the hair cards.
   - Chaos Cloth replaces the skinned skirt hems. Until then, see §10's skirt bones.
4. **Bone names the proxy touches:** `Root`, `pelvis`, `spine_01..03`, `neck_01`, `head`, `thigh/calf/foot/ball_l/r`, `upperarm/lowerarm/hand_l/r`. MetaHuman adds `spine_04/05` and `neck_02`. Map the look chain to `spine_05/neck_02/head` (`CacheOurBones`, about 6 lines).
5. **Motion matching** (ROADMAP C24's GASP option) can later replace `Decide`'s locomotion branch. It feeds the same proxy (the recipe's samples become the database's picks), and the record's velocity is already in `FPersonAnimInput::VelM`.

---

## 10. Risks and open points

1. **Uncompiled code.** I checked the engine API names against UE 5.8's headers on the mini (read-only grep):
   - checked: `FAnimInstanceProxy::Evaluate/PreUpdate`, `FAnimExtractContext`, `BlendTwoPosesTogetherInPlace`, `FCSPose::LocalBlendCSBoneTransforms`, `AnimationCore::SolveTwoBoneIK`, `FBoneContainer::MakeCompactPoseIndex/GetPoseBoneIndexForBoneName/GetSerialNumber`, `FAnimUpdateRateParameters::LODToFrameSkipMap`, `FImportAssetParameters::OverridePipelines`, `UInterchangeGenericCommonSkeletalMeshesAndAnimationsProperties::Skeleton/bImportOnlyAnimations`, `USkeletalMeshEditorSubsystem::ImportLOD` (static), `USkeleton::SetBoneTranslationRetargetingMode`
   - not checked: UHT accepting a native `USTRUCT` proxy with non-reflected members (the engine's own proxies do this)

   Expect a first build to need small fixes.
2. **Interchange and FBX `Armature`.** If Interchange adds an extra node above `Root`, nothing breaks: the proxy and the body look `Root` up by name. But the skeleton gets 54 bones, and `SolveAxes` still matches by name. The builder logs the bone count; 53 is expected.
3. **Turn and fidget clip root conventions.** The turn choice is measured, not assumed. The carry composition order (`End * Carry`) follows the one-shots' "start at the origin facing forward" convention. Check it on `people_turn_*`; a wrong order shows as a turn that doubles back.
4. **Gameplay vs. clip timing:**
   - The 0.8 s wind-up aligns the release but skips the clip's first 0.33 s.
   - A cast without the Approach pre-roll starts at its release.
   - `horn_blow` is 7.5 s against 1–3 s calls; it holds, then lowers.
   - Review these in `people_acts` and `hunt_alert`.
5. **Prop frames.**
   - The kit→prop axis turns (`prop_meshes kit_long/kit_side`) are by inspection of the kit's stated axes; the hand-net uses the throw-net mesh at 0.55×.
   - If a pole points down or a horn backwards in `people_acts`, flip the sign in `make_people_runtime.py PROP_MESHES` and re-run the table. No rebuild is needed, only `people_runtime.json`.
   - The lag-leader now carries the fleyg pole (the anims role's `role_sets`). The net-thrower whirls a hand-net on a cord rather than M2's forked pole. That is a design change versus IMPL_M2 C4's 200 m silhouette ("a slanted forked pole"); confirm with the user.
6. **Skirts and coat hems are skinned.**
   - The bodies role flagged the woman's run knee coming through the kirtle front, and asked UE for skirt leaf bones plus AnimDynamics.
   - The rig has no skirt bones yet. That needs `build_people.py` to add `skirt_f/b/l/r_01..02` chains with weights.
   - The proxy would then get a spring pass over any bones named `skirt_*` (about 40 lines in `SolveLean`'s place). Deferred, and listed for the bodies role.
7. **Caps don't come off.** M2's rigid body tossed an iron cap on the turf in a knock-down. The skeletal bodies wear the cap in the mesh, so it stays on. Hiding it would need its own material slot, or a separate cap mesh per body.
8. **Crew variety.** Crew uses the smoke-man body, felt mask included, 62 % of the time. STORY_BIBLE §6.3 makes the mask the faction's signature, but M2 kept smoke-men for H2. `make_people_runtime.py ROLE_BODIES` decides it; a one-line change.
9. **Landscape vs. `HeightAt`.** Feet plant on `HeightAt` (the 5.5 m heightfield, bilinear), not on the rendered landscape (the 8129 map with its LOD morphing). Expect up to ~3 cm of sink or float on rough slopes.
   - If it shows, switch `GroundAt` to a line trace for S0 people only (a 2-line change, ~10 µs each).
   - FIX_Terrain's macro variation doesn't move the heightfield, so this is unaffected by it.
10. **Disk.** The mini needs ~280 MB for the sources, and the imported `/Game/People` will be about 300–400 MB of uassets with DDC. The laptop has `Data/People` at 1.1 GB, 22 GB free. This work added ~10 MB (the tools, the table, the sim sheets).
11. **The knock-down on the real bodies (finisher round).** The knock-down clips used to be grounded on the reference rig's joints, so the skinned bodies floated or sank. The verifier measured, on the smoke-man's deformed LOD0: −15.3 cm at the sit impact, −5.2 to −5.8 cm through every sprawl, +7 cm while floating in the get-up roll, −12.8 cm on the hands, and a get-up that ended with the feet 6–7 cm in the air.
   - **Ground solve.** `retarget.py` now solves ground contact on the skinned surface of the six Tíund bodies, played the way UE plays a clip on them. That surface comes from `Data/People/ground_proxy.npz` (`Tools/People/ground_proxy.py`: every LOD0 vertex, its four weights, each body's rest bones and pelvis ratio).
   - **What it enforces.** Per frame, the median body touches the ground and none sinks more than 1 cm. A boot on or near the ground stays planted by leg IK, so lifting a sunk seat bends the knees instead of floating the boots (`"ground"` in `anim_clips.json`).
   - **Result, measured again with the verifier's meshz method over the whole sequence:** the lowest vertex stays between −2.3 and +1.7 cm on the smoke-man, the lag-leader and the watch (`Staging/People/sim/knock_ground_sheet.png`).
   - **Clip fixes:**
     - `lie_stir`: the left foot's one-frame pop is low-passed in the world (`smooth_feet`). The stir's last 0.45 s is eased to rest over 0.9 s (`ease_out`), so it comes to rest before `lie_propped` (head 0.77 → 0.01 m/s on the last frame).
     - `lie_sink`: eased the same way.
     - `lie_propped`: heaves (4 breaths in 6 s at 8.5°), the drawn-up knee rocks open and closed, the hand works at the head, and a foot shifts.
     - `get_up`: ends on `idle`'s frame 0. The foot lock had lifted the settle's last step 6.6 cm (it took its per-foot floor from a kneeling frame); `restore_settle` puts both ankles back. Seam to `idle`: 0.3 cm, 4° (was 6.9 cm, 31°).
   - **Regenerate order** when the bodies change: `ground_proxy.py`, then `retarget.py --clips fall_back,lie_breathe,lie_stir,lie_propped,lie_sink,get_up`, then `make_people_runtime.py`.
   - **Still open:** `lie_propped` is "propped" on nothing. The trunk is held up at ~40° with the right hand at the head and the left arm free, which a winded man could not hold for 6–12 s. An arm placement that puts the left forearm on the ground behind him (a new `arms` target in `retarget.py`) would fix it.
12. **Walking (finisher round).**
    - **Arm swing.** The CMU-16 walks (`walk_slow/walk/walk_b/walk_fast_b`) now play their arm swing ×1.75 (was ×1.25): the smoke-man's hand travel goes from 27 to 35 cm at 1.4 m/s. `walk_fast` is ×1.55. `walk_f`'s right arm is ×1.5 (30 → 43 cm). Side and front views: `Staging/People/sim/armswing_walk_*.png`.
    - **Short bodies.** The 1.3–2.1 cm per-stance slip seen on the short bodies in the Blender review came from the review's root-motion scale (leg ratio). The runtime moves the actor at the record's speed and plays each body at its *measured* `clip_speed_mps` (3.5–5 % below the leg ratio). With that scale, the mid-stance slip is 0.6–1.2 cm/s median on the watch, the woman and the old crofter.
    - **The large "plant slide" QA numbers** on `jog` (68.7), `run_f` (74.4), `drag`, `walk_stop`, `walk_fast` and `walk_slow` come from contact spans that still include toe-off frames. In those frames the toe skims the ground for 2–4 frames while the foot swings forward. Mid-stance medians are 2–3 cm/s (`jog`), 1.5–1.9 (`run_f`), 1.8–2.3 (`drag`) and 0.1–0.9 (the walks).
    - **Proxy change.** The proxy now locks only a *flat* foot (`Lift = max(ankle, ball)`), so those toe-off frames are never pinned.
    - **Not done:** cloth on the woman's dress and the coats (Chaos Cloth, M7; until then see item 6).
