// HLSL for the archipelago ground. Pasted into a Custom material node by
// DragonArchipelagoBuilder.cpp. Everything the web game's terrainmat.js did
// (rock on steep ground, scree, sand and shingle at the water, turf, heath,
// forest floor under the woods, mud by the lakes and on trodden pads, snow
// above the snow line and on the glaciers), redone with 4K scanned PBR
// textures, triplanar cliffs, distance-blended tiling and a far-field layer.
//
// Inputs (see the builder): P (abs world pos, cm), Nv (vertex normal, world), Wet (MPC_Weather, 0..1),
// Cam (camera pos, cm), WS (world size, m), SnowLine (m), and texture objects
// <Layer>D / <Layer>N / <Layer>A for Cliff Scree Grass Heath Forest Sand
// Shingle Snow Mud, plus FarRockD FarGrassD FarSnowD, MaskA, MaskB, MaskC (biomes), FlowMask,
// (FIX) GNoise (T_GroundNoise, linear, wrap), CampWear (T_CampWear, linear, clamp) and CampRect
// (x0, y0, 1/size, on; metres). (FIX_WorldRealism) CliffD/N/A are bound to the basalt scan (dark_rock_02) and
// CliffMD / CliffMN (marble_cliff_04) carry the cliffs' macro joints and benches.
// Outputs: return = base colour; NormalWS, Rough, AmbOcc; GrassW, HerbW, (FIX F8) TrampW (grass-map weights).
// In parts, joined at run time by LandscapeHLSL(): MSVC allows at most 16 KB in one string literal and 64 KB
// after joining adjacent ones (the whole shader as TCHAR is over that). Plain UTF-8 char.
static const char* const GLandscapeHLSLParts[] = {
R"HLSL(
float3 pm = P * 0.01;
float3 N = normalize(Nv);
// Screen-space rates of change of the world position, taken here in uniform control flow.
// Textures sampled inside the [branch] blocks below use them explicitly: derivatives inside a
// branch whose condition varies per pixel are undefined, and on Metal that picked the smallest
// mips - sand, shingle and scree showed as blocky checkerboards of a few big texels.
float3 GX = ddx(pm), GY = ddy(pm);
#define SG(T, uv, gx, gy) Texture2DSampleGrad(T, T##Sampler, uv, gx, gy)
#define RT(v, c, s) float2((c) * (v).x - (s) * (v).y, (s) * (v).x + (c) * (v).y)
#define LW float3(0.299, 0.587, 0.114)
float2 muv = pm.xy / WS + 0.5;
float4 mk = Texture2DSample(MaskA, MaskASampler, muv);
float4 mk2f = Texture2DSample(MaskB, MaskBSampler, muv);   // A: dry (FIX_Pass2, Tools/WorldBake/lake_mask.py): 0 on a lake's bed
float3 mk2 = mk2f.rgb;
float3 bio = Texture2DSample(MaskC, MaskCSampler, muv).rgb;     // R woodland  G volcanic  B moorland (biomes.py)
float flow = Texture2DSample(FlowMask, FlowMaskSampler, muv).r;   // drainage: gully floors, streams
float dist = length(P - Cam) * 0.01;
float h = pm.z;
float slope = saturate((1.0 - N.z) * 2.6);

// (FIX F4) Noise. T_GroundNoise is tileable and LINEAR, every channel mean 0.5 / std 0.16
// (Tools/WorldBake/make_ground_noise.py): R smooth macro fbm, G mid fbm, B clump band, A warped fbm.
// Four fetches at rotated, non-commensurate scales, in uniform control flow (automatic mips).
// The old nz / nz2 were read from the aerial scans through their sRGB samplers, so they came back
// LINEAR (FarGrass.g mean 0.124, FarRock.r 0.136) and their remaps, written for gamma values, pinned
// them at nz = -0.63 +- 0.09 and nz2 = -0.73 +- 0.18. Every threshold below was tuned against those
// means, so they are KEPT, and the noise now gives them the spread their comments describe.
#define GN(uv) Texture2DSample(GNoise, GNoiseSampler, uv)
float4 s900 = GN(pm.xy / 900.0);
float4 s230 = GN(RT(pm.xy, 0.8, 0.6) / 230.0 + 0.37);
float4 s97  = GN(RT(pm.xy, 0.34, -0.94) / 97.0 + 0.5);
float4 s21  = GN(RT(pm.xy, 0.2, 0.98) / 21.0 + 0.21);
float nz  = -0.63 + (s900.r - 0.5) * 1.2;
float nz2 = -0.73 + (s230.g - 0.5) * 1.5;
// (M3 round 2) a fine noise that perturbs every layer threshold (no hard-edged caps, no halos)
float2 rq = float2(0.866 * pm.x - 0.5 * pm.y, 0.5 * pm.x + 0.866 * pm.y);
float hn = Texture2DSample(FarRockD, FarRockDSampler, pm.yx / 6.1 + 0.11).r * 0.6 + Texture2DSample(FarGrassD, FarGrassDSampler, rq / 17.3).g * 0.4;

// Climate (same as UDragonWorldSubsystem::ColdAt): the northern isles lie in the drift ice of a
// cold current, so the snow line falls from SnowLine to ~40 m toward the northern edge (-y).
float wob = 1800.0 * sin(pm.x / 5200.0 + 0.7) + 900.0 * sin(pm.x / 2100.0 + 2.1);
float cold = saturate((-pm.y - 9000.0 + wob) / 9000.0); cold = cold * cold * (3.0 - 2.0 * cold);
float snowL = lerp(SnowLine, 40.0, cold);
float alpine = min(300.0, snowL * 0.7);

// (FIX F8) The hunt camp's worn ground (T_CampWear from Hunt.json): R trampled, G trodden path and
// bare earth, B hearth ash. Outside its square the branch is skipped and cw is 0.
float4 cw = 0;
{
	float2 cuv = (pm.xy - CampRect.xy) * CampRect.z;
	[branch] if (CampRect.w > 0.5 && all(cuv > 0.0) && all(cuv < 1.0))
		cw = Texture2DSampleLevel(CampWear, CampWearSampler, cuv, 0);
}

// ---- Weights ---------------------------------------------------------------
// Turf holds on slopes up to ~40 deg (as on the Faroes); bare rock beyond ~48.
// (round 2) world-aligned triplanar rock from ~35 degrees, its edge broken by the fine noise
float wCliff  = smoothstep(0.47, 0.80, slope + nz2 * 0.08 + (hn - 0.5) * 0.18);
float wScree  = saturate(smoothstep(0.42, 0.64, slope + nz2 * 0.06) + smoothstep(alpine, alpine + 90.0, h + nz * 40.0)) * (1.0 - wCliff);
// (the glacier masks no longer paint steep ice fronts plain white: there the cliff shader takes
// over and colours its crags as blue-white glacier ice, see "Glacier ice" below)
float iceM    = saturate(mk.b * 1.2 + mk2.g);
float wSnow   = saturate(smoothstep(snowL - 40.0, snowL + 60.0, h + nz * 70.0) * (1.0 - smoothstep(0.62, 0.9, slope)) + iceM * (1.0 - 0.9 * smoothstep(0.5, 0.78, slope)));
// Bedrock breaking through the turf, as all over the Faroes and western Norway: patches of
// bare rock a few to tens of metres across, most on knolls, edges and slopes over ~15 deg.
{
	float rk = Texture2DSample(FarRockD, FarRockDSampler, pm.xy / 67.0 + 0.31).r;
	float rk2 = Texture2DSample(FarGrassD, FarGrassDSampler, pm.xy / 19.0 + 0.7).g;
	float outcrop = smoothstep(0.60, 0.74, rk * 0.75 + rk2 * 0.25 + nz2 * 0.18 + smoothstep(0.04, 0.40, slope) * 0.30 - 0.10);
	outcrop *= smoothstep(4.0, 12.0, h) * (1.0 - wCliff);
	wCliff = max(wCliff, outcrop * 0.92);
	wScree = max(wScree, smoothstep(0.55, 0.66, rk * 0.75 + rk2 * 0.25 + nz2 * 0.18 + slope * 0.3 - 0.12) * (1.0 - outcrop) * smoothstep(4.0, 12.0, h) * 0.6);
}
// Snow lying on in drifts and hollows through the arctic summer, below the snow line too.
wSnow = max(wSnow, cold * cold * smoothstep(0.62, 0.8, nz * 0.6 + nz2 * 0.45 + 0.3) * (1.0 - smoothstep(0.45, 0.7, slope)) * smoothstep(3.0, 15.0, h));
float beach   = (1.0 - smoothstep(2.5, 7.5, h + nz * 2.5)) * (1.0 - smoothstep(0.30, 0.55, slope));
float wSand   = beach * saturate(0.55 + nz2 * 1.2);
float wShingle= beach * (1.0 - saturate(0.55 + nz2 * 1.2));
float land    = saturate(1.0 - wCliff - wScree - beach);
// (FIX F2) The floor of a wood only where ADragonScatter::Accept grows one: its forest is
// max(mask, woodland * 0.8) * (1 - volcanic) * (1 - 0.95 moorland). The moors round the Lundr camp carry
// forest-mask texels but no wood, and were painted as a bald plain of autumn leaf litter.
// (FIX F3) Every mask edge is broken by noise BEFORE its threshold: thresholding the bilinear 11 m mask
// texels drew 45-degree staircases and ruler-straight boundaries that read as a grid from the air.
float edge = (s900.a - 0.5) * 0.55 + (s97.b - 0.5) * 0.25 + (s230.g - 0.5) * 0.2;
float forestT = max(mk.r, bio.r * 0.8) * (1.0 - bio.g) * (1.0 - 0.95 * bio.b);
float wForest = land * smoothstep(0.15, 0.50, forestT + edge);
float veg     = saturate(mk.g + edge * 0.9);
float wGrass  = land * smoothstep(0.25, 0.75, veg) * (1.0 - wForest);
float wHeath  = land * (1.0 - smoothstep(0.25, 0.75, veg)) * (1.0 - wForest);
// (round the villages only the worn ground goes to mud - paths and yards in the noise - the rest is turf)
float wMud    = saturate(mk.a * 0.9 + mk2.b * 0.35 * smoothstep(0.75, 0.95, mk2.b + nz2 * 0.35)) * (1.0 - wCliff) * (1.0 - beach);
// Island characters. Woodland: the conifer woods spread over the sheltered slopes.
wForest = max(wForest, land * bio.r * 0.85 * (1.0 - 0.95 * bio.b) * (1.0 - smoothstep(0.45, 0.75, slope)) * smoothstep(6.0, 30.0, h) * (1.0 - smoothstep(alpine * 0.8, alpine, h)));
// (FIX F3) Moorland: heather on the drier knolls and ridges, grass and rush in the wet flushes - a mosaic
// from tussock size to ~100 m with ragged edges, not one flat carpet.
{
	// (integration round 1: the 21 m octave at 0.45 and a narrow threshold printed a camouflage pattern of 5-10 m
	// hard-edged blots) mostly the 230 m and 97 m octaves, the fine one only ragging the edges, a wide soft band
	float mosaic = s230.r * 0.6 + s97.a * 0.4 + (s21.b - 0.5) * 0.12 - (flow - 0.15) * 0.4 + smoothstep(0.1, 0.4, slope) * 0.08;
	float hf = smoothstep(0.22, 0.78, mosaic);
	float soft = wGrass + wHeath;
	wHeath = lerp(wHeath, soft * hf, bio.b);
	wGrass = lerp(wGrass, soft * (1.0 - hf), bio.b);
}
// (M3 round 2) above ~120 m the turf gives way to a brown-purple heath (no golf-course green on the fells)
{
	float hi = smoothstep(105.0, 150.0, h + nz * 25.0 + (hn - 0.5) * 20.0) * (1.0 - cold * 0.7);
	wHeath += wGrass * hi * 0.75; wGrass *= 1.0 - hi * 0.75;
}
wMud = max(wMud, bio.b * land * smoothstep(0.55, 0.9, flow + nz * 0.3) * (1.0 - smoothstep(0.08, 0.2, slope)) * 0.7);
// (FIX F8) trodden paths and the bare ground round the hearth are earth
wMud = max(wMud, saturate(cw.g * 1.1 + cw.b) * (1.0 - wCliff));
// Volcanic: young lava fields (rough black rock) instead of much of the turf, no woods.
wForest *= 1.0 - bio.g;
float sn = saturate(wSnow);
wCliff *= 1.0 - sn * 0.55; wScree *= 1.0 - sn; wSand *= 1.0 - sn; wShingle *= 1.0 - sn;
wForest *= 1.0 - sn; wGrass *= 1.0 - sn; wHeath *= 1.0 - sn; wMud *= 1.0 - sn;
// Sharpen so layers meet in a band, not a smear.
// (round 2) a noise-perturbed threshold, not a clean smoothstep: the layers meet in a ragged, mixed band
// (the hard-edged green caps with their yellow halos were the clean band)
#define SHARP(w) (w = saturate((w - 0.5) * 1.25 + 0.5 + (hn - 0.5) * 0.55 * (1.0 - abs(w - 0.5) * 1.6)), w = w * w * (3.0 - 2.0 * w))
SHARP(wCliff); SHARP(wScree); SHARP(wSnow); SHARP(wSand); SHARP(wShingle); SHARP(wForest); SHARP(wGrass); SHARP(wHeath); SHARP(wMud);
)HLSL",
R"HLSL(float wSum = wCliff + wScree + wSnow + wSand + wShingle + wForest + wGrass + wHeath + wMud + 1e-4;

// ---- Sampling ----------------------------------------------------------------
float fd = smoothstep(25.0, 220.0, dist);   // near tile -> 4.3x tile with distance
// (FIX F1) and, between, by a macro noise, so a mid-range hillside shows both scales in patches
float gFar = saturate(fd + (s230.r - 0.5) * 0.7);
float3 C = 0; float3 Nw = 0; float R = 0; float AO = 0; float kS = 0;
#define UNPACK(n2) float3(n2, sqrt(saturate(1.0 - dot(n2, n2))))

// (FIX F1) Hex tiling (Mikkelsen 2022, "Practical Real-Time Hex-Tiling", JCGT 11(2)). One world-space
// hex lattice for the near scale (2.2 m cells) and one for the far scale (9.5 m), shared by every top
// layer. Each lattice vertex turns and shifts the texture at random; a pixel blends its three vertices
// with luminance-aware weights, so the scan keeps its contrast and no tile ever repeats.
#define HEXGRID(XY, CELL, V1, V2, V3, W) { \
	float2 st_ = (XY) * (3.4641016 / (CELL)); \
	float2 sk_ = float2(st_.x - 0.57735027 * st_.y, 1.15470054 * st_.y); \
	float2 b_ = floor(sk_); float2 f_ = sk_ - b_; float z_ = 1.0 - f_.x - f_.y; \
	float s_ = step(0.0, -z_), s2_ = 2.0 * s_ - 1.0; \
	W = float3(-z_ * s2_, s_ - f_.y * s2_, s_ - f_.x * s2_); \
	V1 = b_ + float2(s_, s_); V2 = b_ + float2(s_, 1.0 - s_); V3 = b_ + float2(1.0 - s_, s_); }
// A vertex's rotation (cos, sin) and offset, from an integer hash (sin-hashes lose precision at
// tens of thousands of cells).
#define HEXVTX(V, CS, OF) { \
	uint2 h_ = asuint(int2(V)) * 1664525u + 1013904223u; \
	h_.x += h_.y * 1664525u; h_.y += h_.x * 1664525u; h_ ^= h_ >> 16u; \
	h_.x += h_.y * 1664525u; h_.y += h_.x * 1664525u; h_ ^= h_ >> 16u; \
	float2 r_ = float2(h_ & 0xFFFFu) * (1.0 / 65535.0); float a_ = (r_.x * 2.0 - 1.0) * 3.14159265; \
	CS = float2(cos(a_), sin(a_)); OF = r_.yx * float2(7.31, 3.17); }
float2 hn1, hn2, hn3, hf1, hf2, hf3; float3 hnW, hfW;
HEXGRID(pm.xy, 2.2, hn1, hn2, hn3, hnW)
HEXGRID(pm.xy, 9.5, hf1, hf2, hf3, hfW)
float2 cn1, cn2, cn3, on1, on2, on3, cf1, cf2, cf3, of1, of2, of3;
HEXVTX(hn1, cn1, on1) HEXVTX(hn2, cn2, on2) HEXVTX(hn3, cn3, on3)
HEXVTX(hf1 + 7919.0, cf1, of1) HEXVTX(hf2 + 7919.0, cf2, of2) HEXVTX(hf3 + 7919.0, cf3, of3)
float3 hnP = pow(saturate(hnW), 7.0), hfP = pow(saturate(hfW), 7.0);   // Mikkelsen's exponent
// Three albedo taps, luminance-aware weights (Mikkelsen's contrast 0.6) -> OUTC, OUTW.
#define HEX3D(T, S, C1, C2, C3, O1, O2, O3, P3, OUTC, OUTW) { \
	float2 q_ = pm.xy / (S), gx_ = GX.xy / (S), gy_ = GY.xy / (S); \
	float3 a1_ = SG(T, RT(q_, C1.x, C1.y) + O1, RT(gx_, C1.x, C1.y), RT(gy_, C1.x, C1.y)).rgb; \
	float3 a2_ = SG(T, RT(q_, C2.x, C2.y) + O2, RT(gx_, C2.x, C2.y), RT(gy_, C2.x, C2.y)).rgb; \
	float3 a3_ = SG(T, RT(q_, C3.x, C3.y) + O3, RT(gx_, C3.x, C3.y), RT(gy_, C3.x, C3.y)).rgb; \
	float3 d_ = float3(dot(a1_, LW), dot(a2_, LW), dot(a3_, LW)); \
	d_ = lerp(1.0, d_ / max((d_.x + d_.y + d_.z) * (1.0 / 3.0), 1e-4), 0.6); \
	OUTW = d_ * (P3); OUTW /= max(OUTW.x + OUTW.y + OUTW.z, 1e-6); \
	OUTC = a1_ * OUTW.x + a2_ * OUTW.y + a3_ * OUTW.z; }
// Three normal taps with the same weights, each turned back into world axes.
#define HEX3N(T, S, C1, C2, C3, O1, O2, O3, HW, OUTN) { \
	float2 q_ = pm.xy / (S), gx_ = GX.xy / (S), gy_ = GY.xy / (S); \
	float2 n1_ = SG(T, RT(q_, C1.x, C1.y) + O1, RT(gx_, C1.x, C1.y), RT(gy_, C1.x, C1.y)).xy * 2.0 - 1.0; \
	float2 n2_ = SG(T, RT(q_, C2.x, C2.y) + O2, RT(gx_, C2.x, C2.y), RT(gy_, C2.x, C2.y)).xy * 2.0 - 1.0; \
	float2 n3_ = SG(T, RT(q_, C3.x, C3.y) + O3, RT(gx_, C3.x, C3.y), RT(gy_, C3.x, C3.y)).xy * 2.0 - 1.0; \
	OUTN = RT(n1_, C1.x, -C1.y) * (HW).x + RT(n2_, C2.x, -C2.y) * (HW).y + RT(n3_, C3.x, -C3.y) * (HW).z; }
// One tap at the strongest vertex (ARM, and the far scale's normal): the cheap path.
#define HEX1(T, S, C1, C2, C3, O1, O2, O3, HW, OUT4, CSOUT) { \
	bool b1_ = (HW).x >= max((HW).y, (HW).z), b2_ = (HW).y >= (HW).z; \
	float2 ch_ = b1_ ? C1 : (b2_ ? C2 : C3); float2 oh_ = b1_ ? O1 : (b2_ ? O2 : O3); \
	OUT4 = SG(T, RT(pm.xy / (S), ch_.x, ch_.y) + oh_, RT(GX.xy / (S), ch_.x, ch_.y), RT(GY.xy / (S), ch_.x, ch_.y)); CSOUT = ch_; }

// Top-projected layer, whiteout-blended onto the surface normal.
// (FIX F6) GAIN calibrates a scan's albedo: the heath and bog scans are ~5x darker than the turf scan and
// their tints multiplied that in (moorland heath albedo ~0.008, coal). Raised on the moors only for now
// (elsewhere the dark heath was chosen on purpose, against cliff-top halos); tune on the mini. (FIX F7) IML = 1 / the scan's mean linear
// luminance: a layer's weight leans on its own detail brightness (tufts, stones), so where two
// layers meet the edge follows the texture, not a smooth smear. k is renormalised by kS after the cliff.
#define TOPLAYER(L, S, W, TINT, RMUL, NS, GAIN, IML) [branch] if (W > 0.002) { \
	float3 c = 0, a = 0; float2 n2 = 0; \
	[branch] if (gFar < 0.995) { \
		float3 cN_, wN_, aN_; float2 nN_; float4 t4_; float2 cs_; \
		HEX3D(L##D, S, cn1, cn2, cn3, on1, on2, on3, hnP, cN_, wN_) \
		HEX3N(L##N, S, cn1, cn2, cn3, on1, on2, on3, wN_, nN_) \
		HEX1(L##A, S, cn1, cn2, cn3, on1, on2, on3, wN_, t4_, cs_) aN_ = t4_.rgb; \
		c = cN_ * (1.0 - gFar); n2 = nN_ * (1.0 - gFar); a = aN_ * (1.0 - gFar); } \
	[branch] if (gFar > 0.005) { \
		float3 cF_, wF_; float4 t4_; float2 cs_; \
		HEX3D(L##D, (S) * 4.3, cf1, cf2, cf3, of1, of2, of3, hfP, cF_, wF_) \
		HEX1(L##N, (S) * 4.3, cf1, cf2, cf3, of1, of2, of3, wF_, t4_, cs_) \
		float2 nF_ = RT(t4_.xy * 2.0 - 1.0, cs_.x, -cs_.y); \
		HEX1(L##A, (S) * 4.3, cf1, cf2, cf3, of1, of2, of3, wF_, t4_, cs_) \
		c += cF_ * gFar; n2 += nF_ * gFar; a += t4_.rgb * gFar; } \
	n2 *= (NS); \
	float3 tn = UNPACK(n2); \
	float3 wn = normalize(float3(tn.xy + N.xy, abs(tn.z) * N.z)); \
	float k = (W) * exp2((dot(c, LW) * (IML) - 1.0) * 1.5); kS += k; \
	C += c * (TINT) * (GAIN) * k; Nw += wn * k; R += saturate(a.g * (RMUL)) * k; AO += a.r * k; }

// (the scan is a yellow-brown gravel: kept for its detail, coloured as grey stone - brightened
// as it was, it ringed every turf patch and outcrop with a yellow halo)
#define DESAT(k) lerp(float3(1, 1, 1), dot(c, float3(0.3, 0.59, 0.11)) / max(c, 0.02), k)
TOPLAYER(Scree,   6.0, wScree,   DESAT(0.9) * lerp(float3(0.50, 0.51, 0.52), float3(0.22, 0.21, 0.21) * (0.85 + 0.3 * nz2), bio.g), 1.0, 1.0, 1.0, 13.7)
// Summer turf on these islands is a deep, wet green, broken by patches of heather and
// bracken (browner) and greener flushes along the gullies; tundra browns in the cold north.
float patchy = saturate(0.5 + nz * 0.9);
// (muted: the old values read as a mown lawn) and broken by drifts of browner, tussocky grass
float3 turf = lerp(float3(0.12, 0.23, 0.07), float3(0.19, 0.28, 0.11), patchy) * lerp(1.0, 1.12, saturate(flow * 1.5));
turf = lerp(turf, float3(0.21, 0.21, 0.11), smoothstep(0.55, 0.9, nz2 * 0.55 + nz * 0.35 + 0.35) * 0.45 * (1.0 - saturate(flow * 2.0)));
// on the steep ledges and cliff tops the turf is wet, short and dark, not sunlit lawn
turf *= lerp(float3(1.0, 1.0, 1.0), float3(0.62, 0.72, 0.62), smoothstep(0.30, 0.62, slope));
// (volcanic isles: the woolly fringe-moss of Iceland's lava fields, yellow-green)
// (FIX F4) rushes and tussocks from the linear noise (was FarGrassD.g at 37 m: linear, so ~0.82 everywhere)
float rush = 0.78 + 0.34 * s97.r;
// The scans are dry and golden (grass) or orange (bracken): DESAT keeps their detail and lets
// the tint set the colour, so the turf is the wet green of a northern island.
// (M3 round 2) the green desaturated ~25 % toward olive (it read as a golf course)
turf = lerp(turf, dot(turf, float3(0.3, 0.59, 0.11)) * float3(1.18, 1.06, 0.55), 0.25);
TOPLAYER(Grass,   3.0, wGrass,   DESAT(0.85) * rush * lerp(lerp(turf, float3(0.36, 0.42, 0.32), cold), float3(0.22, 0.25, 0.19), bio.g) * (0.88 + 0.16 * nz), 1.0, 1.0, 1.0, 4.03)
// (moorland: heather, purple-brown, in drifts)
// (the heath scan is orange bracken: its colour is mostly replaced by the tint, keeping its detail)
// (summer heath on a wet northern island reads green from a distance: grass and bilberry with
// browner drifts of heather, not straw)
// (darker than it was: the old tint over the bright litter scan ringed every patch of turf on
// the cliffs with a yellow-olive halo)
// (M3 round 2) on the fells (above ~120 m) the heath is brown, ling and crowberry, not green
// (FIX_WorldRealism) dark peat-brown, not purple: ling is purple only in its few weeks of flower, and under the
// summer night's pink sky the old purple-brown read violet over all of Varðvík's fell
float fell = smoothstep(105.0, 160.0, h + nz * 25.0) * (1.0 - cold * 0.7);
// (FIX F3) on the moors: bilberry green or ling, a dark olive-brown, in drifts a few metres across
)HLSL",
R"HLSL(TOPLAYER(Heath,   4.0, wHeath,   DESAT(0.9) * lerp(lerp(lerp(lerp(float3(0.12, 0.22, 0.07), float3(0.18, 0.15, 0.10), smoothstep(0.45, 0.75, nz2 + nz * 0.3)), lerp(float3(0.16, 0.125, 0.09), float3(0.135, 0.11, 0.085), smoothstep(0.4, 0.7, nz2 + 0.5)), fell), float3(0.24, 0.28, 0.21), cold), lerp(float3(0.14, 0.17, 0.08), float3(0.14, 0.12, 0.08), smoothstep(0.3, 0.7, s97.b * 0.7 + (s230.g - 0.5) * 0.15 + 0.15)), bio.b) * (0.85 + 0.15 * nz2), 1.0, 1.0, lerp(1.0, 2.2, bio.b), 18.2)
TOPLAYER(Forest,  4.0, wForest,  DESAT(0.6) * float3(0.15, 0.19, 0.11), 1.0, 1.0, 0.9, 3.73)   // needle litter and moss in the shade of the pines
TOPLAYER(Sand,    5.0, wSand,    lerp(float3(0.42, 0.42, 0.44), float3(0.10, 0.10, 0.11), bio.g), 1.0, 1.0, 1.0, 5.52)   // black sand on the volcanic isles
TOPLAYER(Shingle, 4.0, wShingle, float3(0.62, 0.63, 0.65), 1.0, 1.0, 1.0, 16.4)
// (the scan is trampled snow: its footprints repeated every few metres over the ice caps, so
// its contrast and relief are pressed flat - wind-packed snow reads smooth from the air)
TOPLAYER(Snow,    9.0, wSnow,    (lerp(float3(0.78, 0.78, 0.8), c, 0.3) / max(c, 0.02)) * float3(1.22, 1.24, 1.28), 0.75, 0.3, 1.0, 2.63)
// (on the moors the "mud" is blanket bog: sphagnum and cotton-grass, a dark wet green, not khaki)
// (FIX F8) on the camp's paths it is trodden peaty earth, brown and drier
TOPLAYER(Mud,     3.0, wMud,     lerp(lerp(DESAT(0.75) * float3(0.24, 0.29, 0.14), DESAT(0.8) * lerp(float3(0.15, 0.25, 0.09), float3(0.22, 0.20, 0.12), smoothstep(0.5, 0.8, nz2 + 0.3)), bio.b), DESAT(0.6) * float3(0.54, 0.39, 0.27), saturate(cw.g * 1.5)), 0.55, 1.0, lerp(1.0, 2.4, bio.b), 15.2)

// Cliffs (FIX_WorldRealism): North-Atlantic basalt, built the way the Faroese and Icelandic sea cliffs are -
// a stack of lava flows a few to fifteen metres thick, each a massive, column-jointed lower part under a rubbly,
// reddish top that weathers back into a bench; turf, thrift and guano on the benches, white streaks and dark runoff
// below them, crusts of lichen, a black tar-lichen band above the splash zone and wet black rock at the waterline.
// The old block projected the scans and an aerial-rock "crag" pattern along the face's horizontal tangent: on a
// curved face (every stack) that coordinate spins with the normal - kilometres of texture per metre of rock, so the
// mips averaged it to a flat, furry smear. Here everything a face shows is a function of world position only:
//   * the scans in triplanar with the side planes upright (image rows level, so the scans' strata lie level),
//     UDN-blended into the surface normal: dark_rock_02 (CliffD/N/A, 5 m) near, marble_cliff_04's joints and
//     benches (CliffMD/MN, 17 m and 61 m, luminance only) at every range;
//   * strata from the height (warped), columns from a Voronoi of the horizontal position (vertical prisms read as
//     organ pipes on any face, whatever way it turns), streaks from a noise of the horizontal position (so they run
//     straight down any face).
[branch] if (wCliff > 0.002)
{
	float3 bw = pow(abs(N), 6.0); bw /= (bw.x + bw.y + bw.z);
	const float pix = max(length(GX), length(GY));                    // metres of ground per pixel here
	// side planes upright: u along the face, v down it
	float2 ux = float2(pm.y, -pm.z), uy = float2(pm.x, -pm.z), uz = pm.xy;
	float2 gxa = float2(GX.y, -GX.z), gxb = float2(GY.y, -GY.z), gya = float2(GX.x, -GX.z), gyb = float2(GY.x, -GY.z);
	#define TRI3(T, S, O, OUT) { OUT = SG(T, ux / (S) + (O), gxa / (S), gxb / (S)) * bw.x + SG(T, uy / (S) + (O) + 0.37, gya / (S), gyb / (S)) * bw.y + SG(T, uz / (S) + (O) + 0.71, GX.xy / (S), GY.xy / (S)) * bw.z; }
	// UDN: the tangent-space xy added to the world normal along each plane's own axes (mirror-safe)
	#define TRIN(T, S, O, OUT) { \
		float2 tx_ = SG(T, ux / (S) + (O), gxa / (S), gxb / (S)).xy * 2.0 - 1.0; \
		float2 ty_ = SG(T, uy / (S) + (O) + 0.37, gya / (S), gyb / (S)).xy * 2.0 - 1.0; \
		float2 tz_ = SG(T, uz / (S) + (O) + 0.71, GX.xy / (S), GY.xy / (S)).xy * 2.0 - 1.0; \
		OUT = float3(0.0, tx_.x, tx_.y) * bw.x + float3(ty_.x, 0.0, ty_.y) * bw.y + float3(tz_.x, -tz_.y, 0.0) * bw.z; }

	// -- Lava flows: bands 4-15 m thick, gently warped (strata dip, they do not wave), each its own tone; f runs
	// 0 (base) .. 1 (top) through a flow
	float zw = h + nz2 * 4.0 + nz * 3.0 + (s97.a - 0.5) * 2.5;
	float bid0 = floor(zw / 9.0);
	float th = lerp(4.0, 15.0, frac(sin(bid0 * 12.9898 + 4.1) * 43758.5453));
	float f = frac(zw / th), bid = floor(zw / th);
	float hsh = frac(sin(bid * 78.233 + 1.7) * 43758.5453), hsh2 = frac(hsh * 17.13 + 0.31);
	// benches, columns and guano belong to the sheer faces, not to the outcrops breaking through the turf
	float steep = smoothstep(0.78, 0.97, slope);
	// each flow reads the scans from its own place along the face: no joint pattern repeats up a tall cliff (the
	// seam falls on the flow's bench, where the rock really does change)
	ux.x += hsh * 37.3; uy.x += hsh2 * 29.1;

	// -- Macro structure: the benched, jointed cliff scan at two sizes (luminance and relief only)
	// (two placings of the 17 m scan, crossfaded by a noise of the face, so its strongest joints do not march across
	// a long face every 17 m in a row)
	float4 m1, m1b, m2; float3 dM1, dM2;
	TRI3(CliffMD, 17.0, 0.0, m1)
	TRI3(CliffMD, 17.0, float2(0.47, 0.29), m1b)
	TRIN(CliffMN, 17.0, 0.0, dM1)
	TRI3(CliffMD, 61.0, 0.23, m2)
	TRIN(CliffMN, 61.0, 0.23, dM2)
	float xm = smoothstep(0.3, 0.7, s97.a * 0.6 + s21.g * 0.4);
	float lm = lerp(dot(m1.rgb, LW), dot(m1b.rgb, LW), xm) / 0.43 * 0.6 + dot(m2.rgb, LW) / 0.43 * 0.4;   // ~1 on average; dark in the joints
	float3 pert = dM1 * (0.75 - 0.4 * xm) + dM2 * 0.65;

	// -- Near: the basalt scan (5 m), faded out where its detail is sub-pixel anyway
	float fb = 1.0 - smoothstep(70.0, 420.0, dist);
	float3 bas = float3(0.040, 0.034, 0.027); float bR = 0.82, bAO = 1.0;
	[branch] if (fb > 0.01)
	{
		float4 bc, ba; float3 dB;
		TRI3(CliffD, 5.0, 0.0, bc)
		TRI3(CliffA, 5.0, 0.0, ba)
		TRIN(CliffN, 5.0, 0.0, dB)
		bas = lerp(bas, bc.rgb, fb); bR = lerp(bR, ba.g, fb); bAO = lerp(1.0, ba.r, fb);
		pert += dB * fb;
	}
	// basalt: dark grey, a little brown (the scan is browner than basalt; linear albedo ~0.05 on average)
	float3 c = lerp(dot(bas, LW).xxx, bas, 0.4) * float3(1.0, 1.04, 1.1);
	c *= lerp(1.0, clamp(lm, 0.3, 1.7), 0.8);
	c *= lerp(0.7, 1.2, hsh);

	// the flow's rubbly top (scoria, red-brown where it was baked by the next flow) is weak rock: it weathers back
	// into a bench - a shelf of turf (normal up), a dark recess under its lip
	// (a bench is not a contour line: it holds for a stretch, narrows and breaks off)
	float seg = smoothstep(0.42, 0.62, SG(GNoise, pm.xy / 31.0 + hsh * 7.1, GX.xy / 31.0, GY.xy / 31.0).g * 0.7 + s21.a * 0.3);
	float shelf = smoothstep(0.88 + 0.06 * (1.0 - seg), 0.95, f) * (1.0 - smoothstep(0.985, 1.0, f)) * steep * seg;
	float recess = smoothstep(0.76, 0.85, f) * (1.0 - smoothstep(0.87, 0.9, f)) * steep * (0.4 + 0.6 * seg);
	float rubble = smoothstep(0.8, 0.88, f);
	c = lerp(c, c * lerp(float3(1.05, 0.88, 0.8), float3(1.2, 0.8, 0.66), hsh2), rubble * 0.6);
	pert += float3(0.0, 0.0, shelf * 1.6 - recess * 0.5);

	// -- Columns: the massive lower part of some flows is jointed into vertical prisms 1-2.5 m across. A Voronoi of
	// the horizontal position is a set of vertical prisms: on any face it draws the joints straight down and turns
	// each column's face a little, so a sunlit face reads as organ pipes.
	// (the faces near vertical only: cut through a 50-65 degree slope the prisms' outlines lie along the fall line
	// as rows of scribbled chevrons)
	float colOn = step(0.42, hsh2) * smoothstep(0.04, 0.12, f) * (1.0 - smoothstep(0.55, 0.72, f)) * (1.0 - smoothstep(0.17, 0.32, N.z));
	float cs = lerp(1.1, 2.4, frac(hsh2 * 5.3));
	colOn *= 1.0 - smoothstep(0.08, 0.3, pix / cs);
	float joint = 0.0;
	[branch] if (colOn > 0.01)
	{
		float2 q = pm.xy / cs, iq = floor(q), fq = q - iq;
		float d1 = 8.0, d2 = 8.0; float2 r1 = 0;
		[unroll] for (int j = -1; j <= 1; ++j)
		[unroll] for (int i = -1; i <= 1; ++i)
		{
			float2 g = float2(i, j);
			uint2 hh = asuint(int2(iq + g)) * 1664525u + 1013904223u;
			hh.x += hh.y * 1664525u; hh.y += hh.x * 1664525u; hh ^= hh >> 16u;
			float2 o = float2(hh & 0xFFFFu) * (0.8 / 65535.0) + 0.1;
			float2 r = g + o - fq; float d = dot(r, r);
			if (d < d1) { d2 = d1; d1 = d; r1 = r; } else if (d < d2) { d2 = d; }
		}
		float e = (sqrt(d2) - sqrt(d1)) * 0.5 * cs;                  // ~metres to the nearest joint
		joint = (1.0 - smoothstep(0.03, 0.03 + max(0.05, pix * 1.5), e)) * colOn;
		pert += float3(-r1 * 0.55, 0.0) * colOn;                     // each prism's face turned off the cliff's plane
		c *= 1.0 - joint * 0.55;
		c *= lerp(1.0, lerp(0.85, 1.12, frac(sin(dot(floor(pm.xy / cs + r1), float2(7.13, 3.71))) * 4375.85)), colOn);
	}

	// -- Streaks straight down the face (a noise of the horizontal position only), dark runoff and green algae
)HLSL",
R"HLSL(	float sk = SG(GNoise, pm.xy / 2.7 + 0.29, GX.xy / 2.7, GY.xy / 2.7).b * 0.65 + SG(GNoise, pm.xy / 9.0 + 0.53, GX.xy / 9.0, GY.xy / 9.0).g * 0.35;
	float runoff = smoothstep(0.55, 0.75, sk) * smoothstep(0.35, 0.7, s97.g + 0.25);
	c = lerp(c, c * float3(0.55, 0.62, 0.5), runoff * 0.6);
	// -- Lichen: pale grey crusts in patches on the drier rock, orange Xanthoria where the birds sit
	// (blobs, so sampled on the face itself: the two upright planes and the top, like the scans)
	float4 ln_; TRI3(GNoise, 3.3, 0.61, ln_)
	float lich = smoothstep(0.5, 0.72, ln_.a * 0.6 + s21.r * 0.4);
	float above = smoothstep(4.0, 9.0, h + nz2 * 2.0);
	c = lerp(c, float3(0.11, 0.11, 0.1) * (0.85 + 0.3 * hsh), lich * 0.4 * above * (1.0 - bio.g));
	// -- Sea-bird cliffs: guano on the benches and white streaks below them, in colonies along the sea faces
	float colony = smoothstep(0.58, 0.76, s230.b * 0.55 + s97.r * 0.45) * smoothstep(7.0, 16.0, h) * (1.0 - smoothstep(70.0, 150.0, h)) * (1.0 - 0.8 * cold) * (1.0 - bio.g) * steep;
	float gStreak = smoothstep(0.66, 0.84, SG(GNoise, pm.xy / 1.3 + 0.17, GX.xy / 1.3, GY.xy / 1.3).r * 0.7 + sk * 0.3);
	float below = exp2(-max(0.0, 0.88 - f) * th * 0.5) * seg;       // fades a few metres under the bench
	float guano = colony * saturate(shelf * 0.45 + gStreak * below * 0.9);
	c = lerp(c, lerp(c, float3(0.34, 0.2, 0.05), 0.65), colony * lich * 0.6);   // orange lichen thrives on the guano
	c = lerp(c, float3(0.5, 0.5, 0.46), guano * 0.8);
	// -- The shore: wet black rock at the waterline, the black tar-lichen band above it
	float tar = smoothstep(1.0, 2.5, h + nz2 * 0.6) * (1.0 - smoothstep(5.0, 8.0, h + nz2 * 1.5));
	c *= 1.0 - tar * 0.55;
	// -- Benches hold turf (thrift and grass) where they are not white with guano
	float turfB = shelf * smoothstep(6.0, 14.0, h) * (1.0 - guano) * (1.0 - cold * 0.8) * (1.0 - bio.g * 0.7) * smoothstep(0.35, 0.6, s21.b + hsh * 0.3);
	c = lerp(c, float3(0.04, 0.06, 0.025) * (0.8 + 0.4 * s97.b) * clamp(lm, 0.6, 1.3), turfB * 0.7);
	c *= lerp(1.0, 0.5, bio.g);                                  // young basalt is near black
	// Glacier ice: on the ice caps' steep fronts the crags become seracs and crevasses in
	// blue-white ice (deep blue in the shaded clefts), not grey rock.
	{
		float cleft = saturate(1.0 - clamp(lm, 0.0, 2.0) * 0.6);
		float3 iceC = lerp(float3(0.80, 0.88, 0.95), float3(0.35, 0.55, 0.72), cleft) * (0.75 + 0.35 * saturate(nz2 + 0.5));
		c = lerp(c, iceC, iceM * 0.9);
	}
	float3 wn = normalize(N + pert);
	float rC = saturate(lerp(bR, 0.95, guano * 0.7) * (1.0 - tar * 0.25) * lerp(1.0, 0.92, turfB));
	float aoC = bAO * (1.0 - recess * 0.45) * (1.0 - joint * 0.4) * lerp(0.75, 1.0, saturate(lm));
	float k = wCliff; kS += k;
	C += c * k; Nw += wn * k; R += rC * k; AO += aoC * k;
	#undef TRI3
	#undef TRIN
}
// (FIX F7) the layers were accumulated with height-leaning weights: renormalise
{ float ik = 1.0 / max(kS, 1e-4); C *= ik; R *= ik; AO *= ik; }

// (FIX F5) Macro variation: three rotated, non-commensurate octaves (~900, ~230, ~97 m tiles) move
// the soft ground's brightness by about +-15% and its hue toward straw or toward wet green - what makes
// a hillside read as ground from 125 m instead of as a carpet, and hides any tiling that is left.
float softK = (wGrass + wHeath + wForest) / wSum;
{
	float mv = (s900.g - 0.5) * 0.9 + (s230.a - 0.5) * 0.7 + (s97.g - 0.5) * 0.5;
	C *= 1.0 + mv * 0.6 * softK;
	C = lerp(C, C * float3(1.12, 1.04, 0.84), saturate(mv * 2.0) * softK * 0.6);
	C = lerp(C, C * float3(0.90, 1.03, 0.90), saturate(-mv * 2.0) * softK * 0.5);
}
// (FIX F8) The camp: flattened, bleached stems where people mill about; ash and charcoal in the hearth.
C = lerp(C, C * float3(1.55, 1.35, 0.72), cw.r * 0.8 * (1.0 - cw.g) * softK);
C = lerp(C, float3(0.035, 0.032, 0.03), cw.b * 0.85);
R = lerp(R, 0.95, cw.b * 0.8);


// ---- Far field: aerial scans take over the albedo with distance ------------
float ff = smoothstep(900.0, 3500.0, dist) * 0.65;
[branch] if (ff > 0.001)
{
	float3 farG = SG(FarGrassD, pm.xy / 70.0, GX.xy / 70.0, GY.xy / 70.0).rgb * lerp(lerp(float3(0.36, 0.58, 0.28), float3(0.46, 0.52, 0.42), cold), float3(0.36, 0.42, 0.26), bio.b);
	float3 farR = SG(FarRockD, pm.xy / 60.0, GX.xy / 60.0, GY.xy / 60.0).rgb * 0.9;
	float3 farS = SG(FarSnowD, pm.xy / 80.0, GX.xy / 80.0, GY.xy / 80.0).rgb;
	float gG = (wGrass + wHeath + wForest) / wSum, gR = (wCliff + wScree + wSand + wShingle + wMud) / wSum, gS = wSnow / wSum;
	float3 farC = farG * gG + farR * gR + farS * gS;
	C = lerp(C, farC, ff);
}

// Volcanic isles: young lava under a thin, patchy moss - the ground darkens smoothly toward
// bare basalt with the large noise (no hard-edged patches), mossier in the hollows.
{
	float lava = bio.g * (1.0 - sn) * saturate(1.35 + nz * 0.4 + nz2 * 0.25 - flow * 0.7);
	C = lerp(C, float3(0.075, 0.07, 0.068) * (0.8 + 0.4 * nz2), saturate(lava * 1.15));
	R = lerp(R, 0.9, lava * 0.5);
}
// Woods from afar: past the distance the trees are drawn to, the canopy itself is the colour
// you see - a near-black conifer green, a little bluer with distance - not the forest floor.
{
	float canopy = (wForest / wSum) * smoothstep(1700.0, 2900.0, dist) * (1.0 - sn);
	C = lerp(C, float3(0.045, 0.07, 0.04) * (0.85 + 0.3 * nz), canopy * 0.9);
	R = lerp(R, 0.85, canopy);
}
// Water-fed ground: gully floors and stream lines darker, mossier and damper.
float wet = smoothstep(0.35, 0.85, flow) * (1.0 - sn) * (1.0 - wCliff / wSum * 0.6) * step(1.0, h);
C = lerp(C, C * float3(0.62, 0.72, 0.55), wet * 0.75);
R *= 1.0 - wet * 0.35;
// Splash zone: the bottom few metres of every shore are wet, dark and glossy.
float splash = (1.0 - smoothstep(0.5, 3.5, h + nz2 * 0.8)) * step(-2.0, h);
C *= 1.0 - splash * 0.45;
R = lerp(R, R * 0.35, splash);
// Rain: the ground goes dark and shines; water stands in the flat hollows.
{
	float wetR = Wet * (1.0 - sn);
	C *= lerp(1.0, 0.62, wetR);
	R = lerp(R, R * 0.5, wetR);
	float pud = wetR * smoothstep(0.62, 0.8, nz * 0.4 + flow * 0.6 + 0.2) * (1.0 - smoothstep(0.03, 0.10, slope));
	C *= 1.0 - pud * 0.3; R = lerp(R, 0.06, pud); Nw = lerp(Nw, float3(0, 0, 1), pud * 0.8);
}
// The sea floor: kelp, wrack and dark wet rock, not pale sand showing through clear water.
float sub = smoothstep(0.2, -1.8, h + nz2 * 0.5);
C = lerp(C, float3(0.045, 0.052, 0.035) * (0.75 + 0.5 * nz2), sub * 0.85);
NormalWS = normalize(Nw + N * 0.001);
Rough = saturate(R);
AmbOcc = saturate(AO);
// Where the landscape grass system plants turf and herbs (read by the grass-map pass only).
// (FIX_Pass2) not on a lake's bed: MaskB.a is "dry" (Tools/WorldBake/lake_mask.py: 0 where World.json lakes2 or MaskA's
// lake water lie; 255, the old value, everywhere else). Above the sea but under a lake the meadow used to grow in full:
// unseen under the water, yet every blade rasterized - 30 ms of Ketill's 60 at the kettle_night bench, where the pit
// lake fills the lower half of the view.
float above = step(1.5, h) * (1.0 - splash) * smoothstep(0.25, 0.55, mk2f.a);
float soft = saturate(1.0 - (wCliff + wScree + wSand + wShingle + wSnow) / wSum);
// (no lawn on young lava, only moss in its hollows; on the moors the heather, not grass)
float lavaG = bio.g * saturate(1.35 + nz * 0.4 + nz2 * 0.25 - flow * 0.7);
GrassW = saturate(soft * (0.75 + 0.25 * saturate(mk.g * 1.5)) * 1.2 - wForest / wSum * 0.4 + wet * 0.2) * (1.0 - sn) * above * (1.0 - 0.92 * lavaG) * (1.0 - 0.6 * bio.b);
HerbW  = saturate((wForest * 0.9 + wHeath * 0.35 + wGrass * 0.12) / wSum + wet * 0.25) * (1.0 - sn) * above * (1.0 - 0.8 * lavaG);
// (FIX F9) Turf grows in tussocks and thins in patches; herbs come in drifts, not evenly sprinkled.
// On the moors the grass follows the mosaic: dense in the grassy flushes, sparse in the heather.
GrassW *= lerp(0.55, 1.15, smoothstep(0.3, 0.7, s21.a)) * lerp(1.0, 0.4 + 1.2 * wGrass / wSum, bio.b);
HerbW  *= smoothstep(0.42, 0.68, s97.b) * 1.8;
// (FIX F8) none on the paths and the hearth; thinned where people mill about, where short, flattened
// tufts take over (LGT_Trampled)
GrassW *= (1.0 - saturate(cw.g * 1.3 + cw.b)) * (1.0 - 0.7 * cw.r);
HerbW  *= (1.0 - saturate(cw.g * 1.3 + cw.b)) * (1.0 - 0.85 * cw.r);
TrampW = saturate(cw.r * (1.0 - saturate(cw.g * 1.3 + cw.b)) * above);
// (FIX) the macros are function-scope text in the generated material shader: undefine every one, so none
// can leak into code the engine appends after this Custom node (no collisions found in 5.8's
// MaterialTemplate.ush / Common.ush / BasePass shaders, but cheap to be safe)
#undef SG
#undef RT
#undef LW
#undef GN
#undef SHARP
#undef UNPACK
#undef HEXGRID
#undef HEXVTX
#undef HEX3D
#undef HEX3N
#undef HEX1
#undef TOPLAYER
#undef DESAT
return C;
)HLSL",
};

static FString LandscapeHLSL()
{
	FString Code;
	for (const char* Part : GLandscapeHLSLParts) Code += UTF8_TO_TCHAR(Part);
	return Code;
}
