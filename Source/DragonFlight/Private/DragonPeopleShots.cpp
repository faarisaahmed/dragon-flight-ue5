#include "DragonPeopleShots.h"
#include "DragonFlight.h"
#include "DragonHuntSubsystem.h"
#include "DragonPawn.h"
#include "DragonPerson.h"
#include "DragonPeopleLibrary.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include <initializer_list>

// The people_* gallery (IMPL_People2 §8; DragonPeopleShots.h). Each shot resets the camp, parks the
// dragon 3 km off, stages its people, and either freezes at once or runs the hunt LIVE for a fixed time
// (the people it staged held on a script: UDragonHuntSubsystem::StageScript, so the brain and the routine
// leave them alone) and then freezes, so the frame repeats run to run within the usual noise.

namespace
{
	struct FPeopleShotState
	{
		FName StageId;
		float LiveS = -1.f;             // > 0: unfreeze at 0.2 s, freeze LiveS later
		bool bLive = false, bDone = false;
		TArray<int32> TurnPeople;       // people_turn: turned 100 deg at 0.3 s live
		bool bTurned = false;
	};
	FPeopleShotState GPS;
	TArray<TWeakObjectPtr<ADragonPerson>> GCast;

	const FName SWalk(TEXT("people_walk")), SJogRun(TEXT("people_jog_run")), STurn(TEXT("people_turn")), SActs(TEXT("people_acts")),
		SKnock(TEXT("people_knock")), SCamp(TEXT("people_camp")), SCast(TEXT("people_cast"));

	// the walk group: five abreast, 1.6 m apart, walking east (UE +X), each at his own speed
	struct FWalker { EHuntRole Role; float Speed; };
	const FWalker Walkers[5] = { { EHuntRole::Watch, 1.15f }, { EHuntRole::ThrowNetter, 1.30f }, { EHuntRole::LagLeader, 1.42f },
		{ EHuntRole::HornMan, 1.45f }, { EHuntRole::NetThrower, 1.60f } };
	constexpr float WalkStartS = 0.2f;   // the hunt runs live from here (Hold)

	ADragonPawn* PawnOf(UWorld* W)
	{
		APlayerController* PC = W ? W->GetFirstPlayerController() : nullptr;
		return PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
	}

	FVector OnGround(const FHuntTerrain& T, const FVector& P) { return FVector(P.X, P.Y, FMath::Max(T.HeightAt(P.X, P.Y), 0.0)); }

	FRotator LookAt(const FVector& From, const FVector& To) { return (To - From).Rotation(); }

	/** A patch of the camp with no structure within R m (deterministic: a fixed list of offsets). */
	FVector Patch(const FHuntCampDef& C, const FHuntTerrain& T, float R)
	{
		static const FVector2D Offs[] = { { 16, -16 }, { -16, -16 }, { 18, 10 }, { -18, 10 }, { 0, -22 }, { 24, 0 }, { -24, 0 }, { 0, 24 } };
		for (const FVector2D& O : Offs)
		{
			const FVector P = C.CentreM + FVector(O.X, O.Y, 0.0);
			bool bClear = true;
			for (const FHuntStructureDef& S : C.Structures) if (FVector::Dist2D(S.PosM, P) < R + S.RadiusM) { bClear = false; break; }
			if (bClear) return OnGround(T, P);
		}
		return OnGround(T, C.CentreM + FVector(20.0, -20.0, 0.0));
	}

	int32 Pick(const TArray<FHuntPerson>& People, EHuntRole Role, TArray<int32>& Used)
	{
		for (int32 Pass = 0; Pass < 2; ++Pass)
			for (int32 i = 0; i < People.Num(); ++i)
				if (People[i].Camp == 0 && !Used.Contains(i) && (Pass == 1 || People[i].Role == Role)) { Used.Add(i); return i; }
		return INDEX_NONE;
	}

	void Park(UWorld* W, UDragonHuntSubsystem* Hunt, const FHuntCampDef& C)
	{
		if (ADragonPawn* Pawn = PawnOf(W))
		{
			Pawn->PhotoPose(OnGround(Hunt->GetTerrain(), C.CentreM + FVector(0.0, -3000.0, 0.0)) + FVector(0.0, 0.0, 400.0), 90.f);
			Pawn->PhotoSpeed(0.f);
		}
	}

	void ClearCast()
	{
		for (TWeakObjectPtr<ADragonPerson>& A : GCast) if (ADragonPerson* P = A.Get()) P->Destroy();
		GCast.Reset();
	}

	FDragonHuntShotSpec& Add(TArray<FDragonHuntShotSpec>& Out, const TCHAR* Name, FName Stage, float Hours, float Settle)
	{
		FDragonHuntShotSpec& S = Out.AddDefaulted_GetRef();
		S.Name = Name;
		S.StageId = Stage;
		S.Hours = Hours;
		S.Weather = 1;   // Fair
		S.SettleS = Settle;
		S.CamFov = 40.f;
		return S;
	}
}

bool DragonPeopleShots::IsRequested()
{
	FString Only;
	if (!FParse::Value(FCommandLine::Get(), TEXT("AutoShotOnly="), Only)) return FParse::Param(FCommandLine::Get(), TEXT("PeopleShots"));
	TArray<FString> Keep;
	Only.ParseIntoArray(Keep, TEXT("+"));
	for (const FString& K : Keep) if (K.StartsWith(TEXT("people"))) return true;
	return false;
}

void DragonPeopleShots::Plan(UWorld* World, TArray<FDragonHuntShotSpec>& Out)
{
	UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World);
	if (!Hunt || Hunt->GetWorldDef().Camps.Num() == 0) return;
	const FHuntCampDef& C = Hunt->GetWorldDef().Camps[0];
	const FHuntTerrain& T = Hunt->GetTerrain();
	const FVector P0 = Patch(C, T, 9.f);
	// PoseM carries the shot's anchor (Stage reads it back); PoseYawDeg the live seconds for the walk frames.

	// --- the walk group: four frames 0.1 s apart, then from overhead ---
	for (int32 k = 0; k < 4; ++k)
	{
		const float Live = 1.0f + 0.1f * k;
		const float MeanV = (1.15f + 1.30f + 1.42f + 1.45f + 1.60f) / 5.f;
		const FVector Mid = OnGround(T, P0 + FVector(MeanV * (Live + 0.0f) - 4.0, 3.2, 0.0));
		FDragonHuntShotSpec& S = Add(Out, *FString::Printf(TEXT("people_walk_group_%c"), TCHAR('a' + k)), SWalk, 11.f, Live + 2.5f);
		S.PoseM = P0;
		S.PoseYawDeg = Live;
		// side on from the north (UE -Y), 11 m off, at the hip, the group's middle at the frame's moment
		S.CamM = FVector(Mid.X, Mid.Y - 11.0, Mid.Z + 1.1);
		S.CamRot = LookAt(S.CamM, Mid + FVector(0.0, 0.0, 0.9));
	}
	{
		const float Live = 1.3f;
		const FVector Mid = OnGround(T, P0 + FVector(1.38 * Live - 4.0, 3.2, 0.0));
		FDragonHuntShotSpec& S = Add(Out, TEXT("people_walk_feet"), SWalk, 11.f, Live + 2.5f);
		S.PoseM = P0;
		S.PoseYawDeg = Live;
		S.CamM = Mid + FVector(0.0, 0.0, 7.5);
		S.CamRot = FRotator(-89.f, 0.f, 0.f);
		S.CamFov = 60.f;
	}
	{
		FDragonHuntShotSpec& S = Add(Out, TEXT("people_jog_run"), SJogRun, 11.f, 3.5f);
		S.PoseM = P0;
		S.PoseYawDeg = 1.0f;
		const FVector Mid = OnGround(T, P0 + FVector(3.75 * 1.0 - 4.0, 1.0, 0.0));
		S.CamM = FVector(Mid.X, Mid.Y - 13.0, Mid.Z + 1.2);
		S.CamRot = LookAt(S.CamM, Mid + FVector(0.0, 0.0, 0.9));
	}
	for (int32 k = 0; k < 2; ++k)
	{
		FDragonHuntShotSpec& S = Add(Out, k ? TEXT("people_turn_b") : TEXT("people_turn_a"), STurn, 11.f, 3.5f);
		S.PoseM = P0;
		S.PoseYawDeg = k ? 2.6f : 1.3f;   // live seconds (the turn starts at 0.3 s)
		S.CamM = P0 + FVector(4.5, -4.5, 1.6);
		S.CamRot = LookAt(S.CamM, P0 + FVector(0.0, 0.0, 1.0));
		S.CamFov = 45.f;
	}
	{
		FDragonHuntShotSpec& S = Add(Out, TEXT("people_acts"), SActs, 11.f, 3.5f);
		S.PoseM = P0;
		S.PoseYawDeg = 1.2f;
		S.CamM = P0 + FVector(0.0, -12.0, 1.8);
		S.CamRot = LookAt(S.CamM, P0 + FVector(0.0, 0.0, 1.2));
		S.CamFov = 50.f;
	}
	for (int32 k = 0; k < 2; ++k)
	{
		FDragonHuntShotSpec& S = Add(Out, k ? TEXT("people_knockdown_getup_high") : TEXT("people_knockdown_getup"), SKnock, 11.f, 3.f);
		S.PoseM = P0;
		S.CamM = k ? P0 + FVector(-3.0, -9.0, 5.5) : P0 + FVector(0.0, -10.0, 1.2);
		S.CamRot = LookAt(S.CamM, P0 + FVector(0.0, 0.0, 0.4));
		S.CamFov = 55.f;
	}
	{
		FVector Fire = C.CentreM;
		for (const FHuntSpot& Sp : C.Spots) if (Sp.Kind == EHuntSpotKind::Fire) { Fire = Sp.PosM; break; }
		Fire = OnGround(T, Fire);
		for (int32 k = 0; k < 2; ++k)
		{
			FDragonHuntShotSpec& S = Add(Out, k ? TEXT("people_camp_life_close") : TEXT("people_camp_life"), SCamp, 11.f, 10.5f);
			S.PoseM = Fire;
			S.PoseYawDeg = 8.f;
			const float D = k ? 8.f : 22.f;
			S.CamM = Fire + FVector(D * 0.8, D * 0.6, k ? 1.7 : 4.0);
			S.CamM.Z = FMath::Max(S.CamM.Z, OnGround(T, S.CamM).Z + 1.5);
			S.CamRot = LookAt(S.CamM, Fire + FVector(0.0, 0.0, 1.0));
			S.CamFov = k ? 50.f : 45.f;
		}
	}
	for (int32 k = 0; k < 2; ++k)
	{
		FDragonHuntShotSpec& S = Add(Out, k ? TEXT("people_cast_dusk") : TEXT("people_cast"), SCast, k ? 20.5f : 11.f, 2.5f);
		S.PoseM = P0;
		// nine abreast 1.1 m apart along +Y, facing south-west toward the camera, 7.5 m off
		S.CamM = P0 + FVector(7.5, 0.0, 1.5);
		S.CamRot = LookAt(S.CamM, P0 + FVector(0.0, 0.0, 1.0));
		S.CamFov = 70.f;
	}
}

bool DragonPeopleShots::Stage(UWorld* World, const FDragonHuntShotSpec& Spec)
{
	if (!Spec.StageId.ToString().StartsWith(TEXT("people"))) return false;
	UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World);
	if (!Hunt || Hunt->GetWorldDef().Camps.Num() == 0) return true;
	const FHuntCampDef& C = Hunt->GetWorldDef().Camps[0];
	GPS = FPeopleShotState();
	GPS.StageId = Spec.StageId;
	ClearCast();
	Hunt->SetFrozen(false);
	Hunt->ResetCamp();
	Park(World, Hunt, C);
	TArray<FHuntPerson>& People = Hunt->GetPeopleMutable();
	TArray<int32> Used;
	const FVector P0 = Spec.PoseM;
	UE_LOG(LogDragon, Display, TEXT("[PeopleShots] stage %s"), *Spec.Name);

	if (Spec.StageId == SWalk || Spec.StageId == SJogRun)
	{
		const int32 N = Spec.StageId == SWalk ? 5 : 2;
		for (int32 k = 0; k < N; ++k)
		{
			const EHuntRole Role = Spec.StageId == SWalk ? Walkers[k].Role : (k ? EHuntRole::Crew : EHuntRole::NetThrower);
			const float V = Spec.StageId == SWalk ? Walkers[k].Speed : (k ? 4.5f : 3.0f);
			const int32 i = Pick(People, Role, Used);
			if (i == INDEX_NONE) break;
			// started 4 m back so the frame's moment is mid-stride, well past the first step
			const FVector At = P0 + FVector(-4.0, (Spec.StageId == SWalk ? 1.6 : 2.0) * k, 0.0);
			Hunt->StagePerson(i, At, 0.f, EHuntState::Calm, V > 2.5f ? EHuntAct::Run : EHuntAct::Walk);
			Hunt->StageScript(i, EHuntScript::Walk, FVector(1.0, 0.0, 0.0), V);
		}
		GPS.LiveS = Spec.PoseYawDeg;
	}
	else if (Spec.StageId == STurn)
	{
		const int32 i = Pick(People, EHuntRole::Watch, Used);
		if (i != INDEX_NONE)
		{
			Hunt->StagePerson(i, P0, 0.f, EHuntState::Calm, EHuntAct::Walk);
			Hunt->StageScript(i, EHuntScript::Hold);
			GPS.TurnPeople.Add(i);
		}
		GPS.LiveS = Spec.PoseYawDeg;
	}
	else if (Spec.StageId == SActs)
	{
		// left to right: a net-thrower in his wind-up, a throw-netter casting, the horn-man blowing, the watch
		// pointing at a spot 40 m up to the north-west (the dragon is parked: the look points at the POI)
		struct FA { EHuntRole Role; EHuntAct Act; };
		const FA Acts[4] = { { EHuntRole::NetThrower, EHuntAct::WindUp }, { EHuntRole::ThrowNetter, EHuntAct::Cast },
			{ EHuntRole::HornMan, EHuntAct::HornBlow }, { EHuntRole::Watch, EHuntAct::Point } };
		for (int32 k = 0; k < 4; ++k)
		{
			const int32 i = Pick(People, Acts[k].Role, Used);
			if (i == INDEX_NONE) break;
			Hunt->StagePerson(i, P0 + FVector(0.0, -4.5 + 3.0 * k, 0.0), -UE_HALF_PI * 0.5f, EHuntState::Alert, Acts[k].Act);
			FHuntPerson& P = People[i];
			if (Acts[k].Act == EHuntAct::WindUp) P.WindUp = 0.45f;
			if (Acts[k].Act == EHuntAct::HornBlow) { P.HornT = 4.f; P.HornCallNow = EHornCall::Sighted; }
			Hunt->StageScript(i, EHuntScript::Hold);
		}
		GPS.LiveS = Spec.PoseYawDeg;
	}
	else if (Spec.StageId == SKnock)
	{
		// one knock-down, five moments: sitting into the fall (0.9 s), the back going down (1.6 s), breathing
		// (10 s), propped on an elbow (33 s of 60), and the get-up (1.0 s and 0.3 s left of the 2.2 s)
		const float KnockT[3] = { 0.9f, 1.6f, 10.f };
		for (int32 k = 0; k < 5; ++k)
		{
			const int32 i = Pick(People, EHuntRole::Crew, Used);
			if (i == INDEX_NONE) break;
			const FVector At = P0 + FVector(0.0, -6.0 + 3.0 * k, 0.0);
			if (k < 3) Hunt->StagePerson(i, At, UE_HALF_PI, EHuntState::Knocked, EHuntAct::Lying, 60.f - KnockT[k]);
			else if (k == 3) Hunt->StagePerson(i, At, UE_HALF_PI, EHuntState::Knocked, EHuntAct::Lying, 27.f);
			else Hunt->StagePerson(i, At, UE_HALF_PI, EHuntState::GettingUp, EHuntAct::GetUp, 1.0f);
		}
		Hunt->SetFrozen(true);
	}
	else if (Spec.StageId == SCamp)
	{
		GPS.LiveS = Spec.PoseYawDeg;   // the routine as the hour places it, run live
	}
	else if (Spec.StageId == SCast)
	{
		// the nine bodies as standalone actors (the islanders have no hunt record), fake records idling
		FDragonPeopleLibrary& L = FDragonPeopleLibrary::Get();
		static const TCHAR* const Bodies[9] = { TEXT("tiund_lagleader"), TEXT("tiund_netthrower"), TEXT("tiund_thrownetter"), TEXT("tiund_hornman"),
			TEXT("tiund_smokeman"), TEXT("tiund_watch"), TEXT("islander_woman"), TEXT("islander_oldman"), TEXT("islander_gaelwoman") };
		if (L.Load())
			for (int32 k = 0; k < 9; ++k)
			{
				FActorSpawnParameters SP;
				SP.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
				ADragonPerson* A = World->SpawnActor<ADragonPerson>(ADragonPerson::StaticClass(), FVector::ZeroVector, FRotator::ZeroRotator, SP);
				if (!A) continue;
				FDragonPersonKit Kit = FDragonPersonKits::ForRole(EHuntRole::Crew, C.Lag, 1000u + k);
				Kit.Body = FName(Bodies[k]);
				if (const FPeopleBody* B = L.Body(Kit.Body)) Kit.Height = B->HeightM;
				A->BindRecord(100000 + k, Kit);
				GCast.Add(A);
			}
		Hunt->SetFrozen(true);
	}
	if (GPS.LiveS > 0.f) Hunt->SetFrozen(true);   // live from WalkStartS (Hold)
	return true;
}

bool DragonPeopleShots::Hold(UWorld* World, const FDragonHuntShotSpec& Spec, float SinceS)
{
	if (!Spec.StageId.ToString().StartsWith(TEXT("people"))) return false;
	UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World);
	if (!Hunt || Spec.StageId != GPS.StageId) return true;
	if (GPS.LiveS > 0.f && !GPS.bDone)
	{
		if (!GPS.bLive && SinceS >= WalkStartS) { GPS.bLive = true; Hunt->SetFrozen(false); }
		if (GPS.bLive && SinceS >= WalkStartS + GPS.LiveS) { GPS.bDone = true; Hunt->SetFrozen(true); }
		// the turn: the record turned 100 deg at 0.3 s live (the body plays a turn clip to follow)
		if (GPS.bLive && !GPS.bTurned && SinceS >= WalkStartS + 0.3f)
		{
			GPS.bTurned = true;
			for (int32 i : GPS.TurnPeople)
				if (Hunt->GetPeopleMutable().IsValidIndex(i))
				{
					FHuntPerson& P = Hunt->GetPeopleMutable()[i];
					P.YawRad = P.HeadYawRad = FMath::UnwindRadians(P.YawRad + FMath::DegreesToRadians(100.f));
				}
		}
	}
	// the standalone cast: their fake records every frame (no hunt record drives them)
	if (Spec.StageId == SCast)
	{
		const FVector P0 = Spec.PoseM;
		for (int32 k = 0; k < GCast.Num(); ++k)
			if (ADragonPerson* A = GCast[k].Get())
			{
				FHuntPerson R;
				R.Id = FName(*FString::Printf(TEXT("cast_%d"), k));
				R.Role = EHuntRole::Crew;
				R.Seed = 1000u + k;
				R.Phase = 0.37f * k;
				R.PosM = OnGround(Hunt->GetTerrain(), P0 + FVector(0.0, -4.4 + 1.1 * k, 0.0));
				R.YawRad = 0.f;   // facing +X, toward the camera
				R.HeadYawRad = 0.f;
				R.Tier = 0;
				R.Act = EHuntAct::Walk;
				R.Mind.St = EHuntState::Calm;
				A->UpdateFromRecord(R, World->GetDeltaSeconds(), Hunt->GetClock(), R.PosM + FVector(40.0, 0.0, 2.0));
			}
	}
	return true;
}

void DragonPeopleShots::Finish(UWorld* World)
{
	ClearCast();
	GPS = FPeopleShotState();
}
