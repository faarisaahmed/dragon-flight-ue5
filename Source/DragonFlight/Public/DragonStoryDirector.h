#pragma once

#include "CoreMinimal.h"
#include "Engine/World.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "Tickable.h"
#include "DragonStoryTypes.h"
#include "Core/DragonCondEval.h"
#include "Core/DragonDialogueCore.h"
#include "Core/DragonSaveBlob.h"
#include "Core/DragonSceneCore.h"
#include "Core/DragonStoryModel.h"
#include "Core/DragonStoryRunner.h"
#include "DragonStoryDirector.generated.h"

class UDragonStoryDirector;
class UDragonWorldStateSubsystem;
class ADragonPawn;
class ADragonSky;

/**
 * The world as the story sees it (DragonCore::StoryContext over the pawn, the sky, world state,
 * dialogue and scenes). Implemented in DragonStoryConds.cpp. Autoplay's interact comes through
 * here too (IsInteractDown is true while autoplay asks for it).
 */
class DRAGONFLIGHT_API FDragonStoryWorld final : public DragonCore::StoryContext
{
public:
	/** Default-constructible on purpose: a UObject member must be (UHT's vtable-helper constructor). */
	void SetOwner(UDragonStoryDirector* InOwner) { Owner = InOwner; }

	/** Caches the pawn/sky/world-state pointers and the interact key for this tick. */
	void BeginTick(UWorld* InWorld);

	virtual DragonCore::Vec3 DragonPosM() const override;
	virtual double DragonAglM() const override;
	virtual double DragonSpeedMS() const override;
	virtual bool IsGrounded() const override;
	virtual bool IsSwimming() const override;
	virtual double HourOfDay() const override;
	virtual bool IsInteractDown() const override;
	virtual int GetFlag(const std::string& Name) const override;
	virtual double GetRegard(const std::string& PlaceId) const override;
	virtual int CountKin() const override;
	virtual bool IsDiscovered(const std::string& Id) const override;
	virtual bool IsScenePlaying() const override;
	virtual bool IsLinePlaying() const override;
	virtual bool ResolvePoint(const std::string& Ref, DragonCore::Vec3& OutM) const override;
	// M5 (IMPL_M5 §3.1)
	virtual bool IsPerched() const override;
	virtual bool IsSprawled() const override;
	virtual double GetNeed(const std::string& Name) const override;

	bool bAutoInteract = false;    // set by autoplay

private:
	UDragonStoryDirector* Owner = nullptr;   // the director owns this adapter: never dangles
	TWeakObjectPtr<UWorld> World;
	TWeakObjectPtr<ADragonPawn> Pawn;
	bool bInteractKey = false;

	// P5 private additions
	/** Cached per BeginTick: the getters are called many times a tick. */
	TWeakObjectPtr<UDragonWorldStateSubsystem> WorldState;
	TWeakObjectPtr<ADragonSky> Sky;   // looked up again only when gone (ADragonSky::Get scans actors)
	UDragonWorldStateSubsystem* GetWorldState() const;
	ADragonPawn* GetPawn() const;
};

/**
 * The story's side effects in the game (DragonCore::StoryActions). Implemented in
 * DragonStoryActions.cpp: lines go to UDragonDialogueSubsystem, scenes to ADragonSceneDirector,
 * markers to UDragonMarkerSubsystem, prompts to UDragonPromptBus (Story priority), flags / regard /
 * hoard / discoveries / sky to UDragonWorldStateSubsystem, checkpoints to UDragonSaveSubsystem,
 * objective and toasts to the director's view-models.
 */
class DRAGONFLIGHT_API FDragonStoryActionSink final : public DragonCore::StoryActions
{
public:
	void SetOwner(UDragonStoryDirector* InOwner) { Owner = InOwner; }
	void SetWorld(UWorld* InWorld) { World = InWorld; }

	virtual void Say(const std::string& LineId) override;
	virtual void PlayScene(const std::string& SceneId) override;
	virtual void SetMarker(const std::string& Id, const DragonCore::Vec3& AtM, double RadiusM, const std::string& LabelKey, bool bPrecise) override;
	virtual void RemoveMarker(const std::string& Id) override;
	virtual void SetFlag(const std::string& Name, int Value) override;
	virtual void AddFlag(const std::string& Name, int Delta) override;
	virtual void AddRegard(const std::string& PlaceId, double Delta) override;
	virtual void SetSky(const DragonCore::SkySpec& Sky) override;
	virtual void UnlockWeather() override;
	virtual void Toast(const std::string& Kind, const std::string& TextKey) override;
	virtual void Journal(const std::string& Id) override;
	virtual void Hoard(const std::string& Id) override;
	virtual void Discover(const std::string& Id) override;
	virtual void Checkpoint(const std::string& Reason) override;
	virtual void Teleport(const DragonCore::Vec3& AtM, double YawDeg, bool bGround, double AglM) override;
	virtual void ShowObjective(const DragonCore::ObjectiveView& View) override;
	virtual void ShowPrompt(const DragonCore::PromptView& View) override;
	virtual void ApplyCalendar(const DragonCore::Calendar::ChapterDate& Date) override;
	virtual void ChapterEnded(const std::string& ChapterId, const std::string& EndingId) override;
	virtual void Trace(const std::string& Line) override;
	/** M5: beacon, chartInk, rest, music, cast, uncast, deed, sketch, needs, perch (IMPL_M5 §3.2). */
	virtual void Perform(const DragonCore::Action& A) override;

private:
	UDragonStoryDirector* Owner = nullptr;
	TWeakObjectPtr<UWorld> World;

	// P5 private additions
	/** The bound world, or the game instance's world when none is bound yet (a resume during ApplySave). */
	UWorld* SinkWorld() const;
	UDragonWorldStateSubsystem* GetWorldState() const;
};

/**
 * The data-driven chapter and beat runner (ROADMAP M1B; SYS_Tech §6). A game-instance subsystem:
 * it survives map loads, and re-binds to each new world in OnWorldStarted. The beat machine itself
 * is DragonCore::StoryRunner (UE-free, tested in Tests/Core); this class loads Data/Story, feeds the
 * runner a tick, and owns the two adapters above.
 *
 * Inactive in free flight and in unattended runs (-AutoShot/-Bench): it does nothing unless a
 * chapter is started (-Story=, DF.StoryStart, a save with an active story, the automation test).
 *
 * Data dir: Data/Story under the project when story.json is there (editor and -game runs on the
 * mini, which mini.sh syncs), else Content/StoryData (the builder's staged copy in a package).
 *
 * Console (non-Shipping): DF.StoryStart <chapter>, DF.StoryStop, DF.StoryReload, DF.StoryAutoplay
 * [0|1], DF.StorySkip, DF.StoryJump <beat>, DF.StoryState. Command line: -Story=<chapter>,
 * -StoryAutoplay, -StoryTrace, -StoryAutoplayQuit (exit after the autoplay result is logged).
 *
 * Autoplay (DF.StoryAutoplay, -StoryAutoplay, DragonFlight.Story): each tick the runner's
 * AutoplayGoal is carried out for real: the dragon is teleported (ADragonPawn::PhotoGround /
 * PhotoPose + PhotoSpeed) and interact is held, scenes are skipped after 1 s. At the end it logs
 *   [Story] AUTOPLAY PASS chapter=ch00_test beats=11 ending=end_test s=74.2
 * or AUTOPLAY FAIL with the beat it stalled on (no progress for 90 s of beat time).
 */
UCLASS()
class DRAGONFLIGHT_API UDragonStoryDirector : public UGameInstanceSubsystem, public FTickableGameObject
{
	GENERATED_BODY()

public:
	static UDragonStoryDirector* Get(const UObject* WorldContext);
	static FString DataDir();

	/** Hands the adapters their owner (WorldAdapter.SetOwner(this), ActionSink.SetOwner(this)), reads the command line. */
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;

	// --- data ------------------------------------------------------------------------------------
	/**
	 * (Re)loads story.json, its chapters, endings, the dialogue files for the current language and
	 * every scene. Hands the calendar to UDragonWorldStateSubsystem. False with every error logged
	 * (and returned joined in OutErrors) when anything is wrong; the previous data is kept then.
	 */
	bool LoadAll(FString* OutErrors = nullptr);
	bool IsLoaded() const { return bLoaded; }
	const DragonCore::StoryData& GetData() const { return Data; }
	const DragonCore::DialogueTable& GetDialogue() const { return Dialogue; }
	const DragonCore::SceneData* FindScene(FName SceneId) const;
	/** "en" until a language setting exists (M1C). */
	FString GetLanguage() const { return Language; }
	/**
	 * Text for a key or literal: "@key" -> dialogue strings -> FDragonStrings (DragonUI.csv) ->
	 * "[key]" (logged once). Anything without '@' is returned as literal text. "{dir}" in the
	 * text is replaced by Arg's "dir.<arg>" string when Arg is given.
	 */
	FText ResolveText(const FString& KeyOrText, const FString& Arg = FString()) const;
	FText ResolveText(const std::string& KeyOrText, const std::string& Arg = std::string()) const;

	// --- running ---------------------------------------------------------------------------------
	/** From UDragonGameInstance::OnWorldStarted: binds World; starts the pending chapter, if any. */
	void OnWorldStarted(UWorld* World);
	/** Loads data if needed, enters Saga mode if not in it, and starts the chapter. */
	bool StartChapter(FName ChapterId);
	/**
	 * From UDragonSaveSubsystem::ApplySave: resumes the saved beat. A save with no running chapter
	 * stops the story and adopts the saved history (said, choices, journal, an ending), so the next
	 * save writes it back rather than what this session held before.
	 */
	bool RestoreFromSave(const DragonCore::Save::StoryStateData& Saved);
	/** The Story blob's data now. */
	DragonCore::Save::StoryStateData CaptureData() const;
	void StopStory();

	EDragonStoryState GetState() const;
	bool IsRunning() const { return Runner.IsRunning(); }
	bool IsComplete() const { return Runner.IsComplete(); }
	FName GetChapterId() const;
	FName GetBeatId() const;
	FName GetEndingId() const;
	/** The current beat forbids saving, or a beat change is mid-way, or a scene plays. */
	bool IsSaveBlocked(FString* OutWhy = nullptr) const;
	/** M5: a story Listen beat or a scene has the village's voices: perch-and-listen's ambient pool keeps quiet. */
	bool WantsQuietAmbient() const;
	/** M5: the Saga and Lore pages: what the saga has written, in order (journal ids "j.*" and "lore.*"), and deeds. */
	void GetJournal(TArray<FString>& OutSaga, TArray<FString>& OutLore) const;

	// --- view-models (the HUD reads these) -------------------------------------------------------
	const FDragonObjective& GetObjective() const { return Objective; }
	const TArray<FDragonToast>& GetToasts() const { return Toasts; }
	/** M6a: a toast from a system (the hunt's doctrines), same queue and look as the story's. */
	void PushToast(FName Kind, const FText& Line1, const FText& Line2) { AddToast(Kind, Line1, Line2); }

	// --- notifications ---------------------------------------------------------------------------
	/** UDragonDialogueSubsystem: a line finished (its full time on screen, or its voice). */
	void NotifyLineFinished(FName LineId);
	/** ADragonSceneDirector: a scene finished or was skipped. */
	void NotifySceneFinished(FName SceneId);

	// --- debug and tests -------------------------------------------------------------------------
	void SetAutoplay(bool bOn);
	bool IsAutoplay() const { return bAutoplay; }
	/** Reloads the JSON and, if a chapter is running, re-enters the current beat (DF.StoryReload). */
	bool Reload();
	bool JumpToBeat(FName BeatId);
	void SkipBeat();
	/** "chapter=ch00_test beat=b03_recon t=12.3 hint=1 phase=active" for F8 reports and DF.StoryState. */
	FString DescribeForReport() const;
	/**
	 * The ui_saga / ui_lore / ui_hoard shots (not Shipping): fills the saga as if the Prologue to Chapter II had been
	 * played (the journal and lore entries, two deed-post carvings, the keepsakes), without running a chapter.
	 */
	void DebugFillSaga();
	/** Autoplay's verdict once the chapter ends or stalls: 1 pass, -1 fail, 0 still running. */
	int32 GetAutoplayResult() const { return AutoplayResult; }
	FString GetAutoplayReport() const { return AutoplayReport; }

	/** Multicast after every beat entry (chapter, beat): the photo director, the HUD tracker animation. */
	DECLARE_MULTICAST_DELEGATE_TwoParams(FOnBeatEntered, FName /*Chapter*/, FName /*Beat*/);
	FOnBeatEntered OnBeatEntered;

	// FTickableGameObject: game time, not while paused
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;
	virtual ETickableTickType GetTickableTickType() const override { return ETickableTickType::Conditional; }
	virtual bool IsTickable() const override;
	virtual bool IsTickableWhenPaused() const override { return false; }
	virtual UWorld* GetTickableGameObjectWorld() const override;

	UWorld* GetBoundWorld() const { return BoundWorld.Get(); }

private:
	friend class FDragonStoryWorld;
	friend class FDragonStoryActionSink;

	void TickAutoplay(float DeltaTime);
	void FinishAutoplay(bool bPass, const FString& Why);

	DragonCore::StoryData Data;
	DragonCore::DialogueTable Dialogue;
	TMap<FName, DragonCore::SceneData> Scenes;
	DragonCore::StoryRunner Runner;
	FDragonStoryWorld WorldAdapter;
	FDragonStoryActionSink ActionSink;
	TWeakObjectPtr<UWorld> BoundWorld;

	FDragonObjective Objective;
	TArray<FDragonToast> Toasts;
	FString Language = TEXT("en");
	bool bLoaded = false;
	bool bAutoplay = false;
	int32 AutoplayResult = 0;
	FString AutoplayReport;
	double AutoplayStartedAt = 0.0;
	mutable TSet<FString> MissingKeysLogged;

	// Implementers (package P5) may add private members and helpers.

	/** BoundWorld when valid, else the game instance's game world (a resume can come before OnWorldStarted). */
	UWorld* ResolveWorld() const;
	/** Points both adapters at World and remembers it. */
	void BindWorld(UWorld* World);
	/** After every runner call: broadcasts OnBeatEntered when the runner entered a beat. */
	void NoteBeat();
	/** The runner's objective (keys) -> the HUD's view-model (resolved text). */
	void ApplyObjective(const DragonCore::ObjectiveView& View);
	/** Adds a toast, or bumps the count of an identical one still showing. */
	void AddToast(FName Kind, const FText& Line1, const FText& Line2);
	void TickToasts(float DeltaTime);
	void OnChapterEnded(const std::string& ChapterId, const std::string& EndingId);
	/** Removes every marker the story set in the bound world. */
	void ClearStoryMarkers();
	/** A display line for an id: a dialogue string "@id", else FDragonIds' name, else the id itself. */
	FText ResolveIdText(const std::string& Id) const;
	/** Ground (or sea, whichever is higher) height in metres under a point in metres. */
	static double GroundZM(const UObject* WorldContext, double XM, double YM);
	ADragonPawn* GetPawn() const;
	/** Gives the keys back to the player (autoplay off). */
	void ReleasePawnScript();

	TWeakObjectPtr<UWorld> MarkersWorld;   // the world the runner last (re)entered its beat in
	FName LastBeatSeen;
	int32 LastBeatsEntered = -1;
	int32 CheckpointsRequested = 0;
	double AutoplayElapsedS = 0.0;         // game seconds since autoplay began (the 600 s limit, "s=")
	float AutoplaySceneS = 0.f;            // how long the current scene has played under autoplay
	float AutoplayTeleportCooldown = 0.f;
	double AutoplayChapterS = 0.0;         // M5: the run limit is per chapter (a saga autoplays three)
	float AutoplayOffPerchS = 0.f;         // M5: a perch beat with him off the perch this long re-runs the assist
	FName AutoplayChapter;
	bool bAutoplayQuit = false;            // -StoryAutoplayQuit
	bool bScriptOn = false;                // autoplay holds the pawn's scripted input
};
