// DragonCore::Hunt::Falcon (DragonFalconCore.h): the gyrfalcon spotters, and losing them (IMPL_M6 §12).

#include "dtest.h"
#include "Core/DragonFalconCore.h"

#include <cmath>

using DragonCore::Vec3;
namespace Fa = DragonCore::Hunt::Falcon;

namespace
{
	Fa::Senses Base()
	{
		Fa::Senses S;
		S.Home = Vec3(0.0, 0.0, 100.0);
		S.Dragon = Vec3(300.0, 0.0, 200.0);
		S.GroundZ = 90.0;
		S.CloudBaseM = 1200.0;
		return S;
	}

	/** Runs Seconds at Dt with the dragon flying DragonVel from S.Dragon; returns the outputs' or-ed flags. */
	Fa::StepOut Run(Fa::Mind& F, Fa::Senses S, const Fa::Params& P, double Seconds, double Dt, const Vec3& DragonVel, int* MarkSteps = nullptr)
	{
		Fa::StepOut Any;
		S.DragonVel = DragonVel;
		for (double t = 0.0; t < Seconds - 1e-9; t += Dt)
		{
			Fa::StepOut O;
			Fa::Step(F, S, P, Dt, O);
			S.bLaunch = false;
			S.Dragon = S.Dragon + DragonVel * Dt;
			Any.bLostHim |= O.bLostHim; Any.bGaveUp |= O.bGaveUp; Any.bHome |= O.bHome; Any.bFlushed |= O.bFlushed;
			Any.bMarking |= O.bMarking;
			if (MarkSteps && O.bMarking) ++*MarkSteps;
		}
		return Any;
	}
}

TEST_CASE("falcon: cast off, she climbs to him and waits on, marking him")
{
	Fa::Params P;
	Fa::Mind F;
	Fa::Senses S = Base();
	Fa::Hood(F, S.Home);
	S.bLaunch = true;
	Run(F, S, P, 30.0, 1.0 / 30.0, Vec3(0, 0, 0));
	CHECK(F.M == Fa::Mode::Mark);
	// circling above him, near the circle
	CHECK(F.Pos.Z > S.Dragon.Z + 20.0);
	CHECK(DragonCore::Dist2D(F.Pos, S.Dragon) < P.WaitOnR * 1.6);
	Fa::StepOut O;
	Fa::Step(F, S, P, 0.1, O);
	CHECK(O.bMarking && O.bSees);
}

TEST_CASE("falcon: he climbs into the cloud deck above 1,200 m: she loses him, rings up, gives up and goes home")
{
	Fa::Params P;
	Fa::Mind F;
	Fa::Senses S = Base();
	Fa::Hood(F, S.Home);
	S.bLaunch = true;
	Run(F, S, P, 25.0, 0.05, Vec3());
	REQUIRE(F.M == Fa::Mode::Mark);
	S.Dragon = Vec3(320.0, 0.0, 1300.0);
	S.bDragonInCloud = true;
	const Fa::StepOut A = Run(F, S, P, 8.0, 0.05, Vec3());
	CHECK(A.bLostHim);
	CHECK(F.M == Fa::Mode::Lost);
	CHECK(F.Pos.Z <= S.CloudBaseM - P.CloudHoldM + 1.0);   // she never goes into the cloud
	const Fa::StepOut B = Run(F, S, P, P.LostSearchS + 2.0, 0.05, Vec3());
	CHECK(B.bGaveUp);
	const Fa::StepOut C = Run(F, S, P, 120.0, 0.05, Vec3());
	CHECK(C.bHome);
	CHECK(F.M == Fa::Mode::Block);
}

TEST_CASE("falcon: thick smoke round him hides him beyond 25 m; out of it she has him again")
{
	Fa::Params P;
	Fa::Mind F;
	Fa::Senses S = Base();
	F.M = Fa::Mode::Mark;
	F.Pos = S.Dragon + Vec3(60, 0, 55);
	S.SmokeAtDragon01 = 0.9;
	CHECK(!Fa::CanSee(F, S, P));
	F.Pos = S.Dragon + Vec3(10, 0, 15);
	CHECK(Fa::CanSee(F, S, P));
	F.Pos = S.Dragon + Vec3(60, 0, 55);
	S.SmokeAtDragon01 = 0.0;
	CHECK(Fa::CanSee(F, S, P));
	S.FogVisM = 40.0;
	CHECK(!Fa::CanSee(F, S, P));
}

TEST_CASE("falcon: he outflies her beyond 2 km: lost")
{
	Fa::Params P;
	Fa::Mind F;
	Fa::Senses S = Base();
	Fa::Hood(F, S.Home);
	S.bLaunch = true;
	Run(F, S, P, 25.0, 0.05, Vec3());
	REQUIRE(F.M == Fa::Mode::Mark);
	S.Dragon = F.LastSeen;
	const Fa::StepOut A = Run(F, S, P, 60.0, 0.05, Vec3(110.0, 0.0, 0.0));   // flat out, far faster than her
	CHECK(A.bLostHim);
}

TEST_CASE("falcon: a spark burst near (not at) her flushes her home; she will not go up again for a while")
{
	Fa::Params P;
	Fa::Mind F;
	Fa::Senses S = Base();
	F.M = Fa::Mode::Mark;
	F.Pos = Vec3(200, 0, 250);
	S.SparkBurstDistM = 15.0;
	Fa::StepOut O;
	Fa::Step(F, S, P, 0.1, O);
	CHECK(O.bFlushed);
	CHECK(F.M == Fa::Mode::Flushed);
	S.SparkBurstDistM = 1e9;
	const Fa::StepOut A = Run(F, S, P, 60.0, 0.05, Vec3());
	CHECK(A.bHome);
	S.bLaunch = true;
	Fa::Step(F, S, P, 0.1, O);
	CHECK(F.M == Fa::Mode::Block);   // still resting
	// a spark AT her (within 3 m) is not a flush: the bolt never aims at a bird, the mercy fuse bursts it away
	Fa::Mind G;
	G.M = Fa::Mode::Mark;
	G.Pos = Vec3(200, 0, 250);
	S.SparkBurstDistM = 2.0;
	S.bLaunch = false;
	Fa::Step(G, S, P, 0.1, O);
	CHECK(!O.bFlushed);
}

TEST_CASE("falcon: the same flight at 3 fps and 60 fps")
{
	Fa::Params P;
	Fa::Mind A, B;
	Fa::Senses S = Base();
	Fa::Hood(A, S.Home);
	Fa::Hood(B, S.Home);
	S.bLaunch = true;
	Run(A, S, P, 12.0, 1.0 / 3.0, Vec3(4, 2, 0));
	Run(B, S, P, 12.0, 1.0 / 60.0, Vec3(4, 2, 0));
	CHECK(A.M == B.M);
	CHECK(DragonCore::Dist(A.Pos, B.Pos) < 3.0);
	// a huge frame and garbage never explode
	Fa::Mind C;
	Fa::Hood(C, S.Home);
	Fa::StepOut O;
	Fa::Step(C, S, P, 500.0, O);
	CHECK(std::isfinite(C.Pos.X) && std::isfinite(C.Pos.Z));
	C.Pos.X = NAN;
	Fa::Step(C, S, P, 0.1, O);
	CHECK(std::isfinite(C.Pos.X));
}
