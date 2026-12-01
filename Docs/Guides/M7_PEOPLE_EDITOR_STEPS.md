# M7 people: your MetaHuman + GASP editor session on the Mac mini

This guide is for **you**, the person at the keyboard of the Mac mini, working in the Unreal Editor GUI. It covers the part of ROADMAP **M7** ("People at the reference bar") that code cannot do. That means signing in, shaping faces, approving looks, painting cloth and checking retargets.

- **Machine.** Mac mini M4 Pro, 24 GB RAM, macOS 26, engine **UE 5.8.4** at `/Users/Shared/Epic Games/UE_5.8`, project at `~/Projects/dragon-flight-ue5`.
- **Fallback.** Use the Windows PC (UE 5.8) for anything the Mac cannot do. Each step says when that applies.
- **Disk.** The mini has about **49 GB free**. Every download is budgeted in §9. Keep at least **10 GB free at all times**, because shader compiles and saves fail badly on a full disk.
- **Sources.** ROADMAP M7 and Part A C3/C24/C27; STORY_BIBLE §5.1, §6.3, §7, §13-14; SYS_Tech §3.4-3.8; IMPL_M2 (`DragonPerson.h`, the `IDragonPersonBody` seam).

**Verified vs not.** Plugin names, Beta/Experimental flags and Mac support in §2 were read from the `.uplugin` files of the engine actually installed on the mini (5.8.4, 2026-12-01). MetaHuman Creator labels (**Presets**, **Head and Body**, **Materials**, **Hair and Clothing**, **Assembly**, **Create Full Rig**, **Download Texture Source**) come from Epic's 5.8 documentation. Anything marked **(check)** could not be confirmed. If what you see differs, take a screenshot and do what the step means, not what it literally says.

---

## 0. Ground rules for the whole session

1. **Original IP only.**
   - The people are the Tíund (the Tithe), a company of fishermen turned catchers, and the islanders of the Brimeyjar. Their look comes only from STORY_BIBLE §5.1, §6.3 and §7.
   - Nothing from any animated dragon film or TV franchise: no character likenesses, no "Viking school" cartoon proportions, no costume or helmet designs from them.
   - Do not base a face on a real person (actor, celebrity, friend's photo). Use Epic's presets plus your own sculpting.
2. **Never author these:**
   - horned helmets of any kind;
   - full-face iron masks, or face visors of whalebone slats (the visor was dropped in ROADMAP C3);
   - studded leather;
   - plate armour, skull motifs, or war paint;
   - fur-shouldered "barbarian chieftain" looks, or braided-beard warrior looks;
   - modern clothing from the MetaHuman wardrobe (hoodies, jeans, trainers) on anything that is saved for the game.
3. **Nobody dies.** Never record or keep death, stabbing, blade, or lethal-strike animations. Knock-downs end in breathing and a get-up (STORY_BIBLE §2.1, IMPL_M2 §7).
4. **Private only.** MetaHuman and Fab content may ship inside the game. It must not be redistributed on its own, so the people zips go to a **private** GitHub release (SYS_Tech §14, decision D3). Never upload `Content/People` anywhere public.
5. **Free content only in this session.** Do not buy anything yet. Paid packs wait for your answer to **Q2** (ROADMAP Part C).
6. **Before you start, tell Claude:**
   > "Editor session on the mini starting; hold all mini.sh runs until I say done."

   The editor and a Claude game run together will not fit in 24 GB. A `mini.sh sync` while the editor is open will also overwrite `DragonFlight.uproject` and `Config/*.ini` (see 0.7).
7. **Do not change Project Settings or the plugin list unless a step says so.**
   - `Tools/mini.sh sync` copies `DragonFlight.uproject` and `Config/*.ini` from the dev Mac over the mini's copies, so edits made in the mini's editor are lost at the next sync.
   - If the editor itself asks to change a setting (for example a MetaHuman "missing project settings" dialog offering skin cache or bone-influence settings), accept it, then **write it in your notes** (§7). Claude copies those changes into the repo before the next sync.
8. **Close everything else** on the mini: other UE projects, browsers with many tabs, and Claude's runs (0.6). Have only **one** UE project open at a time.

---

## 1. Session plan at a glance

| Part | What | Your time | Needs Claude first? |
|---|---|---|---|
| **A1** | Launcher: install **MetaHuman Creator Core Data** | 20-40 min (mostly download) | no |
| **A2** | Open DragonFlight lightly; verify plugins; sign in | 30-45 min | **yes**: Claude adds the M7 plugin list to `DragonFlight.uproject` and runs `mini.sh build` (§2.1) |
| **A3** | Author three MetaHumans: hood-man (warm-up), Kolbeinn, Mór | 8-16 h | no |
| **A4** | Assemble all three into `/Game/People/<castId>/` | 30-60 min | no |
| **A5** | GASP: create the sample project, run it, move it, migrate into DragonFlight | 2-3 h (plus downloads and shader compiles) | no |
| **A6** | Make `ABP_Person`, per-person retargeters, first retarget QA | 2-4 h | no |
| **A7** | Export the three bodies as FBX; final checkpoint; back up | 30 min | no |
| *(Claude)* | Gear, fitting, `-People` commandlet, first in-game people (§11) | ~7 Claude days | |
| **B1-B3** | Cloth painting, lookdev approval, retarget re-QA with gear on | 6-12 h | **yes**: Claude's first `-People` run |
| **C** *(optional, Q8)* | MetaHuman Animator body capture on the Windows PC | 6-15 h | Q8 answered "yes" |

Total for Session A: about **14-26 h**, which can be spread over several days. The order inside A3 is deliberate. The hood-man's face is mostly hidden by his cap, mail curtain and smoke-mask, so he is the cheap place to learn the tools before the two heroes.

---

## 2. Plugins

### 2.1 Before the session (Claude does this; you only check)

Plugins are listed in `DragonFlight.uproject`, which the dev Mac owns, so Claude adds them there and rebuilds. **Ask Claude:**

> "Add the M7 plugin list from Docs/Guides/M7_PEOPLE_EDITOR_STEPS.md §2.2 to DragonFlight.uproject and run mini.sh build."

When Claude says the build is green, go on to §2.3.

### 2.2 The list

Search for each one in **Edit > Plugins** by the term in the first column. "Mac" means the plugin's descriptor allows Mac, or has no platform restriction. All of this was read from the installed 5.8.4 engine.

| Search term | Plugin as shown (internal name) | Status in 5.8.4 | Mac | Why |
|---|---|---|---|---|
| `MetaHuman Creator` | **MetaHuman Creator** (`MetaHumanCharacter`) | Beta | yes (macOS since 5.7) | In-editor creation, rig, assembly. **Required.** Enabling it also turns on its dependencies (next row). |
| *(auto)* | **Groom** (`HairStrands`), **Chaos Outfit Asset** (Beta), **Chaos Cloth Asset**, **Dataflow**, **RigLogic**, **IK Rig**, **MetaHuman SDK**, **MetaHuman Animator** (`MetaHuman`), **Live Link**, **Texture Graph**, **Geometry Scripting** | mixed | yes | MetaHuman Creator's declared dependencies. Leave them on. **Groom is cards-only on Mac** (Epic's platform table: Mac = Cards). |
| `MetaHuman Core Tech` | **MetaHuman Core Tech** | release | yes | Shared MetaHuman runtime. Enable it if it is not already on **(check: a 5.8.4 Mac forum report enabled it by hand)**. |
| `Pose Search` | **Pose Search** (`PoseSearch`) | release | yes | Motion matching (GASP). **Required.** |
| `Chooser` | **Chooser** | release | yes | GASP picks its pose databases with Choosers. **Required.** |
| `Motion Warping` | **Motion Warping** | Beta | yes | Lines up net throws and pins (SYS_Tech §3.5). **Required.** |
| `Animation Warping` | **Animation Warping** | release | yes | Stride and orientation warping in GASP. **Required.** |
| `Blend Stack` | **Blend Stack** | release | yes | Used by GASP's motion-matching graph **(check: confirm against GASP's .uproject in §6.3)**. |
| `Locomotion Library` | **Animation Locomotion Library** | Beta | yes | GASP helper functions **(check, as above)**. |
| `PhysicsControl` | **PhysicsControl** (no space in its name) | release | yes | Knock-down and get-up blend (GASP 5.8). **Required.** |
| `Budget Allocator` | **Animation Budget Allocator** | release | yes | Animation LOD tiers (SYS_Tech §3.5, §13). |
| `Significance` | **Significance Manager** | release | yes | Tiering (SYS_Tech §13). |
| `Chaos Cloth` | **Chaos Cloth** | release, on by default | yes | Cloth simulation for hems and hoods. |
| `Motion Trajectory` | **Motion Trajectory** | **Experimental** | yes | Enable it **only if** GASP's `.uproject` lists it (§6.3). |
| `Python Editor Script` | **Python Editor Script Plugin** | already on | yes | `mh_build.py` later. Nothing to do. |

**Leave these OFF:**

| Plugin | Why off |
|---|---|
| **MetaHuman Crowd** | Experimental. ROADMAP C27 defers it to M9. |
| **MetaHuman Creator - UAF support** | Experimental and **Win64-only**. |
| **MetaHumanRuntime** | Experimental. |
| **Hair Card Generator** | Experimental. We use Epic's card grooms. |
| **Mover**, **Mover Examples** and the rest of the Mover family | Experimental. ROADMAP C24: people do not use the Character Movement Component (CMC) or Mover. GASP's own sample project may use Mover, which is fine **inside the GASP project only**. |
| **Groom strands for cinematics** | Not a plugin, a renderer feature. It works only on the Windows PC and is not needed in M7. |

### 2.3 Verify the plugins (A2; 10 min)

1. Open the project with a tiny map so the 16k-heightmap world does not load. In **Terminal** on the mini:
   ```
   open "/Users/Shared/Epic Games/UE_5.8/Engine/Binaries/Mac/UnrealEditor.app" --args ~/Projects/dragon-flight-ue5/DragonFlight.uproject /Engine/Maps/Entry
   ```
   If a dialog says modules are out of date and offers to rebuild, click **No**, close the editor, and ask Claude for `mini.sh build`.
2. **Edit > Plugins**. For each row of §2.2, type the search term and confirm the **Enabled** box is ticked.
3. If any box is unticked, **do not tick it here**. Tell Claude which one; Claude fixes the `.uproject` and rebuilds.
   - *Exception:* if the editor itself proposes enabling a dependency when you open a MetaHuman asset, accept it, restart, and note it in §7.
4. **Checkpoint CP2.** Save a screenshot of **Edit > Plugins** filtered on `MetaHuman` (Cmd+Shift+4, then drag) as
   `~/Projects/dragon-flight-ue5/Saved/People_Checkpoints/02_plugins.png`.
   Create the folder first with `mkdir -p ~/Projects/dragon-flight-ue5/Saved/People_Checkpoints`. Every later checkpoint goes in the same folder, named `NN_what.png`, so Claude can fetch it with `Tools/mini.sh fetch`.

---

## 3. Free Epic/Fab content: what to get, and what to avoid

### 3.1 Get these (all free, all from Epic)

| Item | Where | How it reaches this project | Size (budget) |
|---|---|---|---|
| **MetaHuman Creator Core Data** | Epic Games Launcher, as an install option of UE 5.8 | It installs into the engine folder (§4.1). Without it, the MetaHuman Creator plugin refuses to run. | The Launcher shows the size before **Apply** (check); budget 2-6 GB |
| **MetaHuman Creator presets, hair and beard card grooms, eyebrows and lashes** | Built into the plugin and Core Data | Nothing to download from Fab. You pick them inside the editor. | in Core Data |
| **Game Animation Sample Project (GASP)**, seller **Epic Games**, price **Free**, 500+ animations that Epic permits you to use and retarget in your own projects | Fab (fab.com), then the Launcher's **Fab Library** | It is a **complete project**: you **Create Project** from it (§6.1), then **Migrate** the parts we need into DragonFlight (§6.4). It is **not** "Add to Project". | Download ~5-6 GB (check the listing); about 10-12 GB once opened and shaders compile. It is deleted after A6 (§6.7). |
| **Texture sources for your three MetaHumans** | Downloaded by MetaHuman Creator from Epic's cloud (**Download Texture Source**) | Stored with each MetaHuman Character asset | 2K about 0.3 GB, 4K about 1 GB per character (estimates). **Never 8K.** |

### 3.2 Avoid these

- **Anything paid**, until Q2 is answered.
- **Third-party re-uploads of GASP** (for example "GASP animations retargeted to …, animations only" packs from other sellers). The licence is unclear, and the original is free from Epic.
- **Third-party "instant GASP character" tools.** Many are Windows-only, and Claude does that wiring in code.
- **Any Fab character, armour, or helmet pack sold as "Viking"** (horned or winged helmets, studded leather, fur-and-skull chieftains, cartoon proportions), and anything whose listing references a film or TV dragon franchise.
  - Later, paid **material** packs (worn leather, mail, wool) and plain **mocap** packs are fine to propose under Q2, because they carry no designs.
- **Quixel Megascans and Bridge** assets for people. Not needed, and the licensing changed in 2025.
- **MetaHuman Crowd samples.** Experimental, deferred (C27).

---

## 4. Launcher and sign-in (A1, A2)

### 4.1 Install MetaHuman Creator Core Data (20-40 min)

1. Quit the Unreal Editor if it is open.
2. Open **Epic Games Launcher** (in Applications) and sign in with your Epic account.
3. **Unreal Engine** (left column) > **Library** tab. On the **5.8** engine tile, click the small arrow beside **Launch** > **Options**.
4. Tick **MetaHuman Creator Core Data**. Read the size it shows and make sure it is less than your free space minus 10 GB.
   - Leave the other options as they are. The mini currently has *Templates and Feature Packs* and *Engine Source* installed; do not add platforms, debug symbols or starter content.
5. Click **Apply** and wait for the download and verify to finish.
   - The Launcher may also offer an engine **update** (5.8.4 to 5.8.x). Accepting is fine, but then tell Claude, because the project binaries must be rebuilt (`mini.sh build`) before the editor opens cleanly.
6. **Checkpoint CP1.** Take a screenshot of the Options dialog with Core Data ticked: `01_core_data.png`.

### 4.2 Sign in inside the editor (5 min)

1. Open DragonFlight as in §2.3 step 1.
2. The MetaHuman Creator toolbar has an **Authentication** button (you will see it in §5.2). The first time you open a MetaHuman Character asset, click it and sign in with the **same Epic account**. Auto-rig and texture download are cloud services and fail without it.
3. **Window > Fab** opens the Fab panel; sign in there too. You will not add anything from it in this session.

---

## 5. Authoring the three MetaHumans (A3, A4)

### 5.1 Cast ids and where things go

The cast id is the name the game knows a person by. It already exists in `Content/UI/Strings/Places.csv`, and Claude writes it into `Data/People/cast.json` in M7. **Use these ids exactly** (lower case, underscores):

| Cast id | Who | Tier | Rig | Texture source | Assembly quality |
|---|---|---|---|---|---|
| `hunt_hood` | a hood-man of the Tíund's net-lag (the first crew archetype; Python makes variations from it later) | crew | **Create Joints Only Rig** | **2K** | UE Optimized, **Medium** |
| `npc_kolbeinn` | Kolbeinn Netsmiðr, Hand of Nets | hero | **Create Full Rig** | **4K** | UE Optimized, **High** |
| `npc_mor` | Mór, beacon-keeper of Varðvík | hero | **Create Full Rig** | **4K** | UE Optimized, **High** |

Make these folders first. In the Content Browser, right-click > **New Folder**:
- `/Game/PeopleSrc/hunt_hood`, `/Game/PeopleSrc/npc_kolbeinn`, `/Game/PeopleSrc/npc_mor` (your editable sources);
- `/Game/People` (where the assembly writes).

The full naming contract is in §8.

### 5.2 The same steps for each character

Before you open any MetaHuman Character asset, run this console command **every time the editor starts**. Open the console with the backtick key ( ` ) in the main viewport, or use **Window > Output Log**, which has a command line at the bottom:
```
r.HairStrands.Raytracing 0
```
This is Epic's documented workaround for a 5.8 Mac crash when presets load a groom while hardware ray tracing is on. Our project has `r.RayTracing=True`.

1. **Create** (2 min).
   - In `/Game/PeopleSrc/<castId>/`, right-click empty space > **MetaHuman > MetaHuman Character**.
   - Name it **`MHC_<castId>`** (for example `MHC_npc_kolbeinn`) and double-click it. MetaHuman Creator opens.
   - If **MetaHuman** is missing from the right-click menu, see §10.1.
2. **Start from presets** (10-20 min).
   - In the **Presets** tool, browse for a base whose *bone structure* fits the direction in §5.3-5.5. Ignore hair, skin and clothing at this stage.
   - Then use **Head and Body > Blend** to mix 2-3 presets toward the target.
3. **Sculpt** (hood-man 30-60 min; heroes 2-4 h).
   - Use **Head and Body > Head Sculpt** for the features listed per character, and the body controls in **Head and Body** for height and build.
   - Work in the neutral pose, and check front, three-quarter and profile.
4. **Materials** (20-60 min). In **Materials**, set skin (tone, age and weathering), eyes (iris colour), teeth, and makeup. **Makeup: none** for everyone.
5. **Hair and Clothing** (20-40 min).
   - Pick **card** grooms only. On Mac there is nothing else; strands do not render.
   - Set eyebrows, eyelashes, beard and moustache per character.
   - **Outfit: none.** Do not dress anyone in the built-in wardrobe. Gear and garments come from Claude's Blender kit and your cloth pass (Session B).
6. **Save** (toolbar **Save** icon), then **Checkpoint CP3-x**: three screenshots (front, three-quarter, profile, neutral light):
   - `03_<castId>_front.png`
   - `03_<castId>_34.png`
   - `03_<castId>_side.png`
7. **Approve it yourself.** Rigging locks the head and body tools. If you change your mind later, **Remove Rig** unlocks them, but you must then rig again.
8. **Rig** (5-15 min, cloud). Click **Create Full Rig** (heroes) or **Create Joints Only Rig** (hood-man) and wait. If it ends with "Server Error", see §10.3.
9. **Download Texture Source** (5-20 min, cloud). Pick **4K** (heroes) or **2K** (hood-man). Assembly needs this step.
10. **Assembly** (10-20 min per character). Open the **Assembly** tool and set the fields. The labels below come from the 5.8 source; the panel may group them differently.

    | Field | Value |
    |---|---|
    | **Pipeline Type** | **UE Optimized** (*not* the default "UE Cine (Complete)", and not "UEFN Export") |
    | **Pipeline Quality** | **High** (heroes) / **Medium** (hood-man) |
    | **Root Directory** | `/Game/People` |
    | **Common Directory** | `/Game/People/Common` |
    | **Name** (Name Override) | `<castId>`, exactly, e.g. `npc_kolbeinn` |
    | **Bake Makeup** | leave on |
    | **Export Zip File** | **off** |

    Click **Assemble**, wait for it to finish, then **File > Save All**.
11. **Check the result.** In the Content Browser, open `/Game/People/<castId>/`. You should find **`BP_<castId>`** (a Blueprint) and its meshes, materials and textures. **Do not rename or move anything the assembly wrote**, except this one case:
    - If the Blueprint came out under another name (for example `BP_MHC_<castId>`), right-click > **Rename** it to `BP_<castId>`.
    - Then right-click the `/Game/People` folder > **Fix Up Redirectors**. Some 5.x builds call it **Update Redirector References**.
12. Drag `BP_<castId>` into the open (Entry) level for a quick look under the default light. Do not save the Entry level; it is an engine map.
13. **Checkpoint CP4-x.** Take a screenshot of the `/Game/People/<castId>/` folder in the Content Browser, in list view: `04_<castId>_assembled.png`.

### 5.3 `hunt_hood`: a hood-man of the net-lag (do this first; 2-4 h)

STORY_BIBLE §6.3: *"fishermen turned catchers. Wet, practical and heavy: a man in rope and hide, not a soldier."*

- **Who.** A working man aged 25-50. Ordinary height (**1.74-1.80 m**) and a solid, slightly heavy build. Thick neck and forearms, from hauling nets.
- **Face.** Deliberately **average**: this face is the seed for six archetypes, varied in code. Weathered, wind-burned skin with crow's feet and sun creases. North-Atlantic colouring.
  - Most of it will sit under a soot-blackened iron cap with a mail curtain, or a sealskin hood, and often a grey felt smoke-mask over the lower face. Spend little time on the mouth and chin.
- **Hair.** Short (it goes under a cap); a short to medium beard; heavy brows.
- **Avoid.** Grimacing villain faces, scars across the eye, tattoos, and braids with beads.

### 5.4 `npc_kolbeinn`: Kolbeinn Netsmiðr, Hand of Nets (3-6 h)

STORY_BIBLE §7.4. Age **44**.

- **Body.** "A huge, quiet man, about **1.95 m**." Set the height as close to 1.95 m as the body controls allow. If they stop short, max it and write the value in your notes. Heavy, broad, powerful; not a bodybuilder, a man who hauls wet nets.
- **Head.** **Shaved head:** no scalp groom, or the shortest stubble card. In the game it sits under a rounded iron cap with a riveted brow-band and a mail curtain to the shoulders.
- **Face.**
  - A **broken nose set crooked**: push the bridge off-centre and flatten it a little in **Head Sculpt**.
  - Heavy brow, deep-set eyes, a calm, closed mouth.
  - Weathered skin, but not old.
  - He is gentle with his niece and few-worded. The face should read as patient and tired, not brutal.
- **Beard.** Close-cropped or heavy stubble, kept short so the smoke-mask hanging at his throat sits clean. Dark, going grey.
- **Hands.** The rope-scarred palms are a texture detail Claude adds later. Leave the hands as they are.
- **Avoid.** Long braided beards, war paint, horned anything, and the "giant blacksmith with braided moustache" cartoon look.

### 5.5 `npc_mor`: Mór, beacon-keeper of Varðvík (3-6 h)

STORY_BIBLE §7.1. Age **71**. Gaelic.

- **Body.** About **1.80 m**, broad-shouldered, "with an oarswoman's back." Strong arms. An old woman who still rows her own boat, not a frail one.
- **Face.**
  - Deeply weathered and wind-burned, with strong age lines.
  - A sly, dry expression. **A gap-toothed grin:** in **Materials** (teeth), remove or gap one front tooth if the controls allow; otherwise note it, and Claude handles it with a material.
  - She is **deaf in her left ear**, so she turns her head to listen. That is animation, not modelling; nothing to do here.
- **Hair.** Grey-white, long, tied back in a low bun or plait (a card groom). It will sit under a deep wool hood dyed red-brown with crotal lichen. If a groom bulges badly, pick a flatter one.
- **Hands.** In the game they are **black to the wrist from beacon tar**. Leave them clean here; Claude adds the tar as a material layer on her body material in M7, and you only approve it in Session B.
- **Avoid.** "Witch" or crone caricature (hooked nose, warts), and fantasy-druid looks.

---

## 6. GASP: sample project, migration, `ABP_Person`, retargeters (A5, A6)

### 6.1 Get GASP and create the sample project (30-60 min, mostly download)

1. In a browser (signed in to the same Epic account), open **fab.com** and search for **Game Animation Sample**. Choose the listing by **Epic Games**, price **Free**.
   - Click **Add to My Library**. If asked for a licence tier, take the free **Personal** one.
2. In the **Epic Games Launcher**, go to **Unreal Engine > Library > Fab Library**, search **Game Animation Sample**, and click **Create Project**.
   - **Engine:** 5.8.
   - **Folder:** `~/Projects`.
   - **Name:** `GASP58` (no spaces).
3. Wait for the download and project creation (about 5-6 GB; check the size the Launcher shows against your free space minus 10 GB).

### 6.2 Run it once (30-90 min, mostly the first shader compile)

1. Close DragonFlight. Open **GASP58** from **Library > My Projects**.
2. The first open compiles shaders; leave it alone.
3. Click **Play** (the triangle in the toolbar). Walk, run, crouch and turn for a minute with the keyboard or a pad. Press **Esc** to stop.
4. **Checkpoint CP5:** a screenshot during Play, `05_gasp_runs.png`. If it does not run on the Mac, see §10.6, then stop here and tell Claude.

### 6.3 Read what GASP needs (10 min)

1. In **Finder**, open `~/Projects/GASP58`, then open `GASP58.uproject` with **TextEdit**. It is plain text.
2. Look at the `"Plugins"` list. If it enables **Motion Trajectory**, **Blend Stack**, **Animation Locomotion Library**, or anything else that is not ticked in DragonFlight, write the names in your notes.
   - Claude can also read it: say "read ~/Projects/GASP58/GASP58.uproject on the mini".
3. In the GASP Content Browser, search for these names and note the exact matches. These are the names as of Epic's docs and a 5.8 forum answer **(check)**:
   - **`ABP_SandboxCharacter`**: the motion-matching Animation Blueprint;
   - **`ABP_GenericRetarget`**: copies the mannequin's pose onto a MetaHuman body at runtime;
   - **`RTG_UEFN_to_Metahuman_*`**: IK Retargeters, one per MetaHuman body type, with suffixes like `_nrw`, `_tal`;
   - the **UEFN mannequin** skeletal mesh that the motion matching actually animates (hidden at runtime).

   If a name differs, use the 5.8 equivalent and note it.

### 6.4 Gather GASP into one folder, then Migrate (45-90 min)

GASP's content sits in several top-level folders. We keep it in **one** folder, `/Game/GASP_Retained`, so that it cooks, packs and stays out of git as a unit (SYS_Tech §13-14).

1. **In GASP58:** in the Content Browser, right-click **Content** > **New Folder** > `GASP_Retained`.
2. Select every top-level folder **except** the levels/maps folder(s) and any `Collections` or `Developers` folders.
   - Drag them onto `GASP_Retained` > **Move Here**.
   - Wait; it re-saves many assets. **File > Save All**.
3. Press **Play** once to confirm it still works; the redirectors keep it working.
4. Right-click `GASP_Retained` > **Fix Up Redirectors** (or **Update Redirector References**). **File > Save All**.
5. Select these in `GASP_Retained`:
   - `ABP_SandboxCharacter`;
   - `ABP_GenericRetarget`;
   - every `RTG_UEFN_to_Metahuman_*`;
   - the UEFN mannequin skeletal mesh.

   Then right-click > **Asset Actions > Migrate…**.
6. The dialog lists **all dependencies**: expect hundreds to a couple of thousand assets (animations, Pose Search databases, Choosers, the character Blueprint it reads from).
   - Take the **Checkpoint CP6a** screenshot, `06_migrate_list.png`. Scroll to show a representative part.
   - **Stop and cancel** if the list contains anything under **`/Mover`** or another plugin folder that is not in §2.2. Send the screenshot; Claude decides whether to migrate the CMC variant of the character instead.
7. Click **OK**. When asked for the destination, choose **`~/Projects/dragon-flight-ue5/Content`**. DragonFlight must be **closed** while this runs.
8. Close GASP58.

### 6.5 Make `ABP_Person` and the per-person retargeters (20 min)

1. Open DragonFlight as in §2.3 step 1, and run `r.HairStrands.Raytracing 0` again.
2. Open `/Game/GASP_Retained/…/ABP_SandboxCharacter` and click **Compile**.
   - **Checkpoint CP6b:** a screenshot of the Compiler Results panel, `06_abp_compile.png`. Warnings are fine. If there are errors, do not fix them; Claude trims this AnimBP in M7.
3. Create the folder `/Game/People/Anim`.
4. Right-click `ABP_SandboxCharacter` > **Duplicate**, name it **`ABP_Person`**, drag it into `/Game/People/Anim` > **Move Here**.
   - **Do not edit it.** In M7 Claude reparents it to the C++ class `UDragonPersonAnimInstance`, which gets its inputs from the hunt records (ROADMAP C24), and strips the sample's character casts.
5. For each cast id, find the `RTG_UEFN_to_Metahuman_*` whose suffix best matches that person's body: tall / normal / heavy, male / female.
   - **Duplicate** it, name it **`RTG_Person_<castId>`** (e.g. `RTG_Person_npc_kolbeinn`), and **Move Here** into `/Game/People/Anim`.
   - Note which suffix you chose for each person.
6. **File > Save All.**

### 6.6 First retarget QA (1-3 h; Epic's assets already do most of the work)

MetaHuman bodies share the UE5 mannequin's bone hierarchy, so this is checking, not authoring. Do it **per person**:

1. Open `RTG_Person_<castId>`. In its **Details**, set the target preview mesh to that person's body mesh in `/Game/People/<castId>/`. It is the skeletal mesh with *Body* in its name.
2. In the retargeter's asset browser, double-click and play these clips (search the names; GASP's exact clip names vary):
   - idle;
   - walk forward loop;
   - jog;
   - run;
   - start and stop;
   - turn in place 90° and 180°;
   - crouch walk;
   - pivot.
3. Look for:
   - feet sliding or hovering;
   - knees snapping straight;
   - hands passing through the thighs or belly (watch **Kolbeinn**: he is bulky);
   - shoulders shrugging up;
   - the head tilted;
   - Mór's arms swinging through her broad torso.
4. Fix **only on the retargeter** (its chain and IK-goal settings for the target side). **Never edit the animations.**
   - If a fix is not obvious after 15 minutes, stop. Write down the clip, the frame and the problem; Claude can set retargeter values with Python.
5. **Checkpoint CP7-x:** one screenshot per person mid-walk, `07_<castId>_walk.png`, plus your notes.

### 6.7 Free the disk (5 min, after Claude confirms CP6)

After Claude confirms the migrated content compiles (it reads your CP6 screenshots and the folder listing), move `~/Projects/GASP58` to the **Trash** and empty it. That recovers about 10 GB. The migrated copy in DragonFlight is all we need. Fab keeps GASP in your library, so you can recreate it any time.

---

## 7. Hand-off: bodies, notes, backup (A7; 30 min)

1. **Export each body as FBX.** Claude's `Tools/People/fit_gear.py` fits the Blender gear to these bodies.
   1. In `/Game/People/<castId>/`, right-click the **body** skeletal mesh > **Asset Actions > Export…**.
   2. Save as `~/Projects/dragon-flight-ue5/Data/People/Bodies/<castId>_body.fbx`. Create `Data/People/Bodies` in Finder first.
   3. In **FBX Export Options**: **Level Of Detail** off (LOD0 only), **Export Morph Targets** off, everything else default **(check: option names)**.
   4. Each file should be roughly 10-60 MB.
2. **Write your notes** in `~/Projects/dragon-flight-ue5/Saved/People_Checkpoints/notes.txt`, plain text, one block per person:
   ```
   npc_kolbeinn: height 1.95 m (slider max 1.93?)  RTG suffix _tal  rig full  tex 4K  quality High
     presets blended: …   problems: …
   ```
   Also note:
   - any project-setting or plugin dialog you accepted (§0.7);
   - anything that differed from this guide;
   - the free disk space at the end (`df -h ~` in Terminal).
3. **Final listing (Checkpoint CP9).** In Terminal on the mini:
   ```
   cd ~/Projects/dragon-flight-ue5
   { find Content/People Content/PeopleSrc -maxdepth 2 | sort; du -sh Content/People Content/PeopleSrc Content/GASP_Retained Data/People/Bodies; df -h ~ | tail -1; } > Saved/People_Checkpoints/09_listing.txt
   ```
4. **Back up your work.** These are hours of hand work that exist nowhere else until Claude's private release zips exist.
   - With the editor **closed**, copy `Content/PeopleSrc` and `Content/People` to an external drive or to the Windows PC (for example `ditto ~/Projects/dragon-flight-ue5/Content/PeopleSrc /Volumes/<drive>/df_people/PeopleSrc`, and the same for `People`).
   - Do not put the copy on the mini's own disk.
5. Tell Claude:
   > "Session A done; checkpoints in Saved/People_Checkpoints; release the mini."

---

## 8. The naming contract (what the `-People` commandlet will expect)

**Plainly stated:** the commandlet does not exist yet. In M7, Claude writes `Source/DragonFlightEditor/Private/DragonPeopleBuilder.cpp` and the `-People` flag of the BuildArchipelago commandlet, together with `Data/People/cast.json`, `materials.json`, `anims.json` and `Tools/People/{build_gear,fit_gear,mh_build,pack_people}.py`. They will find your work **by these names only**. If something is missing, the person falls back to the M2 silhouette body (`FDragonRigidBody`), and the log names the exact missing path.

| What | Path / name | Made by |
|---|---|---|
| Cast id | `^[a-z][a-z0-9_]*$`, one of the ids in `Data/People/cast.json` (first three: `hunt_hood`, `npc_kolbeinn`, `npc_mor`; the same ids as `Content/UI/Strings/Places.csv`) | Claude (cast.json) |
| MetaHuman Character (editable source) | `/Game/PeopleSrc/<castId>/MHC_<castId>` | you |
| **Assembled MetaHuman** | **`/Game/People/<castId>/BP_<castId>`**, with everything the assembly writes beside it under Epic's own names (do not rename) | you (**Assemble**, UE Optimized) |
| Assembly common folder | `/Game/People/Common/` | the assembly |
| Locomotion Animation Blueprint | **`/Game/People/Anim/ABP_Person`**, duplicated from GASP's motion-matching ABP; Claude reparents it to `UDragonPersonAnimInstance` | you (duplicate), Claude (reparent, trim) |
| Retargeter per person | `/Game/People/Anim/RTG_Person_<castId>` | you (duplicate + QA) |
| GASP content | `/Game/GASP_Retained/…` (including `ABP_GenericRetarget`, the source `RTG_UEFN_to_Metahuman_*`) | you (migrate) |
| Gear from Blender | `/Game/People/Gear/<piece>/SK_<piece>` (skinned to the body), `SM_<piece>` (rigid), `MI_Gear_<piece>`; master material `/Game/People/Gear/M_Gear` | **Claude**: `Tools/People/build_gear.py` + `fit_gear.py` GLBs, imported by `-People` |
| Generated kits | `/Game/People/Gen/…` | `-People` only; never edit by hand |
| Cloth (Session B) | `/Game/People/<castId>/Cloth/…` | you |
| Any hand-made material instance | `/Game/People/<castId>/MI_<castId>_<what>` (e.g. `MI_npc_mor_TarHands`) | you, only when asked |
| Body export (disk, not /Game) | `Data/People/Bodies/<castId>_body.fbx` | you (§7) |
| Checkpoints and notes | `Saved/People_Checkpoints/NN_<what>.png`, `notes.txt`, `09_listing.txt` | you |

**Prefixes:**
- `MHC_`: MetaHuman Character;
- `BP_`: Blueprint;
- `SK_`: skeletal mesh;
- `SM_`: static mesh;
- `M_` / `MI_`: material / material instance;
- `ABP_`: Animation Blueprint;
- `RTG_`: IK Retargeter;
- `IK_`: IK Rig.

**Packing.** Claude's `pack_people.py` zips `Content/People` (split into People_Heroes, People_Crew, People_Anim and Gear, each ≤ 1.9 GB) and `Content/GASP_Retained`, plus a separate `People_Src` backup zip of `Content/PeopleSrc`. They go to a **private** GitHub release only. `/Game/PeopleSrc` is never cooked.

---

## 9. Disk and time budget

**Mini disk on 2026-12-01: 49 GB free.**

| Step | Adds on disk (estimate) | Your time |
|---|---|---|
| A1 MetaHuman Creator Core Data | 2-6 GB (the Launcher shows the real figure) | 20-40 min |
| A2 plugins, sign-in | ~0 | 30-45 min |
| Shader/DDC growth from opening MetaHumans (shared Zen cache, `~/Library/Application Support/Epic/UnrealEngine/Common`, now 16 GB) | 3-8 GB | (waiting) |
| A3/A4 `hunt_hood` (2K, Medium) | 0.5-1.5 GB | 2-4 h |
| A3/A4 `npc_kolbeinn` (4K, High) | 1.5-3 GB | 3-6 h |
| A3/A4 `npc_mor` (4K, High) | 1.5-3 GB | 3-6 h |
| A5 GASP58 project (temporary; deleted in §6.7) | +10-12 GB at peak, then 0 | 1.5-3 h |
| A5 `Content/GASP_Retained` (migrated) | 1.5-3 GB | in A5 |
| A6 ABP, retargeters, QA | ~0 | 2-4 h |
| A7 body FBX ×3 | 0.03-0.2 GB | 30 min |
| **Peak during A5** | **about 20-36 GB used of 49** | |
| **After §6.7** | **about 10-24 GB used** | **Session A: 14-26 h** |
| B1 cloth painting (first 3 people) | small | 4-8 h |
| B2 lookdev approval | small | 1-2 h |
| B3 retarget re-QA with gear | ~0 | 1-2 h |
| C MHA body capture (Windows PC, optional) | on the PC | 6-15 h |

**If space runs short, ask Claude first; never just delete.** These large items on the mini are regenerable:
- `~/Projects/dragon-flight-ue5/Saved/StagedBuilds` (7.1 GB, a staged package);
- `Saved/Screenshots` (2.8 GB of AutoShot frames);
- `~/Projects/Package` (3.6 GB, a packaged build).

Claude can confirm they are not needed and remove them.

---

## 10. Troubleshooting

### 10.1 "MetaHuman" is missing from the right-click menu
- Make sure **MetaHuman Creator Core Data** is installed (§4.1) and **MetaHuman Creator** is enabled (§2.3). Restart the editor.
- A plugin error saying the plugin "requires that the MetaHuman Creator Core Data be installed" means: Launcher > **Options** > tick it > **Apply**, with **all projects closed**.
- A UE 5.8.4 Mac forum report shows this symptom even with Core Data installed, plus log lines about a missing `MetaHumanAuthenticationMenu` style; it has no answer yet.
  - Check **Window > Output Log** for `MetaHuman` errors and screenshot them.
  - Also make sure **MetaHuman Core Tech** is enabled.
  - If it persists, use the **Windows fallback** (§10.9).

### 10.2 The editor crashes when a preset or groom loads
- This is a known 5.8 Mac issue with hardware ray tracing. Run `r.HairStrands.Raytracing 0` before opening the asset, every session (§5.2).
- If it still crashes, send `~/Projects/dragon-flight-ue5/Saved/Logs/DragonFlight.log` (Claude can fetch it).

### 10.3 Auto-rig or texture download ends with "Server Error" after about 5 minutes
- Click **Authentication** in the MetaHuman toolbar and make sure you are signed in.
- Retry once, then try again later; users report intermittent service failures.
- For textures, try **2K** first.
- A firewall or VPN must allow Epic's services: `mh-texture-synthesis-service…epicgames.com`, `mh-uemhc-autorig-service…epicgames.com`, and `s3.us-east-1.amazonaws.com`.

### 10.4 Hair looks thin, flat or missing
- The Mac renders **cards only**. Pick card grooms, and judge hair at gameplay distance, not 30 cm from the face.
- Epic lists **"Long Messy Hair"** as clipping through the head at Medium quality. Do not use it for the hood-man.

### 10.5 Black or grey textures after assembly
- Make sure **Download Texture Source** finished before **Assemble**.
- Re-run **Assemble**.
- Our project has Substrate off (`r.Substrate=False`), which matches Epic's earlier workaround. Screenshot the material and send it.

### 10.6 GASP will not run on the Mac
- Wait for shader compiling to finish (bottom-right counter).
- If the sample's character uses a Mover pawn that fails on Mac, look for a **CMC** variant of the sample character in its menu or content and try that.
- If it still fails, do §6.1-6.4 on the **Windows PC** and copy the resulting `Content/GASP_Retained` to the mini (§10.9).

### 10.7 Migrate shows Mover or unknown plugin content
- Cancel. Send `06_migrate_list.png`. Do not enable Mover in DragonFlight yourself (ROADMAP C24).

### 10.8 Beach-balling, running out of memory, or a dialog about low disk
- Close the other project. Make sure no Claude run is active (0.6).
- Check `df -h ~`. Keep ≥ 10 GB free; see §9 for what can be freed (with Claude).

### 10.9 Windows fallback (anything the Mac cannot do)
1. On the PC, open UE 5.8 (same minor version as the mini, 5.8.x) and create a blank project, or a copy of DragonFlight.
2. Repeat the failing part with the same paths and names (§8).
3. Copy the resulting folders (`Content/PeopleSrc/<castId>`, `Content/People/<castId>`, `Content/People/Common`, `Content/GASP_Retained`) to the mini's `~/Projects/dragon-flight-ue5/Content/` at the **same paths**, with the mini's editor closed.
4. Open DragonFlight on the mini and **Fix Up Redirectors** on `/Game/People`.

`.uasset` files from 5.8 are the same on both platforms.

### 10.10 "Modules are out of date" when opening DragonFlight
- Click **No** and ask Claude to run `Tools/mini.sh build`. Do not let the editor rebuild itself; Claude's build lock and logs expect the script.

### 10.11 Assembled Blueprint has the wrong name, or landed in /Game/MetaHumans
- Re-run **Assemble** with **Root Directory** `/Game/People` and **Name** `<castId>`, then delete the stray `/Game/MetaHumans` copy (right-click > **Delete**; accept reference replacement only if it points at the new copy).
- Rename and fix redirectors only as described in §5.2 step 11.

---

## 11. What Claude does after you finish Session A

1. **Reads your checkpoints** (`Tools/mini.sh fetch Saved/People_Checkpoints/…`, read-only `mini.sh cmd 'find …'`), your notes and `GASP58.uproject` (if it still exists). Then:
   - fixes `DragonFlight.uproject`, `Config/*.ini` and the plugin list in the repo, so the next `mini.sh sync` keeps your dialog-accepted settings;
   - adds `r.HairStrands.Raytracing=0` (Mac) and the hair-cards setting to the Mac config;
   - adds `/Game/People` and `/Game/GASP_Retained` to the cook directories, and `Content/People`, `Content/PeopleSrc`, `Content/GASP_Retained` and `Data/People/Bodies` to `.gitignore`.
2. **Fetches the three body FBXs** and builds the gear in Blender on the dev Mac (`build_gear.py`):
   - the iron cap with riveted brow-band and mail curtain;
   - the felt smoke-mask with horn spout;
   - walrus-hide laced panels over quilted wadmal;
   - rope-guard sleeves;
   - the net-sinker bandolier;
   - the fleyg-net pole;
   - drogue floats and the cow-horn;
   - Mór's crotal hood, walrus-ivory seal pins and tar-pot.

   Then it fits each piece to each body (`fit_gear.py`, 8-25k triangles per piece at LOD0), checking its own renders.
3. **Writes the `-People` commandlet** (`DragonPeopleBuilder.cpp`). It:
   - imports the gear to `/Game/People/Gear`;
   - builds `M_Gear` and its material instances (wear, grime, rain wetness, tint mask for the lag tab and role colour);
   - adds the tar-hands layer for Mór;
   - writes kits to `/Game/People/Gen`;
   - reparents and trims `ABP_Person` onto `UDragonPersonAnimInstance`;
   - wires `RTG_Person_<castId>` into the runtime retarget.

   It also writes the skeletal body behind **`IDragonPersonBody`** (IMPL_M2's M7 seam), so the hunt keeps working unchanged and falls back to the silhouette when the people zip is absent. Motion matching is fed from the hunt record's velocity (C24); knock-down and get-up use Physics Control, with breathing and nobody limp.
4. **Runs it on the mini** and checks:
   - AutoShots: `people_kolbeinn_turntable`, `people_hoodman_{a,b,c}`, `people_mor_cairn`, `people_rain_wet`, `people_200m_air`;
   - automation: "the kit assembles for every cast.json entry";
   - the `camp_walk` bench (people GPU ≤ 3 ms, ≥ 30 fps average at High);
   - that the M2 hunt and the flight golden still pass.
5. **Packs** the private release zips (`pack_people.py`) and extends `fetch_world.py`.
6. **Sends you Session B.** This guide gets a §12 with exact, re-checked steps:
   - **B1:** cloth painting for the soft layers (hood tails, coat skirts, Mór's over-cape) in the 5.8 cloth tools;
   - **B2:** a lookdev approval pass in a level the commandlet generates, with your screenshots;
   - **B3:** a retarget re-check with the gear on.
7. **Optional, if you answer Q8 "yes":** Claude writes a capture sheet for MetaHuman Animator **body** capture, which is **Windows only** (Epic's 5.8 notes say body animation features are Windows-only; facial MHA works on Mac). The sheet covers about 20 non-lethal actions:
   - hand fleyg-net wind-up and throw;
   - the two-man net spread;
   - horn blow;
   - hauling a line;
   - the pin-down rush;
   - point-and-shout;
   - cower;
   - back away;
   - get up front and back;
   - coil rope.

   You perform them; Claude cleans them up and builds the montages.
