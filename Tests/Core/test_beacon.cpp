// DragonCore::Hunt::Beacon (DragonBeaconCore.h): the relay Hestr -> Steðji -> Varpa -> Ketill, and outrunning it.

#include "dtest.h"
#include "Core/DragonBeaconCore.h"

#include <vector>

using DragonCore::Vec3;
namespace Be = DragonCore::Hunt::Beacon;

namespace
{
	Be::Relay Chain()
	{
		std::vector<Be::Post> P(4);
		P[0].Id = "beacon_hestr"; P[0].Pos = Vec3(-1323, 8072, 50);
		P[1].Id = "beacon_stedji"; P[1].Pos = Vec3(9932, 9102, 55);
		P[2].Id = "beacon_varpa"; P[2].Pos = Vec3(11997, 10436, 75);
		P[3].Id = "beacon_ketill"; P[3].Pos = Vec3(13230, 16880, 230); P[3].bEnd = true; P[3].bOwl = true;
		P[0].Next = { 1 }; P[1].Next = { 0, 2 }; P[2].Next = { 1, 3 }; P[3].Next = { 2 };
		Be::Relay R;
		R.SetPosts(P, 11);
		return R;
	}

	int Run(Be::Relay& R, Be::Env E, const Be::Params& P, double Seconds, double Dt, std::vector<Be::Event>* All = nullptr, int StopAtEnd = 1)
	{
		std::vector<Be::Event> Ev;
		int Ended = 0;
		for (double t = 0.0; t < Seconds; t += Dt)
		{
			Ev.clear();
			R.Tick(Dt, E, P, Ev);
			for (const Be::Event& X : Ev)
			{
				if (All) All->push_back(X);
				if (X.What == Be::Event::Kind::ReachedEnd) ++Ended;
			}
			if (StopAtEnd && Ended) break;
		}
		return Ended;
	}
}

TEST_CASE("beacon: a sighting at Hestr walks the fire to Ketill post by post")
{
	Be::Relay R = Chain();
	Be::Params P;
	Be::Env E;
	E.Dragon = Vec3(0, 0, 500);
	REQUIRE(R.Ignite(0, "sighted"));
	std::vector<Be::Event> All;
	CHECK(Run(R, E, P, 600.0, 0.5, &All) == 1);
	CHECK(R.EndLit());
	CHECK(R.CountIn(Be::State::Lit) == 4);
	// in order: Hestr, Steðji, Varpa, Ketill
	std::vector<int> LitOrder;
	for (const Be::Event& X : All) if (X.What == Be::Event::Kind::Lit) LitOrder.push_back(X.PostIndex);
	REQUIRE(LitOrder.size() == 4u);
	CHECK(LitOrder[0] == 0 && LitOrder[1] == 1 && LitOrder[2] == 2 && LitOrder[3] == 3);
}

TEST_CASE("beacon: he outruns the relay to Varpa and douses it wet: the chain stops there")
{
	Be::Relay R = Chain();
	Be::Params P;
	Be::Env E;
	E.Dragon = Vec3(0, 0, 500);
	R.Ignite(0, "sighted");
	// he flies for Varpa while Hestr catches and Steðji's keeper looks
	Run(R, E, P, 20.0, 0.5, nullptr, 0);
	E.Dragon = R.GetPost(2).Pos + Vec3(3, 2, 8);
	E.DragonAglM = 8.0;
	E.DragonSpeed = 4.0;
	E.DragonWet01 = 0.2;                      // dry: nothing
	Run(R, E, P, 4.0, 0.25, nullptr, 0);
	CHECK(R.GetState(2).S != Be::State::Doused);
	E.DragonWet01 = 0.9;                      // a skim first
	Run(R, E, P, 2.5, 0.25, nullptr, 0);
	CHECK(R.GetState(2).S == Be::State::Doused);
	E.Dragon = Vec3(0, 0, 900);
	E.DragonAglM = 900.0;
	CHECK(Run(R, E, P, 900.0, 0.5) == 0);
	CHECK(!R.EndLit());
	CHECK(R.GetState(3).S == Be::State::Cold);
}

TEST_CASE("beacon: at night the keepers are slow, in fog they may miss it; a spark lights a cold pyre")
{
	Be::Relay A = Chain(), B = Chain();
	Be::Params P;
	Be::Env Day, Night;
	Day.Dragon = Night.Dragon = Vec3(0, 0, 900);
	Night.bNight = true;
	A.Ignite(0, "x"); B.Ignite(0, "x");
	double TA = 0.0, TB = 0.0;
	std::vector<Be::Event> Ev;
	for (double t = 0.0; t < 2000.0 && !A.EndLit(); t += 0.5) { Ev.clear(); A.Tick(0.5, Day, P, Ev); TA = t; }
	for (double t = 0.0; t < 4000.0 && !B.EndLit(); t += 0.5) { Ev.clear(); B.Tick(0.5, Night, P, Ev); TB = t; }
	CHECK(A.EndLit() && B.EndLit());
	CHECK(TB > TA * 1.5);
	Be::Relay C = Chain();
	C.SparkAt(C.GetPost(1).Pos + Vec3(2, 0, 1));
	Ev.clear();
	C.Tick(0.1, Day, P, Ev);
	CHECK(C.GetState(1).S == Be::State::Catching);
	// deterministic for a seed
	Be::Relay D1 = Chain(), D2 = Chain();
	D1.Ignite(0, "x"); D2.Ignite(0, "x");
	Be::Env Fog; Fog.Visibility01 = 0.2; Fog.Dragon = Vec3(0, 0, 900);
	for (int i = 0; i < 2000; ++i) { Ev.clear(); D1.Tick(0.5, Fog, P, Ev); Ev.clear(); D2.Tick(0.5, Fog, P, Ev); }
	for (int i = 0; i < 4; ++i) CHECK(D1.GetState(i).S == D2.GetState(i).S);
}

TEST_CASE("beacon: Connect joins posts within range whose line is clear")
{
	std::vector<Be::Post> P(3);
	P[0].Pos = Vec3(0, 0, 50); P[1].Pos = Vec3(8000, 0, 50); P[2].Pos = Vec3(20000, 0, 50);
	Be::Connect(P, 9000.0, [](const Vec3&, const Vec3&) { return true; });
	CHECK(P[0].Next.size() == 1u && P[1].Next.size() == 1u && P[2].Next.empty());
	Be::Connect(P, 9000.0, [](const Vec3&, const Vec3&) { return false; });
	CHECK(P[0].Next.empty());
}
