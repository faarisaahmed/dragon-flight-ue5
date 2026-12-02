// DragonCore::Lift: ridge lift over windward slopes and the fumaroles' plumes (ROADMAP M4; SYS_OpenWorld §7.5;
// Docs/Design/IMPL_M4.md §3).

#include "dtest.h"
#include "Core/DragonLiftCore.h"

#include <cmath>
#include <vector>

using namespace DragonCore;
namespace L = DragonCore::Lift;

namespace
{
	/** h = Slope * x (rises to +X), offset so it is land everywhere near the origin. */
	struct Plane final : public L::HeightQuery
	{
		double Slope = 0.5;
		double Base = 500.0;
		double HeightAt(double X, double) const override { return Base + Slope * X; }
	};

	struct Flat final : public L::HeightQuery
	{
		double Z = 10.0;
		double HeightAt(double, double) const override { return Z; }
	};

	/** A seabed shelving down to +X, all under water. */
	struct Seabed final : public L::HeightQuery
	{
		double HeightAt(double X, double) const override { return -5.0 - 0.5 * X; }
	};
}

TEST_CASE("ridge: nothing over flat ground, nothing without wind, nothing over the sea")
{
	const L::Params P;
	const Flat F;
	CHECK_EQ(L::RidgeLift(F, Vec3(0, 0, 60), 6.0, 0.0, P), 0.0);
	const Plane Pl;
	CHECK_EQ(L::RidgeLift(Pl, Vec3(0, 0, 560), 0.0, 0.0, P), 0.0);
	const Seabed Sb;
	CHECK_EQ(L::RidgeLift(Sb, Vec3(0, 0, 40), 6.0, 0.0, P), 0.0);
}

TEST_CASE("ridge: the windward slope lifts k U slope; the lee side gives nothing")
{
	const L::Params P;
	const Plane Pl;   // 0.5 rise per metre toward +X
	// 50 m above the ground at the upwind sample (x = -60): z = 500 + 0.5 * 0 + 50 (he is above the higher of the two).
	L::Sample S;
	const double W = L::RidgeLift(Pl, Vec3(0.0, 0.0, 550.0), 6.0, 0.0, P, &S);
	CHECK_NEAR(W, 0.9 * 6.0 * 0.5, 1e-9);
	CHECK_NEAR(S.SlopeDot, 0.5, 1e-9);
	CHECK_NEAR(S.AglM, 50.0, 1e-9);
	// The wind the other way: the same slope is the lee.
	CHECK_EQ(L::RidgeLift(Pl, Vec3(0.0, 0.0, 550.0), -6.0, 0.0, P), 0.0);
	// A crosswind lifts nothing.
	CHECK_NEAR(L::RidgeLift(Pl, Vec3(0.0, 0.0, 550.0), 0.0, 6.0, P), 0.0, 1e-9);
	// At 45 degrees, the component along the slope.
	CHECK_NEAR(L::RidgeLift(Pl, Vec3(0.0, 0.0, 550.0), 6.0 / std::sqrt(2.0), 6.0 / std::sqrt(2.0), P), 0.9 * 6.0 * 0.5 / std::sqrt(2.0), 1e-6);
}

TEST_CASE("ridge: fades out between 120 and 250 m above the ground")
{
	const L::Params P;
	const Plane Pl;
	const double Full = L::RidgeLift(Pl, Vec3(0.0, 0.0, 500.0 + 100.0), 6.0, 0.0, P);
	const double Half = L::RidgeLift(Pl, Vec3(0.0, 0.0, 500.0 + 185.0), 6.0, 0.0, P);
	const double None = L::RidgeLift(Pl, Vec3(0.0, 0.0, 500.0 + 260.0), 6.0, 0.0, P);
	CHECK_NEAR(Half, 0.5 * Full, 1e-9);
	CHECK_EQ(None, 0.0);
}

TEST_CASE("ridge: a cliff is capped at MaxSlope, a gale at MaxRidgeMS")
{
	const L::Params P;
	Plane Cliff;
	Cliff.Slope = 5.0;
	CHECK_NEAR(L::RidgeLift(Cliff, Vec3(0.0, 0.0, 600.0), 6.0, 0.0, P), 0.9 * 6.0 * 1.2, 1e-9);
	CHECK_NEAR(L::RidgeLift(Cliff, Vec3(0.0, 0.0, 600.0), 30.0, 0.0, P), 8.0, 1e-9);
}

TEST_CASE("vent: a plume straight up in still air, a share off its core, none above its top or below it")
{
	const L::Params P;
	std::vector<L::Vent> V = { { Vec3(100.0, 200.0, 300.0), 0.8 } };
	L::Sample S;
	CHECK_NEAR(L::VentLift(V, Vec3(100.0, 200.0, 400.0), 0.0, 0.0, P, &S), 0.8 * 5.0, 1e-9);
	CHECK_EQ(S.VentIndex, 0);
	CHECK_NEAR(L::VentLift(V, Vec3(170.0, 200.0, 400.0), 0.0, 0.0, P), 0.8 * 5.0 * std::exp(-1.0), 1e-9);
	CHECK_EQ(L::VentLift(V, Vec3(100.0, 200.0, 300.0 + 601.0), 0.0, 0.0, P), 0.0);
	CHECK_NEAR(L::VentLift(V, Vec3(100.0, 200.0, 300.0 + 480.0), 0.0, 0.0, P), 0.8 * 5.0 * 0.5, 1e-9);
	CHECK_EQ(L::VentLift(V, Vec3(100.0, 200.0, 280.0), 0.0, 0.0, P), 0.0);
	CHECK_EQ(L::VentLift(V, Vec3(5000.0, 200.0, 400.0), 0.0, 0.0, P), 0.0);
	CHECK_EQ(L::VentLift({}, Vec3(0.0, 0.0, 0.0), 0.0, 0.0, P), 0.0);
}

TEST_CASE("vent: the wind leans the column downwind")
{
	const L::Params P;
	std::vector<L::Vent> V = { { Vec3(0.0, 0.0, 0.0), 1.0 } };
	// 4 m/s along +X: at 100 m up the centre is 100 m downwind.
	const double Over = L::VentLift(V, Vec3(0.0, 0.0, 100.0), 4.0, 0.0, P);
	const double Down = L::VentLift(V, Vec3(100.0, 0.0, 100.0), 4.0, 0.0, P);
	CHECK_NEAR(Down, 5.0, 1e-9);
	CHECK(Over < 0.2 * Down);
}

TEST_CASE("vent: heat for drying is close and low")
{
	const L::Params P;
	std::vector<L::Vent> V = { { Vec3(0.0, 0.0, 50.0), 1.0 } };
	L::Sample S;
	L::VentLift(V, Vec3(0.0, 0.0, 55.0), 0.0, 0.0, P, &S);
	CHECK(S.VentHeat01 > 0.9);
	L::VentLift(V, Vec3(0.0, 0.0, 200.0), 0.0, 0.0, P, &S);
	CHECK_EQ(S.VentHeat01, 0.0);
	L::VentLift(V, Vec3(150.0, 0.0, 55.0), 0.0, 0.0, P, &S);
	CHECK(S.VentHeat01 < 0.02);
}

TEST_CASE("at: ridge plus vent, capped at MaxMS")
{
	L::Params P;
	const Plane Pl;
	std::vector<L::Vent> V = { { Vec3(0.0, 0.0, 500.0), 1.0 } };
	const L::Sample S = L::At(Pl, V, Vec3(0.0, 0.0, 550.0), 0.0, 0.0, P);
	CHECK_EQ(S.RidgeMS, 0.0);
	CHECK_NEAR(S.VentMS, 5.0, 1e-9);
	CHECK_NEAR(S.TotalMS, 5.0, 1e-9);
	P.VentCoreMS = 9.0;
	Plane Cliff;
	Cliff.Slope = 5.0;
	// Over the cliff (z 600 is 100 m above the ground at x = -60) and on the vent's plume, leaning 150 m downwind
	// at 100 m up: the vent stands 150 m upwind of him.
	std::vector<L::Vent> Up = { { Vec3(-150.0, 0.0, 500.0), 1.0 } };
	const L::Sample T = L::At(Cliff, Up, Vec3(0.0, 0.0, 600.0), 6.0, 0.0, P);
	CHECK(T.RidgeMS > 6.0);
	CHECK(T.VentMS > 8.0);
	CHECK_NEAR(T.TotalMS, 10.0, 1e-9);
}
