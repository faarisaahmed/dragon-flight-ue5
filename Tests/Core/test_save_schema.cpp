// DragonCore::Save: slots, blob schemas (IMPL_M1AB §4.3), migration and dumps.

#include "dtest.h"
#include "Core/DragonSaveBlob.h"

using namespace DragonCore;
using namespace DragonCore::Save;

namespace
{
	/** Every field away from its default; UTF-8 in the strings. */
	WorldStateData RichWorld()
	{
		WorldStateData W;
		W.Day = 41;
		W.Hours = 21.125;
		W.PlaytimeS = 98765.4321;
		W.bClockHeld = true;
		W.Weather = 4;
		W.bAutoWeather = false;
		W.WeatherLock = 2;
		W.ChapterId = "ch03_hrímey";
		W.SeasonShift = 0.35;
		for (int i = 0; i < NumSettlements; ++i)
		{
			RegardEntry E;
			E.Value = -90.0 + 15.25 * i;
			E.PositiveSum = 3.5 * i;
			W.Regard.SetEntry(i, E);
		}
		W.Flags["test_cairn_found"] = 1;
		W.Flags["þing_count"] = -7;
		W.Flags["zz_last"] = 123456;
		W.Hoard = { "hoard_test_feather", "hoard_ǫrn_bead", "hoard_amber" };
		W.Discovered = { "isle_vardey", "isle_hagey", "stack_kerling" };
		W.bHasPose = true;
		W.Pose.PosM = Vec3(120.5, -5300.25, 64.0);
		W.Pose.YawDeg = -135.75;
		W.Pose.bGrounded = false;
		W.Pose.bSwimming = true;
		return W;
	}

	StoryStateData RichStory()
	{
		StoryStateData S;
		S.bActive = true;
		S.ChapterId = "ch00_test";
		S.BeatId = "b04_recon";
		S.BeatTimeS = 12.4;
		Json Local;
		Json::Parse(R"({"marked":[true,false,false],"dwell":[0,0.6,0],"hint":0,"fallbackDone":false,"note":"Varðvík"})", Local);
		S.BeatLocal = Local;
		S.Visited = { "b01_inspect", "b02_search", "b03_approach", "b04_recon", "b02_search" };
		S.Choices["b05_choice"] = "north";
		S.Choices["b07_ask"] = "spyrja_ǫnnur";
		S.Said = { "d.test.001", "d.test.002" };
		S.ScenesSeen = { "test_scene", "sc_ljós" };
		S.Journal = { "j.test_runner" };
		S.bComplete = true;
		S.EndingId = "end_test";
		return S;
	}

	HeaderData RichHeader()
	{
		HeaderData H;
		H.Saga = 2;
		H.Kind = "manual";
		H.Index = 4;
		H.Reason = "manual";
		H.Label = "Before the þing — «brave»";
		H.ChapterId = "ch00_test";
		H.BeatId = "b04_recon";
		H.ChapterTitle = "The Test Cairn";
		H.RegionId = "isle_vardey";
		H.Day = 3;
		H.Hours = 7.25;
		H.PlaytimeS = 812.5;
		H.UnixTime = 1796000000;
		H.Difficulty = "hard";
		H.CompletionPct = 12.75;
		H.BuildId = "m1ab-64aabd5";
		H.SavedFileVersion = 1;
		return H;
	}

	/** Dump to text, parse the text, read it back: what a save does to every blob. */
	template <typename T>
	bool RoundTrip(const T& In, T& Out, int Indent, std::string& Err)
	{
		const std::string Text = In.ToJson().Dump(Indent);
		Json J;
		if (!Json::Parse(Text, J, &Err)) return false;
		return T::FromJson(J, Out, &Err);
	}

	bool StepFails(Json&, std::string* OutError)
	{
		if (OutError) *OutError = "deliberate";
		return false;
	}

	bool StoryZeroToOne(Json& InOut, std::string*)
	{
		InOut.Set("active", Json(false));
		return true;
	}
}

TEST_CASE("save: keys and versions")
{
	CHECK_EQ_STR(KeyWorld, "World");
	CHECK_EQ_STR(KeyStory, "Story");
	CHECK_EQ_STR(KeyHunt, "Hunt");
	CHECK_EQ_STR(KeyAtlas, "Atlas");
	CHECK_EQ_STR(KeyNeeds, "Needs");
	REQUIRE(AllKeys().size() == 5u);
	CHECK_EQ_STR(AllKeys()[0], "World");
	CHECK_EQ_STR(AllKeys()[4], "Needs");
	for (const std::string& K : AllKeys()) CHECK_EQ(CurrentVersion(K), 1);
	CHECK_EQ(CurrentVersion("Future"), 0);
	CHECK_EQ(CurrentVersion("world"), 0);   // case matters
	CHECK_EQ(FileVersion, 1);
}

TEST_CASE("save: slot kinds, names and sagas")
{
	CHECK_EQ(RingSize(SlotKind::Auto), 3);
	CHECK_EQ(RingSize(SlotKind::Rest), 5);
	CHECK_EQ(RingSize(SlotKind::Manual), 5);
	CHECK_EQ_STR(KindName(SlotKind::Auto), "auto");
	CHECK_EQ_STR(KindName(SlotKind::Rest), "rest");
	CHECK_EQ_STR(KindName(SlotKind::Manual), "manual");
	SlotKind K = SlotKind::Auto;
	CHECK(KindFromName("manual", K) && K == SlotKind::Manual);
	CHECK(KindFromName("rest", K) && K == SlotKind::Rest);
	CHECK(!KindFromName("Auto", K));
	CHECK(!KindFromName("", K));

	CHECK(!IsValidSaga(0));
	CHECK(IsValidSaga(1));
	CHECK(IsValidSaga(3));
	CHECK(!IsValidSaga(4));
	CHECK(IsValidSaga(TestSaga));
	CHECK(!IsValidSaga(-1));

	CHECK_EQ_STR(SlotName(1, SlotKind::Auto, 0), "saga1_auto0");
	CHECK_EQ_STR(SlotName(3, SlotKind::Rest, 4), "saga3_rest4");
	CHECK_EQ_STR(SlotName(9, SlotKind::Manual, 2), "saga9_manual2");
	CHECK_EQ_STR(SlotName(1, SlotKind::Auto, 3), "");    // ring of 3
	CHECK_EQ_STR(SlotName(4, SlotKind::Auto, 0), "");
	CHECK_EQ_STR(SlotName(1, SlotKind::Rest, -1), "");

	// every valid name parses back to itself
	const int Sagas[] = { 1, 2, 3, 9 };
	const SlotKind Kinds[] = { SlotKind::Auto, SlotKind::Rest, SlotKind::Manual };
	for (int S : Sagas)
	{
		for (SlotKind Kd : Kinds)
		{
			for (int i = 0; i < RingSize(Kd); ++i)
			{
				int OS = -1, OI = -1;
				SlotKind OK = SlotKind::Auto;
				const std::string Name = SlotName(S, Kd, i);
				CHECK_MSG(ParseSlotName(Name, OS, OK, OI), Name);
				CHECK(OS == S && OK == Kd && OI == i);
			}
		}
	}
	int OS = 7, OI = 7;
	SlotKind OK = SlotKind::Rest;
	const char* const Bad[] = { "", "saga", "saga1", "saga1_", "saga1_auto", "saga1_auto3", "saga0_auto0", "saga4_rest0",
		"saga01_auto0", "saga1_auto00", "saga1_quick0", "saga1_auto0x", "Saga1_auto0", "saga1-auto0", "saga1_manual5", "xsaga1_auto0" };
	for (const char* B : Bad) CHECK_MSG(!ParseSlotName(B, OS, OK, OI), B);
	CHECK(OS == 7 && OI == 7 && OK == SlotKind::Rest);   // untouched on failure
}

TEST_CASE("save: ring choice")
{
	CHECK_EQ(NextRingIndex({}), 0);
	CHECK_EQ(NextRingIndex({ 0, 0, 0 }), 0);                // empty: first
	CHECK_EQ(NextRingIndex({ 100, 0, 0 }), 1);              // first empty
	CHECK_EQ(NextRingIndex({ 100, 200, 0 }), 2);
	CHECK_EQ(NextRingIndex({ 100, 0, 50 }), 1);             // an empty slot beats an older full one
	CHECK_EQ(NextRingIndex({ 300, 100, 200 }), 1);          // oldest
	CHECK_EQ(NextRingIndex({ 300, 200, 100 }), 2);
	CHECK_EQ(NextRingIndex({ 100, 100, 200 }), 0);          // ties: lowest index
	CHECK_EQ(NextRingIndex({ 200, 100, 100 }), 1);
	CHECK_EQ(NextRingIndex({ 5, 4, 3, 2, 1 }), 4);
	// a full ring of three, saved in turn, cycles 0 1 2 0 1 2
	std::vector<int64_t> Ring(3, 0);
	int64_t Clock = 1000;
	const int Want[] = { 0, 1, 2, 0, 1, 2, 0 };
	for (int W : Want)
	{
		const int I = NextRingIndex(Ring);
		CHECK_EQ(I, W);
		Ring[static_cast<size_t>(I)] = ++Clock;
	}
}

TEST_CASE("save: World JSON is exactly IMPL §4.3")
{
	WorldStateData W;
	W.Day = 3;
	W.Hours = 7.25;
	W.PlaytimeS = 812.5;
	W.Weather = 5;
	W.bAutoWeather = false;
	W.WeatherLock = 5;
	W.ChapterId = "ch00_test";
	W.SeasonShift = 0.0;
	RegardEntry V;
	V.Value = 12.5;
	V.PositiveSum = 12.5;
	W.Regard.SetEntry(0, V);
	W.Flags["test_cairn_found"] = 1;
	W.Hoard.insert("hoard_test_feather");
	W.Discovered.insert("isle_vardey");
	W.bHasPose = true;
	W.Pose.PosM = Vec3(120.5, -5300.25, 64.0);
	W.Pose.YawDeg = 90.0;
	W.Pose.bGrounded = true;

	std::string Regard = "{\"place_vardvik\":{\"v\":12.5,\"pos\":12.5}";
	for (int i = 1; i < NumSettlements; ++i) Regard += std::string(",\"") + SettlementIds[i] + "\":{\"v\":0,\"pos\":0}";
	Regard += "}";
	const std::string Expected =
		"{\"clock\":{\"day\":3,\"hours\":7.25,\"playtimeS\":812.5},"
		"\"weather\":{\"preset\":5,\"auto\":false,\"lock\":5},"
		"\"calendar\":{\"chapter\":\"ch00_test\",\"seasonShift\":0},"
		"\"regard\":" + Regard + ","
		"\"flags\":{\"test_cairn_found\":1},"
		"\"hoard\":[\"hoard_test_feather\"],"
		"\"discovered\":[\"isle_vardey\"],"
		"\"pose\":{\"posM\":[120.5,-5300.25,64],\"yawDeg\":90,\"grounded\":true,\"swimming\":false}}";
	CHECK_EQ_STR(W.ToJson().Dump(), Expected);

	// no dragon: no pose member at all
	W.bHasPose = false;
	const Json J = W.ToJson();
	CHECK(!J.Has("pose"));
	CHECK_EQ(J["regard"].Size(), static_cast<size_t>(NumSettlements));
	// hoard and discoveries come out sorted
	W.Hoard = { "c", "a", "b" };
	CHECK_EQ_STR(W.ToJson()["hoard"].Dump(), "[\"a\",\"b\",\"c\"]");
	// defaults: lock -1 means no held weather
	CHECK_EQ(WorldStateData().ToJson()["weather"].Int("lock"), -1);
}

TEST_CASE("save: World round-trips through JSON text")
{
	const WorldStateData In = RichWorld();
	for (int Indent : { -1, 0, 2 })
	{
		WorldStateData Out;
		std::string Err;
		REQUIRE_MSG(RoundTrip(In, Out, Indent, Err), Err);
		CHECK(Out == In);
		CHECK_EQ_STR(Out.ChapterId, "ch03_hrímey");
		CHECK_EQ(Out.Flags.at("þing_count"), -7);
		CHECK(Out.Hoard.count("hoard_ǫrn_bead") == 1);
		CHECK_EQ(Out.Pose.YawDeg, -135.75);
		CHECK(Out.Pose.bSwimming);
	}
	// without a pose
	WorldStateData NoPose = RichWorld();
	NoPose.bHasPose = false;
	WorldStateData Out;
	std::string Err;
	REQUIRE_MSG(RoundTrip(NoPose, Out, -1, Err), Err);
	CHECK(!Out.bHasPose);
	CHECK(Out == NoPose);   // the stale Pose behind bHasPose == false does not count
	// and the default
	WorldStateData Def;
	REQUIRE(RoundTrip(WorldStateData(), Def, -1, Err));
	CHECK(Def == WorldStateData());
	// operator== sees every field
	WorldStateData A = RichWorld(), B = RichWorld();
	B.Flags["x"] = 1;
	CHECK(A != B);
	B = A; B.Regard.Add(11, 1.0);
	CHECK(A != B);
	B = A; B.Pose.PosM.Z += 1.0;
	CHECK(A != B);
	B = A; B.WeatherLock = -1;
	CHECK(A != B);
	B = A; B.bClockHeld = false;
	CHECK(A != B);
	B = A; B.Discovered.insert("isle_new");
	CHECK(A != B);
}

TEST_CASE("save: World reads defaults, ignores unknowns, rejects wrong types")
{
	Json J;
	REQUIRE(Json::Parse(R"({"clock":{"hours":9},"futureThing":{"x":1},"regard":{"place_hagey":{"v":-30},"place_atlantis":{"v":99}}})", J));
	WorldStateData W = RichWorld();
	std::string Err;
	REQUIRE_MSG(WorldStateData::FromJson(J, W, &Err), Err);
	CHECK_EQ(W.Hours, 9.0);
	CHECK_EQ(W.Day, 0);                 // missing: default, not the old value
	CHECK_EQ(W.Weather, 1);
	CHECK(W.bAutoWeather);
	CHECK_EQ(W.WeatherLock, -1);
	CHECK(!W.bClockHeld);               // saves from before the field: the clock runs
	CHECK(!W.bHasPose);
	CHECK(W.Flags.empty());
	CHECK_EQ(W.Regard.Value(SettlementIndex("place_hagey")), -30.0);
	CHECK_EQ(W.Regard.Entry(SettlementIndex("place_hagey")).PositiveSum, 0.0);
	CHECK_EQ(W.Regard.Value(0), 0.0);

	const char* const Bad[] =
	{
		"[]",
		R"({"clock":{"hours":"noon"}})",
		R"({"clock":[]})",
		R"({"weather":{"auto":1}})",
		R"({"weather":{"lock":"none"}})",
		R"({"calendar":{"chapter":5}})",
		R"({"regard":{"place_vardvik":12}})",
		R"({"regard":{"place_vardvik":{"v":"high"}}})",
		R"({"flags":{"a":true}})",
		R"({"hoard":"hoard_x"})",
		R"({"discovered":[1]})",
		R"({"pose":{"posM":[1,2]}})",
		R"({"pose":{"grounded":"yes"}})",
		R"({"pose":true})"
	};
	const WorldStateData Before = RichWorld();
	for (const char* Text : Bad)
	{
		Json B;
		REQUIRE_MSG(Json::Parse(Text, B), Text);
		WorldStateData Keep = Before;
		std::string E;
		CHECK_MSG(!WorldStateData::FromJson(B, Keep, &E), Text);
		CHECK_MSG(!E.empty(), Text);
		CHECK_MSG(Keep == Before, Text);   // a failed read leaves Out alone
	}
	Json B;
	REQUIRE(Json::Parse(R"({"clock":{"day":"three"}})", B));
	CHECK(!WorldStateData::FromJson(B, W, &Err));
	CHECK_EQ_STR(Err, "World.clock.day must be a number");
}

TEST_CASE("save: Story JSON matches IMPL §4.3 and round-trips")
{
	StoryStateData S;
	S.bActive = true;
	S.ChapterId = "ch00_test";
	S.BeatId = "b04_recon";
	S.BeatTimeS = 12.4;
	REQUIRE(Json::Parse(R"({ "marked": [true, false, false], "dwell": [0, 0.6, 0], "hint": 0, "fallbackDone": false })", S.BeatLocal));
	S.Visited = { "b01_inspect", "b02_search", "b03_approach", "b04_recon" };
	S.Choices["b05_choice"] = "north";
	S.Said = { "d.test.001" };
	S.ScenesSeen = { "test_scene" };
	S.Journal = { "j.test_runner" };
	Json Expected;
	REQUIRE(Json::Parse(R"({ "active": true, "chapter": "ch00_test", "beat": "b04_recon", "beatTimeS": 12.4,
		"local": { "marked": [true, false, false], "dwell": [0, 0.6, 0], "hint": 0, "fallbackDone": false },
		"visited": ["b01_inspect", "b02_search", "b03_approach", "b04_recon"],
		"choices": { "b05_choice": "north" }, "said": ["d.test.001"], "scenesSeen": ["test_scene"],
		"journal": ["j.test_runner"], "complete": false, "ending": "" })", Expected));
	CHECK(S.ToJson() == Expected);
	CHECK_EQ_STR(S.ToJson().KeyAt(0), "active");

	const StoryStateData In = RichStory();
	for (int Indent : { -1, 2 })
	{
		StoryStateData Out;
		std::string Err;
		REQUIRE_MSG(RoundTrip(In, Out, Indent, Err), Err);
		CHECK(Out == In);
		CHECK_EQ(Out.Visited.size(), 5u);                 // order and repeats kept
		CHECK_EQ_STR(Out.Visited[4], "b02_search");
		CHECK_EQ_STR(Out.Choices.at("b07_ask"), "spyrja_ǫnnur");
		CHECK_EQ_STR(Out.BeatLocal.Str("note"), "Varðvík");
	}

	// no beat-local progress: null both ways
	StoryStateData Empty;
	CHECK(Empty.ToJson()["local"].IsNull());
	StoryStateData Out;
	std::string Err;
	REQUIRE(RoundTrip(Empty, Out, -1, Err));
	CHECK(Out == Empty);
	CHECK(Out.BeatLocal.IsNull());

	StoryStateData A = RichStory(), B = RichStory();
	B.BeatLocal.Set("hint", Json(2));
	CHECK(A != B);
	B = A; B.Visited.pop_back();
	CHECK(A != B);

	Json Bad;
	REQUIRE(Json::Parse(R"({"local":[1]})", Bad));
	CHECK(!StoryStateData::FromJson(Bad, Out, &Err));
	REQUIRE(Json::Parse(R"({"choices":{"b05":1}})", Bad));
	CHECK(!StoryStateData::FromJson(Bad, Out, &Err));
	REQUIRE(Json::Parse(R"({"visited":"b01"})", Bad));
	CHECK(!StoryStateData::FromJson(Bad, Out, &Err));
	REQUIRE(Json::Parse(R"({"complete":"no"})", Bad));
	CHECK(!StoryStateData::FromJson(Bad, Out, &Err));
}

TEST_CASE("save: Header JSON members and round trip")
{
	const HeaderData In = RichHeader();
	const Json J = In.ToJson();
	const char* const Members[] = { "saga", "kind", "index", "reason", "label", "chapter", "beat", "chapterTitle", "region",
		"day", "hours", "playtimeS", "unixTime", "difficulty", "completionPct", "buildId", "fileVersion" };
	CHECK_EQ(J.Size(), sizeof(Members) / sizeof(Members[0]));
	for (size_t i = 0; i < sizeof(Members) / sizeof(Members[0]); ++i) CHECK_EQ_STR(J.KeyAt(i), Members[i]);

	for (int Indent : { -1, 2 })
	{
		HeaderData Out;
		std::string Err;
		REQUIRE_MSG(RoundTrip(In, Out, Indent, Err), Err);
		CHECK(Out == In);
		CHECK_EQ_STR(Out.Label, "Before the þing — «brave»");
		CHECK_EQ(Out.UnixTime, 1796000000);
	}
	HeaderData Def;
	std::string Err;
	REQUIRE(RoundTrip(HeaderData(), Def, -1, Err));
	CHECK(Def == HeaderData());
	CHECK_EQ_STR(Def.Kind, "auto");
	CHECK_EQ_STR(Def.Difficulty, "normal");

	HeaderData B = In;
	B.CompletionPct = 13.0;
	CHECK(!(B == In));

	Json Bad;
	REQUIRE(Json::Parse(R"({"kind":"quick"})", Bad));
	CHECK(!HeaderData::FromJson(Bad, Def, &Err));
	CHECK_MSG(Err.find("kind") != std::string::npos, Err);
	REQUIRE(Json::Parse(R"({"saga":"one"})", Bad));
	CHECK(!HeaderData::FromJson(Bad, Def, &Err));
}

TEST_CASE("save: World v0 upgrades to exactly the expected v1")
{
	Json Blob = WorldV0Example();
	// the fixture is IMPL §4.3's text
	Json Text;
	REQUIRE(Json::Parse(R"({ "dragon": { "x": 120.5, "y": -5300.25, "z": 64.0, "yaw": 90.0, "grounded": true, "health": 80, "shots": 4 },
		"sky": { "hours": 7.25, "days": 3, "weather": 5, "auto": false },
		"trust": { "place_vardvik": 12.5, "place_hagey": -30 } })", Text));
	CHECK(Blob == Text);

	int Version = 0;
	std::string Err;
	REQUIRE_MSG(Upgrade(KeyWorld, Version, Blob, &Err), Err);
	CHECK_EQ(Version, 1);
	CHECK(!Blob.Has("dragon"));
	CHECK(!Blob.Has("trust"));
	WorldStateData W;
	REQUIRE_MSG(WorldStateData::FromJson(Blob, W, &Err), Err);
	const WorldStateData Want = WorldV0ExampleExpected();
	CHECK(W == Want);
	// the expectation itself, spelled out
	CHECK_EQ(Want.Day, 3);
	CHECK_EQ(Want.Hours, 7.25);
	CHECK_EQ(Want.Weather, 5);
	CHECK(!Want.bAutoWeather);
	CHECK_EQ(Want.WeatherLock, -1);
	CHECK_EQ(Want.Regard.Value(SettlementIndex("place_vardvik")), 12.5);
	CHECK_EQ(Want.Regard.Entry(SettlementIndex("place_vardvik")).PositiveSum, 12.5);
	CHECK_EQ(Want.Regard.Value(SettlementIndex("place_hagey")), -30.0);
	CHECK_EQ(Want.Regard.Entry(SettlementIndex("place_hagey")).PositiveSum, 0.0);
	CHECK(Want.bHasPose);
	CHECK(Want.Pose.PosM == Vec3(120.5, -5300.25, 64.0));
	CHECK(Want.Pose.bGrounded);
	CHECK(!Want.Pose.bSwimming);

	// already current: nothing to do
	Json Same = Blob;
	REQUIRE(Upgrade(KeyWorld, Version, Same, &Err));
	CHECK_EQ(Version, 1);
	CHECK(Same == Blob);

	// a v0 blob without a dragon has no pose
	Json NoDragon = Json::MakeObject();
	Version = 0;
	REQUIRE(Upgrade(KeyWorld, Version, NoDragon, &Err));
	REQUIRE(WorldStateData::FromJson(NoDragon, W, &Err));
	CHECK(!W.bHasPose);
	CHECK(W == WorldStateData());

	// a broken v0 blob fails and says where
	Json Broken;
	REQUIRE(Json::Parse(R"({"sky":{"hours":"late"}})", Broken));
	Version = 0;
	CHECK(!Upgrade(KeyWorld, Version, Broken, &Err));
	CHECK_EQ(Version, 0);
	CHECK_MSG(Err.find("hours") != std::string::npos, Err);
}

TEST_CASE("save: newer versions, unknown keys and missing steps are refused")
{
	std::string Err;
	Json Blob = Json::MakeObject();
	int Version = 2;
	CHECK(!Upgrade(KeyWorld, Version, Blob, &Err));
	CHECK_EQ(Version, 2);
	CHECK_MSG(Err.find("newer") != std::string::npos, Err);

	Version = -1;
	CHECK(!Upgrade(KeyWorld, Version, Blob, &Err));

	// an unknown key's current version is 0: version 0 passes untouched, anything above is newer
	Version = 0;
	CHECK(Upgrade("Future", Version, Blob, &Err));
	CHECK_EQ(Version, 0);
	Version = 1;
	CHECK(!Upgrade("Future", Version, Blob, &Err));

	// Story has no 0->1 step registered: refuse rather than guess
	Version = 0;
	Json Story = Json::MakeObject();
	CHECK(!Upgrade(KeyStory, Version, Story, &Err));
	CHECK_MSG(Err.find("no migration") != std::string::npos, Err);
	CHECK_EQ(Version, 0);

	// a registered step runs; a duplicate registration is refused (built-ins too)
	CHECK(RegisterMigration(KeyStory, 0, &StoryZeroToOne));
	CHECK(!RegisterMigration(KeyStory, 0, &StoryZeroToOne));
	CHECK(!RegisterMigration(KeyWorld, 0, &StoryZeroToOne));
	CHECK(!RegisterMigration("", 0, &StoryZeroToOne));
	CHECK(!RegisterMigration("Hunt", -1, &StoryZeroToOne));
	CHECK(!RegisterMigration("Hunt", 3, nullptr));
	REQUIRE_MSG(Upgrade(KeyStory, Version, Story, &Err), Err);
	CHECK_EQ(Version, 1);
	CHECK(Story.Has("active"));

	// a failing step stops the upgrade where it was
	CHECK(RegisterMigration(KeyHunt, 0, &StepFails));
	Version = 0;
	Json Hunt = Json::MakeObject();
	CHECK(!Upgrade(KeyHunt, Version, Hunt, &Err));
	CHECK_EQ(Version, 0);
	CHECK_MSG(Err.find("deliberate") != std::string::npos, Err);
}

TEST_CASE("save: dump round trip")
{
	DumpData D;
	D.Header = RichHeader();
	D.Blobs[KeyWorld] = BlobText{ 1, RichWorld().ToJson().Dump() };
	D.Blobs[KeyStory] = BlobText{ 1, RichStory().ToJson().Dump() };
	D.Blobs[KeyHunt] = BlobText{ 1, "{}" };
	D.Blobs[KeyAtlas] = BlobText{ 1, "{}" };
	D.Blobs[KeyNeeds] = BlobText{ 1, "{\"hunger\":0.25,\"name\":\"Gestr\"}" };
	D.Blobs["Future"] = BlobText{ 3, "[1,2,{\"a\":null}]" };
	D.Blobs["Damaged"] = BlobText{ 1, "{not json" };

	for (bool bPretty : { true, false })
	{
		const std::string Text = WriteDump(D, bPretty);
		DumpData Back;
		std::string Err;
		REQUIRE_MSG(ReadDump(Text, Back, &Err), Err);
		CHECK(Back.Header == D.Header);
		CHECK_EQ(Back.Blobs.size(), D.Blobs.size());
		for (const auto& KV : D.Blobs)
		{
			REQUIRE_MSG(Back.Blobs.count(KV.first) == 1, KV.first);
			CHECK_MSG(Back.Blobs.at(KV.first) == KV.second, KV.first + ": " + Back.Blobs.at(KV.first).JsonText);
		}
		// the blobs read back into the same state
		WorldStateData W;
		Json WJ;
		REQUIRE(Json::Parse(Back.Blobs.at(KeyWorld).JsonText, WJ));
		REQUIRE(WorldStateData::FromJson(WJ, W, &Err));
		CHECK(W == RichWorld());
	}

	// the document's shape: embedded JSON, known keys first in AllKeys() order
	const std::string Text = WriteDump(D, true);
	Json J;
	REQUIRE(Json::Parse(Text, J));
	CHECK_EQ_STR(J.Str("format"), "dragonflight.save");
	CHECK_EQ(J.Int("fileVersion"), 1);
	CHECK_EQ_STR(J["header"].Str("kind"), "manual");
	CHECK(J["blobs"]["World"]["data"].IsObject());
	CHECK_EQ(J["blobs"]["World"].Int("v"), 1);
	CHECK_EQ(J["blobs"]["World"]["data"]["clock"].Int("day"), 41);
	CHECK_EQ_STR(J["blobs"].KeyAt(0), "World");
	CHECK_EQ_STR(J["blobs"].KeyAt(1), "Story");
	CHECK_EQ_STR(J["blobs"].KeyAt(4), "Needs");
	CHECK(J["blobs"]["Damaged"]["text"].IsString());
	CHECK(Text.find("\n") != std::string::npos);   // pretty: a person can read it
	CHECK(WriteDump(D, false).find("\n") == std::string::npos);
	CHECK(Text.find("Before the þing") != std::string::npos);   // UTF-8 verbatim

	// an empty save (free flight, no blobs) still round-trips
	DumpData Empty;
	DumpData Back;
	std::string Err;
	REQUIRE(ReadDump(WriteDump(Empty), Back, &Err));
	CHECK(Back.Header == Empty.Header);
	CHECK(Back.Blobs.empty());
}

TEST_CASE("save: bad dumps are refused")
{
	DumpData Out;
	Out.Header.Saga = 3;
	std::string Err;
	CHECK(!ReadDump("", Out, &Err));
	CHECK(!ReadDump("[]", Out, &Err));
	CHECK(!ReadDump(R"({"format":"other","fileVersion":1})", Out, &Err));
	CHECK(!ReadDump(R"({"format":"dragonflight.save","fileVersion":2})", Out, &Err));
	CHECK_MSG(Err.find("file version 2") != std::string::npos, Err);
	CHECK(!ReadDump(R"({"format":"dragonflight.save","fileVersion":1,"blobs":{"World":{"data":{}}}})", Out, &Err));
	CHECK(!ReadDump(R"({"format":"dragonflight.save","fileVersion":1,"blobs":{"World":{"v":"1","data":{}}}})", Out, &Err));
	CHECK(!ReadDump(R"({"format":"dragonflight.save","fileVersion":1,"blobs":{"World":{"v":1}}})", Out, &Err));
	CHECK(!ReadDump(R"({"format":"dragonflight.save","fileVersion":1,"blobs":[]})", Out, &Err));
	CHECK(!ReadDump(R"({"format":"dragonflight.save","fileVersion":1,"header":{"kind":"quick"}})", Out, &Err));
	CHECK_EQ(Out.Header.Saga, 3);   // untouched on failure

	// newer BLOB versions are carried as they are: ReadDump does not migrate
	REQUIRE_MSG(ReadDump(R"({"format":"dragonflight.save","fileVersion":1,"blobs":{"World":{"v":7,"data":{"x":1}}}})", Out, &Err), Err);
	CHECK_EQ(Out.Blobs.at("World").Version, 7);
	CHECK_EQ_STR(Out.Blobs.at("World").JsonText, "{\"x\":1}");
	CHECK_EQ(Out.Header.Saga, 0);   // no header: defaults
}
