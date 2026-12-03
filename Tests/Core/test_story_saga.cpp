// M5 (IMPL_M5 §6.1): the real saga, Prologue to the end of Chapter II, autoplayed on the dev Mac by the
// UE-free runner over a fake world. The fake carries out what the game does for the M5 vocabulary (the
// "autoplay" actions' rest, perch and needs; the flags the game sets) the way IMPL_M5 §3 says the game
// does, and resolves "lair:" and "place:" points from Data/World/Places.json and the lair table. So a
// soft-lock in the data (a beat autoplay cannot finish, a trigger nothing satisfies) fails here first.
// Also the M5 conditions and actions themselves (parse, evaluate, the runner's dispatch).

#include "dtest.h"
#include "Core/DragonJson.h"
#include "Core/DragonSaveBlob.h"
#include "Core/DragonStoryRunner.h"

#include <cmath>
#include <cstdlib>
#include <cstdio>
#include <fstream>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <vector>

using DragonCore::Json;
using DragonCore::StoryRunner;
using DragonCore::Vec3;

namespace
{
	std::string ReadFile(const std::string& Path)
	{
		std::ifstream F(Path, std::ios::binary);
		if (!F) return std::string();
		std::ostringstream S;
		S << F.rdbuf();
		return S.str();
	}

	struct SagaWorld final : DragonCore::StoryContext
	{
		Vec3 Pos = Vec3(0.0, 750.0, 0.0);
		double Agl = 0.0, Speed = 0.0, Hour = 12.0;
		bool bGround = true, bInteract = false, bScene = false, bPerched = false, bSprawled = false;
		double Fed = 80.0, Wet = 0.0;
		int LinesPlaying = 0;
		std::map<std::string, int> Flags;
		std::map<std::string, double> Regard;
		std::set<std::string> Discovered;
		std::map<std::string, Vec3> Places;      // Places.json ids
		double StillS = 0.0;                     // seconds still on his feet (the needs' sprawl rule: 1.5 s, wet > 0.08)

		Vec3 DragonPosM() const override { return Pos; }
		double DragonAglM() const override { return Agl; }
		double DragonSpeedMS() const override { return Speed; }
		bool IsGrounded() const override { return bGround; }
		bool IsSwimming() const override { return false; }
		double HourOfDay() const override { return Hour; }
		bool IsInteractDown() const override { return bInteract; }
		int GetFlag(const std::string& Name) const override { const auto It = Flags.find(Name); return It == Flags.end() ? 0 : It->second; }
		double GetRegard(const std::string& Id) const override { const auto It = Regard.find(Id); return It == Regard.end() ? 0.0 : It->second; }
		int CountKin() const override { return 0; }
		bool IsDiscovered(const std::string& Id) const override { return Discovered.count(Id) > 0; }
		bool IsScenePlaying() const override { return bScene; }
		bool IsLinePlaying() const override { return LinesPlaying > 0; }
		bool IsPerched() const override { return bPerched && bGround; }
		bool IsSprawled() const override { return bSprawled; }
		double GetNeed(const std::string& Name) const override { return Name == "fed" ? Fed : Name == "wet" ? Wet : Name == "wind" ? 100.0 : 0.0; }
		bool ResolvePoint(const std::string& Ref, Vec3& Out) const override
		{
			if (Ref == "home") { Out = Vec3(0.0, -5850.0, 0.0); return true; }
			if (Ref == "spawn") { Out = Vec3(0.0, 750.0, 0.0); return true; }
			if (Ref.compare(0, 6, "place:") == 0)
			{
				const auto It = Places.find(Ref.substr(6));
				if (It == Places.end()) return false;
				Out = It->second;
				return true;
			}
			if (Ref.compare(0, 5, "lair:") == 0)
			{
				// The game resolves the built lair's parts (bed, mouth, shelf, seep) a few metres apart; here
				// each part is a fixed offset from the lair's place, which is all the runner can tell apart.
				std::string Id = Ref.substr(5), Part;
				const size_t Dot = Id.find('.');
				if (Dot != std::string::npos) { Part = Id.substr(Dot + 1); Id = Id.substr(0, Dot); }
				if (Id == "home" || Id == "near") Id = "lair_mavastakkr";
				Vec3 Base;
				if (Id == "shelter_kistan") Base = Vec3(-17890.0, 10955.0, 0.0);
				else
				{
					const char* PlaceId = Id == "lair_mavastakkr" ? "isle_mavastakkr_lair" : Id == "lair_snaelda" ? "stack_snaelda_lair" : Id == "lair_stedji" ? "stack_stedji_lair" : "";
					const auto It = Places.find(PlaceId);
					if (It == Places.end()) return false;
					Base = It->second;
				}
				const double Off = Part == "mouth" ? 9.0 : Part == "shelf" ? -3.0 : Part == "seep" ? 6.0 : 0.0;
				Out = Vec3(Base.X + Off, Base.Y + (Part == "seep" ? 4.0 : 0.0), 0.0);
				return true;
			}
			return false;
		}
	};

	/** The game's side of the M5 actions, as IMPL_M5 §3.2 specifies them. */
	struct SagaActions final : DragonCore::StoryActions
	{
		SagaWorld& W;
		StoryRunner* Runner = nullptr;
		std::vector<std::string> Traces;
		std::vector<std::pair<std::string, double>> Lines;
		std::string Scene;
		std::map<std::string, int> Performed;
		std::set<std::string> Cast, Journals, Hoards, Deeds, Sketches;
		std::vector<std::string> Chapters;
		int Checkpoints = 0;
		bool bInked = false;
		std::vector<std::string> Hunts;   // M6a: the hunt commands in order
		int Reach = 0;

		explicit SagaActions(SagaWorld& InW) : W(InW) {}

		void Say(const std::string& Id) override { Lines.push_back({ Id, 2.5 }); W.LinesPlaying = static_cast<int>(Lines.size()); }
		void PlayScene(const std::string& Id) override { Scene = Id; W.bScene = true; }
		void SetMarker(const std::string&, const Vec3&, double, const std::string&, bool) override {}
		void RemoveMarker(const std::string&) override {}
		void SetFlag(const std::string& N, int V) override { W.Flags[N] = V; }
		void AddFlag(const std::string& N, int D) override { W.Flags[N] += D; }
		void AddRegard(const std::string& P, double D) override { W.Regard[P] += D; }
		void SetSky(const DragonCore::SkySpec& S) override { if (S.bHasHour) W.Hour = S.Hour; }
		void UnlockWeather() override {}
		void Toast(const std::string&, const std::string&) override {}
		void Journal(const std::string& Id) override { Journals.insert(Id); }
		void Hoard(const std::string& Id) override { Hoards.insert(Id); }
		void Discover(const std::string& Id) override { W.Discovered.insert(Id); }
		void Checkpoint(const std::string&) override { ++Checkpoints; }
		void Teleport(const Vec3& At, double, bool bGround, double Agl) override
		{
			// M6a: with the hounds out, a teleport away (the autoplay into the burn) breaks his line, as the pack does
			if (W.Flags["hounds.out"] > 0 && DragonCore::Dist2D(At, W.Pos) > 60.0) W.Flags["hounds.lost"] += 1;
			// M6b: with Fǫnn up, a climb into the cloud deck (above 1,200 m) loses her, as her mind does (DragonFalconCore);
			// with the boats out, a run over the skerries (a long way off) loses them, as the boats do (DragonShipCore)
			if (W.Flags["falcon.up"] > 0 && !bGround && Agl >= 1200.0) W.Flags["falcon.lost"] += 1;
			if (W.Flags["boats.out"] > 0 && DragonCore::Dist2D(At, W.Pos) > 1000.0) { W.Flags["boats.lost"] += 1; W.Flags["boats.out"] = 0; }
			W.Pos = At; W.bGround = bGround; W.Agl = bGround ? 0.0 : Agl;
		}
		void ShowObjective(const DragonCore::ObjectiveView&) override {}
		void ShowPrompt(const DragonCore::PromptView&) override {}
		void ApplyCalendar(const DragonCore::Calendar::ChapterDate& D) override { Chapters.push_back(D.ChapterId); }
		void ChapterEnded(const std::string&, const std::string&) override {}
		void Trace(const std::string& L) override { Traces.push_back(L); }
		void Perform(const DragonCore::Action& A) override
		{
			++Performed[DragonCore::ActionTypeName(A.Type)];
			switch (A.Type)
			{
			case DragonCore::ActionType::Needs:
				if (A.Value >= 0.0) W.Fed = A.Value;
				if (A.Value2 >= 0.0) W.Wet = A.Value2;
				break;
			case DragonCore::ActionType::Perch: W.bPerched = true; W.bGround = true; W.Agl = 0.0; break;
			case DragonCore::ActionType::Rest:
				// ADragonLair::Rest: sleeps, claims a story lair (lair.home), counts the sleep (lair.slept).
				W.Flags["lair.slept"] += 1;
				if (W.Flags["lair.home"] == 0) W.Flags["lair.home"] = 1;
				W.Hour = 20.5;
				break;
			case DragonCore::ActionType::ChartInk: bInked = true; W.Flags["chart_inked"] = 1; break;
			case DragonCore::ActionType::Cast: Cast.insert(A.Id); break;
			case DragonCore::ActionType::Uncast: if (A.Id == "*") Cast.clear(); else Cast.erase(A.Id); break;
			case DragonCore::ActionType::Deed: Deeds.insert(A.Id); W.Flags["deed." + A.Id] = 1; break;
			case DragonCore::ActionType::Sketch: Sketches.insert(A.Id); break;
			case DragonCore::ActionType::Hunt:
				// M6a (IMPL_M6 §5.1): the hunt's side, as the game does it: the pack out, the gear-read flags, Reach.
				Hunts.push_back(A.Id);
				if (A.Id == "hounds") { W.Flags["hounds.out"] = 1; W.Flags["hounds.lost"] = 0; }
				if (A.Id == "recall" || A.Id == "off") W.Flags["hounds.out"] = 0;
				if (A.Id.compare(0, 5, "gear:") == 0) W.Flags["gear." + A.Id.substr(5)] = 1;
				if (A.Id.compare(0, 6, "reach:") == 0) Reach = std::atoi(A.Id.substr(6).c_str());
				// M6b (IMPL_M6 §19.1): the night at Ketill, Fǫnn, the lure, the relay, the boats, as the game does them
				if (A.Id.compare(0, 6, "snuff:") == 0) W.Flags["ketill.snuffed"] += std::atoi(A.Id.substr(6).c_str());
				if (A.Id == "ketill:night") W.Flags["ketill.snuffed"] = 0;
				if (A.Id == "falcon:fonn") { W.Flags["falcon.up"] = 1; W.Flags["falcon.lost"] = 0; }
				if (A.Id == "falcon:recall") W.Flags["falcon.up"] = 0;
				if (A.Id == "lure:spring") W.Flags["lure.sprung"] = 1;
				if (A.Id.compare(0, 6, "relay:") == 0 && A.Id != "relay:off") W.Flags["relay.lit"] += 1;
				if (A.Id == "douse:next") W.Flags["relay.doused"] += 1;
				if (A.Id == "boats:chase") { W.Flags["boats.out"] = 1; W.Flags["boats.lost"] = 0; }
				if (A.Id == "boats:home") W.Flags["boats.out"] = 0;
				// M8a (IMPL_M8 §5.1): Ch VI, as the game does it: the brands lit, the fire worked out by the autoplay, the fowlers
				// on their ropes, the storm, Kolbeinn's rope parted and his rescue (or, with autoplay.leave_kolbeinn, his crew's
				// boathook), the sinker washed up. Saved raises Ketill's harbour's Regard (DragonActTwo.cpp: his crew are Ketill men).
				if (A.Id == "myrey:brands") { W.Flags["myrey.brands"] = 1; W.Flags["fire.burning"] = 3; }
				if (A.Id == "fire:douse") { W.Flags["fire.putout"] += 3; W.Flags["fire.burning"] = 0; W.Flags["fire.out"] = 1; }
				if (A.Id == "fowlers:on") W.Flags["fowlers.on"] = 1;
				if (A.Id == "fowlers:off") W.Flags["fowlers.on"] = 0;
				if (A.Id == "storm:on") W.Flags["storm.on"] = 1;
				if (A.Id == "storm:off") W.Flags["storm.on"] = 0;
				if (A.Id == "kolbeinn:part") W.Flags["kolbeinn.fell"] = 1;
				if (A.Id == "kolbeinn:auto")
				{
					W.Flags["kolbeinn.fell"] = 1;
					if (W.Flags["autoplay.leave_kolbeinn"]) W.Flags["kolbeinn_left"] = 1;
					else { W.Flags["kolbeinn_saved"] = 1; W.Flags["kolbeinn.how"] = 2; W.Regard["place_ketilshofn"] += 6.0; }
				}
				if (A.Id == "sinker:wash") W.Flags["sinker.washed"] = 1;
				break;
			default: break;
			}
		}

		void Advance(double Dt)
		{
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
	};

	bool LoadPlaces(std::map<std::string, Vec3>& Out)
	{
		const std::string Text = ReadFile(DF_REPO_ROOT "/Data/World/Places.json");
		if (Text.empty()) return false;
		Json J;
		std::string Err;
		if (!Json::Parse(Text, J, &Err)) return false;
		const Json& P = J["places"];
		for (size_t i = 0; i < P.Size(); ++i)
			Out[P[i].Str("id")] = Vec3(P[i].Num("x", 0.0), P[i].Num("z", 0.0), P[i].Num("h", 0.0));
		return !Out.empty();
	}

	bool LoadRealStory(DragonCore::StoryData& Data, std::string& Errors)
	{
		const std::string Root = DF_REPO_ROOT "/Data/Story/";
		std::vector<std::string> Errs;
		const bool bOk = DragonCore::LoadStory([&Root](const std::string& Rel, std::string& Out)
		{
			Out = ReadFile(Root + Rel);
			return !Out.empty();
		}, Data, Errs);
		for (const std::string& E : Errs) Errors += "    " + E + "\n";
		return bOk;
	}

	std::string Tail(const std::vector<std::string>& L, size_t Last = 30)
	{
		std::string S;
		for (size_t i = L.size() > Last ? L.size() - Last : 0; i < L.size(); ++i) S += "    " + L[i] + "\n";
		return S;
	}
}

TEST_CASE("saga: M5 conditions parse and evaluate")
{
	SagaWorld W;
	DragonCore::CondEnv Env;
	Env.World = &W;
	DragonCore::CondState St;
	auto Eval = [&](const char* Text) -> bool
	{
		Json J;
		DragonCore::Cond C;
		std::string Err;
		if (!Json::Parse(Text, J) || !DragonCore::Cond::FromJson(J, C, &Err)) { CHECK_MSG(false, std::string(Text) + ": " + Err); return false; }
		DragonCore::AssignSlots(C);
		return DragonCore::Evaluate(C, Env, St, 0.0);
	};
	CHECK(!Eval(R"({"perched":true})"));
	W.bPerched = true;
	CHECK(Eval(R"({"perched":true})"));
	CHECK(!Eval(R"({"perched":false})"));
	CHECK(!Eval(R"({"sprawled":true})"));
	W.bSprawled = true;
	CHECK(Eval(R"({"sprawled":true})"));
	W.Wet = 0.6;
	CHECK(Eval(R"({"need":{"name":"wet","ge":0.5}})"));
	CHECK(!Eval(R"({"need":{"name":"wet","le":0.3}})"));
	CHECK(Eval(R"({"need":{"name":"fed","gt":50}})"));
	// errors are specific
	Json J;
	DragonCore::Cond C;
	std::string Err;
	REQUIRE(Json::Parse(R"({"need":{"name":"hunger","ge":1}})", J));
	CHECK(!DragonCore::Cond::FromJson(J, C, &Err));
	CHECK(Err.find("fed, wind, wear or wet") != std::string::npos);
	REQUIRE(Json::Parse(R"({"need":{"name":"wet"}})", J));
	CHECK(!DragonCore::Cond::FromJson(J, C, &Err));
	REQUIRE(Json::Parse(R"({"perched":1})", J));
	CHECK(!DragonCore::Cond::FromJson(J, C, &Err));
	// round trip
	REQUIRE(Json::Parse(R"({"need":{"name":"wear","lt":40}})", J));
	REQUIRE(DragonCore::Cond::FromJson(J, C, &Err));
	CHECK_EQ_STR(C.ToJson().Dump(), J.Dump());
	// the M5 references are valid points
	REQUIRE(Json::Parse(R"({"near":{"at":"lair:shelter_kistan.mouth","r":5}})", J));
	CHECK_MSG(DragonCore::Cond::FromJson(J, C, &Err), Err);
	REQUIRE(Json::Parse(R"({"near":{"at":"place:cairn_vardfell","r":5}})", J));
	CHECK_MSG(DragonCore::Cond::FromJson(J, C, &Err), Err);
	REQUIRE(Json::Parse(R"({"near":{"at":"plaice:x","r":5}})", J));
	CHECK(!DragonCore::Cond::FromJson(J, C, &Err));
}

TEST_CASE("saga: M5 actions parse, replay rules and the beat's autoplay/par")
{
	std::vector<DragonCore::Action> L;
	std::string Err;
	Json J;
	REQUIRE(Json::Parse(R"([{"beacon":{"id":"place_austrvarda","lit":true}},{"chartInk":true},{"rest":"home"},{"music":"wonder"},
		{"cast":{"id":"npc_mor","at":"pt:cairn","yaw":60,"act":"tend","body":"islander_gaelwoman"}},{"uncast":"*"},{"deed":"deed_herring"},
		{"sketch":"sk_x"},{"needs":{"fed":40,"wet":1}},{"perch":""}])", J));
	REQUIRE_MSG(DragonCore::Action::ParseList(J, L, &Err), Err);
	REQUIRE(L.size() == 10u);
	CHECK(L[0].Type == DragonCore::ActionType::Beacon && L[0].bFlag && L[0].Id == "place_austrvarda");
	CHECK(L[0].IsReplayedOnResume());
	CHECK(!L[1].IsReplayedOnResume());
	CHECK(L[4].Type == DragonCore::ActionType::Cast && L[4].Text == "tend" && L[4].Extra == "islander_gaelwoman" && L[4].YawDeg == 60.0);
	CHECK(L[4].IsReplayedOnResume() && L[5].IsReplayedOnResume() && L[3].IsReplayedOnResume());
	CHECK(L[8].Value == 40.0 && L[8].Value2 == 1.0);
	CHECK(L[9].Type == DragonCore::ActionType::Perch && L[9].Id.empty());
	for (const char* Bad : { R"([{"cast":{"id":"*","at":[0,0]}}])", R"([{"cast":{"id":"a","at":[0,0],"act":"dance"}}])",
		R"([{"needs":{"fed":140}}])", R"([{"beacon":{"id":"x"}}])", R"([{"chartInk":false}])", R"([{"rest":""}])" })
	{
		std::vector<DragonCore::Action> B;
		REQUIRE(Json::Parse(Bad, J));
		CHECK_MSG(!DragonCore::Action::ParseList(J, B, &Err), Bad);
	}
	// beat fields
	DragonCore::Beat Beat;
	std::vector<std::string> Errors;
	REQUIRE(Json::Parse(R"({"id":"b","type":"custom","trigger":{"perched":true},"autoplay":[{"perch":"perch_0601"}],"par":120})", J));
	REQUIRE(DragonCore::ParseBeat(J, Beat, "t", Errors));
	CHECK(Beat.Autoplay.size() == 1u);
	CHECK_NEAR(Beat.ParS, 120.0, 0.0);
	REQUIRE(Json::Parse(R"({"id":"b","type":"custom","trigger":{"perched":true},"par":-1})", J));
	CHECK(!DragonCore::ParseBeat(J, Beat, "t", Errors));
}

TEST_CASE("saga: New Saga autoplays from the Prologue to the end of Chapter VI (Act I and Fuglabjarg)")
{
	DragonCore::StoryData Data;
	std::string Errors;
	REQUIRE_MSG(LoadRealStory(Data, Errors), Errors);
	REQUIRE(Data.StartChapter == "ch00_prologue");
	SagaWorld W;
	REQUIRE_MSG(LoadPlaces(W.Places), "Data/World/Places.json");
	SagaActions A(W);
	StoryRunner R;
	A.Runner = &R;
	R.SetData(&Data);
	REQUIRE(R.StartChapter(Data.StartChapter, W, A));

	// The director's autoplay, step for step: scenes skipped 1 s in, the beat's "autoplay" actions after
	// 0.3 s, then the goal carried out by an exact teleport; the needs' sprawl after 1.5 s still and wet.
	const double Dt = 0.1;
	double T = 0.0, Stall = 0.0, SceneAge = 0.0;
	std::string Last = R.BeatId();
	std::map<std::string, double> BeatSeconds;
	std::string Why;
	while (T < 3600.0 && R.IsRunning())
	{
		if (W.bScene) { SceneAge += Dt; if (SceneAge >= 1.0) { A.FinishScene(); SceneAge = 0.0; } }
		R.AutoplayAssist(0.3, W, A);
		DragonCore::AutoplayGoal G;
		if (R.GetAutoplayGoal(W, G) && G.bMove && !W.bScene)
		{
			const bool bFar = DragonCore::Dist2D(W.Pos, G.PosM) > 2.0;
			if (bFar || G.bGround != W.bGround)
			{
				W.Pos = Vec3(G.PosM.X, G.PosM.Y, 0.0);
				W.bGround = G.bGround;
				W.Agl = G.bGround ? 0.0 : G.AglM;
				if (bFar) W.bPerched = false;   // moving off a roof ends the perch (DragonPlaces: off the top)
			}
			W.bInteract = G.bInteract;
		}
		W.Speed = 0.0;
		W.StillS = W.bGround ? W.StillS + Dt : 0.0;
		W.bSprawled = W.bGround && W.StillS >= 1.5 && W.Wet > 0.08;
		if (!W.bGround) { W.bPerched = false; W.bSprawled = false; }
		A.Advance(Dt);
		R.Tick(Dt, W, A);
		T += Dt;
		BeatSeconds[R.ChapterId() + "/" + R.BeatId()] += Dt;
		if (R.BeatId() != Last) { Last = R.BeatId(); Stall = 0.0; }
		else if ((Stall += Dt) > 90.0) { Why = "stalled on " + R.ChapterId() + "/" + Last; break; }
	}
	REQUIRE_MSG(R.IsComplete(), (Why.empty() ? "time out on " + R.BeatId() : Why) + "\n" + Tail(A.Traces));
	CHECK_EQ_STR(R.EndingId(), "end_to_be_continued");
	CHECK(A.Chapters.size() == 7u);
	// M8a: Chapter VI (Fuglabjarg): the heather fired and put out, the fowlers, the storm, Kolbeinn saved (the default autoplay),
	// Ketill's Regard up, the net-sinker in the Hoard
	CHECK(W.Flags["ch06_complete"] == 1);
	CHECK(W.Flags["myrey.brands"] == 1 && W.Flags["fire.out"] == 1 && W.Flags["myrey_fire_out"] == 1);
	CHECK(W.Flags["kolbeinn.fell"] == 1 && W.Flags["kolbeinn_saved"] == 1 && W.Flags["kolbeinn_left"] == 0);
	CHECK(W.Regard["place_ketilshofn"] >= 6.0);
	CHECK(A.Hoards.count("hoard_net_sinker") == 1u);
	CHECK(A.Journals.count("j.ch06.saved") == 1u && A.Journals.count("j.ch06.fire_out") == 1u && A.Journals.count("j.ch06.words") == 1u);
	CHECK(W.Flags["storm.on"] == 0 && W.Flags["fowlers.on"] == 0);
	// M6b: Chapter IV (the Kettle): braziers snuffed, the wall read, Fǫnn lost in the cloud; Chapter V (the Lure): the drop-nets,
	// the lure sprung, a net shed, the relay doused, the boats lost in the skerries, Reach 2
	CHECK(W.Flags["ch04_complete"] == 1);
	CHECK(W.Flags["ketill.snuffed"] >= 4);
	CHECK(W.Flags["intel.tithe"] == 1);
	CHECK(W.Flags["falcon.lost"] >= 1);
	CHECK(W.Flags["ch05_complete"] == 1);
	CHECK(W.Flags["hunt_capture"] == 1);
	CHECK(W.Flags["lure.sprung"] == 1);
	CHECK(W.Flags["bind.shed"] >= 1);
	CHECK(W.Flags["relay.doused"] >= 1);
	CHECK(W.Flags["boats.lost"] >= 1);
	CHECK(A.Journals.count("j.ch04.wall") == 1u && A.Journals.count("j.ch05.witness") == 1u && A.Journals.count("j.ch05.doused") == 1u);
	// M6a: Chapter III (Lundr): the camp sleeps, the gear read, the hounds out and the line broken, Reach 1
	CHECK(W.Flags["ch03_complete"] == 1);
	CHECK(W.Flags["gear.fleyg"] == 1 && W.Flags["gear.harpoon"] == 1 && W.Flags["gear.sinker"] == 1);
	CHECK(W.Flags["hounds.lost"] >= 1);
	CHECK(A.Reach == 2);
	CHECK(A.Journals.count("j.ch03.overheard") == 1u && A.Journals.count("j.ch03.reach") == 1u);
	CHECK(A.Journals.count("j.ch03.cast_left") == 1u);   // the default: the cast left on the table
	CHECK(A.bInked);
	CHECK(W.Flags["austrvarda_lit"] == 1);
	CHECK(W.Flags["gestr_named"] == 1);
	CHECK(W.Flags["lair.home"] >= 1);
	CHECK(A.Hoards.count("hoard_tarpot_lid") == 1u);
	CHECK(A.Deeds.count("deed_guest") == 1u);
	CHECK(A.Journals.count("j.ch02.hall") == 1u && A.Journals.count("lore.grid") == 1u);
	CHECK(A.Cast.empty());              // the last scene's uncast and the exit's "*"
	CHECK(A.Checkpoints >= 20);
	CHECK(A.Performed["perch"] == 4);   // three roofs and the hall ridge
	std::printf("    (saga autoplay: %d beats in the last chapter, %.0f s, %d checkpoints, %zu journal entries, %zu sketches)\n",
		R.BeatsEntered(), T, A.Checkpoints, A.Journals.size(), A.Sketches.size());
}

TEST_CASE("saga: Chapter VI autoplays with Kolbeinn left to his crew, and still reaches its end")
{
	DragonCore::StoryData Data;
	std::string Errors;
	REQUIRE_MSG(LoadRealStory(Data, Errors), Errors);
	SagaWorld W;
	REQUIRE_MSG(LoadPlaces(W.Places), "Data/World/Places.json");
	W.Flags["autoplay.leave_kolbeinn"] = 1;
	SagaActions A(W);
	StoryRunner R;
	A.Runner = &R;
	R.SetData(&Data);
	REQUIRE(R.StartChapter("ch06", W, A));
	const double Dt = 0.1;
	double T = 0.0, Stall = 0.0, SceneAge = 0.0;
	std::string Last = R.BeatId(), Why;
	while (T < 1800.0 && R.IsRunning())
	{
		if (W.bScene) { SceneAge += Dt; if (SceneAge >= 1.0) { A.FinishScene(); SceneAge = 0.0; } }
		R.AutoplayAssist(0.3, W, A);
		DragonCore::AutoplayGoal G;
		if (R.GetAutoplayGoal(W, G) && G.bMove && !W.bScene)
		{
			const bool bFar = DragonCore::Dist2D(W.Pos, G.PosM) > 2.0;
			if (bFar || G.bGround != W.bGround)
			{
				W.Pos = Vec3(G.PosM.X, G.PosM.Y, 0.0);
				W.bGround = G.bGround;
				W.Agl = G.bGround ? 0.0 : G.AglM;
			}
			W.bInteract = G.bInteract;
		}
		W.Speed = 0.0;
		W.StillS = W.bGround ? W.StillS + Dt : 0.0;
		A.Advance(Dt);
		R.Tick(Dt, W, A);
		T += Dt;
		if (R.BeatId() != Last) { Last = R.BeatId(); Stall = 0.0; }
		else if ((Stall += Dt) > 160.0) { Why = "stalled on " + Last; break; }
	}
	REQUIRE_MSG(R.IsComplete(), (Why.empty() ? "time out on " + R.BeatId() : Why) + "\n" + Tail(A.Traces));
	CHECK_EQ_STR(R.EndingId(), "end_to_be_continued");
	CHECK(W.Flags["ch06_complete"] == 1);
	CHECK(W.Flags["kolbeinn_left"] == 1 && W.Flags["kolbeinn_saved"] == 0);
	CHECK(W.Regard["place_ketilshofn"] == 0.0);
	CHECK(A.Journals.count("j.ch06.left") == 1u && A.Journals.count("j.ch06.saved") == 0u);
	CHECK(A.Hoards.count("hoard_net_sinker") == 1u);   // either way the sinker washes up
	std::printf("    (Chapter VI, Kolbeinn left: %d beats, %.0f s)\n", R.BeatsEntered(), T);
}
