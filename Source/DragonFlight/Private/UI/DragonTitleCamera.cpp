#include "UI/DragonTitleCamera.h"
#include "UI/DragonUITune.h"
#include "DragonFlight.h"
#include "DragonFlightModel.h"
#include "DragonPawn.h"
#include "DragonSky.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/DirectionalLightComponent.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"

// The title flyover: the dragon is flown by his own scripted input (the photo director's
// FDragonScript), so the flight is the real flight model, never an animation; the cameras only
// watch. Two camera actors take turns so every cut is a SetViewTargetWithBlend between them.

namespace
{
	constexpr float M = DragonUnits::M;

	/** Horizontal field of view for a lens on a 36 mm sensor. */
	float LensFov(float Mm) { return FMath::RadiansToDegrees(2.f * FMath::Atan(18.f / Mm)); }

	float Tune(const TCHAR* Key, float Default) { return FDragonUITune::F(FName(Key), Default); }

	/** Ground (or sea) under a point, metres. */
	float FloorAtM(const ADragonPawn* Pawn, float X, float Y)
	{
		return Pawn ? FMath::Max(Pawn->SolidAtM(X, Y), 0.f) : 0.f;
	}

	FVector Flat(const FVector& V)
	{
		const FVector F(V.X, V.Y, 0.0);
		return F.IsNearlyZero() ? FVector(1.0, 0.0, 0.0) : F.GetSafeNormal();
	}
}

ADragonTitleCamera::ADragonTitleCamera()
{
	PrimaryActorTick.bCanEverTick = true;
	// After the pawn has moved this frame, so the camera never trails him by a frame.
	PrimaryActorTick.TickGroup = TG_PostPhysics;
	PrimaryActorTick.bTickEvenWhenPaused = false;
	if (UCameraComponent* C = GetCameraComponent()) C->bConstrainAspectRatio = false;
}

ADragonTitleCamera* ADragonTitleCamera::Get(const UObject* WorldContext)
{
	UWorld* World = WorldContext ? WorldContext->GetWorld() : nullptr;
	if (!World) return nullptr;
	for (TActorIterator<ADragonTitleCamera> It(World); It; ++It)
	{
		if (IsValid(*It)) return *It;
	}
	return nullptr;
}

ADragonTitleCamera* ADragonTitleCamera::Begin(UWorld* World, const FVector& InOrbitCentreM, float InOrbitRadiusM, float InOrbitAglM)
{
	if (!World) return nullptr;
	ADragonTitleCamera* Self = Get(World);
	if (!Self)
	{
		FActorSpawnParameters P;
		P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		P.ObjectFlags |= RF_Transient;
		Self = World->SpawnActor<ADragonTitleCamera>(ADragonTitleCamera::StaticClass(), FTransform::Identity, P);
		if (!Self) return nullptr;
		Self->Other = World->SpawnActor<ACameraActor>(ACameraActor::StaticClass(), FTransform::Identity, P);
		if (Self->Other && Self->Other->GetCameraComponent()) Self->Other->GetCameraComponent()->bConstrainAspectRatio = false;
	}
	Self->OrbitCentreM = FVector(InOrbitCentreM.X, InOrbitCentreM.Y, 0.0);
	Self->OrbitRadiusM = InOrbitRadiusM;
	Self->OrbitAglM = InOrbitAglM;
	Self->bFlying = true;
	Self->Shot = 0;
	Self->ShotT = 0.f;
	Self->SkimT = -1.f;
	Self->bSkimmedThisLap = false;
	Self->bHaveLast = false;

	// Put him on the orbit, heading along it, at cruise: the first frame is already the flyover.
	if (ADragonPawn* Pawn = Self->GetPawn())
	{
		const FVector StartM = Self->OrbitCentreM + FVector(Self->OrbitRadiusM, 0.0, 0.0);
		const float Floor = FloorAtM(Pawn, StartM.X, StartM.Y);
		// Centre to the right of the heading: the orbit turns right (UE yaw increasing).
		Pawn->PhotoPose(FVector(StartM.X, StartM.Y, Floor + Self->OrbitAglM), 90.f);
		Pawn->PhotoSpeed(FDragonFlightModel::SPEED_CRUISE);
		Self->AddTickPrerequisiteActor(Pawn);
		Self->LastPosM = Pawn->GetPosM();
		Self->VelM = FVector(0.0, FDragonFlightModel::SPEED_CRUISE, 0.0);
		Self->bHaveLast = true;
	}
	Self->CopyLookFromPawn();

	Self->ActiveCam = 0;
	Self->CamShot[0] = Self->Held >= 0 ? Self->Held : 0;
	Self->Shot = Self->CamShot[0];
	Self->UpdateCamera(0, 0.f, true);
	if (APlayerController* PC = Self->GetPC()) PC->SetViewTarget(Self);
	UE_LOG(LogDragon, Log, TEXT("[UI] title camera: orbit (%.0f, %.0f) m, r %.0f m, %.0f m above ground"), Self->OrbitCentreM.X, Self->OrbitCentreM.Y, Self->OrbitRadiusM, Self->OrbitAglM);
	return Self;
}

void ADragonTitleCamera::BeginPlay()
{
	Super::BeginPlay();
}

void ADragonTitleCamera::End(bool bBlend)
{
	bFlying = false;
	APlayerController* PC = GetPC();
	if (ADragonPawn* Pawn = GetPawn())
	{
		// Let go of his controls: the player (or a load, or a chapter) flies him from here.
		Pawn->SetScript(ADragonPawn::FDragonScript());
		if (PC) PC->SetViewTargetWithBlend(Pawn, bBlend ? 1.f : 0.f, VTBlend_EaseInOut, 2.f);
	}
	if (Other) Other->Destroy();
	Other = nullptr;
	Destroy();
}

void ADragonTitleCamera::HoldShot(int32 ShotType)
{
	Held = ShotType >= 0 ? FMath::Clamp(ShotType, 0, 3) : -1;
	if (Held < 0) return;
	// A held shot is a gallery frame: no blend in progress, the active camera snapped onto it.
	CamShot[ActiveCam] = Held;
	Shot = Held;
	ShotT = 0.f;
	UpdateCamera(ActiveCam, 0.f, true);
	if (APlayerController* PC = GetPC()) PC->SetViewTarget(Cam(ActiveCam));
}

ACameraActor* ADragonTitleCamera::Cam(int32 Index) const
{
	return Index == 0 ? const_cast<ADragonTitleCamera*>(this) : Other.Get();
}

ADragonPawn* ADragonTitleCamera::GetPawn() const
{
	const APlayerController* PC = GetPC();
	return PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
}

APlayerController* ADragonTitleCamera::GetPC() const
{
	UWorld* World = GetWorld();
	return World ? World->GetFirstPlayerController() : nullptr;
}

void ADragonTitleCamera::CopyLookFromPawn()
{
	// The pawn's camera carries the game's post-process look (exposure, grading); the title
	// cameras wear the same so the cut to flight does not change the picture.
	const ADragonPawn* Pawn = GetPawn();
	const UCameraComponent* Source = Pawn ? Pawn->FindComponentByClass<UCameraComponent>() : nullptr;
	if (!Source) return;
	for (int32 i = 0; i < 2; ++i)
	{
		if (ACameraActor* C = Cam(i))
		{
			if (UCameraComponent* Dest = C->GetCameraComponent())
			{
				Dest->PostProcessSettings = Source->PostProcessSettings;
				Dest->PostProcessBlendWeight = Source->PostProcessBlendWeight;
			}
		}
	}
}

void ADragonTitleCamera::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!bFlying) return;
	const float Dt = FMath::Min(DeltaSeconds, 0.1f);
	FlyPawn(Dt);

	// The shot cycle: every ShotSeconds the other camera takes the next shot and the view blends to it.
	ShotT += Dt;
	if (Held < 0 && ShotT >= ShotSeconds)
	{
		ShotT = 0.f;
		PlaceShot((Shot + 1) % 4, false);
	}
	UpdateCamera(0, Dt, false);
	if (Other) UpdateCamera(1, Dt, false);
}

void ADragonTitleCamera::PlaceShot(int32 ShotType, bool bSnap)
{
	const int32 Next = (Other && !bSnap) ? 1 - ActiveCam : ActiveCam;
	CamShot[Next] = ShotType;
	Shot = ShotType;
	UpdateCamera(Next, 0.f, true);
	APlayerController* PC = GetPC();
	if (PC && Cam(Next))
	{
		if (bSnap || Next == ActiveCam) PC->SetViewTarget(Cam(Next));
		else PC->SetViewTargetWithBlend(Cam(Next), BlendSeconds, VTBlend_EaseInOut, 2.f);
	}
	ActiveCam = Next;
	// The low water chase wants him low over the water: the skim is timed to it when it can be.
	if (ShotType == 2) bSkimmedThisLap = false;
}

void ADragonTitleCamera::FlyPawn(float Dt)
{
	ADragonPawn* Pawn = GetPawn();
	if (!Pawn || Dt <= 0.f) return;

	const FVector PosM = Pawn->GetPosM();
	if (bHaveLast)
	{
		const FVector Raw = (PosM - LastPosM) / Dt;
		// A teleport (a load under a veil) is not a velocity.
		if (Raw.Size() < 400.f) VelM = FMath::Lerp(VelM, Raw, FMath::Clamp(Dt * 6.f, 0.f, 1.f));
	}
	LastPosM = PosM;
	bHaveLast = true;

	// --- around the orbit (yaw) ----------------------------------------------------------------
	const FVector2D ToCentre(OrbitCentreM.X - PosM.X, OrbitCentreM.Y - PosM.Y);
	const float R = FMath::Max((float)ToCentre.Size(), 1.f);
	const FVector2D Inward = ToCentre / R;
	// Centre on his right: the heading is the inward vector turned 90 degrees left.
	const FVector2D Along(Inward.Y, -Inward.X);
	const float RadiusErr = (R - OrbitRadiusM) / OrbitRadiusM;
	const float Correction = FMath::Clamp(RadiusErr * Tune(TEXT("Title.RadiusGain"), 1.5f), -0.6f, 0.6f);
	const float WantYaw = FMath::Atan2(Along.Y, Along.X) + Correction;
	const FVector2D V2(VelM.X, VelM.Y);
	const float HaveYaw = V2.SizeSquared() > 4.f ? FMath::Atan2(V2.Y, V2.X) : FMath::DegreesToRadians(Pawn->GetActorRotation().Yaw);
	const float YawErr = FMath::FindDeltaAngleRadians(HaveYaw, WantYaw);
	// Script.Turn is "+ left"; the orbit turns right, so the feed-forward and the error are negated.
	const float Turn = -(Tune(TEXT("Title.TurnFF"), 0.05f) + Tune(TEXT("Title.TurnKp"), 1.2f) * YawErr);

	// --- height above ground (a P-controller with damping) -------------------------------------
	const FVector Fwd = Flat(FVector(VelM.X, VelM.Y, 0.0));
	float Floor = FloorAtM(Pawn, PosM.X, PosM.Y);
	// Look ahead: cliffs come at 55 m/s.
	Floor = FMath::Max(Floor, FloorAtM(Pawn, PosM.X + Fwd.X * 150.f, PosM.Y + Fwd.Y * 150.f));
	Floor = FMath::Max(Floor, FloorAtM(Pawn, PosM.X + Fwd.X * 300.f, PosM.Y + Fwd.Y * 300.f) - 40.f);

	// Lap bookkeeping for the once-a-lap water skim.
	const float Angle = FMath::Atan2(-Inward.Y, -Inward.X);
	LapT += FMath::Abs(FMath::FindDeltaAngleRadians(PrevAngle, Angle));
	PrevAngle = Angle;
	if (LapT >= 2.f * PI)
	{
		LapT = 0.f;
		bSkimmedThisLap = false;
	}
	const bool bOverWater = Pawn->SolidAtM(PosM.X, PosM.Y) < -2.f && Pawn->SolidAtM(PosM.X + Fwd.X * 200.f, PosM.Y + Fwd.Y * 200.f) < -2.f;
	if (SkimT < 0.f && !bSkimmedThisLap && bOverWater)
	{
		SkimT = 0.f;
		bSkimmedThisLap = true;
	}
	float TargetAgl = OrbitAglM;
	if (SkimT >= 0.f)
	{
		SkimT += Dt;
		// Down to the water and along it; the climb back is just the normal target again. Land
		// coming up ahead ends the skim at once.
		if (SkimT <= Tune(TEXT("Title.SkimSeconds"), 6.f) && bOverWater) TargetAgl = Tune(TEXT("Title.SkimAgl"), 7.f);
		else SkimT = -1.f;
	}
	const float WantZ = Floor + TargetAgl;
	const float Vertical = FMath::Clamp((WantZ - (float)PosM.Z) * Tune(TEXT("Title.AglKp"), 0.025f) - (float)VelM.Z * Tune(TEXT("Title.AglKd"), 0.04f), -1.f, 1.f);

	// --- speed: hold cruise --------------------------------------------------------------------
	const float Speed = (float)V2.Size();
	const float Move = Speed < FDragonFlightModel::SPEED_CRUISE - 6.f ? 0.4f : Speed > FDragonFlightModel::SPEED_CRUISE + 10.f ? -0.3f : 0.f;

	ADragonPawn::FDragonScript S;
	S.bOn = true;
	S.Turn = FMath::Clamp(Turn, -1.f, 1.f);
	S.Vertical = Vertical;
	S.Move = Move;
	Pawn->SetScript(S);
}

void ADragonTitleCamera::UpdateCamera(int32 Index, float Dt, bool bSnap)
{
	ACameraActor* C = Cam(Index);
	ADragonPawn* Pawn = GetPawn();
	if (!C || !Pawn) return;

	const FVector PCm = Pawn->GetActorLocation();
	const FVector PosM = Pawn->GetPosM();
	const FVector Fwd = Flat(VelM);
	const FVector Right(-Fwd.Y, Fwd.X, 0.0);
	const FVector2D ToCentre(OrbitCentreM.X - PosM.X, OrbitCentreM.Y - PosM.Y);
	const float InSide = (ToCentre.X * Right.X + ToCentre.Y * Right.Y) >= 0.0 ? 1.f : -1.f;
	FVector WantCm = PCm;
	FVector LookCm = PCm + VelM * M * 0.25f;
	float Fov = 60.f;
	float Lag = 0.6f;

	switch (CamShot[Index])
	{
	case 0:
		// Wide crane: far behind and above, a 28 mm frame that holds the coast with him in it.
		WantCm = PCm - Fwd * (420.f * M) + FVector(0.0, 0.0, 60.f * M);
		Fov = LensFov(28.f);
		Lag = 0.9f;
		break;
	case 1:
		// Side track from inside the turn: the bank shows his back and the spread wings. 85 mm.
		WantCm = PCm + Right * InSide * (90.f * M) + Fwd * (12.f * M) + FVector(0.0, 0.0, 6.f * M);
		Fov = LensFov(85.f);
		Lag = 0.35f;
		break;
	case 2:
	{
		// Low water chase: just over the surface behind him, looking up when he is high.
		WantCm = PCm - Fwd * (35.f * M);
		const float FloorM = FloorAtM(Pawn, WantCm.X / M, WantCm.Y / M);
		const float Agl = (float)PosM.Z - FloorAtM(Pawn, PosM.X, PosM.Y);
		// Rising with him (Title.ChaseRise of his height above 4 m): at 0.35 the camera stayed low
		// and looked up, framing him against plain sky; near his own height the horizon runs behind
		// him (art direction round 2, item 18).
		WantCm.Z = (FloorM + Tune(TEXT("Title.ChaseLowM"), 2.f) + FMath::Max(0.f, Agl - 4.f) * Tune(TEXT("Title.ChaseRise"), 1.f)) * M;
		Fov = LensFov(30.f);
		Lag = 0.25f;
		break;
	}
	default:
	{
		// Against the sun: the camera on the far side so he crosses the disc.
		FVector ToSun(0.0, 0.0, 1.0);
		float Elev = 10.f;
		if (const ADragonSky* Sky = ADragonSky::Get(this))
		{
			if (Sky->Sun) ToSun = -Sky->Sun->GetForwardVector();
			Elev = Sky->GetSunElevation();
		}
		const FVector SunFlat = Flat(ToSun);
		const float Dist = 170.f;
		WantCm = PCm - SunFlat * (Dist * M);
		WantCm.Z = PCm.Z - Dist * FMath::Tan(FMath::DegreesToRadians(FMath::Clamp(Elev, 0.f, 25.f))) * M;
		LookCm = PCm;
		Fov = LensFov(50.f);
		Lag = 0.5f;
		break;
	}
	}

	// Never inside a hill or under the sea.
	const float GroundM = FloorAtM(Pawn, WantCm.X / M, WantCm.Y / M);
	WantCm.Z = FMath::Max(WantCm.Z, (GroundM + 1.5f) * M);

	if (bSnap || CamPos[Index].IsZero())
	{
		CamPos[Index] = WantCm;
		CamLook[Index] = LookCm;
	}
	else
	{
		// Exponential follow: a crane operator's lag, the same at any frame rate.
		const float A = 1.f - FMath::Exp(-Dt / FMath::Max(Lag, 0.05f));
		const float L = 1.f - FMath::Exp(-Dt / 0.15f);
		CamPos[Index] = FMath::Lerp(CamPos[Index], WantCm, A);
		CamLook[Index] = FMath::Lerp(CamLook[Index], LookCm, L);
	}
	C->SetActorLocationAndRotation(CamPos[Index], (CamLook[Index] - CamPos[Index]).Rotation());
	if (UCameraComponent* Comp = C->GetCameraComponent()) Comp->SetFieldOfView(Fov);
}
