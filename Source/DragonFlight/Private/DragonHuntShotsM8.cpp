#include "DragonHuntVerify.h"
#include "DragonFlight.h"
#include "DragonActTwo.h"
#include "DragonFire.h"
#include "DragonFlock.h"
#include "DragonHuntProjectiles.h"
#include "DragonHuntSubsystem.h"
#include "DragonPawn.h"
#include "DragonRestraintComponent.h"
#include "DragonSky.h"
#include "DragonWorldSubsystem.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "HAL/PlatformTime.h"

// The M8a shots (IMPL_M8 §8): Fuglabjarg's face in the storm at surf height with the colonies bursting and a lightning
// reveal (story_ch06_cliff_storm), Kolbeinn falling from his parted rope (story_ch06_kolbeinn_rope), the heather fire on
// Mýrey with the dragon smothering its front (story_ch06_heather_fire), the fowlers braced on their ropes down the face
// (story_ch06_fowlers_ropes), a fowler's real net in flight off the face at him (story_ch06_fowl_net, IMPL_M8 §15). Planned with the hunt gallery (-AutoShotOnly=story_ch06...).

namespace
{
	const FName SStorm(TEXT("m8_storm")), SRope(TEXT("m8_rope")), SFire(TEXT("m8_fire")), SFowlers(TEXT("m8_fowlers")), SNet(TEXT("m8_fowlnet"));

	struct FM8State { FName Stage; FVector A = FVector::ZeroVector; float Yaw = 0.f; float T = 0.f; float NextStrike = 0.f; float Settle = 0.f; bool bNetHeld = false, bFowlersOn = false; double LastWall = 0.0; int32 Restarts = 0; };
	FM8State GS8;

	ADragonPawn* M8_Pawn(UWorld* W)
	{
		APlayerController* PC = W ? W->GetFirstPlayerController() : nullptr;
		return PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
	}
	FRotator M8_Look(const FVector& From, const FVector& To) { return (To - From).Rotation(); }
	FVector M8_Pt(UDragonActTwoSubsystem* A, const TCHAR* What) { FVector P = FVector::ZeroVector; if (A) A->GetPoint(FName(What), P); return P; }
	double M8_Ground(UWorld* W, double X, double Y)
	{
		const UDragonWorldSubsystem* WS = W && W->GetGameInstance() ? W->GetGameInstance()->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
		return WS ? FMath::Max(0.0, WS->HeightAt(X * 100.0, Y * 100.0) / 100.0) : 0.0;
	}
}

bool DragonHuntShotsM8::IsM8(FName S) { return S == SStorm || S == SRope || S == SFire || S == SFowlers || S == SNet; }

void DragonHuntShotsM8::Plan(UWorld* World, TArray<FDragonHuntShotSpec>& Out)
{
	UDragonActTwoSubsystem* A2 = UDragonActTwoSubsystem::Get(World);
	FVector Toki;
	if (!A2 || !A2->GetPoint(FName(TEXT("toki")), Toki)) return;
	auto Add = [&Out](const TCHAR* Name, FName Stage, float Hours, uint8 Weather, float Settle) -> FDragonHuntShotSpec&
	{
		FDragonHuntShotSpec& S = Out.AddDefaulted_GetRef();
		S.Name = Name; S.StageId = Stage; S.Hours = Hours; S.Weather = Weather; S.SettleS = Settle;
		S.PoseSpeed = -1.f;
		return S;
	};
	const FVector Kol = M8_Pt(A2, TEXT("kolbeinn"));
	{
		// the set piece: surf height along the face in the storm, the colonies off the ledges round him, a stroke lighting the wall.
		// From out over the swell south-east of him, looking north-west up the face past him into the bursting birds.
		FDragonHuntShotSpec& S = Add(TEXT("story_ch06_cliff_storm"), SStorm, 18.0f, 4, 5.f);
		// (camera found clear of the ragged face over the swell south-east of the colony stretch: Tools/WorldBake heights), aimed
		// at the second colony's face (its nests about (-4930, -17860)) with the dragon at surf height between
		// from the swell 250 m off the colony's wall, pitched up so the wall's top and the storm sky over it take the upper half:
		// the startled kittiwakes (45-240 m up) against the sky, the dragon low over the surf in the foreground
		const FVector Cam(-4880.0, -18110.0, 14.0), Face(-4905.0, -17862.0, 86.0);
		S.CamM = Cam;
		S.CamRot = M8_Look(S.CamM, Face);
		S.CamFov = 85.f;
	}
	{
		// Kolbeinn falling from his parted rope, the frayed end on the lip above, the dragon wheeling in over the surf
		FDragonHuntShotSpec& S = Add(TEXT("story_ch06_kolbeinn_rope"), SRope, 16.f, 3, 3.f);
		// 40 m out over the swell: the frayed end hanging off the lip (40 m up) and him 18 m under it, falling, both in frame
		S.CamM = Kol + FVector(39.0, -12.0, -4.0);
		S.CamRot = M8_Look(S.CamM, Kol + FVector(2.0, 0.0, -4.0));
		S.CamFov = 70.f;
	}
	{
		// Mýrey: the heather burning inland from the ledge on the wind, the smoke leaning toward the huts, the dragon low over the front
		FDragonHuntShotSpec& S = Add(TEXT("story_ch06_heather_fire"), SFire, 17.5f, 1, 4.f);
		const FVector L = M8_Pt(A2, TEXT("ledge"));
		const FVector In(-0.707, 0.707, 0.0), Side(0.707, 0.707, 0.0);
		// after its 70 s the fire burns on 8 cells centred about 93 m inland of the ledge (logged by the staging): from 60 m off
		// its flank, a little up, the front and the smoke leaning inland, the dragon low over it
		const FVector C = L + In * 93.0;
		S.CamM = C - In * 140.0 + Side * 25.0 + FVector(0.0, 0.0, 38.0);
		S.CamRot = M8_Look(S.CamM, C + FVector(0.0, 0.0, 6.0));
		S.CamFov = 60.f;
	}
	{
		// the fowlers braced down the face on their ropes, nets on poles, Tóki among them; from the sea a little below them
		FDragonHuntShotSpec& S = Add(TEXT("story_ch06_fowlers_ropes"), SFowlers, 14.5f, 2, 3.f);
		const FVector R2 = M8_Pt(A2, TEXT("rope1"));   // rope_2 (0-based 1)
		// 30 m out from Tóki on the one clear bearing (found over the heights), the other four ropes along the same wall
		S.CamM = Toki + FVector(29.7, -3.9, 6.0);
		S.CamRot = M8_Look(S.CamM, Toki + FVector(0.0, 2.0, 1.0));
		S.CamFov = 66.f;
	}
	{
		// a fowler's real net in flight: he hovers 36-38 m out from rope_4 and rope_5 (north of them), the nearest swings and casts;
		// the net is held the moment it has opened (Bloom 0.6) short of him. From over the swell 40 m out from the throw's middle, level
		// with the ropes. The fowlers go on the ropes on the dragon's clock (the stage waits for the scatter first).
		FDragonHuntShotSpec& S = Add(TEXT("story_ch06_fowl_net"), SNet, 14.5f, 2, 6.f);
		const FVector R4 = M8_Pt(A2, TEXT("rope3"));
		const FVector Mid = FMath::Lerp(R4, FVector(-4875.0, -17880.0, 150.0), 0.5);
		S.CamM = Mid + FVector(40.0, 12.0, 6.0);
		S.CamRot = M8_Look(S.CamM, Mid);
		S.CamFov = 62.f;
	}
}

bool DragonHuntShotsM8::Stage(UWorld* World, const FDragonHuntShotSpec& Spec)
{
	if (!IsM8(Spec.StageId)) return false;
	GS8 = FM8State();
	GS8.Stage = Spec.StageId;
	GS8.Settle = Spec.SettleS;
	UDragonActTwoSubsystem* A2 = UDragonActTwoSubsystem::Get(World);
	ADragonPawn* Pawn = M8_Pawn(World);
	if (!A2) return true;
	UE_LOG(LogDragon, Display, TEXT("[HuntShots] stage %s (%s)"), *Spec.Name, *Spec.StageId.ToString());
	const FVector Kol = M8_Pt(A2, TEXT("kolbeinn")), Toki = M8_Pt(A2, TEXT("toki"));
	if (Spec.StageId == SStorm)
	{
		A2->StoryCommand(TEXT("fowlers:on"));
		// at surf height a third of the way from the camera to the face, running north-west along it
		GS8.A = FMath::Lerp(FVector(-4880.0, -18110.0, 16.0), FVector(-4905.0, -17862.0, 16.0), 0.2) + FVector(8.0, 0.0, 0.0);
		GS8.Yaw = 120.f;
		if (Pawn) { Pawn->PhotoPose(GS8.A, GS8.Yaw); Pawn->PhotoSpeed(30.f); }
		if (ADragonFlocks* F = ADragonFlocks::Get(World))
		{
			F->SetForceActive(true);
			for (int32 i = 0; i < F->NumColonies(); ++i)
				if (F->GetColony(i).Isle == FName(TEXT("isle_fuglabjarg"))) F->StartleColony(i, GS8.A);
		}
		GS8.NextStrike = FMath::Max(0.5f, Spec.SettleS - 2.5f);
	}
	else if (Spec.StageId == SRope)
	{
		A2->StoryCommand(TEXT("fowlers:on"));
		A2->DebugHoldFall(22.f);
		GS8.A = Kol + FVector(21.0, 5.0, -10.0);
		GS8.Yaw = 200.f;
		if (Pawn) { Pawn->PhotoPose(GS8.A, GS8.Yaw); Pawn->PhotoSpeed(14.f); }
	}
	else if (Spec.StageId == SFire)
	{
		A2->StoryCommand(TEXT("myrey:brands"));
		if (ADragonHeatherFire* F = ADragonHeatherFire::Find(World))
		{
			F->DebugAdvance(70.f);
			F->LogBurning();
			F->SetFrozen(true);
		}
		const FVector L = M8_Pt(A2, TEXT("ledge"));
		const FVector In(-0.707, 0.707, 0.0);
		const FVector C = L + In * 93.0;
		const FVector Over = FMath::Lerp(C - In * 140.0 + FVector(0.707, 0.707, 0.0) * 25.0, C, 0.55);
		GS8.A = FVector(Over.X, Over.Y, M8_Ground(World, Over.X, Over.Y) + 10.0);
		GS8.Yaw = 135.f;
		if (Pawn) { Pawn->PhotoPose(GS8.A, GS8.Yaw); Pawn->PhotoSpeed(0.f); }
	}
	else if (Spec.StageId == SNet)
	{
		// the hunt is held still between AutoShots: the nets must fly for this one
		if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World)) Hunt->SetFrozen(false);
		GS8.A = FVector(-4875.0, -17880.0, 150.0);
		GS8.Yaw = -90.f;
		if (Pawn) { Pawn->PhotoPose(GS8.A, GS8.Yaw); Pawn->PhotoSpeed(0.f); }
	}
	else if (Spec.StageId == SFowlers)
	{
		A2->StoryCommand(TEXT("fowlers:on"));
		GS8.A = Toki + FVector(18.0, 9.0, -7.0);
		GS8.Yaw = -80.f;
		if (Pawn) { Pawn->PhotoPose(GS8.A, GS8.Yaw); Pawn->PhotoSpeed(20.f); }
	}
	return true;
}

bool DragonHuntShotsM8::Hold(UWorld* World, const FDragonHuntShotSpec& Spec, float SinceS)
{
	if (!IsM8(Spec.StageId) || Spec.StageId != GS8.Stage) return IsM8(Spec.StageId);
	UDragonActTwoSubsystem* A2 = UDragonActTwoSubsystem::Get(World);
	ADragonPawn* Pawn = M8_Pawn(World);
	const double WallNow = FPlatformTime::Seconds();
	const bool bGap = GS8.LastWall > 0.0 && WallNow - GS8.LastWall > 1.0;
	GS8.LastWall = WallNow;
	if (Spec.StageId == SNet && A2 && GS8.bFowlersOn && bGap && GS8.Restarts < 2)
	{
		// the photo director stopped calling (it waited for the scatter, then restarted its clock): the fowlers go again from fresh
		++GS8.Restarts;
		A2->StoryCommand(TEXT("fowlers:off"));
		if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World)) { Hunt->GetProjectiles().SetFrozen(false); Hunt->GetProjectiles().Reset(); }
		if (Pawn && Pawn->GetRestraint()) Pawn->GetRestraint()->ResetAll();
		GS8.bFowlersOn = GS8.bNetHeld = false;
	}
	GS8.T = SinceS;
	if (Pawn && FVector::Dist(Pawn->GetPosM(), GS8.A) > 1.0)
	{
		Pawn->PhotoPose(GS8.A, GS8.Yaw);
		if (Spec.StageId == SNet) Pawn->PhotoSpeed(0.f);   // hovering: the nets lead nothing
	}
	if (Spec.StageId == SStorm && A2 && SinceS >= GS8.NextStrike)
	{
		// a run of strokes over the shutter (a stroke flickers for 0.36 s: one at a time, so the fork reads)
		const FVector At(-4840.0 + FMath::FRandRange(-60.f, 60.f), -17980.0 + FMath::FRandRange(-40.f, 40.f), 0.0);
		A2->DebugStrike(&At);
		GS8.NextStrike = SinceS + 0.25f;
	}
	if (Spec.StageId == SRope && A2) A2->DebugHoldFall(22.f);
	if (Spec.StageId == SNet && A2 && !GS8.bFowlersOn && SinceS >= 0.3f) { GS8.bFowlersOn = true; A2->StoryCommand(TEXT("fowlers:on")); }
	if (Spec.StageId == SNet && A2 && !GS8.bNetHeld)
		if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World))
			if (const FHuntNet* N = Hunt->GetProjectiles().Find(A2->GetLastFowlNet()))
			{
				if (N->State == EHuntNetState::Bloom && N->Bloom01 >= 0.35f)
				{
					// held open short of him for the shutter (only the nets: the hunt goes on)
					Hunt->GetProjectiles().SetFrozen(true);
					GS8.bNetHeld = true;
					UE_LOG(LogDragon, Display, TEXT("[HuntShots] the fowler's net %d held in flight at (%.1f, %.1f, %.1f), %.1f s out, bloom %.2f, %.1f m from him"),
						N->Id, N->CentreM.X, N->CentreM.Y, N->CentreM.Z, N->Age, N->Bloom01, Pawn ? FVector::Dist(N->CentreM, Pawn->GetPosM()) : -1.0);
				}
			}
	if (Spec.StageId == SStorm && SinceS > GS8.Settle - 0.6f && GS8.T >= 0.f)
		if (const ADragonFlocks* F = ADragonFlocks::Get(World))
		{
			static float LastLog = -10.f;
			if (SinceS - LastLog > 5.f)
			{
				LastLog = SinceS;
				for (int32 i = 0; i < F->NumColonies(); ++i)
				{
					const ADragonFlocks::FColonyGroup& C = F->GetColony(i);
					if (C.Isle != FName(TEXT("isle_fuglabjarg"))) continue;
					FBox B(ForceInit);
					for (const DragonCore::Flock::Agent& Ag : C.Sim.Agents()) B += FVector(Ag.P.X, Ag.P.Y, Ag.P.Z);
					UE_LOG(LogDragon, Display, TEXT("[HuntShots] %s: %d birds in (%.0f..%.0f, %.0f..%.0f, %.0f..%.0f) shown %d startled %d"), *C.Id.ToString(), (int32)C.Sim.Agents().size(),
						B.Min.X, B.Max.X, B.Min.Y, B.Max.Y, B.Min.Z, B.Max.Z, C.bShown ? 1 : 0, C.Sim.IsStartled() ? 1 : 0);
				}
			}
		}
	return true;
}

void DragonHuntShotsM8::Finish(UWorld* World)
{
	if (GS8.Stage.IsNone()) return;
	if (UDragonActTwoSubsystem* A2 = UDragonActTwoSubsystem::Get(World)) A2->StoryCommand(TEXT("act2:off"));
	if (GS8.Stage == SNet)
		if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World)) { Hunt->GetProjectiles().SetFrozen(false); Hunt->GetProjectiles().Reset(); }
	if (ADragonFlocks* F = ADragonFlocks::Get(World)) F->SetForceActive(false);
	GS8 = FM8State();
}
