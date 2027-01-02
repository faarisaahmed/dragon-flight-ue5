# The photoreal art pass

Goal: replace the art of the world of *Gestr* (a North Atlantic, Norse-Gaelic archipelago at 64 N: Faroes, Lofoten, Hebrides,
Iceland; about 900-1000 AD) with models that hold up as **photographs**. The dragon is NOT part of this pass: do not touch it.

## Round three (from 30 December 2026)
Scores after round two (out of 10): buildings 7.2, harbour 6.9, plants 6.6, mammals 6.1, birds 5.9, people 5.8, land 5.7. Round three
goes only for what gives the picture away, worst first, and ends with full scenes made from the exported files. The full reviews and
the last artists' reports are in `Data/Photoreal/_review/pass3/<area>.json`.
- Go on from the scripts and files that exist. Start something again only where the review shows that the method itself fails.
- Work in the order of what a player sees most: from the dragon's back at 20-300 m first, then standing beside it, then 1 m away.
- The owner's usage is limited. Fix what your brief names, then stop: no endless polishing. Look at pictures at 1000 px or less unless
  a detail needs more, and several per contact sheet. Do not print long logs or big files.
- Scripts are committed to a public repository every two hours by the coordinator: no personal paths, names or keys in them, and keep
  them in a state that runs. Name every source and licence.
- What only the Unreal importer can solve goes into your manifest under `importer`; do not count on it to hide a fault in the file.
- The elkhound is one single animal near the camera: its LOD0 may use up to 120 k triangles.
- **Owner's remark (30 December), seeing the new Vardvik plug: it looks like a castle.** It does: a flat square top, sheer walls that
  meet at right angles, a separate tower beside it and even steps like battlements. Natural plugs and stacks (Trollkonufingur,
  Tindholmur, Drangarnir) lean and taper, have a broken, sloping crest, columns that fan and tilt, faces of uneven height, a long
  apron of fallen blocks and turf creeping up the ledges. No rock anywhere may read as masonry. The land review judges this by name;
  whoever works on the land or the final scenes after that review fixes it, keeping the plug's place and rough height.

- **Cleanup round (31 December, from 09:30).** The six scenes in `_review/scenes/` are the state everyone starts from; the new plug
  no longer reads as a castle, so keep its form. This round only repairs what still gives the pictures away; do not start anything
  again from the beginning and do not restyle. Two workers at a time: one on the land, one on the people; then the scenes are drawn
  again. After any change to the height maps run `scenes/plots.py`, then `scenes/paths.py --apply` (houses must neither hang nor
  drown), and after `placements.py` also `fallpath.py` and `waters.py`. Swap finished files in at the end, in one go. In the shared
  scratch folder use a sub-folder of your own, never generic file names.
- **Owner's remark (31 December), on the six scenes: "incredible", but in some pictures the grass looks like "just rock colored green
  because it doesn't have any depth", and the path has "no personality like with dirt or anything".** Both are right. Grass must read
  as grass at every distance: blades standing in layers with dark gaps, dead straw and moss below, tufts of uneven height and hue, a
  rough outline on ridges, and from 50 m to 1 km a nap that catches light and shade, never a smooth painted skin. A path must tell who
  uses it: mud, prints, loose stones, a crumbling turf edge, wet and dry stretches. A separate worker (folders `Tools/Photoreal/grass`
  and `Tools/Photoreal/paths`, hooks in `scenes/kit.py`) is on this now; nobody else changes grass or path meshes and materials.
  **Whoever draws the final scenes again:** wait for the file `Data/Photoreal/_cache/ground_ready` (now and then with one long wait,
  not with many short ones; after nine hours go on and say so), read the "ground" notes in `Data/Photoreal/Plants/MANIFEST_plants.json`
  and `Data/Photoreal/Materials/MANIFEST_paths.json`, and use the new grass and paths in all eight pictures. Do not undo them.
- **Heavy jobs run on another Mac (from 31 December, afternoon; the owner's wish).** Go on calling `bl.py` exactly as before: it
  sends changed files over, runs the job there (Apple GPU, 24 GB of memory) and brings back what the job wrote; paths, arguments and
  exit codes are the same. So:
  - Nothing heavy may run on this Mac: everything over about 20 s or 2 GB goes through `bl.py` (`--cmd` for plain Python). Never call
    Blender directly. Small looks at pictures and text edits stay here.
  - The line between the Macs is slow (about 4 MB a second). Keep work files small, write big ones (`.npy`, `.blend`) only when a later
    step needs them, and do several steps in one job rather than in many. Files over 150 MB in `_cache` or the scratch folder stay
    there; the next job finds them there. `remote.py get PATH` brings one here.
  - A job sees only the project folder and the shared scratch folder. Write nowhere else.
  - If a job was cut off or says that a file is missing on 31 December, folders may still be on their way over: look at
    `python3 Tools/Photoreal/remote.py status`, then run it again. `[remote] the other Mac does not answer` means wait; it goes on by itself.
  - Keep jobs under 10 GB of memory; over 19 GB the guard stops them.
  - **The graphics chip of that Mac has been resetting since 1 January, 01:33**: it happens when several programs draw at once or its memory is
    full. A picture drawn at that moment can be pale, half erased, or lack whole objects, also with exit 0. bl.py counts the errors in the job's own
    output and says so at the end ("WARNING: the graphics chip failed"): then run the job again. The gpuEvent reports of macOS stop after about 25 a day
    (on 1 January at 02:15), and jobs from before 04:30 that day only looked at those: judge pictures from 01:33 to 04:15 by eye, or draw them again.
  - Some damage leaves no error at all (a pale part, a torn strip, jagged edges; seen by another project on the same Mac). So draw every picture that the
    owner will see, and every baked map that is kept, twice with the same seed and compare the two: keep it only if they match, otherwise draw it again.
    Test views need this only when something in them looks odd.
  - Sometimes another project gets that Mac's graphics chip for a while. Our slots are then held, and bl.py keeps saying "waiting for a gpu slot".
    That is on purpose: wait for it, do not start Blender another way, and do not stop hold_slots.py.
- **If the other Mac cannot be reached:** nothing is broken and nobody has to do anything about it. Time without it does not count
  towards any waiting limit (also not the nine hours for `ground_ready`). Wait with one long background wait, not with many looks, and
  do not finish with "not rendered" because of it.
- **Where things stand (1 January, 07:05).** `_cache/land_final` and `_cache/ground_ready` both exist: the final scenes can be drawn.
  - Land: done. The chain (`terrain/chain.sh`) now ends with `waters.py` and `reseat.py`; the rock skin (`cliffs/crust.py`) has flat, angular faces;
    `view.py` takes light copies of its tiles (`kitlite.py -- crust`) from 350 m on. Do not change the height maps any more: the path masks fit them.
  - Grass and paths: done, masks made for all 16 places. Run `grass/stack_test.py` after every change of `grass/far.py`, `terrain/lowland.py` or of
    `land_material` in `scenes/kit.py`.
  - Known and left: paths from 150 m up are fairly even lines; single footprints hardly show; `terrain/view.py` still draws straight drains.
  - Memory on the other Mac: 24 GB, shared with other programs; the guard stops a job over 19 GB. Land views (`terrain/views.py`): one
    picture a job, `--pieces` up to 1500 and `TEX=1024` in the environment (8-9 GB; with 4K textures and 2500 m it was 22 GB).
  - Final scenes: all eight were drawn on 1 January (09:30; overall 6.2 of 10). Grass, mud path, houses, quay and skies carry them: keep those as they
    are. The review is in `_review/pass4/scenes_check_0101.json`, the pictures in `_review/scenes/round_0101/`; the ones the owner approved before are in
    `_review/scenes/before_cleanup/`: never overwrite either folder.
- **Rock, animals and figures (1 January, from 10:00).** This round repairs only what that review names: the rock skin (pumice lumps, folded-paper
  facets, thin turf sheets with a black gap), painted or smeared ground on steep slopes, the sheep's fleece, the elkhound's coat, and stiff people in
  smooth cloth. Height maps, paths, grass and buildings stay as they are. Two workers at a time, then the scenes are drawn again.
  - Rock tiles are calculated on the graphics chip too (torch). On 1 January (13:43-13:53) another program drew at the same time: three builds of
    `skin.sh` stopped and 14 more tiles were doubtful; the coordinator made those 23 again at 14:18. After every `skin.sh`: if the log says "command
    buffer exited" or the exit code is not 0, see which tiles are missing or older than `crust.py` and build them, and those made in that stretch, again.
- **Last repairs (1 January, from 21:00).** All eight scenes were drawn again that evening (6.8 of 10, before 6.2): review in
  `_review/pass5/scenes_check_0101b.json`, pictures in `_review/scenes/round_0101b/` (never overwrite). This round is short and repairs only:
  natural rock that looks built (same-size upright blocks, free-standing columns, squared courses, an opening like a doorway, teeth and slabs on a
  skyline), painted ground on steep slopes, lamb, dog's legs and mask, the woman and the standing hunters. Everything else stays.
  - **Natural rock must never look man-made**: the owner's own rule. Beds and joints lean, blocks differ at least fourfold in size, tops are broken,
    feet lie in scree and turf, and nothing thin or lone stands on a crest.
- **Small repairs (2 January, from 07:30).** The fresh look at the morning's pictures gave 7.1 of 10 (before 6.8): reports in
  `_review/pass6/round_0102_reports.json` (`check.faults` is the list to work from), pictures in `_review/scenes/round_0102/` (never overwrite).
  - Only the named places. **No change to a method that is used everywhere**: the last round mended the named rock and at the same time made new
    faults elsewhere (even steps on steep ground, the camp outcrop). A rule for one place goes into a table of places, not into the general code.
  - Look at every other picture that shows a file you changed before you hand it over.
  - New pictures of the repairs go to `_review/pass7/<area>/`.
- **Last round (2 January, from 12:45).** The small repairs gave 7.3 of 10 (before 7.1): reports in `_review/pass7/round_0102b_reports.json`,
  pictures in `_review/scenes/round_0102b/` (never overwrite). The rules of the small repairs above still hold. After this round the work in Blender ends.
  - `cliffs/crust.py` is newer than the tiles, though they are right: never run `skin.sh` now, it would build all 86 again. Single tiles: `crust.py build --only`.
  - New pictures of the repairs go to `_review/pass8/<area>/`.
- **This Mac's disk: about 43 GB free, other programs use it too: look with `df -h` before you fetch more than 1 GB.** Delete your own test renders and temporary files as soon as you have looked at
  them (that also removes them on the other Mac). Never delete anything you did not make.
- **A scan missing from `_cache/polyhaven/tex` or `_cache/ambientcg`?** On 31 December the ones no script needed were cleared to save space (materials/build.py and cliffs/lib.py still name some). Get one again with `Tools/Photoreal/fetch.py`; the licence lines are still in `_cache/CREDITS.txt`. Old review PNGs are JPGs now.

## The bar
- **Approved look (29 December 2026):** the user saw `_review/progress_5_*.jpg`, liked the style overall and singled out the
  buildings. The stone and turf houses and the log hall (`progress_5_village.jpg`) are the standard: match every other area to
  their weathering, colour and level of detail. Do not restyle the buildings; only fix faults in them.
- A stranger shown a studio render of the exported game file beside a real photo of the same thing should hesitate.
- Judged at two distances: where the player usually is (3-40 m, or 50-500 m for land) and close (0.5-2 m).
- The usual giveaways, all of which count as failures: smooth or blobby shapes; one tiling texture; stretched UVs; razor-sharp
  or uniformly bevelled edges; clean, evenly coloured surfaces; perfect repetition and symmetry; parts that float, intersect or
  ignore gravity; wrong proportions; painted-on eyes; cards that read as cards; albedo too dark, too saturated or with light
  baked in; plastic shine; missing dirt, wear, moss, salt, soot and damp where the real thing has them.
- Work from real photographs, always. Never from memory alone. Real construction, real geology, real anatomy.

## Where things go
- Code: `Tools/Photoreal/<domain>/`. Everything must be rebuildable from scripts (no hand-made step that is lost).
- Game files: `Data/Photoreal/<Domain>/` with the SAME file names as the files they replace (Data/Village/turfhouse_a.glb ->
  `Data/Photoreal/Village/turfhouse_a.glb`), plus new pieces under new names. Each domain has a `MANIFEST.json`: per file what it
  replaces, tris, size in metres, material slots, texture sizes, what the Unreal importer must do that it does not do today, and
  the source and licence of anything not made here.
- Reference photos: `Data/Photoreal/_refs/<domain>/` with SOURCES.txt (page URL + licence). For looking only; never shipped and
  never used as a texture unless CC0 or public domain.
- Review renders: `Data/Photoreal/_review/<domain>/`. Downloads: `Data/Photoreal/_cache/` through `Tools/Photoreal/fetch.py`.
- **Never edit or delete anything outside those folders.** The current game files in Data/ are the working game: read only.
  No git commands that change anything. Do not run or build Unreal. No file goes in the home folder or /tmp except your scratchpad.

## Tools
- `bl.py`: the queue. EVERY Blender run and every heavy job goes through it (it runs them on the other Mac, see above, in one queue for all
  workers). `bl.py script.py -- args` for renders and GPU bakes, `bl.py --cpu ...` for modelling/export/checks,
  `bl.py --people ...` for MakeHuman/MPFB, `bl.py --cmd python3 x.py` for heavy numpy. Never call Blender directly.
  Never stop a process you did not start.
- `guard.py` runs in the background and stops any job of this pass that uses more than 24 GB, or the biggest one when the disk is
  under 20 GB free (a runaway script once swapped 120 GB and filled the disk). Test numpy code small first, work in chunks, never
  build all-pairs arrays of big point sets, and run at most two heavy jobs per worker, all through `bl.py`.
- `studio.py`: the only studio for judging. Renders the exported file in neutral light with a 1.7 m person for scale.
  A 1280x720 / 64-sample picture takes about 20 s. Iterate small and cheap (960x540, 48 samples), go large only for the final look.
- `check.py`: facts about a file and whether it can replace an old one (`--old`).
- `fetch.py`: Poly Haven and ambientCG (CC0). Reuse `Data/Downloads` first.
- A shell call is cut off after 10 minutes. For longer jobs run in the background with output to a log file and wait with a loop
  such as `until grep -q '\[bl\] exit' log; do sleep 5; done` (repeat the call if it times out). Do not finish while jobs still run.

## Technical limits (Unreal 5.8; a Mac mini M4 at 30 fps and a gaming PC)
- Static things are Nanite: spend triangles on real shape. Small props 5-60 k tris, buildings 0.2-1.5 M, cliffs and stacks up to
  2 M. Skinned things are not Nanite: people LOD0 up to 90 k tris including hair cards, animals up to 60 k, with LOD1 about a third
  and LOD2 about a tenth.
- glTF binary for static, FBX for skinned (as the current pipelines do). Metres, origin and facing the same as the old file.
- PBR metal-rough. Albedo of real materials is 0.03-0.8 linear: check it. Normal maps OpenGL (+Y) in glTF. Textures power of two;
  JPEG quality 90+ for colour and ORM, PNG or high-quality JPEG for normals. 4K for hero and large pieces, 2K for props, 1K for
  tiny ones. Texel density: about 5-10 px/cm for things the player lands beside, 2-4 px/cm for the rest.
- Reuse shared material sets (`Data/Photoreal/Materials/`) across buildings and props rather than unique 4K maps per prop, and
  break them up with vertex colour, a second UV or geometry. Masked foliage alpha is fine; no blended transparency.
- Only the maker of a material set may change or rename its files, and never a set that another domain's files point to: make a new
  one under your own prefix instead. Before finishing, check that every image path in your files exists.
- Disk: the Mac is short of space. Each domain keeps its shipped files under 2.5 GB and its cache under 2.5 GB. Delete your own
  intermediate files (.blend, EXR, unused downloads) as you go. If `df -h /System/Volumes/Data` shows under 45 GB free, stop
  downloading and say so.

## Licences
Ship only CC0, public domain, or CC-BY (author credited in the manifest) material whose origin you can trace to its maker, plus what
you make here. Nothing non-commercial, no "editorial", no ripped game or film assets, nothing needing a login or a purchase, no scans
of identifiable real people without a clear commercial licence. No franchise look-alikes (no Berk, no film dragons, no Skyrim props).
Requests to other sites carry no personal or project details: use a generic client name.

## Period and place, in short
Turf, driftwood, basalt, wadmal wool, whale and walrus, tar, iron only where it matters. No horned helmets, no fantasy spikes, no
decorative skulls. Weathered, lived in, repaired. The full story is in `Docs/Design/STORY_BIBLE.md` (sections 4-6), the world in
`Docs/World.md`, the people in `Docs/Design/PEOPLE_CAST.md`.
