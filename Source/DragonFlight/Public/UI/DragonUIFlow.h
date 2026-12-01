#pragma once

#include "CoreMinimal.h"
#include "UI/DragonUITypes.h"
#include "UI/DragonUISettings.h"

class UDragonUISubsystem;
class UWorld;

/** New Saga's four steps (SYS_UI §3.4). */
struct DRAGONFLIGHT_API FDragonNewSagaChoices
{
	EDragonDifficulty Difficulty = EDragonDifficulty::Watchful;
	float Custom[4] = { 1.f, 1.f, 1.f, 1.f };   // sight, aim, grip, pursuit
	EDragonGuidance Guidance = EDragonGuidance::Marked;
	EDragonHudMode HudMode = EDragonHudMode::Contextual;
	/** 1-3; 0 = the first free saga (Begin asks for one to overwrite when all are used). */
	int32 Saga = 0;
};

/**
 * What the front-end and hub buttons DO (SYS_UI §2, §3, §4.1). Every transition that moves the
 * dragon or changes the game runs under a veil (UDragonUISubsystem::RunVeil). There is one map:
 * nothing here travels between levels; saves load IN PLACE (UDragonSaveSubsystem::ApplySave).
 *
 * Start-up (Begin):
 *   ShouldShowTitle() false (any of -AutoShot, -Bench, -Story=, -Saga=, -LoadSave=, -LoadDump=,
 *   -SkipTitle, -UiNavTest is handled by the nav test itself) -> fly at once: the stack stays None,
 *   so unattended runs are untouched.
 *   Otherwise: the in-game Boot screen (the MoviePlayer veil's twin) until IsWorldSettled, then
 *   StageTitleWorld and Title.
 *
 * Title world (StageTitleWorld): the sky at 19.6 h, Fair, wind 4 m/s (or, with a save, the save's
 * island and hour); the pawn on its scripted orbit (1,100 m radius, 140 m AGL, 18° bank, a 6 s
 * water skim every lap) beside the home settlement; ADragonTitleCamera owns the view. Nothing is
 * saved and the story does not run while the title is up.
 */
struct DRAGONFLIGHT_API FDragonUIFlow
{
	static bool ShouldShowTitle();
	/** From UDragonUISubsystem::OnWorldStarted. */
	static void Begin(UDragonUISubsystem& UI);

	// --- front end ------------------------------------------------------------------------------
	/** Continue: the latest slot of Saga (0 = the most recent saga). */
	static void Continue(UDragonUISubsystem& UI, int32 Saga = 0);
	static void LoadSlot(UDragonUISubsystem& UI, const FString& Slot);
	/** Fresh saga: settings from the choices, BeginSaga(bFresh), the story's start chapter, veil, fly. */
	static void NewSaga(UDragonUISubsystem& UI, const FDragonNewSagaChoices& Choices);
	/** Replay a chapter in the current saga (choices in replays do not change the saga; SYS_UI §3.6). */
	static void ReplayChapter(UDragonUISubsystem& UI, FName ChapterId);
	/** Free flight from the default spawn (today's game). */
	static void OpenSkies(UDragonUISubsystem& UI);

	// --- hub ------------------------------------------------------------------------------------
	/** A "quit" save when allowed, the title world staged under a veil, the title shown. */
	static void QuitToTitle(UDragonUISubsystem& UI);
	static void QuitToDesktop(UDragonUISubsystem& UI);
	/** Loads the newest checkpoint (auto) slot of the active saga. */
	static void RestartFromCheckpoint(UDragonUISubsystem& UI);
	/** A manual save into slot Index (0-4). False (OutWhyNot) when saving is blocked. */
	static bool SaveManual(UDragonUISubsystem& UI, int32 Index, const FString& Label, FText* OutWhyNot = nullptr);

	// --- title world ----------------------------------------------------------------------------
	static void StageTitleWorld(UWorld* World);
	static void LeaveTitleWorld(UWorld* World);
	static bool IsTitleWorldStaged();

	// --- helpers --------------------------------------------------------------------------------
	/**
	 * Boot/veil readiness: every ADragonScatter idle, fewer than 50 shader jobs (editor builds),
	 * at least MinSeconds since Since. The same tests ADragonPhotoDirector waits on.
	 */
	static bool IsWorldSettled(UWorld* World, double SinceSeconds, float MinSeconds);
	/** F2-F5, the Weather page: non-Shipping and not in Saga mode (ROADMAP C34). */
	static bool AreDevKeysAllowed(const UObject* WorldContext);
	/** The quit modals' "Last saved 4 min ago" (empty in free flight). */
	static FText LastSavedLine(const UObject* WorldContext);
	/**
	 * Whether the Slots screen may rename or delete a save file. False under -NoSave, while a dump
	 * is replayed, in an unattended run and under -UiFake (whose rows carry real slot names): the
	 * contracts in UDragonGameInstance are "never write saves" and "this machine's slots stay as
	 * they are", and a rename is a write.
	 */
	static bool AreSlotsWritable(const UObject* WorldContext);
	/**
	 * -UiFake shows sample sagas, slots and chapters whose names are real slot names: nothing that
	 * would load, begin, replay or overwrite a real saga may act on them. True (with a Deny and a
	 * toast) when the action must stop.
	 */
	static bool RefuseSampleData(UDragonUISubsystem& UI);
};
