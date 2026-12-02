#pragma once

// UE-free (see DragonCoreTypes.h). The beat state machine. UDragonStoryDirector is a thin UE
// adapter around it: it implements StoryContext (DragonCondEval.h) and StoryActions (below) over the
// pawn, sky, dialogue, scenes, markers, prompts and saves, and calls Tick(). Keeping the machine here
// means Tests/Core can run a whole chapter on the dev Mac, autoplay and all.

#include "Core/DragonCondEval.h"
#include "Core/DragonCoreTypes.h"
#include "Core/DragonJson.h"
#include "Core/DragonSaveBlob.h"
#include "Core/DragonStoryModel.h"
#include <cstdint>
#include <string>
#include <vector>

namespace DragonCore
{
	/** The three-layer guidance (SYS_UI §5.4). Text fields are string KEYS ("@ch00.b01.obj") or literal text. */
	struct ObjectiveView
	{
		std::string ChapterTitle;
		std::string Line;              // why
		std::string Sub;               // what: the beat's sub, or a warmth word, or a hint sub
		std::string SubArg;            // "{dir}" for compass hints: "ne" (string key "dir.ne")
		std::string Directions;
		bool bHasTarget = false;
		Vec3 TargetM;
		double AreaRadiusM = 0.0;      // > 0: the marker is a search circle, not a point
		bool bDone = false;
		int HintLevel = 0;
		uint32_t Serial = 0;           // changes whenever anything above changes
	};

	/** A prompt the beat wants this tick (pushed at story priority). */
	struct PromptView
	{
		std::string Text;              // key or literal
		double Hold01 = -1.0;          // >= 0: hold progress
		bool bBlocked = false;
		std::string Reason;            // key
	};

	/**
	 * Side effects. The game implements it (FDragonStoryActionSink, DragonStoryActions.cpp); tests
	 * record calls. The runner keeps its own story state (choices, said, journal...) and calls these
	 * only for what the world must do.
	 */
	class StoryActions
	{
	public:
		virtual ~StoryActions() = default;

		virtual void Say(const std::string& LineId) = 0;
		virtual void PlayScene(const std::string& SceneId) = 0;
		virtual void SetMarker(const std::string& Id, const Vec3& AtM, double RadiusM, const std::string& LabelKey, bool bPrecise) = 0;
		/** "*" removes every story marker. */
		virtual void RemoveMarker(const std::string& Id) = 0;
		virtual void SetFlag(const std::string& Name, int Value) = 0;
		virtual void AddFlag(const std::string& Name, int Delta) = 0;
		virtual void AddRegard(const std::string& PlaceId, double Delta) = 0;
		virtual void SetSky(const SkySpec& Sky) = 0;
		virtual void UnlockWeather() = 0;
		virtual void Toast(const std::string& Kind, const std::string& TextKey) = 0;
		/** Notifications: the runner has already recorded the id in its state. */
		virtual void Journal(const std::string& Id) = 0;
		virtual void Hoard(const std::string& Id) = 0;
		virtual void Discover(const std::string& Id) = 0;
		/** Save now (beat entry, or a "checkpoint" action). The game refuses while blocked. */
		virtual void Checkpoint(const std::string& Reason) = 0;
		/** Agl: for an airborne teleport, height above ground (the game knows the ground; the runner does not). */
		virtual void Teleport(const Vec3& AtM, double YawDeg, bool bGround, double AglM) = 0;
		/** Called whenever the view changes (Serial bumped). */
		virtual void ShowObjective(const ObjectiveView& View) = 0;
		/** Called every tick the beat wants a prompt; not called when it wants none. */
		virtual void ShowPrompt(const PromptView& View) = 0;
		virtual void ApplyCalendar(const Calendar::ChapterDate& Date) = 0;
		virtual void ChapterEnded(const std::string& ChapterId, const std::string& EndingId) = 0;
		/** -StoryTrace lines ("enter chapter=ch00_test beat=b01_inspect t=0.00"). */
		virtual void Trace(const std::string& Line) = 0;
		/** M5 actions (beacon, chartInk, rest, music, cast, uncast, deed, sketch, needs, perch): the game's to carry out. */
		virtual void Perform(const Action& A) { (void)A; }
	};

	/** What autoplay wants the dragon to do for the current beat (DF.StoryAutoplay, DragonFlight.Story). */
	struct AutoplayGoal
	{
		bool bMove = false;            // be at PosM (XY; Z is the game's job) within ~R/2
		Vec3 PosM;
		double YawDeg = 0.0;
		bool bGround = false;          // on his feet there (else hovering at AglM)
		double AglM = 30.0;
		bool bInteract = false;        // hold interact
		bool bStill = false;           // stand still (speed 0)
		bool bWait = false;            // nothing to do but wait (a line, a scene, a hold, the advance pause)
		std::string Note;              // for traces: "recon mark 2/3"
	};

	enum class RunPhase : uint8_t
	{
		Idle,        // no chapter
		Active,      // the beat's goal is open
		Holding,     // the goal is met; must stay met for Beat.HoldS
		Advancing,   // exit actions ran; waiting Beat.AdvanceS before Next
		Complete     // the chapter (and, with no next chapter, the story) ended
	};
	const char* RunPhaseName(RunPhase Phase);

	/**
	 * Runs one chapter at a time.
	 *
	 * Beat lifecycle: Enter (sky, enter actions, markers, checkpoint) -> Active (archetype logic and
	 * Trigger evaluated every tick; hints and fallback on beat time) -> Holding (HoldS) -> exit
	 * actions -> Advancing (AdvanceS) -> the first Next rule whose If holds -> enter that beat, or end.
	 * While Ctx.IsScenePlaying() nothing advances and beat time stands still.
	 *
	 * Beat-local progress (which recon marks are done, freed targets, the listen line index,
	 * scare counts...) lives in a Json object so Snapshot() saves it and Resume() restores it
	 * mid-beat. Its members per archetype are listed in Docs/Design/IMPL_M1AB.md §6.3.
	 */
	class StoryRunner
	{
	public:
		/** Data must outlive the runner (UDragonStoryDirector owns both). Stops any running chapter. */
		void SetData(const StoryData* InData);
		const StoryData* GetData() const { return Data; }

		/** Clears story state and enters ChapterId's Start beat. False (and a trace) if unknown. */
		bool StartChapter(const std::string& ChapterId, StoryContext& Ctx, StoryActions& Act);
		/**
		 * Restores a snapshot: re-enters Saved.BeatId with its saved local progress and beat time,
		 * replaying only the IsReplayedOnResume() actions (markers, sky without its hour: the World
		 * blob holds the clock) plus the enter list's lines and scenes the save never heard finish
		 * (not in Said / ScenesSeen). No checkpoint is made.
		 */
		bool Resume(const Save::StoryStateData& Saved, StoryContext& Ctx, StoryActions& Act);
		/**
		 * Adopts a snapshot with no running chapter (Saved.bActive false): the saga's history
		 * (said, choices, scenes, journal, an ending) becomes the runner's, so the next Snapshot()
		 * writes it back instead of whatever the runner held before. Complete when Saved.bComplete.
		 */
		void RestoreIdle(const Save::StoryStateData& Saved);
		void Tick(double Dt, StoryContext& Ctx, StoryActions& Act);
		/** Ends the chapter without an ending (DF.StoryStop, a new saga). */
		void Stop();

		/** Debug: enter a beat of the current chapter directly. */
		bool JumpTo(const std::string& BeatId, StoryContext& Ctx, StoryActions& Act);
		/** Debug (DF.StorySkip): the current beat counts as done now. */
		void ForceDone();
		/** Debug and the ui_saga shot: the saga's journal gains an entry as a "journal" action would (no toast). */
		void DebugAddJournal(const std::string& Id) { State.Journal.insert(Id); }

		/** Notifications from the game. Recorded in the story state (conditions "said" / "sceneDone"). */
		void NotifyLineFinished(const std::string& LineId);
		void NotifySceneFinished(const std::string& SceneId);

		Save::StoryStateData Snapshot() const;

		/** Autoplay's next move for the current beat; false when idle or complete. */
		bool GetAutoplayGoal(const StoryContext& Ctx, AutoplayGoal& Out) const;
		/**
		 * M5: autoplay takes the beat on. Runs the beat's "autoplay" actions once per entry (after
		 * AssistDelayS of beat time, so a pose from the goal lands first); true when it ran them now.
		 */
		bool AutoplayAssist(double AssistDelayS, StoryContext& Ctx, StoryActions& Act);
		/** The assist may run again (the game lost what it did: he was knocked off the perch). */
		void RearmAutoplayAssist() { bAssisted = false; }

		RunPhase Phase() const { return CurPhase; }
		bool IsRunning() const { return CurPhase != RunPhase::Idle && CurPhase != RunPhase::Complete; }
		bool IsComplete() const { return CurPhase == RunPhase::Complete; }
		const Chapter* CurrentChapter() const { return Chap; }
		const Beat* CurrentBeat() const { return BeatPtr; }
		const std::string& ChapterId() const { return State.ChapterId; }
		const std::string& BeatId() const { return State.BeatId; }
		const std::string& EndingId() const { return State.EndingId; }
		double BeatTime() const { return BeatT; }
		int HintLevel() const { return HintLvl; }
		/** The current beat has bNoSave, or a beat change is mid-way (Holding/Advancing). */
		bool IsSaveBlocked() const;
		/** A checkpoint was asked for while saving was blocked (a scene, a beat change); it is made once it can be. */
		bool IsCheckpointPending() const { return bCheckpointPending; }
		/** Number of beats entered since StartChapter (autoplay's coverage check). */
		int BeatsEntered() const { return static_cast<int>(State.Visited.size()); }
		const ObjectiveView& Objective() const { return View; }

		// Implementers (package P5) may add private members and helpers below; the public API
		// above is the contract the UE director and Tests/Core code against.
	private:
		const StoryData* Data = nullptr;
		const Chapter* Chap = nullptr;
		const Beat* BeatPtr = nullptr;
		Save::StoryStateData State;
		RunPhase CurPhase = RunPhase::Idle;
		double BeatT = 0.0;            // beat time (frozen during scenes)
		double PhaseT = 0.0;           // time in Holding / Advancing
		int HintLvl = 0;
		bool bFallbackDone = false;
		bool bForceDone = false;
		Vec3 StartPosM;                // his position on entry (Escape "start")
		CondState Conds;               // Held timers for this beat's trees
		ObjectiveView View;

		/** Beat-local progress (IMPL §6.3): the members Snapshot() writes under "local". */
		struct LocalProgress
		{
			int Scares = 0;                // approach
			std::vector<bool> Marked;      // recon
			std::vector<double> Dwell;     // recon: seconds inside each point's radius
			std::vector<bool> Freed;       // liberate
			double Hold = 0.0;             // liberate (current target) / interact: seconds interact held
			bool bHasFrom = false;         // escape: resolved at entry, so a resume measures from the same place
			Vec3 From;
			std::vector<bool> Seen;        // inspect
			double Rest = 0.0;             // inspect: seconds still at restAt
			int Line = 0;                  // listen: next line to say
			double Gap = 0.0;              // listen: seconds in place since the last line finished
		};
		LocalProgress Local;

		// Not saved: rebuilt on entry or resume.
		bool bFallbackComplete = false;    // the fallback ran and counts the beat as done
		int Chosen = -1;                   // choice: index of the option taken
		bool bChoiceForced = false;        // choice: the default was taken by the timed fallback
		std::string WaitLine;              // listen: the line said and not yet finished
		bool bScareLatch = false;          // approach: one startle per fast pass, not one per tick
		bool bPrecise = false;             // search: the marker sits on the true spot
		bool bCompassOn = false;           // a compass hint is showing: SubArg follows the bearing
		std::string HintSub;               // sub-line of the latest hint that had one
		std::vector<std::string> AutoMarkers;   // ids of the beat's own markers ("<beat>.target", "<beat>.p<i>")
		bool bCheckpointPending = false;   // asked for while blocked: made at the first tick that may save
		std::string PendingReason;
		bool bAssisted = false;            // M5: this entry's "autoplay" actions ran

		bool BeginChapter(const std::string& ChapterId, bool bKeepSaga, StoryContext& Ctx, StoryActions& Act);
		void Enter(const Beat& B, bool bResume, StoryContext& Ctx, StoryActions& Act);
		void RunActions(const std::vector<Action>& List, bool bResumeOnly, StoryContext& Ctx, StoryActions& Act);
		/** Saves now, or (a scene playing, the beat changing, a noSave beat) as soon as saving is allowed. */
		void RequestCheckpoint(const std::string& Reason, StoryContext& Ctx, StoryActions& Act);
		bool CanCheckpointNow(const StoryContext& Ctx) const;
		/** Archetype progress for this tick; true when the archetype's own goal is met. bOutLeft: the beat was left (escape time-out). */
		bool UpdateArchetype(double Dt, const CondEnv& Env, StoryContext& Ctx, StoryActions& Act, bool& bOutLeft);
		void UpdateHintsAndFallback(StoryContext& Ctx, StoryActions& Act);
		void ApplyHint(const Hint& H, bool bLive, StoryContext& Ctx, StoryActions& Act);
		const std::vector<Hint>& EffectiveHints() const;
		void SetArchetypeMarkers(StoryContext& Ctx, StoryActions& Act);
		void SetSearchMarker(StoryContext& Ctx, StoryActions& Act);
		void SetAutoMarker(const std::string& Id, const Vec3& AtM, double RadiusM, const std::string& Label, bool bIsPrecise, StoryActions& Act);
		void RemoveAutoMarker(const std::string& Id, StoryActions& Act);
		void ClearAutoMarkers(StoryActions& Act);
		/** The guidance target now: false when the beat has none. */
		bool CurrentTarget(const StoryContext& Ctx, Vec3& OutM, double& OutAreaR, Vec3& OutTrueM) const;
		void RefreshView(StoryContext& Ctx, StoryActions& Act);
		void ExitBeat(StoryContext& Ctx, StoryActions& Act);
		void Advance(StoryContext& Ctx, StoryActions& Act);
		void EndChapter(const std::string& Ending, StoryContext& Ctx, StoryActions& Act);
		std::string ResolveAutoEnding(const StoryContext& Ctx) const;
		CondEnv MakeEnv(const StoryContext& Ctx) const;
		Json LocalToJson() const;
		void LocalFromJson(const Json& J);
		void SizeLocal();
		std::string TimeStr() const;
	};
}
