// DragonCore places: the Settlements/Places/World plots index (IMPL_M3 §6.2-6.3, §7.4).
//
// Fixtures in Tests/Core/fixtures/places_*.json pin the format and the edge cases; the last cases load
// the real bake (Data/World, or the folder in $DF_PLACES_DIR, e.g. a scratch run of settlements.py and
// places.py) when its files exist, and say so when they do not.

#include "dtest.h"
#include "Core/DragonJson.h"
#include "Core/DragonPlacesCore.h"
#include "Core/DragonRegard.h"

#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

using namespace DragonCore;
using namespace DragonCore::Places;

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
		if (!Json::Parse(Text, Out, &Err))
		{
			std::printf("    %s: %s\n", Path.c_str(), Err.c_str());
			return false;
		}
		return true;
	}

	std::string Fixture(const char* Name) { return std::string(DF_REPO_ROOT "/Tests/Core/fixtures/") + Name; }

	struct Fixtures
	{
		Json World, Settlements, PlacesDoc;
		bool bOk = false;
		Fixtures()
		{
			bOk = ParseFile(Fixture("places_world.json"), World) && ParseFile(Fixture("places_settlements.json"), Settlements)
				&& ParseFile(Fixture("places_places.json"), PlacesDoc);
		}
	};

	bool LoadFixtures(Index& Idx)
	{
		static Fixtures F;
		if (!F.bOk) return false;
		std::string Err;
		return Idx.Load(&F.Settlements, &F.PlacesDoc, F.World, &Err) && Err.empty();
	}

	std::vector<std::string> Ids(const std::vector<const Place*>& V)
	{
		std::vector<std::string> Out;
		for (const Place* P : V) Out.push_back(P->Id);
		return Out;
	}

	/** The real bake's folder: $DF_PLACES_DIR, else Data/World. */
	std::string RealDir()
	{
		const char* Env = std::getenv("DF_PLACES_DIR");
		return (Env && *Env) ? std::string(Env) : std::string(DF_REPO_ROOT "/Data/World");
	}
}

TEST_CASE("places: kind and flag names")
{
	for (int I = 0; I < static_cast<int>(Kind::Count); ++I)
	{
		Kind K = Kind::Count;
		REQUIRE(KindFromName(KindName(static_cast<Kind>(I)), K));
		CHECK(K == static_cast<Kind>(I));
	}
	CHECK_EQ_STR(KindName(Kind::PictureStone), "picture_stone");
	CHECK_EQ_STR(KindName(Kind::LairCandidate), "lair_candidate");
	CHECK_EQ_STR(KindName(Kind::Count), "");
	Kind K = Kind::Perch;
	CHECK(!KindFromName("hoard", K));
	CHECK(!KindFromName("", K));
	Flag F = Flag::Roof;
	CHECK(FlagFromName("lit", F) && F == Flag::Lit);
	CHECK(FlagFromName("gaelic", F) && F == Flag::Gaelic);
	CHECK(FlagFromName("listen", F) && F == Flag::Listen);
	CHECK(!FlagFromName("Lit", F));
	CHECK_EQ(KindBit(Kind::Perch), 1u);
	CHECK_EQ(KindBit(Kind::Landmark), 64u);
}

TEST_CASE("places: fixtures load, bad entries skipped and counted")
{
	Index Idx;
	REQUIRE(LoadFixtures(Idx));
	CHECK_EQ(Idx.GetPlots().size(), 7u);           // village[3] has a string x
	CHECK_EQ(Idx.GetSettlements().size(), 4u);     // no id, and a duplicate, dropped
	CHECK_EQ(Idx.GetPlaces().size(), 9u);          // unknown kind, duplicate id, no x dropped
	// plot 3 (bad), vardvik's plot 3 ref, link to node 9, settlement without id, duplicate settlement,
	// skarfasker's stale regard, an unknown flag, unknown kind, duplicate place, place without x
	CHECK_EQ(Idx.Warnings(), 10);
	CHECK_EQ(Idx.CountOf(Kind::Perch), 6u);
	CHECK_EQ(Idx.CountOf(Kind::Viewpoint), 1u);
	CHECK_EQ(Idx.CountOf(Kind::Cairn), 1u);
	CHECK_EQ(Idx.CountOf(Kind::Landmark), 1u);
	CHECK_EQ(Idx.CountOf(Kind::StoryLair), 0u);

	// a second Load starts from scratch
	REQUIRE(LoadFixtures(Idx));
	CHECK_EQ(Idx.GetPlaces().size(), 9u);
	CHECK_EQ(Idx.Warnings(), 10);
}

TEST_CASE("places: plots keep their World.json index and convert to UE metres and degrees")
{
	Index Idx;
	REQUIRE(LoadFixtures(Idx));
	const std::vector<Plot>& P = Idx.GetPlots();
	REQUIRE(P.size() == 7u);
	CHECK_EQ(P[1].Index, 1);
	CHECK(P[1].PosM == Vec3(100.0, -2300.0, 8.0));      // X = x, Y = z, Z = h
	CHECK_NEAR(P[1].YawDeg, -90.0, 1e-9);               // -deg(yaw)
	CHECK_NEAR(P[1].Scale, 1.25, 1e-12);
	CHECK_EQ_STR(P[1].Role, "house");
	CHECK_EQ_STR(P[1].Kind, "turf");
	CHECK_EQ_STR(P[1].Mesh, "");
	CHECK_EQ(P[3].Index, 4);                            // village[3] skipped: the next keeps its own index
	CHECK_EQ_STR(P[3].Mesh, "blackhouse_a");
	CHECK_EQ_STR(P[3].LandmarkId, "place_gormlaith_house");
	CHECK_NEAR(P[3].YawDeg, 0.5 * 180.0 / Pi, 1e-9);
	CHECK_EQ(P[0].Scale, 1.0);
	// untagged but listed by Varðvík: the list tags it
	CHECK_EQ_STR(P[2].SettlementId, "place_vardvik");
	CHECK(P[2].bStilt);
	CHECK(!P[1].bStilt);
	CHECK_EQ(P[6].Index, 7);
	CHECK_EQ_STR(P[6].Role, "hall");
}

TEST_CASE("places: settlements, regard indices, plots, boats and paths")
{
	Index Idx;
	REQUIRE(LoadFixtures(Idx));
	const Settlement* V = Idx.FindSettlement("place_vardvik");
	REQUIRE(V != nullptr);
	CHECK_EQ(V->RegardIndex, 0);
	CHECK_EQ_STR(V->IslandId, "isle_vardey");
	CHECK_EQ_STR(V->Type, "home_port");
	CHECK(V->CentreM == Vec3(84.0, -2330.0, 6.6));
	CHECK_EQ(V->RadiusM, 800.0);
	CHECK_EQ_STR(V->CairnId, "cairn_vardfell");
	REQUIRE(V->Plots.size() == 4u);                      // [0, 1, 2, 7]: World 3 is the bad entry
	CHECK_EQ(V->Plots[0], 0);
	CHECK_EQ(V->Plots[3], 6);                            // World 7 is GetPlots()[6]
	CHECK_EQ(Idx.GetPlots()[static_cast<size_t>(V->Plots[3])].Index, 7);
	REQUIRE(V->Boats.size() == 1u);
	CHECK(V->Boats[0].PosM == Vec3(90.0, -2290.0, 0.0));
	CHECK_NEAR(V->Boats[0].YawDeg, -90.0, 1e-9);
	REQUIRE(V->Nodes.size() == 3u);
	CHECK_EQ_STR(V->Nodes[0].Tag, "square");
	CHECK(V->Nodes[1].PosM == Vec3(100.0, -2310.0, 8.0));
	REQUIRE(V->Links.size() == 2u);                      // [1, 9] points past the nodes
	CHECK(V->Links[1] == std::make_pair(2, 1));

	const Settlement* H = Idx.FindSettlement("place_hagey");
	REQUIRE(H != nullptr);
	CHECK_EQ(H->RegardIndex, 2);
	CHECK(H->CentreM == Vec3(-2230.0, 10580.0, 65.0));   // the first place_hagey, not the duplicate
	const Settlement* C = Idx.FindSettlement("camp_varpa");
	REQUIRE(C != nullptr);
	CHECK_EQ(C->RegardIndex, -1);
	// a stale regard in the file never moves Regard: SettlementIds decides
	const Settlement* S = Idx.FindSettlement("place_skarfasker");
	REQUIRE(S != nullptr);
	CHECK_EQ(S->RegardIndex, 1);
	CHECK(Idx.FindSettlement("place_nowhere") == nullptr);
	CHECK(Idx.FindSettlement("") == nullptr);

	std::vector<const Plot*> Plots;
	Idx.PlotsOf("place_hagey", Plots);
	CHECK_EQ(Plots.size(), 2u);
	Idx.PlotsOf("place_vardvik", Plots);
	CHECK_EQ(Plots.size(), 4u);
	Idx.PlotsOf("", Plots);
	CHECK(Plots.empty());
}

TEST_CASE("places: SettlementAt uses the radius, the slack and the nearest centre")
{
	Index Idx;
	REQUIRE(LoadFixtures(Idx));
	const Settlement* S = Idx.SettlementAt(84.0, -2330.0);
	REQUIRE(S != nullptr);
	CHECK_EQ_STR(S->Id, "place_vardvik");
	S = Idx.SettlementAt(-320.0, -2790.0);               // Fjallskáli, 530 m up the hill
	REQUIRE(S != nullptr);
	CHECK_EQ_STR(S->Id, "place_vardvik");
	CHECK(Idx.SettlementAt(5000.0, 5000.0) == nullptr);
	CHECK(Idx.SettlementAt(12020.0 + 100.0, 10514.0) == nullptr);        // 100 m from a 94 m camp
	S = Idx.SettlementAt(12020.0 + 100.0, 10514.0, 10.0);
	REQUIRE(S != nullptr);
	CHECK_EQ_STR(S->Id, "camp_varpa");
}

TEST_CASE("places: place fields, flags and fire heights")
{
	Index Idx;
	REQUIRE(LoadFixtures(Idx));
	const Place* C = Idx.FindPlace("cairn_vardfell");
	REQUIRE(C != nullptr);
	CHECK(C->K == Kind::Cairn);
	CHECK(C->Has(Flag::Lit));
	CHECK(!C->Has(Flag::Roof));
	CHECK_NEAR(C->FireHeightM, 5.2, 1e-12);
	CHECK_EQ_STR(C->NameId, "cairn_vardfell");
	CHECK(C->PosM == Vec3(-50.0, -3470.0, 505.0));
	const Place* A = Idx.FindPlace("place_austrvarda");
	REQUIRE(A != nullptr);
	CHECK(A->K == Kind::Landmark);
	CHECK_NEAR(A->YawDeg, -90.0, 1e-9);
	CHECK_NEAR(A->FireHeightM, 41.5, 1e-12);
	CHECK(!A->Has(Flag::Lit));
	const Place* R = Idx.FindPlace("perch_0600");
	REQUIRE(R != nullptr);
	CHECK(R->Has(Flag::Roof) && R->Has(Flag::Listen));  // "sparkly" ignored, the place kept
	CHECK_EQ(R->FireHeightM, -1.0);
	const Place* P = Idx.FindPlace("perch_0001");
	REQUIRE(P != nullptr);
	CHECK(P->PosM == Vec3(100.0, -2300.0, 20.0));        // the first perch_0001, not the duplicate
	CHECK_NEAR(P->ProminenceM, 7.5, 1e-12);
	CHECK_EQ(P->RadiusM, 3.0);
	CHECK_EQ_STR(P->IslandId, "isle_vardey");
	CHECK(Idx.FindPlace("hoard_01") == nullptr);
	CHECK(Idx.FindPlace("perch_0009") == nullptr);
}

TEST_CASE("places: Query is nearest first across buckets, filters kinds, keeps file order on ties")
{
	Index Idx;
	REQUIRE(LoadFixtures(Idx));
	std::vector<const Place*> Out;
	// 499 and 501 straddle a 500 m bucket edge; both 1 m away: file order decides
	Idx.Query(500.0, -2300.0, 2.0, KindBit(Kind::Perch), Out);
	REQUIRE(Out.size() == 2u);
	CHECK_EQ_STR(Out[0]->Id, "perch_0002");
	CHECK_EQ_STR(Out[1]->Id, "perch_0003");
	// -1 and +1 straddle the origin (floor, not truncation, picks the bucket)
	Idx.Query(0.0, 0.0, 2.0, AllKinds, Out);
	REQUIRE(Out.size() == 2u);
	CHECK_EQ_STR(Out[0]->Id, "perch_0004");
	CHECK_EQ_STR(Out[1]->Id, "perch_0005");
	Idx.Query(400.0, -2300.0, 450.0, KindBit(Kind::Perch), Out);
	REQUIRE(Out.size() == 3u);
	CHECK_EQ_STR(Out[0]->Id, "perch_0002");              // 99 m
	CHECK_EQ_STR(Out[1]->Id, "perch_0003");              // 101 m
	CHECK_EQ_STR(Out[2]->Id, "perch_0001");              // 300 m
	Idx.Query(145.0, -1480.0, 100.0, KindBit(Kind::Landmark), Out);
	CHECK(Ids(Out) == std::vector<std::string>{ "place_austrvarda" });
	Idx.Query(145.0, -1480.0, 100.0, KindBit(Kind::Perch), Out);
	CHECK(Out.empty());
	Idx.Query(145.0, -1480.0, -1.0, AllKinds, Out);
	CHECK(Out.empty());
	// height never counts: the view is 560 m up, 0 m away horizontally
	Idx.Query(0.0, -6000.0, 0.5, KindBit(Kind::Viewpoint), Out);
	CHECK_EQ(Out.size(), 1u);
	// a query wider than the world walks the filled buckets
	Idx.Query(0.0, 0.0, 1.0e9, AllKinds, Out);
	CHECK_EQ(Out.size(), 9u);
	Idx.Query(0.0, 0.0, 1.0e9, KindBit(Kind::Perch) | KindBit(Kind::Cairn), Out);
	CHECK_EQ(Out.size(), 7u);
	CHECK_EQ_STR(Out[0]->Id, "perch_0004");
}

TEST_CASE("places: Nearest")
{
	Index Idx;
	REQUIRE(LoadFixtures(Idx));
	const Place* N = Idx.Nearest(90.0, -2300.0, 1.0e9, AllKinds);
	REQUIRE(N != nullptr);
	CHECK_EQ_STR(N->Id, "perch_0001");
	N = Idx.Nearest(90.0, -2300.0, 1.0e9, KindBit(Kind::Viewpoint));
	REQUIRE(N != nullptr);
	CHECK_EQ_STR(N->Id, "view_vardey");
	CHECK(Idx.Nearest(90.0, -2300.0, 5.0, AllKinds) == nullptr);
	CHECK(Idx.Nearest(90.0, -2300.0, 1.0e9, KindBit(Kind::StoryLair)) == nullptr);
}

TEST_CASE("places: a world baked before M3 loads its plots untagged and no places")
{
	static Fixtures F;
	REQUIRE(F.bOk);
	Index Idx;
	std::string Err = "stale";
	REQUIRE(Idx.Load(nullptr, nullptr, F.World, &Err));
	CHECK(Err.empty());
	CHECK_EQ(Idx.GetPlots().size(), 7u);
	CHECK(Idx.GetPlots()[2].SettlementId.empty());
	CHECK(Idx.GetSettlements().empty());
	CHECK(Idx.GetPlaces().empty());
	CHECK_EQ(Idx.Warnings(), 1);
	std::vector<const Place*> Out;
	Idx.Query(0.0, 0.0, 1.0e6, AllKinds, Out);
	CHECK(Out.empty());
	CHECK(Idx.Nearest(0.0, 0.0, 1.0e6, AllKinds) == nullptr);
	CHECK(Idx.SettlementAt(84.0, -2330.0, 1000.0) == nullptr);
}

TEST_CASE("places: malformed files fail cleanly and leave the index empty")
{
	static Fixtures F;
	REQUIRE(F.bOk);
	Index Idx;
	std::string Err;
	Json NoVillage;
	REQUIRE(Json::Parse("{\"islands\": []}", NoVillage));
	CHECK(!Idx.Load(nullptr, nullptr, NoVillage, &Err));
	CHECK(!Err.empty());
	Json Arr;
	REQUIRE(Json::Parse("[]", Arr));
	CHECK(!Idx.Load(nullptr, nullptr, Arr, &Err));

	REQUIRE(Idx.Load(&F.Settlements, &F.PlacesDoc, F.World, &Err));
	CHECK(Idx.GetPlaces().size() > 0u);
	Json BadSet;
	REQUIRE(Json::Parse("{\"settlements\": {}}", BadSet));
	CHECK(!Idx.Load(&BadSet, &F.PlacesDoc, F.World, &Err));
	CHECK(Err.find("Settlements.json") != std::string::npos);
	CHECK(Idx.GetPlots().empty());
	CHECK(Idx.GetPlaces().empty());
	CHECK(Idx.GetSettlements().empty());
	CHECK(Idx.FindPlace("perch_0001") == nullptr);
	Json BadPlaces;
	REQUIRE(Json::Parse("{\"places\": 3}", BadPlaces));
	CHECK(!Idx.Load(&F.Settlements, &BadPlaces, F.World, &Err));
	CHECK(Err.find("Places.json") != std::string::npos);
	CHECK(Idx.FindSettlement("place_vardvik") == nullptr);
	CHECK(Idx.Load(&F.Settlements, &F.PlacesDoc, F.World, nullptr));   // a null error pointer is fine
}

TEST_CASE("places: the real World.json plots load without warnings")
{
	Json World;
	if (!ParseFile(RealDir() + "/World.json", World))
	{
		std::printf("    (no World.json in %s: skipped)\n", RealDir().c_str());
		return;
	}
	Index Idx;
	std::string Err;
	REQUIRE(Idx.Load(nullptr, nullptr, World, &Err));
	CHECK(Idx.GetPlots().size() >= 451u);
	CHECK_EQ(Idx.Warnings(), 0);
	CHECK_EQ(Idx.GetPlots().size(), World.Get("village").Size());
}

TEST_CASE("places: the real bake (Settlements.json + Places.json) when present")
{
	const std::string Dir = RealDir();
	Json World, Sets, Pl;
	if (!ParseFile(Dir + "/World.json", World) || !ParseFile(Dir + "/Settlements.json", Sets) || !ParseFile(Dir + "/Places.json", Pl))
	{
		std::printf("    (no Settlements.json/Places.json in %s yet: the integrator's bake makes them; skipped)\n", Dir.c_str());
		return;
	}
	Index Idx;
	std::string Err;
	REQUIRE_MSG(Idx.Load(&Sets, &Pl, World, &Err), Err);
	CHECK_EQ(Idx.Warnings(), 0);
	for (int I = 0; I < NumSettlements; ++I)
	{
		const Settlement* S = Idx.FindSettlement(SettlementIds[I]);
		REQUIRE_MSG(S != nullptr, std::string("missing ") + SettlementIds[I]);
		CHECK_EQ(S->RegardIndex, I);
		CHECK(S->RadiusM > 0.0);
		// every Regard settlement is found from its own centre
		const Settlement* At = Idx.SettlementAt(S->CentreM.X, S->CentreM.Y);
		CHECK(At != nullptr);
	}
	CHECK(Idx.CountOf(Kind::Perch) >= 400u);
	CHECK_EQ(Idx.CountOf(Kind::Viewpoint), World.Get("islands").Size());
	CHECK_EQ(Idx.CountOf(Kind::PictureStone), 20u);
	CHECK_EQ(Idx.CountOf(Kind::StoryLair), 3u);
	CHECK(Idx.CountOf(Kind::LairCandidate) >= 12u && Idx.CountOf(Kind::LairCandidate) <= 18u);
	CHECK(Idx.CountOf(Kind::Cairn) >= 12u);
	const Settlement* V = Idx.FindSettlement("place_vardvik");
	REQUIRE(V != nullptr);
	CHECK(V->Plots.size() >= 200u);   // (M3 round 2: houses off the ledges and high slopes, wall stubs gone: ~250)
	const Settlement* At = Idx.SettlementAt(84.0, -2330.0);   // Naust-torg
	REQUIRE(At != nullptr);
	CHECK_EQ_STR(At->Id, "place_vardvik");
	std::vector<const Place*> Near;
	Idx.Query(-60.0, -3480.0, 1500.0, KindBit(Kind::Perch) | KindBit(Kind::Viewpoint), Near);   // Varðfell
	CHECK(!Near.empty());
	for (size_t I = 1; I < Near.size(); ++I)
		CHECK(Dist2D(Near[I - 1]->PosM, Vec3(-60.0, -3480.0)) <= Dist2D(Near[I]->PosM, Vec3(-60.0, -3480.0)));
	const Place* Mor = Idx.FindPlace("cairn_vardfell");
	REQUIRE(Mor != nullptr);
	CHECK(Mor->Has(Flag::Lit));
	CHECK(Mor->FireHeightM > 0.0);
	const Place* Aus = Idx.FindPlace("place_austrvarda");
	REQUIRE(Aus != nullptr);
	CHECK(!Aus->Has(Flag::Lit));
	CHECK(Aus->FireHeightM > 30.0);
	CHECK(Idx.FindPlace("isle_mavastakkr_lair") != nullptr);
	CHECK(Idx.FindPlace("stack_snaelda_lair") != nullptr);
	CHECK(Idx.FindPlace("stack_stedji_lair") != nullptr);
	std::printf("    real bake: %zu plots, %zu settlements, %zu places\n", Idx.GetPlots().size(), Idx.GetSettlements().size(), Idx.GetPlaces().size());
}
