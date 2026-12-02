# People: sources (bodies and motion)

This file records what the people pipeline downloads, where each item comes from, its licence, where it sits on disk and how to fetch it again. The credits text for the game is in `PEOPLE_CREDITS.md`.

The reason for this work is the user's feedback on the M2 shots: the hunters "don't seem to be walking like humans at all". The interim fix, before M7's MetaHumans, uses real human body meshes (MakeHuman, through MPFB 2 in Blender) and real recorded human motion (motion capture). Everything listed here allows use in a commercially sold game.

Fetched 2026-12-01.

---

## How to fetch again

```sh
python3 Tools/People/fetch_people.py            # everything: MPFB, the MakeHuman packs, all mocap
python3 Tools/People/fetch_people.py --list     # what it would fetch, with licences
python3 Tools/People/fetch_people.py --check    # verify what is on disk (exit 1 if anything is missing)
python3 Tools/People/fetch_people.py --only mocap --mocap cmu
```

- **Idempotent.** Finished items are skipped. Archives are checked against pinned SHA-256 hashes (MPFB and every MakeHuman pack), extracted with a path-traversal check, then deleted (`--keep-archives` keeps them). Only the Python standard library is used.
- **Clip list.** The mocap list (which trial, what it is for, review notes) is `Tools/People/mocap_clips.json`. To add a clip, add it there and run the fetch again.
- **CMU courtesy.** The CMU site asks not to be crawled. The script fetches only the listed trials, with a 0.7 s pause between requests.
- **Manifest.** What was fetched, with sizes and hashes, is written to `Data/Downloads/People/MANIFEST.json`.

### Running Blender with MPFB

The user's own Blender configuration is never read or written. Every people-tool Blender run sets these variables to folders under `Data/Downloads/BlenderUser/`:

- `BLENDER_USER_RESOURCES`
- `BLENDER_USER_CONFIG`
- `BLENDER_USER_SCRIPTS`
- `BLENDER_USER_EXTENSIONS`
- `BLENDER_USER_DATAFILES`

`BLENDER_USER_RESOURCES` matters. MPFB writes its log configuration under `bpy.utils.resource_path('USER')`, and only that variable redirects it. Without it, MPFB creates `~/Library/Application Support/Blender/4.5/mpfb/`. That happened once during setup; the folder was removed.

```sh
python3 Tools/People/run_blender.py Tools/People/mpfb_smoke.py -- --out Data/People/smoke   # headless
python3 Tools/People/run_blender.py --gui                                                   # GUI, same private dir
```

---

## 1. Body: MakeHuman through MPFB 2

| What | Source | Licence | On disk |
|---|---|---|---|
| **MPFB 2.0.18** (MakeHuman Plugin For Blender, Blender extension, build 20261010) | https://extensions.blender.org/add-ons/mpfb/, archive `add-on-mpfb-v2.0.18.zip`, sha256 `c075b3e9…2dad` (URL pinned in `fetch_people.py`). Code: https://github.com/makehumancommunity/mpfb2 | The add-on code is **GPL-3.0-or-later**. We do not ship or modify its code; it is a tool. Its base mesh, targets, rigs and the humans it generates are **CC0**: https://static.makehumancommunity.org/about/license.html. Since the 2020 clarification, targets, proxies and the base mesh are CC0 graphical assets | `Data/Downloads/BlenderUser/extensions/user_default/mpfb/` (76 MB) |
| **MakeHuman asset packs** (14, all **CC0**), listed below | https://static.makehumancommunity.org/assets/assetpacks.html. Archives: `https://files.makehumancommunity.org/asset_packs/<pack>/<pack>_cc0.zip` (mirror `files2.`) | **CC0 1.0**. No CC-BY pack was taken | Extracted into MPFB's user data dir `Data/Downloads/BlenderUser/extensions/.user/user_default/mpfb/data/` (1.0 GB). The zips are deleted |

| Pack | Zip | Why we have it |
|---|---|---|
| `makehuman_system_assets` | 268 MB | Skins (young, middle-aged and old, 3 ethnicities), eyes (high-poly, low-poly, 9 colours), 12 eyebrows, 4 eyelashes, teeth, tongue, 11 hair styles, body proxies (`male_generic`, `male_muscle_13290`, `female_generic` and others), base clothes (`male_worksuit01`, casual suits) |
| `skins02` | 73 MB | Natural male skins: `jartur69_middleage/old_slavic_male_with_…_beard` (painted stubble/beard), `onlytheghosts_old_eurasian_male`, `mindfront_aksel_skin`, `toigo_light_skin_male_freckles/ginger/bronze`, `rehmanpolanski_skin_viking_tattoos` |
| `skins01` | 99 MB | Natural female skins (islander women, Ragnfríðr, Ylva, Ásdís, Gormlaith): `onlytheghosts_young/middle_aged/old_eurasian_female`, `toigo_light_skin_female_freckles/ginger`, `darthfurby_caucasian_female` |
| `bodyparts05` | 6 MB | Beards: `rehmanpolanski_beard_viking`, `rehmanpolanski_moustache_viking`, `wdg_scruffy_beard`, `grinsegold_beard_sigmund_wip` |
| `hair01` | 217 MB | Braids for Norse women (`elvs_double_mh_braid`, `elvs_french_braid_variation`, `elvs_unkempt_french_braid`, `elvs_reverse_french_braid_bun`), `cortu_short_messy_hair`, `rehmanpolanski_hair_bun_brown`, `o4saken_long01` |
| `eyebrows01`, `eyelashes01` | 11 MB, 3 MB | Mindfront eyebrows (14) and eyelashes |
| `shirts01` | 23 MB | `toigo_fisherman_sweater`, `elvs_crude_t-shirt_male`: base layers to re-texture as wadmal |
| `pants01` | 21 MB | `toigo_wool_pants`: base for wadmal breeks |
| `shoes01` | 79 MB | `culturalibre_male_boots`, `culturalibre_hero_boots_1-5`, `toigo_ankle_boots_male`, `toigo_mj_cloth_shoes`: bases for sealskin boots |
| `gloves01` | 3 MB | `culturalibre_hero-heroine_gloves_*`, `toigo_gloves_*`: bases for mitts and rope-guard sleeves |
| `masks01` | 4 MB | `culturalibre_hero-heroine_hood_1/2`: bases for the sealskin hood |
| `system_clothes_materials01`, `system_hair_materials01` | 46 MB, 83 MB | Alternative clothes and hair materials (natural hair colours) |

### Verified headless

`Tools/People/mpfb_smoke.py` was run under `run_blender.py` (Blender 4.5.2, `-b`) and took 47 s.

- **What it builds.** One islander man: male, age 0.62, muscle 0.62, weight 0.55, mostly Caucasian. It uses:
  - the **`game_engine` rig**: 53 bones with UE4-mannequin names (`Root pelvis spine_01..03 neck_01 head clavicle_l upperarm_l lowerarm_l hand_l` + 15 finger bones per hand, `thigh_l calf_l foot_l ball_l`, …);
  - the `ENHANCED_SSS` skin `jartur69_middleage_slavic_male…`, high-poly eyes with procedural eye material, `eyebrow010`, `eyelashes02`, teeth, tongue and hair `short02`;
  - `rehmanpolanski_beard_viking`, `toigo_fisherman_sweater`, `toigo_wool_pants` and `culturalibre_male_boots`.
- **What it outputs.** It renders three EEVEE views and exports FBX (3.1 MB) and GLB (28 MB) to `Data/People/smoke/`. All assets are skinned to the rig through Armature modifiers.
- **Sizes.** The body is 36,972 tris. The whole figure with clothes and hair is 93,772 tris, without a proxy and before LOD; the boots alone are 30.8k. The body is 1.70 m at height 0.55, so the 1.78 m hunters need height ≈ 0.75.
- **Fixes needed.** The renders are recognisably human and correctly proportioned. Before integration:
  - the skin reads pale and waxy in neutral light;
  - the trouser cuffs clip through the boot tops (needs `delete_group` masks or a boots-over-trousers fit);
  - the sweater hem shows the pants' belt geometry.
- **Known cosmetic errors.** MPFB logs node-socket errors for its procedural eye group on Blender 4.5: "Found an input name which didn't exist as socket: Scale". The eyes still render.

### Retarget aids already in MPFB

- **`cmu_mb` rig.** MPFB ships `rig.cmu_mb.json` + `weights.cmu_mb.json`, a CMU/MotionBuilder-named rig. That is a direct route to drive a MakeHuman body with the CMU BVHs before remapping to `game_engine`.
- **Other rigs.** It also has `mixamo`, `default`, `openpose` and Rigify rigs.

---

## 2. Motion: real recorded human motion

Three sources, 427 BVH files, 562 MB (`Data/Downloads/People/`). Every clip is a real capture of a human performer. None is keyframed or synthesised.

| Source | Licence (verified on the primary page) | What we take | Format on disk | Size |
|---|---|---|---|---|
| **CMU Graphics Lab Motion Capture Database**, http://mocap.cs.cmu.edu/ | Home page: "This data is free for use in research projects. **You may include this data in commercially-sold products, but you may not resell this data directly, even in converted form.**" The same page also says "This dataset of motions is free for all uses." Requested acknowledgement: see `PEOPLE_CREDITS.md`. Funded by NSF EIA-0196217 | **127 trials** from 30 subjects (list below) | Originals `cmu/asf_amc/<subj>.asf`, `<id>.amc`. Converted `cmu/bvh/cmu_<id>.bvh` (31 joints, cm, Y up, 120 or 60 fps) by `Tools/People/amc2bvh.py` | 269 MB |
| **100STYLE** (Ian Mason, Sebastian Starke, Taku Komura, *Real-Time Style Modelling of Human Locomotion via Feature-Wise Transformations and Local Motion Phases*, ACM CGIT 2022), https://ianxmason.github.io/100style/, Zenodo https://zenodo.org/records/8127870 | **CC BY 4.0** (project page and Zenodo record). Attribution required | **64 BVH** + `Frame_Cuts.csv` + `Dataset_List.csv`. All 8 Neutral movement types; `FW`, `ID`, `TR1` (+`FR` where useful) of 18 styles | `style100/<Style>_<Type>.bvh`. XSens, 60 fps, 28-bone skeleton (Hips, Chest..Chest4, Neck, Head, Collar/Shoulder/Elbow/Wrist, Hip/Knee/Ankle/Toe), cm. Trim with `Frame_Cuts.csv`: each file starts and ends in a T-pose | 262 MB |
| **ACCAD Open Motion Project** (The Ohio State University), https://accad.osu.edu/research/motion-lab/system-data | **CC BY 3.0 Unported**: "Open Motion Project by ACCAD/The Ohio State University is licensed under a Creative Commons Attribution 3.0 Unported License." Attribution required | `Male1_bvh.zip` (69), `Male2_bvh.zip`, keeping only the general/locomotion takes `Male2_[ABCD]*` (86 of 149; martial arts dropped), `Female1_bvh.zip` (81). Plus the three take-list PDFs | `accad/bvh/{Male1,Male2,Female1}/*.bvh`. 120 fps, 22 joints (Hips, ToSpine, Spine, Spine1, Neck, Head, Shoulder/Arm/ForeArm/Hand, UpLeg/Leg/Foot/ToeBase), cm | 30 MB |

**How the downloads are reached**
- **100STYLE.** Zenodo refused this network ("403 unusual traffic"). The script therefore uses the per-file Google Drive links published on the author's page: the same files under the same licence, one by one, so only the clips we need are downloaded. Each file is checked to start with `HIERARCHY`.
- **CMU.** CMU's own converted BVHs (the cgspeed MotionBuilder release) come only as large bundles. Instead the script downloads the original ASF/AMC per trial and converts it exactly: no filtering, no resampling.

### amc2bvh conversion (checked)

- **What it does.** Every ASF bone becomes a BVH joint with identity rest. Local rotation = C·M·C⁻¹, where C is the bone's `axis` and M its dof rotation, both Rz·Ry·Rx. The root translation is taken from the AMC. The unit (1/0.45 in) is converted to cm.
- **How it was checked.** Converted 07_01 (walk) renders as a correct walk:
  - heel strike;
  - knee flexion in stance;
  - opposite arm swing;
  - about 23° shoulder-vs-hip counter-rotation;
  - pelvis bob ≈ 10 cm (CMU root marker);
  - 1.36 m/s.

### Clip list (by need)

The full list with descriptions, frame rates and review notes is in `Tools/People/mocap_clips.json`. Clips marked ✔ were rendered as contact sheets (`Data/People/MocapReview/*.png`, made by `Tools/People/mocap_sheet.py`) and judged by eye.

| Need | CMU trials | 100STYLE | ACCAD |
|---|---|---|---|
| Idle standing, weight shift | 141_20 waiting, 139_02 shifting weight, 77_02 standing, 137_28 normal wait, 137_32 old-man wait, 137_41 strong-man wait, 40_10 wait for bus, 82_08 stand still | Neutral_ID ✔ (very still), ArmsFolded_ID, ArmsBehindBack_ID, Akimbo_ID, Proud_ID, Old_ID, Heavyset_ID … (18 styles' ID) | **Male2_A2_Sway ✔ (best weight shift)**, Male1/Female1 A1 Stand, A2 Sway, A3 Swing; Female1_D2_Wait |
| Alert ready stance | 140_06 ✔, 140_07, 77_03 ready stance | | Male2_D1 StandToReady, D4 ReadyToRelax |
| Talk / gesture | 18_08 conversation, 138_11, 138_12 story | | Female1_D3_ConversationGestures |
| Walk, normal | 07_01 ✔, 08_01, 35_01, 16_15, 69_01, 82_11, 143_32, 141_19 | Neutral_FW ✔, ArmsBySide_FW, Proud_FW | B3 Walk ×3, B1 StandToWalk, B2 WalkToStand |
| Walk, slow / patrol / careful | 07_04, 08_04, 16_33, 104_35, 132_45; 77_25, 77_26, 77_28, 91_18 careful walk, looking around | ArmsBehindBack_FW, InTheDark_FW, Followed_FW (glances back), LookUp_FW (watching the sky) | |
| Walk, tired / old / hurt | 82_10 sad, 137_33 old man, 142_05 depressed | Old_FW, Depressed_FW, LimpLeft_FW, Heavyset_FW | |
| Walk carrying | 70_03, 70_05 suitcase, 143_10 ✔, 143_11, 143_13 pick up and carry, 79_25 heavy box, 69_69 | BentForward_FW (load on back) | B19 WalkToPickUpBox, B20 WalkWithBox, B21 PutDownBox, A5 PickUpBox, A6 LiftBox |
| Jog / run | 35_17, 35_22, 16_35, 16_08 run-stop, 143_01-03 run, run-to-stop, start-run, 127_04 walk-to-run, 127_05 quick stop | Neutral_FR, Rushed_FR, Crouched_FR | C1-C27 (starts, stops, turns, with box) |
| Turn in place / walk turns | 69_13, 69_16 ✔, 69_17, 69_18, 69_19; 16_17, 16_19, 69_20, 69_24, 69_28, 69_31 | Neutral_TR1 | B9-B16 (45/90/135/180 turns), E1/E2 TurnAround (Male2) |
| Crouch / creep | 77_14, 77_15, 77_29 ✔, 77_30, 77_34, 139_29, 139_31, 143_41, 142_22 | Crouched_FW/ID, InTheDark_FW | A7 Crouch, B24 WalkToCrouch, B25 CrouchToWalk, C26/C27 |
| Alert look-around | 77_01, 77_04, 77_05, 139_01, 139_03, 139_26, 77_06 search ground, 139_06 | LookUp_ID, Followed_ID | A4 LookAround |
| Overhand throw (net cast) | **143_20 ✔ wind-up + full overhand throw**, 143_22 ✔, 141_11 ✔ (weak toss), **79_34 ✔ two-hand overhead cast**, 80_12 | | |
| Two-hand heave / pull | **81_07 ✔, 81_08 ✔**, 81_09 drag heavy object, 62_21 coiling a rope | | |
| Kneel and stand | **23_03 ✔ kneels by a seated person, rises**, 22_03 (the seated partner), 77_08, 139_07 | | A7 Crouch |
| Sit on ground / log + eat | **82_05 ✔ sitting on ground**, 13_04, 13_05, 14_30 sit on stepstool (log height), 143_18, 143_19 sit down and get up, **79_12 ✔ eating (seated)**, 79_15, 79_42, 80_24, 79_38, 80_40 drinking | | |
| Fall backward, lie, prop up, get up | **90_18 ✔ fall backwards onto the back**, 90_17 slip, 90_16 fall on face, 77_16, 77_18 lie down, get up, 139_16, 139_18, 140_01, 140_03, **140_08 ✔ lying on back → sit up → crouch → stand**, 140_09 | | A8 CrouchToLie, A9 Lie, A10 LieToCrouch |
| Point / wave / call out | **13_27 ✔**, 13_26, 14_24 direct traffic, wave, point; 141_16, 143_25 wave; 139_25 giving directions | Waving_FW/ID | |
| Pole and work (islander life) | 143_28 push broom, 80_19, 80_34 rake, 79_04 digging (peat), 79_01 chopping wood, 79_95 rowing, 79_05 sewing | **WalkingStickRight/Left_FW ✔ (walking with a staff)** | |

### Measured on the review sheets

`mocap_sheet.py` prints these metrics.

| Clip | Foot-plant slide | Shoulder/hip twist | Other |
|---|---|---|---|
| 100STYLE walk | 1.5-3.3 cm/s | 14° | Pelvis bob 3 cm |
| ACCAD Sway idle | 2 cm/s | 11° | Hip shift visible in the front view |
| CMU clips | 2.5-7 cm/s | 13-53° | |

- **CMU noise.** The CMU values include CMU's known foot-marker noise. Foot locking (IK plant) in the retarget step will remove it.
- **100STYLE idle.** `Neutral_ID` is nearly motionless: 0.1 cm pelvis travel, 1° twist. Use ACCAD `*_A2_Sway` and CMU `139_02` / `141_20` for idle variety.

---

## 3. Gaps (not covered by any commercial-OK capture we found)

1. **Walking with a pole carried on the shoulder.**
   - Have: `WalkingStick*` (staff planted in hand), `143_28` push-broom, and the walks.
   - Missing: a long pole carried slanted over the shoulder.
   - Plan: a locomotion clip with an upper-body layered pose (spine and shoulders from a held-pole pose, arms locked to the pole by two-hand IK).
2. **Rope heave, hand over hand, from a standing braced stance.**
   - Have: 81_07, 81_08 and 81_09 haul or drag a heavy object from low; 62_21 coils rope.
   - Missing: a standing tug-of-war cycle. It may need a short cycle cut from 81_08, plus hand IK onto the rope.
3. **The Tíund net throws themselves.**
   - Have: real overhand throws (143_20, 143_22) and a two-hand overhead cast (79_34).
   - Missing: a fishermen's side-swing cast-net throw. Use these as the base, with the wind-up and release timed to the game's 0.8 s wind-up.
4. **Lying propped on one elbow, hand to the head (the knocked-down man).**
   - Have: the fall (90_18), lying, and the get-up (140_08 passes through sitting).
   - Missing: a held prop-on-elbow pose. It should be a short pose authored from 140_08's early frames, with breathing added.
5. **Fingers.**
   - CMU has a single `lfingers`/`lthumb` joint per hand, 100STYLE ends at the wrist, and ACCAD at `Hand`.
   - Grip poses (rope, pole, net, horn, bowl) must be authored on the `game_engine` finger bones.
6. **Performers.** Each source is a few performers: 100STYLE has one male, ACCAD two male and one female, CMU many. Female motion comes mainly from ACCAD Female1. Mirroring and small timing offsets per character will hide repetition in a crowd.
7. **Face.** No facial capture. Faces and expressions are M7 (MetaHuman).
8. **Three skeletons.** CMU (31 joints), 100STYLE (23), ACCAD (22). All need retargeting to the MPFB `game_engine` rig, which is UE-mannequin-like. This is the next step; MPFB's `cmu_mb` rig can help for CMU.

### Rejected or not used

- **Mixamo.** Adobe login and terms.
- **Ubisoft LAFAN1.** CC BY-NC-ND.
- **Bandai Namco Research Motion dataset.** CC BY-NC-ND.
- **AMASS** and everything derived from it (HumanML3D, BABEL). Non-commercial, even though AMASS contains CMU and ACCAD. We use the original CMU and ACCAD releases under their own terms.
- **ZEGGS, Motorica dance, Embody3D, Nymeria.** Non-commercial.
- **MakeHuman CC-BY packs** (hair02/03, shirts02, …). Allowed, but not needed: everything taken is CC0.
- **The 100STYLE "retargeted to a skinned character" release (Daniel Holden).** Not needed; we retarget ourselves.

---

## 4. Disk use

| Path | Size | Notes |
|---|---|---|
| `Data/Downloads/People/` (mocap + manifest) | 562 MB | Gitignored (`Data/Downloads/`) |
| `Data/Downloads/BlenderUser/` (MPFB 76 MB + packs 1.0 GB + private prefs) | 1.1 GB | Gitignored (`Data/Downloads/`) |
| `Data/People/` (smoke-test exports and the mocap review sheets) | 77 MB | **Not ignored yet**, see below |
| **Total new data** | **≈ 1.75 GB** | Budget 4 GB |

**`.gitignore` entries needed (not edited, per instructions):**

```
# People pipeline outputs (regenerate with Tools/People/*)
Data/People/smoke/
Data/People/MocapReview/
Data/People/*.glb
Data/People/*.fbx
Data/People/*.blend
Data/People/Previews/
```

## 5. Files

- `Tools/People/fetch_people.py`: fetch, verify (`--check`), list.
- `Tools/People/mocap_clips.json`: the clip list, uses and review notes.
- `Tools/People/amc2bvh.py`: CMU ASF/AMC → BVH, standard library only.
- `Tools/People/run_blender.py`: Blender with the private user dir.
- `Tools/People/mpfb_smoke.py`: headless MPFB human, rendered and exported.
- `Tools/People/mocap_sheet.py`: BVH contact sheet and animator metrics.
