// DragonCore::Drive (DragonDriveCore.h): the herring drive of Chapter II.

#include "dtest.h"
#include "Core/DragonDriveCore.h"

#include <cmath>

using DragonCore::Vec3;
namespace Dr = DragonCore::Drive;

namespace
{
	// A straight channel along -Y: sea for |X| < 120 (depth 20 m), land outside. The cove is up the channel.
	double Channel(double X, double /*Y*/) { return std::fabs(X) < 120.0 ? 20.0 : -5.0; }

	Dr::State Fresh()
	{
		Dr::State S;
		S.PosM = S.HomeM = Vec3(0.0, 0.0, 0.0);
		S.GoalM = Vec3(0.0, -800.0, 0.0);
		return S;
	}
}

TEST_CASE("drive: a low pass from behind pushes it up the channel into the cove")
{
	Dr::Params P;
	Dr::State S = Fresh();
	bool bDriven = false;
	double T = 0.0;
	// he keeps 60 m behind it (on the open-sea side, +Y) at 10 m: it goes up the channel
	for (; T < 400.0 && !bDriven; T += 0.33)
		bDriven = Dr::Step(S, P, S.PosM + Vec3(0.0, 60.0, 0.0), 10.0, 0.33, Channel);
	CHECK(bDriven);
	CHECK(S.bDriven);
	CHECK(DragonCore::Dist2D(S.PosM, S.GoalM) <= P.GoalR + 1e-6);
	CHECK(T < 250.0);   // 800 m at ~4 m/s
}

TEST_CASE("drive: from the cove side, or too high, it does not go in")
{
	Dr::Params P;
	Dr::State S = Fresh();
	for (double T = 0.0; T < 120.0; T += 0.25) Dr::Step(S, P, S.PosM + Vec3(0.0, -60.0, 0.0), 10.0, 0.25, Channel);
	CHECK(!S.bDriven);
	CHECK(S.PosM.Y > 0.0);   // pushed out to sea
	Dr::State H = Fresh();
	for (double T = 0.0; T < 120.0; T += 0.25) Dr::Step(H, P, H.PosM + Vec3(0.0, 60.0, 0.0), 80.0, 0.25, Channel);
	CHECK(!H.bDriven);
	CHECK_NEAR(H.PosM.Y, 0.0, 1e-9);   // too high: nothing moved
	CHECK_NEAR(Dr::PushFactor(H, P, Vec3(0.0, 60.0, 0.0), 80.0), 0.0, 0.0);
	CHECK(Dr::PushFactor(H, P, Vec3(0.0, 60.0, 0.0), 0.0) > Dr::PushFactor(H, P, Vec3(0.0, 60.0, 0.0), 25.0));
}

TEST_CASE("drive: left alone it drifts home; it never goes ashore; stable at any frame rate")
{
	Dr::Params P;
	Dr::State S = Fresh();
	S.PosM = Vec3(0.0, -300.0, 0.0);
	for (double T = 0.0; T < 600.0; T += 1.0) Dr::Step(S, P, Vec3(5000.0, 5000.0, 0.0), 100.0, 1.0, Channel);
	CHECK(DragonCore::Dist2D(S.PosM, S.HomeM) < 1.0);
	// pushed sideways toward the shore it stops (or slides), never ashore
	Dr::State Side = Fresh();
	for (double T = 0.0; T < 200.0; T += 0.2) Dr::Step(Side, P, Side.PosM + Vec3(-50.0, 0.0, 0.0), 5.0, 0.2, Channel);
	CHECK(Channel(Side.PosM.X, Side.PosM.Y) >= P.MinDepthM);
	// 3 fps and 60 fps drive it the same way (within a few metres after 20 s)
	Dr::State A = Fresh(), B = Fresh();
	for (int i = 0; i < 60; ++i) Dr::Step(A, P, A.PosM + Vec3(0.0, 50.0, 0.0), 8.0, 1.0 / 3.0, Channel);
	for (int i = 0; i < 1200; ++i) Dr::Step(B, P, B.PosM + Vec3(0.0, 50.0, 0.0), 8.0, 1.0 / 60.0, Channel);
	CHECK(DragonCore::Dist2D(A.PosM, B.PosM) < 5.0);
	// a 10 s hitch moves it at most 2 s worth
	Dr::State C = Fresh();
	Dr::Step(C, P, C.PosM + Vec3(0.0, 10.0, 0.0), 0.0, 10.0, Channel);
	CHECK(DragonCore::Dist2D(C.PosM, C.HomeM) <= P.PushMS * 2.0 + 1e-6);
}
