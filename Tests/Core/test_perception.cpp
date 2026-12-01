// DragonCore::Hunt::Perception: how a person sees and hears the dragon (IMPL_M2 §5.2, §8.1).
//
// Two halves. The hand cases pin the endpoints of every curve to numbers worked out from the header
// by hand, so a slip in the port shows up here with a readable name. The table half runs the 40
// reference cases (Data/Hunt/perception_cases.json) and compares every term with the independent
// Python port's answers (perception_expected.json, Tools/hunt_reference.py) within 1e-4.

#include "dtest.h"
#include "Core/DragonCoreTypes.h"
#include "Core/DragonPerception.h"

#include <cmath>
#include <cstdio>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

namespace H = DragonCore::Hunt;
namespace P = DragonCore::Hunt::Perception;
using DragonCore::Json;
using DragonCore::Vec3;

namespace
{
	constexpr double Pi = DragonCore::Pi;

	P::Environment Noon()
	{
		P::Environment E;
		E.SunElevDeg = 40.0;
		E.SunAzRad = Pi;   // sun in the -X sky: never behind the +X targets below
		return E;
	}

	P::CaseTerrain Flat(double Base = 0.0)
	{
		P::CaseTerrain T;
		T.Base = Base;
		T.Kind = P::GroundKind::Grass;
		return T;
	}

	P::Observer Watcher(double FacingYaw = 0.0, bool bKeen = false)
	{
		P::Observer O;
		O.EyeM = Vec3(0.0, 0.0, 1.65);
		O.FacingYaw = FacingYaw;
		O.bKeen = bKeen;
		O.Attention = 1.0;
		return O;
	}

	P::StealthSample Dragon(const Vec3& Pos, bool bAir)
	{
		P::StealthSample S;
		S.PosM = Pos;
		S.bAir = bAir;
		S.Size = bAir ? 1.3 : 0.55;
		S.Motion = bAir ? 0.9 : 0.45;
		S.LightOn = 1.0;
		return S;
	}

	P::LosResult OpenLos(double BgLum = 0.85)
	{
		P::LosResult L;
		L.Trans = 1.0;
		L.bBgSky = true;
		L.BgLum = BgLum;
		return L;
	}

	std::string ReadRepoFile(const std::string& Rel, bool& bOk)
	{
		std::ifstream F(std::string(DF_REPO_ROOT "/") + Rel, std::ios::binary);
		bOk = static_cast<bool>(F);
		if (!bOk) return std::string();
		std::ostringstream S;
		S << F.rdbuf();
		return S.str();
	}
}

// --- light -----------------------------------------------------------------------------------

TEST_CASE("perception: night and daylight endpoints")
{
	P::Environment E;
	E.SunElevDeg = 6.0;
	CHECK_NEAR(P::Night01(E), 0.0, 1e-12);
	CHECK_NEAR(P::Daylight(E), 1.0, 1e-12);
	E.SunElevDeg = -8.0;
	CHECK_NEAR(P::Night01(E), 1.0, 1e-12);
	CHECK_NEAR(P::Daylight(E), P::Moon, 1e-12);
	CHECK(P::IsDark(E));
	E.SunElevDeg = -1.0;   // halfway: smoothstep(0.5) = 0.5, not dark yet (> 0.5 is)
	CHECK_NEAR(P::Night01(E), 0.5, 1e-12);
	CHECK(!P::IsDark(E));

	E.SunElevDeg = 40.0;
	E.Overcast = 1.0;
	CHECK_NEAR(P::Daylight(E), 0.75, 1e-12);
	E.SunElevDeg = -30.0;   // overcast costs nothing at night
	CHECK_NEAR(P::Daylight(E), P::Moon, 1e-12);
}

TEST_CASE("perception: haze and noise scale")
{
	P::Environment E;
	CHECK_NEAR(P::Haze(E), 1.0, 1e-12);
	E.Overcast = 1.0;
	E.Rain = 1.0;
	CHECK_NEAR(P::Haze(E), 0.5, 1e-12);
	E.bFog = true;
	CHECK_NEAR(P::Haze(E), 0.45, 1e-12);
	CHECK_NEAR(P::NoiseScale(E), 0.6, 1e-12);
	E.bStorm = true;
	CHECK_NEAR(P::NoiseScale(E), 0.36, 1e-12);
}

TEST_CASE("perception: sky luminance endpoints")
{
	P::Environment E = Noon();
	CHECK_NEAR(P::SkyLum(E, 0.0, 0.0), 0.85, 1e-12);
	CHECK_NEAR(P::SkyLum(E, Pi / 2.0, 0.0), 0.6, 1e-12);
	CHECK_NEAR(P::SkyLum(E, 2.0, 0.0), 0.6, 1e-12);       // clamped past the zenith
	E.SunElevDeg = 10.0;                                  // the day branch starts at exactly 10
	CHECK_NEAR(P::SkyLum(E, 0.0, 0.0), 0.85, 1e-12);
	E.Overcast = 1.0;
	CHECK_NEAR(P::SkyLum(E, 0.0, 0.0), 0.7, 1e-12);
	CHECK_NEAR(P::SkyLum(E, Pi / 2.0, 0.0), 0.7, 1e-12);

	// Dusk at -4: toward the sun 0.3, away 0.12.
	P::Environment D;
	D.SunElevDeg = -4.0;
	D.SunAzRad = 0.5;
	CHECK_NEAR(P::SkyLum(D, 0.0, 0.5), 0.3, 1e-12);
	CHECK_NEAR(P::SkyLum(D, 0.0, 0.5 + Pi), 0.12, 1e-12);

	// Night: 0.02, a moon within 25 deg 0.08, aurora at least 0.15.
	P::Environment N;
	N.SunElevDeg = -20.0;
	CHECK_NEAR(P::SkyLum(N, 0.3, 1.0), 0.02, 1e-12);
	N.bMoonUp = true;
	N.MoonAzRad = 1.0;
	N.MoonElevDeg = 20.0;
	CHECK_NEAR(P::SkyLum(N, 20.0 * Pi / 180.0, 1.2), 0.08, 1e-12);   // ~11 deg off the moon
	CHECK_NEAR(P::SkyLum(N, 0.3, 1.0 + Pi), 0.02, 1e-12);
	N.bAurora = true;
	CHECK_NEAR(P::SkyLum(N, 0.3, 1.0 + Pi), 0.15, 1e-12);

	N.bLightning = true;
	CHECK_NEAR(P::SkyLum(N, 0.3, 1.0), 1.0, 1e-12);

	// Halfway through the -12..-4 band, smoothstep(0.5) = 0.5 between night and dusk.
	P::Environment M;
	M.SunElevDeg = -8.0;
	M.SunAzRad = 0.0;
	CHECK_NEAR(P::SkyLum(M, 0.0, 0.0), 0.5 * (0.02 + 0.3), 1e-12);
}

TEST_CASE("perception: ground luminance table")
{
	P::Environment E = Noon();
	CHECK_NEAR(P::GroundLum(E, P::GroundKind::Snow), 0.8, 1e-12);
	CHECK_NEAR(P::GroundLum(E, P::GroundKind::Forest), 0.08, 1e-12);
	CHECK_NEAR(P::GroundLumBase(P::GroundKind::SeaGlitter), 0.35, 1e-12);
	E.SunElevDeg = -30.0;
	CHECK_NEAR(P::GroundLum(E, P::GroundKind::Snow), 0.8 * P::Moon, 1e-12);
}

TEST_CASE("perception: silhouette endpoints")
{
	CHECK_NEAR(P::Silhouette(0.85, 1.0, 0.0), 0.8 / 0.85, 1e-12);
	CHECK_NEAR(P::Silhouette(0.0, 1.0, 0.0), 0.05 / 0.08, 1e-12);   // dark sky: the floor of the denominator
	CHECK_NEAR(P::Silhouette(0.05, 1.0, 0.0), 0.05, 1e-12);          // he matches the background: floor 0.05
	CHECK_NEAR(P::Silhouette(0.02, 0.0, 1.0), 1.0, 1e-12);           // a glowing mouth at night: clamp 1
}

// --- line of sight -----------------------------------------------------------------------------

TEST_CASE("perception: flat open ground gives a clear line")
{
	const P::CaseTerrain T = Flat();
	const P::Environment E = Noon();
	const P::LosResult L = P::MarchLos(T, E, Vec3(0, 0, 1.65), Vec3(300, 0, 40));
	CHECK_NEAR(L.Trans, 1.0, 1e-12);
	CHECK(L.bBgSky);
	const Vec3 Dir = Vec3(300, 0, 40 - 1.65) * (1.0 / Vec3(300, 0, 40 - 1.65).Length());
	CHECK_NEAR(L.BgLum, P::SkyLum(E, std::asin(Dir.Z), 0.0), 1e-12);
}

TEST_CASE("perception: a ridge blocks; background ground behind him")
{
	P::CaseTerrain T = Flat();
	T.Ridges.push_back({ 150.0, 30.0, 20.0 });
	const P::Environment E = Noon();
	const P::LosResult L = P::MarchLos(T, E, Vec3(0, 0, 1.65), Vec3(300, 0, 1.45));
	CHECK_EQ(L.Trans, 0.0);

	// A slope rising behind him: the ray hits ground, the background is the ground's kind.
	P::CaseTerrain S = Flat();
	S.SlopeX = 0.2;
	S.Base = -60.0;
	S.Kind = P::GroundKind::Snow;
	const P::LosResult G = P::MarchLos(S, E, Vec3(0, 0, 1.65), Vec3(200, 0, 2.0));
	CHECK_NEAR(G.Trans, 1.0, 1e-12);
	CHECK(!G.bBgSky);
	CHECK(G.BgKind == P::GroundKind::Snow);
	CHECK_NEAR(G.BgLum, 0.8, 1e-12);
}

TEST_CASE("perception: the last 4 m have a graze tolerance")
{
	// d ~ 20: 6 steps of ~3.34 m, so the 5th sample is within 4 m of him (tolerance 1.6) and the
	// 3rd is not (tolerance 0.4). A 1.8 m hump under either sample, the line ~1 m above ground there.
	const Vec3 From(0, 0, 1.65), To(20, 0, 0.6);
	const P::Environment E = Noon();
	const double X5 = 20.0 * 5.0 / 6.0, X3 = 20.0 * 3.0 / 6.0;
	P::CaseTerrain T = Flat();
	T.Ridges.push_back({ X5, 1.8, 1.0 });
	CHECK(P::MarchLos(T, E, From, To).Trans > 0.0);
	P::CaseTerrain U = Flat();
	U.Ridges.push_back({ X3, 1.8, 1.0 });
	CHECK_EQ(P::MarchLos(U, E, From, To).Trans, 0.0);
}

TEST_CASE("perception: a forest band attenuates as exp(-c k seg)")
{
	P::CaseTerrain T = Flat();
	T.Forest.push_back({ 48.0, 122.0, 0.6 });
	const P::Environment E = Noon();
	// d = 200 (level line): 40 steps of 5 m; samples at x = 5 i, i = 10..24 are in the band (15),
	// all below 2.6 m AGL (k = 0.06).
	const P::LosResult Low = P::MarchLos(T, E, Vec3(0, 0, 1.65), Vec3(200, 0, 1.65));
	CHECK_NEAR(Low.Trans, std::exp(-0.6 * 0.06 * 5.0 * 15.0), 1e-12);
	// Higher in the trunks (AGL 5 < top 12.8): k = 0.12 (a narrower band: x = 50..70, 5 samples).
	P::CaseTerrain Narrow = Flat();
	Narrow.Forest.push_back({ 48.0, 72.0, 0.6 });
	const P::LosResult High = P::MarchLos(Narrow, E, Vec3(0, 0, 5.0), Vec3(200, 0, 5.0));
	CHECK_NEAR(High.Trans, std::exp(-0.6 * 0.12 * 5.0 * 5.0), 1e-12);
	// Above the canopy (AGL 14 > 12.8): no loss.
	const P::LosResult Over = P::MarchLos(T, E, Vec3(0, 0, 14.0), Vec3(200, 0, 14.0));
	CHECK_NEAR(Over.Trans, 1.0, 1e-12);
	// Dense enough to go under 0.02: blocked outright.
	P::CaseTerrain D = Flat();
	D.Forest.push_back({ 10.0, 190.0, 1.0 });
	CHECK_EQ(P::MarchLos(D, E, Vec3(0, 0, 5.0), Vec3(200, 0, 5.0)).Trans, 0.0);
}

TEST_CASE("perception: undergrowth half-hides a dragon on the ground")
{
	P::CaseTerrain T = Flat();
	T.Forest.push_back({ 94.0, 105.0, 0.5 });
	const P::Environment E = Noon();
	// d = 100 (level): 20 steps of 5 m; only the sample at x = 95 is in the wood (AGL 1.65: k 0.06),
	// then the undergrowth round him (AGL 1.65 < 2.6) takes 1 - 0.5 c.
	const P::LosResult L = P::MarchLos(T, E, Vec3(0, 0, 1.65), Vec3(100, 0, 1.65));
	CHECK_NEAR(L.Trans, std::exp(-0.5 * 0.06 * 5.0) * (1.0 - 0.25), 1e-12);
	// Flying over the same wood: no undergrowth term, no trunks.
	const P::LosResult A = P::MarchLos(T, E, Vec3(0, 0, 1.65), Vec3(100, 0, 30.0));
	CHECK_NEAR(A.Trans, 1.0, 1e-12);
}

// --- sight --------------------------------------------------------------------------------------

TEST_CASE("perception: fov edges, calm and keen")
{
	const P::Environment E = Noon();
	const H::Tuning T = H::TuningFor(H::Difficulty::Watchful);
	const P::LosResult L = OpenLos();
	auto FovAt = [&](double Off, bool bKeen)
	{
		const P::StealthSample S = Dragon(Vec3(100.0 * std::cos(Off), 100.0 * std::sin(Off), 1.65), false);
		return P::Sight(Watcher(0.0, bKeen), S, L, E, T).Fov;
	};
	CHECK_NEAR(FovAt(0.84, false), 1.0, 1e-9);
	CHECK_NEAR(FovAt(0.86, false), 0.35 * (1.0 - 0.01 / 0.37), 1e-9);
	CHECK_NEAR(FovAt(1.21, false), 0.35 * (1.0 - 0.36 / 0.37), 1e-9);
	CHECK_NEAR(FovAt(1.23, false), 0.0, 1e-12);
	CHECK_NEAR(FovAt(-0.86, false), 0.35 * (1.0 - 0.01 / 0.37), 1e-9);   // either side
	CHECK_NEAR(FovAt(1.05, true), 1.0, 1e-9);                             // keen: clear to 1.10
	CHECK_NEAR(FovAt(1.3, true), 0.35 * (1.0 - 0.2 / 0.42), 1e-9);
	CHECK_NEAR(FovAt(Pi, true), 0.0, 1e-12);                              // nobody has eyes in the back of his head

	// Behind him but within 5 m: he hears it breathe.
	const P::StealthSample Close = Dragon(Vec3(-4.0, 0.0, 1.65), false);
	CHECK_NEAR(P::Sight(Watcher(), Close, L, E, T).Fov, 0.5, 1e-12);
}

TEST_CASE("perception: the elevation penalty (calm looks at the ground)")
{
	const P::Environment E = Noon();
	const H::Tuning T = H::TuningFor(H::Difficulty::Watchful);
	const P::LosResult L = OpenLos();
	// Straight overhead-ish: elevation atan2(dz, 20) > 1.2 -> smoothstep 1.
	const double Dz = 20.0 * std::tan(1.3);
	P::StealthSample Air = Dragon(Vec3(20.0, 0.0, 1.65 + Dz), true);
	CHECK_NEAR(P::Sight(Watcher(), Air, L, E, T).Fov, 0.5, 1e-9);
	P::StealthSample Ground = Air;
	Ground.bAir = false;
	CHECK_NEAR(P::Sight(Watcher(), Ground, L, E, T).Fov, 0.3, 1e-9);
	CHECK_NEAR(P::Sight(Watcher(0.0, true), Air, L, E, T).Fov, 1.0, 1e-12);
	// Below 0.5 rad there is no penalty.
	P::StealthSample Low = Dragon(Vec3(100.0, 0.0, 1.65 + 100.0 * std::tan(0.45)), true);
	CHECK_NEAR(P::Sight(Watcher(), Low, L, E, T).Fov, 1.0, 1e-12);
	// Half way (0.85 rad): smoothstep 0.5.
	P::StealthSample Mid = Dragon(Vec3(100.0, 0.0, 1.65 + 100.0 * std::tan(0.85)), true);
	CHECK_NEAR(P::Sight(Watcher(), Mid, L, E, T).Fov, 1.0 - 0.5 * 0.5, 1e-9);
}

TEST_CASE("perception: seen = sil fov near size motion trans, vis = 1.7 seen")
{
	const P::Environment E = Noon();
	const H::Tuning T = H::TuningFor(H::Difficulty::Watchful);
	const P::LosResult L = OpenLos(0.85);
	const P::StealthSample S = Dragon(Vec3(200.0, 0.0, 1.65), true);
	const P::SightTerms R = P::Sight(Watcher(), S, L, E, T);
	CHECK_NEAR(R.Reach, 420.0, 1e-12);
	CHECK_NEAR(R.Range, 420.0, 1e-12);
	const double Near = 1.0 - (200.0 - 10.0) / (420.0 - 10.0);
	CHECK_NEAR(R.Near, Near, 1e-12);
	const double Sil = 0.8 / 0.85;
	CHECK_NEAR(R.Silhouette, Sil, 1e-12);
	CHECK_NEAR(R.Seen, Sil * Near * 1.3 * 0.9, 1e-12);
	CHECK_NEAR(R.Vis, 1.7 * R.Seen, 1e-12);

	// The ground exponent is 1.4.
	const P::StealthSample G = Dragon(Vec3(200.0, 0.0, 1.65), false);
	const P::SightTerms RG = P::Sight(Watcher(), G, L, E, T);
	const double NearG = std::pow(1.0 - (200.0 - 10.0) / (340.0 - 10.0), 1.4);
	CHECK_NEAR(RG.Near, NearG, 1e-12);

	// Beyond reach: nothing seen, the range terms left at 0.
	const P::StealthSample Far = Dragon(Vec3(430.0, 0.0, 1.65), true);
	const P::SightTerms RF = P::Sight(Watcher(), Far, L, E, T);
	CHECK_EQ(RF.Seen, 0.0);
	CHECK_EQ(RF.Range, 0.0);
	CHECK_EQ(RF.Fov, 0.0);
	// Asleep (attention 0): nothing at all.
	P::Observer Sleeper = Watcher();
	Sleeper.Attention = 0.0;
	CHECK_EQ(P::Sight(Sleeper, S, L, E, T).Vis, 0.0);
}

TEST_CASE("perception: dazzle by the sun and by firelight")
{
	const H::Tuning T = H::TuningFor(H::Difficulty::Watchful);
	const P::LosResult L = OpenLos(0.85);
	P::Environment E = Noon();
	E.SunAzRad = 0.0;
	E.SunElevDeg = 20.0;
	// He is 5 deg off the sun: x0.3.
	const double El = 15.0 * Pi / 180.0;
	const P::StealthSample S = Dragon(Vec3(100.0, 0.0, 1.65 + 100.0 * std::tan(El)), true);
	CHECK_NEAR(P::Sight(Watcher(), S, L, E, T).SunDazzle, 0.3, 1e-12);
	E.SunAzRad = Pi;
	CHECK_NEAR(P::Sight(Watcher(), S, L, E, T).SunDazzle, 1.0, 1e-12);

	P::Environment N;
	N.SunElevDeg = -30.0;
	P::StealthSample D = Dragon(Vec3(30.0, 0.0, 1.65), false);
	D.LightOn = 0.1;
	P::Observer Fire = Watcher();
	Fire.OwnLight = 0.8;
	CHECK_NEAR(P::Sight(Fire, D, L, N, T).Dazzle, 0.4, 1e-12);
	Fire.OwnLight = 0.5;
	CHECK_NEAR(P::Sight(Fire, D, L, N, T).Dazzle, 1.0, 1e-12);
}

TEST_CASE("perception: heard only, and heard with a line")
{
	const P::Environment E = Noon();
	const H::Tuning T = H::TuningFor(H::Difficulty::Watchful);
	P::StealthSample S = Dragon(Vec3(-100.0, 0.0, 1.65), false);   // behind him: no fov
	S.NoiseR = 200.0;
	P::LosResult Blocked;
	Blocked.Trans = 0.0;
	const P::SightTerms R = P::Sight(Watcher(), S, Blocked, E, T);
	CHECK_NEAR(R.Heard, 0.25, 1e-12);
	CHECK_EQ(R.Seen, 0.0);
	CHECK_NEAR(R.Vis, 0.25 * 0.6, 1e-12);
	const P::SightTerms W = P::Sight(Watcher(), S, OpenLos(), E, T);
	CHECK_NEAR(W.Vis, 0.25, 1e-12);
	S.NoiseR = 99.0;   // out of earshot
	CHECK_EQ(P::Sight(Watcher(), S, Blocked, E, T).Vis, 0.0);
}

TEST_CASE("perception: lightning shows him to whoever faces him")
{
	P::Environment E;
	E.SunElevDeg = -30.0;
	E.bLightning = true;
	const H::Tuning T = H::TuningFor(H::Difficulty::Watchful);
	P::StealthSample S = Dragon(Vec3(390.0, 0.0, 50.0), true);
	S.LightOn = 0.04;   // range ~ 50 m: out of ordinary sight
	const P::SightTerms R = P::Sight(Watcher(), S, OpenLos(1.0), E, T);
	CHECK_NEAR(R.Seen, 1.0 * 1.3 * 1.0, 1e-12);
}

TEST_CASE("perception: the awareness meter")
{
	const H::Tuning T = H::TuningFor(H::Difficulty::Watchful);
	double A = 0.0;
	CHECK(P::StepAwareness(A, 0.5, 0.1, false, T));
	CHECK_NEAR(A, 0.5 * 1.35 * 0.1, 1e-12);
	A = 0.5;
	CHECK(!P::StepAwareness(A, 0.1, 1.0, false, T));
	CHECK_NEAR(A, 0.5 + 0.135 - 0.13, 1e-12);
	A = 0.5;
	P::StepAwareness(A, 0.0, 1.0, true, T);
	CHECK_NEAR(A, 0.5 - 0.13 * 0.6, 1e-12);
	A = 1.55;
	P::StepAwareness(A, 2.0, 1.0, false, T);
	CHECK_NEAR(A, 1.6, 1e-12);
	A = 0.05;
	P::StepAwareness(A, 0.0, 1.0, false, T);
	CHECK_EQ(A, 0.0);
}

TEST_CASE("perception: exposure and the stealth sample")
{
	P::StealthSample S;
	S.Size = 0.55;
	S.Motion = 0.45;
	S.LightOn = 1.0;
	CHECK_NEAR(P::Exposure(S, 0.0, 0.0), 0.725, 1e-12);
	CHECK_NEAR(P::Exposure(S, 0.6, 1.0), 0.725 * 0.7, 1e-12);   // undergrowth cover
	CHECK_NEAR(P::Exposure(S, 0.6, 10.0), 0.725, 1e-12);        // above it: no cover
	S.Size = 1.3;
	S.Motion = 1.0;
	CHECK_NEAR(P::Exposure(S, 0.0, 0.0), 1.0, 1e-12);

	P::Environment E;
	P::DragonState D;
	D.PosM = Vec3(10, 20, 30);
	D.bGrounded = true;
	D.bCrouched = true;
	const P::StealthSample C = P::MakeSample(D, E);
	CHECK_NEAR(C.Size, 0.35, 1e-12);
	CHECK_NEAR(C.NoiseR, 0.0, 1e-12);
	CHECK_NEAR(C.PosM.Z, 31.45, 1e-12);
	CHECK(!C.bAir);
	D.bCrouched = false;
	D.WalkSpeed = 15.0;
	const P::StealthSample Run = P::MakeSample(D, E);
	CHECK_NEAR(Run.Motion, 1.0, 1e-12);
	CHECK_NEAR(Run.NoiseR, 34.0, 1e-12);
	D.bGrounded = false;
	D.bHover = true;
	D.WingAmp = 0.6;
	D.Glide = 0.0;
	D.SpeedRatio = 0.1;
	const P::StealthSample Hov = P::MakeSample(D, E);
	CHECK(Hov.bAir);
	CHECK_NEAR(Hov.Size, 0.9, 1e-12);
	CHECK_NEAR(Hov.Motion, 0.865, 1e-12);
	CHECK_NEAR(Hov.NoiseR, 300.0, 1e-12);   // hovering, the wings labour
	D.bHover = false;
	CHECK_NEAR(P::MakeSample(D, E).NoiseR, 90.0 + 160.0 * 0.6, 1e-12);
	D.VelM = DragonCore::Vec3(0.0, 20.0, 5.0);   // climbing
	CHECK_NEAR(P::MakeSample(D, E).NoiseR, 300.0, 1e-12);
	D.Glide = 1.0;
	D.VelM = DragonCore::Vec3(0.0, 30.0, -2.0);   // a silent glide still rustles at 90 m
	CHECK_NEAR(P::MakeSample(D, E).NoiseR, 90.0, 1e-12);
	D.Glide = 0.0;
	D.bHover = true;
	D.bSwimming = true;
	const P::StealthSample Sw = P::MakeSample(D, E);
	CHECK_NEAR(Sw.Size, 0.25, 1e-12);
	CHECK_NEAR(Sw.PosM.Z, 30.6, 1e-12);
	D.bSwimming = false;
	D.SinceHuffS = 0.5;
	E.Rain = 0.5;
	CHECK_NEAR(P::MakeSample(D, E).NoiseR, 1800.0 * 0.8, 1e-9);
}

TEST_CASE("perception: ground kind names round trip")
{
	for (int i = 0; i < static_cast<int>(P::GroundKind::Count); ++i)
	{
		P::GroundKind K = P::GroundKind::Count;
		REQUIRE(P::GroundKindFromName(P::GroundKindName(static_cast<P::GroundKind>(i)), K));
		CHECK(K == static_cast<P::GroundKind>(i));
	}
	P::GroundKind K;
	CHECK(!P::GroundKindFromName("lava", K));
	CHECK_EQ_STR(P::GroundKindName(P::GroundKind::SeaGlitter), "glitter");
}

TEST_CASE("perception: case parsing")
{
	const char* Text = R"({"version": 1, "cases": [ {
		"name": "t1",
		"terrain": {"base": 2, "slopeX": 0.1, "ridges": [{"x": 150, "h": 30, "w": 20}], "forest": [{"x0": 50, "x1": 120, "c": 0.6}], "kind": "snow"},
		"env": {"sunElevDeg": 40, "sunAzDeg": 180, "overcast": 0.2, "rain": 0, "fog": false, "storm": false,
		        "moonUp": true, "moonAzDeg": 90, "moonElevDeg": 10, "aurora": false, "lightning": false},
		"obs": {"eye": [0, 0, 1.65], "facingDeg": 90, "attention": 0.5, "keen": true, "roleSight": 1.2, "ownLight": 0.3},
		"dragon": {"pos": [300, 0, 40], "air": true, "size": 1.3, "motion": 0.9, "noiseR": 120, "lightOn": 1, "plasmaGlow": 0.2, "agl": 40, "forestAt": 0.1},
		"difficulty": "relentless" } ] })";
	Json J;
	REQUIRE(Json::Parse(Text, J));
	std::vector<P::Case> Cases;
	std::string Err;
	REQUIRE_MSG(P::ParseCases(J, Cases, &Err), Err);
	REQUIRE(Cases.size() == 1u);
	const P::Case& C = Cases[0];
	CHECK_EQ_STR(C.Name, "t1");
	CHECK_NEAR(C.Terrain.HeightAt(150.0, 7.0), 2.0 + 15.0 + 30.0, 1e-12);
	CHECK_NEAR(C.Terrain.HeightAt(160.0, 0.0), 2.0 + 16.0 + 15.0, 1e-12);
	CHECK_NEAR(C.Terrain.ForestAt(50.0, 0.0), 0.6, 1e-12);
	CHECK_NEAR(C.Terrain.ForestAt(121.0, 0.0), 0.0, 1e-12);
	CHECK(C.Terrain.GroundAt(0.0, 0.0) == P::GroundKind::Snow);
	CHECK_NEAR(C.Env.SunAzRad, Pi, 1e-12);
	CHECK_NEAR(C.Env.MoonAzRad, Pi / 2.0, 1e-12);
	CHECK_NEAR(C.Env.MoonElevDeg, 10.0, 1e-12);
	CHECK(C.Env.bMoonUp);
	CHECK_NEAR(C.Obs.FacingYaw, Pi / 2.0, 1e-12);
	CHECK(C.Obs.bKeen);
	CHECK_NEAR(C.Obs.RoleSight, 1.2, 1e-12);
	CHECK_NEAR(C.Dragon.PlasmaGlow, 0.2, 1e-12);
	CHECK_NEAR(C.DragonAgl, 40.0, 1e-12);
	CHECK_NEAR(C.DragonForestAt, 0.1, 1e-12);
	CHECK(C.Diff == H::Difficulty::Relentless);

	const P::CaseResult R = P::RunCase(C);
	CHECK(P::FormatRow(R).find("case=t1 trans=") == 0);

	Json Bad;
	REQUIRE(Json::Parse(R"({"cases": [ {"name": "b", "obs": {"eye": [0, 0]}} ]})", Bad));
	CHECK(!P::ParseCases(Bad, Cases, &Err));
	CHECK(Err.find("eye") != std::string::npos);
	REQUIRE(Json::Parse(R"({"cases": [ {"name": "b", "terrain": {"kind": "lava"}} ]})", Bad));
	CHECK(!P::ParseCases(Bad, Cases, &Err));
	REQUIRE(Json::Parse(R"({"cases": 3})", Bad));
	CHECK(!P::ParseCases(Bad, Cases, &Err));
}

// --- the 40-case table ---------------------------------------------------------------------------

TEST_CASE("perception: the 40 reference cases match Tools/hunt_reference.py to 1e-4")
{
	bool bCases = false, bExpected = false;
	const std::string CasesText = ReadRepoFile("Data/Hunt/perception_cases.json", bCases);
	const std::string ExpectedText = ReadRepoFile("Data/Hunt/perception_expected.json", bExpected);
	REQUIRE_MSG(bCases && bExpected, "Data/Hunt/perception_cases.json or perception_expected.json is missing: run Tools/hunt_reference.py");

	Json CasesJ, ExpectedJ;
	std::string Err;
	REQUIRE_MSG(Json::Parse(CasesText, CasesJ, &Err), "perception_cases.json: " + Err);
	REQUIRE_MSG(Json::Parse(ExpectedText, ExpectedJ, &Err), "perception_expected.json: " + Err);
	std::vector<P::Case> Cases;
	REQUIRE_MSG(P::ParseCases(CasesJ, Cases, &Err), Err);
	CHECK_EQ(Cases.size(), 40u);

	const Json& Exp = ExpectedJ["cases"];
	REQUIRE_MSG(Exp.IsArray(), "perception_expected.json: 'cases' must be an array");
	CHECK_EQ(Exp.Size(), Cases.size());

	int Bad = 0;
	for (const P::Case& C : Cases)
	{
		const Json* E = nullptr;
		for (size_t i = 0; i < Exp.Size(); ++i)
		{
			if (Exp[i].Str("name") == C.Name)
			{
				E = &Exp[i];
				break;
			}
		}
		if (!E)
		{
			CHECK_MSG(false, "no expected row for case " + C.Name);
			++Bad;
			continue;
		}
		const P::CaseResult R = P::RunCase(C);
		struct Term { const char* Key; double Got; };
		const Term Terms[] =
		{
			{ "trans", R.Los.Trans }, { "bgLum", R.Los.BgLum }, { "silhouette", R.Terms.Silhouette },
			{ "range", R.Terms.Range }, { "fov", R.Terms.Fov }, { "near", R.Terms.Near }, { "heard", R.Terms.Heard },
			{ "seen", R.Terms.Seen }, { "vis", R.Terms.Vis }, { "aware1s", R.Aware1s }, { "exposure", R.Exposure }
		};
		std::string Diff;
		const Json& BgSky = E->Get("bgSky");
		if (!BgSky.IsBool() || BgSky.AsBool() != R.Los.bBgSky) Diff = "bgSky";
		for (const Term& T : Terms)
		{
			if (!Diff.empty()) break;
			const Json& V = E->Get(T.Key);
			if (!V.IsNumber() || std::fabs(V.AsNumber() - T.Got) > 1e-4)
			{
				char Buf[160];
				std::snprintf(Buf, sizeof(Buf), "%s expected %.6f got %.6f", T.Key, V.AsNumber(), T.Got);
				Diff = Buf;
			}
		}
		if (!Diff.empty())
		{
			++Bad;
			std::printf("    DIFF %s: %s\n      %s\n", C.Name.c_str(), Diff.c_str(), P::FormatRow(R).c_str());
		}
	}
	CHECK_EQ(Bad, 0);
}
