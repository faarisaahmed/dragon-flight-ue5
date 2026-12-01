#pragma once

#include "CoreMinimal.h"
#include "Engine/GameInstance.h"
#include "DragonGameInstance.generated.h"

class UDragonSaveGame;

/** Free flight is today's game (no story, no saves). Saga is a story playthrough in one of three save sagas. */
UENUM(BlueprintType)
enum class EDragonPlayMode : uint8
{
	FreeFlight,
	Saga
};

/**
 * The game instance (Config/DefaultEngine.ini GameInstanceClass). It outlives map loads, so it
 * holds what must cross them: the save to apply when the next world starts, which saga is being
 * played, and the boot-ready flag (the MoviePlayer veil hook arrives in M1C).
 *
 * Command line (read in Init):
 *   -Saga=N                 play saga N (1..3; 9 is the test saga). Saga mode, saves on.
 *   -Story=<chapter>        start that chapter when the world starts (implies -Saga=1 if none given)
 *   -LoadSave=<slot>        apply that slot when the world starts ("saga1_auto0"; implies its saga)
 *   -LoadDump=<path>        apply a DF.SaveDump / F8 save.json file when the world starts
 *   -StoryAutoplay          autoplay the story (UDragonStoryDirector)
 *   -NoSave                 never write saves (reads still work)
 *
 * IsUnattendedRun(): under -AutoShot or -Bench WITHOUT any of the above, nothing in M1A/M1B may
 * touch the world (no calendar, no story, no saves): the AutoShot gallery must stay pixel-stable.
 */
UCLASS()
class DRAGONFLIGHT_API UDragonGameInstance : public UGameInstance
{
	GENERATED_BODY()

public:
	virtual void Init() override;
	/** Writes a "quit" save (synchronously) when a saga is active and saving is allowed. */
	virtual void Shutdown() override;

	/** The game instance as ours; nullptr in a world without one (editor preview, commandlet). */
	static UDragonGameInstance* Get(const UObject* WorldContext);

	/**
	 * ADragonGameMode::StartPlay calls this as its last line, once the sky, villages and pawn
	 * exist. In order: WorldState binds the sky (calendar if a chapter is set), the pending save is
	 * applied in place (UDragonSaveSubsystem::ApplyPending), the story director starts or resumes,
	 * and the boot-ready flag goes up. Safe to call for every world; a no-op in unattended runs.
	 */
	void OnWorldStarted(UWorld* World);
	bool IsBootReady() const { return bBootReady; }

	// --- mode and saga -----------------------------------------------------------------------
	EDragonPlayMode GetPlayMode() const { return Mode; }
	/** 0 in free flight; 1..3 (or the test saga, 9) in Saga mode. */
	int32 GetActiveSaga() const { return ActiveSaga; }
	/**
	 * Enters Saga mode on Saga (resets WorldState for a fresh saga when bFresh). Does not start a
	 * chapter: UDragonStoryDirector::StartChapter does that.
	 */
	void BeginSaga(int32 Saga, bool bFresh);
	/** Back to free flight: no saves, the calendar released (the sky's own declination returns). */
	void EndSaga();
	/** False under -NoSave, in an unattended run, with no saga, while a dump or a chapter replay plays. */
	bool IsSavingAllowed() const;
	/**
	 * Chapters ▸ Replay (SYS_UI §3.6: "story choices in replays do not change your Saga"): the
	 * chapter starts over the saga's latest save, which wipes the story history in memory, so
	 * nothing is saved while it plays (no checkpoint, calm autosave or quit save lands in the
	 * saga's slots). Applying a save, beginning a fresh saga or ending the saga ends it.
	 */
	void SetReplayingChapter(bool bOn);
	bool IsReplayingChapter() const { return bReplayingChapter; }
	/**
	 * A dump (F8 save.json, DF.SaveDump) was applied: its saga is entered so the report plays back
	 * as it was, but nothing is saved for the rest of the run, or the tester's state would land in
	 * this machine's own saga slots (checkpoints, the calm autosave, the quit save). Applying a real
	 * save or beginning a fresh saga ends it.
	 */
	void SetReplayingDump(bool bOn);
	bool IsReplayingDump() const { return bReplayingDump; }
	/** -NoSave: never write saves (reads still work). */
	bool IsNoSave() const { return bNoSave; }
	bool IsAutoplayRequested() const { return bAutoplay; }

	// --- what to do when the next world starts -----------------------------------------------
	void SetPendingSave(UDragonSaveGame* Save);
	UDragonSaveGame* GetPendingSave() const { return PendingSave; }
	void ClearPendingSave() { PendingSave = nullptr; }
	/**
	 * The pending save's dragon pose, for ADragonGameMode::SpawnDefaultPawnFor: position in METRES
	 * (UE axes) and yaw in degrees. False when there is no pending save or it has no pose.
	 */
	bool GetPendingPose(FVector& OutPosM, float& OutYawDeg, bool& bOutGrounded) const;
	/** A chapter to start when the next world starts (-Story=, or a New Saga in M1C). */
	void SetPendingChapter(FName ChapterId) { PendingChapter = ChapterId; }
	FName GetPendingChapter() const { return PendingChapter; }
	FName ConsumePendingChapter() { const FName C = PendingChapter; PendingChapter = NAME_None; return C; }

	/** -AutoShot or -Bench, with no -Story / -Saga / -LoadSave / -LoadDump. */
	static bool IsUnattendedRun();

private:
	UPROPERTY(Transient) TObjectPtr<UDragonSaveGame> PendingSave;
	EDragonPlayMode Mode = EDragonPlayMode::FreeFlight;
	int32 ActiveSaga = 0;
	FName PendingChapter;
	bool bAutoplay = false;
	bool bNoSave = false;
	bool bReplayingDump = false;
	bool bReplayingChapter = false;
	bool bBootReady = false;
};
