// DragonCore::Hunt::Trap (DragonTrapCore.h): drop-nets, net-curtains, fleyg-frames, the lure-ring, wet hides.

#include "dtest.h"
#include "Core/DragonTrapCore.h"

#include <cmath>
#include <vector>

using DragonCore::Vec3;
namespace Tr = DragonCore::Hunt::Trap;

TEST_CASE("traps: a plunge through a drop-net's square catches; beside it, or knife-edge over it, does not")
{
	Tr::DropNet N;
	N.Centre = Vec3(100, 100, 0);
	CHECK(Tr::CrossesDropNet(N, Vec3(102, 98, 20), Vec3(103, 99, 1)));    // down through it
	CHECK(!Tr::CrossesDropNet(N, Vec3(140, 98, 20), Vec3(141, 99, 1)));   // beside it
	CHECK(!Tr::CrossesDropNet(N, Vec3(60, 100, 12), Vec3(140, 100, 12))); // over it
	CHECK(Tr::CrossesDropNet(N, Vec3(80, 100, 3), Vec3(95, 100, 3)));     // low under its edge
	N.bBurnt = true;
	CHECK(!Tr::CrossesDropNet(N, Vec3(102, 98, 20), Vec3(103, 99, 1)));
}

TEST_CASE("traps: a curtain binds 20 + 0.35 v below 140 m/s and tears above; over or under it is clear")
{
	Tr::Curtain C;
	C.A = Vec3(0, -100, 0);
	C.B = Vec3(0, 100, 0);
	C.Z0 = 2.0; C.Z1 = 40.0;
	Vec3 At;
	CHECK(Tr::CrossesCurtain(C, Vec3(-10, 0, 20), Vec3(10, 0, 20), &At));
	CHECK_NEAR(At.X, 0.0, 1e-6);
	CHECK(!Tr::CrossesCurtain(C, Vec3(-10, 0, 60), Vec3(10, 0, 60)));     // over
	CHECK(!Tr::CrossesCurtain(C, Vec3(-10, 0, 1), Vec3(10, 0, 1)));       // under, at sea level
	CHECK(!Tr::CrossesCurtain(C, Vec3(-10, 150, 20), Vec3(10, 150, 20))); // round the end
	CHECK_NEAR(Tr::CurtainBind(100.0), 55.0, 1e-9);
	CHECK(Tr::CurtainBind(150.0) == 0.0);
}

TEST_CASE("traps: a frame winds (the telegraph), throws at his lead at 60 m/s, reloads; a broken line lets it down")
{
	Tr::FrameParams P;
	Tr::Frame F;
	F.Pos = Vec3(0, 0, 10);
	Tr::FrameSenses S;
	S.Dragon = Vec3(150, 0, 30);
	S.DragonVel = Vec3(0, 40, 0);
	std::vector<Tr::Shot> Out;
	double T = 0.0;
	while (Out.empty() && T < 10.0) { Tr::StepFrame(F, S, P, 0.1, Out); T += 0.1; }
	REQUIRE(Out.size() == 1u);
	CHECK(T >= P.WindS - 0.05);
	CHECK_NEAR(Out[0].Vel.Length(), 60.0, 1e-6);
	CHECK(Out[0].Vel.Y > 0.0);                 // led toward where he is going
	// the shot meets him
	const Vec3 Meet = S.Dragon + S.DragonVel * Out[0].Tti;
	CHECK(DragonCore::Dist(F.Pos + Out[0].Vel * Out[0].Tti, Meet) < 0.5);
	CHECK(F.S == Tr::FrameState::Loosed);
	Out.clear();
	for (int i = 0; i < 100; ++i) Tr::StepFrame(F, S, P, 0.1, Out);
	CHECK(Out.empty());                        // reloading
	// line of sight broken during the wind-up: let down
	Tr::Frame G;
	G.Pos = Vec3(0, 0, 10);
	Tr::StepFrame(G, S, P, 0.1, Out);
	CHECK(G.S == Tr::FrameState::Winding);
	S.bLos = false;
	for (int i = 0; i < 10; ++i) Tr::StepFrame(G, S, P, 0.1, Out);
	CHECK(G.S == Tr::FrameState::Idle);
	// Bracketing: two nets, the partner offset
	Tr::Frame H;
	H.Pos = Vec3(0, 0, 10);
	S.bLos = true;
	S.bBracketing = true;
	Out.clear();
	for (int i = 0; i < 50 && Out.empty(); ++i) Tr::StepFrame(H, S, P, 0.1, Out);
	CHECK(Out.size() == 2u);
	// a spark jams it
	CHECK(Tr::SparkFrame(H, H.Pos + Vec3(2, 1, 0), P));
	CHECK(H.S == Tr::FrameState::Jammed);
}

TEST_CASE("traps: the lure-ring springs when he comes down inside it; the tether can be cut from the edge")
{
	Tr::Ring R;
	R.Centre = Vec3(0, 0, 0);
	CHECK(Tr::InsideRing(R, Vec3(10, 5, 1), 1.0));
	CHECK(!Tr::InsideRing(R, Vec3(10, 5, 60), 60.0));
	CHECK(!Tr::InsideRing(R, Vec3(60, 0, 1), 1.0));
	CHECK(Tr::AtTether(R, Vec3(0, 36, 0), Vec3(1, 34, 0), 0.5));
	R.bCut = true;
	CHECK(!Tr::InsideRing(R, Vec3(10, 5, 1), 1.0));
}

TEST_CASE("traps: wet hides take a spark; they dry in sun and wind")
{
	Tr::Hide H;
	H.Pos = Vec3(0, 0, 1);
	CHECK(Tr::HideTakesSpark(H, Vec3(1, 1, 1)));
	Tr::DryHide(H, 1.0, 6.0, 4.0);
	CHECK(H.Wet01 < 0.35);
	CHECK(!Tr::HideTakesSpark(H, Vec3(1, 1, 1)));
	Tr::Hide Shade;
	Tr::DryHide(Shade, 0.0, 0.0, 10.0);
	CHECK_NEAR(Shade.Wet01, 1.0, 1e-9);
}

TEST_CASE("traps: the glint shows at dawn and dusk looking toward the low sun, not at noon")
{
	const double SunYaw = 0.0;   // the sun in the east (+X)
	CHECK(Tr::GlintAt(Vec3(100, 0, 0), Vec3(0, 0, 50), 4.0, SunYaw) > 0.8);
	CHECK(Tr::GlintAt(Vec3(100, 0, 0), Vec3(0, 0, 50), 40.0, SunYaw) == 0.0);
	CHECK(Tr::GlintAt(Vec3(-100, 0, 0), Vec3(0, 0, 50), 4.0, SunYaw) < 0.5);
}

TEST_CASE("traps: Bracketing's pair - the partner's net aims 12 m to the side of his course, and both shots say where they aim (Pass 2)")
{
	Tr::Frame F;
	F.Pos = Vec3(0, 0, 2);
	Tr::FrameSenses S;
	S.Dragon = Vec3(150, 0, 20);
	S.DragonVel = Vec3(0, 20, 0);
	S.bBracketing = true;
	Tr::FrameParams P;
	std::vector<Tr::Shot> Out;
	for (int i = 0; i < 60 && Out.empty(); ++i) Tr::StepFrame(F, S, P, 0.1, Out);
	CHECK(Out.size() == 2);
	if (Out.size() == 2)
	{
		CHECK(!Out[0].bPartner);
		CHECK(Out[1].bPartner);
		CHECK_NEAR(Out[0].Target.X, 150.0, 1e-9);                               // at him
		const double Off = std::sqrt((Out[1].Target.X - 150.0) * (Out[1].Target.X - 150.0) + (Out[1].Target.Y) * (Out[1].Target.Y));
		CHECK_NEAR(Off, P.LeadOffsetM, 1e-6);                                    // the partner's: 12 m aside
		CHECK_NEAR(Out[1].Target.Y, 0.0, 1e-6);                                  // across his course (he flies along +Y)
		// the game re-leads the partner's shot from the partner frame at Target: still a 60 m/s throw
		double Tti = 0.0;
		const Vec3 V = Tr::Lead(Vec3(-40, 0, 2), Out[1].Target, S.DragonVel, P.NetSpeed, &Tti);
		CHECK_NEAR(V.Length(), P.NetSpeed, 1e-6);
		CHECK(Tti > 0.0);
	}
}
