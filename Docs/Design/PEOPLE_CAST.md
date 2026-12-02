# GESTR: the M2 cast (realistic rigged people)

The interim real-human cast that replaces the M2 silhouette kit (`p_torso`, `p_arm` and the rest, IMPL_M2 §9) until M7 brings MetaHuman faces. Each character is a MakeHuman body on one shared UE-mannequin-named skeleton, dressed in garments modelled by script to STORY_BIBLE §6.3 (the Tíund) and §5.1 (islanders), with baked PBR maps. Sources and licences are in `PEOPLE_SOURCES.md` and `PEOPLE_CREDITS.md`.

## Build

```
python3 Tools/People/run_blender.py Tools/People/build_people.py -- [--only id,id] [--lineup] [--samples 40]
python3 Tools/People/run_blender.py Tools/People/build_people.py -- --only tiund_watch --debug-parts --no-export   # flat colour per garment part, no bake
```

- **Time.** Blender 4.5 headless, about 2 to 2.5 minutes per character on the M1 (the Cycles CPU bake is about 100 s of that). The whole cast plus the lineup takes about 22 minutes.
- **Private Blender dir.** `run_blender.py` points Blender at `Data/Downloads/BlenderUser/` (MPFB and the CC0 asset packs). The user's own Blender config is never touched.
- **Debug mode.** `--debug-parts` gives each garment part its own flat colour and skips the bake, to find a stray or mis-weighted part.

| File | Role |
|---|---|
| `Tools/People/build_people.py` | The pipeline: MPFB body (height solved to spec), garments, weights, hidden-surface removal, materials, bake, LODs, previews, export |
| `Tools/People/people_geo.py` | Shells, polar-envelope lofts, ray-cast head rings, tubes, skinning from the body, push-out collision |
| `Tools/People/people_tex.py` | Tileable numpy material tiles: wadmal twill, quilting, linen, knit, felt, fleece, walrus hide, sealskin, leather, hammered iron, riveted mail (with opacity), cord wrap, leg-wrap band, rope, horn, soapstone, wood |
| `Tools/People/people_sheet.py` | Composes the preview tiles into one contact sheet (system python3 with PIL) |
| `Tools/People/cast.json` | The cast: phenotype, height, face targets, skin and tone, eyes, brows, hair and beard, and the outfit recipe list per character |

## Outputs (`Data/People/`, all generated; see the gitignore list)

| Output | Contents |
|---|---|
| `<id>_LOD0.glb`, `<id>_LOD1.glb`, `<id>_LOD2.glb` | Skinned mesh plus armature, textures embedded. LOD0 uses 2048 px maps, LOD1 1024 px, LOD2 512 px |
| `<id>_LOD0.fbx` | The same LOD0. Textures are referenced from `textures/`, not embedded |
| `textures/<id>_outfit_{BaseColor,ORM,Normal}.png` | Outfit maps. BaseColor carries alpha for the mail curtain |
| `textures/<id>_skin_{BaseColor,ORM,Normal}.png` | Skin maps |
| `textures/<id>_{hair,beard,brows,lashes}.png` | Hair-card maps |
| `Previews/<id>_sheet.png` | Contact sheet: neutral light, dusk light, and a pose-test row |
| `Previews/cast_lineup_{neutral,dusk}.png` | The cast re-imported from the LOD0 glbs: a round-trip check of the export |
| `cast_built.json` | Per character: measured height, tris per LOD, bone list, materials, files and build time |

## The skeleton (shared by every character)

- **Bones.** MPFB `game_engine` rig: 53 bones with UE4-mannequin names.
  - `Root > pelvis > spine_01..03 > neck_01 > head`
  - `clavicle / upperarm / lowerarm / hand` for each side
  - 15 finger bones per hand (`thumb`, `index`, `middle`, `ring`, `pinky`, `_01..03`)
  - `thigh / calf / foot / ball` for each side
- **Same hierarchy for everyone.** All nine characters have the same bone names and hierarchy (the build asserts it). Bone lengths differ with each body. In UE, import the first character to make the Skeleton, then import the others onto that Skeleton (compatible: same hierarchy, different reference pose). Retarget translation for `pelvis` should be `AnimationScaled` and everything else `Skeleton`, so one animation set drives 1.62 m and 1.86 m men alike.
- **Rest pose.** A-pose: arms about 48° down from horizontal, palms in, hands slightly forward.
- **Axes.** The character faces **-Y**, +X is his left, Z is up, units are metres. This is the UE-mannequin convention as Blender sees it. The armature is named `Armature` in the files, so FBX import adds no extra root bone.
- **Skin influences.** At most 4 per vertex.
- **Feet.** On the ground at z = 0; soles sit at about -3 mm.

## Characters

| id | Who | Height | Head | Body | Kit |
|---|---|---|---|---|---|
| `tiund_lagleader` | Lag-leader of the Rauðlag, 46 | 1.80 | iron cap with mail curtain; grey-flecked full beard | mail shirt (lag-leaders only) over the quilted wadmal coat | measuring cord and knife; red lag tab on the hood-stamp sleeve patch |
| `tiund_netthrower` | net-thrower, 28, ginger | 1.86 | sealskin hood with the falcon-hood crest and top-knot; scruffy beard | walrus-hide jerkin with laced panels over the quilted coat; rope-guard sleeves | sinker bandolier (7 soapstone loom-weights); two sealskin drogue floats on the back; walrus-hide line coil; ochre role band |
| `tiund_thrownetter` | throw-netter, 36, wiry | 1.70 | iron cap and curtain; moustache | jerkin; rope-guard sleeves; turnshoes | line coil, knife, ochre band |
| `tiund_hornman` | horn-man, 52, heavyset | 1.75 | sealskin hood with crest; big grey beard | jerkin | cow horn on a strap, knife; woad role band |
| `tiund_smokeman` | smoke-man, 33 | 1.78 | iron cap and curtain; **felt smoke-mask with horn spout** (the eye slit between mask and cap) | jerkin; rope-guard sleeves | knife |
| `tiund_watch` | watch, 19, slight, freckled | 1.62 | sealskin hood with crest | jerkin; turnshoes | knife |
| `islander_woman` | Varðvík fisher-girl, 24 | 1.64 | braid, bare-headed (unmarried) | woad kirtle to the ankle; undyed apron; turnshoes | soapstone spindle-whorl, horn spoon, knife |
| `islander_oldman` | old crofter, 72 | 1.68 | madder nålbinding cap; white hair and beard | brown wadmal tunic; sheepskin cape, fleece out; leg-wraps; sealskin boots | knife, horn spoon |
| `islander_gaelwoman` | Inis Chaorainn woman, 48 | 1.66 | linen head-cloth knotted at the nape | madder kirtle; crotal-brown brat cape with a ring-pin; turnshoes | spindle-whorl, knife |

What every Tíund man wears:
- breeks, and a knee-length quilted wadmal coat with a flared skirt
- wool leg-wraps with garters below the knee
- sealskin boots or leather turnshoes
- a belt
- a leather hood-stamp patch on the left sleeve, with the Rauðlag's red wool tab sewn on

There are no horns on helmets, no full-face iron masks and no studs.

## How they are made

- **Body.**
  - MPFB human from `cast.json`. The macro height is solved by secant search to within 4 mm of `height_m`.
  - Detail targets vary the faces.
  - Skins are MakeHuman CC0, re-baked: tone, weathering, ruddy nose and cheeks, age spots, pores and wrinkles.
  - The body under opaque, rigidly coupled garments is deleted: rays are cast out along the skin normals, eroded one ring. Only the face, neck, hands, and the legs under long skirts remain.
- **Garments.** Three methods:
  - *shells*: body faces pushed out, then smoothing alternated with push-out, so the shell stays at least a gap away from the body and every earlier layer. Used for the tunic tops, jerkin, mail and breeks.
  - *lofts*: rings that are the polar convex envelope of the body plus earlier garments. Used for skirts, leg-wraps, sleeves, belt, bandolier, capes and the apron.
  - *ray-cast head rings*: cast from outside inward, so the mouth cavity is ignored. Used for the hood, head-cloth, iron cap, nålbinding cap and smoke-mask.

  Turnshoes are the convex hull of the foot (toes merge into one toe-box), subdivided and pushed out.
- **Weights.** Taken from the body: inverse-distance mix of the k nearest body vertices, top 4.
  - *Skirts.* Cloth in front of or behind a leg follows that thigh (up to 0.75 to 0.9 at the knee); cloth between the legs stays on the pelvis; near the waist the body's own weights take over.
  - *Capes.* The sides ride the upper arms like a short sleeve; the middle of the back follows `spine_03`.
  - *Rigid kit.* Caps, masks, horns, sinkers and floats take the body weights at their attachment point.
  - *QA.* `weights QA` posts each part's p95 drift from the deformed body in stride and throw poses. Only skirts and capes drift by design.
  - *Stray check.* A `WARNING stray geometry` line flags any part reaching more than 16 cm off the body (30 cm for skirts, capes and slung kit).
  - *Push-out limits.* Each push-out step is clamped to 4 cm, and shells snap back any vertex more than 9 cm beyond its offset.
  - *Solidify spikes.* After every solidify, any vertex more than about twice the thickness from the pre-solidify surface is pulled back. The log says so (`solidify spikes pulled back`).
- **Materials.**
  - Every garment is a procedural Cycles shader:
    - a numpy tile, tinted
    - AO grime, mud and splash by height
    - salt tide-lines and tar smears
    - sun fade on up-facing cloth, edge wear (pointiness), fold bumps
    - laced panel seams on walrus hide; soot on iron and felt
  - It is baked into one atlas per character (2048 px): **BaseColor** (+ alpha), **ORM** (R occlusion, G roughness, B metal) and **Normal** (OpenGL, tangent space).
  - In the glTF, the ORM image is both the `occlusionTexture` and the `metallicRoughnessTexture`.
  - Two outfit materials: `<id>_outfit` (opaque) and `<id>_outfit_masked` (alpha clip 0.5, the mail curtain). Both are two-sided.
  - Skin: `<id>_skin`, with the same three maps.
  - Hair, beard, brows and lashes are alpha-clip cards (0.35).
  - Eyes are the MakeHuman eyeball texture; the cornea shell is removed, leaving it for UE's eye shader in M7.
- **Wet-ready.** Roughness carries the material (wadmal 0.85 to 0.95, hide 0.6 to 0.8, iron 0.5 to 0.7, sealskin 0.65 to 0.75) and the dirt raises it. A UE wetness parameter can darken albedo and lerp roughness down without new maps.
- **LODs.**
  - LOD0 is at most 40,000 tris: the beard and outfit are decimated first if over.
  - LOD1 is 12,000 and LOD2 is 4,000 (collapse decimation; LOD2 drops lashes and brows).
  - Material slots are kept, so one UE material set serves all three.

## Importing into UE (for the integration role)

1. **Skeleton.** Import `tiund_lagleader_LOD0.glb` with Interchange glTF (or the FBX) as a Skeletal Mesh, creating a Skeleton, `SK_Person`.
2. **The rest of the cast.** Import the other eight onto `SK_Person`.
3. **LODs.** For each mesh, use LOD Settings → Import LOD 1 / 2 from `<id>_LOD1.glb` / `_LOD2.glb`. The bones are identical.
4. **Material instances.**
   - **Outfit.** Opaque and masked parents. ORM goes to AO, Roughness and Metallic. Two-sided. Add a `Wetness` scalar.
   - **Skin.** Subsurface profile; the Normal and Roughness from ORM.G.
   - **Hair.** Masked, two-sided; a hair shading model is optional.
5. **Facing.** The character faces -Y in Blender. Check the facing against the mannequin on the first import. `ADragonPerson` may need a -90° yaw on its mesh component (HuntKit props face +X).
6. **The M7 seam.** These bodies replace the primitive kit behind `IDragonPersonBody` (IMPL_M2 §2).

## Known weaknesses (honest list)

- **Faces.** MakeHuman faces with baked tone and pores read as real people at gameplay distances. In close-ups they stay a step below photoreal: no micro-displacement and no facial rig. Lips and eyelids do not move; the M2 acts never needed it. M7 MetaHuman faces replace them.
- **Hair is MakeHuman cards.** Beards read well at 3 m or more. The fisher-girl's braid is a painted shell, not strands.
- **No cloth simulation.**
  - *Skirts and capes are skinned.* In a full stride the front of the thigh can show through a knee-length skirt, the women's long kirtles stretch between the legs, and a deep crouch pushes the knees through any skirt. A capsule-collided Chaos Cloth on the skirt hems (and the brat) is the proper fix in UE.
  - *Capes are boxy in the A-pose.* They come down with the arms in animation.
- **Garments are watertight shapes, not sewn panels.**
  - No seams or hems as geometry: seams and lacing are in the normal map.
  - The tunic neckline is cut from body faces, so it is slightly stepped under the hoods.
- **Mail and fine detail.** Mail rings, weave and quilting are texture only. At 2048 px per character, the weave falls below a texel and reads as cloth tone. A UE detail-normal tiling pass would bring it back for close shots.
- **Simplified kit.**
  - Belt items are rigid (the knife, horn and spoon do not swing).
  - The drogue floats are rigid on the spine.
  - No props are in the meshes: fleyg pole, nets, torches and smoke pots stay with the HuntKit.
- **Fingers.** The rig has full finger bones and the MakeHuman weights. Grip poses are for the animation role.
- **Repeat values.** Six Tíund share one atlas recipe, so their wear patterns repeat in places (the noise is in object space, so bodies of different sizes shift it).
