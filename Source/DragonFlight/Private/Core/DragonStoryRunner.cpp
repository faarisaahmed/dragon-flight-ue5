#include "Core/DragonStoryRunner.h"

#include <algorithm>
#include <cmath>
#include <cstdio>

namespace DragonCore
{
	namespace
	{
		/** IMPL §6.5: a choice nobody makes is decided by its default after this long. */
		constexpr double ChoiceDefaultAfterS = 240.0;
		/** Inspect: "still" means slower than this (IMPL §5.3). */
		constexpr double InspectStillMS = 0.5;
		/** Timers are sums of frame times: 300 ticks of 0.1 s fall just short of 30 s. Thresholds allow for it. */
		constexpr double TimeEps = 1e-6;

		std::string Num2(double V)
		{
			char B[32];
			std::snprintf(B, sizeof(B), "%.2f", V);
			return B;
		}

		/** IMPL §6.4: a search beat that lists no hints gets the compass at 30 s and the precise marker at 60 s. */
		const std::vector<Hint>& DefaultSearchHints()
		{
			static const std::vector<Hint> Hints = []
			{
				std::vector<Hint> H(2);
				H[0].AfterS = 30.0;
				H[0].Level = 1;
				H[0].bCompass = true;
				H[0].Sub = "@hint.compass";
				H[1].AfterS = 60.0;
				H[1].Level = 2;
				H[1].bPreciseMarker = true;
				return H;
			}();
			return Hints;
		}

		/**
		 * The search circle sits 1.5 r off the true spot in a direction fixed by the beat id, so it
		 * is the same circle after a resume or on another machine (no randomness in story state).
		 */
		double SearchOffsetAngle(const std::string& BeatId)
		{
			uint32_t H = 2166136261u;
			for (unsigned char C : BeatId) { H ^= C; H *= 16777619u; }
			return static_cast<double>(H % 3600u) / 3600.0 * 2.0 * Pi;
		}

		const Cond* FirstOfType(const Cond& Root, CondType Type, bool bWant = true)
		{
			std::vector<const Cond*> Nodes;
			Root.Collect(Nodes);
			for (const Cond* N : Nodes)
				if (N->Type == Type && N->bWant == bWant) return N;
			return nullptr;
		}

		/** M6a: a "near" that is asked for (not one under a "not": that one asks him to be away). */
		const Cond* FirstWantedNear(const Cond& Root)
		{
			if (Root.Type == CondType::Not) return nullptr;
			if (Root.Type == CondType::Near) return &Root;
			for (const Cond& C : Root.Children) if (const Cond* N = FirstWantedNear(C)) return N;
			return nullptr;
		}

		/** M6a: a "near" under a "not" (he must be away from it). */
		const Cond* FirstAvoidedNear(const Cond& Root, bool bUnderNot = false)
		{
			if (Root.Type == CondType::Near) return bUnderNot ? &Root : nullptr;
			for (const Cond& C : Root.Children)
				if (const Cond* N = FirstAvoidedNear(C, bUnderNot || Root.Type == CondType::Not)) return N;
			return nullptr;
		}

		double MinAglMax(const Cond& Root)
		{
			std::vector<const Cond*> Nodes;
			Root.Collect(Nodes);
			double Best = -1.0;
			for (const Cond* N : Nodes)
			{
				double L = -1.0;
				if (N->Type == CondType::AglMax) L = N->A;
				else if (N->Type == CondType::Near && N->B >= 0.0) L = N->B;
				if (L >= 0.0 && (Best < 0.0 || L < Best)) Best = L;
			}
			return Best;
		}

		Json BoolArray(const std::vector<bool>& V)
		{
			Json A = Json::MakeArray();
			for (bool B : V) A.Push(Json(B));
			return A;
		}

		Json NumArray(const std::vector<double>& V)
		{
			Json A = Json::MakeArray();
			for (double D : V) A.Push(Json(D));
			return A;
		}

		void ReadBools(const Json& A, std::vector<bool>& Out)
		{
			for (size_t i = 0; i < A.Size() && i < Out.size(); ++i) Out[i] = A[i].AsBool();
		}

		void ReadNums(const Json& A, std::vector<double>& Out)
		{
			for (size_t i = 0; i < A.Size() && i < Out.size(); ++i) Out[i] = A[i].AsNumber();
		}

		int CountTrue(const std::vector<bool>& V)
		{
			return static_cast<int>(std::count(V.begin(), V.end(), true));
		}

		int NeedOf(const BeatParams& P)
		{
			const int N = static_cast<int>(P.Points.size());
			return (P.Need <= 0 || P.Need > N) ? N : P.Need;
		}

		/** The chapter's date; one parsed outside LoadStory (tests, tools) still names its chapter. */
		Calendar::ChapterDate DateOf(const Chapter& C)
		{
			Calendar::ChapterDate D = C.Date;
			if (D.ChapterId.empty())
			{
				D.ChapterId = C.Id;
				D.Act = C.Act;
				D.Declination = Calendar::DefaultDeclinationForAct(C.Act);
			}
			return D;
		}

		bool SameView(const ObjectiveView& A, const ObjectiveView& B)
		{
			return A.ChapterTitle == B.ChapterTitle && A.Line == B.Line && A.Sub == B.Sub && A.SubArg == B.SubArg && A.Directions == B.Directions
				&& A.bHasTarget == B.bHasTarget && A.TargetM == B.TargetM && A.AreaRadiusM == B.AreaRadiusM && A.bDone == B.bDone && A.HintLevel == B.HintLevel;
		}

		/**
		 * A sky replayed on resume leaves the clock alone: the World blob was restored first and
		 * holds the saved hour and hold, which a beat's "hour" would otherwise turn back (a save at
		 * 07:40 in a beat that opened at 06:30 must load at 07:40).
		 */
		SkySpec WithoutClock(SkySpec Sky)
		{
			Sky.bHasHour = false;
			Sky.bHasHold = false;
			return Sky;
		}
	}

	const char* RunPhaseName(RunPhase Phase)
	{
		switch (Phase)
		{
		case RunPhase::Idle: return "idle";
		case RunPhase::Active: return "active";
		case RunPhase::Holding: return "holding";
		case RunPhase::Advancing: return "advancing";
		case RunPhase::Complete: return "complete";
		}
		return "?";
	}

	// --- starting and stopping ------------------------------------------------------------------

	void StoryRunner::SetData(const StoryData* InData)
	{
		Stop();
		Data = InData;
	}

	void StoryRunner::Stop()
	{
		CurPhase = RunPhase::Idle;
		Chap = nullptr;
		BeatPtr = nullptr;
		State.bActive = false;
		AutoMarkers.clear();
		WaitLine.clear();
		bCheckpointPending = false;
		PendingReason.clear();
	}

	void StoryRunner::RestoreIdle(const Save::StoryStateData& Saved)
	{
		Stop();
		State = Saved;
		State.bActive = false;
		BeatT = 0.0;
		Local = LocalProgress();
		HintLvl = 0;
		bFallbackDone = false;
		View = ObjectiveView();
		if (State.bComplete)
		{
			// The saga reached its ending: the runner says so (GetState, the next save) as it did then.
			Chap = Data ? Data->FindChapter(State.ChapterId) : nullptr;
			CurPhase = RunPhase::Complete;
		}
	}

	bool StoryRunner::StartChapter(const std::string& ChapterId, StoryContext& Ctx, StoryActions& Act)
	{
		return BeginChapter(ChapterId, false, Ctx, Act);
	}

	bool StoryRunner::BeginChapter(const std::string& ChapterId, bool bKeepSaga, StoryContext& Ctx, StoryActions& Act)
	{
		const Chapter* C = Data ? Data->FindChapter(ChapterId) : nullptr;
		const Beat* B = C ? C->FindBeat(C->Start) : nullptr;
		if (!B)
		{
			Act.Trace("error chapter=" + ChapterId + (Data ? " is not in the story data" : " (no story data loaded)"));
			return false;
		}
		if (BeatPtr) ClearAutoMarkers(Act);
		if (!bKeepSaga)
		{
			bCheckpointPending = false;
			PendingReason.clear();
		}
		if (bKeepSaga)
		{
			// A chapter follows another: what the saga has heard, seen and chosen carries on.
			State.Visited.clear();
			State.bComplete = false;
			State.EndingId.clear();
			State.BeatLocal = Json();
		}
		else State = Save::StoryStateData();
		State.bActive = true;
		State.ChapterId = C->Id;
		Chap = C;
		Act.ApplyCalendar(DateOf(*C));
		Act.Trace("start chapter=" + C->Id);
		Enter(*B, false, Ctx, Act);
		return true;
	}

	bool StoryRunner::Resume(const Save::StoryStateData& Saved, StoryContext& Ctx, StoryActions& Act)
	{
		if (!Saved.bActive) return false;
		const Chapter* C = Data ? Data->FindChapter(Saved.ChapterId) : nullptr;
		const Beat* B = C ? C->FindBeat(Saved.BeatId) : nullptr;
		if (!B)
		{
			Act.Trace("error resume chapter=" + Saved.ChapterId + " beat=" + Saved.BeatId + " is not in the story data");
			return false;
		}
		if (BeatPtr) ClearAutoMarkers(Act);
		State = Saved;
		bCheckpointPending = false;   // the loaded save is the checkpoint
		PendingReason.clear();
		Chap = C;
		BeatPtr = B;          // LocalFromJson sizes its arrays by this beat
		BeatT = Saved.BeatTimeS;
		Local = LocalProgress();
		SizeLocal();
		LocalFromJson(Saved.BeatLocal);
		Act.ApplyCalendar(DateOf(*C));
		Enter(*B, true, Ctx, Act);
		return true;
	}

	bool StoryRunner::JumpTo(const std::string& BeatId, StoryContext& Ctx, StoryActions& Act)
	{
		const Beat* B = Chap ? Chap->FindBeat(BeatId) : nullptr;
		if (!B) return false;
		ClearAutoMarkers(Act);
		Act.Trace("jump beat=" + BeatId);
		Enter(*B, false, Ctx, Act);
		return true;
	}

	void StoryRunner::ForceDone()
	{
		if (IsRunning()) bForceDone = true;
	}

	// --- notifications ----------------------------------------------------------------------------

	void StoryRunner::NotifyLineFinished(const std::string& LineId)
	{
		State.Said.insert(LineId);
		if (!WaitLine.empty() && WaitLine == LineId)
		{
			WaitLine.clear();
			Local.Gap = 0.0;
		}
	}

	void StoryRunner::NotifySceneFinished(const std::string& SceneId)
	{
		State.ScenesSeen.insert(SceneId);
	}

	bool StoryRunner::IsSaveBlocked() const
	{
		if (!IsRunning()) return false;
		return (BeatPtr && BeatPtr->bNoSave) || CurPhase == RunPhase::Holding || CurPhase == RunPhase::Advancing;
	}

	// --- beat entry ---------------------------------------------------------------------------------

	void StoryRunner::Enter(const Beat& B, bool bResume, StoryContext& Ctx, StoryActions& Act)
	{
		BeatPtr = &B;
		State.BeatId = B.Id;
		State.bActive = true;
		CurPhase = RunPhase::Active;
		PhaseT = 0.0;
		bForceDone = false;
		bFallbackComplete = false;
		Chosen = -1;
		bChoiceForced = false;
		WaitLine.clear();
		bScareLatch = false;
		bAssisted = false;
		bPrecise = false;
		bCompassOn = false;
		HintSub.clear();
		AutoMarkers.clear();
		Conds.Reset(B.NumCondSlots);
		if (!bResume)
		{
			State.Visited.push_back(B.Id);
			BeatT = 0.0;
			Local = LocalProgress();
			HintLvl = 0;
			bFallbackDone = false;
		}
		SizeLocal();

		if (B.bHasSky) Act.SetSky(bResume ? WithoutClock(B.Sky) : B.Sky);
		RunActions(B.Enter, bResume, Ctx, Act);

		// Escape measures from where he stood once the enter actions ran (a teleport among them counts).
		StartPosM = Ctx.DragonPosM();
		if (B.Type == BeatType::Escape && !Local.bHasFrom)
		{
			Vec3 P = StartPosM;
			if (!B.Params.bFromStart && !ResolvePoint(B.Params.From, MakeEnv(Ctx), P)) P = StartPosM;
			Local.From = P;
			Local.bHasFrom = true;
		}

		if (bResume)
		{
			// Hints already given come back silently: their sub-line and precise marker, no line.
			const std::vector<Hint>& Hints = EffectiveHints();
			for (int i = 0; i < HintLvl && i < static_cast<int>(Hints.size()); ++i) ApplyHint(Hints[static_cast<size_t>(i)], false, Ctx, Act);
			if (bFallbackDone)
			{
				if (B.Type == BeatType::Choice)
				{
					for (size_t i = 0; i < B.Params.Options.size(); ++i)
						if (B.Params.Options[i].Id == B.Params.DefaultOption) Chosen = static_cast<int>(i);
					bChoiceForced = Chosen >= 0;
				}
				else bFallbackComplete = B.Fall.bComplete;
			}
			// A line cut off by the save is said again: the player never heard it through.
			if (B.Type == BeatType::Listen && Local.Line > 0 && !State.Said.count(B.Params.Lines[static_cast<size_t>(Local.Line - 1)])) --Local.Line;
		}

		SetArchetypeMarkers(Ctx, Act);
		RefreshView(Ctx, Act);
		Act.Trace("enter chapter=" + State.ChapterId + " beat=" + B.Id + " t=" + TimeStr() + (bResume ? " resume" : ""));
		// After the enter actions, so the save holds what they did. An opening scene among them
		// blocks saving: the checkpoint is then made when it ends (Tick), not dropped.
		if (!bResume && !B.bNoSave) RequestCheckpoint("checkpoint", Ctx, Act);
	}

	bool StoryRunner::CanCheckpointNow(const StoryContext& Ctx) const
	{
		if (Ctx.IsScenePlaying()) return false;
		if (CurPhase == RunPhase::Complete) return true;
		return CurPhase == RunPhase::Active && BeatPtr && !BeatPtr->bNoSave;
	}

	void StoryRunner::RequestCheckpoint(const std::string& Reason, StoryContext& Ctx, StoryActions& Act)
	{
		if (CanCheckpointNow(Ctx))
		{
			// One save covers every request made so far (an exit list's, then the next beat's own).
			bCheckpointPending = false;
			PendingReason.clear();
			Act.Checkpoint(Reason);
			return;
		}
		// Saving now would be refused, or would catch a beat half-changed (its exit actions run, the
		// beat still current: a load would run them twice). Kept until saving is allowed.
		if (!bCheckpointPending) Act.Trace("checkpoint " + Reason + " deferred (" + (Ctx.IsScenePlaying() ? "scene playing" : CurPhase == RunPhase::Active ? "noSave beat" : RunPhaseName(CurPhase)) + ")");
		bCheckpointPending = true;
		PendingReason = Reason;
	}

	void StoryRunner::RunActions(const std::vector<Action>& List, bool bResumeOnly, StoryContext& Ctx, StoryActions& Act)
	{
		const CondEnv Env = MakeEnv(Ctx);
		for (const Action& A : List)
		{
			// On resume, a line or scene of the enter list the save never heard finish plays again:
			// the player never saw it through, and a "said" / "sceneDone" trigger waits for it.
			const bool bUnfinished = (A.Type == ActionType::Say && !State.Said.count(A.Id))
				|| (A.Type == ActionType::Scene && !State.ScenesSeen.count(A.Id));
			if (bResumeOnly && !A.IsReplayedOnResume() && !bUnfinished) continue;
			Act.Trace(std::string("action ") + ActionTypeName(A.Type) + (A.Id.empty() ? std::string() : " " + A.Id));
			switch (A.Type)
			{
			case ActionType::Say: Act.Say(A.Id); break;
			case ActionType::Scene: Act.PlayScene(A.Id); break;
			case ActionType::Marker:
			{
				Vec3 P;
				if (ResolvePoint(A.At, Env, P)) Act.SetMarker(A.Id, P, A.Value, A.Text, A.bFlag);
				else Act.Trace("error marker " + A.Id + ": point " + A.At.Ref + " cannot be resolved");
				break;
			}
			case ActionType::Unmarker: Act.RemoveMarker(A.Id); break;
			case ActionType::Flag: Act.SetFlag(A.Id, static_cast<int>(A.Value)); break;
			case ActionType::FlagAdd: Act.AddFlag(A.Id, static_cast<int>(A.Value)); break;
			case ActionType::Regard: Act.AddRegard(A.Id, A.Value); break;
			case ActionType::Sky: Act.SetSky(bResumeOnly ? WithoutClock(A.Sky) : A.Sky); break;
			case ActionType::UnlockWeather: Act.UnlockWeather(); break;
			case ActionType::Toast: Act.Toast(A.Id, A.Text); break;
			case ActionType::Journal:
				State.Journal.insert(A.Id);
				Act.Journal(A.Id);
				break;
			case ActionType::Hoard: Act.Hoard(A.Id); break;
			case ActionType::Discover: Act.Discover(A.Id); break;
			case ActionType::Checkpoint: RequestCheckpoint(A.Id.empty() ? std::string("action") : A.Id, Ctx, Act); break;
			case ActionType::Teleport:
			{
				Vec3 P;
				if (ResolvePoint(A.At, Env, P)) Act.Teleport(P, A.YawDeg, A.bFlag, A.Value);
				else Act.Trace("error teleport: point " + A.At.Ref + " cannot be resolved");
				break;
			}
			case ActionType::Log: Act.Trace("log " + A.Text); break;
			case ActionType::Cast:
			{
				// The point is resolved here (the game never sees "pt:" names): a literal action goes on.
				Action R = A;
				Vec3 P;
				if (!ResolvePoint(A.At, Env, P)) { Act.Trace("error cast " + A.Id + ": point cannot be resolved"); break; }
				R.At = PointRef();
				R.At.bLiteral = true;
				R.At.Literal = P;
				R.At.bHasZ = false;   // a person stands on the ground (or the sea, in a boat): the game finds the height
				Act.Perform(R);
				break;
			}
			case ActionType::Beacon: case ActionType::ChartInk: case ActionType::Rest: case ActionType::Music:
			case ActionType::Uncast: case ActionType::Deed: case ActionType::Sketch: case ActionType::Needs: case ActionType::Perch:
			case ActionType::Hunt:
				Act.Perform(A);
				break;
			}
		}
	}

	// --- ticking --------------------------------------------------------------------------------------

	void StoryRunner::Tick(double Dt, StoryContext& Ctx, StoryActions& Act)
	{
		if (!IsRunning() || !BeatPtr) return;
		// A scene owns the moment: the beat clock stands still and nothing advances (IMPL §6.6).
		if (Ctx.IsScenePlaying()) return;
		// A checkpoint the scene (or a beat change) held back: now, before anything moves on.
		if (bCheckpointPending && CanCheckpointNow(Ctx))
		{
			const std::string Reason = PendingReason;   // RequestCheckpoint clears the member
			Act.Trace("checkpoint " + Reason + " made now t=" + TimeStr());
			RequestCheckpoint(Reason, Ctx, Act);
		}
		if (!(Dt > 0.0)) Dt = 0.0;
		const Beat& B = *BeatPtr;
		BeatT += Dt;

		if (CurPhase == RunPhase::Advancing)
		{
			PhaseT += Dt;
			if (PhaseT + TimeEps >= B.AdvanceS) Advance(Ctx, Act);
			return;
		}

		CondEnv Env = MakeEnv(Ctx);
		bool bLeft = false;
		const bool bArch = UpdateArchetype(Dt, Env, Ctx, Act, bLeft);
		if (bLeft) return;
		const bool bTrig = B.bHasTrigger ? Evaluate(B.Trigger, Env, Conds, Dt) : true;
		// Next-rule conditions are evaluated every tick too, so a Held inside one counts real time.
		for (const NextRule& R : B.Next)
			if (R.bHasIf) Evaluate(R.If, Env, Conds, Dt);

		if (CurPhase == RunPhase::Active) UpdateHintsAndFallback(Ctx, Act);
		if (BeatPtr != &B || CurPhase == RunPhase::Idle) return;   // a fallback action cannot leave the beat today, but be safe

		const bool bChoiceDone = B.Type == BeatType::Choice && Chosen >= 0;
		const bool bDone = bForceDone || bFallbackComplete || bChoiceDone
			|| (B.Type == BeatType::Custom ? (B.bHasTrigger && bTrig) : (bArch && bTrig));

		if (CurPhase == RunPhase::Active)
		{
			if (bDone)
			{
				CurPhase = RunPhase::Holding;
				PhaseT = 0.0;
			}
		}
		else if (CurPhase == RunPhase::Holding)
		{
			if (!bDone) CurPhase = RunPhase::Active;
			else PhaseT += Dt;
		}
		if (CurPhase == RunPhase::Holding && PhaseT + TimeEps >= B.HoldS)
		{
			ExitBeat(Ctx, Act);
			return;
		}
		RefreshView(Ctx, Act);
	}

	bool StoryRunner::UpdateArchetype(double Dt, const CondEnv& Env, StoryContext& Ctx, StoryActions& Act, bool& bOutLeft)
	{
		bOutLeft = false;
		const Beat& B = *BeatPtr;
		const BeatParams& P = B.Params;
		const Vec3 Pos = Ctx.DragonPosM();
		const bool bGround = Ctx.IsGrounded();
		const double Speed = Ctx.DragonSpeedMS();
		Vec3 At;
		const bool bAt = ResolvePoint(P.At, Env, At);

		auto PointAt = [&](size_t i, Vec3& Out) { return i < P.Points.size() && ResolvePoint(P.Points[i], Env, Out); };
		auto Prompt = [&](const char* DefaultKey, double Hold01, bool bBlocked)
		{
			PromptView V;
			V.Text = P.Prompt.empty() ? std::string(DefaultKey) : P.Prompt;
			V.Hold01 = Clamp(Hold01, 0.0, 1.0);
			V.bBlocked = bBlocked;
			Act.ShowPrompt(V);
		};

		switch (B.Type)
		{
		case BeatType::Custom:
			return true;   // the trigger decides

		case BeatType::Search:
			return bAt && Dist2D(Pos, At) <= P.R && (P.AglMax < 0.0 || Ctx.DragonAglM() <= P.AglMax);

		case BeatType::Approach:
		{
			if (!bAt) return false;
			const double D = Dist2D(Pos, At);
			const bool bFast = D <= P.ScareR && Speed > P.ScareSpeed;
			if (bFast && !bScareLatch)
			{
				// The skittish rule: it bolts, and the slow approach starts over.
				bScareLatch = true;
				++Local.Scares;
				Act.Trace("scare beat=" + B.Id + " n=" + std::to_string(Local.Scares) + " t=" + TimeStr());
				RunActions(P.OnScare, false, Ctx, Act);
				if (CurPhase == RunPhase::Holding) CurPhase = RunPhase::Active;
				PhaseT = 0.0;
			}
			else if (!bFast) bScareLatch = false;
			return !bFast && D <= P.R && Speed <= P.SpeedMax;
		}

		case BeatType::Recon:
		{
			for (size_t i = 0; i < Local.Marked.size(); ++i)
			{
				if (Local.Marked[i]) continue;
				Vec3 Pt;
				if (PointAt(i, Pt) && Dist2D(Pos, Pt) <= P.R)
				{
					Local.Dwell[i] += Dt;
					if (Local.Dwell[i] + TimeEps >= P.DwellS)
					{
						Local.Marked[i] = true;
						RemoveAutoMarker(B.Id + ".p" + std::to_string(i), Act);
						Act.Trace("mark beat=" + B.Id + " point=" + std::to_string(i) + " t=" + TimeStr());
					}
				}
				else Local.Dwell[i] = 0.0;
			}
			return CountTrue(Local.Marked) >= NeedOf(P);
		}

		case BeatType::Liberate:
		{
			int Current = -1;
			for (size_t i = 0; i < Local.Freed.size() && Current < 0; ++i)
			{
				Vec3 Pt;
				if (!Local.Freed[i] && PointAt(i, Pt) && Dist2D(Pos, Pt) <= P.R) Current = static_cast<int>(i);
			}
			if (Current < 0) Local.Hold = 0.0;
			else
			{
				const bool bCan = !P.bGrounded || bGround;
				if (bCan && Ctx.IsInteractDown()) Local.Hold += Dt;
				else Local.Hold = 0.0;
				if (Local.Hold + TimeEps >= P.HoldS)
				{
					Local.Freed[static_cast<size_t>(Current)] = true;
					Local.Hold = 0.0;
					RemoveAutoMarker(B.Id + ".p" + std::to_string(Current), Act);
					Act.Trace("freed beat=" + B.Id + " point=" + std::to_string(Current) + " t=" + TimeStr());
				}
				else Prompt("@ui.prompt.free", P.HoldS > 0.0 ? Local.Hold / P.HoldS : 1.0, !bCan);
			}
			return CountTrue(Local.Freed) >= NeedOf(P);
		}

		case BeatType::Escape:
		{
			const bool bFar = Dist2D(Pos, Local.From) >= P.Distance;
			if (!bFar && CurPhase == RunPhase::Active && P.TimeLimitS > 0.0 && BeatT + TimeEps >= P.TimeLimitS)
			{
				// Out of time: the failGoto beat, or this beat again from wherever he is now.
				Act.Trace("timeout beat=" + B.Id + " t=" + TimeStr());
				ClearAutoMarkers(Act);
				const Beat* To = P.FailGoto.empty() ? &B : Chap->FindBeat(P.FailGoto);
				if (!To) To = &B;
				Act.Trace("exit beat=" + B.Id + " next=" + To->Id + " t=" + TimeStr());
				Enter(*To, false, Ctx, Act);
				bOutLeft = true;
				return false;
			}
			return bFar;
		}

		case BeatType::Choice:
		{
			// Every option is evaluated (Held timers), the first true one wins.
			int First = -1;
			for (size_t i = 0; i < P.Options.size(); ++i)
				if (Evaluate(P.Options[i].When, Env, Conds, Dt) && First < 0) First = static_cast<int>(i);
			if (!bChoiceForced) Chosen = First;
			return Chosen >= 0;
		}

		case BeatType::Interact:
		{
			if (!bAt) return false;
			// Done is kept: letting go after the hold is not undoing it. Only a real hold latches; the
			// loader refuses hold 0, and should one get through it still needs him there, pressing.
			if (P.HoldS > 0.0 && Local.Hold + TimeEps >= P.HoldS) return true;
			if (Dist2D(Pos, At) > P.R) { Local.Hold = 0.0; return false; }
			const bool bCan = !P.bGrounded || bGround;
			const bool bPress = bCan && Ctx.IsInteractDown();
			if (bPress) Local.Hold = std::min(P.HoldS, Local.Hold + Dt);
			else Local.Hold = 0.0;
			Prompt("@ui.prompt.interact", P.HoldS > 0.0 ? Local.Hold / P.HoldS : 1.0, !bCan);
			return P.HoldS > 0.0 ? Local.Hold + TimeEps >= P.HoldS : bPress;
		}

		case BeatType::Inspect:
		{
			bool bAllSeen = true;
			for (size_t i = 0; i < Local.Seen.size(); ++i)
			{
				Vec3 Pt;
				if (!Local.Seen[i] && bGround && PointAt(i, Pt) && Dist2D(Pos, Pt) <= P.R)
				{
					Local.Seen[i] = true;
					RemoveAutoMarker(B.Id + ".p" + std::to_string(i), Act);
					Act.Trace("seen beat=" + B.Id + " point=" + std::to_string(i) + " t=" + TimeStr());
					if (CountTrue(Local.Seen) == static_cast<int>(Local.Seen.size()))
					{
						Vec3 Rest;
						if (ResolvePoint(P.RestAt, Env, Rest)) SetAutoMarker(B.Id + ".target", Rest, 0.0, std::string(), true, Act);
					}
				}
				bAllSeen = bAllSeen && Local.Seen[i];
			}
			if (!bAllSeen) return false;
			if (Local.Rest + TimeEps >= P.RestS) return true;
			Vec3 Rest;
			if (ResolvePoint(P.RestAt, Env, Rest) && bGround && Speed < InspectStillMS && Dist2D(Pos, Rest) <= P.RestR) Local.Rest = std::min(P.RestS, Local.Rest + Dt);
			else Local.Rest = 0.0;
			return Local.Rest + TimeEps >= P.RestS;
		}

		case BeatType::Deliver:
			return bAt && Dist2D(Pos, At) <= P.R && (P.AglMax < 0.0 || Ctx.DragonAglM() <= P.AglMax)
				&& (P.RequireFlag.empty() || Ctx.GetFlag(P.RequireFlag) != 0);

		case BeatType::Listen:
		{
			const int N = static_cast<int>(P.Lines.size());
			if (!WaitLine.empty()) return false;              // a line already started finishes, wherever he is
			if (Local.Line >= N) return true;
			const bool bInPlace = bAt && bGround && Dist2D(Pos, At) <= P.R && Speed < P.StillSpeed;
			if (!bInPlace) return false;                       // away: the next line waits for him
			Local.Gap += Dt;
			if (Local.Line == 0 || Local.Gap + TimeEps >= P.GapS)
			{
				const std::string& Id = P.Lines[static_cast<size_t>(Local.Line)];
				++Local.Line;
				Local.Gap = 0.0;
				WaitLine = Id;
				Act.Trace("action say " + Id);
				Act.Say(Id);
			}
			return false;
		}
		}
		return false;
	}

	void StoryRunner::UpdateHintsAndFallback(StoryContext& Ctx, StoryActions& Act)
	{
		const Beat& B = *BeatPtr;
		const std::vector<Hint>& Hints = EffectiveHints();
		while (HintLvl < static_cast<int>(Hints.size()) && Hints[static_cast<size_t>(HintLvl)].AfterS <= BeatT + TimeEps)
		{
			const Hint& H = Hints[static_cast<size_t>(HintLvl)];
			HintLvl = H.Level;
			Act.Trace("hint beat=" + B.Id + " level=" + std::to_string(HintLvl) + " t=" + TimeStr());
			ApplyHint(H, true, Ctx, Act);
		}

		const double After = B.Fall.AfterS > 0.0 ? B.Fall.AfterS : (B.Type == BeatType::Choice ? ChoiceDefaultAfterS : 0.0);
		if (bFallbackDone || After <= 0.0 || BeatT + TimeEps < After) return;
		bFallbackDone = true;
		Act.Trace("fallback beat=" + B.Id + " t=" + TimeStr());
		RunActions(B.Fall.Actions, false, Ctx, Act);
		if (B.Type == BeatType::Choice)
		{
			// Never soft-lock: nobody chose, so the default is taken.
			for (size_t i = 0; i < B.Params.Options.size(); ++i)
				if (B.Params.Options[i].Id == B.Params.DefaultOption) Chosen = static_cast<int>(i);
			bChoiceForced = Chosen >= 0;
		}
		else bFallbackComplete = B.Fall.bComplete;
	}

	void StoryRunner::ApplyHint(const Hint& H, bool bLive, StoryContext& Ctx, StoryActions& Act)
	{
		const Beat& B = *BeatPtr;
		if (!H.Sub.empty())
		{
			HintSub = H.Sub;
			bCompassOn = H.bCompass;
		}
		if (B.Type == BeatType::Search && !bPrecise && (H.bPreciseMarker || H.Level >= 2))
		{
			bPrecise = true;
			SetSearchMarker(Ctx, Act);
		}
		if (bLive && !H.Say.empty())
		{
			Act.Trace("action say " + H.Say);
			Act.Say(H.Say);
		}
	}

	const std::vector<Hint>& StoryRunner::EffectiveHints() const
	{
		if (BeatPtr->Type == BeatType::Search && BeatPtr->Hints.empty()) return DefaultSearchHints();
		return BeatPtr->Hints;
	}

	// --- markers and guidance ---------------------------------------------------------------------

	void StoryRunner::SetAutoMarker(const std::string& Id, const Vec3& AtM, double RadiusM, const std::string& Label, bool bIsPrecise, StoryActions& Act)
	{
		if (std::find(AutoMarkers.begin(), AutoMarkers.end(), Id) == AutoMarkers.end()) AutoMarkers.push_back(Id);
		Act.SetMarker(Id, AtM, RadiusM, Label, bIsPrecise);
	}

	void StoryRunner::RemoveAutoMarker(const std::string& Id, StoryActions& Act)
	{
		const auto It = std::find(AutoMarkers.begin(), AutoMarkers.end(), Id);
		if (It == AutoMarkers.end()) return;
		AutoMarkers.erase(It);
		Act.RemoveMarker(Id);
	}

	void StoryRunner::ClearAutoMarkers(StoryActions& Act)
	{
		for (const std::string& Id : AutoMarkers) Act.RemoveMarker(Id);
		AutoMarkers.clear();
	}

	void StoryRunner::SetSearchMarker(StoryContext& Ctx, StoryActions& Act)
	{
		Vec3 Target, Truth;
		double Area = 0.0;
		if (CurrentTarget(Ctx, Target, Area, Truth)) SetAutoMarker(BeatPtr->Id + ".target", Target, Area, std::string(), Area <= 0.0, Act);
	}

	void StoryRunner::SetArchetypeMarkers(StoryContext& Ctx, StoryActions& Act)
	{
		const Beat& B = *BeatPtr;
		const BeatParams& P = B.Params;
		const CondEnv Env = MakeEnv(Ctx);
		Vec3 Pt;
		switch (B.Type)
		{
		case BeatType::Search:
			SetSearchMarker(Ctx, Act);
			break;
		case BeatType::Approach:
		case BeatType::Interact:
		case BeatType::Deliver:
		case BeatType::Listen:
			if (ResolvePoint(P.At, Env, Pt)) SetAutoMarker(B.Id + ".target", Pt, 0.0, std::string(), true, Act);
			break;
		case BeatType::Recon:
		case BeatType::Liberate:
		case BeatType::Inspect:
		{
			const std::vector<bool>& Done = B.Type == BeatType::Recon ? Local.Marked : B.Type == BeatType::Liberate ? Local.Freed : Local.Seen;
			if (B.Type != BeatType::Recon || P.bShowMarks)
				for (size_t i = 0; i < P.Points.size(); ++i)
					if (i < Done.size() && !Done[i] && ResolvePoint(P.Points[i], Env, Pt)) SetAutoMarker(B.Id + ".p" + std::to_string(i), Pt, 0.0, std::string(), true, Act);
			if (B.Type == BeatType::Inspect && CountTrue(Local.Seen) == static_cast<int>(Local.Seen.size()) && ResolvePoint(P.RestAt, Env, Pt))
				SetAutoMarker(B.Id + ".target", Pt, 0.0, std::string(), true, Act);
			break;
		}
		case BeatType::Choice:
			for (size_t i = 0; i < P.Options.size(); ++i)
				if (const Cond* N = FirstOfType(P.Options[i].When, CondType::Near))
					if (ResolvePoint(N->At, Env, Pt)) SetAutoMarker(B.Id + ".p" + std::to_string(i), Pt, N->A, P.Options[i].Prompt, true, Act);
			break;
		case BeatType::Escape:
		case BeatType::Custom:
			break;
		}
	}

	bool StoryRunner::CurrentTarget(const StoryContext& Ctx, Vec3& OutM, double& OutAreaR, Vec3& OutTrueM) const
	{
		const Beat& B = *BeatPtr;
		const BeatParams& P = B.Params;
		const CondEnv Env = MakeEnv(Ctx);
		OutAreaR = 0.0;
		auto FirstOpen = [&](const std::vector<bool>& Done) -> bool
		{
			for (size_t i = 0; i < P.Points.size() && i < Done.size(); ++i)
				if (!Done[i] && ResolvePoint(P.Points[i], Env, OutTrueM)) { OutM = OutTrueM; return true; }
			return false;
		};
		switch (B.Type)
		{
		case BeatType::Search:
		{
			if (!ResolvePoint(P.At, Env, OutTrueM)) return false;
			OutM = OutTrueM;
			if (!bPrecise)
			{
				// IMPL §6.4: a circle of max(3r, 150 m) whose centre is 1.5 r off the true spot.
				const double A = SearchOffsetAngle(B.Id);
				OutAreaR = std::max(3.0 * P.R, 150.0);
				OutM = Vec3(OutTrueM.X + std::cos(A) * 1.5 * P.R, OutTrueM.Y + std::sin(A) * 1.5 * P.R, OutTrueM.Z);
			}
			return true;
		}
		case BeatType::Approach:
		case BeatType::Interact:
		case BeatType::Deliver:
		case BeatType::Listen:
			if (!ResolvePoint(P.At, Env, OutTrueM)) return false;
			OutM = OutTrueM;
			return true;
		case BeatType::Recon: return FirstOpen(Local.Marked);
		case BeatType::Liberate: return FirstOpen(Local.Freed);
		case BeatType::Inspect:
			if (FirstOpen(Local.Seen)) return true;
			if (!ResolvePoint(P.RestAt, Env, OutTrueM)) return false;
			OutM = OutTrueM;
			return true;
		case BeatType::Choice:
		case BeatType::Escape:
		case BeatType::Custom:
			return false;
		}
		return false;
	}

	void StoryRunner::RefreshView(StoryContext& Ctx, StoryActions& Act)
	{
		ObjectiveView V;
		if (Chap && BeatPtr && CurPhase != RunPhase::Complete && CurPhase != RunPhase::Idle)
		{
			const Beat& B = *BeatPtr;
			V.ChapterTitle = Chap->Title;
			V.Line = B.Objective;
			V.Directions = B.Directions;
			V.Sub = HintSub.empty() ? B.Sub : HintSub;
			V.HintLevel = HintLvl;
			V.bDone = CurPhase == RunPhase::Advancing;
			Vec3 Truth;
			double Area = 0.0;
			V.bHasTarget = CurrentTarget(Ctx, V.TargetM, Area, Truth);
			V.AreaRadiusM = Area;
			const Vec3 Pos = Ctx.DragonPosM();
			if (V.bHasTarget && bCompassOn) V.SubArg = CompassPoint(BearingDegTo(Pos, Truth));
			if (B.Type == BeatType::Search && V.bHasTarget && !V.bDone)
			{
				// Warmth: the narrowest band he is inside replaces the sub-line (bands are widest first).
				const double D = Dist2D(Pos, Truth);
				if (D <= B.Params.R)
				{
					const bool bLow = B.Params.AglMax < 0.0 || Ctx.DragonAglM() <= B.Params.AglMax;
					V.Sub = bLow ? "@warm.here" : "@warm.lower";
					V.SubArg.clear();
				}
				else
				{
					for (const WarmthBand& W : B.Params.Warmth)
						if (D <= W.R) { V.Sub = W.Word; V.SubArg.clear(); }
				}
			}
		}
		if (SameView(V, View)) return;
		V.Serial = View.Serial + 1;
		View = V;
		Act.ShowObjective(View);
	}

	// --- leaving a beat ---------------------------------------------------------------------------

	void StoryRunner::ExitBeat(StoryContext& Ctx, StoryActions& Act)
	{
		const Beat& B = *BeatPtr;
		if (B.Type == BeatType::Choice && Chosen >= 0) State.Choices[B.Id] = B.Params.Options[static_cast<size_t>(Chosen)].Id;
		RunActions(B.Exit, false, Ctx, Act);
		ClearAutoMarkers(Act);
		Act.Trace("done beat=" + B.Id + " t=" + TimeStr());
		CurPhase = RunPhase::Advancing;
		PhaseT = 0.0;
		RefreshView(Ctx, Act);
		if (B.AdvanceS <= 0.0) Advance(Ctx, Act);
	}

	void StoryRunner::Advance(StoryContext& Ctx, StoryActions& Act)
	{
		const Beat& B = *BeatPtr;
		std::string Goto, Ending = "auto";
		bool bFound = false;
		if (B.Type == BeatType::Choice && Chosen >= 0)
		{
			Goto = B.Params.Options[static_cast<size_t>(Chosen)].Goto;
			bFound = true;
		}
		else
		{
			const CondEnv Env = MakeEnv(Ctx);
			for (const NextRule& R : B.Next)
			{
				if (R.bHasIf && !Evaluate(R.If, Env, Conds, 0.0)) continue;
				if (R.bEnd) Ending = R.Ending;
				else Goto = R.Goto;
				bFound = true;
				break;
			}
		}
		const Beat* To = (bFound && !Goto.empty() && Chap) ? Chap->FindBeat(Goto) : nullptr;
		Act.Trace("exit beat=" + B.Id + " next=" + (To ? To->Id : "end:" + (Ending.empty() ? std::string("next") : Ending)) + " t=" + TimeStr());
		if (To) Enter(*To, false, Ctx, Act);
		else EndChapter(Ending, Ctx, Act);
	}

	void StoryRunner::EndChapter(const std::string& Ending, StoryContext& Ctx, StoryActions& Act)
	{
		const Chapter* C = Chap;
		if (!C) return;
		const bool bAuto = Ending.empty() || Ending == "auto";
		if (bAuto && !C->NextChapter.empty() && Data && Data->FindChapter(C->NextChapter))
		{
			// On to the next chapter: no ending yet, the saga goes on.
			Act.Trace("end chapter=" + C->Id + " ending=");
			Act.ChapterEnded(C->Id, std::string());
			BeginChapter(C->NextChapter, true, Ctx, Act);
			return;
		}
		const std::string Id = bAuto ? ResolveAutoEnding(Ctx) : Ending;
		State.bComplete = true;
		State.EndingId = Id;
		State.bActive = false;
		State.BeatLocal = Json();
		CurPhase = RunPhase::Complete;
		BeatPtr = nullptr;
		ClearAutoMarkers(Act);
		RefreshView(Ctx, Act);   // an empty view: the tracker hides
		Act.Trace("end chapter=" + C->Id + " ending=" + Id);
		Act.ChapterEnded(C->Id, Id);
		// An exit list's checkpoint on the last beat: the finished saga may save now. Nothing ticks
		// after the end, so one a scene still blocks is dropped (the quit save covers the end).
		if (bCheckpointPending)
		{
			const std::string Reason = PendingReason;
			bCheckpointPending = false;
			PendingReason.clear();
			if (!Ctx.IsScenePlaying()) Act.Checkpoint(Reason);
			else Act.Trace("checkpoint " + Reason + " dropped: the chapter ended during a scene");
		}
	}

	std::string StoryRunner::ResolveAutoEnding(const StoryContext& Ctx) const
	{
		if (!Data) return std::string();
		const CondEnv Env = MakeEnv(Ctx);
		for (const Ending& E : Data->Endings)
		{
			if (!E.bHasWhen) return E.Id;
			CondState Tmp;
			Tmp.Reset(E.NumCondSlots);
			if (Evaluate(E.When, Env, Tmp, 0.0)) return E.Id;
		}
		return Data->DefaultEnding;
	}

	// --- state ---------------------------------------------------------------------------------------

	CondEnv StoryRunner::MakeEnv(const StoryContext& Ctx) const
	{
		CondEnv E;
		E.World = &Ctx;
		E.Story = &State;
		E.Points = Chap ? &Chap->Points : nullptr;
		E.BeatTimeS = BeatT;
		return E;
	}

	void StoryRunner::SizeLocal()
	{
		const size_t N = BeatPtr ? BeatPtr->Params.Points.size() : 0;
		Local.Marked.resize(N, false);
		Local.Dwell.resize(N, 0.0);
		Local.Freed.resize(N, false);
		Local.Seen.resize(N, false);
	}

	Json StoryRunner::LocalToJson() const
	{
		Json J = Json::MakeObject();
		J.Set("hint", Json(HintLvl));
		J.Set("fallbackDone", Json(bFallbackDone));
		if (!BeatPtr) return J;
		switch (BeatPtr->Type)
		{
		case BeatType::Approach: J.Set("scares", Json(Local.Scares)); break;
		case BeatType::Recon:
			J.Set("marked", BoolArray(Local.Marked));
			J.Set("dwell", NumArray(Local.Dwell));
			break;
		case BeatType::Liberate:
			J.Set("freed", BoolArray(Local.Freed));
			J.Set("hold", Json(Local.Hold));
			break;
		case BeatType::Escape:
		{
			Json F = Json::MakeArray();
			F.Push(Json(Local.From.X));
			F.Push(Json(Local.From.Y));
			F.Push(Json(Local.From.Z));
			if (Local.bHasFrom) J.Set("from", std::move(F));
			break;
		}
		case BeatType::Interact: J.Set("hold", Json(Local.Hold)); break;
		case BeatType::Inspect:
			J.Set("seen", BoolArray(Local.Seen));
			J.Set("rest", Json(Local.Rest));
			break;
		case BeatType::Listen:
			J.Set("line", Json(Local.Line));
			J.Set("gap", Json(Local.Gap));
			break;
		case BeatType::Search:
		case BeatType::Choice:
		case BeatType::Deliver:
		case BeatType::Custom:
			break;
		}
		return J;
	}

	void StoryRunner::LocalFromJson(const Json& J)
	{
		// Lenient on purpose: a save from older data (a point added or removed) resumes with what fits.
		HintLvl = static_cast<int>(J.Int("hint", 0));
		const int MaxHint = BeatPtr ? static_cast<int>(EffectiveHints().size()) : 0;
		HintLvl = std::max(0, std::min(HintLvl, MaxHint));
		bFallbackDone = J.Bool("fallbackDone", false);
		Local.Scares = static_cast<int>(J.Int("scares", 0));
		ReadBools(J["marked"], Local.Marked);
		ReadNums(J["dwell"], Local.Dwell);
		ReadBools(J["freed"], Local.Freed);
		ReadBools(J["seen"], Local.Seen);
		Local.Hold = J.Num("hold", 0.0);
		Local.Rest = J.Num("rest", 0.0);
		Local.Gap = J.Num("gap", 0.0);
		const int NumLines = BeatPtr ? static_cast<int>(BeatPtr->Params.Lines.size()) : 0;
		Local.Line = std::max(0, std::min(static_cast<int>(J.Int("line", 0)), NumLines));
		const Json& F = J["from"];
		if (F.IsArray() && F.Size() == 3)
		{
			Local.From = Vec3(F[0].AsNumber(), F[1].AsNumber(), F[2].AsNumber());
			Local.bHasFrom = true;
		}
	}

	Save::StoryStateData StoryRunner::Snapshot() const
	{
		Save::StoryStateData S = State;
		S.bActive = IsRunning();
		S.BeatTimeS = IsRunning() ? BeatT : 0.0;
		S.BeatLocal = IsRunning() ? LocalToJson() : Json();
		return S;
	}

	std::string StoryRunner::TimeStr() const
	{
		return Num2(BeatT);
	}

	// --- autoplay -------------------------------------------------------------------------------------

	bool StoryRunner::AutoplayAssist(double AssistDelayS, StoryContext& Ctx, StoryActions& Act)
	{
		if (!IsRunning() || !BeatPtr || bAssisted || CurPhase != RunPhase::Active || Ctx.IsScenePlaying()) return false;
		if (BeatT + TimeEps < AssistDelayS) return false;
		bAssisted = true;
		if (BeatPtr->Autoplay.empty()) return false;
		Act.Trace("autoplay assist beat=" + BeatPtr->Id + " t=" + TimeStr());
		RunActions(BeatPtr->Autoplay, false, Ctx, Act);
		return true;
	}

	bool StoryRunner::GetAutoplayGoal(const StoryContext& Ctx, AutoplayGoal& Out) const
	{
		Out = AutoplayGoal();
		if (!IsRunning() || !BeatPtr) return false;
		if (Ctx.IsScenePlaying()) { Out.bWait = true; Out.Note = "scene"; return true; }
		if (CurPhase == RunPhase::Advancing) { Out.bWait = true; Out.Note = "advance"; return true; }

		const Beat& B = *BeatPtr;
		const BeatParams& P = B.Params;
		const CondEnv Env = MakeEnv(Ctx);
		const Vec3 Pos = Ctx.DragonPosM();
		auto MoveTo = [&](const PointRef& R, bool bGround, double Agl) -> bool
		{
			Vec3 V;
			if (!ResolvePoint(R, Env, V)) return false;
			Out.bMove = true;
			Out.PosM = V;
			Out.bGround = bGround;
			Out.AglM = bGround ? 0.0 : Agl;
			if (Dist2D(Pos, V) > 1.0) Out.YawDeg = YawDegTo(Pos, V);
			return true;
		};
		auto NextOpen = [&](const std::vector<bool>& Done, bool bGround, double Agl, const char* What) -> bool
		{
			const int Total = static_cast<int>(Done.size());
			for (size_t i = 0; i < P.Points.size() && i < Done.size(); ++i)
			{
				if (Done[i]) continue;
				if (!MoveTo(P.Points[i], bGround, Agl)) return false;
				Out.Note = std::string(What) + " " + std::to_string(CountTrue(Done) + 1) + "/" + std::to_string(Total);
				return true;
			}
			return false;
		};
		/** For trees (choice options, custom triggers): stand at the first "near" and do what the tree asks. */
		auto FollowTree = [&](const Cond& Tree) -> bool
		{
			// M5: perched and sprawled are things he does on his feet (the autoplay's "autoplay" actions perch him).
			const bool bGround = FirstOfType(Tree, CondType::Grounded, true) != nullptr || FirstOfType(Tree, CondType::Perched, true) != nullptr
				|| FirstOfType(Tree, CondType::Sprawled, true) != nullptr;
			const bool bAir = FirstOfType(Tree, CondType::Airborne, true) != nullptr || FirstOfType(Tree, CondType::Grounded, false) != nullptr;
			const double AglLimit = MinAglMax(Tree);
			const double Agl = AglLimit >= 0.0 ? std::min(AglLimit * 0.5, 30.0) : 30.0;
			Out.bInteract = FirstOfType(Tree, CondType::Interact, true) != nullptr;
			Out.bStill = FirstOfType(Tree, CondType::SpeedMax) != nullptr || bGround;
			if (const Cond* N = FirstWantedNear(Tree))
				if (MoveTo(N->At, bGround && !bAir, Agl)) return true;
			// M6a: "not near X" (leave it behind): away from X along X->dragon, 60 m past its radius, in the air
			if (const Cond* A = FirstAvoidedNear(Tree))
			{
				Vec3 C;
				if (ResolvePoint(A->At, Env, C))
				{
					Vec3 Dir = Pos - C;
					Dir.Z = 0.0;
					const double L = Dir.Length2D();
					Dir = L > 1.0 ? Dir * (1.0 / L) : Vec3(1.0, 0.0, 0.0);
					Out.bMove = true;
					Out.PosM = C + Dir * (A->A + 60.0);
					Out.PosM.Z = 0.0;
					Out.bGround = false;
					Out.AglM = 40.0;
					Out.YawDeg = std::atan2(Dir.Y, Dir.X) * 180.0 / Pi;
					return true;
				}
			}
			if (bGround || bAir || AglLimit >= 0.0)
			{
				// No place named: do it where he is.
				Out.bMove = true;
				Out.PosM = Pos;
				Out.bGround = bGround && !bAir;
				Out.AglM = Out.bGround ? 0.0 : Agl;
				return true;
			}
			if (!Out.bInteract) Out.bWait = true;
			return true;
		};

		switch (B.Type)
		{
		case BeatType::Search:
		{
			const bool bGround = P.AglMax >= 0.0 && P.AglMax < 40.0;
			MoveTo(P.At, bGround, P.AglMax >= 0.0 ? std::min(P.AglMax * 0.5, 30.0) : 30.0);
			Out.Note = "search";
			break;
		}
		case BeatType::Approach:
			MoveTo(P.At, true, 0.0);
			Out.bStill = true;
			Out.Note = "approach";
			break;
		case BeatType::Recon:
			if (!NextOpen(Local.Marked, false, 40.0, "recon mark")) Out.bWait = true;
			Out.bStill = true;
			break;
		case BeatType::Liberate:
			if (!NextOpen(Local.Freed, P.bGrounded, 5.0, "liberate")) Out.bWait = true;
			Out.bInteract = Out.bMove;
			Out.bStill = true;
			break;
		case BeatType::Escape:
		{
			// Away from "from" along from->dragon (or +X when he stands on it), a margin past the distance.
			Vec3 Dir = Pos - Local.From;
			Dir.Z = 0.0;
			const double L = Dir.Length2D();
			Dir = L > 1.0 ? Dir * (1.0 / L) : Vec3(1.0, 0.0, 0.0);
			Out.bMove = true;
			Out.PosM = Local.From + Dir * (P.Distance + 50.0);
			Out.PosM.Z = 0.0;
			Out.AglM = 60.0;
			Out.YawDeg = std::atan2(Dir.Y, Dir.X) * 180.0 / Pi;
			Out.Note = "escape";
			break;
		}
		case BeatType::Choice:
		{
			const ChoiceOption* Def = nullptr;
			for (const ChoiceOption& O : P.Options)
				if (O.Id == P.DefaultOption) Def = &O;
			if (Def) FollowTree(Def->When);
			else Out.bWait = true;
			Out.Note = "choice " + P.DefaultOption;
			break;
		}
		case BeatType::Interact:
			MoveTo(P.At, P.bGrounded, 5.0);
			Out.bInteract = true;
			Out.bStill = true;
			Out.Note = "interact";
			break;
		case BeatType::Inspect:
			if (!NextOpen(Local.Seen, true, 0.0, "inspect"))
			{
				MoveTo(P.RestAt, true, 0.0);
				Out.Note = "rest";
			}
			Out.bStill = true;
			break;
		case BeatType::Deliver:
		{
			const bool bGround = P.AglMax >= 0.0 && P.AglMax <= 20.0;
			MoveTo(P.At, bGround, P.AglMax >= 0.0 ? std::min(P.AglMax * 0.5, 30.0) : 10.0);
			Out.Note = "deliver";
			break;
		}
		case BeatType::Listen:
			MoveTo(P.At, true, 0.0);
			Out.bStill = true;
			Out.bWait = !WaitLine.empty() || Local.Line >= static_cast<int>(P.Lines.size());
			Out.Note = "listen " + std::to_string(Local.Line) + "/" + std::to_string(P.Lines.size());
			break;
		case BeatType::Custom:
			if (B.bHasTrigger) FollowTree(B.Trigger);
			else Out.bWait = true;
			Out.Note = "custom";
			break;
		}
		// The trigger is ANDed with the archetype's test, so what it asks for shapes the goal too
		// (IMPL §5.3's search example lands: aglMax 120 alone would leave him hovering).
		if (B.Type != BeatType::Custom && B.bHasTrigger && Out.bMove)
		{
			if (FirstOfType(B.Trigger, CondType::Grounded, true)) { Out.bGround = true; Out.AglM = 0.0; }
			if (FirstOfType(B.Trigger, CondType::Interact, true)) Out.bInteract = true;
			if (FirstOfType(B.Trigger, CondType::SpeedMax)) Out.bStill = true;
		}
		return true;
	}
}
