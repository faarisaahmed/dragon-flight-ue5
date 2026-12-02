// DragonCore::Hunt::Scent (DragonScentCore.h): his trail and the elkhounds that run it.

#include "dtest.h"
#include "Core/DragonScentCore.h"

#include <cmath>
#include <vector>

using DragonCore::Vec3;
namespace Sc = DragonCore::Hunt::Scent;

namespace
{
	/** He walks east from (0,0) laying a point every 4 m, Hours apart in total. */
	void WalkEast(Sc::Trail& T, double FromX, double ToX, double T0, double T1, double Y = 0.0, Sc::Ground G = Sc::Ground::Moor)
	{
		const int N = static_cast<int>((ToX - FromX) / Sc::LayStepM);
		for (int i = 0; i <= N; ++i)
		{
			const double F = N ? static_cast<double>(i) / N : 0.0;
			T.Lay(Vec3(FromX + i * Sc::LayStepM, Y, 0.0), T0 + (T1 - T0) * F, G, false);
		}
	}

	Sc::Senses SensesAt(double Now, const Vec3& Dragon, bool bOnFeet)
	{
		Sc::Senses S;
		S.Now = Now;
		S.Dragon = Dragon;
		S.bDragonOnFeet = bOnFeet;
		S.Handler = Vec3(-20.0, 0.0, 0.0);
		S.WindTo = Vec3(-1.0, 0.0, 0.0);   // blowing west: from him toward the hounds
		S.WindSpeed = 6.0;
		return S;
	}

	/** Runs a hound for Seconds at Dt; returns the first mode it reaches among Stop (or the last). */
	Sc::Mode Run(Sc::Mind& H, const Sc::Trail& T, Sc::Senses S, const Sc::HoundParams& P, double Seconds, double Dt, Sc::Mode Stop, int* Bays = nullptr)
	{
		Sc::StepOut O;
		S.bCast = true;
		for (double t = 0.0; t < Seconds; t += Dt)
		{
			Sc::Step(H, T, S, P, Dt, O);
			if (Bays && O.bBaying) ++*Bays;
			if (H.M == Stop) break;
		}
		return H.M;
	}
}

TEST_CASE("scent: strength halves every 1.5 game hours, x3 decay in rain, x0.4 wet, x0.25 rock; water lays nothing")
{
	Sc::Trail T;
	T.Lay(Vec3(0, 0, 0), 0.0, Sc::Ground::Moor, false);
	T.Lay(Vec3(4, 0, 0), 0.0, Sc::Ground::Moor, true);
	T.Lay(Vec3(8, 0, 0), 0.0, Sc::Ground::Rock, false);
	T.Lay(Vec3(12, 0, 0), 0.0, Sc::Ground::Water, false);
	T.Lay(Vec3(16, 0, 0), 0.0, Sc::Ground::Grass, false);
	REQUIRE(T.Num() == 4);
	CHECK_NEAR(Sc::Trail::ScentOf(T.At(0), 1.5, 0.0), 0.5, 1e-9);
	CHECK_NEAR(Sc::Trail::ScentOf(T.At(0), 0.5, 1.0), 0.5, 1e-9);
	CHECK_NEAR(Sc::Trail::ScentOf(T.At(1), 0.0, 0.0), 0.4, 1e-6);
	CHECK_NEAR(Sc::Trail::ScentOf(T.At(2), 0.0, 0.0), 0.25, 1e-6);
	CHECK(T.At(3).bBreakBefore);    // the point after the water starts a new run
	CHECK(!T.At(1).bBreakBefore);
	// tracks: moor 3 h, rock none, rain divides by 3
	CHECK(Sc::Trail::TrackVisible(T.At(0), 2.9, 0.0));
	CHECK(!Sc::Trail::TrackVisible(T.At(0), 3.1, 0.0));
	CHECK(!Sc::Trail::TrackVisible(T.At(0), 1.1, 1.0));
	CHECK(!Sc::Trail::TrackVisible(T.At(2), 0.1, 0.0));
	// a flight gap over 60 m breaks the run too
	T.Lay(Vec3(200, 0, 0), 0.1, Sc::Ground::Grass, false);
	CHECK(T.At(T.Num() - 1).bBreakBefore);
	CHECK_EQ(T.IndexOfSeq(T.At(2).Seq), 2);
}

TEST_CASE("scent: the cone: downwind 400 m, upwind only 60 m")
{
	const Vec3 Pt(0, 0, 0), WindWest(-1, 0, 0);
	CHECK(Sc::InScentCone(Vec3(-350, 20, 0), Pt, WindWest, 6.0, 60.0, 400.0));   // downwind of the point
	CHECK(!Sc::InScentCone(Vec3(350, 0, 0), Pt, WindWest, 6.0, 60.0, 400.0));    // upwind of it
	CHECK(Sc::InScentCone(Vec3(50, 0, 0), Pt, WindWest, 6.0, 60.0, 400.0));      // close enough anyway
	CHECK(!Sc::InScentCone(Vec3(-350, 0, 0), Pt, WindWest, 1.0, 60.0, 400.0));   // a calm carries it 100 m
	CHECK(!Sc::InScentCone(Vec3(-200, 200, 0), Pt, WindWest, 6.0, 60.0, 400.0)); // off the cone's axis
}

TEST_CASE("scent: hounds cast, own the line, run it and bay him on the ground at 9-16 m, never closer")
{
	Sc::Trail T;
	WalkEast(T, 0.0, 400.0, 0.0, 0.05);
	const Vec3 Him(404.0, 0.0, 0.0);
	Sc::HoundParams P;
	Sc::Mind H;
	H.Pos = Vec3(-20.0, 0.0, 0.0);
	int Bays = 0;
	Sc::Senses S = SensesAt(0.06, Him, true);
	CHECK(Run(H, T, S, P, 200.0, 0.1, Sc::Mode::Bay) == Sc::Mode::Bay);
	// hold the bay for 20 s: within the ring, giving tongue
	S.bCast = false;
	Sc::StepOut O;
	double MinD = 1e9;
	for (double t = 0.0; t < 20.0; t += 0.1)
	{
		Sc::Step(H, T, S, P, 0.1, O);
		if (O.bBaying) ++Bays;
		MinD = std::min(MinD, DragonCore::Dist2D(H.Pos, Him));
	}
	CHECK(H.M == Sc::Mode::Bay);
	CHECK(Bays > 150);
	CHECK(MinD >= P.HoldMinR - 0.5);
	CHECK(DragonCore::Dist2D(H.Pos, Him) <= P.HoldMaxR + 0.5);
}

TEST_CASE("scent: wading the burn breaks the line; the hounds cast, give up and come back to heel")
{
	Sc::Trail T;
	WalkEast(T, 0.0, 200.0, 0.0, 0.02);
	T.Lay(Vec3(204.0, 0.0, 0.0), 0.021, Sc::Ground::Water, false);   // the burn
	T.Lay(Vec3(208.0, 0.0, 0.0), 0.022, Sc::Ground::Water, false);
	WalkEast(T, 300.0, 500.0, 0.03, 0.05, 0.0);                        // out of the water 100 m downstream, and on
	Sc::HoundParams P;
	Sc::Mind H;
	H.Pos = Vec3(-20.0, 0.0, 0.0);
	Sc::Senses S = SensesAt(0.06, Vec3(800.0, 0.0, 0.0), true);
	S.WindTo = Vec3(0.0, 1.0, 0.0);   // a crosswind: the far bank is not in the cone
	REQUIRE(Run(H, T, S, P, 120.0, 0.1, Sc::Mode::Lost) == Sc::Mode::Lost);
	CHECK(DragonCore::Dist2D(H.Pos, Vec3(200.0, 0.0, 0.0)) < 30.0);   // lost at the water's edge
	Sc::StepOut O;
	bool bGaveUp = false;
	S.bCast = false;
	for (double t = 0.0; t < 60.0 && !bGaveUp; t += 0.1) { Sc::Step(H, T, S, P, 0.1, O); bGaveUp = O.bGaveUp; }
	CHECK(bGaveUp);
	CHECK_EQ(H.Breaks, 1);
	for (double t = 0.0; t < 120.0 && H.M != Sc::Mode::Heel; t += 0.1) Sc::Step(H, T, S, P, 0.1, O);
	CHECK(H.M == Sc::Mode::Heel);
}

TEST_CASE("scent: a cold line is not owned; rain kills it sooner; a huff sends them off")
{
	Sc::Trail T;
	WalkEast(T, 0.0, 200.0, 0.0, 0.02);
	Sc::HoundParams P;
	Sc::Mind H;
	H.Pos = Vec3(-20.0, 0.0, 0.0);
	// 8 game hours later: 0.5^(8/1.5) = 0.025 < 0.05
	CHECK(Run(H, T, SensesAt(8.0, Vec3(1e4, 0, 0), true), P, 60.0, 0.1, Sc::Mode::Track) == Sc::Mode::Cast);
	Sc::Mind R;
	R.Pos = Vec3(-20.0, 0.0, 0.0);
	Sc::Senses Wet = SensesAt(2.8, Vec3(1e4, 0, 0), true);
	Wet.Rain01 = 1.0;   // 2.8 h in rain = 8.4 h dry
	CHECK(Run(R, T, Wet, P, 60.0, 0.1, Sc::Mode::Track) == Sc::Mode::Cast);
	Sc::Mind F;
	F.Pos = Vec3(-20.0, 0.0, 0.0);
	Sc::Senses S = SensesAt(0.03, Vec3(0.0, 0.0, 0.0), true);
	S.bFear = true;
	Sc::StepOut O;
	Sc::Step(F, T, S, P, 0.1, O);
	CHECK(F.M == Sc::Mode::Flee);
	S.bFear = false;
	for (double t = 0.0; t < 25.0; t += 0.5) Sc::Step(F, T, S, P, 0.5, O);
	CHECK(DragonCore::Dist2D(F.Pos, S.Dragon) > 200.0);
}

TEST_CASE("scent: the same chase at 60 fps and 3 fps ends in the same mode, the walk bounded")
{
	Sc::Trail T;
	WalkEast(T, 0.0, 600.0, 0.0, 0.05);
	Sc::HoundParams P;
	Sc::Mind A, B;
	A.Pos = B.Pos = Vec3(-20.0, 0.0, 0.0);
	const Sc::Senses S = SensesAt(0.06, Vec3(604.0, 0.0, 0.0), true);
	const Sc::Mode MA = Run(A, T, S, P, 150.0, 1.0 / 60.0, Sc::Mode::Bay);
	const Sc::Mode MB = Run(B, T, S, P, 150.0, 1.0 / 3.0, Sc::Mode::Bay);
	CHECK(MA == Sc::Mode::Bay);
	CHECK(MB == Sc::Mode::Bay);
	CHECK(std::isfinite(B.Pos.X) && std::isfinite(B.Pos.Y));
	// a huge frame is clamped and still finite
	Sc::StepOut O;
	Sc::Senses S2 = S;
	Sc::Step(B, T, S2, P, 1e9, O);
	CHECK(std::isfinite(B.Pos.X));
	Sc::Step(B, T, S2, P, std::nan(""), O);
	CHECK(std::isfinite(B.Pos.X));
}

TEST_CASE("scent: the ribbon is his runs within range, broken at the water, newest last")
{
	Sc::Trail T;
	WalkEast(T, 0.0, 100.0, 0.0, 0.01);
	T.Lay(Vec3(104.0, 0.0, 0.0), 0.011, Sc::Ground::Water, false);
	WalkEast(T, 112.0, 200.0, 0.012, 0.02);
	std::vector<Sc::RibbonPoint> R;
	Sc::Ribbon(T, 0.03, 0.0, 1e9, Vec3(), R);
	REQUIRE(R.size() == static_cast<size_t>(T.Num()));
	int Starts = 0;
	for (const Sc::RibbonPoint& P : R) if (P.bStart) ++Starts;
	CHECK_EQ(Starts, 2);
	CHECK(R.back().Alpha >= R.front().Alpha);
	Sc::Ribbon(T, 0.03, 0.0, 50.0, Vec3(), R);
	CHECK(R.size() < 20u);
}
