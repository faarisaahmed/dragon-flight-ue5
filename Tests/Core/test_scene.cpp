// DragonCore scenes: the scene file format, anchors, the pure camera function and event windows.

#include "dtest.h"
#include "Core/DragonSceneCore.h"

#include <cstring>
#include <string>
#include <vector>

using DragonCore::Json;
using DragonCore::SceneData;
using DragonCore::Vec3;

namespace
{
	// IMPL_M1AB.md §5.5, verbatim apart from the events being out of order (the parser sorts).
	const char* const Example = R"({ "format": 1, "id": "test_scene", "duration": 9.0, "skipTo": 9.0, "letterbox": true,
	  "anchor": { "at": "home", "yaw": 0 },
	  "sky": { "hour": 17.5, "weather": "fair" },
	  "dragon": { "mode": "air", "at": [0, 600, 180], "yaw": 90, "speed": 0 },
	  "shots": [
	    { "t": 0.0, "dur": 3.0, "rail": { "from": [-60, 560, 190], "to": [-40, 580, 185] }, "lookAt": "dragon", "lookOffset": [0, 0, 2], "fov": [55, 45], "ease": "inout" },
	    { "t": 6.0, "dur": 3.0, "static": { "at": [30, 640, 210] }, "lookAt": [0, 600, 180], "fov": 35 },
	    { "t": 3.0, "dur": 3.0, "orbit": { "centre": "dragon", "radius": 22, "height": 5, "from": 200, "to": 260 }, "fov": 40 } ],
	  "events": [ { "t": 3.2, "say": "d.test.scene_02" }, { "t": 0.4, "say": "d.test.scene_01" },
	              { "t": 8.2, "fade": { "to": 1, "dur": 0.6 } }, { "t": 8.9, "fade": { "to": 0, "dur": 0.4 } } ] })";

	bool ParseScene(const std::string& Text, SceneData& Out, std::vector<std::string>& Errors)
	{
		Json J;
		std::string Err;
		if (!Json::Parse(Text, J, &Err))
		{
			Errors.push_back(Err);
			return false;
		}
		return SceneData::FromJson(J, Out, "scenes/x.json", Errors);
	}

	/** A one-shot scene around the given shot JSON. */
	std::string OneShot(const std::string& Shot, const std::string& Extra = std::string())
	{
		return std::string(R"({"format":1,"id":"s","duration":10,"shots":[)") + Shot + "]" + Extra + "}";
	}

	std::string Join(const std::vector<std::string>& V)
	{
		std::string Out;
		for (size_t I = 0; I < V.size(); ++I) Out += (I ? " | " : "") + V[I];
		return Out;
	}

	bool Has(const std::vector<std::string>& V, const std::string& Needle)
	{
		for (const std::string& S : V)
			if (S.find(Needle) != std::string::npos) return true;
		return false;
	}

	bool Near(const Vec3& A, const Vec3& B, double Tol = 1e-9)
	{
		return std::fabs(A.X - B.X) <= Tol && std::fabs(A.Y - B.Y) <= Tol && std::fabs(A.Z - B.Z) <= Tol;
	}

	std::string Show(const Vec3& V)
	{
		char B[128];
		std::snprintf(B, sizeof(B), "(%.9g, %.9g, %.9g)", V.X, V.Y, V.Z);
		return B;
	}
}

// =================================================================================================
// Parsing
// =================================================================================================

TEST_CASE("scene: the documented example parses completely")
{
	SceneData S;
	std::vector<std::string> Errors;
	REQUIRE_MSG(ParseScene(Example, S, Errors), Join(Errors));
	CHECK_EQ_STR(S.Id, "test_scene");
	CHECK_NEAR(S.DurationS, 9.0, 0.0);
	CHECK_NEAR(S.SkipToS, 9.0, 0.0);
	CHECK(S.bLetterbox);
	CHECK_EQ_STR(S.AnchorRef, "home");
	CHECK(!S.bAnchorLiteral);
	CHECK_NEAR(S.AnchorYawDeg, 0.0, 0.0);
	CHECK(S.bHasSky);
	CHECK_NEAR(S.Hour, 17.5, 0.0);
	CHECK_EQ_STR(S.Weather, "fair");
	CHECK_EQ_STR(S.Dragon.Mode, "air");
	CHECK(S.Dragon.At == Vec3(0, 600, 180));
	CHECK_NEAR(S.Dragon.YawDeg, 90.0, 0.0);
	CHECK_NEAR(S.Dragon.SpeedMS, 0.0, 0.0);

	REQUIRE(S.Shots.size() == 3u);
	// sorted by start time
	CHECK_NEAR(S.Shots[0].StartS, 0.0, 0.0);
	CHECK_NEAR(S.Shots[1].StartS, 3.0, 0.0);
	CHECK_NEAR(S.Shots[2].StartS, 6.0, 0.0);

	const auto& Rail = S.Shots[0];
	CHECK(Rail.Mode == DragonCore::ShotMode::Rail);
	CHECK(Rail.From == Vec3(-60, 560, 190));
	CHECK(Rail.To == Vec3(-40, 580, 185));
	CHECK(Rail.bLookAtDragon);
	CHECK(Rail.LookOffset == Vec3(0, 0, 2));
	CHECK_NEAR(Rail.FovFrom, 55.0, 0.0);
	CHECK_NEAR(Rail.FovTo, 45.0, 0.0);
	CHECK(Rail.Ease == DragonCore::SceneEase::InOut);
	CHECK_NEAR(Rail.DurS, 3.0, 0.0);

	const auto& Orbit = S.Shots[1];
	CHECK(Orbit.Mode == DragonCore::ShotMode::Orbit);
	CHECK(Orbit.bOrbitDragon);
	CHECK_NEAR(Orbit.OrbitRadius, 22.0, 0.0);
	CHECK_NEAR(Orbit.OrbitHeight, 5.0, 0.0);
	CHECK_NEAR(Orbit.OrbitFromDeg, 200.0, 0.0);
	CHECK_NEAR(Orbit.OrbitToDeg, 260.0, 0.0);
	CHECK_NEAR(Orbit.FovFrom, 40.0, 0.0);
	CHECK_NEAR(Orbit.FovTo, 40.0, 0.0);
	CHECK(Orbit.bLookAtDragon);
	CHECK(Orbit.LookOffset == Vec3(0, 0, 1.5));   // the default

	const auto& Still = S.Shots[2];
	CHECK(Still.Mode == DragonCore::ShotMode::Static);
	CHECK(Still.From == Vec3(30, 640, 210));
	CHECK(!Still.bLookAtDragon);
	CHECK(Still.LookAt == Vec3(0, 600, 180));
	CHECK_NEAR(Still.FovFrom, 35.0, 0.0);

	REQUIRE(S.Events.size() == 4u);
	CHECK_EQ_STR(S.Events[0].Type, "say");
	CHECK_EQ_STR(S.Events[0].Id, "d.test.scene_01");
	CHECK_NEAR(S.Events[0].AtS, 0.4, 0.0);
	CHECK_EQ_STR(S.Events[1].Id, "d.test.scene_02");
	CHECK_EQ_STR(S.Events[2].Type, "fade");
	CHECK_NEAR(S.Events[2].Value, 1.0, 0.0);
	CHECK_NEAR(S.Events[2].DurS, 0.6, 0.0);
	CHECK_NEAR(S.Events[3].Value, 0.0, 0.0);
	CHECK_NEAR(S.Events[3].DurS, 0.4, 0.0);
	CHECK(S.Events[2].Raw.Has("fade"));
}

TEST_CASE("scene: defaults when optional parts are missing")
{
	SceneData S;
	std::vector<std::string> Errors;
	REQUIRE_MSG(ParseScene(OneShot(R"({"t":0,"dur":2,"static":{"at":[1,2]}})"), S, Errors), Join(Errors));
	CHECK_EQ_STR(S.AnchorRef, "dragon");
	CHECK(!S.bHasSky);
	CHECK(S.Weather.empty());
	CHECK_EQ_STR(S.Dragon.Mode, "keep");
	CHECK_NEAR(S.SkipToS, -1.0, 0.0);
	CHECK(S.bLetterbox);
	CHECK(S.Events.empty());
	REQUIRE(S.Shots.size() == 1u);
	CHECK(S.Shots[0].From == Vec3(1, 2, 0));       // [x, y]: z = 0
	CHECK(S.Shots[0].bLookAtDragon);
	CHECK(S.Shots[0].Ease == DragonCore::SceneEase::InOut);
	CHECK_NEAR(S.Shots[0].FovFrom, 50.0, 0.0);
}

TEST_CASE("scene: every anchor form")
{
	const char* Forms[] = { R"("dragon")", R"("home")", R"("spawn")", R"("isle:isle_vardey")" };
	for (const char* F : Forms)
	{
		SceneData S;
		std::vector<std::string> Errors;
		const std::string Extra = std::string(R"(,"anchor":{"at":)") + F + R"(,"yaw":45})";
		REQUIRE_MSG(ParseScene(OneShot(R"({"t":0,"dur":1,"static":{"at":[0,0,0]}})", Extra), S, Errors), Join(Errors));
		std::string Expect = F;
		CHECK_EQ_STR(S.AnchorRef, Expect.substr(1, Expect.size() - 2));
		CHECK(!S.bAnchorLiteral);
		CHECK_NEAR(S.AnchorYawDeg, 45.0, 0.0);
	}
	SceneData S;
	std::vector<std::string> Errors;
	REQUIRE_MSG(ParseScene(OneShot(R"({"t":0,"dur":1,"static":{"at":[0,0,0]}})", R"(,"anchor":{"at":[100,-5300,12]})"), S, Errors), Join(Errors));
	CHECK(S.bAnchorLiteral);
	CHECK(S.AnchorLiteral == Vec3(100, -5300, 12));

	Errors.clear();
	CHECK(!ParseScene(OneShot(R"({"t":0,"dur":1,"static":{"at":[0,0,0]}})", R"(,"anchor":{"at":"pt:lair"})"), S, Errors));
	CHECK_MSG(Has(Errors, "anchor: 'at' must be"), Join(Errors));
	Errors.clear();
	CHECK(!ParseScene(OneShot(R"({"t":0,"dur":1,"static":{"at":[0,0,0]}})", R"(,"anchor":{"at":"isle:"})"), S, Errors));
}

TEST_CASE("scene: orbit, lookAt and fov forms")
{
	SceneData S;
	std::vector<std::string> Errors;
	REQUIRE_MSG(ParseScene(OneShot(R"({"t":0,"dur":2,"orbit":{"centre":[5,6,7],"radius":10}})"), S, Errors), Join(Errors));
	const auto& O = S.Shots[0];
	CHECK(!O.bOrbitDragon);
	CHECK(O.OrbitCentre == Vec3(5, 6, 7));
	CHECK(!O.bLookAtDragon);                       // a fixed centre is looked at by default
	CHECK(O.LookAt == Vec3(5, 6, 7));

	REQUIRE_MSG(ParseScene(OneShot(R"({"t":0,"dur":2,"orbit":{"centre":[5,6,7]},"lookAt":"dragon","fov":[30,60],"ease":"linear"})"), S, Errors), Join(Errors));
	CHECK(S.Shots[0].bLookAtDragon);
	CHECK_NEAR(S.Shots[0].FovFrom, 30.0, 0.0);
	CHECK_NEAR(S.Shots[0].FovTo, 60.0, 0.0);
	CHECK(S.Shots[0].Ease == DragonCore::SceneEase::Linear);

	REQUIRE_MSG(ParseScene(OneShot(R"({"t":0,"dur":2,"orbit":{}})"), S, Errors), Join(Errors));
	CHECK(S.Shots[0].bOrbitDragon);                // no centre: the dragon
}

TEST_CASE("scene: dragon modes and event kinds")
{
	SceneData S;
	std::vector<std::string> Errors;
	const char* Shot = R"({"t":0,"dur":5,"static":{"at":[0,0,0]}})";
	REQUIRE_MSG(ParseScene(OneShot(Shot, R"(,"dragon":{"mode":"ground","at":[1,2,0],"yaw":-30})"), S, Errors), Join(Errors));
	CHECK_EQ_STR(S.Dragon.Mode, "ground");
	CHECK(S.Dragon.At == Vec3(1, 2, 0));
	CHECK_NEAR(S.Dragon.YawDeg, -30.0, 0.0);
	REQUIRE_MSG(ParseScene(OneShot(Shot, R"(,"dragon":{"mode":"keep"})"), S, Errors), Join(Errors));
	CHECK_EQ_STR(S.Dragon.Mode, "keep");

	REQUIRE_MSG(ParseScene(OneShot(Shot, R"(,"events":[{"t":2,"log":"hello"},{"t":1,"letterbox":{"to":0,"dur":0.5}},{"t":1,"fade":{"to":0.5}},{"t":3,"dragon":{"mode":"air","at":[0,10,20],"speed":30}}])"), S, Errors), Join(Errors));
	REQUIRE(S.Events.size() == 4u);
	CHECK_EQ_STR(S.Events[0].Type, "letterbox");   // equal times keep file order
	CHECK_NEAR(S.Events[0].Value, 0.0, 0.0);
	CHECK_NEAR(S.Events[0].DurS, 0.5, 0.0);
	CHECK_EQ_STR(S.Events[1].Type, "fade");
	CHECK_NEAR(S.Events[1].DurS, 0.0, 0.0);
	CHECK_EQ_STR(S.Events[2].Type, "log");
	CHECK_EQ_STR(S.Events[2].Id, "hello");
	CHECK_EQ_STR(S.Events[3].Type, "dragon");
	CHECK_NEAR(S.Events[3].Raw["dragon"].Num("speed"), 30.0, 0.0);

	// M5: the story's own events (IMPL_M5 §3.4)
	REQUIRE_MSG(ParseScene(OneShot(Shot, R"(,"events":[{"t":0.5,"sfx":"horn_lyngey"},{"t":1,"cast":{"id":"npc_mor","at":[3,0,0],"act":"tend","to":[6,0,0],"speed":1.2}},)"
		R"({"t":2,"beacon":{"id":"place_austrvarda","lit":true}},{"t":3,"music":"wonder"},{"t":4,"uncast":"*"}])"), S, Errors), Join(Errors));
	REQUIRE(S.Events.size() == 5u);
	CHECK_EQ_STR(S.Events[0].Type, "sfx");
	CHECK_EQ_STR(S.Events[0].Id, "horn_lyngey");
	CHECK_EQ_STR(S.Events[1].Type, "cast");
	CHECK_EQ_STR(S.Events[1].Id, "npc_mor");
	CHECK_EQ_STR(S.Events[2].Id, "place_austrvarda");
	CHECK_NEAR(S.Events[2].Value, 1.0, 0.0);
	CHECK_EQ_STR(S.Events[3].Id, "wonder");
	CHECK_EQ_STR(S.Events[4].Id, "*");
	CHECK(!ParseScene(OneShot(Shot, R"(,"events":[{"t":1,"cast":{"at":[0,0,0]}}])"), S, Errors));          // no id
	CHECK(!ParseScene(OneShot(Shot, R"(,"events":[{"t":1,"dragon":{"mode":"swim","at":[0,0,0]}}])"), S, Errors));
	// M5 anchors: lair and place references
	REQUIRE_MSG(ParseScene(R"({"format":1,"id":"a","duration":5,"anchor":{"at":"lair:shelter_kistan.mouth","yaw":180},"shots":[)" + std::string(Shot) + "]}", S, Errors), Join(Errors));
	CHECK_EQ_STR(S.AnchorRef, "lair:shelter_kistan.mouth");
	REQUIRE_MSG(ParseScene(R"({"format":1,"id":"a","duration":5,"anchor":{"at":"place:cairn_vardfell"},"shots":[)" + std::string(Shot) + "]}", S, Errors), Join(Errors));
	CHECK_EQ_STR(S.AnchorRef, "place:cairn_vardfell");
	// FIX_Pass2: a lamp held for the scene (the hood-man's lantern), and its "off"
	REQUIRE_MSG(ParseScene(OneShot(Shot, R"(,"events":[{"t":0,"lamp":{"at":[-3.6,9.6,1],"cd":55,"r":16,"color":[1,0.62,0.32]}},{"t":3,"lamp":{"off":true}}])"), S, Errors), Join(Errors));
	REQUIRE(S.Events.size() == 2u);
	CHECK_EQ_STR(S.Events[0].Type, "lamp");
	CHECK_EQ_STR(S.Events[0].Id, "on");
	CHECK_NEAR(S.Events[0].Raw["lamp"].Num("cd"), 55.0, 0.0);
	CHECK_EQ_STR(S.Events[1].Id, "off");
	CHECK(!ParseScene(OneShot(Shot, R"(,"events":[{"t":0,"lamp":{"cd":55}}])"), S, Errors));                  // no 'at'
	CHECK(!ParseScene(OneShot(Shot, R"(,"events":[{"t":0,"lamp":{"at":[0,0,1],"cd":9000}}])"), S, Errors));   // too bright
	CHECK(!ParseScene(OneShot(Shot, R"(,"events":[{"t":0,"lamp":{"at":[0,0,1],"glow":1}}])"), S, Errors));    // unknown key
}

TEST_CASE("scene: errors are specific and reject the file")
{
	SceneData S;
	std::vector<std::string> E;
	const std::string Good = R"({"t":0,"dur":2,"static":{"at":[0,0,0]}})";

	CHECK(!ParseScene(OneShot(Good, R"(,"music":"x")"), S, E));
	CHECK_MSG(Has(E, "unknown key 'music'"), Join(E));
	E.clear();
	CHECK(!ParseScene(OneShot(R"({"t":0,"dur":2,"static":{"at":[0,0,0]},"rail":{"from":[0,0,0],"to":[1,1,1]}})"), S, E));
	CHECK_MSG(Has(E, "shots[0]: needs exactly one of"), Join(E));
	E.clear();
	CHECK(!ParseScene(OneShot(R"({"t":0,"dur":2,"static":{"at":[0,0,0]},"fov":200})"), S, E));
	CHECK_MSG(Has(E, "'fov' must be"), Join(E));
	E.clear();
	CHECK(!ParseScene(OneShot(R"({"t":0,"dur":2,"static":{"at":[0,0,0]},"ease":"bounce"})"), S, E));
	CHECK_MSG(Has(E, "'ease' must be"), Join(E));
	E.clear();
	CHECK(!ParseScene(OneShot(R"({"t":0,"dur":0,"rail":{"from":[0,0,0]}})"), S, E));
	CHECK_MSG(Has(E, "'dur' must be a positive number"), Join(E));
	CHECK_MSG(Has(E, "rail: 'to' must be"), Join(E));
	E.clear();
	CHECK(!ParseScene(OneShot(Good, R"(,"events":[{"t":1,"say":"a","log":"b"}])"), S, E));
	CHECK_MSG(Has(E, "events[0]: needs exactly one of"), Join(E));
	E.clear();
	CHECK(!ParseScene(OneShot(Good, R"(,"events":[{"t":11,"say":"a"}])"), S, E));
	CHECK_MSG(Has(E, "'t' must be a number 0..duration"), Join(E));
	E.clear();
	CHECK(!ParseScene(OneShot(Good, R"(,"events":[{"t":1,"fade":{"to":2}}])"), S, E));
	CHECK_MSG(Has(E, "'to' must be a number 0..1"), Join(E));
	E.clear();
	CHECK(!ParseScene(OneShot(Good, R"(,"dragon":{"mode":"fly","at":[0,0,0]})"), S, E));
	CHECK_MSG(Has(E, "'mode' must be"), Join(E));
	E.clear();
	CHECK(!ParseScene(OneShot(Good, R"(,"dragon":{"mode":"air"})"), S, E));
	CHECK_MSG(Has(E, "dragon: 'at' must be"), Join(E));
	E.clear();
	CHECK(!ParseScene(OneShot(Good, R"(,"sky":{"hour":30,"weather":"hail"})"), S, E));
	CHECK_MSG(Has(E, "'hour' must be"), Join(E));
	CHECK_MSG(Has(E, "'weather' must be"), Join(E));
	E.clear();
	CHECK(!ParseScene(R"({"format":1,"id":"s","duration":10,"shots":[]})", S, E));
	CHECK_MSG(Has(E, "'shots' must be a non-empty array"), Join(E));
	E.clear();
	CHECK(!ParseScene(R"({"format":2,"duration":-1,"shots":[{"t":0,"dur":1,"static":{"at":[0,0,0]}}]})", S, E));
	CHECK_MSG(Has(E, "'format' must be 1"), Join(E));
	CHECK_MSG(Has(E, "'id' must be"), Join(E));
	CHECK_MSG(Has(E, "'duration' must be"), Join(E));
	CHECK_MSG(Has(E, "scenes/x.json: "), Join(E));
}

// =================================================================================================
// Maths
// =================================================================================================

TEST_CASE("scene: easing curves")
{
	using DragonCore::ApplyEase;
	using DragonCore::SceneEase;
	CHECK_NEAR(ApplyEase(SceneEase::Linear, 0.25), 0.25, 1e-12);
	CHECK_NEAR(ApplyEase(SceneEase::In, 0.5), 0.25, 1e-12);
	CHECK_NEAR(ApplyEase(SceneEase::Out, 0.5), 0.75, 1e-12);
	CHECK_NEAR(ApplyEase(SceneEase::InOut, 0.5), 0.5, 1e-12);
	CHECK_NEAR(ApplyEase(SceneEase::InOut, 0.25), 0.15625, 1e-12);
	for (SceneEase E : { SceneEase::Linear, SceneEase::In, SceneEase::Out, SceneEase::InOut })
	{
		CHECK_NEAR(ApplyEase(E, 0.0), 0.0, 0.0);
		CHECK_NEAR(ApplyEase(E, 1.0), 1.0, 0.0);
		CHECK_NEAR(ApplyEase(E, -3.0), 0.0, 0.0);   // clamped
		CHECK_NEAR(ApplyEase(E, 7.0), 1.0, 0.0);
	}
	CHECK(DragonCore::EaseFromName("out") == SceneEase::Out);
	CHECK(DragonCore::EaseFromName("whatever") == SceneEase::InOut);
}

TEST_CASE("scene: anchor to world at yaw 0 and 90 (UE axes: X east, Y south)")
{
	const Vec3 A(100, 200, 10);
	CHECK(Near(DragonCore::AnchorToWorld(Vec3(10, 2, 3), A, 0.0), Vec3(110, 202, 13)));
	// Facing +Y (south): forward is +Y, his right is -X (west).
	const Vec3 F = DragonCore::AnchorToWorld(Vec3(10, 0, 0), A, 90.0);
	CHECK_MSG(Near(F, Vec3(100, 210, 10)), Show(F));
	const Vec3 R = DragonCore::AnchorToWorld(Vec3(0, 10, 5), A, 90.0);
	CHECK_MSG(Near(R, Vec3(90, 200, 15)), Show(R));
	const Vec3 B = DragonCore::AnchorToWorld(Vec3(10, 0, 0), A, -90.0);   // facing north (-Y)
	CHECK_MSG(Near(B, Vec3(100, 190, 10)), Show(B));
}

TEST_CASE("scene: rail interpolates with its ease, fov too")
{
	SceneData S;
	std::vector<std::string> Errors;
	REQUIRE_MSG(ParseScene(OneShot(R"({"t":1,"dur":2,"rail":{"from":[0,0,0],"to":[10,0,0]},"lookAt":[0,50,0],"fov":[60,40],"ease":"linear"},
	                                  {"t":3,"dur":4,"rail":{"from":[0,0,0],"to":[0,100,0]},"lookAt":[0,50,0],"ease":"in"})"), S, Errors), Join(Errors));
	const Vec3 Anchor(1000, 2000, 50), Dragon(0, 0, 0);
	auto P = DragonCore::EvaluateCamera(S, 2.0, Anchor, 0.0, Dragon);
	CHECK_EQ(P.ShotIndex, 0);
	CHECK_MSG(Near(P.PosM, Vec3(1005, 2000, 50)), Show(P.PosM));
	CHECK_NEAR(P.FovDeg, 50.0, 1e-12);
	CHECK_MSG(Near(P.LookAtM, Vec3(1000, 2050, 50)), Show(P.LookAtM));
	// ease "in" at half time: 25 % of the way
	P = DragonCore::EvaluateCamera(S, 5.0, Anchor, 0.0, Dragon);
	CHECK_EQ(P.ShotIndex, 1);
	CHECK_MSG(Near(P.PosM, Vec3(1000, 2025, 50)), Show(P.PosM));
	// before the first shot: the first one's start; after the last: the last one's end
	P = DragonCore::EvaluateCamera(S, 0.0, Anchor, 0.0, Dragon);
	CHECK_EQ(P.ShotIndex, -1);
	CHECK_MSG(Near(P.PosM, Vec3(1000, 2000, 50)), Show(P.PosM));
	CHECK_NEAR(P.FovDeg, 60.0, 1e-12);
	P = DragonCore::EvaluateCamera(S, 99.0, Anchor, 0.0, Dragon);
	CHECK_EQ(P.ShotIndex, -1);
	CHECK_MSG(Near(P.PosM, Vec3(1000, 2100, 50)), Show(P.PosM));
	// the anchor's yaw turns the whole rail
	P = DragonCore::EvaluateCamera(S, 2.0, Anchor, 90.0, Dragon);
	CHECK_MSG(Near(P.PosM, Vec3(1000, 2005, 50)), Show(P.PosM));
}

TEST_CASE("scene: orbit angles are in the anchor frame, round the dragon")
{
	SceneData S;
	std::vector<std::string> Errors;
	REQUIRE_MSG(ParseScene(OneShot(R"({"t":0,"dur":2,"orbit":{"centre":"dragon","radius":10,"height":5,"from":0,"to":90},"ease":"linear","lookOffset":[0,0,0]})"), S, Errors), Join(Errors));
	const Vec3 Dragon(100, 100, 50), Anchor(0, 0, 0);
	auto P = DragonCore::EvaluateCamera(S, 0.0, Anchor, 0.0, Dragon);
	CHECK_MSG(Near(P.PosM, Vec3(110, 100, 55)), Show(P.PosM));      // 0 deg: in front along the anchor's forward
	CHECK_MSG(Near(P.LookAtM, Dragon), Show(P.LookAtM));
	P = DragonCore::EvaluateCamera(S, 2.0, Anchor, 0.0, Dragon);
	CHECK_MSG(Near(P.PosM, Vec3(100, 110, 55)), Show(P.PosM));      // 90 deg: to the anchor's right
	P = DragonCore::EvaluateCamera(S, 1.0, Anchor, 0.0, Dragon);
	const double H = 10.0 * std::sqrt(0.5);
	CHECK_MSG(Near(P.PosM, Vec3(100 + H, 100 + H, 55)), Show(P.PosM));
	P = DragonCore::EvaluateCamera(S, 0.0, Anchor, 90.0, Dragon);
	CHECK_MSG(Near(P.PosM, Vec3(100, 110, 55)), Show(P.PosM));      // anchor turned 90: forward is +Y
	// the camera follows the dragon it orbits
	P = DragonCore::EvaluateCamera(S, 0.0, Anchor, 0.0, Vec3(0, 0, 0));
	CHECK_MSG(Near(P.PosM, Vec3(10, 0, 5)), Show(P.PosM));
}

TEST_CASE("scene: the same T gives the identical pose (determinism)")
{
	SceneData S;
	std::vector<std::string> Errors;
	REQUIRE_MSG(ParseScene(Example, S, Errors), Join(Errors));
	const Vec3 Anchor(-321.5, -5850.25, 0.0), Dragon(-321.5, -5250.25, 180.0);
	const double Ts[] = { 1.0, 4.5, 7.5 };   // the AutoShot frames
	for (double T : Ts)
	{
		const auto A = DragonCore::EvaluateCamera(S, T, Anchor, 37.0, Dragon);
		// Evaluate other times in between: nothing may carry over.
		for (double U = 0.0; U < 9.0; U += 0.37) (void)DragonCore::EvaluateCamera(S, U, Anchor, 37.0, Dragon);
		const auto B = DragonCore::EvaluateCamera(S, T, Anchor, 37.0, Dragon);
		CHECK(std::memcmp(&A.PosM, &B.PosM, sizeof(Vec3)) == 0);
		CHECK(std::memcmp(&A.LookAtM, &B.LookAtM, sizeof(Vec3)) == 0);
		CHECK(std::memcmp(&A.FovDeg, &B.FovDeg, sizeof(double)) == 0);
		CHECK_EQ(A.ShotIndex, B.ShotIndex);
	}
	CHECK_EQ(DragonCore::EvaluateCamera(S, 1.0, Anchor, 37.0, Dragon).ShotIndex, 0);
	CHECK_EQ(DragonCore::EvaluateCamera(S, 4.5, Anchor, 37.0, Dragon).ShotIndex, 1);
	CHECK_EQ(DragonCore::EvaluateCamera(S, 7.5, Anchor, 37.0, Dragon).ShotIndex, 2);
	// rail at its start in the example (fov 55 -> 45 over the shot)
	const auto Start = DragonCore::EvaluateCamera(S, 0.0, Vec3(), 0.0, Vec3(0, 600, 180));
	CHECK_MSG(Near(Start.PosM, Vec3(-60, 560, 190)), Show(Start.PosM));
	CHECK_MSG(Near(Start.LookAtM, Vec3(0, 600, 182)), Show(Start.LookAtM));
	CHECK_NEAR(Start.FovDeg, 55.0, 1e-12);
}

TEST_CASE("scene: events fire in (T0, T1], T0 < 0 includes events at 0")
{
	SceneData S;
	std::vector<std::string> Errors;
	REQUIRE_MSG(ParseScene(OneShot(R"({"t":0,"dur":10,"static":{"at":[0,0,0]}})",
	                               R"(,"events":[{"t":2,"log":"c"},{"t":0,"log":"a"},{"t":1,"log":"b"},{"t":1,"log":"b2"}])"), S, Errors), Join(Errors));
	std::vector<const DragonCore::SceneEvent*> Out;
	auto Ids = [&Out]()
	{
		std::string R;
		for (const auto* E : Out) R += E->Id + ",";
		return R;
	};
	DragonCore::EventsBetween(S, -1.0, 0.0, Out);
	CHECK_EQ_STR(Ids(), "a,");
	DragonCore::EventsBetween(S, 0.0, 0.0, Out);
	CHECK_EQ_STR(Ids(), "");
	DragonCore::EventsBetween(S, 0.0, 1.0, Out);
	CHECK_EQ_STR(Ids(), "b,b2,");
	DragonCore::EventsBetween(S, 1.0, 1.5, Out);
	CHECK_EQ_STR(Ids(), "");
	DragonCore::EventsBetween(S, 1.0, 2.0, Out);
	CHECK_EQ_STR(Ids(), "c,");
	DragonCore::EventsBetween(S, -0.001, 10.0, Out);
	CHECK_EQ_STR(Ids(), "a,b,b2,c,");
	// Consecutive windows see every event exactly once.
	std::string All;
	for (double T = -0.05; T < 3.0; T += 0.05)
	{
		DragonCore::EventsBetween(S, T, T + 0.05, Out);
		All += Ids();
	}
	CHECK_EQ_STR(All, "a,b,b2,c,");
}
