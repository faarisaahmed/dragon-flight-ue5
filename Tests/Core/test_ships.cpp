// DragonCore::Hunt::Ship (DragonShipCore.h): the Tíund's boats on the water, the skerries they cannot follow
// him into, and the harpoon's line-and-drogue (IMPL_M6 §14).

#include "dtest.h"
#include "Core/DragonShipCore.h"

#include <cmath>
#include <vector>

using DragonCore::Vec3;
namespace Sh = DragonCore::Hunt::Ship;

namespace
{
	/** Open sea 20 m deep, a reef band 1.5 m deep across x in [400, 600] for y in [-300, 300], land beyond x 2000. */
	double Depth(double X, double Y)
	{
		if (X > 2000.0) return -5.0;
		if (X > 400.0 && X < 600.0 && std::fabs(Y) < 300.0) return 1.5;
		return 20.0;
	}
}

TEST_CASE("ships: a knarr sails its route and arrives; never on land")
{
	Sh::Boat B;
	B.K = Sh::Kind::NetKnarr;
	B.Pos = Vec3(0, -800, 0);
	B.Route = { Vec3(900, -800, 0), Vec3(900, 600, 0) };
	const Sh::Params P = Sh::ParamsFor(B.K);
	Sh::StepOut O;
	bool bArrived = false;
	for (int i = 0; i < 6000 && !bArrived; ++i) { Sh::Step(B, P, Depth, 0.5, O); bArrived |= O.bArrivedNow; CHECK(Depth(B.Pos.X, B.Pos.Y) > 0.0); }
	CHECK(bArrived);
	CHECK(DragonCore::Dist2D(B.Pos, Vec3(900, 600, 0)) < 15.0);
}

TEST_CASE("ships: the reef stops a knarr (it cannot follow into the skerries) but a færing rows over it")
{
	Sh::Boat K;
	K.K = Sh::Kind::NetKnarr;
	K.Pos = Vec3(0, 0, 0);
	K.Route = { Vec3(1000, 0, 0) };
	Sh::StepOut O;
	bool bBlocked = false;
	for (int i = 0; i < 2000; ++i) { Sh::Step(K, Sh::ParamsFor(K.K), Depth, 0.5, O); bBlocked |= O.bBlockedNow; }
	CHECK(bBlocked && K.bBlocked);
	CHECK(K.Pos.X < 400.0);
	Sh::Boat F;
	F.K = Sh::Kind::HarpoonFaering;
	F.Pos = Vec3(0, 0, 0);
	F.Route = { Vec3(1000, 0, 0) };
	for (int i = 0; i < 2000; ++i) Sh::Step(F, Sh::ParamsFor(F.K), Depth, 0.5, O);
	CHECK(F.bArrived);
}

TEST_CASE("ships: PlanRoute goes round the reef; none to a point ashore")
{
	std::vector<Vec3> R;
	REQUIRE(Sh::PlanRoute(Vec3(0, 0, 0), Vec3(1000, 0, 0), 3.0, Depth, R));
	CHECK(R.size() >= 2u);
	Vec3 Cur(0, 0, 0);
	for (const Vec3& P : R) { CHECK(Sh::ClearLine(Cur, P, 3.0, Depth)); Cur = P; }
	CHECK(!Sh::PlanRoute(Vec3(0, 0, 0), Vec3(2500, 0, 0), 3.0, Depth, R));
	CHECK(Sh::PlanRoute(Vec3(0, -900, 0), Vec3(1000, -900, 0), 3.0, Depth, R) && R.size() == 1u);
}

TEST_CASE("ships: step at 3 fps and 60 fps agree; NaN never spreads")
{
	Sh::Boat A, B;
	A.K = B.K = Sh::Kind::HarpoonFaering;
	A.Route = B.Route = { Vec3(300, 200, 0), Vec3(-200, 400, 0) };
	const Sh::Params P = Sh::ParamsFor(A.K);
	Sh::StepOut O;
	for (int i = 0; i < 90; ++i) Sh::Step(A, P, Depth, 1.0 / 3.0, O);
	for (int i = 0; i < 1800; ++i) Sh::Step(B, P, Depth, 1.0 / 60.0, O);
	CHECK(DragonCore::Dist2D(A.Pos, B.Pos) < 4.0);
	A.Pos.X = NAN;
	Sh::Step(A, P, Depth, 0.1, O);
	CHECK(A.Speed == 0.0);
}

TEST_CASE("ships: the harpoon's drogue drags taut, slows him; a hard climb snaps the line, a dive frees the head")
{
	Sh::TetherParams P;
	Sh::Tether T;
	Sh::Strike(T, Vec3(0, 0, 0));
	Vec3 D(0, 0, 10);
	const Vec3 V(30, 0, 0);
	Sh::TetherEnd E = Sh::TetherEnd::None;
	for (int i = 0; i < 40; ++i) { D = D + V * 0.1; E = Sh::StepTether(T, P, D, V, 0.0, false, false, 0.1); }
	CHECK(E == Sh::TetherEnd::None);
	CHECK(T.bTaut);
	CHECK(T.DragFrac > 0.3);
	CHECK(DragonCore::Dist2D(T.Drogue, D) <= P.LineM + 0.01);
	// a hard climb with the float lifted
	const Vec3 Up(10, 0, 14);
	for (int i = 0; i < 60 && E == Sh::TetherEnd::None; ++i) { D = D + Up * 0.1; E = Sh::StepTether(T, P, D, Up, 0.0, false, false, 0.1); }
	CHECK(E == Sh::TetherEnd::Snapped);
	CHECK(!T.bOn);
	Sh::Strike(T, Vec3(0, 0, 0));
	CHECK(Sh::StepTether(T, P, Vec3(5, 0, -1), V, 0.0, true, false, 0.1) == Sh::TetherEnd::Dived);
	Sh::Strike(T, Vec3(0, 0, 0));
	CHECK(Sh::StepTether(T, P, Vec3(5, 0, 5), V, 0.0, false, true, 0.1) == Sh::TetherEnd::Burnt);
	Sh::Strike(T, Vec3(0, 0, 0));
	for (int i = 0; i < 1000 && E != Sh::TetherEnd::WorkedLoose; ++i) E = Sh::StepTether(T, P, Vec3(5, 0, 5), Vec3(), 0.0, false, false, 0.1);
	CHECK(E == Sh::TetherEnd::WorkedLoose);
}
