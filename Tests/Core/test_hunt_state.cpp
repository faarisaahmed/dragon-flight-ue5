// DragonCore::Hunt::HuntStateData: the "Hunt" save blob, version 1 (IMPL_M2; DragonHuntState.h).
// M1A wrote it as {} with no owner, so {} must still read as "nothing has happened".

#include "dtest.h"
#include "Core/DragonHuntState.h"

#include <string>

namespace H = DragonCore::Hunt;
using DragonCore::Json;

namespace
{
	bool ParseHunt(const char* Text, H::HuntStateData& Out, std::string* Err)
	{
		Json J;
		if (!Json::Parse(Text, J, Err)) return false;
		return H::HuntStateData::FromJson(J, Out, Err);
	}
}

TEST_CASE("hunt state: {} reads as defaults")
{
	H::HuntStateData D;
	D.Captures = 9;   // FromJson replaces everything
	std::string Err;
	REQUIRE_MSG(ParseHunt("{}", D, &Err), Err);
	CHECK(D == H::HuntStateData());
	CHECK_EQ(D.Captures, 0);
	CHECK_EQ(D.Escapes, 0);
	CHECK_EQ(D.LastEscapeDay, -1);
	CHECK(D.LastEscapeCamp.empty());
	CHECK(D.Camps.empty());
	CHECK(D.Heat.empty());
}

TEST_CASE("hunt state: round trip")
{
	H::HuntStateData D;
	D.Captures = 2;
	D.Escapes = 2;
	D.LastEscapeCamp = "camp_lundr";
	D.LastEscapeMethod = "ford";
	D.LastEscapeDay = 5;
	H::CampState C;
	C.bScouted = true;
	C.RackBurntDay = 4;
	C.NetsStock = 6;
	D.Camps["camp_lundr"] = C;
	D.Camps["camp_other"] = H::CampState();
	D.Heat["isle_lundr"] = 1.5;
	D.Heat["isle_x"] = 0.125;

	const std::string Text = D.ToJson().Dump();
	H::HuntStateData Back;
	std::string Err;
	REQUIRE_MSG(ParseHunt(Text.c_str(), Back, &Err), Err);
	CHECK(Back == D);
	CHECK(!(Back != D));
	// And again through the pretty form.
	H::HuntStateData Again;
	REQUIRE_MSG(ParseHunt(Back.ToJson().Dump(2).c_str(), Again, &Err), Err);
	CHECK(Again == D);

	// A default blob round-trips too, and stays small (no lastEscape).
	const Json Empty = H::HuntStateData().ToJson();
	CHECK(!Empty.Has("lastEscape"));
	H::HuntStateData E;
	REQUIRE(H::HuntStateData::FromJson(Empty, E, &Err));
	CHECK(E == H::HuntStateData());

	// Equality sees every member.
	H::HuntStateData X = D;
	X.Camps["camp_lundr"].NetsStock = 5;
	CHECK(X != D);
	X = D;
	X.Heat["isle_lundr"] = 1.0;
	CHECK(X != D);
	X = D;
	X.LastEscapeMethod = "night";
	CHECK(X != D);
}

TEST_CASE("hunt state: the documented example parses")
{
	H::HuntStateData D;
	std::string Err;
	REQUIRE_MSG(ParseHunt(R"({ "captures": 2, "escapes": 2,
		"lastEscape": { "camp": "camp_lundr", "method": "ford", "day": 5 },
		"camps": { "camp_lundr": { "scouted": true, "rackBurntDay": 4, "netsStock": 6 } },
		"heat": { "isle_lundr": 1.5 } })", D, &Err), Err);
	CHECK_EQ(D.Captures, 2);
	CHECK_EQ_STR(D.LastEscapeMethod, "ford");
	CHECK_EQ(D.LastEscapeDay, 5);
	REQUIRE(D.Camps.count("camp_lundr") == 1u);
	CHECK(D.Camps["camp_lundr"].bScouted);
	CHECK_EQ(D.Camps["camp_lundr"].RackBurntDay, 4);
	CHECK_EQ(D.Heat["isle_lundr"], 1.5);

	// Partial members keep their defaults.
	REQUIRE(ParseHunt(R"({"camps": {"c": {"scouted": true}}, "lastEscape": {"camp": "c"}})", D, &Err));
	CHECK_EQ(D.Camps["c"].NetsStock, -1);
	CHECK_EQ(D.Camps["c"].RackBurntDay, -1);
	CHECK_EQ(D.LastEscapeDay, -1);
	CHECK_EQ(D.Captures, 0);
}

TEST_CASE("hunt state: wrong types are errors")
{
	H::HuntStateData D;
	D.Captures = 7;
	std::string Err;
	const char* Bad[] =
	{
		R"({"captures": "two"})",
		R"({"escapes": true})",
		R"({"lastEscape": "camp_lundr"})",
		R"({"lastEscape": {"day": "5"}})",
		R"({"lastEscape": {"camp": 3}})",
		R"({"camps": []})",
		R"({"camps": {"c": 3}})",
		R"({"camps": {"c": {"scouted": 1}}})",
		R"({"camps": {"c": {"netsStock": "6"}}})",
		R"({"heat": {"isle": "hot"}})",
		R"({"heat": [1, 2]})",
		R"({"captures": 1e30})",
		R"([])",
		R"(3)"
	};
	for (const char* Text : Bad)
	{
		Err.clear();
		CHECK_MSG(!ParseHunt(Text, D, &Err), Text);
		CHECK_MSG(!Err.empty(), Text);
		CHECK_EQ(D.Captures, 7);   // a failed read leaves the output alone
	}
	ParseHunt(R"({"camps": {"c": {"scouted": 1}}})", D, &Err);
	CHECK(Err.find("Hunt.camps.c.scouted") != std::string::npos);
}
