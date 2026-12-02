#pragma once

#include "CoreMinimal.h"
#include "UI/DragonUITypes.h"

class UWorld;
class APlayerController;
class ADragonPawn;

/**
 * Fills FUiHudFrame once per frame on the game thread (UDragonUISubsystem::Tick, before Slate
 * paints), from the systems that already exist. The HUD modules read only the frame.
 *
 *   ADragonPawn             speed, mode, altitude, AGL, charges (+ recharge), aiming, grounded,
 *                           swimming, approach, compass, knife charge as stamina, health -> vigour
 *   UDragonWorldSubsystem   nearest island (via FDragonIds::IslandAt: display names from Places.csv,
 *                           never World.json names), distance, "over"
 *   UDragonWorldStateSubsystem  day, discovered set (first-visit banners), Regard tier -> the tell
 *   ADragonSky              hours, weather, wind
 *   UDragonStoryDirector    objective (+ distance/bearing/height from the pawn), story toasts
 *   UDragonMarkerSubsystem  markers -> projected with ULocalPlayer::GetProjectionData (pinned to the
 *                           safe box off-screen; occlusion by a 12-step HeightAt ray-march, at most
 *                           once per 0.2 s per marker, never SolidAtM)
 *   UDragonPromptBus        primary + secondary (copies)
 *   UDragonDialogueSubsystem visible lines, speaker card; off-screen side from the source position
 *   ADragonSceneDirector    letterbox, fade, skip prompt and hold
 *   UDragonSaveSubsystem    the saving knot
 *   DragonReport::Notice    the notice line
 *
 * Under -UiFake the subsystem calls FDragonUIFake::FillHud after Build.
 * Builder state (last island, visit times, ghost bar, readouts' smoothing inputs) lives here, so
 * the frame is a pure snapshot.
 */
class DRAGONFLIGHT_API FDragonHudModelBuilder
{
public:
	void Reset();
	/** ViewSize: the HUD layer's local size (1080-reference units). */
	void Build(UWorld* World, const FVector2D& ViewSize, double RealTime, float RealDt, FUiHudFrame& Out);

	/** Projects a point in metres to local HUD units; false when it cannot be projected. bBehind when behind the camera. */
	static bool ProjectM(APlayerController* PC, const FVector& PosM, const FVector2D& ViewSize, FVector2D& OutLocal, bool& bOutBehind);

private:
	void BuildFlight(ADragonPawn* Pawn, float RealDt, FUiFlightView& Out);
	void BuildRegion(UWorld* World, ADragonPawn* Pawn, double RealTime, FUiRegionView& Out);
	void BuildObjective(UWorld* World, ADragonPawn* Pawn, FUiObjectiveView& Out);
	void BuildMarkers(UWorld* World, APlayerController* PC, ADragonPawn* Pawn, const FVector2D& ViewSize, double RealTime, TArray<FUiMarkerView>& Out);
	void BuildToasts(UWorld* World, TArray<FUiToastView>& Out);
	void BuildSubtitles(UWorld* World, APlayerController* PC, const FVector2D& ViewSize, FUiSubtitleView& Out);

	FName LastIsland;
	TMap<FName, double> LastVisitAt;        // real seconds, for the 10-minute repeat-banner rule
	uint32 ArrivalSerial = 0;
	FString LastMode;
	float GhostVigour = 1.f;
	float GhostHold = 0.f;
	float LastShots = 6.f;
	double ShotRechargeStart = -1.0;
	uint32 PromptSerial = 0;
	FString LastPromptKey;
	TMap<FName, double> OcclusionCheckedAt;
	TMap<FName, bool> OcclusionCache;
	TMap<uint32, uint32> ToastIds;          // hash(kind, line1) -> stable id
	uint32 NextToastId = 1000;

	// --- P4 private additions ---------------------------------------------------------------------
	void BuildTutorial(UWorld* World, APlayerController* PC, float RealDt);
	void BuildCondition(ADragonPawn* Pawn, float RealDt, FUiConditionView& Out);

	TWeakObjectPtr<UWorld> LastWorld;
	FText LastModeText;
	FName LastPromptSource;
	float LastVigour = 1.f;
	float LastFed01 = -1.f;
	float FedShowLeft = 0.f;                // M4: the Fed glyph stays this long after a catch
	float MendingLeft = 0.f;                // "mending" shows while vigour rose within the last 0.5 s
	TArray<const FDragonMarker*> NearestScratch;
	TArray<uint32> SeenToastKeys;
	double OcclusionPruneAt = 0.0;
	FString LastNotice;
	FText LastNoticeText;
	bool bLastArrivalFirst = false;
	FName LastTellIsland;
	int32 LastTellTier = -1;
	FText LastTellText;
	// The first-flights Tutorial prompt ("[Esc] Journey  [Tab] Chart  [F1] Controls"), IMPL_M1C §7.3.
	bool bFlightCounted = false;
	bool bTutorial = false;
	float TutorialLeftS = 0.f;
	FText TutorialText;
	uint32 TutorialTextKey = MAX_uint32;
};
