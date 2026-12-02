// M4b: Gestr as an animal, second half (Docs/Design/IMPL_M4.md §11): approach gently, the flocks, the lairs and the
// Hoard, perch and perch-and-listen, the ground verbs (climb, carry comfort, shake spray, wing-drag evidence).

#include "dtest.h"
#include "Core/DragonApproachCore.h"
#include "Core/DragonFlockCore.h"
#include "Core/DragonGroundCore.h"
#include "Core/DragonJson.h"
#include "Core/DragonLairCore.h"
#include "Core/DragonNeedsCore.h"
#include "Core/DragonPerchCore.h"
#include "Core/DragonPlacesCore.h"

#include <cmath>
#include <cstdio>
#include <fstream>
#include <set>
#include <sstream>
#include <string>
#include <vector>

using namespace DragonCore;
namespace Ap = DragonCore::Approach;
namespace Fl = DragonCore::Flock;

namespace
{
	bool ReadFile(const std::string& Path, std::string& Out)
	{
		std::ifstream F(Path, std::ios::binary);
		if (!F) return false;
		std::ostringstream S;
		S << F.rdbuf();
		Out = S.str();
		return true;
	}

	bool ParseFile(const std::string& Path, Json& Out)
	{
		std::string Text, Err;
		if (!ReadFile(Path, Text)) return false;
		if (!Json::Parse(Text, Out, &Err)) { std::printf("    %s: %s\n", Path.c_str(), Err.c_str()); return false; }
		return true;
	}

	/** A cliff: land at 80 m for X < 0, a 1:2 face down to the sea floor at X = 40, sea beyond. */
	struct Cliff final : public Lift::HeightQuery
	{
		double HeightAt(double X, double) const override
		{
			if (X <= 0.0) return 80.0;
			if (X >= 40.0) return -20.0;
			return 80.0 - X * 2.5;
		}
	};

	Fl::Species Kittiwake()
	{
		Fl::Species S;
		S.Id = "kittiwake";
		S.LengthM = 0.4; S.SpanM = 1.0; S.CruiseMS = 9.0; S.MaxMS = 16.0; S.FlapHz = 3.4; S.FlapDeg = 36.0; S.GlideShare = 0.35;
		S.TurnPerS = 2.0; S.Watch.AlertM = 170.0; S.Watch.FleeM = 95.0; S.Watch.SettleS = 35.0; S.WaveMS = 40.0; S.Count = 120;
		S.WheelRadiusM = 70.0; S.WheelLowM = 8.0; S.WheelHighM = 60.0;
		return S;
	}

	Fl::Species Gannet()
	{
		Fl::Species S;
		S.Id = "gannet";
		S.Watch.AlertM = 200.0; S.Watch.FleeM = 90.0; S.Watch.SettleS = 30.0;
		S.DiveEveryS = 6.0; S.SitS = 3.0;
		return S;
	}

	Ap::Stimulus Far() { Ap::Stimulus S; S.DistM = 5000.0; S.bAirborne = true; S.SpeedMS = 50.0; return S; }

	bool Finite(const Vec3& V) { return std::isfinite(V.X) && std::isfinite(V.Y) && std::isfinite(V.Z); }

	struct RealPlaces
	{
		Json World, Settlements, PlacesDoc;
		Places::Index Idx;
		bool bOk = false;
		RealPlaces()
		{
			const std::string D = DF_REPO_ROOT "/Data/World/";
			std::string Err;
			bOk = ParseFile(D + "World.json", World) && ParseFile(D + "Settlements.json", Settlements) && ParseFile(D + "Places.json", PlacesDoc)
				&& Idx.Load(&Settlements, &PlacesDoc, World, &Err);
		}
	};
	const RealPlaces& Real() { static RealPlaces R; return R; }

	std::set<std::string> StringKeys()
	{
		std::set<std::string> Keys;
		std::string Text;
		if (!ReadFile(DF_REPO_ROOT "/Content/UI/Strings/UI/animal.csv", Text)) return Keys;
		std::istringstream In(Text);
		std::string Line;
		while (std::getline(In, Line))
		{
			if (Line.empty() || Line[0] == '#') continue;
			const size_t C = Line.find(',');
			if (C != std::string::npos) Keys.insert(Line.substr(0, C));
		}
		return Keys;
	}
}

// --- approach gently -------------------------------------------------------------------------------------------

TEST_CASE("approach: a slow crouched walk is quiet, flat out and a spark are loud")
{
	Ap::Stimulus Walk; Walk.SpeedMS = 1.5; Walk.bCrouched = true;
	CHECK_NEAR(Ap::Loudness(Walk), 0.45, 1e-9);
	Ap::Stimulus Run; Run.SpeedMS = 12.0;
	CHECK_NEAR(Ap::Loudness(Run), 1.0, 1e-9);
	Ap::Stimulus Glide; Glide.bAirborne = true; Glide.SpeedMS = 20.0;
	CHECK_NEAR(Ap::Loudness(Glide), 0.8, 1e-9);
	Ap::Stimulus Silent = Glide; Silent.SpeedMS = 10.0; Silent.ClosingMS = 10.0;   // heard, not seen coming
	CHECK_NEAR(Ap::Loudness(Silent), 0.45, 1e-9);
	Ap::Stimulus Still; Still.SpeedMS = 0.0;
	CHECK_NEAR(Ap::Loudness(Still), 0.4, 1e-9);
	Ap::Stimulus Flat = Glide; Flat.bBurst = true; Flat.SpeedMS = 120.0;
	CHECK(Ap::Loudness(Flat) > 1.7);
	Ap::Stimulus Spark = Walk; Spark.SinceSparkS = 2.0;
	CHECK_NEAR(Ap::Loudness(Spark), 0.45 * 2.5, 1e-9);
	Ap::Stimulus Thump = Run; Thump.SpeedMS = 0.0; Thump.SinceLandS = 1.0; Thump.LandSinkMS = 11.0;
	CHECK_NEAR(Ap::Loudness(Thump), 0.4 * 3.0, 1e-9);
	Ap::Stimulus Turbo; Turbo.bAirborne = true; Turbo.bTurbo = true; Turbo.ClosingMS = 300.0;
	CHECK_NEAR(Ap::Loudness(Turbo), 4.0, 1e-9);   // clamped
}

TEST_CASE("approach: Mór lets him within 40 m when he comes in gently (STORY_BIBLE Ch II beat 4)")
{
	const Ap::Observer Mor = Ap::Islander();
	// Gliding in slowly to land at 40 m: she notices, she does not run.
	Ap::Stimulus In; In.bAirborne = true; In.SpeedMS = 12.0; In.ClosingMS = 6.0; In.DistM = 40.0;
	CHECK(Ap::Classify(Mor, In) == Ap::Level::Alert);
	// Then a crouched walk to the cairn's heat, 15 m from her.
	Ap::Stimulus Creep; Creep.SpeedMS = 1.2; Creep.bCrouched = true; Creep.ClosingMS = 1.2; Creep.DistM = 16.0;
	CHECK(Ap::Classify(Mor, Creep) != Ap::Level::Flee);
	// Coming in fast at 120 m spooks her; so does a spark from 60 m.
	Ap::Stimulus Fast; Fast.bAirborne = true; Fast.SpeedMS = 60.0; Fast.ClosingMS = 60.0; Fast.DistM = 110.0;
	CHECK(Ap::Classify(Mor, Fast) == Ap::Level::Flee);
	Ap::Stimulus Spark = Creep; Spark.DistM = 30.0; Spark.SinceSparkS = 1.0;
	CHECK(Ap::Classify(Mor, Spark) == Ap::Level::Flee);
	// Threat is 0 beyond the alert reach and 1 at the flee line.
	double T = -1.0;
	Ap::Stimulus Away = Creep; Away.DistM = 1000.0;
	Ap::Classify(Mor, Away, &T);
	CHECK_NEAR(T, 0.0, 1e-12);
	Ap::Stimulus AtLine = Creep; AtLine.DistM = Ap::FleeReachM(Mor, Creep);
	Ap::Classify(Mor, AtLine, &T);
	CHECK_NEAR(T, 1.0, 1e-9);
}

TEST_CASE("approach: the watcher holds Alert 4 s and Flee until it has settled and he has gone")
{
	Ap::Observer O; O.AlertM = 100.0; O.FleeM = 40.0; O.SettleS = 10.0;
	Ap::Watcher W;
	Ap::Stimulus S; S.SpeedMS = 3.0; S.DistM = 80.0;   // walking (0.7): alert reach 70, flee 28 -> calm at 80
	CHECK(W.Tick(O, S, 0.1) == Ap::Level::Calm);
	S.DistM = 60.0;
	CHECK(W.Tick(O, S, 0.1) == Ap::Level::Alert);
	S.DistM = 200.0;
	CHECK(W.Tick(O, S, 3.0) == Ap::Level::Alert);   // still held
	CHECK(W.Tick(O, S, 1.5) == Ap::Level::Calm);
	S.DistM = 20.0;
	CHECK(W.Tick(O, S, 0.1) == Ap::Level::Flee);
	CHECK(W.JustFled());
	CHECK(W.Tick(O, S, 30.0) == Ap::Level::Flee);   // he is still there: it stays off
	CHECK(!W.JustFled());
	S.DistM = 500.0;
	CHECK(W.Tick(O, S, 0.1) == Ap::Level::Calm);    // gone, and the settle time has run
	W.ForceFlee();
	CHECK(W.Get() == Ap::Level::Flee);
	CHECK(W.JustFled());
}

// --- flocks ----------------------------------------------------------------------------------------------------

TEST_CASE("flock: Species.json parses with the real birds' sizes")
{
	Json J;
	REQUIRE(ParseFile(DF_REPO_ROOT "/Data/Wildlife/Species.json", J));
	std::vector<Fl::Species> All;
	std::string Err;
	REQUIRE(Fl::LoadSpecies(J, All, &Err));
	const Fl::Species* G = Fl::FindSpecies(All, "gannet");
	const Fl::Species* K = Fl::FindSpecies(All, "kittiwake");
	const Fl::Species* H = Fl::FindSpecies(All, "herring");
	REQUIRE(G && K && H);
	CHECK_NEAR(G->SpanM, 1.8, 1e-9);
	CHECK_NEAR(K->SpanM, 1.0, 1e-9);
	CHECK(H->bFish && !G->bFish);
	CHECK(G->Watch.AlertM > G->Watch.FleeM);
	CHECK(J.Get("groups").Get("colonies").Size() >= 3);
	Json Bad = Json::MakeObject();
	std::vector<Fl::Species> None;
	CHECK(!Fl::LoadSpecies(Bad, None, &Err));
}

TEST_CASE("flock: sea cliffs are found on a cliff and nests sit on its face")
{
	const Cliff H;
	std::vector<Fl::CliffSite> Sites;
	CHECK_EQ(Fl::FindSeaCliffs(H, -200.0, 0.0, 200.0, 3, 60.0, 30.0, Sites), static_cast<int>(Sites.size()));
	REQUIRE(!Sites.empty());
	// The face looks east (+X: yaw ~0) out over the sea.
	CHECK(std::fabs(Sites[0].FaceYawDeg) < 25.0 || std::fabs(Sites[0].FaceYawDeg - 360.0) < 25.0);
	CHECK(Sites[0].DropM >= 30.0);
	std::vector<Fl::Nest> Nests;
	Fl::NestsOnFace(H, Sites[0], 60, 50.0, 7u, Nests);
	CHECK(Nests.size() >= 50);
	for (const Fl::Nest& N : Nests)
	{
		// On the face: between the lip and the sea, and just off the rock.
		CHECK(N.P.Z > 5.0 && N.P.Z < 80.0);
		CHECK(N.P.X > 0.0 && N.P.X < 40.0);
		CHECK_NEAR(N.P.Z - 0.05, H.HeightAt(N.P.X - 0.5, 0.0), 2.0);
	}
}

TEST_CASE("flock: the colony's startle wave runs out at 40 m/s from the nest nearest him")
{
	const Cliff H;
	std::vector<Fl::CliffSite> Sites;
	Fl::FindSeaCliffs(H, -200.0, 0.0, 200.0, 1, 60.0, 30.0, Sites);
	REQUIRE(!Sites.empty());
	std::vector<Fl::Nest> Nests;
	Fl::NestsOnFace(H, Sites[0], 120, 80.0, 3u, Nests);
	Fl::Colony C;
	C.Build(Kittiwake(), Nests, Sites[0], 11u);
	REQUIRE(static_cast<int>(C.Agents().size()) == static_cast<int>(Nests.size()));
	const int Roosting = C.CountIn(Fl::Act::Roost);
	CHECK(Roosting > static_cast<int>(Nests.size()) * 8 / 10);
	// Far away, nothing happens for a minute (but a few swap in and out).
	for (int i = 0; i < 60; ++i) C.Tick(1.0 / 3.0, Far(), Vec3(5000, 0, 100));
	CHECK(!C.IsStartled());
	CHECK(C.CountIn(Fl::Act::Roost) > static_cast<int>(Nests.size()) * 7 / 10);
	// He comes past fast and close to one end of the face.
	const Vec3 End = Nests[0].P;
	Ap::Stimulus Him; Him.bAirborne = true; Him.SpeedMS = 60.0; Him.ClosingMS = 40.0; Him.DistM = 70.0;
	C.Tick(0.1, Him, End + Vec3(60.0, 0.0, 20.0));
	REQUIRE(C.IsStartled());
	// After a short while, the birds near the origin are up and the far ones still sit (the front is travelling).
	const Vec3 From = C.GetStartleFrom();
	double MaxD = 0.0;
	for (const Fl::Nest& N : Nests) MaxD = std::max(MaxD, Dist(N.P, From));
	REQUIRE(MaxD > 60.0);
	Ap::Stimulus Gone = Far();
	const double Mid = MaxD / 2.0 / 40.0;
	for (double T = 0.0; T < Mid - 1e-9; T += 0.1) C.Tick(std::min(0.1, Mid - T), Gone, Vec3(5000, 0, 100));   // (a frame > 0.4 s is clamped)
	int NearUp = 0, NearN = 0, FarSit = 0, FarN = 0;
	for (const Fl::Agent& B : C.Agents())
	{
		const double D = Dist(Nests[static_cast<size_t>(B.Home)].P, From);
		if (D < MaxD * 0.25) { ++NearN; NearUp += B.A != Fl::Act::Roost ? 1 : 0; }
		if (D > MaxD * 0.8) { ++FarN; FarSit += B.A == Fl::Act::Roost ? 1 : 0; }
	}
	CHECK(NearN > 0 && FarN > 0);
	CHECK(NearUp * 10 >= NearN * 9);
	CHECK(FarSit * 10 >= FarN * 7);
	// The whole colony is up once the front has crossed it...
	for (int i = 0; i < 10; ++i) C.Tick(0.3, Gone, Vec3(5000, 0, 100));
	CHECK(C.CountIn(Fl::Act::Roost) <= 2);
	// ...and they settle back on their ledges within a few minutes, all of them finite.
	for (int i = 0; i < 900; ++i) C.Tick(1.0 / 3.0, Gone, Vec3(5000, 0, 100));
	CHECK(!C.IsStartled());
	CHECK(C.CountIn(Fl::Act::Roost) > static_cast<int>(Nests.size()) / 2);
	for (const Fl::Agent& B : C.Agents()) CHECK(Finite(B.P) && Finite(B.V));
}

TEST_CASE("flock: stability, large frames agree with small ones and nothing leaves the sky")
{
	const Cliff H;
	std::vector<Fl::CliffSite> Sites;
	Fl::FindSeaCliffs(H, -200.0, 0.0, 200.0, 1, 60.0, 30.0, Sites);
	REQUIRE(!Sites.empty());
	std::vector<Fl::Nest> Nests;
	Fl::NestsOnFace(H, Sites[0], 80, 60.0, 5u, Nests);
	Fl::Colony A, B;
	A.Build(Kittiwake(), Nests, Sites[0], 21u);
	B.Build(Kittiwake(), Nests, Sites[0], 21u);
	A.Startle(Nests[0].P);
	B.Startle(Nests[0].P);
	// The same 30 s at the offscreen game's 3 fps and at 50 fps: the wheel's extent agrees, speeds stay bounded.
	for (int i = 0; i < 90; ++i) A.Tick(1.0 / 3.0, Far(), Vec3(5000, 0, 0));
	for (int i = 0; i < 1500; ++i) B.Tick(1.0 / 50.0, Far(), Vec3(5000, 0, 0));
	auto Spread = [](const Fl::Colony& C)
	{
		double Max = 0.0;
		for (const Fl::Agent& Ag : C.Agents()) Max = std::max(Max, Dist2D(Ag.P, C.GetSite().FootM));
		return Max;
	};
	CHECK(Spread(A) < 400.0 && Spread(B) < 400.0);
	CHECK(std::fabs(Spread(A) - Spread(B)) < 80.0);
	for (const Fl::Agent& Ag : A.Agents())
	{
		CHECK(Finite(Ag.P));
		CHECK(Ag.V.Length() <= 16.0 + 1e-6);
		CHECK(Ag.P.Z > -1.0 && Ag.P.Z < 200.0);
	}
	// A 10 s hitch is clamped, not integrated.
	A.Tick(10.0, Far(), Vec3(5000, 0, 0));
	for (const Fl::Agent& Ag : A.Agents()) CHECK(Finite(Ag.P) && Ag.V.Length() <= 16.0 + 1e-6);
}

TEST_CASE("flock: gannets wheel over the shoal, plunge into it, sit on the water and scatter from a loud dragon")
{
	Fl::Raft R;
	const Vec3 C(1000.0, 2000.0, 0.0);
	R.Build(Gannet(), 40, C, 80.0, 9u);
	REQUIRE(static_cast<int>(R.Agents().size()) == 40);
	int Splashes = 0, MaxUnder = 0;
	for (int i = 0; i < 180; ++i)   // a minute at 3 fps, the shoal drifting
	{
		R.Tick(1.0 / 3.0, C + Vec3(i * 0.2, 0.0, 0.0), Far(), Vec3(9000, 0, 50));
		for (const Vec3& S : R.Splashes())
		{
			++Splashes;
			CHECK(Dist2D(S, C) < 80.0 * 1.6 + 40.0);   // in (or at the edge of) the shoal
			CHECK_NEAR(S.Z, 0.0, 1e-9);
		}
		R.Splashes().clear();
		MaxUnder = std::max(MaxUnder, R.CountIn(Fl::Act::Under));
		for (const Fl::Agent& B : R.Agents()) CHECK(B.P.Z > -0.01 && B.P.Z < 90.0 && Finite(B.V));
	}
	CHECK(Splashes >= 40);           // every bird dives every ~6 s
	CHECK_EQ(R.GetDives(), Splashes);
	CHECK(R.CountIn(Fl::Act::Sit) + R.CountIn(Fl::Act::Under) + R.CountIn(Fl::Act::TakeOff) > 0);
	// The pose of a plunging bird: steep, wings swept back.
	bool bSawArrow = false;
	for (int i = 0; i < 60 && !bSawArrow; ++i)
	{
		R.Tick(0.05, C, Far(), Vec3(9000, 0, 50));
		for (const Fl::Agent& B : R.Agents())
			if (B.A == Fl::Act::Dive && B.T > 0.6)
			{
				const Fl::Pose P = Fl::PoseOf(B, R.GetSpecies());
				bSawArrow |= P.PitchDeg < -35.0 && P.SweepDeg > 40.0;
			}
	}
	CHECK(bSawArrow);
	// He comes in flat out: the raft scatters, and everybody is out of the water within a few seconds.
	Ap::Stimulus Loud; Loud.bAirborne = true; Loud.bBurst = true; Loud.SpeedMS = 120.0; Loud.ClosingMS = 100.0; Loud.DistM = 300.0;
	R.Tick(0.1, C, Loud, C + Vec3(-300, 0, 30));
	CHECK(R.IsScattered());
	for (int i = 0; i < 15; ++i) R.Tick(1.0 / 3.0, C, Loud, C + Vec3(-300, 0, 30));
	CHECK(R.CountIn(Fl::Act::Scatter) >= 35);
	CHECK(R.CountIn(Fl::Act::Sit) == 0);
	// He leaves; after the settle time they are back over the shoal.
	for (int i = 0; i < 150; ++i) R.Tick(1.0 / 3.0, C, Far(), Vec3(9000, 0, 50));
	CHECK(!R.IsScattered());
	CHECK(R.CountIn(Fl::Act::Scatter) == 0);
}

TEST_CASE("flock: herring mill at the surface in the shoal and split when he plunges in")
{
	Fl::Species Hs; Hs.Id = "herring"; Hs.bFish = true; Hs.CruiseMS = 1.8; Hs.FlapHz = 1.1;
	Fl::School S;
	const Vec3 C(0.0, 0.0, 0.0);
	S.Build(Hs, 200, C, 110.0, 4u);
	CHECK_EQ(S.NumBalls(), 4);
	for (int i = 0; i < 300; ++i) S.Tick(1.0 / 3.0, C);
	int Above = 0;
	for (const Fl::Agent& F : S.Agents())
	{
		CHECK(Dist2D(F.P, C) < 110.0);
		CHECK(F.P.Z < 0.45 && F.P.Z > -2.0);
		Above += F.P.Z > 0.0 ? 1 : 0;
	}
	CHECK(Above < 40);   // a few break the surface, not the shoal
	// A plunge into the first ball: it opens out.
	const Vec3 B0 = S.BallCentre(0);
	double Before = 0.0, After = 0.0;
	int N = 0;
	for (const Fl::Agent& F : S.Agents()) if (F.Home == 0) { Before += Dist2D(F.P, B0); ++N; }
	S.Scare(B0);
	S.Tick(0.3, C);
	for (const Fl::Agent& F : S.Agents()) if (F.Home == 0) After += Dist2D(F.P, S.BallCentre(0));
	REQUIRE(N > 0);
	CHECK(After > Before * 1.3);
	const Fl::Pose P = Fl::PoseOf(S.Agents()[0], Hs);
	CHECK(std::fabs(P.RollDeg) <= 38.0 + 1e-9);
}

// --- lairs and the Hoard ---------------------------------------------------------------------------------------

TEST_CASE("lair: the three story lairs stand at Places.json's story_lair places, Kistan is only a shelter")
{
	const auto& All = Lair::All();
	REQUIRE(All.size() == 4);
	CHECK_EQ_STR(All[0].Id, "lair_mavastakkr");
	int Claimable = 0;
	for (const Lair::LairDef& D : All) Claimable += D.bClaimable ? 1 : 0;
	CHECK_EQ(Claimable, 3);
	CHECK(!Lair::Find("shelter_kistan")->bClaimable);
	CHECK(Lair::FromFlag(1) == &All[0]);
	CHECK(Lair::FromFlag(0) == nullptr);
	const RealPlaces& R = Real();
	REQUIRE(R.bOk);
	for (const Lair::LairDef& D : All)
	{
		if (!*D.PlaceId) continue;
		const Places::Place* P = R.Idx.FindPlace(D.PlaceId);
		REQUIRE_MSG(P != nullptr, D.PlaceId);
		CHECK(P->K == Places::Kind::StoryLair);
	}
}

TEST_CASE("lair: rest-to-time sleeps to the next dawn or dusk at least 4 h away")
{
	double Wake = 0.0;
	CHECK_NEAR(Lair::SleepHours(21.0, &Wake), 8.5, 1e-9);
	CHECK_NEAR(Wake, Lair::DawnH, 1e-9);
	CHECK_NEAR(Lair::SleepHours(6.0, &Wake), 14.5, 1e-9);
	CHECK_NEAR(Wake, Lair::DuskH, 1e-9);
	CHECK_NEAR(Lair::SleepHours(3.0, &Wake), 17.5, 1e-9);   // dawn is only 2.5 h off
	CHECK_NEAR(Wake, Lair::DuskH, 1e-9);
	CHECK_NEAR(Lair::SleepHours(17.0, &Wake), 12.5, 1e-9);  // dusk only 3.5 h off: to dawn
	CHECK_NEAR(Wake, Lair::DawnH, 1e-9);
	for (double H = 0.0; H < 24.0; H += 0.25)
	{
		const double S = Lair::SleepHours(H);
		CHECK(S >= Lair::MinSleepH && S < Lair::MinSleepH + 24.0);
	}
	CHECK_NEAR(Lair::SleepHours(45.0), Lair::SleepHours(21.0), 1e-9);
}

TEST_CASE("hoard: the shelf keeps the catalogue's order, whatever order things arrived in")
{
	std::set<std::string> Held = { "hoard_falcon_bell", "hoard_tarpot_lid", "zz_unknown_thing", "hoard_footprint_cast" };
	const auto L = Lair::ShelfLayout(Held);
	REQUIRE(L.size() == 4);
	CHECK_EQ_STR(L[0].first, "hoard_tarpot_lid");
	CHECK_EQ(L[0].second, 0);
	CHECK_EQ_STR(L[1].first, "hoard_footprint_cast");
	CHECK_EQ_STR(L[2].first, "hoard_falcon_bell");
	CHECK_EQ_STR(L[3].first, "zz_unknown_thing");
	CHECK_EQ(L[3].second, 3);
	CHECK(Lair::ShelfLayout({}).empty());
	CHECK_EQ_STR(Lair::ItemKey("hoard_tarpot_lid", 0), "ui.hoard.hoard_tarpot_lid.name");
	CHECK_EQ_STR(Lair::ItemKey("hoard_tarpot_lid", 3), "ui.hoard.hoard_tarpot_lid.m3");
	// Every catalogue item has a name and its three memory lines in animal.csv.
	const std::set<std::string> Keys = StringKeys();
	REQUIRE(!Keys.empty());
	for (const Lair::HoardItem& I : Lair::Catalogue())
		for (int Ln = 0; Ln < 4; ++Ln) CHECK_MSG(Keys.count(Lair::ItemKey(I.Id, Ln)) == 1, Lair::ItemKey(I.Id, Ln));
	for (const Lair::LairDef& D : Lair::All()) CHECK_MSG(Keys.count(std::string("ui.lair.") + D.Id) == 1, D.Id);
}

// --- perch and perch-and-listen --------------------------------------------------------------------------------

TEST_CASE("perch: the assist finds a reachable top within 25 m and refuses when fast")
{
	const RealPlaces& R = Real();
	REQUIRE(R.bOk);
	const Places::Place* Hall = R.Idx.FindPlace("perch_0601");   // Fjallskáli's ridge (roof, listen)
	REQUIRE(Hall != nullptr);
	CHECK(Hall->Has(Places::Flag::Listen) && Hall->Has(Places::Flag::Roof));
	const Vec3 Near = Hall->PosM + Vec3(12.0, -8.0, 9.0);
	CHECK(Perch::PickPerch(R.Idx, Near, 14.0) == Hall);
	CHECK(Perch::PickPerch(R.Idx, Near, 45.0) == nullptr);                  // too fast
	CHECK(Perch::PickPerch(R.Idx, Hall->PosM + Vec3(0, 0, -20.0), 5.0) != Hall);   // far below the ridge
	CHECK(Perch::PickPerch(R.Idx, Hall->PosM + Vec3(40.0, 0, 5.0), 10.0) != Hall);
	// The arc starts and ends where it should and never dips below the straight line.
	const Vec3 A(0, 0, 20), B(20, 5, 10);
	CHECK(Dist(Perch::ArcPoint(A, B, 0.0), A) < 1e-9);
	CHECK(Dist(Perch::ArcPoint(A, B, 1.0), B) < 1e-9);
	for (double T = 0.0; T <= 1.0; T += 0.1) CHECK(Perch::ArcPoint(A, B, T).Z >= Lerp(A, B, T * T * (3.0 - 2.0 * T)).Z - 1e-9);
	// The probe over Fjallskáli names the hall's perch and Varðvík.
	const Perch::ProbeResult P = Perch::Probe(R.Idx, Hall->PosM);
	CHECK(P.Perch == Hall);
	REQUIRE(P.Settlement != nullptr);
	CHECK_EQ_STR(P.Settlement->Id, "place_vardvik");
}

TEST_CASE("listen: a quiet arrival hears a beat of three lines; a loud one hushes the house")
{
	Perch::Listener L;
	L.Begin("perch_0601", "hall", 3);
	Perch::ListenFrame F;
	F.Dt = 0.25; F.bPerched = true; F.bListenPerch = true; F.bStill = true; F.Islanders = Approach::Level::Alert;
	std::string Key;
	int Lines = 0;
	std::vector<std::string> Said;
	for (int i = 0; i < 4 * 30; ++i)   // 30 s at 4 Hz
	{
		const Perch::Listener::Event E = L.Tick(F, Key);
		CHECK(E != Perch::Listener::Event::Hush);
		if (E == Perch::Listener::Event::Line) { ++Lines; Said.push_back(Key); }
	}
	CHECK_EQ(Lines, 3);            // 2.5 s settle, lines at 2.5, 9.0 and 15.5 s, then a pause (the next beat at 35 s)
	CHECK_EQ_STR(Said[0].substr(0, 15), "ui.listen.hall.");
	CHECK(Said[0] != Said[1] && Said[1] != Said[2]);
	// Moving resets the settle; a loud move (the house bolts) hushes it for a minute.
	F.Islanders = Approach::Level::Flee;
	CHECK(L.Tick(F, Key) == Perch::Listener::Event::Hush);
	CHECK_EQ_STR(Key, "ui.listen.hush");
	F.Islanders = Approach::Level::Calm;
	for (int i = 0; i < 4 * 50; ++i) CHECK(L.Tick(F, Key) == Perch::Listener::Event::None);
	// Another day on the same roof starts elsewhere in the pool.
	CHECK(Perch::BeatLine("perch_0601", 3, 0, 0, 5) != Perch::BeatLine("perch_0601", 4, 0, 0, 5));
	for (int d = 0; d < 10; ++d)
		for (int k = 0; k < 3; ++k) { const int N = Perch::BeatLine("perch_0602", d, 0, k, 6); CHECK(N >= 1 && N <= 6); }
}

TEST_CASE("listen: every pool and bark line exists in animal.csv; pools by settlement")
{
	const std::set<std::string> Keys = StringKeys();
	REQUIRE(!Keys.empty());
	for (const char* Pool : { "harbour", "hall", "croft", "fowler", "market", "gaelic", "tithe" })
	{
		const int N = Perch::PoolSize(Pool);
		CHECK(N >= 4);
		for (int i = 1; i <= N; ++i) CHECK_MSG(Keys.count(Perch::LineKey(Pool, i)) == 1, Perch::LineKey(Pool, i));
		CHECK(Keys.count(Perch::LineKey(Pool, N + 1)) == 0);
	}
	for (const bool bAlarm : { false, true })
		for (int i = 1; i <= Perch::BarkSize(bAlarm); ++i) CHECK_MSG(Keys.count(Perch::BarkKey(bAlarm, i)) == 1, Perch::BarkKey(bAlarm, i));
	CHECK(Keys.count("ui.listen.hush") == 1);
	CHECK_EQ_STR(Perch::PoolFor("place_vardvik", "home_port", false), "harbour");
	CHECK_EQ_STR(Perch::PoolFor("place_vardvik", "home_port", true), "hall");
	CHECK_EQ_STR(Perch::PoolFor("place_skarfasker", "hamlet", false), "fowler");
	CHECK_EQ_STR(Perch::PoolFor("camp_lundr", "camp", false), "tithe");
	CHECK_EQ_STR(Perch::PoolFor("place_hagey", "farmstead", false), "croft");
	CHECK_EQ(Perch::PoolSize("nope"), 0);
}

TEST_CASE("barks: one ambient bark per 25 s near a village; the alarm comes at once")
{
	Perch::Barker B;
	std::string Key;
	int Calm = 0;
	for (int i = 0; i < 4 * 100; ++i)
		if (B.Tick(0.25, true, true, Approach::Level::Calm, Key)) { ++Calm; CHECK_EQ_STR(Key.substr(0, 13), "ui.bark.calm."); }
	CHECK(Calm >= 3 && Calm <= 5);
	CHECK(B.Tick(0.25, true, false, Approach::Level::Flee, Key));
	CHECK_EQ_STR(Key.substr(0, 14), "ui.bark.alarm.");
	CHECK(!B.Tick(0.25, true, false, Approach::Level::Flee, Key));
	CHECK(!B.Tick(100.0, false, true, Approach::Level::Calm, Key));   // not near
}

// --- the ground verbs ------------------------------------------------------------------------------------------

TEST_CASE("climb: 37..58 deg of rock is climbable at 2 m/s up and 3 across")
{
	CHECK(!Climb::IsClimbable(0.5));
	CHECK(Climb::IsClimbable(0.75));
	CHECK(Climb::IsClimbable(1.2));
	CHECK(!Climb::IsClimbable(2.0));
	CHECK_NEAR(Climb::SpeedFor(1.0, 0.0), 2.0, 1e-12);
	CHECK_NEAR(Climb::SpeedFor(0.0, -1.0), 3.0, 1e-12);
	// The needs: climbing drains Wind (Gentle: 2/s) instead of refilling it like standing.
	Needs::Model M(Needs::Tuning::Gentle);
	M.Edit().Wind = 50.0;
	Needs::Frame F; F.Dt = 1.0; F.bGrounded = true; F.bClimbing = true;
	M.Tick(F);
	CHECK_NEAR(M.Get().Wind, 48.0, 1e-9);
	F.bClimbing = false;
	M.Tick(F);
	CHECK(M.Get().Wind > 48.0);
}

TEST_CASE("carry: the creel's limits, and passenger comfort drains with rolls and recovers in steady flight")
{
	const Carry::Limits Creel = Carry::LimitsFor(Carry::CreelKg + Carry::PassengerKg);
	CHECK(Creel.bCanLift && Creel.bNoBurst);
	CHECK_NEAR(Creel.ClimbScale, 0.7, 1e-12);
	CHECK_NEAR(Creel.WindPerS, 0.0, 1e-12);
	CHECK_NEAR(Carry::LimitsFor(120.0).WindPerS, 3.0, 1e-12);
	CHECK(!Carry::LimitsFor(250.0).bCanLift);
	CHECK(!Carry::LimitsFor(0.0).bNoBurst);
	Carry::Comfort C;
	Carry::ComfortFrame F; F.Dt = 1.0 / 3.0;
	for (int i = 0; i < 30; ++i) C.Tick(F);
	CHECK_NEAR(C.Get(), 100.0, 1e-9);
	F.RollDeg = 55.0;   // a hard bank: (55 - 25) x 0.8 = 24/s
	for (int i = 0; i < 3; ++i) C.Tick(F);
	CHECK_NEAR(C.Get(), 76.0, 1e-6);
	CHECK_EQ_STR(C.LastCause(), "roll");
	F.RollDeg = 0.0;
	for (int i = 0; i < 6; ++i) C.Tick(F);   // 2 s steady: +6
	CHECK_NEAR(C.Get(), 82.0, 1e-6);
	F.bHardLanding = true;
	C.Tick(F);
	CHECK_EQ_STR(C.LastCause(), "landing");
	F.bHardLanding = false;
	F.VertAccelG = 3.0;   // a pull-up: 64/s
	for (int i = 0; i < 6; ++i) C.Tick(F);
	CHECK(C.IsPanicking());
	CHECK_NEAR(C.Get(), 0.0, 1e-12);
	F.VertAccelG = 1.0;
	for (int i = 0; i < 30; ++i) C.Tick(F);
	CHECK(C.IsPanicking());   // latched until he sets the creel down
	CHECK_NEAR(C.GetWorst(), 0.0, 1e-12);
	C.Reset();
	CHECK(!C.IsPanicking() && C.Get() == 100.0);
}

TEST_CASE("shake: a shake sheds a third of the wet, at least a little; the needs take it")
{
	CHECK_NEAR(Shake::After(1.0), 0.65, 1e-12);
	CHECK_NEAR(Shake::After(0.1), 0.02, 1e-12);
	CHECK_NEAR(Shake::After(0.05), 0.0, 1e-12);
	Needs::Model M;
	M.Soak(1.0);
	M.Shed(Shake::After(M.Get().Wet));
	CHECK_NEAR(M.Get().Wet, 0.65, 1e-12);
	M.Shed(0.9);   // never wetter
	CHECK_NEAR(M.Get().Wet, 0.65, 1e-12);
}

TEST_CASE("evidence: the wing-drag marks keep the latest 16 and read his span")
{
	Evidence::Log L;
	for (int i = 0; i < 20; ++i)
	{
		Evidence::DragMark M;
		M.PosM = Vec3(i, 0, 1);
		M.SpanM = Evidence::SpanFromSprawl(15.1, 1.0);
		M.Day = i;
		L.Add(M);
	}
	REQUIRE(L.All().size() == Evidence::Capacity);
	CHECK_EQ(L.All().front().Day, 4);
	CHECK_EQ(L.All().back().Day, 19);
	CHECK_NEAR(L.All().back().SpanM, 15.1, 1e-12);
	CHECK_NEAR(Evidence::SpanFromSprawl(15.1, 0.0), 15.1 * 0.55, 1e-12);
}
