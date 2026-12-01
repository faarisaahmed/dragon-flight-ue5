# Status

_Last updated: 2026-12-01 (M3 integrated on branch aaa-upgrade)._

## Honest summary

The game builds and runs on the Mac mini (UE 5.8; `Tools/mini.sh`). The AAA-upgrade milestones M1A/M1B
(foundation), M1C (Slate UI), M2 (the Tithe hunt slice) and M3 (world identity) are landed; every
`DragonFlight.*` automation test passes, the M2 flight parity golden holds (`fnv=5b00a2d3104d0978`).
The dragon mesh is still the credited fan stand-in (retinted in M3; the replacement is M11).

## Done

| Area | What | Where |
|---|---|---|
| World data | 45 km archipelago baked from the web game's terrain code: heightmaps at 4k/8k/16k, 2 mask textures, World.json; released as `world-data-v1` | `Tools/WorldBake`, `Docs/World.md` |
| Art | 12 ground texture sets (4K) + 38 CC0 models, alpha maps, re-centred glTFs | `Tools/fetch_assets.py` |
| Flight | `controls.js` ported constant for constant: speed ladder, g-limited turns, zoom/stall/dive/drop with the double-tap grammar, knife edge, barrel roll, strafe, world-edge current, snare | `DragonFlightModel.*` |
| Dragon pawn | terrain look-ahead floor + impacts, camera-relative walking with reverse cone, health/respawn, plasma (6-shot magazine) | `DragonPawn.*`, `DragonPlasma.*` |
| Body physics | on foot, landing and swimming he is a mass on four spring-damper legs (traced feet, friction-limited traction, sliding past the grip, active levelling by leg length, rigid-body pitch/roll); landings keep their momentum and are absorbed by the legs (hard ones crouch, thud, dust, shake); leap take-off; walks off edges into a glide; floats with buoyancy on the CPU copy of the sea's waves and swims (hold I over water to come down, Space to haul out) | `DragonPawn.cpp` TickGround/StepBody |
| Water interaction | GPU wave-equation field (768², 0.5 m) round the camera: wingtips in a knife edge, feet, downwash, swimming, plasma and splashes press the sea and the ripples run out; foam trails, spray and mist; skim hiss; the flight floor over the sea lets him skim and lets a knife-edged wingtip cut ~0.5 m in | `DragonWake.*`, M_WakeSim, M_Sea |
| Scripted tests | AutoShot 40-44: knife skim, feet skim, hover, landing (3 moments), walk, gallop, swim, on the dragon's own clock, with [Body]/[Fly]/[Wake] telemetry (-DragonTelemetry in play) | `DragonPhotoDirector.cpp` |
| Camera | player-owned orbit, focus-relative smoothing, auto-trail, occlusion, FOV with speed (vertical→horizontal), lean, aim shoulder | `DragonPawn.cpp` |
| Sky | physically based sun/moon at 64°N, sky atmosphere, volumetric clouds, height fog, real-time sky light, auto exposure, 6 weather presets that roll in | `DragonSky.*` |
| Vegetation | streamed deterministic HISM scatter from the masks: trees, saplings, deadwood, rocks, cliffs, ground cover | `DragonScatter.*` |
| Dragon visuals | primitive stand-in with procedural wingbeat/glide/fold/tail/walk; procedural bone rig for a real skeletal dragon | `DragonStandInComponent.*`, `DragonRigComponent.*` |
| Builder | one command builds everything: textures, landscape material (HLSL), foliage/rock/membrane materials, model import with Nanite, landscape, ocean/lakes/rivers, sky, scatter, map | `Source/DragonFlightEditor` |
| Setup | `Setup.bat` one-click for Windows; Mac steps | `Docs/SETUP_*.md` |
| Parity | `-HuntSelfTest` golden `fnv=5b00a2d3104d0978`, `-HuntAutoplay` PASS, `DragonFlight.*` (18 tests) all pass | `Docs/Design/IMPL_M2.md` |
| M3 world identity | the Brimeyjar names (World.json ids via `rename_stage.py`, Places.csv display/ASCII, `-AsciiNames`, `ip_grep.py` clean); Varðvík re-laid (one cold Austrvarða cone, Vestrnaust, Klakkr cleared, 21 stilts, turf garths, Fjallskáli moved west, Mór's hut/cairn/deed-post); 15 more settlements/camps/works (Settlements.json) and 720 places (Places.json); the Norse kit (19 meshes); Mór's Chart (ink/charcoal/Eagle, fog, trail, pins, tracking, heat) and the minimap; the brimdreki look (basalt hide, amber round-pupilled eyes, no prosthetic, white-gold spark, a clap) | `Docs/Design/IMPL_M3.md` |
| Rendering config | Lumen (HW RT), VSM, Nanite, TSR, DX12 SM6, Cinematic scalability pushed further | `Config/` |

## Next

1. ROADMAP M4 (perch/lair/viewpoint verbs on the baked places) per `Docs/Design/ROADMAP.md`.
2. The user's MetaHuman/GASP editor session for M7 (`Docs/Guides/M7_PEOPLE_EDITOR_STEPS.md`).
3. Open from M3: approve Varðvík's look (Austrvarða reads tall), Tier 2 terrain (deferred), the replacement dragon mesh (M11).
