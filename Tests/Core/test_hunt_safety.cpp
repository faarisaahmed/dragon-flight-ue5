// DragonCore::Hunt::Safety: NOBODY DIES (STORY_BIBLE §2.1; IMPL_M2 §7). The geometric rules behind
// S1 (mercy fuse), S2 (safe knock-back), S3 (nothing heavy comes down on people) and S4 (legal
// knock-down length), each with the case that would have hurt someone.

#include "dtest.h"
#include "Core/DragonCoreTypes.h"
#include "Core/DragonHuntSafety.h"

#include <cmath>
#include <vector>

namespace H = DragonCore::Hunt;
namespace S = DragonCore::Hunt::Safety;
namespace P = DragonCore::Hunt::Perception;
using DragonCore::Vec3;

namespace
{
	constexpr double Pi = DragonCore::Pi;

	/** Ground given as a function of (x, y). */
	struct FnTerrain final : public P::TerrainQuery
	{
		double (*Fn)(double, double) = nullptr;
		explicit FnTerrain(double (*InFn)(double, double)) : Fn(InFn) {}
		double HeightAt(double X, double Y) const override { return Fn(X, Y); }
		double ForestAt(double, double) const override { return 0.0; }
		P::GroundKind GroundAt(double, double) const override { return P::GroundKind::Grass; }
	};

	struct DryLand final : public S::WaterQuery
	{
		double DepthAt(double, double) const override { return 0.0; }
	};

	/** A lake: depth Depth for x > 2. */
	struct Lake final : public S::WaterQuery
	{
		double Depth = 1.0;
		double DepthAt(double X, double) const override { return X > 2.0 ? Depth : 0.0; }
	};

	double FlatH(double, double) { return 10.0; }
	/** A 2.3 m step down beyond x = 3 (a ledge just over the 2.2 m limit). */
	double LedgeH(double X, double) { return X > 3.0 ? 7.7 : 10.0; }
	/** A 2.1 m step down (allowed) beyond x = 3. */
	double SmallLedgeH(double X, double) { return X > 3.0 ? 9.0 : 10.0; }
	/** A mesa of radius 5 (3 m drop round it). */
	double MesaH(double X, double Y) { return std::sqrt(X * X + Y * Y) <= 5.0 ? 10.0 : 7.0; }
	/** A mesa of radius 2. */
	double PillarH(double X, double Y) { return std::sqrt(X * X + Y * Y) <= 2.0 ? 10.0 : 7.0; }
	/** A 1.5 m wall to climb at x = 2 (a step, not a drop). */
	double WallH(double X, double) { return X > 2.0 ? 11.5 : 10.0; }

	double MinClear(const Vec3& At, const std::vector<Vec3>& People) { return S::NearestPersonM(At, People); }
}

// --- S1: the mercy fuse -------------------------------------------------------------------------------

TEST_CASE("safety S1: a bolt straight at a man bursts 4 m short")
{
	const std::vector<Vec3> People = { Vec3(20, 0, 1.2) };
	const S::FuseResult R = S::MercyFuse(Vec3(0, 0, 1.2), Vec3(30, 0, 1.2), People);
	REQUIRE(R.bBurst);
	CHECK_NEAR(R.BurstAt.X, 16.0, 1e-9);
	CHECK_NEAR(R.ClosestM, 0.0, 1e-9);
	CHECK_EQ(R.NearestPerson, 0);
	CHECK(MinClear(R.BurstAt, People) >= S::MinBurstClearM);
}

TEST_CASE("safety S1: a 2.9 m lateral pass bursts clear; 3.6 m does not burst")
{
	const std::vector<Vec3> People = { Vec3(20, 2.9, 1.2) };
	const S::FuseResult R = S::MercyFuse(Vec3(0, 0, 1.2), Vec3(30, 0, 1.2), People);
	REQUIRE(R.bBurst);
	CHECK_NEAR(R.ClosestM, 2.9, 1e-9);
	CHECK(MinClear(R.BurstAt, People) >= S::MinBurstClearM);
	CHECK_NEAR(R.BurstAt.X, 16.0, 1e-9);

	const std::vector<Vec3> Wide = { Vec3(20, 3.6, 1.2) };
	const S::FuseResult W = S::MercyFuse(Vec3(0, 0, 1.2), Vec3(30, 0, 1.2), Wide);
	CHECK(!W.bBurst);
	CHECK_NEAR(W.ClosestM, 3.6, 1e-9);
	CHECK(S::MercyFuse(Vec3(0, 0, 0), Vec3(10, 0, 0), {}).bBurst == false);
}

TEST_CASE("safety S1: two people near the path, the first along it decides; clear of both")
{
	const std::vector<Vec3> People = { Vec3(22, -1.0, 1.2), Vec3(12, 2.0, 1.2) };
	const S::FuseResult R = S::MercyFuse(Vec3(0, 0, 1.2), Vec3(30, 0, 1.2), People);
	REQUIRE(R.bBurst);
	CHECK_EQ(R.NearestPerson, 1);
	CHECK_NEAR(R.BurstAt.X, 8.0, 1e-9);
	CHECK(MinClear(R.BurstAt, People) >= S::MinBurstClearM);

	// Many people around a sweeping set of bolts: every burst is >= 3 m from everyone.
	for (int k = 0; k < 36; ++k)
	{
		const double A = k * Pi / 18.0;
		const Vec3 From(0, 0, 1.5);
		const Vec3 To(40.0 * std::cos(A), 40.0 * std::sin(A), 1.5);
		std::vector<Vec3> Crowd;
		for (int j = 0; j < 8; ++j)
		{
			const double B = A + (j - 4) * 0.03;
			Crowd.push_back(Vec3((6.0 + 4.0 * j) * std::cos(B), (6.0 + 4.0 * j) * std::sin(B), 1.2));
		}
		const S::FuseResult F = S::MercyFuse(From, To, Crowd);
		if (F.bBurst) CHECK_MSG(MinClear(F.BurstAt, Crowd) >= S::MinBurstClearM || F.BurstAt == From, "sweep " + std::to_string(k));
	}
}

TEST_CASE("safety S1: never behind A; A is the last resort")
{
	// A man 2 m along the step: 4 m short is behind A, so it bursts at A (the previous sub-step's end,
	// which this same test already cleared).
	const std::vector<Vec3> People = { Vec3(3.5, 3.2, 0) };
	const S::FuseResult R = S::MercyFuse(Vec3(0, 0, 0), Vec3(10, 0, 0), People);
	REQUIRE(R.bBurst);
	CHECK(R.BurstAt == Vec3(0, 0, 0));
	CHECK(MinClear(R.BurstAt, People) >= S::MinBurstClearM);

	CHECK(!R.bFizzle);

	// A man within 3 m of A itself (the muzzle on a bolt's first sub-step): nowhere on the step is clear,
	// so the bolt gutters out (no blast at all), never a burst 2.24 m from him.
	const std::vector<Vec3> Close = { Vec3(2.0, 1.0, 0) };
	const S::FuseResult C = S::MercyFuse(Vec3(0, 0, 0), Vec3(10, 0, 0), Close);
	REQUIRE(C.bBurst);
	CHECK(C.bFizzle);
	CHECK(C.BurstAt == Vec3(0, 0, 0));

	// A zero-length step at a man 1 m away: the same.
	const S::FuseResult Z = S::MercyFuse(Vec3(5, 5, 5), Vec3(5, 5, 5), { Vec3(6, 5, 5) });
	CHECK(Z.bBurst);
	CHECK(Z.bFizzle);
	CHECK(Z.BurstAt == Vec3(5, 5, 5));

	// Every burst that is not a fizzle is clear of everyone, whatever the crowd round A.
	for (int k = 0; k < 40; ++k)
	{
		const double Ang = k * Pi / 20.0;
		const std::vector<Vec3> Ring = { Vec3(2.0 + 2.5 * std::cos(Ang), 2.5 * std::sin(Ang), 0), Vec3(12, 0.5, 0) };
		const S::FuseResult F = S::MercyFuse(Vec3(0, 0, 0), Vec3(20, 0, 0), Ring);
		if (F.bBurst && !F.bFizzle) CHECK_MSG(MinClear(F.BurstAt, Ring) >= S::MinBurstClearM, "ring " + std::to_string(k));
		if (F.bFizzle) CHECK(MinClear(Vec3(0, 0, 0), Ring) < S::MinBurstClearM);
	}

	// A second man off the line, short of the first: he is first along the path (2.9 m < the fuse
	// radius), so the burst comes 4 m before him and clear of both.
	const std::vector<Vec3> Two = { Vec3(20, 0, 0), Vec3(17, 0, 2.9) };
	const S::FuseResult T = S::MercyFuse(Vec3(0, 0, 0), Vec3(30, 0, 0), Two);
	REQUIRE(T.bBurst);
	CHECK(MinClear(T.BurstAt, Two) >= S::MinBurstClearM);
	CHECK(T.BurstAt.X < 17.0);
}

TEST_CASE("safety S1: nearest person")
{
	CHECK_EQ(S::NearestPersonM(Vec3(), {}), 1e9);
	CHECK_NEAR(S::NearestPersonM(Vec3(), { Vec3(3, 4, 0), Vec3(0, 0, 10) }), 5.0, 1e-12);
}

// --- S2: safe knock-back -------------------------------------------------------------------------------

TEST_CASE("safety S2: flat ground, the shove goes where it was aimed")
{
	const FnTerrain T(FlatH);
	const DryLand W;
	const S::ShoveResult R = S::SafeKnockback(T, W, Vec3(0, 0, 10), 0.3, 4.0);
	CHECK_NEAR(R.DistM, 4.0, 1e-12);
	CHECK_NEAR(R.YawRad, 0.3, 1e-12);
	CHECK_NEAR(R.End.X, 4.0 * std::cos(0.3), 1e-9);
	CHECK_NEAR(R.End.Y, 4.0 * std::sin(0.3), 1e-9);
	CHECK_NEAR(R.End.Z, 10.0, 1e-12);
	CHECK(S::IsSafeShove(T, W, Vec3(0, 0, 10), R.End));
}

TEST_CASE("safety S2: refuses a 2.3 m drop and picks the next safe direction")
{
	const FnTerrain T(LedgeH);
	const DryLand W;
	// +X runs off the ledge; +-30 deg too; +-60 ends within 2.5 m of the drop; +90 is the first safe one.
	const S::ShoveResult R = S::SafeKnockback(T, W, Vec3(0, 0, 10), 0.0, 4.0);
	CHECK_NEAR(R.DistM, 4.0, 1e-12);
	CHECK_NEAR(R.YawRad, Pi / 2.0, 1e-9);
	CHECK(S::IsSafeShove(T, W, Vec3(0, 0, 10), R.End));
	CHECK(!S::IsSafeShove(T, W, Vec3(0, 0, 10), Vec3(4, 0, 7.7)));
	CHECK(!S::IsSafeShove(T, W, Vec3(0, 0, 10), Vec3(2.0, 3.46, 10)));   // ends 1 m from the lip
	// A 2.1 m step is within the rule (web: a man can drop that far).
	const FnTerrain Small(SmallLedgeH);
	const S::ShoveResult M = S::SafeKnockback(Small, W, Vec3(0, 0, 10), 0.0, 4.0);
	CHECK_NEAR(M.YawRad, 0.0, 1e-12);
	CHECK_NEAR(M.End.Z, 9.0, 1e-12);
}

TEST_CASE("safety S2: a wall is not walked up")
{
	const FnTerrain T(WallH);
	const DryLand W;
	CHECK(!S::IsSafeShove(T, W, Vec3(0, 0, 10), Vec3(4, 0, 11.5)));
	const S::ShoveResult R = S::SafeKnockback(T, W, Vec3(0, 0, 10), 0.0, 4.0);
	CHECK(std::fabs(R.YawRad) > 1.0);
}

TEST_CASE("safety S2: halves the distance, then sits him down")
{
	const DryLand W;
	const FnTerrain Mesa(MesaH);
	const S::ShoveResult Half = S::SafeKnockback(Mesa, W, Vec3(0, 0, 10), 0.0, 4.0);
	CHECK_NEAR(Half.DistM, 2.0, 1e-12);
	CHECK_NEAR(Half.YawRad, 0.0, 1e-12);
	CHECK(S::IsSafeShove(Mesa, W, Vec3(0, 0, 10), Half.End));

	const FnTerrain Pillar(PillarH);
	const S::ShoveResult None = S::SafeKnockback(Pillar, W, Vec3(0, 0, 10), 0.0, 4.0);
	CHECK_EQ(None.DistM, 0.0);
	CHECK_NEAR(None.End.X, 0.0, 1e-12);
	CHECK_NEAR(None.End.Y, 0.0, 1e-12);
	CHECK_NEAR(None.End.Z, 10.0, 1e-12);
	CHECK(S::IsSafeShove(Pillar, W, Vec3(0, 0, 10), None.End));   // sitting down is always safe
}

TEST_CASE("safety S2: never into water deeper than 0.8 m")
{
	const FnTerrain T(FlatH);
	Lake Deep;
	Deep.Depth = 0.81;
	const S::ShoveResult R = S::SafeKnockback(T, Deep, Vec3(0, 0, 10), 0.0, 4.0);
	CHECK(R.DistM > 0.0);
	CHECK(std::fabs(R.YawRad) > 0.1);   // not into the lake
	CHECK(S::IsSafeShove(T, Deep, Vec3(0, 0, 10), R.End));
	CHECK(!S::IsSafeShove(T, Deep, Vec3(0, 0, 10), Vec3(4, 0, 10)));
	Lake Shallow;
	Shallow.Depth = 0.8;
	const S::ShoveResult Wade = S::SafeKnockback(T, Shallow, Vec3(0, 0, 10), 0.0, 4.0);
	CHECK_NEAR(Wade.YawRad, 0.0, 1e-12);
}

TEST_CASE("safety S2: a knock-down never lies in water, even shallow; out of it if any way goes")
{
	const FnTerrain T(FlatH);
	Lake Shallow;
	Shallow.Depth = 0.5;   // knee-deep: a man may be shoved through it standing, never left lying in it
	S::ShoveRules Lie;
	Lie.bLying = true;
	// Standing on the shore, shoved toward the water: it turns away from it.
	const S::ShoveResult A = S::SafeKnockback(T, Shallow, Vec3(0, 0, 10), 0.0, 4.0, Lie);
	CHECK(A.bCanLie);
	CHECK(A.DistM > 0.0);
	CHECK(A.End.X <= 2.0);
	CHECK(S::IsSafeShove(T, Shallow, Vec3(0, 0, 10), A.End, Lie));
	CHECK(!S::IsSafeShove(T, Shallow, Vec3(0, 0, 10), Vec3(4, 0, 10), Lie));
	// Standing in it, shoved further out: he goes back out of it (180 deg), not down where he is.
	const S::ShoveResult B = S::SafeKnockback(T, Shallow, Vec3(3, 0, 10), 0.0, 2.0, Lie);
	CHECK(B.bCanLie);
	CHECK(B.End.X <= 2.0);
	// Far out in it: nowhere to lie within reach, so he must not be knocked flat at all.
	const S::ShoveResult C = S::SafeKnockback(T, Shallow, Vec3(20, 0, 10), 0.0, 4.0, Lie);
	CHECK(!C.bCanLie);
	CHECK(!S::IsSafeShove(T, Shallow, Vec3(20, 0, 10), Vec3(20, 0, 10), Lie));
	// A standing stagger may still wade (0.8 m).
	const S::ShoveResult D = S::SafeKnockback(T, Shallow, Vec3(0, 0, 10), 0.0, 4.0);
	CHECK_NEAR(D.YawRad, 0.0, 1e-12);
	CHECK(D.bCanLie);
}

TEST_CASE("safety S2: never shoved into a fire or a structure")
{
	// Hunt.json's hearth (r 1.0, lit) 2.4 m west of a seat; a burst east of the seated man shoves him west.
	const FnTerrain T(FlatH);
	const DryLand W;
	std::vector<S::Obstacle> Obs;
	S::Obstacle Hearth;
	Hearth.X = 0.0; Hearth.Y = 0.0; Hearth.RadiusM = 1.0; Hearth.bHot = true;
	Obs.push_back(Hearth);
	S::ShoveRules Lie;
	Lie.bLying = true;
	Lie.Obstacles = &Obs;
	const Vec3 Seat(2.4, 0.0, 10.0);
	CHECK(!S::IsSafeShove(T, W, Seat, Vec3(-0.8, 0, 10), Lie));     // the shove the finding described
	const S::ShoveResult R = S::SafeKnockback(T, W, Seat, Pi, 3.2, Lie);
	REQUIRE(R.bCanLie);
	CHECK(S::IsSafeShove(T, W, Seat, R.End, Lie));
	CHECK(std::sqrt(R.End.X * R.End.X + R.End.Y * R.End.Y) >= 1.0 + S::LieBodyM + S::HotLieClearM - 1e-9);
	// Every sample of the slide keeps clear of the fire (or no nearer than the seat).
	const int N = 32;
	for (int i = 0; i <= N; ++i)
	{
		const double X = Seat.X + (R.End.X - Seat.X) * i / N, Y = Seat.Y + (R.End.Y - Seat.Y) * i / N;
		const double D = std::sqrt(X * X + Y * Y);
		CHECK(D >= 1.0 + S::HotClearM - 1e-9 || D >= 2.4 - 1e-9);
	}
	// Shoved away from the fire he sat at: allowed, straight.
	const S::ShoveResult Away = S::SafeKnockback(T, W, Seat, 0.0, 3.0, Lie);
	CHECK_NEAR(Away.YawRad, 0.0, 1e-12);
	// A man tending a brazier (r 0.8) from 1.3 m cannot lie where he stands: he staggers instead
	// unless a shove takes him clear.
	std::vector<S::Obstacle> Bz;
	S::Obstacle B;
	B.RadiusM = 0.8; B.bHot = true;
	Bz.push_back(B);
	CHECK(!S::IsSafeToLie(W, Vec3(1.3, 0, 10), &Bz));
	CHECK(S::IsSafeToLie(W, Vec3(2.2, 0, 10), &Bz));
	S::ShoveRules LieB;
	LieB.bLying = true;
	LieB.Obstacles = &Bz;
	const S::ShoveResult Zero = S::SafeKnockback(T, W, Vec3(1.3, 0, 10), 0.0, 0.0, LieB);
	CHECK(!Zero.bCanLie);
	// A cold lean-to (r 4): a standing stagger is not slid into it; from outside, it turns aside.
	std::vector<S::Obstacle> Lean;
	S::Obstacle L;
	L.X = 7.0; L.RadiusM = 4.0;
	Lean.push_back(L);
	S::ShoveRules Stand;
	Stand.Obstacles = &Lean;
	CHECK(!S::IsSafeShove(T, W, Vec3(0, 0, 10), Vec3(3, 0, 10), Stand));
	const S::ShoveResult St = S::SafeKnockback(T, W, Vec3(0, 0, 10), 0.0, 3.0, Stand);
	CHECK(std::fabs(St.YawRad) > 0.1);
}

// --- S3, S4 ------------------------------------------------------------------------------------------

TEST_CASE("safety S3: the cart tips only with nobody within 3 m of it")
{
	// A cart 4 x 2 m (half 2 x 1), turned 90 deg: its long side runs along Y.
	const Vec3 C(100, 50, 3);
	const double Yaw = Pi / 2.0;
	CHECK(S::CartTipClear(C, 2.0, 1.0, Yaw, {}));
	// Beside its long side: x offset = 1 (half width) + 2.9 / + 3.1.
	CHECK(!S::CartTipClear(C, 2.0, 1.0, Yaw, { Vec3(100 + 1.0 + 2.9, 50, 3) }));
	CHECK(S::CartTipClear(C, 2.0, 1.0, Yaw, { Vec3(100 + 1.0 + 3.1, 50, 3) }));
	// Off its end: y offset = 2 + 2.9 / 3.1.
	CHECK(!S::CartTipClear(C, 2.0, 1.0, Yaw, { Vec3(100, 50 + 2.0 + 2.9, 3) }));
	CHECK(S::CartTipClear(C, 2.0, 1.0, Yaw, { Vec3(100, 50 - 2.0 - 3.1, 3) }));
	// One far, one close: refused.
	CHECK(!S::CartTipClear(C, 2.0, 1.0, Yaw, { Vec3(200, 50, 3), Vec3(100, 50, 3) }));
	// A tighter margin when asked.
	CHECK(S::CartTipClear(C, 2.0, 1.0, Yaw, { Vec3(100 + 1.0 + 2.9, 50, 3) }, 2.5));
	CHECK(S::CanCollapse(0));
	CHECK(!S::CanCollapse(1));
}

TEST_CASE("safety S4: a legal knock-down")
{
	CHECK(S::IsLegalKnock(45.0));
	CHECK(S::IsLegalKnock(75.0));
	CHECK(S::IsLegalKnock(60.0));
	CHECK(!S::IsLegalKnock(44.9));
	CHECK(!S::IsLegalKnock(75.1));
	CHECK(!S::IsLegalKnock(0.0));
}
