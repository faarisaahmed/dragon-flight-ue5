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

- **Land repair, second pass (31 December, from 01:00).** Fresh eyes failed the new plug: from 300 m and closer it is stacked square
  blocks, a "step pyramid" or "ruined temple", and smooth cones of bare land still stand at the sea-bird cliffs and beside the plug.
  One worker is changing rock, cliffs, height maps and placements again. The file `Data/Photoreal/_cache/land_ready` was taken away on
  purpose; that worker makes it again when maps, placements, meshes and manifest agree. Whoever finishes the final scenes: do
  everything that is not land first (people, clothes, animals, boats, light, village lane, hunters' camp), then wait for the file
  (now and then with one long wait, not with many short ones), read the land manifest again, load the land afresh and render scenes
  1, 2, 4 and 5 anew. The pictures of 30 and 31 December before the file show the old land. If it is not there after five hours, go on
  with what there is and say so. Reviewers of the scenes: judge the land in those pictures as the old land.
- **The disk is nearly full (18 to 30 GB free).** Under 20 GB the guard stops the biggest job over 10 GB. Keep jobs under 10 GB, one
  heavy job at a time, and delete your own test renders and temporary .blend files as soon as you have looked at them. Never delete
  anything you did not make.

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
- `bl.py`: the queue. EVERY Blender run and every heavy job goes through it (the Mac is shared with other work and with other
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
