#include "DragonHuntVerify.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonHuntSubsystem.h"
#include "DragonPawn.h"
#include "DragonRestraintComponent.h"
#include "DragonSense.h"
#include "DragonSettlementDirector.h"
#include "Core/DragonScentCore.h"
#include "Core/DragonStickWallCore.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"

// The M6a hunt shots (IMPL_M6 §8): the hounds close and running, the Ch III set piece in the bracken, Lantern Season's
// fire-baskets, sense mode's ribbons and fans, the measuring camp at Lundr. Planned with the hunt gallery (DragonHuntShots
// calls in here) and named so -AutoShotOnly=hunt_hounds, story_ch03, hunt_doctrine, hunt_sense, hunt_lundr pick them.
// Each stages the pack and the camp exactly, then freezes the hunt (the pack holds its places; legs and jaws still move).

namespace
{
	namespace Sc = DragonCore::Hunt::Scent;

	const FName M6HoundsClose(TEXT("m6_hounds_close"));
	const FName M6HoundsTrack(TEXT("m6_hounds_track"));
	const FName M6Bracken(TEXT("m6_bracken"));
	const FName M6Lanterns(TEXT("m6_lanterns"));
	const FName M6Sense(TEXT("m6_sense"));
	const FName M6Camp(TEXT("m6_camp"));

	struct FM6State { FName Stage; bool bStaged = false; bool bFrozen = false; FVector AnchorM = FVector::ZeroVector; float AnchorYaw = 0.f; };
	FM6State GM6;

	ADragonPawn* M6_Pawn(UWorld* W)
	{
		APlayerController* PC = W ? W->GetFirstPlayerController() : nullptr;
		return PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
	}
	FVector M6_Ground(const FHuntTerrain& T, double X, double Y) { return FVector(X, Y, FMath::Max(T.HeightAt(X, Y), 0.0)); }
	FRotator M6_Look(const FVector& From, const FVector& To) { return (To - From).Rotation(); }
	void M6_Park(UDragonHuntSubsystem* Hunt, ADragonPawn* Pawn, const FVector& CampM)
	{
		if (!Pawn) return;
		Pawn->PhotoPose(M6_Ground(Hunt->GetTerrain(), CampM.X, CampM.Y - 3000.0) + FVector(0.0, 0.0, 400.0), 90.f);
		Pawn->PhotoSpeed(0.f);
	}
}

bool DragonHuntShotsM6::IsM6(FName Stage)
{
	return Stage == M6HoundsClose || Stage == M6HoundsTrack || Stage == M6Bracken || Stage == M6Lanterns || Stage == M6Sense || Stage == M6Camp;
}

void DragonHuntShotsM6::Plan(UWorld* World, TArray<FDragonHuntShotSpec>& Out)
{
	UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World);
	if (!Hunt || Hunt->GetWorldDef().Camps.Num() == 0) return;
	const FHuntCampDef& C = Hunt->GetWorldDef().Camps[0];
	const FHuntTerrain& T = Hunt->GetTerrain();
	auto Add = [&Out](const TCHAR* Name, FName Stage, float Hours, float Settle) -> FDragonHuntShotSpec&
	{
		FDragonHuntShotSpec& S = Out.AddDefaulted_GetRef();
		S.Name = Name; S.StageId = Stage; S.Hours = Hours; S.Weather = 1; S.SettleS = Settle;
		return S;
	};
	{
		// Three elkhounds trotting toward the camera across the clearing, noses down on his line; 7 m off, eye height.
		FDragonHuntShotSpec& S = Add(TEXT("hunt_hounds_close"), M6HoundsClose, 10.5f, 3.f);
		const FVector Lead = M6_Ground(T, C.CentreM.X + 6.0, C.CentreM.Y + 18.0);
		S.CamM = Lead + FVector(-6.5, -2.5, 1.0);
		S.CamRot = M6_Look(S.CamM, Lead + FVector(1.0, 1.0, 0.35));
		S.CamFov = 30.f;
		S.PoseSpeed = -1.f;
	}
	{
		// Running his line down the south lane into the pines, Gauti jogging after them; side-on from the lane's edge.
		FDragonHuntShotSpec& S = Add(TEXT("hunt_hounds_track"), M6HoundsTrack, 10.5f, 3.f);
		const FVector Mid = M6_Ground(T, 4209.0, 7232.0);
		S.CamM = Mid + FVector(14.0, 6.0, 4.0);
		S.CamRot = M6_Look(S.CamM, Mid + FVector(0.0, 0.0, 0.4));
		S.CamFov = 45.f;
		S.PoseSpeed = -1.f;
	}
	{
		// Ch III's set piece in the white night: flat in the bracken beside the south lane in the wood, two hounds giving tongue
		// down the lane, Þoka stopped 11 m off looking straight at him, Gauti beyond with the horn to his mouth.
		FDragonHuntShotSpec& S = Add(TEXT("story_ch03_hounds_bracken"), M6Bracken, 21.4f, 4.f);
		const FVector D = M6_Ground(T, 4213.0, 7180.0);
		S.PoseM = D;
		S.PoseYawDeg = 276.f;   // toward the camp, up the south lane
		S.CamM = D + FVector(4.0, 9.5, 3.0);
		S.CamRot = M6_Look(S.CamM, D + FVector(1.2, -14.0, 0.4));
		S.CamFov = 52.f;
		S.PoseSpeed = -1.f;
	}
	{
		// Lantern Season has come: fire-baskets on chains round the camp at dusk, a torch in every hand.
		FDragonHuntShotSpec& S = Add(TEXT("hunt_doctrine_lanterns"), M6Lanterns, 21.7f, 14.f);
		const FVector Fire = M6_Ground(T, C.CentreM.X, C.CentreM.Y);
		S.CamM = Fire + FVector(40.0, 30.0, 16.0);
		S.CamRot = M6_Look(S.CamM, Fire + FVector(-4.0, -4.0, 1.0));
		S.CamFov = 55.f;
		S.PoseSpeed = -1.f;
	}
	{
		// Sense mode at the clearing's east edge: his own line behind him down the lane (ochre), the hounds coming on
		// it (madder), the camp's people (woad) and the watch's fans on the ground; the chase camera.
		FDragonHuntShotSpec& S = Add(TEXT("hunt_sense_scent"), M6Sense, 19.2f, 6.f);
		S.bChase = true; S.bPoseGround = true; S.bPanel = true;
		S.PoseM = M6_Ground(T, 4286.0, 6969.0);
		S.PoseYawDeg = 5.f;   // facing back along his own line (east): the ribbon runs away from him to the hounds
		S.PoseSpeed = 0.f;
	}
	{
		// The measuring camp: the clay casts of his own feet on a plank table, the cord coiled by them, the gear he
		// can read, Kolbeinn at the table, Gauti and the dogs at the kennel beyond.
		FDragonHuntShotSpec& S = Add(TEXT("hunt_lundr_camp"), M6Camp, 9.6f, 4.f);
		const FVector Table = M6_Ground(T, 4256.0, 6996.0);
		S.CamM = Table + FVector(4.5, -7.5, 2.4);
		S.CamRot = M6_Look(S.CamM, Table + FVector(-1.0, 1.5, 0.7));
		S.CamFov = 58.f;
		S.PoseSpeed = -1.f;
	}
}

bool DragonHuntShotsM6::Stage(UWorld* World, const FDragonHuntShotSpec& Spec)
{
	if (!IsM6(Spec.StageId)) return false;
	GM6 = FM6State();
	GM6.Stage = Spec.StageId;
	UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World);
	ADragonPawn* Pawn = M6_Pawn(World);
	if (!Hunt || Hunt->GetWorldDef().Camps.Num() == 0) return true;
	const FHuntCampDef& C = Hunt->GetWorldDef().Camps[0];
	const FHuntTerrain& T = Hunt->GetTerrain();
	Hunt->SetFrozen(false);
	Hunt->ResetCamp();
	if (Pawn && Pawn->GetRestraint()) Pawn->GetRestraint()->ClearAll();
	UE_LOG(LogDragon, Display, TEXT("[HuntShots] stage %s (%s)"), *Spec.Name, *Spec.StageId.ToString());
	const uint8 Track = (uint8)Sc::Mode::Track, Bay = (uint8)Sc::Mode::Bay, Heel = (uint8)Sc::Mode::Heel;

	if (Spec.StageId == M6HoundsClose)
	{
		M6_Park(Hunt, Pawn, C.CentreM);
		const FVector L(C.CentreM.X + 6.0, C.CentreM.Y + 18.0, 0.0);
		// they come toward the camera (north-west): yaw of (-6.5, -2.5)
		const float Yaw = FMath::Atan2(-2.5f, -6.5f);
		Hunt->StagePack({ L, L + FVector(2.6, 2.2, 0.0), L + FVector(3.8, -1.6, 0.0) }, { Track, Track, Track }, L + FVector(15.0, 6.0, 0.0), Yaw, 3.6f);
		Hunt->SetFrozen(true);
	}
	else if (Spec.StageId == M6HoundsTrack)
	{
		M6_Park(Hunt, Pawn, C.CentreM);
		// down the south lane into the wood (+Y), galloping
		Hunt->StagePack({ FVector(4209.0, 7238.0, 0.0), FVector(4211.5, 7230.0, 0.0), FVector(4206.5, 7225.0, 0.0) }, { Track, Track, Track },
			FVector(4212.0, 7212.0, 0.0), UE_HALF_PI - 0.08f, 9.0f);
		Hunt->SetFrozen(true);
	}
	else if (Spec.StageId == M6Bracken)
	{
		const FVector D = Spec.PoseM;
		if (Pawn) Pawn->PhotoGround(D, Spec.PoseYawDeg);
		GM6.AnchorM = D;
		GM6.AnchorYaw = Spec.PoseYawDeg;
		Hunt->StoryCommand(TEXT("thoka"));
		Hunt->SetFrozen(true);
	}
	else if (Spec.StageId == M6Lanterns)
	{
		M6_Park(Hunt, Pawn, C.CentreM);
		Hunt->DebugArriveDoctrine(DragonCore::Hunt::Wall::Doctrine::LanternSeason);
		Hunt->KennelPack(Hunt->GetKennelM());
		// live a moment: the camp's 1 Hz upkeep lights the baskets and hands out the torches
	}
	else if (Spec.StageId == M6Sense)
	{
		// his line: from the lane's far end to where he stands, 14 minutes old at the start
		TArray<FVector> Line;
		const FVector A(4470.0, 6994.0, 0.0), B = Spec.PoseM;
		const int32 N = FMath::CeilToInt32(FVector::Dist2D(A, B) / Sc::LayStepM);
		for (int32 i = 0; i <= N; ++i) Line.Add(FMath::Lerp(A, B, (double)i / N) + FVector(0.0, 2.0 * FMath::Sin(i * 0.31), 0.0));
		Hunt->DebugLayTrail(Line, 14.f);
		Hunt->StagePack({ FVector(4326.0, 6975.0, 0.0), FVector(4333.0, 6978.0, 0.0), FVector(4338.0, 6972.5, 0.0) }, { Track, Track, Track },
			FVector(4362.0, 6979.0, 0.0), PI, 6.f);
		if (UDragonSenseSubsystem* Se = UDragonSenseSubsystem::Get(World)) Se->SetForced(true);
		// the camp runs a few seconds (their trails), then freezes in Hold
	}
	else if (Spec.StageId == M6Camp)
	{
		M6_Park(Hunt, Pawn, C.CentreM);
		Hunt->KennelPack(Hunt->GetKennelM());
		if (UDragonSettlementDirector* SDir = UDragonSettlementDirector::Get(World))
			SDir->Cast(FName(TEXT("npc_kolbeinn")), M6_Ground(T, 4255.5, 6998.4), 270.f, FName(TEXT("work")), FName(TEXT("tiund_lagleader")));
		Hunt->SetFrozen(true);
	}
	return true;
}

bool DragonHuntShotsM6::Hold(UWorld* World, const FDragonHuntShotSpec& Spec, float SinceS)
{
	if (!IsM6(Spec.StageId) || Spec.StageId != GM6.Stage) return IsM6(Spec.StageId);
	UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World);
	ADragonPawn* Pawn = M6_Pawn(World);
	if (!Hunt) return true;
	if (Spec.StageId == M6Bracken && Pawn)
	{
		// flat in the ferns (the stalk's crouch), held where he was posed
		Pawn->EditScript().bCrouch = true;
		if (FVector::Dist2D(Pawn->GetPosM(), GM6.AnchorM) > 0.5) Pawn->PhotoGround(GM6.AnchorM, GM6.AnchorYaw);
	}
	if (Spec.StageId == M6Lanterns && !GM6.bFrozen && SinceS >= 2.2f) { Hunt->SetFrozen(true); GM6.bFrozen = true; }
	if (Spec.StageId == M6Sense)
	{
		if (Pawn) Pawn->EditScript().bCrouch = true;
		if (!GM6.bFrozen && SinceS >= 4.0f) { Hunt->SetFrozen(true); GM6.bFrozen = true; }
	}
	return true;
}

void DragonHuntShotsM6::Finish(UWorld* World)
{
	if (GM6.Stage.IsNone()) return;
	if (UDragonSenseSubsystem* Se = UDragonSenseSubsystem::Get(World)) Se->SetForced(false);
	if (UDragonSettlementDirector* SDir = UDragonSettlementDirector::Get(World)) SDir->Uncast(FName(TEXT("npc_kolbeinn")));
	if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World)) Hunt->KennelPack(FVector::ZeroVector, true);
	if (ADragonPawn* Pawn = M6_Pawn(World)) Pawn->EditScript().bCrouch = false;
	GM6 = FM6State();
}
