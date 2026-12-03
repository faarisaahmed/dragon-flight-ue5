#include "DragonHuntVerify.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonHuntSubsystem.h"
#include "DragonHuntProjectiles.h"
#include "DragonHuntStructure.h"
#include "DragonPawn.h"
#include "DragonRestraintComponent.h"
#include "DragonSettlementDirector.h"
#include "Core/DragonShipCore.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"

// The M6b shots (IMPL_M6 §18): Ketill at night in fog (the spiral road's braziers, the overview, the marks), the stick-chart
// glimpse, the gyrfalcon under the cloud deck, the frames' nets blooming over the Hagey boil, the beacon chain at dusk, a
// net-knarr under sail with a harpoon færing. Planned with the hunt gallery (-AutoShotOnly=hunt_..., story_ch04, story_ch05).

namespace
{
	const FName SBraziers(TEXT("m6b_braziers")), SStickwall(TEXT("m6b_stickwall")), SFrames(TEXT("m6b_frames")), SChain(TEXT("m6b_chain")),
		SFalcon(TEXT("m6b_falcon")), SKnarr(TEXT("m6b_knarr")), SOverview(TEXT("m6b_overview")), SMarks(TEXT("m6b_marks"));

	struct FM6bState { FName Stage; FVector A = FVector::ZeroVector, B = FVector::ZeroVector; float Yaw = 0.f; float T = 0.f; };
	FM6bState GS;

	ADragonPawn* B_Pawn(UWorld* W)
	{
		APlayerController* PC = W ? W->GetFirstPlayerController() : nullptr;
		return PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
	}
	FRotator B_Look(const FVector& From, const FVector& To) { return (To - From).Rotation(); }
	FVector B_Pt(const UDragonHuntSubsystem* H, const TCHAR* What) { FVector P = FVector::ZeroVector; H->GetM6bPoint(FName(What), P); return P; }
	/** A point along Ketill's road at Frac of its points (0 the rim .. 1 the works), on the ground. */
	FVector B_Road(const UDragonHuntSubsystem* H, float Frac)
	{
		const TArray<FVector>& R = H->GetKetillRoad();
		if (R.Num() == 0) return FVector::ZeroVector;
		const int32 I = FMath::Clamp(FMath::RoundToInt32(Frac * (R.Num() - 1)), 0, R.Num() - 1);
		return FVector(R[I].X, R[I].Y, H->GetTerrain().HeightAt(R[I].X, R[I].Y));
	}
}

bool DragonHuntShotsM6b::IsM6b(FName S)
{
	return S == SBraziers || S == SStickwall || S == SFrames || S == SChain || S == SFalcon || S == SKnarr || S == SOverview || S == SMarks;
}

void DragonHuntShotsM6b::Plan(UWorld* World, TArray<FDragonHuntShotSpec>& Out)
{
	UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World);
	if (!Hunt || Hunt->GetKetillRoad().Num() == 0) return;
	auto Add = [&Out](const TCHAR* Name, FName Stage, float Hours, uint8 Weather, float Settle) -> FDragonHuntShotSpec&
	{
		FDragonHuntShotSpec& S = Out.AddDefaulted_GetRef();
		S.Name = Name; S.StageId = Stage; S.Hours = Hours; S.Weather = Weather; S.SettleS = Settle;
		S.PoseSpeed = -1.f;
		return S;
	};
	const FVector Pit = B_Pt(Hunt, TEXT("pit")), Rim = B_Pt(Hunt, TEXT("rim"));
	{
		// Ketill from above the north-north-east rim crag at dusk: the works on the pit floor, the road coiling down, the harbour beyond
		// (FIX_Pass2) lower and nearer (it was 600 m off at the rim: a lake and a scatter of boxes): from 150 m over the pit's
		// north floor the works fill the frame - the mews and the Great Mew's frame, Bersi's pen, the tar-boilers' smoke, the
		// rope-walk, the hall - with the spiral road's lit braziers coiling up the wall behind in the dusk
		FDragonHuntShotSpec& S = Add(TEXT("hunt_ketill_overview"), SOverview, 21.6f, 1, 4.f);
		const FVector Mews = B_Pt(Hunt, TEXT("mews")), Pen = B_Pt(Hunt, TEXT("bear_pen"));
		const FVector Mid = FMath::Lerp(Mews, Pen, 0.5);
		S.CamM = Mid + (Rim - Mid).GetSafeNormal2D() * 150.0 + FVector(0.0, 0.0, 62.0);
		S.CamRot = B_Look(S.CamM, Mid + (Mid - Rim).GetSafeNormal2D() * 40.0);
		S.CamFov = 52.f;
	}
	{
		// Ch IV's set piece: the braziers coiling down the road into the pit's sea fog at night, the dragon gliding a few metres over
		// the road above a hood-man with a torch
		// (FIX_Pass2) past midnight, the darkest of the June night (at 23:36 the sky still held the dusk), and from behind him
		// a little out over the pit at 16 m with a 55-degree lens (it was 70 degrees from 25 m: a dark speck): his black
		// shape against the lit fog, the next braziers coiling down ahead of him into it
		FDragonHuntShotSpec& S = Add(TEXT("story_ch04_braziers_fog"), SBraziers, 0.6f, 5, 6.f);
		const FVector A = B_Road(Hunt, 0.38f), B = B_Road(Hunt, 0.42f);
		const FVector Dir = (B - A).GetSafeNormal2D(), Wall = (A - Pit).GetSafeNormal2D();
		const FVector D = A + FVector(0.0, 0.0, 7.0);
		S.CamM = D - Dir * 15.0 - Wall * 6.0 + FVector(0.0, 0.0, 3.0);
		S.CamRot = B_Look(S.CamM, D + Dir * 12.0 + FVector(0.0, 0.0, -2.5));
		S.CamFov = 55.f;
	}
	{
		// the stick-chart in Hettuskáli's porch by its lamp: the isles in soot on the sealskin, the sticks pegged, the fresh cluster
		FDragonHuntShotSpec& S = Add(TEXT("story_ch04_stickwall"), SStickwall, 23.8f, 2, 4.f);
		const FVector C = B_Pt(Hunt, TEXT("chart"));
		FVector Face(0.0, 1.0, 0.0);
		for (const TWeakObjectPtr<ADragonHuntStructure>& St : Hunt->GetStructures())
			if (const ADragonHuntStructure* A = St.Get())
				if (A->GetDef().Id == FName(TEXT("ketill_stickchart"))) Face = FRotator(0.f, FMath::RadiansToDegrees(A->GetDef().YawRad), 0.f).Vector();
		S.CamM = C + Face * 3.4 + FVector(0.0, 0.0, 1.6);
		S.CamRot = B_Look(S.CamM, C + FVector(0.0, 0.0, 1.45));
		S.CamFov = 50.f;
	}
	{
		// the gyrfalcon under the cloud deck, waiting on; he climbs into the cloud above her and she loses him.
		// (FIX_Pass2) From below at 6 m she was a white bird with black wing-tips against grey: a gull. Now from a little
		// above and behind her flank at 4.5 m, gliding, banked toward the lens: the slate-barred back and upper wings, the
		// long pointed swept wings and the long tail of a falcon, the cloud deck beyond and the sea far below.
		FDragonHuntShotSpec& S = Add(TEXT("hunt_falcon_cloud"), SFalcon, 14.f, 2, 5.f);
		const FVector F(12600.0, 15600.0, 1150.0);
		S.CamM = F + FVector(-3.3, 2.9, 1.5);
		S.CamRot = B_Look(S.CamM, F + FVector(0.3, -0.1, 0.0));
		S.CamFov = 40.f;
	}
	{
		// Ch V: the fleyg-nets blooming in from the dunes while he rolls low over the boil
		FDragonHuntShotSpec& S = Add(TEXT("story_ch05_frames_bloom"), SFrames, 20.6f, 1, 3.f);
		const FVector Bay = B_Pt(Hunt, TEXT("bay")), Ring = B_Pt(Hunt, TEXT("ring"));
		const FVector Sea = (Ring - Bay).GetSafeNormal2D();
		const FVector D = Ring + Sea * 25.0 + FVector(0.0, 0.0, 12.0);
		S.CamM = D + Sea * 34.0 + FVector(-Sea.Y, Sea.X, 0.0) * 14.0 + FVector(0.0, 0.0, 6.0);
		S.CamRot = B_Look(S.CamM, D - Sea * 30.0 + FVector(0.0, 0.0, 2.0));
		S.CamFov = 55.f;
	}
	{
		// Ch V: the beacon chain at dusk, Steðji ablaze near, Varpa lit, Ketill's rim catching far off
		FDragonHuntShotSpec& S = Add(TEXT("story_ch05_beacon_chain_dusk"), SChain, 21.9f, 1, 5.f);
		S.CamM = FVector(9450.0, 8650.0, 190.0);
		S.CamRot = B_Look(S.CamM, FVector(12300.0, 12600.0, 40.0));
		S.CamFov = 52.f;
	}
	{
		// Hettuskáli from the harbour side by day (its porch, the chart's wall): a check of the hall's frame
		FDragonHuntShotSpec& S = Add(TEXT("hunt_ketill_hall"), SOverview, 15.f, 1, 3.f);
		const FVector C = B_Pt(Hunt, TEXT("chart"));
		S.CamM = C + FVector(4.0, 26.0, 7.0);
		S.CamRot = B_Look(S.CamM, C + FVector(0.0, 0.0, 2.0));
		S.CamFov = 60.f;
	}
	{
		// a net-knarr under sail, its drop-net spars rigged, a harpoon færing rowing beside it, off Ketill's harbour
		FDragonHuntShotSpec& S = Add(TEXT("hunt_net_knarr"), SKnarr, 15.5f, 1, 5.f);
		const FVector K(13020.0, 18080.0, 0.0);
		S.CamM = K + FVector(38.0, 46.0, 9.0);
		S.CamRot = B_Look(S.CamM, K + FVector(-2.0, 4.0, 4.0));
		S.CamFov = 55.f;
	}
	{
		// the three marks at night: the Great Mew going up by torchlight, the mews' gyrfalcons on their blocks, Bersi in his pen
		FDragonHuntShotSpec& S = Add(TEXT("hunt_ketill_marks"), SMarks, 21.4f, 2, 5.f);
		const FVector M = B_Pt(Hunt, TEXT("mews")), Pen = B_Pt(Hunt, TEXT("bear_pen"));
		S.CamM = FMath::Lerp(M, Pen, 0.5) + FVector(-35.0, -30.0, 24.0);
		S.CamRot = B_Look(S.CamM, FMath::Lerp(M, Pen, 0.55));
		S.CamFov = 60.f;
	}
}

bool DragonHuntShotsM6b::Stage(UWorld* World, const FDragonHuntShotSpec& Spec)
{
	if (!IsM6b(Spec.StageId)) return false;
	GS = FM6bState();
	GS.Stage = Spec.StageId;
	UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World);
	ADragonPawn* Pawn = B_Pawn(World);
	if (!Hunt) return true;
	Hunt->SetFrozen(false);
	if (Pawn && Pawn->GetRestraint()) Pawn->GetRestraint()->ClearAll();
	UE_LOG(LogDragon, Display, TEXT("[HuntShots] stage %s (%s)"), *Spec.Name, *Spec.StageId.ToString());
	const FVector Pit = B_Pt(Hunt, TEXT("pit"));
	auto Park = [&]() { if (Pawn) { Pawn->PhotoPose(Pit + FVector(0.0, -3000.0, 600.0), 90.f); Pawn->PhotoSpeed(0.f); } };
	if (Spec.StageId == SOverview) { Park(); Hunt->DebugM6b(TEXT("tick_sites")); }
	else if (Spec.StageId == SBraziers)
	{
		Hunt->DebugM6b(TEXT("ketill:night"));
		const FVector A = B_Road(Hunt, 0.38f), B = B_Road(Hunt, 0.42f);
		const FVector Dir = (B - A).GetSafeNormal2D();
		GS.A = A + FVector(0.0, 0.0, 7.0);
		GS.Yaw = FMath::RadiansToDegrees(FMath::Atan2(Dir.Y, Dir.X));
		if (Pawn) { Pawn->PhotoPose(GS.A, GS.Yaw); Pawn->PhotoSpeed(14.f); }
		Hunt->DebugM6b(TEXT("tick_sites"));
	}
	else if (Spec.StageId == SStickwall)
	{
		Park();
		Hunt->DebugM6b(TEXT("ketill:night"));
		Hunt->DebugM6b(TEXT("tick_sites"));
	}
	else if (Spec.StageId == SFalcon)
	{
		const FVector F(12600.0, 15600.0, 1150.0);
		GS.A = F;
		if (Pawn) { Pawn->PhotoPose(F + FVector(30.0, -20.0, 95.0), 30.f); Pawn->PhotoSpeed(30.f); }
		Hunt->DebugPoseFalcon(FName(TEXT("fonn")), F, FVector(18.0, -6.0, 0.0), 0.35f, 0.016f);
		Hunt->SetFrozen(true);
	}
	else if (Spec.StageId == SFrames)
	{
		Hunt->DebugM6b(TEXT("lure:arm"));
		Hunt->DebugM6b(TEXT("lure:spring"));
		const FVector Ring = B_Pt(Hunt, TEXT("ring")), Bay = B_Pt(Hunt, TEXT("bay"));
		const FVector Sea = (Ring - Bay).GetSafeNormal2D();
		const FVector D = Ring + Sea * 25.0 + FVector(0.0, 0.0, 12.0);
		GS.A = D;
		GS.Yaw = FMath::RadiansToDegrees(FMath::Atan2(Sea.X, -Sea.Y));   // along the shore
		if (Pawn) { Pawn->PhotoPose(D, GS.Yaw); Pawn->PhotoSpeed(28.f); }
		// three nets in the air from the three frames, opening toward him
		for (int32 k = 0; k < 3; ++k)
		{
			FVector Fr;
			if (!Hunt->GetM6bPoint(FName(*FString::Printf(TEXT("frame%d"), k)), Fr)) continue;
			const FVector At = FMath::Lerp(Fr + FVector(0.0, 0.0, 3.0), D, 0.72 + 0.08 * k);
			Hunt->GetProjectiles().StageNet(EHuntGear::HandNet, EHuntNetState::Bloom, At, (D - Fr).GetSafeNormal() * 58.0, 0.55f + 0.15f * k, ERestraintAttach::WingL);
		}
		Hunt->SetFrozen(true);
	}
	else if (Spec.StageId == SChain)
	{
		Hunt->DebugBeacon(FName(TEXT("beacon_hestr")), 3);
		Hunt->DebugBeacon(FName(TEXT("beacon_stedji")), 3);
		Hunt->DebugBeacon(FName(TEXT("beacon_varpa")), 3);
		Hunt->DebugBeacon(FName(TEXT("beacon_ketill")), 2);
		if (Pawn) { Pawn->PhotoPose(FVector(10100.0, 9500.0, 160.0), 55.f); Pawn->PhotoSpeed(60.f); }
	}
	else if (Spec.StageId == SKnarr)
	{
		Park();
		const FVector K(13020.0, 18080.0, 0.0);
		Hunt->DebugSpawnShip((uint8)DragonCore::Hunt::Ship::Kind::NetKnarr, K, UE_PI);
		Hunt->DebugSpawnShip((uint8)DragonCore::Hunt::Ship::Kind::HarpoonFaering, K + FVector(-6.0, 22.0, 0.0), UE_PI - 0.12f);
	}
	else if (Spec.StageId == SMarks)
	{
		Park();
		Hunt->DebugM6b(TEXT("ketill:night"));
		Hunt->DebugM6b(TEXT("tick_sites"));
	}
	return true;
}

bool DragonHuntShotsM6b::Hold(UWorld* World, const FDragonHuntShotSpec& Spec, float SinceS)
{
	if (!IsM6b(Spec.StageId) || Spec.StageId != GS.Stage) return IsM6b(Spec.StageId);
	UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World);
	ADragonPawn* Pawn = B_Pawn(World);
	if (!Hunt) return true;
	const float Dt = FMath::Max(0.f, SinceS - GS.T);
	GS.T = SinceS;
	if (Spec.StageId == SFalcon)
	{
		// she waits on, wings beating (the frozen hunt does not move her; her body is posed here)
		Hunt->DebugPoseFalcon(FName(TEXT("fonn")), GS.A, FVector(18.0, -6.0, 0.0), 0.35f, Dt);
		if (Pawn) Pawn->PhotoPose(GS.A + FVector(30.0, -20.0, 95.0), 30.f);
	}
	if (Spec.StageId == SBraziers || Spec.StageId == SMarks || Spec.StageId == SStickwall || Spec.StageId == SOverview) Hunt->DebugM6b(TEXT("tick_sites"));
	if ((Spec.StageId == SBraziers || Spec.StageId == SFrames) && Pawn && FVector::Dist(Pawn->GetPosM(), GS.A) > 1.0) Pawn->PhotoPose(GS.A, GS.Yaw);
	return true;
}

void DragonHuntShotsM6b::Finish(UWorld* World)
{
	if (GS.Stage.IsNone()) return;
	if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World))
	{
		Hunt->DebugM6b(TEXT("ketill:day"));
		Hunt->DebugM6b(TEXT("lure:off"));
		Hunt->DebugM6b(TEXT("relay:off"));
	}
	GS = FM6bState();
}
