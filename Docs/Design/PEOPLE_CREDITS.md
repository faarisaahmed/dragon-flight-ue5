# GESTR: People credits (bodies and motion capture)

This file lists every third-party source the people pipeline uses (`Tools/People/`): human bodies, skins, hair, clothes and motion capture. Each entry has its licence and the credit we owe. Sources, versions, hashes and how to fetch them again are in `PEOPLE_SOURCES.md`.

**Rules**
- **Licences.** Only sources whose licence allows use in a commercially distributed game: CC0, CC BY, public domain, or the CMU database terms. **No NC, no ND, no Mixamo, no LAFAN1, no Bandai Namco.**
- **Nothing raw is committed.** No downloaded asset or capture file is committed. Everything is fetched by `Tools/People/fetch_people.py` into `Data/Downloads/` (gitignored). The game ships only meshes, textures and animations derived from them.
- **No resale.** We never redistribute the CMU data as data: no mocap packs, no BVH downloads. It ships only inside the game's animations (CMU terms).

Fetched 2026-12-01.

---

## Credits for the game's credits screen

The CC BY credits (100STYLE, ACCAD) are **required**. The CMU line is the acknowledgement CMU asks for. The MakeHuman lines are courtesy credits for CC0 work.

> Motion capture: data obtained from mocap.cs.cmu.edu, the Carnegie Mellon University Graphics Lab Motion Capture Database; the database was created with funding from NSF EIA-0196217. Motion capture adapted (retargeted and edited) from the 100STYLE Dataset by Ian Mason, Sebastian Starke and Taku Komura (ianxmason.github.io/100style), licensed CC BY 4.0 (creativecommons.org/licenses/by/4.0/), and from the Open Motion Project by ACCAD / The Ohio State University (accad.osu.edu), licensed CC BY 3.0 (creativecommons.org/licenses/by/3.0/).
>
> Human bodies made with MakeHuman and MPFB (makehumancommunity.org; assets CC0). Skins, hair, beards and clothing from the MakeHuman community asset repository (CC0) by blindsaypatten, bobby_03, bogdan666, callharvey3d, Cortu, culturalibre, CutOff3D, dariush086, darthfurby, Elvaerwyn, Faydaen, flower-angel, grinsegold, jartur69, Joel Palmius, ken1138, learning, littleright, MargaretToigo, Mindfront, MTKnife, namuhekam, Nyloseth, OnlyTheGhosts, punkduck, RehmanPolanski, saltycowdawg, scailman, skalldyrssuppe, sonntag78, spreadcore and WDG.

When the final character list is fixed, the courtesy list may be cut down to the authors whose assets actually ship. The required lines must stay.

---

## Motion capture

| Source | Licence | Credit required | What we use |
|---|---|---|---|
| **CMU Graphics Lab Motion Capture Database**, http://mocap.cs.cmu.edu/ | "This data is free for use in research projects. You may include this data in commercially-sold products, but you may not resell this data directly, even in converted form." The home page also says "This dataset of motions is free for all uses." | Acknowledgement requested: "The data used in this project was obtained from mocap.cs.cmu.edu. The database was created with funding from NSF EIA-0196217." | 159 trials from 34 subjects (127 + 24 added in crit round 1 + 8 in crit round 2: 76_11 and 76_09 backward steps, 142_16 and 142_17 'scared', 22_12 and 23_12 stumbles, 16_57 run to a stop, 13_09 drinking; of these 76_11, 142_16 and 16_57 ship; crit round 3 adds no downloads but now also ships 137_41 'strong man wait', 139_18 get up from the ground, 143_20 catch and throw and 16_56 run/jog) (`Tools/People/mocap_clips.json`): idles, walks, runs, turns, creeping, looking around, throws, hauling, kneeling, sitting and eating, falls and get-ups, pointing and waving, everyday work. Converted from the original ASF/AMC by `Tools/People/amc2bvh.py` |
| **100STYLE**, Ian Mason, Sebastian Starke, Taku Komura. *Real-Time Style Modelling of Human Locomotion via Feature-Wise Transformations and Local Motion Phases*, Proc. ACM Comput. Graph. Interact. Tech. 5(1), 2022, doi:10.1145/3522618. https://ianxmason.github.io/100style/ , https://zenodo.org/records/8127870 | **CC BY 4.0** | **Yes**: "100STYLE dataset by Ian Mason, Sebastian Starke and Taku Komura (CC BY 4.0)". Note on changes: retargeted and edited | 64 BVH: Neutral (all movement types) and the walk, idle and transition files of 18 styles (Old, Heavyset, InTheDark, Crouched, Followed, LookUp, Depressed, Rushed, WalkingStickLeft/Right, Proud, Waving, LimpLeft, BentForward, ArmsBehindBack, ArmsFolded, Akimbo, ArmsBySide) |
| **ACCAD Open Motion Project**, The Ohio State University, https://accad.osu.edu/research/motion-lab/system-data | **CC BY 3.0 Unported** | **Yes**: "Open Motion Project by ACCAD / The Ohio State University (CC BY 3.0)". Note on changes: retargeted and edited | Male1 (69), Male2 general and locomotion (86; martial arts not used) and Female1 (81) BVH: stand and sway idles, look-around, crouch, lie down and get up, walks, runs and turns with starts and stops, carrying a box, conversation gestures |

### What the clip library ships (`Tools/People/retarget.py`, `Data/People/anims.json`)

78 clips (crit round 3) are retargeted onto the MPFB `game_engine` skeleton and edited: foot locking, loops (two or more gait cycles), trims, time warps and reversed playback, spliced chains, levelled gaze, authored finger poses (a relaxed curled hand on every clip; grips on the pole, rope, horn and nets; pointing, cupped), arm IK onto props (the fleyg pole, the hand-net whirl, the throw-net, the horn, a walking stick, a creel, a rope), palm turns, aim-offset poses, toe limits, additive breathing, arm swing, twitches and finger life, weight-shift scaling, braced stances, buttocks-first knock-down legs, impact bounce and head whip, reduced heel kick, small speed retimes, crit round 3 cadence retimes with stride warping, calm stand layers (capped sway, authored weight shifts, levelled head), arm-carriage edits, a sit-before-lying knock-down beat, mirrored copies (one throw mirrored to the right hand), pose grafts, settles and blends into the next clip, and root motion. That covers the "note on changes" the CC BY licences ask for. Windows are seconds into the take. The clips use all three sources, so all three credit lines above are required.

| Clip | Take | Window | Licence |
|---|---|---|---|
| `idle` | 100STYLE Neutral_ID | 15.35-26.83 s | 100STYLE, CC BY 4.0 |
| `idle_b` | ACCAD Male1_A4_LookAround | 0.87-9.87 s | ACCAD, CC BY 3.0 |
| `idle_c` | 100STYLE ArmsBySide_ID | 11.70-21.92 s | 100STYLE, CC BY 4.0 |
| `idle_wait` | CMU 137_41 | 35.51-42.13 s | CMU (acknowledgement) |
| `idle_f` | ACCAD Female1_A04_Look | 7.40-13.60 s | ACCAD, CC BY 3.0 |
| `idle_old` | 100STYLE Old_ID | 20.63-31.73 s | 100STYLE, CC BY 4.0 |
| `guard` | 100STYLE Proud_ID | 10.12-19.25 s | 100STYLE, CC BY 4.0 |
| `guard_net` | ACCAD Male2_A4_LookAround | 0.97-9.59 s | ACCAD, CC BY 3.0 |
| `idle_pole` | 100STYLE Akimbo_ID | 9.57-20.48 s | 100STYLE, CC BY 4.0 |
| `fidget_scratch` | CMU 40_10 | 19.40-22.40 s | CMU (acknowledgement) |
| `fidget_belt` | CMU 40_10 | 38.20-44.80 s | CMU (acknowledgement) |
| `fidget_look` | CMU 40_10 | 0.30-6.20 s | CMU (acknowledgement) |
| `fidget_f_stretch` | ACCAD Female1_D2_Wait | 7.00-11.60 s | ACCAD, CC BY 3.0 |
| `fidget_f_scratch` | ACCAD Female1_D2_Wait | 17.20-20.60 s | ACCAD, CC BY 3.0 |
| `look_scan` | ACCAD Male2_A4_LookAround | 3.17-12.18 s | ACCAD, CC BY 3.0 |
| `walk_slow` | CMU 16_16 | 0.46-2.87 s | CMU (acknowledgement) |
| `walk` | CMU 16_47 | 0.48-2.71 s | CMU (acknowledgement) |
| `walk_fast` | CMU 16_22 | 0.32-2.23 s | CMU (acknowledgement) |
| `walk_slow_b` | CMU 16_15 | 0.40-2.74 s | CMU (acknowledgement) |
| `walk_b` | CMU 16_58 | 0.34-2.53 s | CMU (acknowledgement) |
| `walk_fast_b` | CMU 16_21 | 0.37-2.28 s | CMU (acknowledgement) |
| `walk_c` | ACCAD Male2_B3_Walk | 1.32-3.33 s | ACCAD, CC BY 3.0 |
| `run` | ACCAD Male2_C3_Run | 0.20-1.77 s | ACCAD, CC BY 3.0 |
| `run_b` | ACCAD Male1_C03_Run | 0.20-1.50 s | ACCAD, CC BY 3.0 |
| `jog` | CMU 16_56 | 0.13-1.40 s | CMU (acknowledgement) |
| `jog_b` | CMU 16_35 | 0.21-1.01 s | CMU (acknowledgement) |
| `walk_slow_m` | CMU 16_16 (mirror of `walk_slow`) | 0.46-2.87 s | CMU (acknowledgement) |
| `walk_m` | ACCAD Male2_B3_Walk (mirror of `walk_c`) | 1.32-3.33 s | ACCAD, CC BY 3.0 |
| `walk_fast_m` | CMU 16_22 (mirror of `walk_fast`) | 0.32-2.23 s | CMU (acknowledgement) |
| `run_m` | ACCAD Male2_C3_Run (mirror of `run`) | 0.20-1.77 s | ACCAD, CC BY 3.0 |
| `jog_m` | CMU 16_56 (mirror of `jog`) | 0.13-1.40 s | CMU (acknowledgement) |
| `walk_stop` | CMU 16_33 | 0.67-2.37 s | CMU (acknowledgement) |
| `walk_start` | ACCAD Male2_B1_StandToWalk | 0.45-2.97 s | ACCAD, CC BY 3.0 |
| `walk_start_l90` | CMU 69_16 1.55-2.85 s + ACCAD Male2_B1_StandToWalk 0.70-2.97 s | (chain) | ACCAD, CC BY 3.0, CMU (acknowledgement) |
| `walk_start_r90` | CMU 69_18 1.00-2.45 s + ACCAD Male2_B1_StandToWalk 0.70-2.97 s | (chain) | ACCAD, CC BY 3.0, CMU (acknowledgement) |
| `walk_start_180` | CMU 69_16 1.55-4.75 s + ACCAD Male2_B1_StandToWalk 0.70-2.97 s | (chain) | ACCAD, CC BY 3.0, CMU (acknowledgement) |
| `turn_90_l` | CMU 69_16 | 1.55-3.35 s | CMU (acknowledgement) |
| `turn_90_r` | CMU 69_18 | 1.00-2.75 s | CMU (acknowledgement) |
| `turn_180_l` | CMU 69_16 | 1.55-5.35 s | CMU (acknowledgement) |
| `turn_180_r` | CMU 69_18 | 2.55-5.55 s | CMU (acknowledgement) |
| `jog_start` | ACCAD Male2_C1_StandToRun | 0.50-3.60 s | ACCAD, CC BY 3.0 |
| `run_stop` | CMU 16_57 | 0.00-1.50 s | CMU (acknowledgement) |
| `walk_f` | ACCAD Female1_B03_Walk1 | 2.87-5.37 s | ACCAD, CC BY 3.0 |
| `walk_f_m` | ACCAD Female1_B03_Walk1 (mirror of `walk_f`) | 2.87-5.37 s | ACCAD, CC BY 3.0 |
| `run_f` | ACCAD Female1_C05_WalkToRun | 4.10-4.90 s | ACCAD, CC BY 3.0 |
| `walk_old` | 100STYLE WalkingStickRight_FW | 11.50-14.30 s | 100STYLE, CC BY 4.0 |
| `walk_pole` | ACCAD Male1_B3_Walk | 2.07-4.33 s | ACCAD, CC BY 3.0 |
| `creep` | 100STYLE Crouched_FW | 10.38-12.87 s | 100STYLE, CC BY 4.0 |
| `walk_careful` | 100STYLE InTheDark_FW | 40.38-42.82 s | 100STYLE, CC BY 4.0 |
| `walk_amble` | 100STYLE Neutral_FW | 8.65-11.33 s | 100STYLE, CC BY 4.0 |
| `carry` | CMU 70_05 | 4.03-6.74 s | CMU (acknowledgement) |
| `rope_haul` | 100STYLE Heavyset_ID | 16.03-24.42 s | 100STYLE, CC BY 4.0 |
| `drag` | CMU 81_08 | 5.58-8.25 s | CMU (acknowledgement) |
| `sit` | CMU 82_05 | 2.19-6.40 s | CMU (acknowledgement) |
| `eat` | CMU 79_12 | 6.67-11.80 s | CMU (acknowledgement) |
| `work_coil` | CMU 62_21 | 13.03-25.20 s | CMU (acknowledgement) |
| `kneel_tend` | CMU 23_03 | 2.38-3.78 s | CMU (acknowledgement) |
| `kneel_down` | CMU 23_03 | 0.30-1.45 s | CMU (acknowledgement) |
| `kneel_up` | CMU 23_03 | 3.90-5.50 s | CMU (acknowledgement) |
| `sleep` | ACCAD Male2_A9_Lie | 1.10-2.97 s | ACCAD, CC BY 3.0 |
| `net_throw` | CMU 143_20 (mirrored to the right hand) | 2.90-5.20 s | CMU (acknowledgement) |
| `net_cast` | CMU 79_34 | 1.90-5.20 s | CMU (acknowledgement) |
| `heave` | CMU 81_07 | 0.40-3.40 s | CMU (acknowledgement) |
| `horn_blow` | CMU 79_38 | 3.00-7.70 s | CMU (acknowledgement) |
| `stagger_back` | CMU 76_11 | 0.40-2.20 s | CMU (acknowledgement) |
| `stagger_l` | ACCAD Male1_C24_QuickSideStepLeft | 1.17-2.70 s | ACCAD, CC BY 3.0 |
| `stagger_r` | ACCAD Male1_C25_QuickSideStepRight | 1.17-2.70 s | ACCAD, CC BY 3.0 |
| `cower_in` | CMU 142_16 | 32.70-34.20 s | CMU (acknowledgement) |
| `cower` | CMU 142_16 (held pose from `cower_in`) | 32.70-34.20 s | CMU (acknowledgement) |
| `fall_back` | CMU 76_11 0.45-1.45 s + CMU 90_18 0.45-2.30 s | (chain) | CMU (acknowledgement) |
| `lie_breathe` | CMU 76_11 0.45-1.45 s + CMU 90_18 0.45-2.30 s (held pose from `fall_back`) | (chain) | CMU (acknowledgement) |
| `lie_stir` | CMU 140_09 | 0.00-1.55 s | CMU (acknowledgement) |
| `lie_propped` | CMU 140_09 (held pose from `lie_stir`) | 0.00-1.55 s | CMU (acknowledgement) |
| `lie_sink` | CMU 140_09 | 0.00-1.55 s | CMU (acknowledgement) |
| `get_up` | CMU 139_18 | 0.80-7.10 s | CMU (acknowledgement) |
| `point_shout` | CMU 14_24 | 2.00-2.66 s | CMU (acknowledgement) |
| `point_aim` | CMU 14_24 (aim poses from `point_shout`) | 2.00-2.66 s | CMU (acknowledgement) |
| `call_wave` | CMU 13_27 | 17.40-19.80 s | CMU (acknowledgement) |

## Bodies, skins, hair and clothing

| Source | Licence | Credit | What we use |
|---|---|---|---|
| **MPFB 2.0.18** (MakeHuman Plugin For Blender), Joel Palmius and the MakeHuman community. https://extensions.blender.org/add-ons/mpfb/ , https://github.com/makehumancommunity/mpfb2 | Add-on code **GPL-3.0-or-later**. Used as a tool only: not modified, not shipped. Base mesh, targets, rigs and generated humans **CC0** (https://static.makehumancommunity.org/about/license.html) | Courtesy | Generating the human bodies with the `game_engine` rig |
| **MakeHuman system assets** (`makehuman_system_assets`), the MakeHuman team | **CC0** | Courtesy | Skins, eyes, eyebrows, eyelashes, teeth, tongue, hair, proxies, base clothes |
| **MakeHuman community asset packs**: `skins01`, `skins02`, `bodyparts05`, `hair01`, `eyebrows01`, `eyelashes01`, `shirts01`, `pants01`, `shoes01`, `gloves01`, `masks01`, `system_clothes_materials01`, `system_hair_materials01`. https://static.makehumancommunity.org/assets/assetpacks.html | **CC0** (every asset in these packs is listed as CC0 on its pack page) | Courtesy, to the authors listed below | Natural skins, beards, braids and hair, eyebrows, base garments and boots, re-textured for wadmal, sealskin and walrus hide |

Asset authors by pack (from the pack pages):
- `skins01`: blindsaypatten, bobby_03, callharvey3d, CutOff3D, darthfurby, flower-angel, MargaretToigo, Nyloseth, OnlyTheGhosts, saltycowdawg, skalldyrssuppe, spreadcore.
- `skins02`: jartur69, ken1138, MargaretToigo, Mindfront, OnlyTheGhosts, RehmanPolanski.
- `bodyparts05` (beards): culturalibre, grinsegold, RehmanPolanski, WDG.
- `hair01`: Cortu, culturalibre, Elvaerwyn, Faydaen, learning, littleright, MargaretToigo, punkduck, RehmanPolanski, sonntag78.
- `eyebrows01`, `eyelashes01`: Mindfront.
- `shirts01`: Elvaerwyn, Joel Palmius, MargaretToigo, namuhekam, skalldyrssuppe.
- `pants01`: Cortu, MargaretToigo.
- `shoes01`: Cortu, culturalibre, grinsegold, MargaretToigo, scailman.
- `gloves01`: culturalibre, learning, MargaretToigo.
- `masks01`: culturalibre, Joel Palmius.
- `system_clothes_materials01`: MargaretToigo.
- `system_hair_materials01`: bogdan666, culturalibre, dariush086, Joel Palmius, MargaretToigo, MTKnife.

### What the M2 cast actually ships (`Tools/People/build_people.py`, `Tools/People/cast.json`)

Every third-party asset in the nine M2 characters is CC0. The garments, kit, iron, mail, cord, felt and hide (all their geometry and textures) are original, generated by our scripts (`people_geo.py`, `people_tex.py`). No third-party clothing mesh or texture ships.

| Asset (MPFB data dir) | Pack | Author | Used on |
|---|---|---|---|
| MakeHuman base mesh, `game_engine` rig and weights, detail targets | system | MakeHuman team (Data Collection AB) | all |
| `high-poly` eyes; eye textures `grey`, `lightblue`, `brownlight`, `bluegreen`, `brown`, `blue` | system | MakeHuman team | all (cornea shell removed) |
| eyebrows `eyebrow001/008/009/010/012`; eyelashes `eyelashes01/02` | system | MakeHuman team | all (fix round 1: straight, heavier brows and short lashes on the men) |
| skins `middleage_caucasian_male`, `old_caucasian_male`, `young_caucasian_male2`, `middleage_caucasian_female` | system | MakeHuman team | lag-leader, horn-man, smoke-man, Gaelic woman |
| skins `toigo_light_skin_male_ginger`, `toigo_light_skin_male_freckles`, `toigo_light_skin_female_freckles` | skins01/02 | MargaretToigo | net-thrower, watch, fisher-girl |
| skins `jartur69_middleage_slavic_male_with_genitals_and_beard`, `jartur69_old_slavic_male_with_genitals_and_beard` | skins02 | jartur69 | throw-netter, old crofter (only the head and hands are visible; the rest of the body is removed under the clothes) |
| beards `rehmanpolanski_beard_viking`, `rehmanpolanski_moustache_viking` | bodyparts05 | RehmanPolanski | lag-leader, old crofter; throw-netter |
| beard `grinsegold_beard_sigmund_wip` | bodyparts05 | grinsegold | horn-man, net-thrower |
| hair `braid01`, `short04` | system | MakeHuman team | fisher-girl; old crofter |

The skin, hair and beard textures are re-coloured and re-baked (tone, weathering, pores) by the build.

Note (fix round 1): the `.mhclo` files of several community assets, including `grinsegold_beard_sigmund_wip`, carry MakeClothes' boilerplate header line `# license AGPL3` (also the `.obj` files of `rehmanpolanski_beard_viking` and `rehmanpolanski_moustache_viking`, whose `.mhclo` say CC0). The pack pages list these assets as CC0 (see above). Before ship, confirm the CC0 status on each asset's page and keep a dated copy of it. The fisher-girl stays on the system `braid01` (CC0 in its own header) rather than the community `elvs_double_mh_braid`, whose header also says AGPL3.

Shorter courtesy line for the credits screen if the cast stays as it is:

> Human bodies made with MakeHuman and MPFB (makehumancommunity.org; CC0). Skins, beards and hair (CC0) by the MakeHuman team, MargaretToigo, jartur69, RehmanPolanski and grinsegold.

## Rejected

| Source | Why |
|---|---|
| Mixamo (Adobe) | Requires an Adobe login; its terms are not an open licence |
| Ubisoft La Forge LAFAN1 | CC BY-NC-ND 4.0 |
| Bandai Namco Research Motion dataset | CC BY-NC-ND 4.0 |
| AMASS, and HumanML3D / BABEL built from it | Non-commercial licence, although AMASS repackages CMU and ACCAD. We use the original releases instead |
| ZEGGS, Motorica Dance, Embody 3D, Nymeria | Non-commercial |
| MakeHuman CC-BY packs | Not needed. Everything taken is CC0 |
