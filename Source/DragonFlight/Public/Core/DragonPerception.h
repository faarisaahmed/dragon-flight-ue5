#pragma once

// UE-free (see DragonCoreTypes.h). How a person sees and hears the dragon: SYS_Hunters §3 built on
// the web game's proven numbers (dragon-flying-sim js/hunters.js, update() and sightLine()).
//
// THIS HEADER IS THE NORMATIVE SPEC. Tools/hunt_reference.py (Python) and Private/Core/
// DragonPerception.cpp (C++) are written independently from the formulas below and must agree to
// 1e-4 on the 40 cases in Data/Hunt/perception_cases.json (Tests/Core/test_perception.cpp and
// -HuntSelfTest check it). If a formula here is ambiguous, fix the comment first, then both ports.
//
// Frame: METRES on UE axes (X east, Y south, Z up), as ADragonPawn::GetPosM(). Angles in radians
// unless a name ends in Deg. All maths in double. "smoothstep(x, a, b)" is Hunt::Smoothstep.

#include "Core/DragonHuntCore.h"
#include "Core/DragonJson.h"
#include <string>
#include <vector>

namespace DragonCore
{
	namespace Hunt
	{
		namespace Perception
		{
			// --- constants (web hunters.js names in brackets) ------------------------------------
			constexpr double SightGround = 340.0;   // [SIGHT] m
			constexpr double SightAir = 420.0;      // [SIGHT_AIR] m
			constexpr double FovClear = 0.85;       // [FOV_CLEAR] rad either side of his facing
			constexpr double FovEdge = 1.22;        // [FOV_EDGE]
			constexpr double KeenClearAdd = 0.25;   // a man who knows something is about looks wider
			constexpr double KeenEdgeAdd = 0.30;
			constexpr double LookUp = 0.5;          // [LOOK_UP] rad elevation where a calm man stops looking up
			constexpr double LookUpEnd = 1.2;
			constexpr double Notice = 0.3;          // [NOTICE] suspicious from here
			constexpr double Forget = 0.13;         // [FORGET] per second when he sees nothing
			constexpr double ForgetAlertK = 0.6;    // forgetting while alert is slower
			constexpr double SeesThreshold = 0.12;  // vis > this counts as "sees him"
			constexpr double AwareMax = 1.6;
			constexpr double Moon = 0.04;           // [MOON] what there is to see by at midnight
			constexpr double SeenK = 1.7;
			constexpr double HeardK = 0.5;
			constexpr double HeardNightK = 0.8;     // by night ears do the work: K = lerp(HeardK, HeardNightK, Night01)
			constexpr double NoiseWingBase = 90.0;  // a 260 kg flier's beat carries (was 40: heard only inside ~40 m)
			constexpr double NoiseWingLabour = 300.0; // hovering or climbing (vz > ClimbNoiseVz): the wings labour
			constexpr double ClimbNoiseVz = 4.0;
			constexpr double HeardNoLosK = 0.6;
			constexpr double SunDazzleDeg = 12.0;   // looking within this of the sun: seen x0.3
			constexpr double SunDazzleK = 0.3;
			constexpr double FireDazzleK = 0.4;     // standing in firelight, blind to the dark beyond
			constexpr double BgExtendM = 2000.0;    // background ray continues this far past him
			constexpr double BgStepM = 50.0;

			// Noise radii (SYS_Hunters §3.1, m). Rain multiplies every radius by (1 - 0.4 rain); a storm by 0.6.
			constexpr double NoiseBurst = 300.0;
			constexpr double NoiseTurbo = 900.0;
			constexpr double NoiseTrot = 7.0;       // walk speed 3..8 m/s
			constexpr double NoiseRun = 34.0;       // >= 8 m/s
			constexpr double NoiseSplash = 150.0;
			constexpr double NoiseSparkShot = 1500.0;
			constexpr double NoiseSparkImpact = 2500.0;
			constexpr double NoiseHuff = 1800.0;
			constexpr double NoiseTailSweep = 60.0;
			constexpr double NoiseHorn = 1500.0;    // 800 in rain > 0.5 or storm

			/** What the background behind him is, along the eye ray (SYS_Hunters §3.3). */
			enum class GroundKind : uint8_t { Snow, Sand, Grass, Rock, Forest, Sea, SeaGlitter, Count };

			/** GroundLum table: snow 0.8, sand 0.45, grass 0.25, rock 0.18, forest 0.08, sea 0.10, glitter 0.35. */
			double GroundLumBase(GroundKind K);

			/** The world as perception needs it. UE: FHuntTerrain (HeightAt, ForestAt, masks); tests: CaseTerrain. */
			class TerrainQuery
			{
			public:
				virtual ~TerrainQuery() = default;
				/** Ground (or sea floor) height in m. */
				virtual double HeightAt(double X, double Y) const = 0;
				/** Forest cover 0..1 (ADragonScatter::ForestAt). */
				virtual double ForestAt(double X, double Y) const = 0;
				/** The ground's kind for background luminance. */
				virtual GroundKind GroundAt(double X, double Y) const = 0;
			};

			/** Light, weather and the sky (from ADragonSky; the UE side fills it once per frame). */
			struct Environment
			{
				double SunElevDeg = 30.0;
				double SunAzRad = 0.0;          // UE yaw of the sun's horizontal direction
				double Overcast = 0.0;          // 0..1 (FDragonWeatherState Cover, scaled)
				double Rain = 0.0;              // 0..1
				bool bFog = false;
				bool bStorm = false;
				bool bMoonUp = false;           // (M2: the sky exposes no moon direction yet: false)
				double MoonAzRad = 0.0;
				double MoonElevDeg = 0.0;
				bool bAurora = false;
				bool bLightning = false;        // a flash this frame (0.3 s): everyone in range sees him
			};

			/**
			 * night = smoothstep((6 - SunElevDeg) / 14, 0, 1)            (0 at +6 deg, 1 at -8 deg)
			 * Daylight = (1 - night * (1 - Moon)) * (1 - 0.25 * Overcast * (1 - night))
			 * bDark = night > 0.5
			 * Haze = bFog ? 0.45 : 1 - 0.15 * Overcast - 0.35 * Rain
			 */
			double Night01(const Environment& E);
			double Daylight(const Environment& E);
			double Haze(const Environment& E);
			bool IsDark(const Environment& E);
			/** Noise radius scale: (1 - 0.4 Rain) * (bStorm ? 0.6 : 1). */
			double NoiseScale(const Environment& E);

			/**
			 * Sky luminance along a ray (elevation RayElev rad, horizontal yaw RayYaw rad):
			 *   if bLightning: 1.0
			 *   day   = lerp(0.85, 0.6, clamp(RayElev / (pi/2), 0, 1)), then lerp(day, 0.7, Overcast)
			 *   dusk  = lerp(0.12, 0.3, (1 + cos(RayYaw - SunAzRad)) / 2)        (toward the sun 0.3)
			 *   night = 0.02; 0.08 if bMoonUp and the angle between the ray and the moon < 25 deg;
			 *           max(that, 0.15) if bAurora
			 *   e = SunElevDeg:
			 *     e >= 10        : day
			 *     -4 <= e < 10   : lerp(dusk, day, smoothstep(e, -4, 10))
			 *     -12 <= e < -4  : lerp(night, dusk, smoothstep(e, -12, -4))
			 *     e < -12        : night
			 */
			double SkyLum(const Environment& E, double RayElev, double RayYaw);
			/** GroundLumBase(K) * Daylight(E). */
			double GroundLum(const Environment& E, GroundKind K);

			/** The dragon, once per frame, the same for every observer (SYS_Hunters §3.1). */
			struct StealthSample
			{
				Vec3 PosM;                      // his chest: feet + 1.45 m (BODY_CENTRE); swimming: head, feet + 0.6
				Vec3 VelM;
				bool bAir = false;              // flying (not grounded, not swimming)
				double Size = 0.55;
				double Motion = 0.45;
				double NoiseR = 0.0;            // loudest continuous noise, m (events go through Noise())
				double LightOn = 1.0;           // AmbientLight at his chest: Daylight + the best gameplay light
				double PlasmaGlow = 0.0;        // 0..1: mouth glow while a shot is pending, decaying over 2 s after
				double Wet = 0.0;
			};

			/** Raw pawn numbers for MakeSample. */
			struct DragonState
			{
				Vec3 PosM;                      // feet
				Vec3 VelM;
				bool bGrounded = false;
				bool bSwimming = false;
				bool bCrouched = false;
				bool bHover = false;            // airborne and speed < 12 m/s
				double SpeedRatio = 0.0;        // flight: ActiveSpeed / 335
				double WalkSpeed = 0.0;         // ground: |WalkSpeed| m/s
				double RunSpeed = 15.0;
				double WingAmp = 0.6;           // web rig (0.6 = hover)
				double Glide = 0.0;             // web rig 0..1
				bool bBurst = false;
				bool bTurbo = false;
				double SinceSparkShotS = 99.0;
				double SinceSplashS = 99.0;
				double SinceHuffS = 99.0;
				double LightOn = 1.0;
				double PlasmaGlow = 0.0;
				double Wet = 0.0;
			};

			/**
			 * Size  : swimming 0.25; grounded & crouched 0.35; grounded 0.55; air & bHover 0.9; air 1.3
			 * Motion: grounded/swimming 0.45 + 0.55 * clamp(WalkSpeed / RunSpeed, 0, 1); air 0.85 + 0.15 * SpeedRatio
			 * NoiseR = NoiseScale(E) * max of:
			 *   air: 90 + 160 * WingAmp * (1 - Glide); bHover or VelM.z > 4 (climbing): 300; bBurst 300; bTurbo 900
			 *   grounded, not crouched: WalkSpeed < 3 -> 0; < 8 -> 7; else 34
			 *   SinceSplashS < 1 -> 150; SinceSparkShotS < 1 -> 1500; SinceHuffS < 1 -> 1800
			 * PosM = feet + (0, 0, swimming ? 0.6 : 1.45)
			 */
			StealthSample MakeSample(const DragonState& D, const Environment& E);

			/** One observer (a person; later a hound or a beacon keeper). */
			struct Observer
			{
				Vec3 EyeM;                      // feet + 1.65 m standing, + 1.0 sitting (web)
				double FacingYaw = 0.0;         // UE yaw (rad) the head points
				double Attention = 1.0;         // AttentionFor(act) x role multiplier; 1 once keen (web: max(ATTN, keen ? 1 : 0))
				bool bKeen = false;             // state != Calm
				double RoleSight = 1.0;         // watch on a raised post 1.2
				double OwnLight = 1.0;          // AmbientLight at his eye (re-read about once a second)
			};

			/** Line of sight + background along it (SYS_Hunters §3.3). */
			struct LosResult
			{
				double Trans = 0.0;             // 0 blocked .. 1 open
				bool bBgSky = true;
				GroundKind BgKind = GroundKind::Grass;
				double BgLum = 0.0;
			};

			/**
			 * LOS (web sightLine, verbatim), From = eye, To = his chest:
			 *   d = |To - From| (3-D); steps = clamp(ceil(d / 5), 6, 48); seg = d / steps; trans = 1
			 *   for i = 1 .. steps-1:  t = i / steps;  p = From + (To - From) * t;  g = HeightAt(p)
			 *     if g > p.z + (d * (1 - t) < 4 ? 1.6 : 0.4): return trans 0 (blocked)
			 *     c = ForestAt(p); if c > 0.02:
			 *       agl = p.z - g; top = 5 + 13 c
			 *       if agl < top: k = agl < 2.6 ? 0.06 : 0.12; trans *= exp(-c * k * seg); if trans < 0.02: return 0
			 *   undergrowth: c = ForestAt(To); if c > 0.02 and To.z - HeightAt(To) < 2.6: trans *= 1 - 0.5 c
			 * Background (only when trans > 0 and bBackground): dir = (To - From) / d;
			 *   for j = 1 .. 40: q = To + dir * (50 j); if HeightAt(q) > q.z: ground hit at q ->
			 *     bBgSky = false, BgKind = GroundAt(q), BgLum = GroundLum(E, BgKind); stop
			 *   no hit: bBgSky = true, BgLum = SkyLum(E, asin(dir.z), atan2(dir.y, dir.x))
			 * (UE adds one building trace for near-tier observers near village plots: not part of the spec.)
			 */
			LosResult MarchLos(const TerrainQuery& T, const Environment& E, const Vec3& From, const Vec3& To, bool bBackground = true);

			/** Silhouette = clamp(|BgLum - DLum| / max(BgLum, 0.08), 0.05, 1), DLum = 0.05 LightOn + 0.6 PlasmaGlow. */
			double Silhouette(double BgLum, double LightOn, double PlasmaGlow);

			/** Every term of one observer's look at him, for the self-test table and telemetry. */
			struct SightTerms
			{
				double D = 0.0;
				double Reach = 0.0;
				double Range = 0.0;
				double Fov = 0.0;
				double Elev = 0.0;
				double Near = 0.0;
				double Dazzle = 1.0;
				double SunDazzle = 1.0;
				double Heard = 0.0;
				double Silhouette = 0.0;
				double Trans = 0.0;
				double Seen = 0.0;
				double Vis = 0.0;
			};

			/**
			 * SYS_Hunters §3.2 (web update(), with Silhouette in place of the web's light factor):
			 *   d = |S.PosM - O.EyeM|
			 *   reach = (S.bAir ? 420 : 340) * O.RoleSight * T.ReachMul
			 *   heard = S.NoiseR > 0 and d < S.NoiseR ? K (1 - d / S.NoiseR) : 0,  K = 0.5 + 0.3 Night01(E)
			 *   if d >= reach or O.Attention <= 0: seen = 0 (Range, Fov, Near left 0)
			 *   else:
			 *     range = reach * (0.12 + 0.88 S.LightOn) * Haze(E)
			 *     flat = |(S - Eye).xy|; off = |wrap(atan2(dy, dx) - O.FacingYaw)|
			 *     clear = 0.85 (+0.25 keen); edge = 1.22 (+0.30 keen)
			 *     fov = off < clear ? 1 : off < edge ? 0.35 (1 - (off - clear) / (edge - clear)) : 0
			 *     elev = atan2(S.z - Eye.z, flat)
			 *     if !keen and elev > 0.5: fov *= 1 - (S.bAir ? 0.5 : 0.7) smoothstep(elev, 0.5, 1.2)
			 *     if d < 5: fov = max(fov, 0.5)
			 *     dazzle = IsDark(E) and S.LightOn < 0.3 and O.OwnLight > 0.55 ? 0.4 : 1
			 *     sunDazzle = SunElevDeg > 0 and angle(Eye->S, sun direction) < 12 deg ? 0.3 : 1
			 *        (sun direction = (cos e cos az, cos e sin az, sin e), e = SunElevDeg in rad, az = SunAzRad)
			 *     if L.Trans > 0 and d < range and fov > 0:
			 *       near = d < 10 ? 1 : pow(max(0, 1 - (d - 10) / (range - 10)), S.bAir ? 1 : 1.4)
			 *       sil = Silhouette(L.BgLum, S.LightOn, S.PlasmaGlow)
			 *       seen = sil * fov * near * S.Size * S.Motion * L.Trans * dazzle * sunDazzle
			 *     E.bLightning: seen = max(seen, fov * S.Size * L.Trans) when d < reach
			 *   vis = (1.7 seen + heard * (L.Trans > 0 ? 1 : 0.6)) * O.Attention
			 */
			SightTerms Sight(const Observer& O, const StealthSample& S, const LosResult& L, const Environment& E, const Tuning& T);

			/**
			 * The meter (web): sees = vis > 0.12;
			 *   aware += (vis * T.Rate - (sees ? 0 : (bAlert ? 0.13 * 0.6 : 0.13))) * dt;  clamp [0, 1.6]
			 * Returns sees.
			 */
			bool StepAwareness(double& Aware, double Vis, double Dt, bool bAlert, const Tuning& T);

			/**
			 * The exposure eye (SYS_UI §6.4), viewer-independent:
			 *   cover = ForestAtDragon > 0.02 and his AGL < 2.6 ? 0.5 ForestAtDragon : 0
			 *   exposure = clamp(S.LightOn * min(1, S.Size / 0.55) * (0.5 + 0.5 S.Motion) * (1 - cover), 0, 1)
			 * Bands: < 0.15 hidden, < 0.45 shadowed, < 0.8 seen if watched, else lit.
			 */
			double Exposure(const StealthSample& S, double ForestAtDragon, double AglM);

			// --- the 40 reference cases (Data/Hunt/perception_cases.json) ------------------------
			//
			// {"version": 1, "cases": [ {
			//   "name": "snow_noon_air_300m",
			//   "terrain": { "base": 0, "slopeX": 0,
			//                "ridges": [ {"x": 150, "h": 30, "w": 20} ],     H += h * max(0, 1 - |x - rx| / w)
			//                "forest": [ {"x0": 50, "x1": 120, "c": 0.6} ],  ForestAt = max c of bands with x0 <= x <= x1
			//                "kind": "snow" },                                 GroundAt everywhere (names: GroundKindName)
			//   "env": { "sunElevDeg": 40, "sunAzDeg": 180, "overcast": 0, "rain": 0, "fog": false, "storm": false,
			//            "moonUp": false, "moonAzDeg": 0, "moonElevDeg": 0, "aurora": false, "lightning": false },
			//   "obs": { "eye": [0, 0, 1.65], "facingDeg": 0, "attention": 1, "keen": false, "roleSight": 1, "ownLight": 1 },
			//   "dragon": { "pos": [300, 0, 40], "air": true, "size": 1.3, "motion": 0.9, "noiseR": 120,
			//               "lightOn": 1, "plasmaGlow": 0, "agl": 40, "forestAt": 0 },
			//   "difficulty": "watchful" } ] }
			// H(x, y) = base + slopeX * x + ridges (y is ignored). Degrees in the file, radians inside.
			//
			// Expected (Data/Hunt/perception_expected.json, written by Tools/hunt_reference.py):
			// {"version": 1, "cases": [ {"name": ..., "trans", "bgSky", "bgLum", "silhouette", "range", "fov",
			//   "near", "heard", "seen", "vis", "aware1s", "exposure"} ] }
			// aware1s: Aware starts at 0, StepAwareness(Vis, 0.1, bAlert = false) ten times, same vis each step.

			struct CaseTerrain final : public TerrainQuery
			{
				struct Ridge { double X = 0.0, H = 0.0, W = 1.0; };
				struct Band { double X0 = 0.0, X1 = 0.0, C = 0.0; };
				double Base = 0.0;
				double SlopeX = 0.0;
				std::vector<Ridge> Ridges;
				std::vector<Band> Forest;
				GroundKind Kind = GroundKind::Grass;
				double HeightAt(double X, double Y) const override;
				double ForestAt(double X, double Y) const override;
				GroundKind GroundAt(double X, double Y) const override;
			};

			struct Case
			{
				std::string Name;
				CaseTerrain Terrain;
				Environment Env;
				Observer Obs;
				StealthSample Dragon;
				double DragonAgl = 0.0;
				double DragonForestAt = 0.0;
				Difficulty Diff = Difficulty::Watchful;
			};

			struct CaseResult
			{
				std::string Name;
				LosResult Los;
				SightTerms Terms;
				double Aware1s = 0.0;
				double Exposure = 0.0;
			};

			const char* GroundKindName(GroundKind K);           // "snow", "sand", "grass", "rock", "forest", "sea", "glitter"
			bool GroundKindFromName(const std::string& Name, GroundKind& Out);
			/** Parses perception_cases.json. False (OutError) on a malformed file. */
			bool ParseCases(const Json& Root, std::vector<Case>& Out, std::string* OutError = nullptr);
			/** MarchLos + Sight + ten awareness steps + Exposure, exactly as the expected file. */
			CaseResult RunCase(const Case& C);
			/** One row for the -HuntSelfTest table: "case=<name> trans=… bg=… sil=… range=… vis=… aware1s=…". */
			std::string FormatRow(const CaseResult& R);
		}
	}
}
