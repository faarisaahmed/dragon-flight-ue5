// DragonCore story data (DragonStoryModel.h): actions, beats, chapters, endings, LoadStory, and the
// errors a data typo produces (file and beat in every message).

#include "dtest.h"
#include "Core/DragonStoryModel.h"

#include <map>
#include <string>
#include <vector>

using DragonCore::Action;
using DragonCore::ActionType;
using DragonCore::Beat;
using DragonCore::BeatType;
using DragonCore::Chapter;
using DragonCore::Json;
using DragonCore::StoryData;

namespace
{
	Json J(const char* Text)
	{
		Json Out;
		std::string Err;
		if (!Json::Parse(Text, Out, &Err)) std::printf("bad test JSON: %s\n%s\n", Err.c_str(), Text);
		return Out;
	}

	bool AnyContains(const std::vector<std::string>& Errors, const std::string& Needle)
	{
		for (const std::string& E : Errors)
			if (E.find(Needle) != std::string::npos) return true;
		return false;
	}

	std::string Joined(const std::vector<std::string>& Errors)
	{
		std::string S;
		for (const std::string& E : Errors) S += E + "\n";
		return S;
	}

	/** Parses one beat; returns the errors. */
	std::vector<std::string> BeatErrors(const char* Text, Beat* Out = nullptr)
	{
		std::vector<std::string> Errors;
		Beat B;
		DragonCore::ParseBeat(J(Text), B, "chapters/ch_t.json", Errors);
		if (Out) *Out = B;
		return Errors;
	}

	/** An in-memory Data/Story. */
	struct Files
	{
		std::map<std::string, std::string> Map;
		DragonCore::StoryFileReader Reader()
		{
			return [this](const std::string& Rel, std::string& Out)
			{
				const auto It = Map.find(Rel);
				if (It == Map.end()) return false;
				Out = It->second;
				return true;
			};
		}
	};

	const char* StoryJson = R"({ "format": 1, "id": "t", "title": "@story.title", "start": "ch_a",
		"chapters": [
			{ "id": "ch_a", "file": "chapters/ch_a.json", "act": 1, "number": 1, "title": "@a.title", "next": "ch_b",
			  "calendar": { "seasonShift": 0.25, "startDay": 3, "label": "@cal.a" } },
			{ "id": "ch_b", "file": "chapters/ch_b.json", "act": 0, "number": 2, "title": "@b.title",
			  "calendar": { "declination": 5.5 } } ],
		"dialogue": [ "dialogue/{lang}/t.json" ], "scenes": [ "scenes/s.json" ],
		"endings": "endings.json", "pacing": { "cruise": 50, "flatOut": 300 } })";

	const char* ChapterA = R"({ "id": "ch_a", "title": "@a.file_title", "start": "a1", "points": { "p": [1, 2], "q": [3, 4, 5] },
		"beats": [ { "id": "a1", "type": "search", "params": { "at": "pt:p", "r": 20 }, "fallback": { "after": 100 }, "next": "a2" },
		           { "id": "a2", "type": "custom", "trigger": { "near": { "at": "pt:q", "r": 5 } }, "next": [ { "end": "" } ] } ] })";

	const char* ChapterB = R"({ "id": "ch_b", "title": "@b.title", "start": "b1",
		"beats": [ { "id": "b1", "trigger": { "always": true }, "next": [ { "if": { "flag": "x" }, "end": "end_x" }, { "end": "auto" } ] } ] })";

	const char* EndingsJson = R"({ "format": 1, "thresholds": { "kinHigh": 8, "kinMidMin": 4 },
		"endings": [ { "id": "end_x", "title": "@end.x", "when": { "flag": "x" } },
		             { "id": "end_y", "title": "@end.y", "when": { "all": [ { "flag": "y" }, { "held": 1 } ] } } ],
		"default": "end_z" })";

	Files GoodFiles()
	{
		Files F;
		F.Map["story.json"] = StoryJson;
		F.Map["chapters/ch_a.json"] = ChapterA;
		F.Map["chapters/ch_b.json"] = ChapterB;
		F.Map["endings.json"] = EndingsJson;
		return F;
	}
}

TEST_CASE("model: actions parse, and flag objects expand")
{
	std::vector<Action> L;
	std::string Err;
	REQUIRE_MSG(Action::ParseList(J(R"([ {"say":"d.1"}, {"scene":"s"}, {"marker":{"id":"m_cairn","at":"pt:c","label":"@m.c","r":40,"precise":false}},
		{"unmarker":"*"}, {"flag":{"a":1,"b":0}}, {"flagAdd":{"c":2}}, {"regard":{"place":"place_vardvik","delta":-5}},
		{"sky":{"hour":6.5,"weather":"fog","lockWeather":true,"hold":true}}, {"unlockWeather":true}, {"toast":{"kind":"hint","text":"@t"}},
		{"journal":"j.1"}, {"hoard":"h.1"}, {"discover":"isle_vardey"}, {"checkpoint":"why"}, {"teleport":{"at":[1,2],"yaw":90,"ground":false,"agl":12}},
		{"log":"hello"}, {"_note":"ignored","say":"d.2"} ])"), L, &Err), Err);
	REQUIRE(L.size() == 18u);
	CHECK(L[0].Type == ActionType::Say);
	CHECK_EQ_STR(L[0].Id, "d.1");
	CHECK(L[2].Type == ActionType::Marker);
	CHECK_EQ_STR(L[2].At.Ref, "pt:c");
	CHECK_EQ_STR(L[2].Text, "@m.c");
	CHECK_NEAR(L[2].Value, 40.0, 0.0);
	CHECK(!L[2].bFlag);
	CHECK(L[4].Type == ActionType::Flag);
	CHECK_EQ_STR(L[4].Id, "a");
	CHECK(L[5].Type == ActionType::Flag);
	CHECK_EQ_STR(L[5].Id, "b");
	CHECK_NEAR(L[5].Value, 0.0, 0.0);
	CHECK(L[6].Type == ActionType::FlagAdd);
	CHECK(L[7].Type == ActionType::Regard);
	CHECK_NEAR(L[7].Value, -5.0, 0.0);
	CHECK(L[8].Type == ActionType::Sky);
	CHECK(L[8].Sky.bHasHour);
	CHECK_EQ_STR(L[8].Sky.Weather, "fog");
	CHECK(L[8].Sky.bLockWeather);
	CHECK(L[8].Sky.bHold && L[8].Sky.bHasHold);
	CHECK(L[10].Type == ActionType::Toast);
	CHECK_EQ_STR(L[10].Id, "hint");
	CHECK(L[15].Type == ActionType::Teleport);
	CHECK(!L[15].bFlag);
	CHECK_NEAR(L[15].Value, 12.0, 0.0);
	CHECK_NEAR(L[15].YawDeg, 90.0, 0.0);
	CHECK(L[16].Type == ActionType::Log);
	CHECK_EQ_STR(L[16].Text, "hello");
	CHECK(L[17].Type == ActionType::Say);

	// replayed on resume: only what sets up state
	int Replayed = 0;
	for (const Action& A : L) Replayed += A.IsReplayedOnResume() ? 1 : 0;
	CHECK_EQ(Replayed, 4);   // marker, unmarker, sky, unlockWeather
	CHECK_EQ_STR(DragonCore::ActionTypeName(ActionType::FlagAdd), "flagAdd");
}

TEST_CASE("model: action errors")
{
	std::vector<Action> L;
	std::string Err;
	CHECK(!Action::ParseList(J(R"({"say":"x"})"), L, &Err));
	CHECK_MSG(Err.find("array") != std::string::npos, Err);
	CHECK(!Action::ParseList(J(R"([{"say":"x"},{"shout":"y"}])"), L, &Err));
	CHECK_MSG(Err.find("[1] unknown action 'shout'") != std::string::npos, Err);
	CHECK(!Action::ParseList(J(R"([{"say":"x","scene":"y"}])"), L, &Err));
	CHECK_MSG(Err.find("exactly one key") != std::string::npos, Err);
	CHECK(!Action::ParseList(J(R"([{"marker":{"id":"m","at":"pt:c","colour":3}}])"), L, &Err));
	CHECK_MSG(Err.find("marker: unknown key 'colour'") != std::string::npos, Err);
	CHECK(!Action::ParseList(J(R"([{"marker":{"id":"b02.target","at":"pt:c"}}])"), L, &Err));
	CHECK_MSG(Err.find("reserved") != std::string::npos, Err);
	CHECK(!Action::ParseList(J(R"([{"sky":{"weather":"sleet"}}])"), L, &Err));
	CHECK_MSG(Err.find("sky: 'weather'") != std::string::npos, Err);
	CHECK(!Action::ParseList(J(R"([{"sky":{"hour":24}}])"), L, &Err));
	CHECK(!Action::ParseList(J(R"([{"flag":{"a":1.5}}])"), L, &Err));
	CHECK_MSG(Err.find("whole number") != std::string::npos, Err);
	CHECK(!Action::ParseList(J(R"([{"teleport":{"at":"nowhere"}}])"), L, &Err));
	CHECK_MSG(Err.find("teleport: 'at'") != std::string::npos, Err);
	CHECK(!Action::ParseList(J(R"([{"say":""}])"), L, &Err));
}

TEST_CASE("model: a full beat")
{
	Beat B;
	const std::vector<std::string> E = BeatErrors(R"({ "id": "b02_search", "type": "search",
		"objective": "@o", "sub": "@s", "directions": "@d",
		"sky": { "hour": 6.5, "weather": "fog", "lockWeather": true },
		"params": { "at": "pt:cairn", "r": 60, "aglMax": 120,
		            "warmth": [ { "r": 250, "word": "@warm.closer" }, { "r": 600, "word": "@warm.close" } ] },
		"enter": [ { "say": "d.test.010" } ],
		"trigger": { "all": [ { "grounded": true }, { "held": 0.5 } ] },
		"hold": 0.35, "advance": 1.4,
		"hints": [ { "after": 30, "compass": true, "sub": "@hint.compass" }, { "after": 60, "preciseMarker": true, "say": "d.test.011" } ],
		"fallback": { "after": 180, "actions": [ { "say": "d.test.012" } ], "complete": true },
		"exit": [ { "flag": { "test_cairn_found": 1 } } ],
		"next": [ { "if": { "held": { "s": 2, "cond": { "flag": "test_shortcut" } } }, "goto": "b04_recon" }, { "goto": "b03_approach" } ],
		"noSave": false, "incidents": [ "gulls" ] })", &B);
	CHECK_MSG(E.empty(), Joined(E));
	CHECK(B.Type == BeatType::Search);
	CHECK(B.bHasSky);
	CHECK_NEAR(B.Params.R, 60.0, 0.0);
	REQUIRE(B.Params.Warmth.size() == 2u);
	CHECK_NEAR(B.Params.Warmth[0].R, 600.0, 0.0);   // widest first
	CHECK_EQ_STR(B.Params.Warmth[1].Word, "@warm.closer");
	REQUIRE(B.Hints.size() == 2u);
	CHECK_EQ(B.Hints[0].Level, 1);
	CHECK_EQ(B.Hints[1].Level, 2);
	CHECK(B.Hints[1].bPreciseMarker);
	CHECK_EQ_STR(B.Hints[1].Say, "d.test.011");
	CHECK_NEAR(B.Fall.AfterS, 180.0, 0.0);
	REQUIRE(B.Next.size() == 2u);
	CHECK(B.Next[0].bHasIf);
	CHECK_EQ_STR(B.Next[1].Goto, "b03_approach");
	CHECK_EQ(B.NumCondSlots, 2);   // the trigger's held, then the next rule's
	CHECK_EQ(B.Trigger.Slot, 0);
	CHECK_EQ(B.Next[0].If.Slot, 1);
	CHECK_EQ(B.Incidents.size(), 1u);

	// next as a plain string; end rules
	Beat C;
	CHECK(BeatErrors(R"({"id":"x","trigger":{"always":true},"next":"y"})", &C).empty());
	REQUIRE(C.Next.size() == 1u);
	CHECK_EQ_STR(C.Next[0].Goto, "y");
	CHECK(C.Type == BeatType::Custom);
	CHECK(BeatErrors(R"({"id":"x","trigger":{"always":true},"next":[{"end":"auto"}]})", &C).empty());
	CHECK(C.Next[0].bEnd);
	CHECK_EQ_STR(C.Next[0].Ending, "auto");
}

TEST_CASE("model: every archetype's params")
{
	const char* Good[] = {
		R"({"id":"a","type":"approach","params":{"at":[0,0],"r":20,"speedMax":5,"scareR":100,"scareSpeed":20,"onScare":[{"say":"d"}]}})",
		R"({"id":"a","type":"recon","params":{"points":[[0,0],[1,1]],"r":30,"dwell":1.5,"need":2,"showMarks":false}})",
		R"({"id":"a","type":"liberate","params":{"points":[[0,0],[1,1],[2,2]],"r":8,"need":2,"hold":1,"grounded":true,"prompt":"@p"}})",
		R"({"id":"a","type":"escape","params":{"from":"start","distance":600,"timeLimit":60,"failGoto":"a"}})",
		R"({"id":"a","type":"escape","params":{"from":[5,5],"distance":600}})",
		R"({"id":"a","type":"choice","params":{"options":[{"id":"n","when":{"always":true},"goto":"a","prompt":"@p"},{"id":"s","when":{"never":true},"goto":"a"}],"default":"n"}})",
		R"({"id":"a","type":"interact","params":{"at":"home","r":10,"hold":1,"grounded":false,"prompt":"@p"}})",
		R"({"id":"a","type":"inspect","params":{"points":[[0,0]],"r":10,"restAt":[0,0],"restR":15,"rest":3}})",
		R"({"id":"a","type":"deliver","params":{"at":"spawn","r":30,"aglMax":10,"requireFlag":"f"}})",
		R"({"id":"a","type":"listen","params":{"at":"isle:isle_vardey","r":30,"lines":["d.1","d.2"],"still":1,"gap":0.6}})",
		R"({"id":"a","type":"search","params":{"at":[0,0],"r":30},"fallback":{"after":90}})",
		R"({"id":"a","type":"custom","trigger":{"always":true}})" };
	for (const char* T : Good)
	{
		Beat B;
		const std::vector<std::string> E = BeatErrors(T, &B);
		CHECK_MSG(E.empty(), std::string(T) + "\n" + Joined(E));
	}
	Beat Esc;
	BeatErrors(Good[3], &Esc);
	CHECK(Esc.Params.bFromStart);
	CHECK_EQ_STR(Esc.Params.FailGoto, "a");
	Beat Ch;
	BeatErrors(Good[5], &Ch);
	REQUIRE(Ch.Params.Options.size() == 2u);
	CHECK_EQ(Ch.NumCondSlots, 0);
	CHECK_EQ_STR(Ch.Params.DefaultOption, "n");
}

TEST_CASE("model: params that do not belong to the type are rejected")
{
	std::vector<std::string> E = BeatErrors(R"({"id":"b03_recon","type":"recon","params":{"points":[[0,0]],"at":[1,1]}})");
	CHECK_MSG(AnyContains(E, "chapters/ch_t.json: beat b03_recon: params: 'at' does not belong to a recon beat"), Joined(E));
	E = BeatErrors(R"({"id":"x","type":"search","params":{"at":[0,0],"dwell":3},"fallback":{"after":5}})");
	CHECK_MSG(AnyContains(E, "'dwell' does not belong to a search beat"), Joined(E));
	E = BeatErrors(R"({"id":"x","type":"custom","params":{"r":3},"trigger":{"always":true}})");
	CHECK_MSG(AnyContains(E, "'r' does not belong to a custom beat"), Joined(E));
	E = BeatErrors(R"({"id":"x","type":"liberate","params":{"points":[[0,0]],"showMarks":true}})");
	CHECK_MSG(AnyContains(E, "'showMarks' does not belong to a liberate beat"), Joined(E));
	E = BeatErrors(R"({"id":"x","type":"interact","params":{"at":[0,0],"lines":["d"]}})");
	CHECK_MSG(AnyContains(E, "'lines' does not belong to a interact beat"), Joined(E));
}

TEST_CASE("model: an interact beat needs a hold above 0 (liberate may have 0)")
{
	std::vector<std::string> E = BeatErrors(R"({"id":"x","type":"interact","params":{"at":[0,0],"hold":0}})");
	CHECK_MSG(AnyContains(E, "an interact beat's 'hold' must be more than 0 seconds"), Joined(E));
	E = BeatErrors(R"({"id":"x","type":"interact","params":{"at":[0,0],"hold":0.2}})");
	CHECK_MSG(E.empty(), Joined(E));
	E = BeatErrors(R"({"id":"x","type":"liberate","params":{"points":[[0,0]],"hold":0}})");
	CHECK_MSG(E.empty(), Joined(E));
}

TEST_CASE("model: beat errors carry file and beat, and loading reports them all")
{
	std::vector<std::string> E;
	E = BeatErrors(R"({"id":"b02","type":"search","params":{"at":[0,0]}})");
	CHECK_MSG(AnyContains(E, "chapters/ch_t.json: beat b02: a search beat needs 'fallback.after'"), Joined(E));
	E = BeatErrors(R"({"id":"b02","type":"hunt"})");
	CHECK_MSG(AnyContains(E, "beat b02: unknown type 'hunt'"), Joined(E));
	E = BeatErrors(R"({"id":"b02","type":"custom"})");
	CHECK_MSG(AnyContains(E, "a custom beat needs a 'trigger'"), Joined(E));
	E = BeatErrors(R"({"id":"b02","trigger":{"near":{"at":"pt:x","r":"far"}}})");
	CHECK_MSG(AnyContains(E, "beat b02: trigger: near: 'r' must be a number"), Joined(E));
	E = BeatErrors(R"({"id":"b02","trigger":{"always":true},"wait":3})");
	CHECK_MSG(AnyContains(E, "beat b02: unknown key 'wait'"), Joined(E));
	E = BeatErrors(R"({"id":"b02","trigger":{"always":true},"next":[{"goto":"a","end":"auto"}]})");
	CHECK_MSG(AnyContains(E, "next[0]: needs exactly one of 'goto' and 'end'"), Joined(E));
	E = BeatErrors(R"({"id":"b02","trigger":{"always":true},"hints":[{"after":60},{"after":30}]})");
	CHECK_MSG(AnyContains(E, "hints[1]: hints must be in order"), Joined(E));
	E = BeatErrors(R"({"id":"b02","trigger":{"always":true},"hints":[{"after":60,"marker":true}]})");
	CHECK_MSG(AnyContains(E, "hints[0]: unknown key 'marker'"), Joined(E));
	E = BeatErrors(R"({"id":"b05","type":"choice","params":{"options":[{"id":"n","when":{"always":true},"goto":"x"}],"default":"s"}})");
	CHECK_MSG(AnyContains(E, "beat b05: params: default 's' is not one of the options"), Joined(E));
	E = BeatErrors(R"({"id":"b05","type":"choice","params":{"options":[{"id":"n","goto":"x"},{"id":"n","when":{"always":true}}],"default":"n"}})");
	CHECK_MSG(AnyContains(E, "options[0]: 'when' is required"), Joined(E));
	CHECK_MSG(AnyContains(E, "options[1]: duplicate id 'n'"), Joined(E));
	CHECK_MSG(AnyContains(E, "options[1]: 'goto'"), Joined(E));
	E = BeatErrors(R"({"id":"b07","type":"recon","params":{"points":[[0,0]],"need":3}})");
	CHECK_MSG(AnyContains(E, "'need' is more than there are points"), Joined(E));
	E = BeatErrors(R"({"id":"b08","type":"escape","params":{"distance":600}})");
	CHECK_MSG(AnyContains(E, "'from' is required"), Joined(E));
	E = BeatErrors(R"({"id":"b09","type":"listen","params":{"at":[0,0]}})");
	CHECK_MSG(AnyContains(E, "'lines' is required"), Joined(E));
	E = BeatErrors(R"({"id":"b10","type":"inspect","params":{"points":[[0,0]]}})");
	CHECK_MSG(AnyContains(E, "'restAt' is required"), Joined(E));
	E = BeatErrors(R"({"type":"custom","trigger":{"always":true}})");
	CHECK_MSG(AnyContains(E, "beat ?: 'id'"), Joined(E));
	// several problems in one beat: all reported
	E = BeatErrors(R"({"id":"b11","type":"approach","params":{"r":"x","points":[]},"enter":[{"bark":1}]})");
	CHECK_MSG(E.size() >= 3u, Joined(E));
}

TEST_CASE("model: chapters check gotos and point names")
{
	std::vector<std::string> E;
	Chapter C;
	CHECK(!DragonCore::ParseChapter(J(R"({ "id": "ch", "start": "a", "points": { "p": [0, 0] }, "beats": [
		{ "id": "a", "trigger": { "near": { "at": "pt:missing", "r": 3 } }, "next": "b_missing" },
		{ "id": "c", "type": "escape", "params": { "from": "start", "distance": 10, "timeLimit": 5, "failGoto": "nope" } },
		{ "id": "d", "type": "choice", "params": { "options": [ { "id": "o", "when": { "always": true }, "goto": "zz" } ], "default": "o" } },
		{ "id": "a", "trigger": { "always": true } } ] })"), C, "chapters/ch.json", E));
	CHECK_MSG(AnyContains(E, "chapters/ch.json: beat a: unknown point 'pt:missing'"), Joined(E));
	CHECK_MSG(AnyContains(E, "chapters/ch.json: beat a: goto 'b_missing' is not a beat of this chapter"), Joined(E));
	CHECK_MSG(AnyContains(E, "beat c: failGoto 'nope'"), Joined(E));
	CHECK_MSG(AnyContains(E, "beat d: option goto 'zz'"), Joined(E));
	CHECK_MSG(AnyContains(E, "beat a: duplicate beat id"), Joined(E));

	E.clear();
	CHECK(!DragonCore::ParseChapter(J(R"({ "id": "ch", "start": "nope", "beats": [ { "id": "a", "trigger": { "always": true } } ], "extra": 1 })"), C, "chapters/ch.json", E));
	CHECK_MSG(AnyContains(E, "chapters/ch.json: start 'nope'"), Joined(E));
	CHECK_MSG(AnyContains(E, "unknown key 'extra'"), Joined(E));

	E.clear();
	REQUIRE(DragonCore::ParseChapter(J(ChapterA), C, "chapters/ch_a.json", E));
	CHECK(C.Points.at("q") == DragonCore::Vec3(3, 4, 5));
	CHECK_EQ(C.BeatIndex("a2"), 1);
	CHECK(C.FindBeat("a1") != nullptr);
	CHECK(C.FindBeat("zz") == nullptr);
}

TEST_CASE("model: endings")
{
	StoryData D;
	std::vector<std::string> E;
	REQUIRE_MSG(DragonCore::ParseEndings(J(EndingsJson), D, "endings.json", E), Joined(E));
	CHECK_EQ(D.KinHigh, 8);
	CHECK_EQ(D.KinMidMin, 4);
	REQUIRE(D.Endings.size() == 2u);
	CHECK_EQ_STR(D.DefaultEnding, "end_z");
	CHECK(D.Endings[1].bHasWhen);
	CHECK_EQ(D.Endings[1].NumCondSlots, 1);
	E.clear();
	CHECK(!DragonCore::ParseEndings(J(R"({"format":1,"endings":[{"id":"a","when":{"bogus":1}},{"id":"a"}]})"), D, "endings.json", E));
	CHECK_MSG(AnyContains(E, "endings.json: endings[0]: when: unknown condition 'bogus'"), Joined(E));
	CHECK_MSG(AnyContains(E, "endings[1]: duplicate id 'a'"), Joined(E));
	CHECK_MSG(AnyContains(E, "'default'"), Joined(E));
}

TEST_CASE("model: LoadStory reads every file and checks across them")
{
	Files F = GoodFiles();
	StoryData D;
	std::vector<std::string> E;
	REQUIRE_MSG(DragonCore::LoadStory(F.Reader(), D, E), Joined(E));
	CHECK_EQ_STR(D.StartChapter, "ch_a");
	REQUIRE(D.Chapters.size() == 2u);
	const Chapter* A = D.FindChapter("ch_a");
	REQUIRE(A != nullptr);
	CHECK_EQ_STR(A->Title, "@a.title");          // story.json's title wins over the file's
	CHECK_EQ_STR(A->NextChapter, "ch_b");
	CHECK_EQ(A->Act, 1);
	CHECK_NEAR(A->Date.Declination, DragonCore::Calendar::DefaultDeclinationForAct(1), 0.0);
	CHECK_NEAR(A->Date.SeasonShift, 0.25, 0.0);
	CHECK_EQ(A->Date.StartDay, 3);
	CHECK_EQ_STR(A->Date.LabelKey, "@cal.a");
	CHECK_NEAR(D.FindChapter("ch_b")->Date.Declination, 5.5, 0.0);
	REQUIRE(D.Calendar.Find("ch_b") != nullptr);
	CHECK_NEAR(D.Calendar.Find("ch_b")->Declination, 5.5, 0.0);
	REQUIRE(D.DialogueFiles.size() == 1u);
	CHECK_EQ_STR(D.DialogueFiles[0], "dialogue/{lang}/t.json");
	CHECK_EQ(D.SceneFiles.size(), 1u);
	CHECK_NEAR(D.CruiseMS, 50.0, 0.0);
	CHECK_EQ(D.Endings.size(), 2u);
	D.Clear();
	CHECK(D.Chapters.empty());
}

TEST_CASE("model: LoadStory errors name their file")
{
	{
		Files F = GoodFiles();
		F.Map.erase("chapters/ch_b.json");
		StoryData D;
		std::vector<std::string> E;
		CHECK(!DragonCore::LoadStory(F.Reader(), D, E));
		CHECK_MSG(AnyContains(E, "chapters/ch_b.json: cannot be read"), Joined(E));
		CHECK_MSG(AnyContains(E, "story.json: chapter ch_a: next 'ch_b' is not a listed chapter"), Joined(E));
	}
	{
		Files F = GoodFiles();
		F.Map["chapters/ch_a.json"] = R"({ "id": "ch_a", "start": "a1", "beats": [ { "id": "a1", "trigger": { "always": true }, } ] })";
		StoryData D;
		std::vector<std::string> E;
		CHECK(!DragonCore::LoadStory(F.Reader(), D, E));
		CHECK_MSG(AnyContains(E, "chapters/ch_a.json: line 1"), Joined(E));
	}
	{
		Files F = GoodFiles();
		F.Map["chapters/ch_b.json"] = R"({ "id": "ch_wrong", "start": "b1", "beats": [ { "id": "b1", "trigger": { "always": true }, "next": [ { "end": "end_nope" } ] } ] })";
		StoryData D;
		std::vector<std::string> E;
		CHECK(!DragonCore::LoadStory(F.Reader(), D, E));
		CHECK_MSG(AnyContains(E, "chapters/ch_b.json: id 'ch_wrong' does not match story.json's 'ch_b'"), Joined(E));
		CHECK_MSG(AnyContains(E, "chapters/ch_b.json: beat b1: ending 'end_nope' is not in endings.json"), Joined(E));
	}
	{
		Files F = GoodFiles();
		F.Map["story.json"] = R"({ "format": 2, "start": "ch_q", "chapters": [], "music": [] })";
		StoryData D;
		std::vector<std::string> E;
		CHECK(!DragonCore::LoadStory(F.Reader(), D, E));
		CHECK_MSG(AnyContains(E, "story.json: unknown key 'music'"), Joined(E));
		CHECK_MSG(AnyContains(E, "story.json: 'format' must be 1"), Joined(E));
		CHECK_MSG(AnyContains(E, "'chapters' must be a non-empty array"), Joined(E));
	}
	{
		Files F;
		StoryData D;
		std::vector<std::string> E;
		CHECK(!DragonCore::LoadStory(F.Reader(), D, E));
		CHECK_MSG(AnyContains(E, "story.json: cannot be read"), Joined(E));
	}
}

TEST_CASE("model: beat type names")
{
	BeatType T;
	for (const char* N : { "custom", "search", "approach", "recon", "liberate", "escape", "choice", "interact", "inspect", "deliver", "listen" })
	{
		REQUIRE_MSG(DragonCore::BeatTypeFromName(N, T), N);
		CHECK_EQ_STR(DragonCore::BeatTypeName(T), N);
	}
	CHECK(!DragonCore::BeatTypeFromName("Search", T));
}
