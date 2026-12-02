# FIX_Terrain: the "grid-like" ground and the bald hunt camp

Status: diagnosis done and prototyped offline. **Not applied.** Apply after M3 lands, because M3 is editing
`DragonScatter.cpp/.h` and `DragonArchipelagoBuilder.cpp` right now. Re-anchor the snippets below against
whatever M3 leaves; the anchors quoted here are the working tree as of 2026-12-01 19:30.
`LandscapeShader.inl` is not touched by M3 (`git diff HEAD -- Source/DragonFlightEditor/Private/LandscapeShader.inl`
was empty), so the staged shader can replace it as a whole file.

User feedback: *"the third image has this terrible terrain it looks like grid like what"* (the image was
`Saved/mini/shots/hunt_hud_threats_m2fix.png`).

Everything is in `Staging/Terrain/`:

| File | What |
|---|---|
| `LandscapeShader_fix.inl` | Drop-in replacement for `Source/DragonFlightEditor/Private/LandscapeShader.inl`. Changes are marked `(FIX Fn)`. It has not been compiled (see Risks). |
| `make_ground_noise.py` | Bakes `T_GroundNoise`: 1024² tileable, linear, zero-bias noise in RGBA. It goes to `Tools/WorldBake/`, writing `Data/World/GroundNoise_1024.png`. |
| `camp_wear.py` | Bakes `T_CampWear` from Hunt.json (trampled, path, hearth). It goes to `Tools/HuntKit/`, writing `Data/World/CampWear_camp_lundr.png/.json`. |
| `T_GroundNoise.png`, `CampWear_camp_lundr.png/.json` | Outputs of the two tools (seed 7). Copy them to `Data/World/`. |
| `proto/terrain_proto.py` | A numpy ray-caster over the real 8129 heightmap and the baked masks. It renders the current shader (`ground`) and a line-for-line model of the fixed shader (`ground_fix`) from the same cameras. Views: `threats`, `alt125`, `eye`, `tiletest`. |
| `proto/hf_probe.py`, `hf_ridges.py`, `normal_quant.py`, `stripe_field.py`, `clump_grid.py` | The diagnostic probes cited below. |
| `renders/*_compare.png`, `FIX_Terrain_sheet.png` | Before/after images, top = before. |
| `crops/` | Crops of the game shots, the masks, the textures and the probe images. |

Run the probes with `python3 -I`, from the repo root.

---

## 1. Diagnosis

### (a) Visible texture repetition / "grid" banding from altitude: CONFIRMED, the main cause

1. **The 4 m `Forest` tile repeats with nothing to break it.** At the hud_threats camera (AGL 25 m, chase camera about
   45 m up, FOV 102°) the hillside is 100 % `Forest` layer. The shader samples it at `pm.xy/4` and at `pm.xy/17.2`, blended
   by distance only (`fd = smoothstep(25, 220, dist)`). At 40-90 m, `fd` is 0.02-0.25, so the 4 m tile dominates.
   - The scan (Poly Haven `forest_floor`) has strong low-frequency structure: 8×8 block means range 120-148/255. It has a
     darker column at ~1.5-2 m and brighter columns at 0.5 m and 3-3.5 m.
   - Tiled 4 m × 4 m, that structure becomes a lattice of stripes along both world axes.
   - In the screenshot the stripes converge on the view's vanishing point (`stripe_field.py`: line families at right angles,
     ~18-26 px spacing, ≈ 2 m = the tile's 2nd harmonic).
   - `terrain_proto.py --views threats` (before) reproduces the lattice from the shader alone. No grass, scatter or
     shadows are involved: `renders/threats_compare.png`, top.
   - The flat-plane isolation (`renders/tiletest_plain_hex_macro.png`, 4 m Forest tile from 125 m) shows the plain lattice
     on top. Spectral peak/median falls from 49.6 (plain) to 15.7 with hex tiling.
2. **The breakup noise is broken: the noise is read as linear values.**
   - `nz` and `nz2` (and `rush`) come from the aerial photos `FarGrassD` and `FarRockD`. Those are imported sRGB, so the
     sampler returns **linear** values: FarGrass.g mean 0.124 (sd 0.040), FarRock.r mean 0.136 (sd 0.088).
   - The remaps `g*2.2-0.9` and `r*2-1` were written for gamma values. They give `nz = -0.63 ± 0.09` and `nz2 = -0.73 ± 0.18`.
   - As a result, every "large-scale breakup", "patchy", "rush" and "drift" term is pinned near one end. `patchy` ≈ 0
     everywhere, and `rush` ≈ 0.82 everywhere.
   - The ground has almost no variation at 5-300 m. That is why it reads as a carpet from altitude, and why nothing hides
     the tiling.
3. **The 11 m mask texels are thresholded, which draws a staircase.**
   - `wForest = smoothstep(0.05, 0.55, mk.r)` and then `SHARP` turns the bilinear 4096² mask (11 m texels) into hard,
     binary regions. Their edges are 45° staircases and long straight runs (`crops/wforest_camp.png`).
   - From the air these read as ruler lines and a grid. See the straight green/yellow boundary in `crops/alert_edge.png`
     (from `hunt_alert_m2fix.png`). No noise is added before the threshold.

### (b) The bald, uniform clearing: CONFIRMED, four causes

1. **Forest floor is painted where no forest grows.**
   - At the camp `mk = (0.90 R forest, 0.90 G veg)` and `bio.b` (moorland) = 1.0.
   - The scatter grows trees with `Forest = max(mk.r, bio.r*0.8) * (1-volc) * (1-0.95*moor)`, which is 0.045 here: almost
     none.
   - The shader's `wForest` ignores the moorland, so the whole shelf (and Lundr's moors generally) is painted with the
     `forest_floor` scan: **autumn beech leaves on sand** (the code comment says "needle litter"). The only change is a
     0.6 desaturation and a yellow-olive tint.
   - That is the yellow plain in every hunt shot, and the leaf shapes visible at the dragon's feet in `hunt_capture_m2fix.png`.
2. **The clearing removes too much.** `ADragonScatter::Accept` drops Trees, Saplings, DeadWood **and Shrubs** out to
   `clearingInner` 60 m, fading to 110 m. That is about 3.5× the camp's 34 m radius, and nothing replaces them. There are
   no stumps, no brash and no undergrowth, even though DeadWood already includes Poly Haven `tree_stump_01/02`.
3. **The grass is thinned and the herbs are spread evenly.**
   - `GrassW` = (1.2 − 0.4·forest)·(1 − 0.6·moor) ≈ 0.32, so about 3.5 grass blades/m² instead of 11.
   - `HerbW` = 0.9·forest, so dandelions, ferns and shrubs come at about 0.45/m² on a stratified grid. They read as evenly
     spaced dots (`crops/campday_mid.png`).
4. **Nothing records that people live there.** There are no paths, no trampled ground and no bare earth or ash at the
   hearth.

### (c) Heightfield stepping / normal artefacts: mostly ruled out

- **No terracing.** The r16 quantum is 3.1 cm, and only 1.1 % of adjacent samples are equal at 8129
  (`hf_probe.py`, `crops/hf_camp_relief.png`). The high-pass shows gullies, not parallel ridges (`hf_ridges.py`).
- **8-bit landscape normals do not band visibly.** UE stores the heightmap normal in two 8-bit channels and filters it
  bilinearly per pixel. At the camp at 5.54 m texels the max error is |ΔN·L| = 0.0054, p99 0.003 (`normal_quant.py`,
  `crops/normal8bit_camp.png`).
- **Real limitation: no relief below about 5 m.** 16321 is just an upsample of 8129 (rms difference 0.16 m), and 8129
  adds 1 m rms over 4033. The mini builds 8129, so 5.54 m quads (confirmed: `LandscapeRes.txt` = 8129 on the mini).
  Hillsides are CG-smooth at camp scale, with no hummocks or sheep tracks. Only normal maps, albedo variation and
  scatter can carry that detail. This plan covers albedo and normals; a micro-relief bake is listed under Later.
- **Minor: detail normals ignore the slope.** The detail-normal blend `float3(tn.xy + N.xy, abs(tn.z)*N.z)` assumes a
  top-down tangent frame. On slopes over ~30° the relief leans toward world axes, not the surface. This is not a visible
  artefact in the shots, so it is left alone.

### (d) Rows / grid in scatter placement: partly

- **No rows from placement.** Candidates use a jittered grid with full-cell jitter, and the landscape grass uses
  `bUseGrid` with `PlacementJitter = 1`.
- **Grid from the clump noise: yes.**
  - `Clump()` is value noise on an **axis-aligned** lattice with smoothstep interpolation.
  - Groves are thresholded tightly (`Smooth(Clump(140 m), 0.64, 0.74)`), so they come out as plus-signs, squares and
    horizontal or vertical bars on a 140 m grid (`crops/scatter_groves_now_vs_fix.png`, left).
  - Shrubs (60 m), stones (40 m) and boulder fields (90 m) inherit the same bias.
- **Too-even density.** The grass and herb density is uniform at the cell scale, with no clumping. That reads as
  "planted".

---

## 2. Fix overview

| # | Fix | Where |
|---|---|---|
| F1 | Hex tiling (Mikkelsen 2022, JCGT 11(2)) for every top-projected layer: a world-space hex lattice shared by all layers, with a random rotation and offset per vertex and luminance-aware blend weights. Near lattice 2.2 m, far 9.5 m. The near/far split is driven by distance and a macro noise. | shader |
| F2 | Forest floor only where the scatter grows a wood (same biome formula as `Accept`). | shader |
| F3 | Noise before every mask threshold (no staircases). Moorland becomes a heather/grass mosaic at tussock-to-100 m scale, and heather gets its own colour. | shader |
| F4 | New linear `T_GroundNoise`. `nz`/`nz2` keep the means everything was tuned against but now vary as intended. | tool + builder + shader |
| F5 | Macro variation: 3 rotated octaves (~900/230/97 m) of brightness (±15 %) and hue (straw ↔ wet green). | shader |
| F6 | Albedo calibration on the moors: heath ×3, bog ×2.4. Heath albedo was about 0.008. | shader |
| F7 | Height-leaning blend: a layer's weight leans on its own detail luminance, so transitions follow tufts and stones. | shader |
| F8 | Camp wear: `T_CampWear` (trampled, path, hearth ash) from Hunt.json. Paths are trodden earth, the trampled ground is bleached, and the hearth is ash. Grass and herbs are removed on the paths. A new `LGT_Trampled` adds short tufts. | tool + builder + shader |
| F9 | Grass in tussocks (density × clump noise), herbs in drifts, moor grass following the mosaic. | shader |
| F10 | Scatter: `ClumpOrganic` (rotated, warped, 2 octaves) replaces lattice value noise. A hunt clearing becomes felled ground: no trees out to Inner→Outer as now, but undergrowth is cleared only in the trodden core (45-65 % of Inner ≈ the camp radius), stumps and logs lie in the ring, and the small ground cover thins only in the core. | `DragonScatter.cpp/.h`, `DragonHuntTerrain.cpp` |
| F11 (opt.) | Texture swap: `Forest` → Poly Haven `forrest_ground_03` (pine needles, CC0), path earth → `dirt_floor` (CC0). The current Forest scan is deciduous autumn leaves in a conifer world. | Downloads + CREDITS |

Prototype result: `Staging/Terrain/FIX_Terrain_sheet.png` (game shot, then before/after at the hud_threats view and at
125 m), `renders/eye_compare.png` (5 m up at the camp edge) and `renders/tiletest_plain_hex_macro.png`.

- **Lattice:** gone at every altitude.
- **Ground:** reads as a moor mosaic.
- **Camp:** reads as a place, with a trodden track to the drag-road, paths radiating from the hearth and bleached
  trampled turf.

The prototype has no grass cards, scatter, shadows or exposure adaptation. In-engine, F8/F9's grass removal on the
paths adds most of the camp's legibility at low altitude.

---

## 3. Shader: `LandscapeShader.inl`

Apply by **replacing the file** with `Staging/Terrain/LandscapeShader_fix.inl`, after deleting its 5-line STAGED header.
The essential edits, before → after:

**F4: noise source** (top of the shader):
```hlsl
// before
float nz  = Texture2DSample(FarGrassD, FarGrassDSampler, pm.xy / 900.0).g * 2.2 - 0.9;
float nz2 = Texture2DSample(FarRockD,  FarRockDSampler,  pm.xy / 230.0).r * 2.0 - 1.0;
// after
#define GN(uv) Texture2DSample(GNoise, GNoiseSampler, uv)
float4 s900 = GN(pm.xy / 900.0);
float4 s230 = GN(RT(pm.xy, 0.8, 0.6) / 230.0 + 0.37);
float4 s97  = GN(RT(pm.xy, 0.34, -0.94) / 97.0 + 0.5);
float4 s21  = GN(RT(pm.xy, 0.2, 0.98) / 21.0 + 0.21);
float nz  = -0.63 + (s900.r - 0.5) * 1.2;   // old mean kept: every threshold was tuned on it
float nz2 = -0.73 + (s230.g - 0.5) * 1.5;
```
`rush` changes from `FarGrassD.g` at 37 m to `0.78 + 0.34 * s97.r`.

**F8: camp wear lookup** (after the climate block): `cw = Texture2DSampleLevel(CampWear, …)` inside a branch on
`CampRect`. Outside the camp's square, `cw` is 0.

**F2 / F3: weights:**
```hlsl
// before
float wForest = land * smoothstep(0.05, 0.55, mk.r);
float wGrass  = land * mk.g * (1.0 - wForest);
float wHeath  = land * saturate(1.0 - mk.g) * (1.0 - wForest);
...
wHeath = lerp(wHeath, wHeath + wGrass * 0.8, bio.b); wGrass *= 1.0 - bio.b * 0.8;
// after
float edge = (s900.a - 0.5) * 0.55 + (s97.b - 0.5) * 0.25 + (s230.g - 0.5) * 0.2;
float forestT = max(mk.r, bio.r * 0.8) * (1.0 - bio.g) * (1.0 - 0.95 * bio.b);   // = ADragonScatter::Accept
float wForest = land * smoothstep(0.15, 0.50, forestT + edge);
float veg     = saturate(mk.g + edge * 0.9);
float wGrass  = land * smoothstep(0.25, 0.75, veg) * (1.0 - wForest);
float wHeath  = land * (1.0 - smoothstep(0.25, 0.75, veg)) * (1.0 - wForest);
...
{   // moorland mosaic
	float mosaic = s230.r * 0.55 + s97.a * 0.35 + (s21.b - 0.5) * 0.45 - (flow - 0.15) * 0.4 + smoothstep(0.1, 0.4, slope) * 0.08;
	float hf = smoothstep(0.38, 0.62, mosaic); float soft = wGrass + wHeath;
	wHeath = lerp(wHeath, soft * hf, bio.b); wGrass = lerp(wGrass, soft * (1.0 - hf), bio.b);
}
wMud = max(wMud, saturate(cw.g * 1.1 + cw.b) * (1.0 - wCliff));   // F8 trodden earth
```
The woodland-biome boost line also gets `* (1.0 - 0.95 * bio.b)`.

**F1 / F6 / F7: `TOPLAYER`** changes from `(L, S, W, TINT, RMUL, NS)` with 2 plain scales to
`(L, S, W, TINT, RMUL, NS, GAIN, IML)`:
- Near scale: hex albedo ×3, hex normal ×3 (each rotated back into world axes), ARM ×1 at the strongest vertex.
- Far scale (4.3×): hex albedo ×3, normal ×1, ARM ×1.
- Each scale sits in its own `[branch]` on `gFar = saturate(fd + (s230.r - 0.5) * 0.7)`, so most pixels pay for one scale only.
- Weight: `k = W * exp2((lum(c) * IML - 1) * 1.5)`, accumulated in `kS`. C, R and AO are divided by `kS` after the cliff
  block; the cliff adds `k = wCliff`.
- The lattice (`HEXGRID`/`HEXVTX`) is computed once per pixel, before the layers. It uses an integer hash, because sin
  hashes lose precision at about 20,000 cells.

Per-layer constants:

| Layer | GAIN | IML (1 / the scan's mean linear luminance) |
|---|---|---|
| Scree | 1 | 13.7 |
| Grass | 1 | 4.03 |
| Heath | lerp(1, 3, bio.b) | 18.2 |
| Forest | 0.9 | 3.73 |
| Sand | 1 | 5.52 |
| Shingle | 1 | 16.4 |
| Snow | 1 | 2.63 |
| Mud | lerp(1, 2.4, bio.b) | 15.2 |

Tint changes:
- **Heath, moorland branch:** `lerp(float3(0.15,0.18,0.08), float3(0.17,0.13,0.10), smoothstep(0.35,0.65, s97.b*0.7 + (s230.g-0.5)*0.15 + 0.15))`,
  for bilberry green and ling.
- **Mud:** lerped toward `DESAT(0.6) * float3(0.54,0.39,0.27)` (trodden peaty earth) by `cw.g`.

**F5 / F8: after the renormalisation**, before the far field: the macro block (`mv` from `s900.g`, `s230.a`, `s97.g`).
Then the trampled colour `C * (1.55, 1.35, 0.72)` by `cw.r`, the ash `(0.035, 0.032, 0.03)` by `cw.b`, and roughness
0.95 on the ash.

**F9 / F8: grass outputs** (end of the shader):
```hlsl
GrassW *= lerp(0.55, 1.15, smoothstep(0.3, 0.7, s21.a)) * lerp(1.0, 0.4 + 1.2 * wGrass / wSum, bio.b);
HerbW  *= smoothstep(0.42, 0.68, s97.b) * 1.8;
GrassW *= (1.0 - saturate(cw.g * 1.3 + cw.b)) * (1.0 - 0.7 * cw.r);
HerbW  *= (1.0 - saturate(cw.g * 1.3 + cw.b)) * (1.0 - 0.85 * cw.r);
TrampW = saturate(cw.r * (1.0 - saturate(cw.g * 1.3 + cw.b)) * above);
```
Everything else (cliffs, far field, lava, canopy, wet, splash, rain, sea floor) is unchanged.

---

## 4. Tools and data (copy after M3)

```
cp Staging/Terrain/make_ground_noise.py Tools/WorldBake/
cp Staging/Terrain/camp_wear.py        Tools/HuntKit/
python3 -I Tools/WorldBake/make_ground_noise.py Data/World/GroundNoise_1024.png --seed 7
python3 -I Tools/HuntKit/camp_wear.py --hunt Data/World/Hunt.json --noise Data/World/GroundNoise_1024.png \
        --camp camp_lundr --out Data/World/CampWear_camp_lundr.png
```

The outputs are about 4 MB and 0.2 MB of PNG, plus 30 bytes of JSON. Commit them like the other `Data/World` bakes.

If you rerun `camp_wear.py` (for example after Hunt.json moves a spot), delete `Content/World/Data/T_CampWear.uasset`
first. `ImportTexture` keeps an existing asset.

---

## 5. Builder: `DragonArchipelagoBuilder.cpp`

**5.1 `ImportGroundTextures()`.** After the masks loop, before `Log(TEXT("ground textures imported"));`:
```cpp
	// (FIX_Terrain F4/F8) the ground shader's noise (tileable, linear, uncompressed, mipped) and the hunt
	// camp's worn ground (linear, uncompressed, no mips; sampled at level 0 inside its square only)
	for (const TCHAR* Pair : { TEXT("GroundNoise_1024.png|T_GroundNoise"), TEXT("CampWear_camp_lundr.png|T_CampWear") })
	{
		FString File, Name; FString(Pair).Split(TEXT("|"), &File, &Name);
		if (UTexture2D* T = ImportTexture(BakeDir() / File, TEXT("/Game/World/Data"), Name, false, true))
		{
			const bool bNoise = Name == TEXT("T_GroundNoise");
			if (T->CompressionSettings != TC_VectorDisplacementmap || T->SRGB)
			{
				T->CompressionSettings = TC_VectorDisplacementmap; T->SRGB = false;   // block compression bands smooth noise
				T->MipGenSettings = bNoise ? TMGS_SimpleAverage : TMGS_NoMipmaps;
				T->AddressX = T->AddressY = bNoise ? TA_Wrap : TA_Clamp;
				T->PostEditChange();
				UEditorAssetLibrary::SaveLoadedAsset(T, false);
			}
		}
	}
```
`TexObj` binds every texture with `SSM_Wrap_WorldGroupSettings`, so the material samples wrap regardless. The shader
only samples `T_CampWear` inside its square.

**5.2 `CreateLandscapeMaterial()`.**
```cpp
	// before
	AddIn(TEXT("MaskA")); AddIn(TEXT("MaskB")); AddIn(TEXT("MaskC")); AddIn(TEXT("FlowMask"));
	// after
	AddIn(TEXT("MaskA")); AddIn(TEXT("MaskB")); AddIn(TEXT("MaskC")); AddIn(TEXT("FlowMask"));
	AddIn(TEXT("GNoise")); AddIn(TEXT("CampWear")); AddIn(TEXT("CampRect"));     // FIX_Terrain F4/F8
```
```cpp
	{ FCustomOutput O; O.OutputName = TEXT("HerbW"); O.OutputType = CMOT_Float1; Cu->AdditionalOutputs.Add(O); }
	{ FCustomOutput O; O.OutputName = TEXT("TrampW"); O.OutputType = CMOT_Float1; Cu->AdditionalOutputs.Add(O); }   // F8 (output 6)
```
After `Connect(TEXT("FlowMask"), …);`:
```cpp
	Connect(TEXT("GNoise"), TEXT("/Game/World/Data/T_GroundNoise.T_GroundNoise"), SAMPLERTYPE_LinearColor);
	Connect(TEXT("CampWear"), TEXT("/Game/World/Data/T_CampWear.T_CampWear"), SAMPLERTYPE_LinearColor);
	{
		// the camp's square in metres: (x0, y0, 1/size, on); off (w = 0) when the bake is missing
		FLinearColor Rect(0.f, 0.f, 1.f, 0.f);
		FString Js; TSharedPtr<FJsonObject> O;
		if (FFileHelper::LoadFileToString(Js, *(BakeDir() / TEXT("CampWear_camp_lundr.json")))
			&& FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Js), O) && O.IsValid())
			Rect = FLinearColor(O->GetNumberField(TEXT("x0")), O->GetNumberField(TEXT("y0")), 1.0 / O->GetNumberField(TEXT("size")), 1.f);
		UMaterialExpressionVectorParameter* CR = Expr<UMaterialExpressionVectorParameter>(M, -1000, Y); Y += 90;
		CR->ParameterName = TEXT("CampRect"); CR->DefaultValue = Rect;
		UMaterialEditingLibrary::ConnectMaterialExpressions(CR, TEXT("RGBA"), Cu, TEXT("CampRect"));
	}
```
These use `Dom/JsonObject.h`, `Serialization/JsonSerializer.h` and `Serialization/JsonReader.h`. `LoadWorldJson()`
already pulls them in.

Grass types (`int32 Out = 4;` stays):
```cpp
	// after the Herbs MakeGrass(...)
		// FIX_Terrain F8: short, flattened tufts where the camp's people mill about
		ULandscapeGrassType* Tramp = MakeGrass(TEXT("LGT_Trampled"),
			Pick(Gr, { TEXT("grass_medium_01_tiny"), TEXT("grass_medium_01_mid") }),
			700.f, 4000, 6000, FVector2f(0.35f, 0.6f));
	// before
		for (ULandscapeGrassType* G : { Meadow, Herbs })
	// after
		for (ULandscapeGrassType* G : { Meadow, Herbs, Tramp })   // custom outputs 4 GrassW, 5 HerbW, 6 TrampW
```
Rebuild with `-run=BuildArchipelago -Textures` once (imports the two textures and rebuilds the material). After that,
`-MaterialsOnly` is enough for shader tuning.

**Order matters.** `T_GroundNoise` and `T_CampWear` must exist in `/Game/World/Data` before any `-MaterialsOnly`
rebuild. `Connect()` loads each by path into a `TexObj`; if the asset is missing it binds a null texture, the material
fails to compile, and `M_Archipelago` falls back to the default grey grid, which is the very look this fix removes. So:
1. Run `make_ground_noise.py` and `camp_wear.py` (§4) and sync `Data/World`.
2. Run `-Textures` (it imports, then builds the material).
3. Only after that, use `-MaterialsOnly`. Before trusting a shot, check that the builder log has no
   `! failed to import …GroundNoise_1024.png` / `…CampWear_camp_lundr.png` line, that both `.uasset`s exist under
   `Content/World/Data/`, and that the editor log shows no material compile error for `M_Archipelago`.

The staged `.inl` defines 13 function-scope macros (`SG RT LW GN SHARP UNPACK HEXGRID HEXVTX HEX3D HEX3N HEX1 TOPLAYER
DESAT`) and `#undef`s every one before `return C;`. A read-through against UE 5.8's `MaterialTemplate.ush`, `Common.ush`
and the BasePass shaders found no name collisions and no HLSL syntax errors. Even so, the first shader compile on the
mini is the real test.

---

## 6. Scatter: `DragonScatter.h/.cpp`, `DragonHuntTerrain.cpp` (F10)

**Header** (`DragonScatter.h`, next to `AddClearing` / `ClearingFactor`):
```cpp
	// before
	static void AddClearing(const FVector2D& CentreM, float InnerM, float OuterM);
	static float ClearingFactor(double XM, double YM);
	// after
	/** bFelledRing (hunt camps): undergrowth is cleared only in the trodden core (45-65% of Inner); stumps lie in the ring. */
	static void AddClearing(const FVector2D& CentreM, float InnerM, float OuterM, bool bFelledRing = false);
	static float ClearingFactor(double XM, double YM);
	/** Undergrowth gate: a felled ring's core only; other clearings exactly as ClearingFactor. */
	static float UndergrowthFactor(double XM, double YM);
	/** 0 inside a felled ring's trodden core, 1 elsewhere (settlement clearings don't count). */
	static float CampCoreFactor(double XM, double YM);
	/** 1 in a felled ring (out of the trodden core, inside where the wood stands again), 0 everywhere else:
	 *  settlement clearings and open ground get nothing from it. */
	static float FelledRingFactor(double XM, double YM);
```

**`DragonScatter.cpp`, anonymous namespace.** Add after `Clump()`:
```cpp
	/** (FIX_Terrain F10) Clump() on a lattice turned 31 degrees, its domain warped by a second lattice and an
	 *  octave at 0.43x mixed in: ragged stands lying at no angle, where plain value noise on an axis-aligned
	 *  grid drew squares, plus signs and bars that read from the air. Same range, ~the same cover. */
	float ClumpOrganic(double XM, double YM, double CellM, uint32 Seed)
	{
		const double C = 0.8577, S = 0.5141;
		const double XR = C * XM - S * YM, YR = S * XM + C * YM;
		const double WX = (Clump(XR, YR, CellM * 0.9, Seed + 101) - 0.5) * CellM * 0.8;
		const double WY = (Clump(XR + 517.0, YR - 233.0, CellM * 0.9, Seed + 202) - 0.5) * CellM * 0.8;
		const float N = Clump(XR + WX, YR + WY, CellM, Seed) * 0.7f + Clump(YR - WY, -XR + WX, CellM * 0.43, Seed + 7) * 0.3f;
		return FMath::Clamp((N - 0.5f) * 1.35f + 0.5f, 0.f, 1.f);
	}
```
Clearings. **Edit the existing definitions; do not add second ones** (a second `AddClearing` or `ClearClearings` is a redefinition error). M3's `ClearClearings` also resets `GRockClears` (the boulder-free rings, `DragonScatter.cpp` ~223-227): keep that line, or the rings leak across PIE worlds.
```cpp
	// before (anonymous namespace)
	TArray<FVector4f> GClearings;
	// after
	TArray<FVector4f> GClearings;
	TArray<bool> GClearingFelled;      // parallel to GClearings
```
The existing `AddClearing`, edited in place (signature and one line):
```cpp
	// before
void ADragonScatter::AddClearing(const FVector2D& CentreM, float InnerM, float OuterM)
{
	GClearings.Add(FVector4f((float)CentreM.X, (float)CentreM.Y, InnerM, FMath::Max(OuterM, InnerM + 1.f)));
}
	// after
void ADragonScatter::AddClearing(const FVector2D& CentreM, float InnerM, float OuterM, bool bFelledRing)
{
	GClearings.Add(FVector4f((float)CentreM.X, (float)CentreM.Y, InnerM, FMath::Max(OuterM, InnerM + 1.f)));
	GClearingFelled.Add(bFelledRing);
}
```
The existing `ClearClearings`, one line added (M3's `GRockClears.Reset()` stays):
```cpp
	// before
void ADragonScatter::ClearClearings()
{
	GClearings.Reset();
	GRockClears.Reset();
}
	// after
void ADragonScatter::ClearClearings()
{
	GClearings.Reset();
	GClearingFelled.Reset();
	GRockClears.Reset();
}
```
New functions, after `ClearingFactor`:
```cpp
float ADragonScatter::UndergrowthFactor(double XM, double YM)
{
	float F = 1.f;
	for (int32 i = 0; i < GClearings.Num(); ++i)
	{
		const FVector4f& C = GClearings[i];
		const float D = (float)FMath::Sqrt(FMath::Square(XM - C.X) + FMath::Square(YM - C.Y));
		F = FMath::Min(F, GClearingFelled[i] ? Smooth(D, C.Z * 0.45f, C.Z * 0.65f) : Smooth(D, C.Z, C.W));
	}
	return F;
}
float ADragonScatter::CampCoreFactor(double XM, double YM)
{
	float F = 1.f;
	for (int32 i = 0; i < GClearings.Num(); ++i)
		if (GClearingFelled[i])
		{
			const FVector4f& C = GClearings[i];
			F = FMath::Min(F, Smooth((float)FMath::Sqrt(FMath::Square(XM - C.X) + FMath::Square(YM - C.Y)), C.Z * 0.45f, C.Z * 0.65f));
		}
	return F;
}
float ADragonScatter::FelledRingFactor(double XM, double YM)
{
	// per felled clearing: cleared of trees (1 - its own clearing ramp) AND out of its trodden core
	float F = 0.f;
	for (int32 i = 0; i < GClearings.Num(); ++i)
		if (GClearingFelled[i])
		{
			const FVector4f& C = GClearings[i];
			const float D = (float)FMath::Sqrt(FMath::Square(XM - C.X) + FMath::Square(YM - C.Y));
			F = FMath::Max(F, (1.f - Smooth(D, C.Z, C.W)) * Smooth(D, C.Z * 0.45f, C.Z * 0.65f));
		}
	return F;
}
```
`Accept()`:
```cpp
	// before
	if (L.Kind == EDragonScatterKind::Tree || L.Kind == EDragonScatterKind::Sapling || L.Kind == EDragonScatterKind::DeadWood || L.Kind == EDragonScatterKind::Shrub)
		if (Rand > ClearingFactor(XM, YM)) return false;
	// after
	// (FIX_Terrain F10) a hunt clearing is felled ground, not a bald disc: no trees in any of it (the hunt's
	// sightlines), but shrubs, bracken and logs only out of the trodden core; ground cover thins in the core.
	if ((L.Kind == EDragonScatterKind::Tree || L.Kind == EDragonScatterKind::Sapling) && Rand > ClearingFactor(XM, YM)) return false;
	if ((L.Kind == EDragonScatterKind::DeadWood || L.Kind == EDragonScatterKind::Shrub) && Rand > UndergrowthFactor(XM, YM)) return false;
	if ((L.Kind == EDragonScatterKind::Ground || L.Kind == EDragonScatterKind::Stone) && Rand > FMath::Lerp(0.35f, 1.f, CampCoreFactor(XM, YM))) return false;
```
In `case EDragonScatterKind::DeadWood:` after `P = …;`:
```cpp
		// (FIX_Terrain F10) the felled ring: stumps of what was cut (tree_stump_01/02) and logs not yet hauled,
		// where a wood would stand - between the trodden core and the standing trees. Felled (hunt) clearings
		// only: FelledRingFactor is 0 in settlement rings (Varðvík and the settlements keep their ground).
		P = FMath::Max(P, 0.6f * Forest * FelledRingFactor(XM, YM));
```
(An earlier draft used `(1 - ClearingFactor) * CampCoreFactor` here. That is positive in every non-felled clearing ring too, since `CampCoreFactor` is 1 there, so it would have strewn stumps and logs through the settlements.)
Then replace `Clump(` with `ClumpOrganic(` in the Tree grove (140, 5), Shrub (60, 29) and Stone (40, 19) terms.

Rock boulder fields (90, 17) are optional. Switching them moves collidable rocks everywhere; check the `42*`/`43_walk`
and hunt shots.

**`DragonHuntTerrain.cpp`, `FHuntTerrain::AddClearing`:**
```cpp
	// before
	ADragonScatter::AddClearing(C.C, C.In, C.Out);
	// after
	ADragonScatter::AddClearing(C.C, C.In, C.Out, /*bFelledRing*/ true);
```
Perception is unchanged: `FHuntTerrain::ForestAt` still uses mask × clearing, and shrubs and logs are not in perception.
Settlement clearings (`DragonGameMode.cpp`) keep the old behaviour.

---

## 7. Verify

**Offline, before touching the engine:**
`python3 -I Staging/Terrain/proto/terrain_proto.py /tmp/out --w 960 --views threats,alt125,eye` (about 4 min), plus
`--views tiletest`. If you tune the shader, update `ground_fix()` alongside it; it mirrors the .inl line for line.

**In engine (`Tools/mini.sh shot <ONLY> <TAG>`, then Read the PNGs):**

| Shot | Altitude / range | Pass |
|---|---|---|
| `hunt_hud_threats` | AGL 25 m, chase camera at ~45 m | No lattice or stripes on the hillside. A moor mosaic. Paths from the hearth visible. |
| `hunt_alert` | AGL 30 m, 60 m off | Same. No straight green/yellow boundary or staircase edge. |
| `hunt_camp_day` / `hunt_camp_night` | ~60 m oblique | Trampled ring, trodden paths and ash at the hearth. Grass gone on the paths. Shrubs and stumps in the 34-110 m ring. Herbs in drifts. |
| `hunt_capture`, `hunt_knockdown` | eye level / 5 m | No autumn leaves. Short trampled tufts. Hex seams invisible at 2-20 m. |
| NEW `hunt_camp_alt125` | 125 m | See the snippet below. The camp reads as a place, and there is no grid. |
| `40_skim_knife`, `41b_shore_low`, `42a/b/c_land_*`, `43_walk`, `43b_gallop` | 2-300 m | Regressions: beaches, cliffs, snow edges, woods. Use `Tools/imgdiff.py` against `*_m2mech`; the run-to-run noise band is meanAbs 3-19. |
| M3's `vardvik_*` / settlement shots, plus any snow or glacier isle shot | various | F2/F4/F6 change ground everywhere; check that nothing turned to coal or straw. |

New shot, in `DragonHuntShots.cpp` next to `hunt_hud_threats`:
```cpp
	{
		// 125 m over the camp shelf, looking south-east 40 deg down: the altitude the tiling and the bald camp read worst.
		FDragonHuntShotSpec& S = Add(TEXT("hunt_camp_alt125"), ShotCampDay, 11.f, 6.f);
		S.CamM = Shots_Ground(T, C.CentreM + FVector(-60.0, -150.0, 0.0)) + FVector(0.0, 0.0, 125.0);
		S.CamRot = Shots_Look(S.CamM, Shots_Ground(T, C.CentreM + FVector(30.0, 40.0, 0.0)));
		S.CamFov = 75.f;
	}
```

**Perf:**
- Run `Tools/mini.sh game benchTerrain -Bench -BenchQuit` and `-Bench -BenchOnly=hunt_camp -BenchQuit`, before and
  after.
- Budget: **+0.8 ms GPU at 1600×900 on the mini**. Every bench view stays within 1.5 fps of its pre-fix figure. The most
  recent pre-fix runs: hunt_camp 28.3-31.1 fps, isles 34-46 fps.

---

## 8. Perf budget (estimate)

- **Texture fetches per active top layer:** today 6 (near D/N/A + far D/N/A, both always). After the fix: 7 near-only,
  5 far-only, 12 in the mid band where both scales show.
- **Per pixel overall:** most pixels resolve to 1 layer (SHARP), transitions to 2.
- **Uniform-flow fetches:** +4 `GNoise` samples, replacing 2 aerial-noise samples, so +2 net.
- **CampWear:** +1 fetch, only inside the camp square.
- **ALU:** 2 hex lattices, 6 integer hashes with sincos, and per layer 3 luminance dots plus pow: roughly +120 ALU per
  pixel.
- **Expected cost:** +0.3-0.6 ms on the M4 Pro at 1600×900.
- **Memory:** T_GroundNoise 5.6 MB (RGBA8 with mips), T_CampWear 1 MB.
- **LGT_Trampled:** ~7/m² over ~1,800 m² of trampled ground ≈ 12k instances within 40-60 m, about 0.1 ms. No shadows,
  as for the other grass.
- **Fallback if over budget:** drop the far-scale hex to a single tap (5 → 3 fetches), or raise the near hex cell to 3 m.

---

## 9. Risks

1. **The shader has not been compiled.** There is no HLSL compiler on this Mac. The macros use HLSL-2021-safe constructs
   (`asuint(int2)`, `uint2` ops, `all()`, ternaries on float2) that DXC → SPIR-V → Metal accepts. Still, the first
   `-MaterialsOnly` build is the real test; read its log for `M_Archipelago` errors. The material falls back to the grey
   grid on failure, so check the shots.
2. **World-wide look change**, not only at the camp:
   - **F2:** forest floor leaves every moorland and volcanic forest-mask area.
   - **F3:** every moor becomes a mosaic.
   - **F6:** moor heath is 3× brighter.
   - **F4:** `nz`/`nz2` now vary by ±0.2, which moves snow-line, beach and outcrop edges by a few metres. Their means are
     kept.

   Re-shoot the M1/M3 flight and settlement shots.
3. **Scatter layout changes everywhere `ClumpOrganic` replaces `Clump`.** The new groves, shrubs and stones sit in new
   places, and shots framed on old trees change. Rocks stay put unless you opt in.
4. **Undergrowth returns to the 34-110 m ring of the Lundr camp.** Shrubs up to 2.6 m could hide a hunter from the
   player's camera. Perception is unaffected. Check `hunt_alert` and `hunt_hud_threats` for hidden marks.
5. **Hex tiling can soften contrast.** The luminance weights (Mikkelsen's 0.6) keep it. The single-tap ARM can step
   roughness at hex borders; this is subtle.
6. **`T_CampWear` covers one camp.** M4+ camps need an atlas (a `CampRect` array or a texture array).
7. **Only `-Res=8129` was profiled.** On a PC at 16321 nothing changes in the shader.
8. **The prototype's colours are not the engine's.** It uses fixed exposure and a Reinhard curve, so its greens look
   lighter and more saturated than UE's eye adaptation will. Tune `GAIN`, the moor tints and the macro strength on the
   mini, not from the PNGs.

## 10. Later (not in this fix)

- **F11 texture swaps** (CC0, Poly Haven; record them in `Data/Downloads/CREDITS.txt`): `forrest_ground_03` (pine needles)
  for Forest, `dirt_floor` for paths. A real heather or moss scan would help too; Poly Haven has none, and ambientCG
  (CC0) is the next place to look.
- **Micro-relief:** bake hummock and terracette noise (0.2-0.5 m amplitude, 3-8 m wavelength) into the 16321 heightmap
  for PC, or Nanite landscape displacement once it is stable on Metal.
- **Rotate detail normals into the surface frame on steep turf** (the minor point in 1(c)).

## 11. Later: FIX_WorldRealism (applied 2026-12-02)

The cliff block, the fell heath tint and the rock weathering's snow line were changed afterwards, together with crag and
sea-stack scatter, Varðvík's standable ground and Mór's cairn shot: see `Docs/Design/FIX_WorldRealism.md`. Everything this
fix did (hex tiling, the mosaic, camp wear, `ClumpOrganic`) is unchanged by it.
