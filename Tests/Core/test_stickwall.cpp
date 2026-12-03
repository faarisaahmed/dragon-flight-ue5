// DragonCore::Hunt::Wall (DragonStickWallCore.h): Island Heat, the stick-wall, doctrines, Reach, the free-roam caps.

#include "dtest.h"
#include "Core/DragonStickWallCore.h"

#include <cmath>
#include <string>
#include <vector>

using DragonCore::Vec3;
namespace W = DragonCore::Hunt::Wall;

namespace
{
	const std::string Lundr = "isle_lundr";
	const std::string Vardey = "isle_vardey";

	/** N witnessed night sightings on Lundr, one an hour from T0 (hours), play clock 120 s apart. */
	double NightSightings(W::StickWall& Wall, int N, double T0)
	{
		double T = T0;
		for (int i = 0; i < N; ++i, T += 1.0)
			Wall.Record(W::Sign::Sighting, T, 1000.0 + 120.0 * i, Vec3(4230.0 + i * 30.0, 6962.0, 0.0), 40.0, Lundr, true, true);
		return T;
	}

	int Count(const std::vector<W::Event>& E, W::Event::Kind K, W::Doctrine D)
	{
		int N = 0;
		for (const W::Event& X : E) if (X.What == K && X.Doc == D) ++N;
		return N;
	}
}

TEST_CASE("wall: Heat events add with their rate limits, clamp at 5 and decay unseen")
{
	W::StickWall Wall;
	Wall.AddHeat(Lundr, W::HeatEvent::Glimpse, 0.0);
	Wall.AddHeat(Lundr, W::HeatEvent::Glimpse, 30.0);   // within 60 s: ignored
	CHECK_NEAR(Wall.GetHeat(Lundr), 0.3, 1e-9);
	Wall.AddHeat(Lundr, W::HeatEvent::Glimpse, 61.0);
	CHECK_NEAR(Wall.GetHeat(Lundr), 0.6, 1e-9);
	for (int i = 0; i < 5; ++i) Wall.AddHeat(Lundr, W::HeatEvent::GearDestroyed, 100.0 + i);   // <= 1.2 a minute
	CHECK_NEAR(Wall.GetHeat(Lundr), 1.8, 1e-9);
	for (int i = 0; i < 4; ++i) Wall.AddHeat(Lundr, W::HeatEvent::Escaped, 200.0);
	CHECK_NEAR(Wall.GetHeat(Lundr), 5.0, 1e-9);
	CHECK_EQ(Wall.HeatTier(Lundr), 5);
	// decay: he is on Varðey, by day: -0.35 an hour
	Wall.Tick(100.0, Vardey, false);
	Wall.Tick(104.0, Vardey, false);
	CHECK_NEAR(Wall.GetHeat(Lundr), 5.0 - 1.4, 1e-9);
	// at night elsewhere it cools twice as fast; a huge jump (a long sleep) stays bounded at 0
	Wall.Tick(106.0, Vardey, true);
	CHECK_NEAR(Wall.GetHeat(Lundr), 3.6 - 1.4, 1e-9);
	Wall.Tick(400.0, Vardey, true);
	CHECK_NEAR(Wall.GetHeat(Lundr), 0.0, 1e-12);
	Wall.AddHeat(Lundr, W::HeatEvent::Goodwill, 500.0);
	CHECK_NEAR(Wall.GetHeat(Lundr), 0.0, 1e-12);   // floor 0
}

TEST_CASE("wall: unwitnessed signs cut no sticks and teach the habit map nothing")
{
	W::StickWall Wall;
	Wall.Record(W::Sign::Sleeping, 10.0, 0.0, Vec3(100.0, 100.0, 0.0), 0.0, Vardey, true, false);
	CHECK_EQ((int)Wall.GetSticks().size(), 0);
	int I = 0, J = 0;
	REQUIRE(W::StickWall::HabitCellOf(100.0, 100.0, I, J));
	CHECK_NEAR(Wall.Habit(I, J), 0.0, 1e-12);
	Wall.Record(W::Sign::Sleeping, 10.0, 0.0, Vec3(100.0, 100.0, 0.0), 0.0, Vardey, true, true);
	CHECK_EQ((int)Wall.GetSticks().size(), 1);
	CHECK_NEAR(Wall.Habit(I, J), 3.0, 1e-6);
	std::vector<int> Top;
	Wall.TopHabitCells(3, Top);
	REQUIRE(Top.size() == 1);
	CHECK_EQ(Top[0], J * W::HabitRes + I);
	// 10 % a game day (whole days)
	Wall.Tick(10.0, Vardey, false);
	Wall.Tick(10.0 + 48.0, Vardey, false);
	CHECK_NEAR(Wall.Habit(I, J), 3.0 * 0.81, 1e-4);
	// the same kind of sighting twice inside 90 s on one island is one stick
	Wall.Record(W::Sign::Sighting, 60.0, 500.0, Vec3(0.0, 0.0, 0.0), 30.0, Vardey, false, true);
	Wall.Record(W::Sign::Sighting, 60.0, 550.0, Vec3(0.0, 0.0, 0.0), 30.0, Vardey, false, true);
	CHECK_EQ((int)Wall.GetSticks().size(), 2);
}

TEST_CASE("wall: Lantern Season crosses at six night sticks and arrives exactly two game days later")
{
	W::StickWall Wall;
	Wall.SetStoryReach(1);
	Wall.Tick(72.0, Lundr, true);
	const double TEnd = NightSightings(Wall, 6, 72.0);
	CHECK_NEAR(Wall.Read().NightFrac, 1.0, 1e-12);
	Wall.Tick(TEnd, Lundr, true);
	const W::DoctrineState& S = Wall.GetDoctrine(W::Doctrine::LanternSeason);
	REQUIRE(S.bUnlocked);
	CHECK_NEAR(S.ThresholdT, TEnd, 1e-9);
	CHECK_NEAR(S.ArriveT, TEnd + 48.0, 1e-9);
	CHECK(!S.bArrived);
	std::vector<W::Event> E = Wall.TakeEvents();
	CHECK_EQ(Count(E, W::Event::Kind::Threshold, W::Doctrine::LanternSeason), 1);
	// one game hour short: not yet; on the hour: arrived (once)
	Wall.Tick(TEnd + 47.0, Lundr, false);
	CHECK(!Wall.Arrived(W::Doctrine::LanternSeason));
	Wall.Tick(TEnd + 48.0, Lundr, false);
	CHECK(Wall.Arrived(W::Doctrine::LanternSeason));
	Wall.Tick(TEnd + 60.0, Lundr, false);
	E = Wall.TakeEvents();
	CHECK_EQ(Count(E, W::Event::Kind::Arrived, W::Doctrine::LanternSeason), 1);
	// daytime sticks: no Lantern Season
	W::StickWall Day;
	Day.SetStoryReach(1);
	for (int i = 0; i < 8; ++i) Day.Record(W::Sign::Sighting, 12.0 + i, 100.0 * i, Vec3(0.0, 0.0, 0.0), 20.0, Lundr, false, true);
	Day.Tick(30.0, Lundr, false);
	CHECK(!Day.GetDoctrine(W::Doctrine::LanternSeason).bUnlocked);
}

TEST_CASE("wall: no doctrine before Reach 1; Relentless lowers the bar")
{
	W::StickWall Wall;
	NightSightings(Wall, 8, 10.0);
	Wall.Tick(30.0, Lundr, true);
	CHECK(!Wall.GetDoctrine(W::Doctrine::LanternSeason).bUnlocked);
	Wall.SetStoryReach(1);
	Wall.Tick(31.0, Lundr, true);
	CHECK(Wall.GetDoctrine(W::Doctrine::LanternSeason).bUnlocked);

	W::StickWall Hard;
	Hard.P = W::ParamsFor(DragonCore::Hunt::Difficulty::Relentless);
	Hard.SetStoryReach(1);
	NightSightings(Hard, 4, 10.0);   // 6 x 0.6 = 3.6 -> 4
	Hard.Tick(20.0, Lundr, true);
	CHECK(Hard.GetDoctrine(W::Doctrine::LanternSeason).bUnlocked);
	W::StickWall Soft;
	Soft.P = W::ParamsFor(DragonCore::Hunt::Difficulty::Gentle);
	Soft.SetStoryReach(1);
	NightSightings(Soft, 6, 10.0);   // 6 x 1.5 = 9 needed
	Soft.Tick(20.0, Lundr, true);
	CHECK(!Soft.GetDoctrine(W::Doctrine::LanternSeason).bUnlocked);
}

TEST_CASE("wall: Bracketing, Hides and Straw, Curtains and Lures and Silver from their habits")
{
	W::StickWall Wall;
	Wall.SetStoryReach(1);
	Wall.Tick(0.0, Lundr, false);
	for (int i = 0; i < 5; ++i) Wall.Record(W::Sign::Roll, 1.0 + i, 10.0 + i, Vec3(0.0, 0.0, 0.0), 30.0, Lundr, false, true);
	for (int i = 0; i < 10; ++i) Wall.Record(W::Sign::Spark, 2.0 + i, 1000.0 + 100.0 * i, Vec3(0.0, 0.0, 0.0), 30.0, Lundr, false, true);
	for (int i = 0; i < 8; ++i) Wall.Record(W::Sign::LowPass, 3.0 + i, 5000.0 + 100.0 * i, Vec3(100.0, 100.0 + i * 50.0, 0.0), 30.0, Lundr, false, true);
	Wall.Tick(20.0, Lundr, false);
	CHECK(Wall.GetDoctrine(W::Doctrine::Bracketing).bUnlocked);
	CHECK(Wall.GetDoctrine(W::Doctrine::HidesAndStraw).bUnlocked);
	CHECK(Wall.GetDoctrine(W::Doctrine::Curtains).bUnlocked);
	CHECK(!Wall.GetDoctrine(W::Doctrine::LuresAndSilver).bUnlocked);
	// three days unseen after they know him: Lures and Silver
	Wall.Tick(20.0 + 72.5, Vardey, false);
	CHECK(Wall.GetDoctrine(W::Doctrine::LuresAndSilver).bUnlocked);
}

TEST_CASE("wall: Dawn Raid is held until after Ch VIII, then arrives two days from the release")
{
	W::StickWall Wall;
	Wall.SetStoryReach(1);
	Wall.Tick(0.0, Lundr, false);
	for (int i = 0; i < 4; ++i) Wall.Record(W::Sign::Sleeping, 1.0 + 24.0 * i, 0.0, Vec3(500.0, 500.0, 0.0), 0.0, Lundr, true, true);
	Wall.Tick(100.0, Lundr, false);
	const W::DoctrineState& S = Wall.GetDoctrine(W::Doctrine::DawnRaid);
	CHECK(S.bUnlocked);
	CHECK(S.bHeld);
	Wall.Tick(400.0, Lundr, false);
	CHECK(!Wall.Arrived(W::Doctrine::DawnRaid));
	Wall.SetDawnRaidUnlocked(true);
	CHECK_NEAR(Wall.GetDoctrine(W::Doctrine::DawnRaid).ArriveT, 448.0, 1e-9);
	Wall.Tick(447.0, Lundr, false);
	CHECK(!Wall.Arrived(W::Doctrine::DawnRaid));
	Wall.Tick(448.0, Lundr, false);
	CHECK(Wall.Arrived(W::Doctrine::DawnRaid));
}

TEST_CASE("wall: Reach per island, and the save round-trips")
{
	W::StickWall Wall;
	CHECK_EQ(Wall.ReachAt(Lundr), 0);
	Wall.SetStoryReach(1);
	Wall.MarkPresence(Lundr);
	CHECK_EQ(Wall.ReachAt(Lundr), 1);
	CHECK_EQ(Wall.ReachAt(Vardey), 0);
	Wall.AddHeat(Vardey, W::HeatEvent::Sighted, 0.0);
	CHECK_EQ(Wall.ReachAt(Vardey), 1);
	Wall.Tick(80.0, Lundr, true);
	NightSightings(Wall, 7, 80.0);
	Wall.Record(W::Sign::Sleeping, 90.0, 9000.0, Vec3(-200.0, 300.0, 0.0), 0.0, Vardey, true, true);
	Wall.Tick(95.0, Lundr, true);
	REQUIRE(Wall.GetDoctrine(W::Doctrine::LanternSeason).bUnlocked);

	const DragonCore::Json J = Wall.ToJson();
	DragonCore::Json Re;
	REQUIRE(DragonCore::Json::Parse(J.Dump(), Re));
	W::StickWall Back;
	std::string Err;
	REQUIRE(W::StickWall::FromJson(Re, Back, &Err));
	CHECK(Back.SameState(Wall));
	CHECK_EQ(Back.Read().Sticks, Wall.Read().Sticks);
	CHECK_EQ(Back.ReachAt(Lundr), 1);
	// {} is a fresh wall; a wrong type is an error, not a silent default
	W::StickWall Fresh;
	REQUIRE(W::StickWall::FromJson(DragonCore::Json::MakeObject(), Fresh, &Err));
	CHECK(Fresh.SameState(W::StickWall()));
	DragonCore::Json Bad;
	REQUIRE(DragonCore::Json::Parse(R"({"heat":{"isle_lundr":"hot"}})", Bad));
	CHECK(!W::StickWall::FromJson(Bad, Fresh, &Err));
	DragonCore::Json BadDoc;
	REQUIRE(DragonCore::Json::Parse(R"({"doctrines":{"dragons_everywhere":{}}})", BadDoc));
	CHECK(!W::StickWall::FromJson(BadDoc, Fresh, &Err));
}

TEST_CASE("wall: the free-roam caps hold in order, and a party launches only when all are clear")
{
	const W::Params P = W::ParamsFor(DragonCore::Hunt::Difficulty::Watchful);
	W::FreeRoamInput In;
	In.Reach = 1; In.Heat = 3.2; In.Hour = 14.0; In.FreshSpoorAgeH = 0.1; In.FreshSpoorDistM = 600.0;
	W::FreeRoamDecision D = W::PlanFreeRoam(In, P);
	CHECK(D.bLaunch);
	CHECK_EQ(D.NetMen, 0);           // Reach 1: a handler and his dogs, a chase, never a capture
	CHECK_EQ(D.Hounds, 2);
	auto Why = [&](W::FreeRoamInput X) { return std::string(W::PlanFreeRoam(X, P).Why); };
	{ W::FreeRoamInput X = In; X.Reach = 0; CHECK_EQ_STR(Why(X), "reach"); }
	{ W::FreeRoamInput X = In; X.bStoryOwnsMoment = true; CHECK_EQ_STR(Why(X), "story"); }
	{ W::FreeRoamInput X = In; X.bPartyOut = true; CHECK_EQ_STR(Why(X), "party_out"); }
	{ W::FreeRoamInput X = In; X.bAtLair = true; CHECK_EQ_STR(Why(X), "sanctuary"); X.bDawnRaid = true; CHECK_EQ_STR(Why(X), "launch"); }
	{ W::FreeRoamInput X = In; X.Hour = 23.5; CHECK_EQ_STR(Why(X), "night"); X.bLanternSeason = true; CHECK_EQ_STR(Why(X), "launch"); }
	{ W::FreeRoamInput X = In; X.SinceEscapeS = 300.0; CHECK_EQ_STR(Why(X), "escape_grace"); }
	{ W::FreeRoamInput X = In; X.SinceLastPartyS = 500.0; CHECK_EQ_STR(Why(X), "cooldown"); }
	{ W::FreeRoamInput X = In; X.Heat = 2.9; CHECK_EQ_STR(Why(X), "heat"); }
	{ W::FreeRoamInput X = In; X.FreshSpoorAgeH = 2.0; CHECK_EQ_STR(Why(X), "no_trail"); }
	// difficulty: Relentless hunts at Heat 2.5 and sooner; Gentle waits longer and hotter
	const W::Params Hard = W::ParamsFor(DragonCore::Hunt::Difficulty::Relentless);
	W::FreeRoamInput X = In; X.Heat = 2.6; X.SinceLastPartyS = 450.0;
	CHECK(W::PlanFreeRoam(X, Hard).bLaunch);
	const W::Params Soft = W::ParamsFor(DragonCore::Hunt::Difficulty::Gentle);
	CHECK(!W::PlanFreeRoam(In, Soft).bLaunch);
}

TEST_CASE("wall: M6b false sign: fouled sticks move the clusters but teach no doctrine; saved and restored")
{
	W::StickWall Wl;
	Wl.SetStoryReach(1);
	const DragonCore::Vec3 Beach(-9000.0, 4000.0, 0.0);
	for (int k = 0; k < 12; ++k) Wl.RecordFalse(W::Sign::Sighting, 30.0 + k, Beach, 20.0, "isle_saetrey", true);
	Wl.RecordFalse(W::Sign::Sleeping, 50.0, Beach, 0.0, "isle_saetrey", true);
	CHECK(Wl.Read().Sticks == 0);
	CHECK(Wl.Read().Fouled == 13);
	int I = 0, J = 0;
	REQUIRE(W::StickWall::HabitCellOf(Beach.X, Beach.Y, I, J));
	CHECK(Wl.Habit(I, J) > 3.0f);
	std::vector<int> Top;
	Wl.TopHabitCells(3, Top);
	REQUIRE(!Top.empty());
	CHECK(Top[0] == J * W::HabitRes + I);   // the crews would row to the empty beach
	Wl.Tick(60.0, "isle_vardey", true);
	CHECK(!Wl.GetDoctrine(W::Doctrine::LanternSeason).bUnlocked);   // twelve false night sightings teach nothing
	W::StickWall B;
	std::string Err;
	REQUIRE_MSG(W::StickWall::FromJson(Wl.ToJson(), B, &Err), Err);
	CHECK(B.Read().Fouled == 13);
	CHECK(B.SameState(Wl));
}
