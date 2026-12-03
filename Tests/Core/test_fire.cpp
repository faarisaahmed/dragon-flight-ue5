// DragonCore::Fire (DragonFireCore.h): Mýrey's heather fire on its 64 m grid, and DragonCore::Rescue (DragonRescueCore.h):
// Kolbeinn in the surf under Fuglabjarg.

#include "dtest.h"
#include "Core/DragonFireCore.h"
#include "Core/DragonRescueCore.h"

#include <cmath>
#include <vector>

using DragonCore::Vec3;
namespace Fi = DragonCore::Fire;
namespace Re = DragonCore::Rescue;

namespace
{
	// 15 x 15 cells of dry heather, origin at (0, 0): the middle cell is (7, 7), its centre (480, 480)
	Fi::Grid Heath(double Fuel = 1.0, double Wet = 0.0)
	{
		Fi::Grid G;
		G.Init(0.0, 0.0, 15, 15);
		for (int y = 0; y < 15; ++y)
			for (int x = 0; x < 15; ++x) G.SetCell(x, y, Fuel, Wet);
		return G;
	}
	double Mid() { return 7.5 * 64.0; }
	int Touched(const Fi::Grid& G, int X0, int X1)
	{
		int N = 0;
		for (int i = 0; i < G.Num(); ++i)
		{
			const int x = i % G.GetNx();
			if (x >= X0 && x <= X1 && G.At(i).S != Fi::CellState::Unburnt) ++N;
		}
		return N;
	}
	void Run(Fi::Grid& G, const Fi::Env& E, double Seconds, double Dt, std::vector<Fi::Event>* Ev = nullptr)
	{
		for (double t = 0.0; t < Seconds; t += Dt) G.Tick(Dt, E, Ev);
	}
}

TEST_CASE("fire: a tar-brand in dry heather spreads, faster downwind than up")
{
	Fi::Grid G = Heath();
	REQUIRE(G.Ignite(Mid(), Mid()));
	Fi::Env E;
	E.WindX = 8.0;   // blowing east
	Run(G, E, 150.0, 0.1);
	const int East = Touched(G, 8, 14), West = Touched(G, 0, 6);
	CHECK_MSG(East > West * 2, "east " + std::to_string(East) + " west " + std::to_string(West));
	CHECK(G.CountBurning() > 3);
}

TEST_CASE("fire: with no wind it spreads evenly")
{
	Fi::Grid G = Heath();
	REQUIRE(G.Ignite(Mid(), Mid()));
	Run(G, Fi::Env(), 200.0, 0.1);
	CHECK_EQ(Touched(G, 8, 14), Touched(G, 0, 6));
	CHECK(Touched(G, 8, 14) >= 3);
}

TEST_CASE("fire: a wet strip (the bog) stops it")
{
	Fi::Grid G = Heath();
	for (int y = 0; y < 15; ++y) G.SetCell(10, y, 0.25, 0.9);
	REQUIRE(G.Ignite(Mid(), Mid()));
	Fi::Env E;
	E.WindX = 10.0;
	Run(G, E, 600.0, 0.2);
	CHECK(Touched(G, 10, 14) == 0);
	CHECK(Touched(G, 8, 9) > 0);
}

TEST_CASE("fire: a wet cell does not catch from a brand")
{
	Fi::Grid G = Heath(1.0, 0.8);
	CHECK(!G.Ignite(Mid(), Mid()));
	Fi::Grid R;
	R.Init(0, 0, 3, 3);   // all rock: no fuel
	CHECK(!R.Ignite(100.0, 100.0));
}

TEST_CASE("fire: dousing puts a cell out and leaves its heather (wet) to catch again only when dry")
{
	Fi::Grid G = Heath();
	REQUIRE(G.Ignite(Mid(), Mid()));
	Run(G, Fi::Env(), 10.0, 0.1);
	REQUIRE(G.CountBurning() == 1);
	std::vector<Fi::Event> Ev;
	G.Douse(Mid(), Mid(), 10.0, 0.6, &Ev);
	CHECK(G.IsOut());
	CHECK(G.GetPutOutCount() == 1);
	bool bPutOut = false;
	for (const Fi::Event& X : Ev) bPutOut |= X.What == Fi::Event::Kind::PutOut;
	CHECK(bPutOut);
	int Ix, Iy;
	REQUIRE(G.CellAt(Mid(), Mid(), Ix, Iy));
	const Fi::Cell& C = G.At(G.Index(Ix, Iy));
	CHECK(C.S == Fi::CellState::Unburnt && C.Fuel > 0.5 && C.Wet > 0.55);
	CHECK(!G.Ignite(Mid(), Mid()));   // too wet now
}

TEST_CASE("fire: downwash smothers a small fire in a few seconds; a passing gust does not")
{
	Fi::Grid G = Heath();
	REQUIRE(G.Ignite(Mid(), Mid()));
	Run(G, Fi::Env(), 12.0, 0.1);
	REQUIRE(G.CountBurning() == 1);
	G.Smother(Mid(), Mid(), 18.0, 1.0, 0.3);
	CHECK(!G.IsOut());
	double t = 0.0;
	while (!G.IsOut() && t < 30.0) { G.Smother(Mid(), Mid(), 18.0, 1.0, 0.1); G.Tick(0.1, Fi::Env()); t += 0.1; }
	CHECK(G.IsOut());
	CHECK_MSG(t < 8.0, "took " + std::to_string(t) + " s");
}

TEST_CASE("fire: left alone on a patch it burns out")
{
	Fi::Grid G;
	G.Init(0, 0, 9, 9);
	for (int y = 3; y <= 5; ++y)
		for (int x = 3; x <= 5; ++x) G.SetCell(x, y, 1.0, 0.0);
	REQUIRE(G.Ignite(4.5 * 64.0, 4.5 * 64.0));
	std::vector<Fi::Event> Ev;
	Run(G, Fi::Env(), 1200.0, 0.5, &Ev);
	CHECK(G.IsOut());
	CHECK(G.CountBurnt() == 9);
	int Out = 0;
	for (const Fi::Event& X : Ev) Out += X.What == Fi::Event::Kind::BurntOut ? 1 : 0;
	CHECK(Out == 9);
}

TEST_CASE("fire: the watched cell (the turf roofs) reports Reached once")
{
	Fi::Grid G = Heath();
	G.Watch(Mid() + 3 * 64.0, Mid());
	REQUIRE(G.Ignite(Mid(), Mid()));
	Fi::Env E;
	E.WindX = 9.0;
	std::vector<Fi::Event> Ev;
	Run(G, E, 400.0, 0.2, &Ev);
	CHECK(G.WatchedReached());
	int N = 0;
	for (const Fi::Event& X : Ev) N += X.What == Fi::Event::Kind::Reached ? 1 : 0;
	CHECK(N == 1);
}

TEST_CASE("fire: rain soaks it down")
{
	Fi::Grid G = Heath();
	REQUIRE(G.Ignite(Mid(), Mid()));
	Run(G, Fi::Env(), 30.0, 0.1);
	Fi::Env E;
	E.Rain01 = 1.0;
	Run(G, E, 300.0, 0.25);
	CHECK(G.IsOut());
}

TEST_CASE("fire: a third of a second a frame burns like 60 fps, and nonsense input is ignored")
{
	Fi::Grid A = Heath(), B = Heath();
	REQUIRE(A.Ignite(Mid(), Mid()));
	REQUIRE(B.Ignite(Mid(), Mid()));
	Fi::Env E;
	E.WindX = 6.0;
	E.WindY = -3.0;
	Run(A, E, 180.0, 1.0 / 60.0);
	Run(B, E, 180.0, 1.0 / 3.0);
	const int Ta = Touched(A, 0, 14), Tb = Touched(B, 0, 14);
	CHECK_MSG(std::abs(Ta - Tb) <= 2, std::to_string(Ta) + " vs " + std::to_string(Tb));
	B.Tick(std::nan(""), E);
	B.Douse(std::nan(""), 0.0, 10.0, 1.0);
	B.Smother(0.0, 0.0, 10.0, 1.0, std::nan(""));
	Fi::Env Bad;
	Bad.WindX = std::nan("");
	B.Tick(0.5, Bad);
	for (int i = 0; i < B.Num(); ++i) CHECK(std::isfinite(B.At(i).Flame) && std::isfinite(B.At(i).Fuel) && std::isfinite(B.At(i).Heat));
}

// --- Kolbeinn in the surf ---------------------------------------------------------------------------------------------

namespace
{
	Re::Swimmer Fallen(double Z = 40.0)
	{
		Re::Swimmer S;
		S.Hang(Vec3(100.0, 0.0, Z));
		S.Part(0.0);
		Re::Dragon Far;
		Far.Pos = Vec3(1000, 1000, 200);
		for (int i = 0; i < 100 && S.GetPhase() == Re::Phase::Falling; ++i) S.Tick(0.1, Far, Vec3(0, 0, 0));
		return S;
	}
}

TEST_CASE("rescue: the rope parts and he drops into the surf, at any frame rate")
{
	Re::Swimmer A = Fallen(40.0);
	CHECK(A.GetPhase() == Re::Phase::InSurf);
	CHECK_NEAR(A.GetPos().Z, 0.0, 1e-9);
	Re::Swimmer B;
	B.Hang(Vec3(100.0, 0.0, 40.0));
	B.Part(0.0);
	Re::Dragon Far;
	Far.Pos = Vec3(1000, 1000, 200);
	B.Tick(0.34, Far, Vec3());
	B.Tick(0.34, Far, Vec3());
	B.Tick(2.5, Far, Vec3());
	CHECK(B.GetPhase() == Re::Phase::InSurf);
	CHECK(std::isfinite(B.GetPos().X) && B.GetPos().Z == 0.0);
}

TEST_CASE("rescue: left, his crew haul him out when the window closes (he lives)")
{
	Re::Swimmer S = Fallen();
	Re::Dragon Far;
	Far.Pos = Vec3(1000, 1000, 200);
	Re::Params P;
	for (double t = 0.0; t < P.SurfWindowS + 1.0; t += 0.25) S.Tick(0.25, Far, Vec3(0, 0, 0));
	CHECK(S.GetPhase() == Re::Phase::Hauled);
	CHECK(S.GetHow() == Re::How::Left);
	CHECK(S.GetPos().X < 100.0);   // the swell carried him toward the cliff foot
}

TEST_CASE("rescue: hover over him with the trailing rope: saved by hover; drifting off loses the hold")
{
	Re::Swimmer S = Fallen();
	Re::Dragon D;
	D.Pos = S.GetPos() + Vec3(2.0, 1.0, 8.0);
	D.AglM = 8.0;
	D.SpeedMS = 2.0;
	for (int i = 0; i < 20; ++i) S.Tick(0.2, D, Vec3());
	CHECK(S.GetPhase() == Re::Phase::Held);
	D.Pos = D.Pos + Vec3(40.0, 0.0, 0.0);
	for (int i = 0; i < 4; ++i) S.Tick(0.5, D, Vec3());
	CHECK(S.GetHold01() < 0.5);
	D.Pos = S.GetPos() + Vec3(1.0, 0.0, 8.0);
	for (int i = 0; i < 60 && !S.IsDone(); ++i) { D.Pos = S.GetPos() + Vec3(1.0, 0.0, 8.0); S.Tick(0.2, D, Vec3()); }
	CHECK(S.GetPhase() == Re::Phase::Saved);
	CHECK(S.GetHow() == Re::How::Hover);
}

TEST_CASE("rescue: pluck him low and close, carry him, set him down: saved by pluck; too high or too fast does not pluck")
{
	Re::Swimmer S = Fallen();
	Re::Dragon D;
	D.Pos = S.GetPos() + Vec3(1.0, 0.0, 12.0);
	D.AglM = 12.0;
	D.SpeedMS = 10.0;
	S.Tick(0.1, D, Vec3());
	CHECK(S.GetPhase() != Re::Phase::Carried);
	D.AglM = 3.0;
	D.SpeedMS = 30.0;
	S.Tick(0.1, D, Vec3());
	CHECK(S.GetPhase() != Re::Phase::Carried);
	D.SpeedMS = 12.0;
	D.bCanGrab = false;
	S.Tick(0.1, D, Vec3());
	CHECK(S.GetPhase() != Re::Phase::Carried);
	D.bCanGrab = true;
	CHECK(S.Tick(0.1, D, Vec3()));
	CHECK(S.GetPhase() == Re::Phase::Carried);
	S.CarriedAt(Vec3(50, 50, 30));
	S.SetDown();
	CHECK(S.GetPhase() == Re::Phase::Saved);
	CHECK(S.GetHow() == Re::How::Pluck);
	CHECK(Re::KolbeinnKg > 90.0 && Re::KolbeinnKg <= 155.0);   // the short-lift band
}
