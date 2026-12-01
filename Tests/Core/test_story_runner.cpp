// DragonCore::StoryRunner (DragonStoryRunner.h): the beat machine on a fake world that teleports
// instantly. An inline fixture chapter uses every archetype; autoplay drives it (and, once P7's
// Data/Story exists, the real test chapter) to its ending.

#include "dtest.h"
#include "Core/DragonSaveBlob.h"
#include "Core/DragonStoryRunner.h"

#include <cstdio>
#include <fstream>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <vector>

using DragonCore::Json;
using DragonCore::StoryRunner;
using DragonCore::RunPhase;
using DragonCore::Vec3;

namespace
{
	// --- the fake world -------------------------------------------------------------------------

	struct FakeWorld final : DragonCore::StoryContext
	{
		Vec3 Pos = Vec3(0.0, -5850.0, 0.0);
		double Agl = 0.0, Speed = 0.0, Hour = 12.0;
		bool bGround = true, bSwim = false, bInteract = false, bScene = false;
		int LinesPlaying = 0;
		std::map<std::string, int> Flags;
		std::map<std::string, double> Regard;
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
		int CountKin() const override { return 0; }
		bool IsDiscovered(const std::string& Id) const override { return Discovered.count(Id) > 0; }
		bool IsScenePlaying() const override { return bScene; }
		bool IsLinePlaying() const override { return LinesPlaying > 0; }
		bool ResolvePoint(const std::string& Ref, Vec3& Out) const override
		{
			// Varðey's centre stands in for every reference the fixture or the real data may use.
			if (Ref == "home") { Out = Vec3(20.0, -5800.0); return true; }
			if (Ref == "spawn") { Out = Vec3(-20.0, -5800.0); return true; }
			if (Ref.compare(0, 5, "isle:") == 0) { Out = Vec3(0.0, -5850.0); return true; }
			return false;
		}

		void Place(const Vec3& P, bool bOnGround, double AglM = 0.0, double SpeedMS = 0.0)
		{
			Pos = Vec3(P.X, P.Y, bOnGround ? 0.0 : AglM);
			bGround = bOnGround;
			Agl = bOnGround ? 0.0 : AglM;
			Speed = SpeedMS;
		}
	};

	/** Records every call; plays lines (2 s) and scenes (3 s) on its own clock. */
	struct FakeActions final : DragonCore::StoryActions
	{
		FakeWorld& W;
		StoryRunner* Runner = nullptr;
		std::vector<std::string> Calls;
		std::vector<std::string> Traces;
		std::map<std::string, Vec3> Markers;
		std::map<std::string, std::pair<double, bool>> MarkerInfo;   // radius, precise
		std::vector<std::pair<std::string, double>> Lines;          // playing: id, seconds left
		std::string Scene;
		double SceneLeft = 0.0;
		int Checkpoints = 0;
		int ObjectiveCalls = 0;
		DragonCore::ObjectiveView View;
		int Prompts = 0;
		DragonCore::PromptView LastPrompt;
		std::vector<std::pair<std::string, std::string>> Ended;
		std::vector<std::string> Said;

		explicit FakeActions(FakeWorld& InW) : W(InW) {}

		void Say(const std::string& Id) override { Calls.push_back("say " + Id); Said.push_back(Id); Lines.push_back({ Id, 2.0 }); W.LinesPlaying = static_cast<int>(Lines.size()); }
		void PlayScene(const std::string& Id) override { Calls.push_back("scene " + Id); Scene = Id; SceneLeft = 3.0; W.bScene = true; }
		void SetMarker(const std::string& Id, const Vec3& At, double R, const std::string&, bool bPrecise) override { Calls.push_back("marker " + Id); Markers[Id] = At; MarkerInfo[Id] = { R, bPrecise }; }
		void RemoveMarker(const std::string& Id) override
		{
			Calls.push_back("unmarker " + Id);
			if (Id == "*") { Markers.clear(); MarkerInfo.clear(); }
			else { Markers.erase(Id); MarkerInfo.erase(Id); }
		}
		void SetFlag(const std::string& N, int V) override { Calls.push_back("flag " + N); W.Flags[N] = V; }
		void AddFlag(const std::string& N, int D) override { Calls.push_back("flagAdd " + N); W.Flags[N] += D; }
		void AddRegard(const std::string& P, double D) override { Calls.push_back("regard " + P); W.Regard[P] += D; }
		void SetSky(const DragonCore::SkySpec& S) override { Calls.push_back("sky " + S.Weather); if (S.bHasHour) W.Hour = S.Hour; }
		void UnlockWeather() override { Calls.push_back("unlockWeather"); }
		void Toast(const std::string& K, const std::string&) override { Calls.push_back("toast " + K); }
		void Journal(const std::string& Id) override { Calls.push_back("journal " + Id); }
		void Hoard(const std::string& Id) override { Calls.push_back("hoard " + Id); }
		void Discover(const std::string& Id) override { Calls.push_back("discover " + Id); W.Discovered.insert(Id); }
		void Checkpoint(const std::string& Why) override { Calls.push_back("checkpoint " + Why); ++Checkpoints; }
		void Teleport(const Vec3& At, double, bool bGround, double Agl) override { Calls.push_back("teleport"); W.Place(At, bGround, Agl); }
		void ShowObjective(const DragonCore::ObjectiveView& V) override { View = V; ++ObjectiveCalls; }
		void ShowPrompt(const DragonCore::PromptView& V) override { LastPrompt = V; ++Prompts; }
		void ApplyCalendar(const DragonCore::Calendar::ChapterDate& D) override { Calls.push_back("calendar " + D.ChapterId); }
		void ChapterEnded(const std::string& C, const std::string& E) override { Ended.push_back({ C, E }); }
		void Trace(const std::string& L) override { Traces.push_back(L); }

		/** Ages lines and the scene; tells the runner what finished. */
		void Advance(double Dt)
		{
			if (W.bScene)
			{
				SceneLeft -= Dt;
				if (SceneLeft <= 0.0) FinishScene();
			}
			for (size_t i = 0; i < Lines.size();)
			{
				Lines[i].second -= Dt;
				if (Lines[i].second <= 0.0)
				{
					const std::string Id = Lines[i].first;
					Lines.erase(Lines.begin() + static_cast<long>(i));
					if (Runner) Runner->NotifyLineFinished(Id);
				}
				else ++i;
			}
			W.LinesPlaying = static_cast<int>(Lines.size());
		}

		void FinishScene()
		{
			W.bScene = false;
			if (Runner && !Scene.empty()) Runner->NotifySceneFinished(Scene);
			Scene.clear();
		}

		bool Traced(const std::string& Needle) const
		{
			for (const std::string& T : Traces)
				if (T.find(Needle) != std::string::npos) return true;
			return false;
		}
		int CountCalls(const std::string& Prefix) const
		{
			int N = 0;
			for (const std::string& C : Calls) N += C.compare(0, Prefix.size(), Prefix) == 0 ? 1 : 0;
			return N;
		}
	};

	// --- the fixture: every archetype once ----------------------------------------------------

	const char* FixtureStory = R"({ "format": 1, "id": "fixture", "title": "@story.title", "start": "ch_fx",
		"chapters": [ { "id": "ch_fx", "file": "chapters/ch_fx.json", "act": 0, "number": 0, "title": "@fx.title",
		                "calendar": { "declination": -2.0, "label": "@cal.test" }, "next": "" } ],
		"dialogue": [ "dialogue/{lang}/fx.json" ], "scenes": [ "scenes/fx_scene.json" ], "endings": "endings.json" })";

	const char* FixtureEndings = R"({ "format": 1,
		"endings": [ { "id": "end_test", "title": "@end.test", "when": { "flag": "fx_complete" } },
		             { "id": "end_peace", "title": "@end.peace", "when": { "kinCount": { "ge": 9 } } } ],
		"default": "end_hunted" })";

	const char* FixtureChapter = R"({ "id": "ch_fx", "title": "@fx.title", "start": "b01_inspect",
		"points": { "lair": [0, -5850], "stoneA": [30, -5850], "stoneB": [-30, -5850], "cairn": [900, -5000],
		            "seal": [-500, -5400], "r1": [200, -6200], "r2": [300, -6200], "r3": [400, -6200],
		            "north": [0, -6500], "south": [0, -5300], "net1": [100, -5700], "net2": [130, -5700], "net3": [160, -5700],
		            "stone": [-200, -6000] },
		"beats": [
			{ "id": "b01_inspect", "type": "inspect", "objective": "@fx.b01.obj", "sub": "@fx.b01.sub",
			  "enter": [ { "scene": "fx_scene" }, { "say": "d.fx.001" }, { "marker": { "id": "m_lair", "at": "pt:lair", "label": "@m.lair" } } ],
			  "params": { "points": [ "pt:stoneA", "pt:stoneB" ], "r": 10, "restAt": "pt:lair", "restR": 15, "rest": 3 },
			  "exit": [ { "unmarker": "m_lair" } ],
			  "next": "b02_search" },
			{ "id": "b02_search", "type": "search", "objective": "@fx.b02.obj", "sub": "@fx.b02.sub",
			  "sky": { "hour": 6.5, "weather": "fog", "lockWeather": true },
			  "params": { "at": "pt:cairn", "r": 60, "aglMax": 120,
			              "warmth": [ { "r": 250, "word": "@warm.closer" }, { "r": 600, "word": "@warm.close" } ] },
			  "trigger": { "grounded": true },
			  "fallback": { "after": 180, "actions": [ { "say": "d.fx.012" } ], "complete": true },
			  "exit": [ { "flag": { "fx_cairn": 1 } }, { "unlockWeather": true } ],
			  "next": [ { "if": { "flag": "fx_shortcut" }, "goto": "b04_recon" }, { "goto": "b03_approach" } ] },
			{ "id": "b03_approach", "type": "approach",
			  "params": { "at": "pt:seal", "r": 20, "speedMax": 5, "scareR": 120, "scareSpeed": 25, "onScare": [ { "say": "d.fx.scare" } ] },
			  "next": "b04_recon" },
			{ "id": "b04_recon", "type": "recon", "params": { "points": [ "pt:r1", "pt:r2", "pt:r3" ], "r": 30, "dwell": 1.5, "need": 3 },
			  "next": "b05_choice" },
			{ "id": "b05_choice", "type": "choice", "params": { "options": [
				{ "id": "north", "when": { "near": { "at": "pt:north", "r": 40 } }, "goto": "b06a_listen" },
				{ "id": "south", "when": { "near": { "at": "pt:south", "r": 40 } }, "goto": "b06b_listen" } ], "default": "north" } },
			{ "id": "b06a_listen", "type": "listen", "params": { "at": "pt:north", "r": 30, "lines": [ "d.fx.n1", "d.fx.n2" ], "still": 1, "gap": 0.6 },
			  "next": "b07_liberate" },
			{ "id": "b06b_listen", "type": "listen", "params": { "at": "pt:south", "r": 30, "lines": [ "d.fx.s1", "d.fx.s2" ] },
			  "next": "b07_liberate" },
			{ "id": "b07_liberate", "type": "liberate",
			  "params": { "points": [ "pt:net1", "pt:net2", "pt:net3" ], "r": 8, "need": 2, "hold": 1, "grounded": true, "prompt": "@ui.prompt.free" },
			  "next": "b08_escape" },
			{ "id": "b08_escape", "type": "escape", "params": { "from": "start", "distance": 600, "timeLimit": 60 }, "next": "b09_interact" },
			{ "id": "b09_interact", "type": "interact", "params": { "at": "pt:stone", "r": 10, "hold": 1, "grounded": true },
			  "exit": [ { "flag": { "fx_stone": 1 } }, { "journal": "j.fx" } ], "next": "b10_deliver" },
			{ "id": "b10_deliver", "type": "deliver", "params": { "at": "pt:lair", "r": 30, "aglMax": 10, "requireFlag": "fx_stone" },
			  "next": "b11_rest" },
			{ "id": "b11_rest", "type": "custom", "trigger": { "all": [ { "grounded": true }, { "held": 2 } ] },
			  "exit": [ { "flag": { "fx_complete": 1 } } ], "next": [ { "end": "auto" } ] } ] })";

	/** Loads the fixture (once) into Data. */
	const DragonCore::StoryData& Fixture()
	{
		static DragonCore::StoryData Data;
		static bool bLoaded = false;
		if (!bLoaded)
		{
			std::map<std::string, std::string> Files = {
				{ "story.json", FixtureStory }, { "endings.json", FixtureEndings }, { "chapters/ch_fx.json", FixtureChapter } };
			std::vector<std::string> Errors;
			const bool bOk = DragonCore::LoadStory([&Files](const std::string& Rel, std::string& Out)
			{
				const auto It = Files.find(Rel);
				if (It == Files.end()) return false;
				Out = It->second;
				return true;
			}, Data, Errors);
			if (!bOk)
				for (const std::string& E : Errors) std::printf("fixture: %s\n", E.c_str());
			bLoaded = true;
		}
		return Data;
	}

	/** A runner, its fake world and its recorder, wired together. */
	struct Rig
	{
		FakeWorld W;
		FakeActions A{ W };
		StoryRunner R;
		double SceneAge = 0.0;

		explicit Rig(const DragonCore::StoryData& Data = Fixture())
		{
			A.Runner = &R;
			R.SetData(&Data);
		}

		void Step(double Dt)
		{
			A.Advance(Dt);
			R.Tick(Dt, W, A);
		}

		void Run(double Seconds, double Dt = 0.1)
		{
			const int N = static_cast<int>(Seconds / Dt + 0.5);
			for (int i = 0; i < N; ++i) Step(Dt);
		}

		/** Starts the chapter and lets the opening scene end, so a test can jump straight to its beat. */
		void StartAt(const std::string& BeatId)
		{
			R.StartChapter("ch_fx", W, A);
			A.FinishScene();
			if (BeatId != "b01_inspect") R.JumpTo(BeatId, W, A);
		}

		/** One autoplay step as the director does it, but teleporting exactly. Scenes are skipped 1 s in. */
		void AutoStep(double Dt)
		{
			DragonCore::AutoplayGoal G;
			if (!R.GetAutoplayGoal(W, G)) return;
			if (W.bScene)
			{
				SceneAge += Dt;
				if (SceneAge >= 1.0) { A.FinishScene(); SceneAge = 0.0; }
			}
			if (G.bMove) W.Place(G.PosM, G.bGround, G.AglM, 0.0);
			W.bInteract = G.bInteract;
			Step(Dt);
		}

		/** Autoplays until the chapter completes or Limit seconds pass; false on a stall. */
		bool Autoplay(double Limit = 600.0, double Dt = 0.1, std::string* OutWhy = nullptr)
		{
			double T = 0.0, Stall = 0.0;
			std::string LastBeat = R.BeatId();
			size_t LastVisited = R.Snapshot().Visited.size();
			while (T < Limit && R.IsRunning())
			{
				AutoStep(Dt);
				T += Dt;
				const size_t V = R.Snapshot().Visited.size();
				if (R.BeatId() != LastBeat || V != LastVisited) { LastBeat = R.BeatId(); LastVisited = V; Stall = 0.0; }
				else if ((Stall += Dt) > 90.0)
				{
					if (OutWhy) *OutWhy = "stalled on " + LastBeat;
					return false;
				}
			}
			if (!R.IsComplete() && OutWhy) *OutWhy = "time out on " + R.BeatId();
			return R.IsComplete();
		}
	};

	std::string Dump(const std::vector<std::string>& L, size_t Last = 25)
	{
		std::string S;
		for (size_t i = L.size() > Last ? L.size() - Last : 0; i < L.size(); ++i) S += "    " + L[i] + "\n";
		return S;
	}
}

TEST_CASE("runner: the fixture loads")
{
	const DragonCore::StoryData& D = Fixture();
	REQUIRE(D.Chapters.size() == 1u);
	CHECK_EQ(D.Chapters[0].Beats.size(), 12u);
	std::set<int> Types;
	for (const DragonCore::Beat& B : D.Chapters[0].Beats) Types.insert(static_cast<int>(B.Type));
	CHECK_EQ(Types.size(), 11u);   // every archetype
}

TEST_CASE("runner: start enters the first beat with markers, objective, checkpoint and trace")
{
	Rig G;
	REQUIRE(G.R.StartChapter("ch_fx", G.W, G.A));
	CHECK(G.R.Phase() == RunPhase::Active);
	CHECK_EQ_STR(G.R.BeatId(), "b01_inspect");
	CHECK_EQ(G.A.CountCalls("calendar ch_fx"), 1);
	// the opening scene blocks saving: the beat's checkpoint waits for it, it is not dropped
	CHECK_EQ(G.A.Checkpoints, 0);
	CHECK(G.R.IsCheckpointPending());
	CHECK(G.A.Traced("checkpoint checkpoint deferred (scene playing)"));
	CHECK(G.A.Traced("enter chapter=ch_fx beat=b01_inspect t=0.00"));
	CHECK(G.A.Traced("action scene fx_scene"));
	CHECK(G.A.Markers.count("b01_inspect.p0") && G.A.Markers.count("b01_inspect.p1") && G.A.Markers.count("m_lair"));
	CHECK_EQ_STR(G.A.View.Line, "@fx.b01.obj");
	CHECK_EQ_STR(G.A.View.ChapterTitle, "@fx.title");
	CHECK(G.A.View.bHasTarget);
	CHECK(G.A.View.TargetM == Vec3(30.0, -5850.0));
	CHECK(G.A.View.Serial > 0u);
	G.Step(0.1);
	CHECK_EQ(G.A.Checkpoints, 0);         // still in the scene
	G.A.FinishScene();
	G.Step(0.1);
	CHECK_EQ(G.A.Checkpoints, 1);         // the first tick after it
	CHECK(!G.R.IsCheckpointPending());
	CHECK(G.A.Traced("checkpoint checkpoint made now"));
	G.Run(1.0);
	CHECK_EQ(G.A.Checkpoints, 1);
	// the checkpoint comes after the enter actions
	size_t Say = 0, Check = 0;
	for (size_t i = 0; i < G.A.Calls.size(); ++i)
	{
		if (G.A.Calls[i] == "say d.fx.001") Say = i;
		if (G.A.Calls[i] == "checkpoint checkpoint") Check = i;
	}
	CHECK_MSG(Say < Check, Dump(G.A.Calls, 40));
	CHECK(!G.R.StartChapter("ch_nope", G.W, G.A));
	CHECK(G.A.Traced("error chapter=ch_nope"));
}

TEST_CASE("runner: a scene freezes beat time and blocks progress")
{
	Rig G;
	G.R.StartChapter("ch_fx", G.W, G.A);
	REQUIRE(G.W.bScene);
	G.Run(2.0);   // the scene lasts 3 s in the fake
	CHECK_NEAR(G.R.BeatTime(), 0.0, 0.0);
	G.Run(1.5);
	CHECK(!G.W.bScene);
	CHECK(G.R.BeatTime() > 0.0);
	CHECK(G.R.BeatTime() < 1.0);
	CHECK(G.R.Snapshot().ScenesSeen.count("fx_scene") == 1u);
}

TEST_CASE("runner: inspect visits on foot, then rests; hold and advance; exit and next")
{
	Rig G;
	G.StartAt("b01_inspect");
	G.W.Place(Vec3(30.0, -5850.0), false, 5.0);   // over it, not on foot: does not count
	G.Run(0.5);
	CHECK(G.A.Markers.count("b01_inspect.p0") == 1u);
	G.W.Place(Vec3(30.0, -5850.0), true);
	G.Run(0.2);
	CHECK(G.A.Markers.count("b01_inspect.p0") == 0u);
	CHECK(G.A.View.TargetM == Vec3(-30.0, -5850.0));
	G.W.Place(Vec3(-30.0, -5850.0), true);
	G.Run(0.2);
	CHECK(G.A.Markers.count("b01_inspect.target") == 1u);   // rest spot
	G.W.Place(Vec3(5.0, -5850.0), true, 0.0, 2.0);          // at the lair but walking: no rest
	G.Run(4.0);
	CHECK(G.R.Phase() == RunPhase::Active);
	G.W.Speed = 0.0;
	G.Run(2.9);
	CHECK(G.R.Phase() == RunPhase::Active);
	G.Run(0.2);
	CHECK(G.R.Phase() == RunPhase::Holding);
	CHECK(G.R.IsSaveBlocked());
	G.Run(0.4);
	CHECK(G.R.Phase() == RunPhase::Advancing);
	CHECK(G.A.Traced("done beat=b01_inspect"));
	CHECK(G.A.Markers.empty());   // its own markers and the exit's unmarker
	CHECK(G.A.View.bDone);
	G.Run(1.5);
	CHECK_EQ_STR(G.R.BeatId(), "b02_search");
	CHECK(G.A.Traced("exit beat=b01_inspect next=b02_search"));
	CHECK(G.A.CountCalls("sky fog") == 1);
	CHECK(!G.R.IsSaveBlocked());
}

TEST_CASE("runner: search guidance: area circle, warmth, hints at 30 and 60 s, fallback")
{
	Rig G;
	G.StartAt("b02_search");
	G.W.Place(Vec3(0.0, -5850.0), false, 50.0);   // ~1.2 km away
	G.Step(0.1);
	const Vec3 Cairn(900.0, -5000.0);
	REQUIRE(G.A.MarkerInfo.count("b02_search.target"));
	CHECK(!G.A.MarkerInfo["b02_search.target"].second);
	CHECK_NEAR(G.A.MarkerInfo["b02_search.target"].first, 180.0, 1e-9);   // max(3 r, 150)
	CHECK_NEAR(DragonCore::Dist2D(G.A.Markers["b02_search.target"], Cairn), 90.0, 1e-6);   // 1.5 r off
	CHECK_NEAR(G.A.View.AreaRadiusM, 180.0, 1e-9);
	CHECK_EQ_STR(G.A.View.Sub, "@fx.b02.sub");

	// warmth: the narrowest band he is inside
	G.W.Place(Vec3(900.0, -5500.0), false, 50.0);   // 500 m
	G.Step(0.1);
	CHECK_EQ_STR(G.A.View.Sub, "@warm.close");
	G.W.Place(Vec3(900.0, -5200.0), false, 50.0);   // 200 m
	G.Step(0.1);
	CHECK_EQ_STR(G.A.View.Sub, "@warm.closer");
	G.W.Place(Vec3(900.0, -5040.0), false, 200.0);  // within r, too high
	G.Step(0.1);
	CHECK_EQ_STR(G.A.View.Sub, "@warm.lower");
	G.W.Place(Vec3(0.0, -5850.0), false, 50.0);

	// default hints: compass at 30 s, precise marker at 60 s
	G.Run(29.0);
	CHECK_EQ(G.R.HintLevel(), 0);
	G.Run(0.6);
	CHECK_EQ(G.R.HintLevel(), 1);
	CHECK(G.A.Traced("hint beat=b02_search level=1 t=30.00"));
	CHECK_EQ_STR(G.A.View.Sub, "@hint.compass");
	CHECK_EQ_STR(G.A.View.SubArg, "se");   // the cairn is south-east of the lair (north is -Y)
	CHECK(!G.A.MarkerInfo["b02_search.target"].second);
	G.Run(30.0);
	CHECK_EQ(G.R.HintLevel(), 2);
	CHECK(G.A.Traced("hint beat=b02_search level=2 t=60.00"));
	CHECK(G.A.MarkerInfo["b02_search.target"].second);
	CHECK(G.A.Markers["b02_search.target"] == Cairn);
	CHECK_NEAR(G.A.View.AreaRadiusM, 0.0, 0.0);
	CHECK(G.A.View.TargetM == Cairn);

	// never soft-lock: the fallback at 180 s completes the beat
	G.Run(119.0);
	CHECK(G.R.Phase() == RunPhase::Active);
	CHECK(!G.A.Traced("fallback beat=b02_search"));
	G.Run(1.2);
	CHECK(G.A.Traced("fallback beat=b02_search t=180.00"));
	CHECK(G.A.CountCalls("say d.fx.012") == 1);
	G.Run(2.0);
	CHECK_EQ_STR(G.R.BeatId(), "b03_approach");
	CHECK_EQ(G.W.Flags["fx_cairn"], 1);
	CHECK(G.A.CountCalls("unlockWeather") == 1);
}

TEST_CASE("runner: search done needs the trigger too; next rules pick by condition")
{
	Rig G;
	G.StartAt("b02_search");
	G.W.Flags["fx_shortcut"] = 1;
	G.W.Place(Vec3(900.0, -5000.0), false, 30.0);   // in range and low, but the trigger wants him on foot
	G.Run(2.0);
	CHECK(G.R.Phase() == RunPhase::Active);
	G.W.Place(Vec3(900.0, -5000.0), true);
	G.Run(2.0);
	CHECK_EQ_STR(G.R.BeatId(), "b04_recon");
	CHECK(G.A.Traced("exit beat=b02_search next=b04_recon"));
}

TEST_CASE("runner: explicit hints are said once and replace the sub-line")
{
	// A chapter of its own: a search with explicit hints.
	static DragonCore::StoryData D;
	std::vector<std::string> E;
	DragonCore::Chapter C;
	Json J;
	REQUIRE(Json::Parse(R"({ "id": "ch_h", "start": "s", "beats": [ { "id": "s", "type": "search", "sub": "@s",
		"params": { "at": [1000, 0], "r": 10 }, "fallback": { "after": 300 },
		"hints": [ { "after": 10, "sub": "@h1", "say": "d.h1" }, { "after": 20, "compass": true }, { "after": 40, "preciseMarker": true } ],
		"next": [ { "end": "end_h" } ] } ] })", J));
	REQUIRE(DragonCore::ParseChapter(J, C, "ch_h.json", E));
	D.Chapters.push_back(C);
	D.Endings.push_back(DragonCore::Ending{ "end_h", "@end.h", false, DragonCore::Cond(), 0 });
	Rig G(D);
	G.W.Place(Vec3(0.0, 0.0), false, 30.0);
	REQUIRE(G.R.StartChapter("ch_h", G.W, G.A));
	CHECK(G.A.View.AreaRadiusM > 0.0);
	G.Run(10.05);
	CHECK_EQ(G.R.HintLevel(), 1);
	CHECK_EQ_STR(G.A.View.Sub, "@h1");
	CHECK_EQ(G.A.CountCalls("say d.h1"), 1);
	G.Run(10.0);
	CHECK_EQ(G.R.HintLevel(), 2);
	CHECK_EQ_STR(G.A.View.Sub, "@hint.compass");
	CHECK_EQ_STR(G.A.View.SubArg, "e");
	CHECK_NEAR(G.A.View.AreaRadiusM, 0.0, 0.0);   // hint level 2 makes a search marker precise (IMPL §6.4)
	G.Run(30.0);
	CHECK_EQ(G.R.HintLevel(), 3);
	CHECK_EQ(G.A.CountCalls("say d.h1"), 1);
	// the end rule names an ending explicitly
	G.W.Place(Vec3(1000.0, 0.0), true);
	G.Run(3.0);
	CHECK(G.R.IsComplete());
	CHECK_EQ_STR(G.R.EndingId(), "end_h");
	REQUIRE(G.A.Ended.size() == 1u);
	CHECK_EQ_STR(G.A.Ended[0].second, "end_h");
}

TEST_CASE("runner: approach: the skittish rule")
{
	Rig G;
	G.StartAt("b03_approach");
	const Vec3 Seal(-500.0, -5400.0);
	G.W.Place(Vec3(-500.0, -5300.0), false, 20.0, 40.0);   // 100 m, fast
	G.Step(0.1);
	CHECK_EQ(G.A.CountCalls("say d.fx.scare"), 1);
	G.Run(1.0);
	CHECK_EQ(G.A.CountCalls("say d.fx.scare"), 1);         // one startle per pass
	CHECK(G.A.Traced("scare beat=b03_approach n=1"));
	G.W.Speed = 3.0;
	G.Step(0.1);
	G.W.Speed = 40.0;
	G.Step(0.1);
	CHECK_EQ(G.A.CountCalls("say d.fx.scare"), 2);
	CHECK_EQ(G.R.Snapshot().BeatLocal.Int("scares"), 2);
	// slow and close: done
	G.W.Place(Seal + Vec3(5.0, 0.0), true, 0.0, 2.0);
	G.Run(0.2);
	CHECK(G.R.Phase() == RunPhase::Holding);
	// a fast pass while holding resets the hold
	G.W.Speed = 30.0;
	G.Step(0.1);
	CHECK(G.R.Phase() == RunPhase::Active);
	G.W.Speed = 2.0;
	G.Run(2.5);
	CHECK_EQ_STR(G.R.BeatId(), "b04_recon");
}

TEST_CASE("runner: recon: dwell resets on leaving; marks persist")
{
	Rig G;
	G.StartAt("b04_recon");
	CHECK_EQ(G.A.Markers.count("b04_recon.p0") + G.A.Markers.count("b04_recon.p1") + G.A.Markers.count("b04_recon.p2"), 3u);
	G.W.Place(Vec3(200.0, -6200.0), false, 40.0);
	G.Run(1.0);
	G.W.Place(Vec3(0.0, 0.0), false, 40.0);
	G.Step(0.1);
	G.W.Place(Vec3(200.0, -6200.0), false, 40.0);
	G.Run(1.0);
	CHECK_EQ(G.A.Markers.count("b04_recon.p0"), 1u);   // 1 s + 1 s, not 1.5 s in a row
	G.Run(0.6);
	CHECK_EQ(G.A.Markers.count("b04_recon.p0"), 0u);
	CHECK(G.A.Traced("mark beat=b04_recon point=0"));
	CHECK(G.A.View.TargetM == Vec3(300.0, -6200.0));
	const Json L = G.R.Snapshot().BeatLocal;
	CHECK(L["marked"][0].AsBool());
	CHECK(!L["marked"][1].AsBool());
}

TEST_CASE("runner: choice: the first option that holds decides the branch")
{
	Rig G;
	G.StartAt("b05_choice");
	CHECK(G.A.Markers.count("b05_choice.p0") && G.A.Markers.count("b05_choice.p1"));
	G.W.Place(Vec3(0.0, -5300.0), true);   // south
	G.Run(2.0);
	CHECK_EQ_STR(G.R.BeatId(), "b06b_listen");
	CHECK_EQ_STR(G.R.Snapshot().Choices["b05_choice"], "south");
	CHECK(G.A.Traced("exit beat=b05_choice next=b06b_listen"));
}

TEST_CASE("runner: choice: nobody chooses, the default is taken after 240 s")
{
	Rig G;
	G.StartAt("b05_choice");
	G.W.Place(Vec3(5000.0, 0.0), false, 100.0);
	G.Run(239.0);
	CHECK_EQ_STR(G.R.BeatId(), "b05_choice");
	G.Run(3.0);
	CHECK_EQ_STR(G.R.BeatId(), "b06a_listen");
	CHECK_EQ_STR(G.R.Snapshot().Choices["b05_choice"], "north");
	CHECK(G.A.Traced("fallback beat=b05_choice t=240.00"));
}

TEST_CASE("runner: listen waits for him and for each line")
{
	Rig G;
	G.StartAt("b06a_listen");
	G.W.Place(Vec3(0.0, -6000.0), false, 50.0);   // away
	G.Run(5.0);
	CHECK_EQ(G.A.CountCalls("say d.fx.n1"), 0);
	G.W.Place(Vec3(0.0, -6500.0), true);
	G.Step(0.1);
	CHECK_EQ(G.A.CountCalls("say d.fx.n1"), 1);
	G.W.Place(Vec3(0.0, -6000.0), false, 50.0);   // leaves while it plays: it still finishes
	G.Run(5.0);
	CHECK(G.R.Snapshot().Said.count("d.fx.n1") == 1u);
	CHECK_EQ(G.A.CountCalls("say d.fx.n2"), 0);   // the next waits for him
	CHECK(G.R.Phase() == RunPhase::Active);
	G.W.Place(Vec3(0.0, -6500.0), true);
	G.Run(0.5);
	CHECK_EQ(G.A.CountCalls("say d.fx.n2"), 0);   // gap 0.6 s
	G.Run(0.2);
	CHECK_EQ(G.A.CountCalls("say d.fx.n2"), 1);
	CHECK(G.R.Phase() == RunPhase::Active);       // until the line finishes
	G.Run(2.0);
	CHECK(G.R.Phase() != RunPhase::Active);
	G.Run(2.0);
	CHECK_EQ_STR(G.R.BeatId(), "b07_liberate");
}

TEST_CASE("runner: liberate: prompt with hold progress, need 2 of 3")
{
	Rig G;
	G.StartAt("b07_liberate");
	G.W.Place(Vec3(0.0, 0.0), true);
	G.Run(0.5);
	CHECK_EQ(G.A.Prompts, 0);                     // out of range: nothing
	G.W.Place(Vec3(100.0, -5700.0), false, 3.0);   // in range, not on his feet
	G.Step(0.1);
	CHECK_EQ(G.A.Prompts, 1);
	CHECK(G.A.LastPrompt.bBlocked);
	CHECK_EQ_STR(G.A.LastPrompt.Text, "@ui.prompt.free");
	G.W.Place(Vec3(100.0, -5700.0), true);
	G.W.bInteract = true;
	G.Run(0.5);
	CHECK_NEAR(G.A.LastPrompt.Hold01, 0.5, 1e-6);
	CHECK(!G.A.LastPrompt.bBlocked);
	G.W.bInteract = false;
	G.Step(0.1);
	CHECK_NEAR(G.A.LastPrompt.Hold01, 0.0, 0.0);   // let go: start again
	G.W.bInteract = true;
	G.Run(1.0);
	CHECK(G.A.Traced("freed beat=b07_liberate point=0"));
	G.W.Place(Vec3(160.0, -5700.0), true);
	G.Run(1.0);
	CHECK(G.A.Traced("freed beat=b07_liberate point=2"));
	CHECK(G.R.Phase() != RunPhase::Active);
	CHECK_EQ(G.A.Markers.count("b07_liberate.p1"), 1u);   // the one left alone keeps its marker until exit
	G.Run(2.0);
	CHECK_EQ_STR(G.R.BeatId(), "b08_escape");
	CHECK_EQ(G.A.Markers.count("b07_liberate.p1"), 0u);
}

TEST_CASE("runner: escape: time out restarts from where he is")
{
	Rig G;
	G.W.Place(Vec3(0.0, -5850.0), false, 60.0);
	G.StartAt("b08_escape");
	const int Entered = G.R.BeatsEntered();
	G.W.Place(Vec3(300.0, -5850.0), false, 60.0);
	G.Run(59.0);
	CHECK_EQ_STR(G.R.BeatId(), "b08_escape");
	G.Run(1.1);
	CHECK(G.A.Traced("timeout beat=b08_escape t=60.00"));
	CHECK_EQ(G.R.BeatsEntered(), Entered + 1);
	CHECK(G.R.BeatTime() < 1.0);
	// "from" is now where he stood at the restart: 300 m further is not enough
	G.W.Place(Vec3(800.0, -5850.0), false, 60.0);
	G.Run(1.0);
	CHECK(G.R.Phase() == RunPhase::Active);
	G.W.Place(Vec3(950.0, -5850.0), false, 60.0);
	G.Run(0.2);
	CHECK(G.R.Phase() != RunPhase::Active);
}

TEST_CASE("runner: interact, deliver (needs its flag), custom held, then the auto ending")
{
	Rig G;
	G.StartAt("b09_interact");
	G.W.Place(Vec3(-200.0, -6000.0), true);
	G.W.bInteract = true;
	G.Run(0.5);
	CHECK_NEAR(G.A.LastPrompt.Hold01, 0.5, 1e-6);
	CHECK_EQ_STR(G.A.LastPrompt.Text, "@ui.prompt.interact");
	G.Run(0.6);
	G.W.bInteract = false;   // letting go after the hold does not undo it
	G.Run(2.5);
	CHECK_EQ_STR(G.R.BeatId(), "b10_deliver");
	CHECK(G.R.Snapshot().Journal.count("j.fx") == 1u);

	G.W.Flags.erase("fx_stone");   // deliver needs it
	G.W.Place(Vec3(0.0, -5850.0), true);
	G.Run(2.0);
	CHECK(G.R.Phase() == RunPhase::Active);
	G.W.Flags["fx_stone"] = 1;
	G.Run(2.0);
	CHECK_EQ_STR(G.R.BeatId(), "b11_rest");

	G.W.Place(Vec3(0.0, -5850.0), false, 10.0);
	G.Run(3.0);
	CHECK(G.R.Phase() == RunPhase::Active);
	G.W.bGround = true;
	G.Run(1.9);
	CHECK(G.R.Phase() == RunPhase::Active);
	G.Run(0.2);
	CHECK(G.R.Phase() == RunPhase::Holding);
	G.Run(2.0);
	CHECK(G.R.IsComplete());
	CHECK(!G.R.IsRunning());
	CHECK_EQ_STR(G.R.EndingId(), "end_test");
	CHECK(G.A.Traced("end chapter=ch_fx ending=end_test"));
	REQUIRE(G.A.Ended.size() == 1u);
	CHECK_EQ_STR(G.A.Ended[0].first, "ch_fx");
	CHECK(G.A.View.Line.empty());
	const DragonCore::Save::StoryStateData S = G.R.Snapshot();
	CHECK(!S.bActive);
	CHECK(S.bComplete);
	CHECK_EQ_STR(S.EndingId, "end_test");
	DragonCore::AutoplayGoal Goal;
	CHECK(!G.R.GetAutoplayGoal(G.W, Goal));
}

TEST_CASE("runner: the auto ending falls back to the default; an empty end goes on to the next chapter")
{
	static DragonCore::StoryData D;
	D.Clear();
	std::vector<std::string> E;
	Json J1, J2;
	REQUIRE(Json::Parse(R"({ "id": "c1", "start": "a", "beats": [ { "id": "a", "trigger": { "always": true }, "next": [ { "end": "" } ] } ] })", J1));
	REQUIRE(Json::Parse(R"({ "id": "c2", "start": "b", "beats": [ { "id": "b", "trigger": { "always": true } } ] })", J2));
	DragonCore::Chapter C1, C2;
	REQUIRE(DragonCore::ParseChapter(J1, C1, "c1.json", E));
	REQUIRE(DragonCore::ParseChapter(J2, C2, "c2.json", E));
	C1.NextChapter = "c2";
	D.Chapters = { C1, C2 };
	Json W;
	REQUIRE(Json::Parse(R"({"format":1,"endings":[{"id":"end_flag","when":{"flag":"never_set"}}],"default":"end_hunted"})", W));
	REQUIRE(DragonCore::ParseEndings(W, D, "endings.json", E));
	Rig G(D);
	REQUIRE(G.R.StartChapter("c1", G.W, G.A));
	G.Run(4.0);
	REQUIRE(G.A.Ended.size() >= 1u);
	CHECK_EQ_STR(G.A.Ended[0].first, "c1");
	CHECK_EQ_STR(G.A.Ended[0].second, "");
	CHECK(G.A.CountCalls("calendar c2") == 1);
	G.Run(4.0);
	CHECK(G.R.IsComplete());
	CHECK_EQ_STR(G.R.EndingId(), "end_hunted");   // c2 has no next and no rule: "auto", nothing matches
	CHECK(G.R.Snapshot().Visited == std::vector<std::string>{ "b" });   // visited is per chapter
}

TEST_CASE("runner: autoplay of the fixture reaches its ending")
{
	Rig G;
	REQUIRE(G.R.StartChapter("ch_fx", G.W, G.A));
	std::string Why;
	const bool bOk = G.Autoplay(600.0, 0.1, &Why);
	REQUIRE_MSG(bOk, Why + "\n" + Dump(G.A.Traces));
	CHECK_EQ_STR(G.R.EndingId(), "end_test");
	const DragonCore::Save::StoryStateData S = G.R.Snapshot();
	CHECK_EQ(S.Visited.size(), 11u);   // b06b is off the default path
	CHECK_EQ_STR(S.Choices.at("b05_choice"), "north");
	CHECK(S.Said.count("d.fx.n2") == 1u);
	CHECK(S.ScenesSeen.count("fx_scene") == 1u);
	CHECK(!G.A.Traced("fallback beat=b02_search"));   // autoplay finds the cairn, it does not wait it out
	CHECK(!G.A.Traced("timeout"));
	CHECK(G.A.Checkpoints >= 10);
	CHECK_EQ(G.A.CountCalls("say d.fx.scare"), 0);    // still, never startles it
}

TEST_CASE("runner: resume mid-recon from a snapshot gives the same outcome")
{
	Rig G;
	G.StartAt("b04_recon");
	G.W.Place(Vec3(200.0, -6200.0), false, 40.0);
	G.Run(1.6);                                      // point 0 marked
	G.W.Place(Vec3(300.0, -6200.0), false, 40.0);
	G.Run(0.6);                                      // point 1 half way
	const DragonCore::Save::StoryStateData Snap = G.R.Snapshot();
	CHECK(Snap.bActive);
	CHECK_EQ_STR(Snap.BeatId, "b04_recon");
	CHECK_NEAR(Snap.BeatLocal["dwell"][1].AsNumber(), 0.6, 1e-6);

	// through the save blob's JSON text, as a real save would carry it
	DragonCore::Save::StoryStateData Loaded;
	{
		Json Parsed;
		std::string Err;
		REQUIRE(Json::Parse(Snap.ToJson().Dump(), Parsed, &Err));
		REQUIRE_MSG(DragonCore::Save::StoryStateData::FromJson(Parsed, Loaded, &Err), Err);
	}
	CHECK(Loaded == Snap);

	Rig H;
	H.W = G.W;
	REQUIRE(H.R.Resume(Loaded, H.W, H.A));
	CHECK_EQ_STR(H.R.BeatId(), "b04_recon");
	CHECK_NEAR(H.R.BeatTime(), G.R.BeatTime(), 1e-9);
	CHECK_EQ(H.A.Checkpoints, 0);                   // no checkpoint on resume
	CHECK_EQ(H.A.CountCalls("say "), 0);            // nothing said again
	CHECK(H.A.Markers.count("b04_recon.p0") == 0u); // the marked point stays marked
	CHECK(H.A.Markers.count("b04_recon.p1") == 1u && H.A.Markers.count("b04_recon.p2") == 1u);
	CHECK(H.A.Traced("enter chapter=ch_fx beat=b04_recon t=2.20 resume"));
	CHECK(H.R.Snapshot().BeatLocal == Snap.BeatLocal);
	CHECK_EQ(H.R.BeatsEntered(), G.R.BeatsEntered());

	// 0.9 s more at point 1 completes it in both (the saved dwell counts)
	G.Run(1.0);
	H.Run(1.0);
	CHECK(G.A.Traced("mark beat=b04_recon point=1"));
	CHECK(H.A.Traced("mark beat=b04_recon point=1"));

	std::string WhyG, WhyH;
	CHECK_MSG(G.Autoplay(600.0, 0.1, &WhyG), WhyG);
	CHECK_MSG(H.Autoplay(600.0, 0.1, &WhyH), WhyH);
	CHECK_EQ_STR(G.R.EndingId(), H.R.EndingId());
	const DragonCore::Save::StoryStateData SG = G.R.Snapshot(), SH = H.R.Snapshot();
	CHECK(SG.Visited == SH.Visited);
	CHECK(SG.Choices == SH.Choices);
	CHECK(SG.Journal == SH.Journal);
}

TEST_CASE("runner: resume replays markers and sky, restores hints silently")
{
	Rig G;
	G.StartAt("b02_search");
	G.W.Place(Vec3(0.0, -5850.0), false, 50.0);
	G.Run(65.0);
	REQUIRE(G.R.HintLevel() == 2);
	const DragonCore::Save::StoryStateData Snap = G.R.Snapshot();

	Rig H;
	H.W = G.W;
	REQUIRE(H.R.Resume(Snap, H.W, H.A));
	CHECK_EQ(H.R.HintLevel(), 2);
	CHECK_EQ(H.A.CountCalls("sky fog"), 1);
	CHECK(H.A.MarkerInfo["b02_search.target"].second);   // precise again
	CHECK_EQ_STR(H.A.View.Sub, "@hint.compass");
	CHECK(!H.A.Traced("hint beat"));
	H.Run(10.0);
	CHECK(!H.A.Traced("hint beat"));

	// an inactive snapshot does not resume
	DragonCore::Save::StoryStateData Off;
	CHECK(!H.R.Resume(Off, H.W, H.A));
	// a snapshot of a beat the data no longer has is refused, with a trace
	DragonCore::Save::StoryStateData Gone = Snap;
	Gone.BeatId = "b99_gone";
	CHECK(!H.R.Resume(Gone, H.W, H.A));
	CHECK(H.A.Traced("error resume chapter=ch_fx beat=b99_gone"));
}

TEST_CASE("runner: resume keeps the saved hour; the beat's sky replays only its weather")
{
	Rig G;
	G.StartAt("b02_search");                 // sky: hour 6.5, fog, locked
	CHECK_NEAR(G.W.Hour, 6.5, 0.0);
	G.W.Place(Vec3(0.0, -5850.0), false, 50.0);
	G.Run(5.0);
	const DragonCore::Save::StoryStateData Snap = G.R.Snapshot();

	Rig H;
	H.W = G.W;
	H.W.Hour = 9.25;                          // what the World blob restored before the story resumes
	REQUIRE(H.R.Resume(Snap, H.W, H.A));
	CHECK_EQ(H.A.CountCalls("sky fog"), 1);   // weather and its lock again
	CHECK_NEAR(H.W.Hour, 9.25, 0.0);          // not turned back to 6.5
}

TEST_CASE("runner: resume from the entry checkpoint plays the enter list's unfinished scene and lines again")
{
	Rig G;
	G.R.StartChapter("ch_fx", G.W, G.A);
	const DragonCore::Save::StoryStateData AtEntry = G.R.Snapshot();   // scene and line still playing (a dump)
	CHECK(AtEntry.ScenesSeen.count("fx_scene") == 0u);
	CHECK(AtEntry.Said.count("d.fx.001") == 0u);

	Rig H;
	H.W = G.W;
	H.W.bScene = false;
	REQUIRE(H.R.Resume(AtEntry, H.W, H.A));
	CHECK_EQ(H.A.CountCalls("scene fx_scene"), 1);
	CHECK_EQ(H.A.CountCalls("say d.fx.001"), 1);
	CHECK_EQ(H.A.Checkpoints, 0);
	CHECK_EQ(H.A.CountCalls("flag"), 0);      // the rest of the enter list stays first-entry only

	// once both finished, a later save resumes without them
	G.Run(4.0);
	const DragonCore::Save::StoryStateData Later = G.R.Snapshot();
	REQUIRE(Later.Said.count("d.fx.001") == 1u);
	REQUIRE(Later.ScenesSeen.count("fx_scene") == 1u);
	Rig K;
	K.W = G.W;
	REQUIRE(K.R.Resume(Later, K.W, K.A));
	CHECK_EQ(K.A.CountCalls("scene "), 0);
	CHECK_EQ(K.A.CountCalls("say "), 0);
}

namespace
{
	/** A custom beat that waits on its own enter line, then checkpoints from exit lists around a noSave beat. */
	const char* SaidChapter = R"({ "id": "ch_fx", "title": "@fx.title", "start": "b1_hear",
		"beats": [
			{ "id": "b1_hear", "type": "custom", "enter": [ { "say": "d.x.1" } ], "trigger": { "said": "d.x.1" },
			  "exit": [ { "checkpoint": "after_hear" } ], "next": "b2_quiet" },
			{ "id": "b2_quiet", "type": "custom", "noSave": true, "trigger": { "grounded": true },
			  "exit": [ { "checkpoint": "after_quiet" } ], "next": "b3_end" },
			{ "id": "b3_end", "type": "custom", "trigger": { "all": [ { "grounded": true }, { "held": 2 } ] },
			  "exit": [ { "checkpoint": "at_end" } ], "next": [ { "end": "auto" } ] } ] })";

	const DragonCore::StoryData& SaidFixture()
	{
		static DragonCore::StoryData Data;
		static bool bLoaded = false;
		if (!bLoaded)
		{
			std::map<std::string, std::string> Files = {
				{ "story.json", FixtureStory }, { "endings.json", FixtureEndings }, { "chapters/ch_fx.json", SaidChapter } };
			std::vector<std::string> Errors;
			const bool bOk = DragonCore::LoadStory([&Files](const std::string& Rel, std::string& Out)
			{
				const auto It = Files.find(Rel);
				if (It == Files.end()) return false;
				Out = It->second;
				return true;
			}, Data, Errors);
			if (!bOk)
				for (const std::string& E : Errors) std::printf("said fixture: %s\n", E.c_str());
			bLoaded = true;
		}
		return Data;
	}
}

TEST_CASE("runner: a said trigger on the beat's own enter line survives a load from its entry checkpoint")
{
	Rig G(SaidFixture());
	REQUIRE(G.R.StartChapter("ch_fx", G.W, G.A));
	CHECK_EQ(G.A.Checkpoints, 1);             // no scene: at once, with the line still playing
	const DragonCore::Save::StoryStateData Snap = G.R.Snapshot();
	REQUIRE(Snap.Said.count("d.x.1") == 0u);

	Rig H(SaidFixture());
	H.W = G.W;
	REQUIRE(H.R.Resume(Snap, H.W, H.A));
	CHECK_EQ(H.A.CountCalls("say d.x.1"), 1);
	H.Run(5.0);
	CHECK_EQ_STR(H.R.BeatId(), "b2_quiet");   // not stuck on b1_hear
}

TEST_CASE("runner: exit-list checkpoints wait out the beat change and noSave beats")
{
	Rig G(SaidFixture());
	REQUIRE(G.R.StartChapter("ch_fx", G.W, G.A));
	REQUIRE(G.A.Checkpoints == 1);
	G.W.bGround = false;                      // b2 and b3 wait for him to land
	G.Run(3.0);                               // the line ends (2 s), b1 holds and exits: after_hear is asked for mid-change
	CHECK(G.A.Traced("checkpoint after_hear deferred (advancing)") || G.A.Traced("checkpoint after_hear deferred (holding)"));
	CHECK_EQ(G.A.Checkpoints, 1);
	G.Run(1.0);
	CHECK_EQ_STR(G.R.BeatId(), "b2_quiet");
	CHECK_EQ(G.A.Checkpoints, 1);             // b2 is noSave: still waiting
	CHECK(G.R.IsCheckpointPending());
	G.W.bGround = true;
	G.Run(0.1);
	G.Run(3.0);                               // b2 exits into b3, whose own entry makes the one save
	CHECK_EQ_STR(G.R.BeatId(), "b3_end");
	CHECK_EQ(G.A.Checkpoints, 2);
	CHECK(!G.R.IsCheckpointPending());
	G.Run(4.0);                               // b3's exit checkpoint, then the end: saved once the story is complete
	CHECK(G.R.IsComplete());
	CHECK_EQ(G.A.Checkpoints, 3);
	CHECK_EQ(G.A.CountCalls("checkpoint at_end"), 1);
}

TEST_CASE("runner: an idle snapshot is adopted, ending and history included")
{
	Rig G(SaidFixture());
	REQUIRE(G.R.StartChapter("ch_fx", G.W, G.A));
	G.Run(10.0);
	REQUIRE(G.R.IsComplete());
	const DragonCore::Save::StoryStateData Done = G.R.Snapshot();
	CHECK(!Done.bActive);
	CHECK(Done.bComplete);
	CHECK(Done.Said.count("d.x.1") == 1u);

	// a fresh runner (a new launch) loads it: the next save must write the same history
	Rig H(SaidFixture());
	H.R.RestoreIdle(Done);
	CHECK(H.R.IsComplete());
	CHECK(!H.R.IsRunning());
	CHECK_EQ_STR(H.R.EndingId(), Done.EndingId);
	CHECK(H.R.Snapshot() == Done);

	// a runner with another saga's history loads an idle save that never finished: that history goes
	DragonCore::Save::StoryStateData Idle;
	Idle.ChapterId = "ch_fx";
	Idle.Said.insert("d.other");
	G.R.RestoreIdle(Idle);
	CHECK(!G.R.IsComplete());
	CHECK(!G.R.IsRunning());
	CHECK(G.R.Snapshot().Said == Idle.Said);
	CHECK(G.R.Snapshot().EndingId.empty());
	CHECK(G.R.Snapshot() == Idle);
}

TEST_CASE("runner: resume during a listen line says it again")
{
	Rig G;
	G.StartAt("b06a_listen");
	G.W.Place(Vec3(0.0, -6500.0), true);
	G.Step(0.1);
	REQUIRE(G.A.CountCalls("say d.fx.n1") == 1);
	const DragonCore::Save::StoryStateData Snap = G.R.Snapshot();   // n1 has not finished
	CHECK_EQ(Snap.BeatLocal.Int("line"), 1);
	Rig H;
	H.W = G.W;
	REQUIRE(H.R.Resume(Snap, H.W, H.A));
	H.Step(0.1);
	CHECK_EQ(H.A.CountCalls("say d.fx.n1"), 1);
}

TEST_CASE("runner: escape resumes measuring from the saved point")
{
	Rig G;
	G.W.Place(Vec3(0.0, -5850.0), false, 60.0);
	G.StartAt("b08_escape");
	G.W.Place(Vec3(300.0, -5850.0), false, 60.0);
	G.Run(5.0);
	const DragonCore::Save::StoryStateData Snap = G.R.Snapshot();
	REQUIRE(Snap.BeatLocal["from"].IsArray());
	Rig H;
	H.W = G.W;   // he stands 300 m out: "start" must not be re-read here
	REQUIRE(H.R.Resume(Snap, H.W, H.A));
	H.W.Place(Vec3(610.0, -5850.0), false, 60.0);
	H.Run(0.2);
	CHECK(H.R.Phase() != RunPhase::Active);
}

TEST_CASE("runner: debug: jump, skip, stop")
{
	Rig G;
	G.StartAt("b01_inspect");
	CHECK(G.R.JumpTo("b09_interact", G.W, G.A));
	CHECK(G.A.Traced("jump beat=b09_interact"));
	CHECK(G.A.Markers.count("b01_inspect.p0") == 0u);   // the old beat's markers went with it
	CHECK(!G.R.JumpTo("b_nope", G.W, G.A));
	G.R.ForceDone();
	G.Run(2.0);
	CHECK_EQ_STR(G.R.BeatId(), "b10_deliver");
	G.R.Stop();
	CHECK(!G.R.IsRunning());
	CHECK(G.R.Phase() == RunPhase::Idle);
	CHECK(!G.R.Snapshot().bActive);
	G.Step(0.1);   // ticking a stopped runner does nothing
	CHECK_EQ_STR(DragonCore::RunPhaseName(RunPhase::Advancing), "advancing");
}

TEST_CASE("runner: autoplay goals per archetype")
{
	Rig G;
	G.StartAt("b02_search");
	DragonCore::AutoplayGoal Goal;
	REQUIRE(G.R.GetAutoplayGoal(G.W, Goal));
	CHECK(Goal.bMove);
	CHECK(Goal.PosM == Vec3(900.0, -5000.0));
	CHECK(Goal.bGround);   // aglMax 120 alone would hover; the trigger wants him on foot
	G.R.JumpTo("b04_recon", G.W, G.A);
	REQUIRE(G.R.GetAutoplayGoal(G.W, Goal));
	CHECK(!Goal.bGround);
	CHECK_NEAR(Goal.AglM, 40.0, 0.0);
	CHECK_EQ_STR(Goal.Note, "recon mark 1/3");
	G.R.JumpTo("b07_liberate", G.W, G.A);
	REQUIRE(G.R.GetAutoplayGoal(G.W, Goal));
	CHECK(Goal.bInteract && Goal.bGround);
	G.W.Place(Vec3(0.0, -5850.0), false, 60.0);
	G.R.JumpTo("b08_escape", G.W, G.A);
	REQUIRE(G.R.GetAutoplayGoal(G.W, Goal));
	CHECK_NEAR(DragonCore::Dist2D(Goal.PosM, Vec3(0.0, -5850.0)), 650.0, 1e-6);
	CHECK_NEAR(Goal.AglM, 60.0, 0.0);
	G.R.JumpTo("b05_choice", G.W, G.A);
	REQUIRE(G.R.GetAutoplayGoal(G.W, Goal));
	CHECK(Goal.PosM == Vec3(0.0, -6500.0));
	G.R.JumpTo("b11_rest", G.W, G.A);
	REQUIRE(G.R.GetAutoplayGoal(G.W, Goal));
	CHECK(Goal.bMove && Goal.bGround);   // no place named: land where he is
	CHECK(Goal.PosM == G.W.Pos);
	G.R.JumpTo("b01_inspect", G.W, G.A);
	REQUIRE(G.R.GetAutoplayGoal(G.W, Goal));
	CHECK(Goal.bWait);                   // the scene plays
}

TEST_CASE("runner: the real Data/Story autoplays to end_test")
{
	const std::string Root = DF_REPO_ROOT "/Data/Story/";
	std::ifstream Probe(Root + "story.json");
	if (!Probe)
	{
		std::printf("    (skip: %sstory.json does not exist yet; P7 writes it)\n", Root.c_str());
		return;
	}
	DragonCore::StoryData Data;
	std::vector<std::string> Errors;
	const bool bOk = DragonCore::LoadStory([&Root](const std::string& Rel, std::string& Out)
	{
		std::ifstream F(Root + Rel, std::ios::binary);
		if (!F) return false;
		std::ostringstream S;
		S << F.rdbuf();
		Out = S.str();
		return true;
	}, Data, Errors);
	std::string All;
	for (const std::string& E : Errors) All += "    " + E + "\n";
	REQUIRE_MSG(bOk, All);
	REQUIRE(Data.FindChapter("ch00_test") != nullptr);

	Rig G(Data);
	REQUIRE(G.R.StartChapter("ch00_test", G.W, G.A));
	std::string Why;
	REQUIRE_MSG(G.Autoplay(600.0, 0.1, &Why), Why + "\n" + Dump(G.A.Traces));
	CHECK_EQ_STR(G.R.EndingId(), "end_test");
	CHECK_EQ(G.R.Snapshot().Visited.size(), 11u);
	CHECK(G.A.Checkpoints >= 1);
	std::printf("    (real data: %d beats, ending %s, %d checkpoints)\n", G.R.BeatsEntered(), G.R.EndingId().c_str(), G.A.Checkpoints);
}
