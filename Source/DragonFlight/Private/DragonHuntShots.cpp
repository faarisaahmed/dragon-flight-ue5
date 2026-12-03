#include "DragonHuntVerify.h"
#include "DragonFlight.h"
#include "DragonCaptivity.h"
#include "DragonFX.h"
#include "DragonHuntProjectiles.h"
#include "DragonHuntStructure.h"
#include "DragonHuntSubsystem.h"
#include "DragonPawn.h"
#include "DragonPeopleShots.h"
#include "DragonRestraintComponent.h"
#include "UI/DragonUISubsystem.h"
#include "UI/DragonUITypes.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include <initializer_list>

// The hunt_* AutoShot gallery (ROADMAP M2 acceptance; IMPL_M2 §8.5). Plan lays the nine shots out round
// the camp centre from Hunt.json; the photo director (integrator edit K) frames each one, calls Stage once,
// Hold every frame while it settles and Finish after the shutter. A shot resets the camp, places exactly
// the people and nets it needs (StagePerson, StageNet, the restraint's DebugAdd), then FREEZES the hunt so
// the frame repeats run to run (still within the usual noise: Tools/imgdiff.py judges).
//
// Where a shot needs the dragon's live geometry (a net draped on his wing, nets incoming at him), the hunt
// runs unfrozen for a moment after the dragon is posed so its sample and hit volume are fresh, then the
// staging happens and the freeze follows.

namespace
{
	/** What the shot in progress has done so far (one shot at a time; reset by Stage). */
	struct FShotState
	{
		FName StageId;
		bool bFrozen = false;
		bool bLive = false;           // unfrozen for the geometry
		bool bStaged = false;         // the timed staging step happened
		bool bFlash = false;
		FVector AnchorM = FVector::ZeroVector;   // the knock-down burst point / the hover point held
		float AnchorYawDeg = 0.f;
	};
	FShotState GShot;

	const FName ShotCampDay(TEXT("camp_day"));
	const FName ShotCampNight(TEXT("camp_night"));
	const FName ShotAlert(TEXT("alert"));
	const FName ShotNetBloom(TEXT("net_bloom"));
	const FName ShotNetDrape(TEXT("net_drape"));
	const FName ShotKnockdown(TEXT("knockdown"));
	const FName ShotCapture(TEXT("capture"));
	const FName ShotCartWake(TEXT("cart_wake"));
	const FName ShotHudThreats(TEXT("hud_threats"));

	ADragonPawn* Shots_Pawn(UWorld* W)
	{
		APlayerController* PC = W ? W->GetFirstPlayerController() : nullptr;
		return PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
	}

	/** The point with its Z on the ground (or the sea, never below 0). */
	FVector Shots_Ground(const FHuntTerrain& T, const FVector& P)
	{
		return FVector(P.X, P.Y, FMath::Max(T.HeightAt(P.X, P.Y), 0.0));
	}

	FRotator Shots_Look(const FVector& From, const FVector& To) { return (To - From).Rotation(); }

	float Shots_YawTo(const FVector& From, const FVector& To) { return FMath::Atan2((float)(To.Y - From.Y), (float)(To.X - From.X)); }

	/** The first camp's campfire (the routine gathers there), or the centre. */
	FVector Shots_Fire(const FHuntCampDef& C)
	{
		for (const FHuntSpot& S : C.Spots) if (S.Kind == EHuntSpotKind::Fire) return S.PosM;
		return C.CentreM;
	}

	/** A clear patch of the camp (no structure within 7 m): K-th of a fixed list of offsets, deterministic. */
	FVector Shots_ClearPatch(const FHuntCampDef& C, const FHuntTerrain& T, int32 K)
	{
		static const FVector2D Offsets[] = { { 12, 12 }, { -12, 12 }, { 12, -12 }, { -12, -12 }, { 0, 16 }, { 16, 0 }, { -16, 0 }, { 0, -16 }, { 20, 8 }, { -8, 20 } };
		int32 Found = 0;
		for (const FVector2D& O : Offsets)
		{
			const FVector P = C.CentreM + FVector(O.X, O.Y, 0.0);
			bool bClear = true;
			for (const FHuntStructureDef& S : C.Structures) if (FVector::Dist2D(S.PosM, P) < 7.0 + S.RadiusM * 0.5) { bClear = false; break; }
			if (bClear && Found++ == K) return Shots_Ground(T, P);
		}
		return Shots_Ground(T, C.CentreM + FVector(10.0 + 6.0 * K, 10.0, 0.0));
	}

	/** People to stage, best first: standing members of camp 0, by role preference, never the same one twice. */
	int32 Shots_PickPerson(const TArray<FHuntPerson>& People, std::initializer_list<EHuntRole> Prefer, TArray<int32>& Used)
	{
		for (int32 Pass = 0; Pass < 2; ++Pass)
			for (int32 i = 0; i < People.Num(); ++i)
			{
				const FHuntPerson& P = People[i];
				if (P.Camp != 0 || Used.Contains(i)) continue;
				bool bRole = Pass == 1;
				for (EHuntRole R : Prefer) bRole |= P.Role == R;
				if (!bRole) continue;
				Used.Add(i);
				return i;
			}
		return INDEX_NONE;
	}

	/** Out of every camp shot's way: 3 km north, 400 m up, hovering (beyond any watch's 420 m). */
	void Shots_ParkDragon(UDragonHuntSubsystem* Hunt, ADragonPawn* Pawn, const FHuntCampDef& C)
	{
		if (!Pawn) return;
		const FVector P = Shots_Ground(Hunt->GetTerrain(), C.CentreM + FVector(0.0, -3000.0, 0.0));
		Pawn->PhotoPose(P + FVector(0.0, 0.0, 400.0), 90.f);
		Pawn->PhotoSpeed(0.f);
	}

	void Shots_ClearDragon(ADragonPawn* Pawn)
	{
		if (!Pawn) return;
		if (Pawn->IsCaptive()) Pawn->ReleaseCaptive(Pawn->GetPosM(), 0.f, false);
		if (UDragonRestraintComponent* Rc = Pawn->GetRestraint())
		{
			Rc->ClearAll();
			Rc->SetHooded(false);
			Rc->DebugSetCondition(0.f, 0.f);
		}
	}

	void Shots_Freeze(UDragonHuntSubsystem* Hunt)
	{
		Hunt->SetFrozen(true);
		GShot.bFrozen = true;
		GShot.bLive = false;
	}

	void Shots_Live(UDragonHuntSubsystem* Hunt)
	{
		Hunt->SetFrozen(false);
		GShot.bFrozen = false;
		GShot.bLive = true;
	}
}

void DragonHuntShots::Plan(UWorld* World, TArray<FDragonHuntShotSpec>& Out)
{
	Out.Reset();
	UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World);
	if (!Hunt || UDragonHuntSubsystem::IsHuntDisabled() || Hunt->GetWorldDef().Camps.Num() == 0)
	{
		UE_LOG(LogDragon, Warning, TEXT("[HuntShots] no camp (-NoHunt or no Hunt.json): no hunt_ shots"));
		return;
	}
	const FHuntCampDef& C = Hunt->GetWorldDef().Camps[0];
	const FHuntTerrain& T = Hunt->GetTerrain();
	const FVector Fire = Shots_Ground(T, Shots_Fire(C));
	const FVector Centre = Shots_Ground(T, C.CentreM);

	// The fixed camp camera: 70 m south-east of the fire (UE +X east, +Y south), 25 m up, looking at it.
	FVector CampCam = Fire + FVector(70.0 * 0.70710678, 70.0 * 0.70710678, 0.0);
	CampCam.Z = FMath::Max(Fire.Z + 25.0, Shots_Ground(T, CampCam).Z + 4.0);
	const FRotator CampRot = Shots_Look(CampCam, Fire + FVector(0.0, 0.0, 1.0));

	auto Add = [&Out](const TCHAR* Name, FName Stage, float Hours, float Settle) -> FDragonHuntShotSpec&
	{
		FDragonHuntShotSpec& S = Out.AddDefaulted_GetRef();
		S.Name = Name;
		S.StageId = Stage;
		S.Hours = Hours;
		S.Weather = 1;   // Fair
		S.SettleS = Settle;
		return S;
	};

	{
		FDragonHuntShotSpec& S = Add(TEXT("hunt_camp_day"), ShotCampDay, 11.f, 6.f);
		S.CamM = CampCam; S.CamRot = CampRot; S.CamFov = 55.f;
	}
	{
		// 14 s: the eye adapts up from the day shot before it (histogram exposure). The old 7 s only looked
		// right because the torch mesh's first load, mid-shot, held the director for five more (the kit is
		// preloaded now: UDragonHuntSubsystem::PreloadKitMeshes).
		FDragonHuntShotSpec& S = Add(TEXT("hunt_camp_night"), ShotCampNight, 23.f, 14.f);
		S.CamM = CampCam; S.CamRot = CampRot; S.CamFov = 55.f;
	}
	{
		// Hovering 60 m north of the camp (UE -Y), AGL 30, facing it (yaw 90 = south); the chase camera behind.
		FDragonHuntShotSpec& S = Add(TEXT("hunt_alert"), ShotAlert, 11.f, 4.f);
		S.bChase = true; S.bPanel = true;
		S.PoseM = Shots_Ground(T, C.CentreM + FVector(0.0, -60.0, 0.0)) + FVector(0.0, 0.0, 30.0);
		S.PoseYawDeg = 90.f; S.PoseSpeed = 0.f;
	}
	{
		// Hovering 20 m up at the north edge (above the 18 m downwash), facing east: his left wing points north,
		// the net 9 m beyond it; the camera off his left front quarter sees body, wing and net together.
		FDragonHuntShotSpec& S = Add(TEXT("hunt_net_bloom"), ShotNetBloom, 11.f, 4.f);
		S.PoseM = Shots_Ground(T, C.CentreM + FVector(0.0, -30.0, 0.0)) + FVector(0.0, 0.0, 20.0);
		S.PoseYawDeg = 0.f; S.PoseSpeed = 0.f;
		S.CamM = S.PoseM + FVector(24.0, -26.0, 2.0);
		S.CamRot = Shots_Look(S.CamM, S.PoseM + FVector(0.0, -9.0, 0.0));
		S.CamFov = 50.f;
	}
	{
		// Flying bound, 40 m/s, well away from the camp (nobody sees him, so the hunt can run live for the drape).
		FDragonHuntShotSpec& S = Add(TEXT("hunt_net_drape"), ShotNetDrape, 11.f, 3.f);
		S.bChase = true;
		S.PoseM = Shots_Ground(T, C.CentreM + FVector(520.0, -520.0, 0.0)) + FVector(0.0, 0.0, 70.0);
		S.PoseYawDeg = 45.f; S.PoseSpeed = 40.f;
	}
	{
		// Three men knocked 6-9 m from a fresh air-burst, one getting up; 25 m away at eye height.
		FDragonHuntShotSpec& S = Add(TEXT("hunt_knockdown"), ShotKnockdown, 11.f, 5.f);
		const FVector B = Shots_ClearPatch(C, T, 0);
		const float A = FMath::DegreesToRadians(200.f);
		// 22 m off and 5 m up: from eye height the grass and the swell of the ground hid the men lying down.
		S.CamM = Shots_Ground(T, B + FVector(FMath::Cos(A) * 22.0, FMath::Sin(A) * 22.0, 0.0)) + FVector(0.0, 0.0, 5.0);
		S.CamRot = Shots_Look(S.CamM, B + FVector(0.0, 0.0, 0.6));
		S.CamFov = 55.f;
		S.PoseM = B;   // the burst point (Stage reads it back)
	}
	{
		// Grounded in the camp under two throw-nets, four men bracing, the struggle's letterbox.
		FDragonHuntShotSpec& S = Add(TEXT("hunt_capture"), ShotCapture, 11.f, 3.2f);
		S.bChase = true; S.bPanel = true; S.bPoseGround = true;
		S.PoseM = Shots_ClearPatch(C, T, 1);
		S.PoseYawDeg = 180.f; S.PoseSpeed = 0.f;
	}
	{
		// In the cage on the drag-road at dusk (the captivity wakes him at 21:00), 30 m on from where he
		// wakes; the camera at the bars.
		FDragonHuntShotSpec& S = Add(TEXT("hunt_cart_wake"), ShotCartWake, 21.f, 5.f);
		const FHuntRoadDef* Road = Hunt->GetWorldDef().FindRoad(C.Road);
		FVector Dir = FVector::ForwardVector;
		FVector P = Centre;
		if (Road && Road->LengthM > 0.f)
		{
			const float RoadS = FMath::Clamp(Road->FordDistance() - Road->WakeBeforeFordM + 30.f, 0.f, Road->LengthM);
			P = Road->AtDistance(RoadS, &Dir);
			Dir = Dir.GetSafeNormal2D();
			if (Dir.IsNearlyZero()) Dir = FVector::ForwardVector;
		}
		// 6 m behind the cart and 3 m above it (playtest round 2: at the bars the camera saw only clean
		// pale bars, no haulers, no road): the cage, the haulers on the rope ahead and the road beyond.
		// (3 m over the bed and 2.5 m off its side: over the roof the cage hid both him and the haulers.)
		const FVector Side(-Dir.Y, Dir.X, 0.0);
		const FVector CamGround = Shots_Ground(T, P - Dir * 6.0 + Side * 2.5);
		S.CamM = FVector(CamGround.X, CamGround.Y, FMath::Max(CamGround.Z, Shots_Ground(T, P).Z) + 1.0 + 3.0);
		S.CamRot = Shots_Look(S.CamM, Shots_Ground(T, P + Dir * 4.0) + FVector(0.0, 0.0, 1.8));
		S.CamFov = 62.f;
	}
	{
		// Pin stage: hovering low 50 m north, two nets incoming (TTI 1.6 and 0.9), marks and threat arcs.
		FDragonHuntShotSpec& S = Add(TEXT("hunt_hud_threats"), ShotHudThreats, 11.f, 3.f);
		S.bChase = true; S.bPanel = true;
		S.PoseM = Shots_Ground(T, C.CentreM + FVector(0.0, -50.0, 0.0)) + FVector(0.0, 0.0, 25.0);
		S.PoseYawDeg = 90.f; S.PoseSpeed = 0.f;
	}
	DragonHuntShotsM6::Plan(World, Out);   // M6a: the hounds, the set piece, Lantern Season, sense mode, the measuring camp
	DragonHuntShotsM6b::Plan(World, Out);  // M6b: Ketill at night, the chart, the falcon, the frames, the beacons, the knarr
	DragonHuntShotsM8::Plan(World, Out);   // M8a: Fuglabjarg in the storm, Kolbeinn's rope, the heather fire, the fowlers
	if (DragonPeopleShots::IsRequested()) DragonPeopleShots::Plan(World, Out);
	UE_LOG(LogDragon, Display, TEXT("[HuntShots] planned %d shots round %s at %s"), Out.Num(), *C.Id.ToString(), *C.CentreM.ToString());
}

void DragonHuntShots::Stage(UWorld* World, const FDragonHuntShotSpec& Spec)
{
	GShot = FShotState();
	GShot.StageId = Spec.StageId;
	if (DragonPeopleShots::Stage(World, Spec)) return;
	if (DragonHuntShotsM6::Stage(World, Spec)) return;
	if (DragonHuntShotsM6b::Stage(World, Spec)) return;
	if (DragonHuntShotsM8::Stage(World, Spec)) return;
	UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World);
	if (!Hunt || Hunt->GetWorldDef().Camps.Num() == 0) return;
	const FHuntCampDef& C = Hunt->GetWorldDef().Camps[0];
	ADragonPawn* Pawn = Shots_Pawn(World);

	// Every shot starts from the camp at the shot's hour (the photo director set the sky first).
	Hunt->SetFrozen(false);
	Hunt->ResetCamp();
	Shots_ClearDragon(Pawn);
	TArray<FHuntPerson>& People = Hunt->GetPeopleMutable();
	TArray<int32> Used;
	UE_LOG(LogDragon, Display, TEXT("[HuntShots] stage %s (%s)"), *Spec.Name, *Spec.StageId.ToString());

	if (Spec.StageId == ShotCampDay || Spec.StageId == ShotCampNight)
	{
		// The routine as the hour places it; it runs a moment (braziers, torches, people settling) before the freeze.
		Shots_ParkDragon(Hunt, Pawn, C);
		GShot.bLive = true;
	}
	else if (Spec.StageId == ShotAlert)
	{
		// Everyone Alert; Hold turns them to him and freezes once the hunt has sampled the posed dragon
		// (frozen at once, its dragon sample was the previous shot's, too far away for any mark).
		Hunt->ForceAlert(C.Id);
		Shots_Freeze(Hunt);
	}
	else if (Spec.StageId == ShotNetBloom)
	{
		// Hovering where the net will be laid beside him; the net and its thrower come in Hold, once he has ticked.
		if (Pawn) { Pawn->PhotoPose(Spec.PoseM, Spec.PoseYawDeg); Pawn->PhotoSpeed(0.f); }
		GShot.AnchorM = Spec.PoseM;
		GShot.AnchorYawDeg = Spec.PoseYawDeg;
		Shots_Freeze(Hunt);
	}
	else if (Spec.StageId == ShotNetDrape)
	{
		// Far from the camp: the hunt runs live so the draped net follows his wing frame (Hold adds it).
		GShot.bLive = true;
	}
	else if (Spec.StageId == ShotKnockdown)
	{
		// Three flat on their backs 6-9 m from the burst point, fallen away from it; one groggy, getting up.
		Shots_ParkDragon(Hunt, Pawn, C);
		const FVector B = Spec.PoseM;
		GShot.AnchorM = B;
		static const float Ring[4][2] = { { 20.f, 6.f }, { 140.f, 7.5f }, { 255.f, 9.f }, { 320.f, 8.f } };
		for (int32 k = 0; k < 4; ++k)
		{
			const int32 i = Shots_PickPerson(People, { EHuntRole::Crew, EHuntRole::ThrowNetter, EHuntRole::NetThrower }, Used);
			if (i == INDEX_NONE) break;
			const float A = FMath::DegreesToRadians(Ring[k][0]);
			const FVector Dir(FMath::Cos(A), FMath::Sin(A), 0.0);
			const FVector At = B + Dir * Ring[k][1];
			const float Away = Shots_YawTo(B, At);
			// Three moments of the knock sequence (DragonPersonAnim): sprawled (3 s down), propped on an
			// elbow with a hand to his head (10 s), lying back between sit-up attempts (29 s).
			static const float Left[3] = { 57.f, 50.f, 31.f };
			if (k < 3) Hunt->StagePerson(i, At, Away, EHuntState::Knocked, EHuntAct::Lying, Left[k]);
			else Hunt->StagePerson(i, At, Away + PI, EHuntState::GettingUp, EHuntAct::GetUp, 1.2f);
		}
		Shots_Freeze(Hunt);
	}
	else if (Spec.StageId == ShotCapture || Spec.StageId == ShotHudThreats)
	{
		// The men, nets and struggle come in Hold once the pose has been applied and the hunt has sampled him.
		if (Spec.StageId == ShotHudThreats) Hunt->ForceAlert(C.Id);
		Shots_Freeze(Hunt);
	}
	else if (Spec.StageId == ShotCartWake)
	{
		// He rides hooded in the cage on the drag-road: four haulers on the rope ahead, two escorts beside it.
		ADragonCageCart* Cart = Hunt->GetCart(C.Id);
		const FHuntRoadDef* Road = Hunt->GetWorldDef().FindRoad(C.Road);
		if (Cart && Road && Road->LengthM > 0.f && Pawn)
		{
			const float RoadS = FMath::Clamp(Road->FordDistance() - Road->WakeBeforeFordM + 30.f, 0.f, Road->LengthM);
			FVector Dir = FVector::ForwardVector;
			Road->AtDistance(RoadS, &Dir);
			Cart->PlaceOnRoad(Road, RoadS);
			Pawn->SetCaptive(Cart);
			if (UDragonRestraintComponent* Rc = Pawn->GetRestraint()) Rc->ApplyCaptiveRestraints();
			const float AlongYaw = FMath::Atan2((float)Dir.Y, (float)Dir.X);
			for (int32 k = 0; k < 6; ++k)
			{
				const int32 i = Shots_PickPerson(People, { EHuntRole::Crew }, Used);
				if (i == INDEX_NONE) break;
				Hunt->StagePerson(i, Cart->GetHaulSlotM(k), AlongYaw, EHuntState::Duty, k < 4 ? EHuntAct::CartHaul : EHuntAct::Walk);
				People[i].Duty = k < 4 ? EHuntDuty::Haul : EHuntDuty::Escort;
			}
		}
		else UE_LOG(LogDragon, Warning, TEXT("[HuntShots] %s: no cart, road or dragon"), *Spec.Name);
		Shots_Freeze(Hunt);
	}
	else UE_LOG(LogDragon, Warning, TEXT("[HuntShots] %s: unknown stage %s"), *Spec.Name, *Spec.StageId.ToString());
}

void DragonHuntShots::Hold(UWorld* World, const FDragonHuntShotSpec& Spec, float SinceS)
{
	if (DragonPeopleShots::Hold(World, Spec, SinceS)) return;
	if (DragonHuntShotsM6::Hold(World, Spec, SinceS)) return;
	if (DragonHuntShotsM6b::Hold(World, Spec, SinceS)) return;
	if (DragonHuntShotsM8::Hold(World, Spec, SinceS)) return;
	UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World);
	ADragonPawn* Pawn = Shots_Pawn(World);
	if (!Hunt || !Pawn || Spec.StageId != GShot.StageId || Hunt->GetWorldDef().Camps.Num() == 0) return;
	UDragonRestraintComponent* Rc = Pawn->GetRestraint();
	FDragonHuntProjectiles& Nets = Hunt->GetProjectiles();
	TArray<FHuntPerson>& People = Hunt->GetPeopleMutable();
	TArray<int32> Used;
	// The shots whose people are placed here (net_bloom, capture) place nobody in Stage, so Hold picks afresh.

	if (Spec.StageId == ShotAlert)
	{
		if (SinceS <= 0.f) return;
		if (!GShot.bStaged && !GShot.bLive && SinceS >= 0.05f) { Shots_Live(Hunt); return; }
		if (!GShot.bStaged && GShot.bLive && SinceS >= 0.5f)
		{
			// Everyone Alert and turned to where he hovers; the horn-man blowing "Sighted".
			GShot.bStaged = true;
			const FHuntCampDef& C = Hunt->GetWorldDef().Camps[0];
			Hunt->ForceAlert(C.Id);
			Hunt->GetProjectiles().Reset();   // no net thrown in the live moment
			const FVector DragonM = Pawn->GetPosM();
			for (FHuntPerson& P : People)
			{
				if (P.Camp != 0 || P.IsDown() || P.bInside) continue;
				P.WindUp = 0.f;
				P.YawRad = P.HeadYawRad = Shots_YawTo(P.PosM, DragonM);
			}
			const int32 Horn = Shots_PickPerson(People, { EHuntRole::HornMan }, Used);
			if (Horn != INDEX_NONE && People[Horn].Role == EHuntRole::HornMan)
			{
				Hunt->StagePerson(Horn, People[Horn].PosM, Shots_YawTo(People[Horn].PosM, DragonM), EHuntState::Alert, EHuntAct::HornBlow);
				People[Horn].HornT = 2.5f;
				People[Horn].HornCallNow = EHornCall::Sighted;
			}
			Shots_Freeze(Hunt);
		}
	}
	else if (Spec.StageId == ShotCampDay || Spec.StageId == ShotCampNight)
	{
		// Long enough for the camp's 1 Hz upkeep to light (or not) the braziers and the watch's torch.
		if (!GShot.bFrozen && SinceS >= (Spec.StageId == ShotCampNight ? 1.6f : 1.2f)) Shots_Freeze(Hunt);
	}
	else if (Spec.StageId == ShotNetBloom)
	{
		// Hold the hover exactly where it was posed, then lay the net beside his left wing, still opening.
		// (Every frame to the shutter: he drifted 30 m off the staged net in round 2.)
		if (!Pawn->GetPosM().Equals(GShot.AnchorM, 0.2)) { Pawn->PhotoPose(GShot.AnchorM, GShot.AnchorYawDeg); Pawn->PhotoSpeed(0.f); }
		if (!GShot.bStaged && SinceS >= 0.4f)
		{
			GShot.bStaged = true;
			FVector Root, Tip, Up;
			Pawn->GetWingFrameM(0, Root, Tip, Up);
			const FVector Out = (Tip - Root).GetSafeNormal();
			const FVector NetM = Tip + Out * 9.0 + FVector(0.0, 0.0, 0.5);
			const FVector ThrowerM = Shots_Ground(Hunt->GetTerrain(), NetM + Out * 22.0);
			const FVector VelM = (Tip - NetM).GetSafeNormal() * FDragonHuntProjectiles::HandNetSpeed * 0.8 + FVector(0.0, 0.0, 1.5);
			Nets.StageNet(EHuntGear::HandNet, EHuntNetState::Bloom, NetM, VelM, 0.7f, ERestraintAttach::WingL);
			const int32 Thrower = Shots_PickPerson(People, { EHuntRole::NetThrower }, Used);
			if (Thrower != INDEX_NONE)
			{
				Hunt->StagePerson(Thrower, ThrowerM, Shots_YawTo(ThrowerM, Pawn->GetPosM()), EHuntState::Alert, EHuntAct::Throw);
				People[Thrower].ThrowT = 0.2f;   // in the follow-through
			}
		}
	}
	else if (Spec.StageId == ShotNetDrape)
	{
		if (SinceS <= 0.f) return;   // not released yet: the photo director still holds him
		// 40 m/s held (the shot's script holds no keys, so the speed would bleed off).
		Pawn->PhotoSpeed(40.f);
		if (!GShot.bStaged && SinceS >= 0.1f && Rc)
		{
			GShot.bStaged = true;
			Rc->DebugAdd(ERestraintKind::HandNet, ERestraintAttach::WingL);
			FVector Root, Tip, Up;
			Pawn->GetWingFrameM(0, Root, Tip, Up);
			Nets.StageNet(EHuntGear::HandNet, EHuntNetState::Drape, FMath::Lerp(Root, Tip, 0.6), FVector::ZeroVector, 1.f, ERestraintAttach::WingL);
		}
	}
	else if (Spec.StageId == ShotKnockdown)
	{
		// The air-burst's flash a quarter second before the shutter (light and smoke only: the men are staged).
		if (!GShot.bFlash && SinceS >= Spec.SettleS - 0.25f)
		{
			GShot.bFlash = true;
			// In the AIR (the mercy fuse bursts it 3 m up): the air-burst's own effect and its flash, no ground fire.
			const FVector At = (GShot.AnchorM + FVector(0.0, 0.0, 3.0)) * DragonUnits::M;
			if (ADragonFX* FX = ADragonFX::Get(World)) FX->PlasmaBlast(At, FVector::UpVector, true, 300.f);
			UDragonHuntSubsystem::AirBurstFlash(World, At);
		}
	}
	else if (Spec.StageId == ShotCapture)
	{
		if (SinceS <= 0.f) return;
		// One live frame so the hunt samples him where he stands (the drape needs his hit volume), then stage.
		if (!GShot.bStaged && !GShot.bLive && SinceS >= 0.05f) { Shots_Live(Hunt); return; }
		if (!GShot.bStaged && GShot.bLive && SinceS >= 0.25f)
		{
			GShot.bStaged = true;
			const FVector D = Pawn->GetPosM();
			for (int32 k = 0; k < 4; ++k)
			{
				const int32 i = Shots_PickPerson(People, { EHuntRole::ThrowNetter, EHuntRole::LagLeader, EHuntRole::Crew }, Used);
				if (i == INDEX_NONE) break;
				const float A = FMath::DegreesToRadians(45.f + 90.f * k);
				const FVector At = D + FVector(FMath::Cos(A) * 5.5, FMath::Sin(A) * 5.5, 0.0);
				Hunt->StagePerson(i, At, Shots_YawTo(At, D), EHuntState::Alert, EHuntAct::Brace);
			}
			if (Rc)
			{
				Rc->DebugAdd(ERestraintKind::ThrowNet, ERestraintAttach::Body);
				Rc->DebugAdd(ERestraintKind::ThrowNet, ERestraintAttach::Body);
			}
			const FHuntDragonGeometry& G = Hunt->GetGeometry();
			const FVector Body = G.bValid ? G.BodyM : D + FVector(0.0, 0.0, 1.45);
			Nets.StageNet(EHuntGear::ThrowNet, EHuntNetState::Drape, Body, FVector::ZeroVector, 1.f, ERestraintAttach::Body);
			Nets.StageNet(EHuntGear::ThrowNet, EHuntNetState::Drape, Body + FVector(0.0, 0.0, 0.4), FVector::ZeroVector, 1.f, ERestraintAttach::Body);
			if (Rc && !Rc->IsStruggling()) Rc->BeginStruggle();
			Shots_Freeze(Hunt);
		}
	}
	else if (Spec.StageId == ShotHudThreats)
	{
		if (SinceS <= 0.f) return;
		// Live long enough for the encounter to evaluate its stage (every 0.5 s) with him hovering low: Pin.
		if (!GShot.bStaged && !GShot.bLive && SinceS >= 0.05f) { Shots_Live(Hunt); return; }
		if (!GShot.bStaged && GShot.bLive && SinceS >= 0.9f)
		{
			GShot.bStaged = true;
			Nets.Reset();   // whatever the live moment threw: the shot's two nets are the only ones
			const FHuntDragonGeometry& G = Hunt->GetGeometry();
			const FVector Body = G.bValid ? G.BodyM : Pawn->GetPosM() + FVector(0.0, 0.0, 1.45);
			const FVector D1 = FVector(0.55, 0.75, 0.2).GetSafeNormal();     // from the south-east, a little below
			const FVector D2 = FVector(-0.8, 0.45, 0.15).GetSafeNormal();    // from the south-west
			const float V = FDragonHuntProjectiles::HandNetSpeed;
			Nets.StageNet(EHuntGear::HandNet, EHuntNetState::Flight, Body + D1 * (V * 1.6), -D1 * V, 0.f, ERestraintAttach::WingL);
			Nets.StageNet(EHuntGear::HandNet, EHuntNetState::Bloom, Body + D2 * (V * 0.9), -D2 * V, 0.3f, ERestraintAttach::WingR);
			UE_LOG(LogDragon, Display, TEXT("[HuntShots] hud_threats stage=%s"), ANSI_TO_TCHAR(DragonCore::Hunt::StageName(Hunt->GetStage())));
			Shots_Freeze(Hunt);
		}
	}
}

void DragonHuntShots::Finish(UWorld* World)
{
	DragonPeopleShots::Finish(World);
	DragonHuntShotsM6::Finish(World);
	DragonHuntShotsM6b::Finish(World);
	DragonHuntShotsM8::Finish(World);
	UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World);
	ADragonPawn* Pawn = Shots_Pawn(World);
	if (Pawn) Shots_ClearDragon(Pawn);
	if (Hunt && Hunt->GetWorldDef().Camps.Num() > 0)
	{
		// A cart placed on the road for the shot reads as Parked; Stop marks it moved, so ResetCamp puts a
		// fresh one back in the camp.
		if (ADragonCageCart* Cart = Hunt->GetCart(Hunt->GetWorldDef().Camps[0].Id))
			if (FVector::Dist2D(Cart->GetActorLocation() / DragonUnits::M, Cart->GetDef().PosM) > 1.0) Cart->Stop();
		Hunt->SetFrozen(false);
		Hunt->ResetCamp();
		// -AutoShot keeps the camp calm and still between staged shots (UDragonHuntSubsystem::SpawnStaticSites).
		if (FParse::Param(FCommandLine::Get(), TEXT("AutoShot"))) Hunt->SetFrozen(true);
	}
	if (UDragonUISubsystem* UI = UDragonUISubsystem::Get(World))
		if (UI->GetTop() == EDragonScreen::Taken) UI->Pop();
	UE_LOG(LogDragon, Display, TEXT("[HuntShots] finish %s"), *GShot.StageId.ToString());
	GShot = FShotState();
}
