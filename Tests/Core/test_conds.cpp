// DragonCore story conditions (DragonCondEval.h): parsing, the "held" rewrite, timers, every type.

#include "dtest.h"
#include "Core/DragonCondEval.h"
#include "Core/DragonSaveBlob.h"

#include <map>
#include <set>
#include <string>

using DragonCore::Cond;
using DragonCore::CondEnv;
using DragonCore::CondState;
using DragonCore::CondType;
using DragonCore::Json;
using DragonCore::Vec3;

namespace
{
	/** A world whose every reading is a plain member the test sets. */
	struct World final : DragonCore::StoryContext
	{
		Vec3 Pos;
		double Agl = 0.0, Speed = 0.0, Hour = 12.0;
		bool bGround = true, bSwim = false, bInteract = false, bScene = false, bLine = false;
		std::map<std::string, int> Flags;
		std::map<std::string, double> Regard;
		int Kin = 0;
		std::set<std::string> Discovered;

		Vec3 DragonPosM() const override { return Pos; }
		double DragonAglM() const override { return Agl; }
		double DragonSpeedMS() const override { return Speed; }
		bool IsGrounded() const override { return bGround; }
		bool IsSwimming() const override { return bSwim; }
		double HourOfDay() const override { return Hour; }
		bool IsInteractDown() const override { return bInteract; }
		int GetFlag(const std::string& Name) const override { const auto It = Flags.find(Name); return It == Flags.end() ? 0 : It->second; }
		double GetRegard(const std::string& Id) const override { const auto It = Regard.find(Id); return It == Regard.end() ? 0.0 : It->second; }
		int CountKin() const override { return Kin; }
		bool IsDiscovered(const std::string& Id) const override { return Discovered.count(Id) > 0; }
		bool IsScenePlaying() const override { return bScene; }
		bool IsLinePlaying() const override { return bLine; }
		bool ResolvePoint(const std::string& Ref, Vec3& Out) const override
		{
			if (Ref == "home") { Out = Vec3(10.0, -5850.0); return true; }
			if (Ref == "isle:isle_vardey") { Out = Vec3(0.0, -5850.0); return true; }
			return false;
		}
	};

	Cond Parse(const char* Text, std::string* OutErr = nullptr)
	{
		Json J;
		std::string Err;
		Cond C;
		if (!Json::Parse(Text, J, &Err)) { std::printf("bad test JSON: %s\n", Err.c_str()); return C; }
		if (!Cond::FromJson(J, C, &Err) && OutErr) *OutErr = Err;
		if (OutErr && Err.empty()) OutErr->clear();
		DragonCore::AssignSlots(C);
		return C;
	}

	bool Fails(const char* Text, const char* Needle, std::string& OutErr)
	{
		Json J;
		Cond C;
		OutErr.clear();
		if (!Json::Parse(Text, J)) { OutErr = "bad test JSON"; return false; }
		if (Cond::FromJson(J, C, &OutErr)) { OutErr = "parsed but should not have"; return false; }
		return OutErr.find(Needle) != std::string::npos;
	}

	struct Fixture
	{
		World W;
		DragonCore::Save::StoryStateData Story;
		std::map<std::string, Vec3> Points{ { "cairn", Vec3(100.0, 0.0, 0.0) } };
		CondEnv Env() const
		{
			CondEnv E;
			E.World = &W;
			E.Story = &Story;
			E.Points = &Points;
			return E;
		}
		bool Eval(const Cond& C, double Dt = 0.0)
		{
			CondState S;
			S.Reset(8);
			return DragonCore::Evaluate(C, Env(), S, Dt);
		}
	};
}

TEST_CASE("conds: near, horizontal only, with aglMax and point references")
{
	Fixture F;
	const Cond C = Parse(R"({"near":{"at":"pt:cairn","r":50,"aglMax":30}})");
	REQUIRE(C.Type == CondType::Near);
	F.W.Pos = Vec3(140.0, 0.0, 500.0);   // 40 m away horizontally, 500 m up: height is aglMax's business
	F.W.Agl = 10.0;
	CHECK(F.Eval(C));
	F.W.Agl = 31.0;
	CHECK(!F.Eval(C));
	F.W.Agl = 0.0;
	F.W.Pos = Vec3(151.0, 0.0, 0.0);
	CHECK(!F.Eval(C));

	const Cond Lit = Parse(R"({"near":{"at":[0,0],"r":5}})");
	F.W.Pos = Vec3(3.0, 4.0, 0.0);
	CHECK(F.Eval(Lit));
	const Cond Home = Parse(R"({"near":{"at":"home","r":1}})");
	F.W.Pos = Vec3(10.0, -5850.5, 0.0);
	CHECK(F.Eval(Home));
	const Cond Isle = Parse(R"({"near":{"at":"isle:isle_vardey","r":1}})");
	CHECK(!F.Eval(Isle));
	// unresolvable points are false, not a crash
	const Cond Missing = Parse(R"({"near":{"at":"pt:nowhere","r":1000000}})");
	CHECK(!F.Eval(Missing));
	const Cond Spawn = Parse(R"({"near":{"at":"spawn","r":1000000}})");
	CHECK(!F.Eval(Spawn));
}

TEST_CASE("conds: movement and state types")
{
	Fixture F;
	F.W.Agl = 25.0;
	F.W.Speed = 12.0;
	CHECK(F.Eval(Parse(R"({"aglMax":30})")));
	CHECK(!F.Eval(Parse(R"({"aglMax":20})")));
	CHECK(F.Eval(Parse(R"({"aglMin":25})")));
	CHECK(!F.Eval(Parse(R"({"aglMin":26})")));
	CHECK(F.Eval(Parse(R"({"speedMax":12})")));
	CHECK(!F.Eval(Parse(R"({"speedMin":13})")));
	CHECK(F.Eval(Parse(R"({"speedMin":11})")));

	F.W.bGround = true;
	CHECK(F.Eval(Parse(R"({"grounded":true})")));
	CHECK(!F.Eval(Parse(R"({"grounded":false})")));
	CHECK(!F.Eval(Parse(R"({"airborne":true})")));
	F.W.bGround = false;
	CHECK(F.Eval(Parse(R"({"airborne":true})")));
	CHECK(F.Eval(Parse(R"({"swimming":false})")));
	F.W.bSwim = true;
	CHECK(F.Eval(Parse(R"({"swimming":true})")));
	CHECK(!F.Eval(Parse(R"({"interact":true})")));
	F.W.bInteract = true;
	CHECK(F.Eval(Parse(R"({"interact":true})")));
	CHECK(F.Eval(Parse(R"({"always":true})")));
	CHECK(!F.Eval(Parse(R"({"never":true})")));
}

TEST_CASE("conds: logic, and no short circuit")
{
	Fixture F;
	CHECK(F.Eval(Parse(R"({"all":[{"always":true},{"always":true}]})")));
	CHECK(!F.Eval(Parse(R"({"all":[{"always":true},{"never":true}]})")));
	CHECK(F.Eval(Parse(R"({"any":[{"never":true},{"always":true}]})")));
	CHECK(!F.Eval(Parse(R"({"any":[]})")));
	CHECK(F.Eval(Parse(R"({"all":[]})")));
	CHECK(F.Eval(Parse(R"({"not":{"never":true}})")));

	// A Held behind a false sibling of an "any" must still count time.
	Cond C = Parse(R"({"any":[{"always":true},{"held":{"s":1,"cond":{"always":true}}}]})");
	CondState S;
	S.Reset(DragonCore::AssignSlots(C));
	for (int i = 0; i < 10; ++i) DragonCore::Evaluate(C, F.Env(), S, 0.1);
	CHECK_NEAR(S.Timers[0], 1.0, 1e-9);
	// and behind a false first member of an "all"
	Cond D = Parse(R"({"all":[{"never":true},{"held":{"s":1,"cond":{"always":true}}}]})");
	CondState T;
	T.Reset(DragonCore::AssignSlots(D));
	for (int i = 0; i < 5; ++i) DragonCore::Evaluate(D, F.Env(), T, 0.1);
	CHECK_NEAR(T.Timers[0], 0.5, 1e-9);
}

TEST_CASE("conds: held timing, resets, Dt 0 does not move timers")
{
	Fixture F;
	Cond C = Parse(R"({"held":{"s":0.8,"cond":{"grounded":true}}})");
	REQUIRE(C.Type == CondType::Held);
	CHECK_EQ(C.Slot, 0);
	CondState S;
	S.Reset(1);
	const CondEnv E = F.Env();
	F.W.bGround = true;
	for (int i = 0; i < 7; ++i) CHECK(!DragonCore::Evaluate(C, E, S, 0.1));   // 0.7 s
	CHECK(DragonCore::Evaluate(C, E, S, 0.1));                                 // 0.8 s
	CHECK(DragonCore::Evaluate(C, E, S, 0.0));                                 // a look, no time
	CHECK_NEAR(S.Timers[0], 0.8, 1e-9);
	F.W.bGround = false;
	CHECK(!DragonCore::Evaluate(C, E, S, 0.0));
	CHECK_NEAR(S.Timers[0], 0.8, 1e-9);                                        // Dt 0: nothing moves, not even a reset
	CHECK(!DragonCore::Evaluate(C, E, S, 0.1));
	CHECK_NEAR(S.Timers[0], 0.0, 0.0);                                         // let go: back to zero
	F.W.bGround = true;
	CHECK(!DragonCore::Evaluate(C, E, S, 0.5));
	CHECK(DragonCore::Evaluate(C, E, S, 0.5));

	// Timers that do not exist yet grow on demand (a CondState reset with too few slots).
	CondState Small;
	CHECK(!DragonCore::Evaluate(C, E, Small, 0.5));
	CHECK_EQ(Small.Timers.size(), 1u);
}

TEST_CASE("conds: the bare held inside all is rewritten to the explicit form")
{
	std::string Err;
	Cond C = Parse(R"({"all":[{"near":{"at":"pt:cairn","r":220,"aglMax":150}},{"held":0.8}]})", &Err);
	CHECK_MSG(Err.empty(), Err);
	REQUIRE(C.Type == CondType::Held);
	CHECK_NEAR(C.A, 0.8, 0.0);
	REQUIRE(C.Children.size() == 1u);
	CHECK(C.Children[0].Type == CondType::All);
	REQUIRE(C.Children[0].Children.size() == 1u);
	CHECK(C.Children[0].Children[0].Type == CondType::Near);
	// ToJson writes the explicit form, which parses back to the same tree
	const Json Out = C.ToJson();
	CHECK(Out["held"]["s"].AsNumber() == 0.8);
	CHECK(Out["held"]["cond"]["all"].IsArray());
	Cond Back;
	REQUIRE(Cond::FromJson(Out, Back));
	CHECK(Back.ToJson() == Out);

	// IMPL §6.11's b11_rest trigger
	Fixture F;
	Cond Rest = Parse(R"({"all":[{"grounded":true},{"held":2}]})");
	CondState S;
	S.Reset(DragonCore::AssignSlots(Rest));
	F.W.bGround = true;
	bool bOk = false;
	for (int i = 0; i < 19; ++i) bOk = DragonCore::Evaluate(Rest, F.Env(), S, 0.1);
	CHECK(!bOk);
	CHECK(DragonCore::Evaluate(Rest, F.Env(), S, 0.11));
}

TEST_CASE("conds: slots are numbered depth first across a tree")
{
	Cond C = Parse(R"({"any":[{"held":{"s":1,"cond":{"held":{"s":2,"cond":{"always":true}}}}},{"all":[{"always":true},{"held":3}]}]})");
	std::vector<const Cond*> Nodes;
	C.Collect(Nodes);
	std::vector<int> Slots;
	for (const Cond* N : Nodes)
		if (N->Type == CondType::Held) Slots.push_back(N->Slot);
	REQUIRE(Slots.size() == 3u);
	CHECK_EQ(Slots[0], 0);
	CHECK_EQ(Slots[1], 1);
	CHECK_EQ(Slots[2], 2);
	Cond D = C;
	CHECK_EQ(DragonCore::AssignSlots(D, 5), 8);
}

TEST_CASE("conds: timeOfDay, including spans over midnight")
{
	Fixture F;
	const Cond Night = Parse(R"({"timeOfDay":{"from":20,"to":4}})");
	const Cond Day = Parse(R"({"timeOfDay":{"from":8,"to":18}})");
	F.W.Hour = 21.0; CHECK(F.Eval(Night)); CHECK(!F.Eval(Day));
	F.W.Hour = 3.5;  CHECK(F.Eval(Night)); CHECK(!F.Eval(Day));
	F.W.Hour = 12.0; CHECK(!F.Eval(Night)); CHECK(F.Eval(Day));
	F.W.Hour = 0.0;  CHECK(F.Eval(Night));
	F.W.Hour = 19.9; CHECK(!F.Eval(Night)); CHECK(!F.Eval(Day));
}

TEST_CASE("conds: flags, regard, kin, with every comparison")
{
	Fixture F;
	F.W.Flags["seen"] = 2;
	CHECK(F.Eval(Parse(R"({"flag":"seen"})")));
	CHECK(!F.Eval(Parse(R"({"flag":"unset"})")));
	CHECK(F.Eval(Parse(R"({"flag":{"name":"seen","eq":2}})")));
	CHECK(!F.Eval(Parse(R"({"flag":{"name":"seen","ne":2}})")));
	CHECK(F.Eval(Parse(R"({"flag":{"name":"seen","ge":2}})")));
	CHECK(F.Eval(Parse(R"({"flag":{"name":"seen","le":2}})")));
	CHECK(!F.Eval(Parse(R"({"flag":{"name":"seen","gt":2}})")));
	CHECK(F.Eval(Parse(R"({"flag":{"name":"seen","lt":3}})")));
	CHECK(F.Eval(Parse(R"({"flag":{"name":"unset","eq":0}})")));

	F.W.Regard["place_vardvik"] = 20.5;
	CHECK(F.Eval(Parse(R"({"regard":{"place":"place_vardvik","ge":20}})")));
	CHECK(!F.Eval(Parse(R"({"regard":{"place":"place_vardvik","lt":20}})")));
	CHECK(F.Eval(Parse(R"({"regard":{"place":"place_hagey","eq":0}})")));
	F.W.Kin = 9;
	CHECK(F.Eval(Parse(R"({"kinCount":{"ge":9}})")));
	CHECK(!F.Eval(Parse(R"({"kinCount":{"gt":9}})")));

	// the flag shorthand writes back as the shorthand
	Json Short = Json::MakeObject();
	Short.Set("flag", Json("seen"));
	CHECK(Parse(R"({"flag":"seen"})").ToJson() == Short);
}

TEST_CASE("conds: story state: said, sceneDone, elapsed, choice, discovered, visited")
{
	Fixture F;
	F.Story.Said.insert("d.test.001");
	F.Story.ScenesSeen.insert("test_scene");
	F.Story.Choices["b05_choice"] = "north";
	F.Story.Visited.push_back("b02_search");
	F.W.Discovered.insert("isle_vardey");
	CHECK(F.Eval(Parse(R"({"said":"d.test.001"})")));
	CHECK(!F.Eval(Parse(R"({"said":"d.test.002"})")));
	CHECK(F.Eval(Parse(R"({"sceneDone":"test_scene"})")));
	CHECK(F.Eval(Parse(R"({"choice":{"beat":"b05_choice","is":"north"}})")));
	CHECK(!F.Eval(Parse(R"({"choice":{"beat":"b05_choice","is":"south"}})")));
	CHECK(!F.Eval(Parse(R"({"choice":{"beat":"b99","is":"north"}})")));
	CHECK(F.Eval(Parse(R"({"discovered":"isle_vardey"})")));
	CHECK(F.Eval(Parse(R"({"visited":"b02_search"})")));
	CHECK(!F.Eval(Parse(R"({"visited":"b03_approach"})")));

	const Cond El = Parse(R"({"elapsed":30})");
	CondState S;
	CondEnv E = F.Env();
	E.BeatTimeS = 29.9;
	CHECK(!DragonCore::Evaluate(El, E, S, 0.0));
	E.BeatTimeS = 30.0;
	CHECK(DragonCore::Evaluate(El, E, S, 0.0));

	// without story state those are false, not a crash
	CondEnv Bare;
	Bare.World = &F.W;
	CHECK(!DragonCore::Evaluate(Parse(R"({"said":"d.test.001"})"), Bare, S, 0.0));
	CondEnv Nothing;
	CHECK(!DragonCore::Evaluate(Parse(R"({"grounded":true})"), Nothing, S, 0.0));
}

TEST_CASE("conds: every type round-trips through ToJson")
{
	const char* All[] = {
		R"({"always":true})", R"({"never":true})", R"({"all":[{"always":true}]})", R"({"any":[{"never":true}]})", R"({"not":{"always":true}})",
		R"({"near":{"at":[1,2,3],"r":4,"aglMax":5}})", R"({"near":{"at":"pt:x","r":4}})", R"({"aglMax":30})", R"({"aglMin":200})",
		R"({"grounded":true})", R"({"airborne":false})", R"({"swimming":true})", R"({"speedMax":8})", R"({"speedMin":30})",
		R"({"held":{"s":0.8,"cond":{"grounded":true}}})", R"({"timeOfDay":{"from":20,"to":4}})", R"({"flag":"x"})",
		R"({"flag":{"name":"x","ge":1}})", R"({"regard":{"place":"place_vardvik","lt":-20}})", R"({"kinCount":{"ge":9}})",
		R"({"interact":true})", R"({"sceneDone":"s"})", R"({"said":"d"})", R"({"elapsed":30})", R"({"choice":{"beat":"b","is":"o"}})",
		R"({"discovered":"isle_vardey"})", R"({"visited":"b02_search"})" };
	std::set<int> Seen;
	for (const char* T : All)
	{
		Json J;
		REQUIRE(Json::Parse(T, J));
		Cond C;
		std::string Err;
		REQUIRE_MSG(Cond::FromJson(J, C, &Err), std::string(T) + ": " + Err);
		CHECK_MSG(C.ToJson() == J, std::string(T) + " -> " + C.ToJson().Dump());
		Seen.insert(static_cast<int>(C.Type));
	}
	CHECK_EQ(Seen.size(), 25u);   // every CondType
	CHECK_EQ_STR(DragonCore::CondTypeName(CondType::TimeOfDay), "timeOfDay");
}

TEST_CASE("conds: errors name the offending key")
{
	std::string E;
	CHECK_MSG(Fails(R"({"near":{"at":"pt:x","r":"far"}})", "near: 'r' must be a number", E), E);
	CHECK_MSG(Fails(R"({"near":{"at":"pt:x"}})", "near: 'r' is required", E), E);
	CHECK_MSG(Fails(R"({"near":{"at":"pt:x","r":4,"radius":3}})", "near: unknown key 'radius'", E), E);
	CHECK_MSG(Fails(R"({"near":{"at":"site:camp","r":4}})", "near: 'at'", E), E);
	CHECK_MSG(Fails(R"({"near":{"at":[1],"r":4}})", "near: 'at'", E), E);
	CHECK_MSG(Fails(R"({"inside":{"at":"pt:x"}})", "unknown condition 'inside'", E), E);
	CHECK_MSG(Fails(R"({"grounded":true,"swimming":true})", "exactly one key", E), E);
	CHECK_MSG(Fails(R"({})", "exactly one key", E), E);
	CHECK_MSG(Fails(R"([1])", "must be an object", E), E);
	CHECK_MSG(Fails(R"({"held":0.8})", "only allowed inside \"all\"", E), E);
	CHECK_MSG(Fails(R"({"any":[{"grounded":true},{"held":0.8}]})", "only allowed inside \"all\"", E), E);
	CHECK_MSG(Fails(R"({"all":[{"held":0.8}]})", "nothing else", E), E);
	CHECK_MSG(Fails(R"({"all":[{"grounded":true},{"held":1},{"held":2}]})", "more than one", E), E);
	CHECK_MSG(Fails(R"({"all":[{"grounded":1}]})", "all[0]: grounded: must be true or false", E), E);
	CHECK_MSG(Fails(R"({"flag":{"name":"x","ge":1,"le":3}})", "exactly one of eq", E), E);
	CHECK_MSG(Fails(R"({"flag":{"name":"x","approx":1}})", "flag: unknown key 'approx'", E), E);
	CHECK_MSG(Fails(R"({"flag":{"ge":1}})", "flag: 'name'", E), E);
	CHECK_MSG(Fails(R"({"regard":{"ge":1}})", "regard: 'place'", E), E);
	CHECK_MSG(Fails(R"({"timeOfDay":{"from":25,"to":4}})", "timeOfDay: hours", E), E);
	CHECK_MSG(Fails(R"({"choice":{"beat":"b"}})", "choice: 'is'", E), E);
	CHECK_MSG(Fails(R"({"held":{"s":1}})", "held: 'cond' is required", E), E);
	CHECK_MSG(Fails(R"({"not":{"sometimes":true}})", "not: unknown condition", E), E);
	CHECK_MSG(Fails(R"({"always":false})", "always: must be true", E), E);
	CHECK_MSG(Fails(R"({"said":""})", "said: must be a non-empty id", E), E);

	// "_note" is ignored wherever it appears
	Json J;
	REQUIRE(Json::Parse(R"({"_note":"why","near":{"_note":"the cairn","at":"pt:x","r":4}})", J));
	Cond C;
	CHECK_MSG(Cond::FromJson(J, C, &E), E);
}

TEST_CASE("conds: PointRef forms")
{
	DragonCore::PointRef P;
	Json J;
	REQUIRE(Json::Parse("[1.5, -2]", J));
	REQUIRE(DragonCore::PointRef::FromJson(J, P));
	CHECK(P.bLiteral);
	CHECK(!P.bHasZ);
	CHECK(P.Literal == Vec3(1.5, -2.0, 0.0));
	CHECK(P.ToJson() == J);
	REQUIRE(Json::Parse("[1, 2, 3]", J));
	REQUIRE(DragonCore::PointRef::FromJson(J, P));
	CHECK(P.bHasZ);
	CHECK(P.ToJson() == J);
	for (const char* Ok : { "\"home\"", "\"spawn\"", "\"pt:lair\"", "\"isle:isle_vardey\"" })
	{
		REQUIRE(Json::Parse(Ok, J));
		CHECK_MSG(DragonCore::PointRef::FromJson(J, P), Ok);
		CHECK(P.IsSet());
		CHECK(P.ToJson() == J);
	}
	for (const char* Bad : { "\"pt:\"", "\"lair\"", "\"site:x\"", "[1]", "[1,2,3,4]", "[\"a\",1]", "{}", "3" })
	{
		REQUIRE(Json::Parse(Bad, J));
		CHECK_MSG(!DragonCore::PointRef::FromJson(J, P), Bad);
	}
}
