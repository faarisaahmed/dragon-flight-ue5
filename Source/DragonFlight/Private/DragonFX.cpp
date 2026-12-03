#include "DragonFX.h"
#include "DragonFlight.h"
#include "DragonSky.h"
#include "DragonRegistry.h"
#include "DragonLook.h"
#include "HAL/PlatformTime.h"
#include "Components/StaticMeshComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/DecalComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "Camera/PlayerCameraManager.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "ProceduralMeshComponent.h"

namespace
{
	const TCHAR* GlowPath = TEXT("/Game/World/Materials/M_FxGlow.M_FxGlow");
	const TCHAR* SmokePath = TEXT("/Game/World/Materials/M_FxSmoke.M_FxSmoke");
	const TCHAR* CorePath = TEXT("/Game/World/Materials/M_PlasmaCore.M_PlasmaCore");
	const TCHAR* ScorchPath = TEXT("/Game/World/Materials/M_Scorch.M_Scorch");

	// M3: the spark is white-gold with a copper fringe (STORY_BIBLE §3.3); -OldLook restores the fan's.
	// Resolved at use, so a DF.Look.Reload shows at the next shot. (The old names are kept so the
	// effect code below reads as before: Hot = the heart, Blue = the core, Violet = the fringe.)
	#define PlasmaHot (FDragonLook::SparkLook().Hot)
	#define PlasmaBlue (FDragonLook::SparkLook().Core)
	#define PlasmaViolet (FDragonLook::SparkLook().Fringe)
	const FLinearColor FireOrange(1.f, 0.42f, 0.10f);
	const FLinearColor FireDeep(0.75f, 0.16f, 0.03f);
}

ADragonFX::ADragonFX()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PostUpdateWork;   // after the camera has moved
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

ADragonFX* ADragonFX::Get(const UObject* WorldContext)
{
	UWorld* W = WorldContext ? WorldContext->GetWorld() : nullptr;
	if (!W) return nullptr;
	if (const UDragonRegistry* R = UDragonRegistry::Get(W)) if (ADragonFX* F = R->GetFX()) return F;
	TActorIterator<ADragonFX> It(W);
	if (It) return *It;
	FActorSpawnParameters SP;
	SP.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	return W->SpawnActor<ADragonFX>(ADragonFX::StaticClass(), FTransform::Identity, SP);
}

void ADragonFX::BeginPlay()
{
	Super::BeginPlay();
	Plane = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane"));
	GlowMat = LoadObject<UMaterialInterface>(nullptr, GlowPath);
	SmokeMat = LoadObject<UMaterialInterface>(nullptr, SmokePath);
	CoreMat = LoadObject<UMaterialInterface>(nullptr, CorePath);
	ScorchMat = LoadObject<UMaterialInterface>(nullptr, ScorchPath);
	if (!GlowMat) UE_LOG(LogDragon, Warning, TEXT("FX: %s missing - run the builder (materials)"), GlowPath);
	Seed = (uint32)(FPlatformTime::Cycles() | 1);
}

int32 ADragonFX::Acquire(EDragonPuff Kind)
{
	// Reuse a free slot of the same kind (its material instance fits), else make one.
	for (int32 i = Free.Num() - 1; i >= 0; --i)
	{
		const int32 S = Free[i];
		if (SlotKind[S] == (uint8)Kind) { Free.RemoveAtSwap(i); return S; }
	}
	if (!Plane) return -1;
	UMaterialInterface* Base = Kind == EDragonPuff::Glow ? GlowMat.Get() : SmokeMat.Get();
	if (!Base) return -1;
	UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this, NAME_None, RF_Transient);
	C->SetStaticMesh(Plane);
	C->SetMobility(EComponentMobility::Movable);
	C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	C->SetCastShadow(false);
	C->bAffectDistanceFieldLighting = false;
	C->SetAbsolute(true, true, true);
	C->SetupAttachment(RootComponent);
	C->RegisterComponent();
	UMaterialInstanceDynamic* MID = UMaterialInstanceDynamic::Create(Base, this);
	C->SetMaterial(0, MID);
	Slots.Add(C); SlotMIDs.Add(MID); SlotKind.Add((uint8)Kind);
	return Slots.Num() - 1;
}

void ADragonFX::Release(int32 Slot)
{
	if (!Slots.IsValidIndex(Slot)) return;
	Slots[Slot]->SetVisibility(false);
	Free.Add(Slot);
}

void ADragonFX::Spawn(const FDragonPuff& P)
{
	const bool bHunt = P.Channel == 1;
	const int32 Cap = bHunt ? MaxHuntPuffs : MaxPuffs;
	if ((bHunt ? HuntLive : Live.Num() - HuntLive) >= Cap)
	{
		// Make room in this channel only: its oldest (by share of life) goes. With no hunt puffs this is
		// the pre-M2 eviction exactly (channel 0 against MaxPuffs).
		int32 Oldest = INDEX_NONE; float Most = -1.f;
		for (int32 i = 0; i < Live.Num(); ++i)
		{
			if ((Live[i].P.Channel == 1) != bHunt) continue;
			const float A = Live[i].P.Age / Live[i].P.Life;
			if (A > Most) { Most = A; Oldest = i; }
		}
		if (Oldest == INDEX_NONE) return;
		if (Live[Oldest].P.Channel == 1) --HuntLive;
		Release(Live[Oldest].Slot);
		Live.RemoveAtSwap(Oldest);
	}
	const int32 S = Acquire(P.Kind);
	if (S < 0) return;
	FLive L; L.P = P; L.Slot = S;
	if (SlotMIDs[S]) SlotMIDs[S]->SetScalarParameterValue(TEXT("Seed"), Rand() * 100.f);
	Live.Add(L);
	if (bHunt) ++HuntLive;
}

void ADragonFX::Tick(float Dt)
{
	Super::Tick(Dt);
	const APlayerController* PC = GetWorld()->GetFirstPlayerController();
	if (!PC || !PC->PlayerCameraManager) return;
	const FVector Cam = PC->PlayerCameraManager->GetCameraLocation();
	const FVector CamUp = PC->PlayerCameraManager->GetCameraRotation().Quaternion().GetUpVector();
	FVector Wind = FVector::ZeroVector;
	float SkyLight = 1.f;
	if (const ADragonSky* Sky = ADragonSky::Get(this))
	{
		Wind = Sky->GetWind();
		// Smoke is lit by the sky: grey by day, near black at night.
		SkyLight = FMath::Clamp((Sky->GetSunElevation() + 6.f) / 18.f, 0.08f, 1.f) * (1.f - 0.5f * Sky->GetWeatherState().SunDim);
	}

	for (int32 i = Live.Num() - 1; i >= 0; --i)
	{
		FDragonPuff& P = Live[i].P;
		P.Age += Dt;
		if (P.Age >= P.Life) { if (P.Channel == 1) --HuntLive; Release(Live[i].Slot); Live.RemoveAtSwap(i); continue; }
		const float T = P.Age / P.Life;
		P.Vel *= FMath::Exp(-P.Drag * Dt);
		P.Vel.Z += (P.Buoyancy - P.Gravity) * Dt;
		// Smoke rides the wind once it has slowed.
		if (P.Kind == EDragonPuff::Smoke) P.Vel += (Wind - P.Vel) * FMath::Min(1.f, 0.4f * Dt) * FMath::Clamp(T * 3.f, 0.f, 1.f);
		P.Pos += P.Vel * Dt;

		const float Size = FMath::Lerp(P.Size0, P.Size1, FMath::Pow(T, P.GrowPow));
		const float In = P.FadeIn > 0.f ? FMath::Clamp(T / P.FadeIn, 0.f, 1.f) : 1.f;
		const float Out = 1.f - FMath::SmoothStep(0.45f, 1.f, T);
		const float Fade = In * Out * P.Intensity;
		FLinearColor C = FMath::Lerp(P.Colour0, P.Colour1, T);
		if (P.Kind != EDragonPuff::Glow) C = C * SkyLight;

		UStaticMeshComponent* Comp = Slots[Live[i].Slot];
		// Face the camera; streaks lie along their velocity.
		const FVector ToCam = (Cam - P.Pos).GetSafeNormal();
		FVector Along = P.LengthCm > 0.f ? P.Axis : P.Stretch > 0.f && !P.Vel.IsNearlyZero() ? P.Vel.GetSafeNormal() : CamUp.RotateAngleAxis(P.Spin * P.Age * 57.3f, ToCam);
		const FMatrix R = FRotationMatrix::MakeFromZX(ToCam, Along);
		const float Len = P.LengthCm > 0.f ? P.LengthCm : P.Stretch > 0.f ? FMath::Max(Size, Size + P.Vel.Size() * P.Stretch) : Size;
		// The engine plane is 100 cm square.
		Comp->SetWorldTransform(FTransform(R.ToQuat(), P.Pos, FVector(Len / 100.f, Size / 100.f, 1.f)));
		Comp->SetVisibility(true);
		if (UMaterialInstanceDynamic* MID = SlotMIDs[Live[i].Slot])
		{
			MID->SetVectorParameterValue(TEXT("Colour"), C);
			MID->SetScalarParameterValue(TEXT("Fade"), Fade);
			MID->SetScalarParameterValue(TEXT("Age"), T);
		}
	}

	for (int32 i = Flashes.Num() - 1; i >= 0; --i)
	{
		FFlash& F = Flashes[i];
		F.Age += Dt;
		const float T = F.Age / F.Life;
		if (T >= 1.f || !F.Light) { if (F.Light) { F.Light->SetVisibility(false); LightPool.Add(F.Light); } Flashes.RemoveAtSwap(i); continue; }
		// A sharp peak, then a long orange tail, with the flicker of fire (lightning: its return strokes).
		const float Env = FMath::Exp(-T * 6.f) * 0.85f + (1.f - T) * 0.15f;
		const float Flick = 0.85f + 0.15f * FMath::Sin(F.Age * 47.f) * FMath::Sin(F.Age * 13.f + 1.f);
		F.Light->SetIntensity(F.bPulse ? F.Peak * BoltPulse(F.Age) : F.Peak * Env * Flick);
		F.Light->SetLightColor(FMath::Lerp(F.C0, F.C1, FMath::Clamp(T * 2.5f, 0.f, 1.f)));
	}

	for (int32 i = 0; i < BoltAge.Num(); ++i)
	{
		if (BoltAge[i] < 0.f) continue;
		BoltAge[i] += Dt;
		const float Pu = BoltPulse(BoltAge[i], 0.22f);
		if (Pu <= 0.f || !BoltMeshes.IsValidIndex(i) || !BoltMeshes[i]) { BoltAge[i] = -1.f; if (BoltMeshes.IsValidIndex(i) && BoltMeshes[i]) BoltMeshes[i]->SetVisibility(false); continue; }
		for (int32 m = 0; m < 2; ++m)
			if (UMaterialInstanceDynamic* MID = BoltMIDs.IsValidIndex(i * 2 + m) ? BoltMIDs[i * 2 + m].Get() : nullptr) MID->SetScalarParameterValue(TEXT("Fade"), Pu);
	}

	for (int32 i = Marks.Num() - 1; i >= 0; --i)
	{
		FMark& K = Marks[i];
		K.Age += Dt;
		if (!K.Decal || K.Age > 75.f) { if (K.Decal) K.Decal->DestroyComponent(); Marks.RemoveAtSwap(i); continue; }
		if (K.MID)
		{
			K.MID->SetScalarParameterValue(TEXT("Fade"), 1.f - FMath::SmoothStep(45.f, 75.f, K.Age));
			K.MID->SetScalarParameterValue(TEXT("Glow"), FMath::Exp(-K.Age * 0.35f));   // embers cooling
		}
	}
}

float ADragonFX::BoltPulse(float AgeS, float Floor)
{
	// a stroke is several return strokes down one ionised channel: 0, 0.1 and 0.2 s here, each flaring and dying in ~0.05 s
	if (AgeS < 0.f || AgeS > 0.36f) return 0.f;
	auto Stroke = [AgeS](float T0, float A) { const float X = AgeS - T0; return X < 0.f ? 0.f : A * FMath::Exp(-X * 30.f); };
	const float V = Stroke(0.f, 1.f) + Stroke(0.1f, 0.85f) + Stroke(0.2f, 0.6f);
	return FMath::Min(1.f, FMath::Max(V, Floor * (1.f - AgeS / 0.36f)));
}

void ADragonFX::Flash(const FVector& At, float Candelas, float RadiusCm, float Life, const FLinearColor& C0, const FLinearColor& C1, bool bBoltPulse)
{
	UPointLightComponent* L = nullptr;
	if (LightPool.Num()) L = LightPool.Pop();
	else
	{
		L = NewObject<UPointLightComponent>(this, NAME_None, RF_Transient);
		L->SetMobility(EComponentMobility::Movable);
		L->SetIntensityUnits(ELightUnits::Candelas);
		L->SetCastShadows(false);
		L->SetAbsolute(true, true, true);
		L->SetupAttachment(RootComponent);
		L->RegisterComponent();
	}
	if (Flashes.Num() > 6) { Flashes[0].Life = 0.f; }   // keep the light count small
	L->SetWorldLocation(At);
	L->SetAttenuationRadius(RadiusCm);
	L->SetSourceRadius(RadiusCm * 0.02f);
	L->SetLightColor(C0);
	L->SetIntensity(Candelas);
	L->SetVisibility(true);
	FFlash F; F.Light = L; F.Life = Life; F.Peak = Candelas; F.C0 = C0; F.C1 = C1; F.bPulse = bBoltPulse;
	Flashes.Add(F);
}

void ADragonFX::Scorch(const FVector& At, const FVector& Normal, float RadiusCm)
{
	if (!ScorchMat) return;
	UDecalComponent* D = NewObject<UDecalComponent>(this, NAME_None, RF_Transient);
	D->SetAbsolute(true, true, true);
	D->SetupAttachment(RootComponent);
	D->RegisterComponent();
	UMaterialInstanceDynamic* MID = UMaterialInstanceDynamic::Create(ScorchMat, this);
	MID->SetScalarParameterValue(TEXT("Seed"), Rand() * 100.f);
	D->SetDecalMaterial(MID);
	// A decal projects along its X axis: point it into the ground.
	D->SetWorldLocationAndRotation(At, (-Normal).Rotation() + FRotator(0.f, 0.f, Rand() * 360.f));
	D->DecalSize = FVector(RadiusCm * 0.6f, RadiusCm, RadiusCm);
	D->SetFadeScreenSize(0.002f);
	if (Marks.Num() > 24) { Marks[0].Age = 1000.f; }
	FMark K; K.Decal = D; K.MID = MID;
	Marks.Add(K);
}

void ADragonFX::PlasmaMuzzle(const FVector& At, const FVector& Dir)
{
	// (critique round 1: the muzzle read as a beige smoke cloud.) A 0.08 s white-hot flash at the lips,
	// an air-shock ring thrown out round the line of fire, and a few thin copper wisps of heat haze.
	{
		FDragonPuff P;
		P.Kind = EDragonPuff::Glow;
		P.Pos = At + Dir * 30.f;
		P.Vel = Dir * 600.f;
		P.Drag = 6.f; P.Life = 0.08f;
		P.Size0 = 110.f; P.Size1 = 190.f;
		P.Colour0 = PlasmaHot * 7.f; P.Colour1 = PlasmaViolet * 1.2f;
		P.FadeIn = 0.f;
		Spawn(P);
	}
	{
		// the shock ring: a circle of faint, fast puffs in the plane square to the shot
		const FVector Ax = Dir.GetSafeNormal();
		FVector U = FVector::CrossProduct(Ax, FVector::UpVector);
		if (U.SizeSquared() < 1e-4f) U = FVector::CrossProduct(Ax, FVector::RightVector);
		U.Normalize();
		const FVector V = FVector::CrossProduct(Ax, U);
		const FVector C = At + Ax * 160.f;
		for (int32 k = 0; k < 14; ++k)
		{
			const float A = (k + 0.3f * Rand()) * 2.f * PI / 14.f;
			const FVector R = U * FMath::Cos(A) + V * FMath::Sin(A);
			FDragonPuff P;
			P.Kind = EDragonPuff::Smoke;
			P.Pos = C + R * 50.f;
			P.Vel = R * 2200.f + Ax * 300.f;
			P.Drag = 9.f; P.Life = 0.22f;
			P.Size0 = 50.f; P.Size1 = 130.f; P.GrowPow = 0.6f;
			P.Colour0 = FLinearColor(0.92f, 0.93f, 0.95f); P.Colour1 = FLinearColor(0.85f, 0.86f, 0.88f);
			P.Intensity = 0.22f; P.FadeIn = 0.f; P.Spin = Rand() - 0.5f;
			Spawn(P);
		}
	}
	for (int32 k = 0; k < 3; ++k)
	{
		// thin copper haze off the lips (the heat), gone in under a second
		FDragonPuff P;
		P.Kind = EDragonPuff::Smoke;
		P.Pos = At + Dir * (30.f + 40.f * k) + RandDir() * 15.f;
		P.Vel = Dir * (200.f + 100.f * Rand()) + FVector(0, 0, 60.f);
		P.Drag = 2.5f; P.Buoyancy = 60.f;
		P.Life = 0.6f + 0.3f * Rand();
		P.Size0 = 40.f; P.Size1 = 160.f;
		P.Colour0 = FLinearColor(0.42f, 0.30f, 0.22f); P.Colour1 = FLinearColor(0.36f, 0.34f, 0.33f);
		P.Intensity = 0.10f; P.FadeIn = 0.1f; P.Spin = Rand() - 0.5f;
		Spawn(P);
	}
	Flash(At + Dir * 100.f, 30000.f, 2000.f, 0.08f, PlasmaHot, PlasmaViolet);
}

void ADragonFX::PlasmaSkim(const FVector& At, const FVector& Vel, float K)
{
	// Steam flashing off the surface in a line under the bolt, and a rooster tail of spray.
	const FVector Fl = FVector(Vel.X, Vel.Y, 0.f).GetSafeNormal();
	for (int32 k = 0; k < 2; ++k)
	{
		FDragonPuff P;
		P.Kind = EDragonPuff::Smoke;
		P.Pos = At - Fl * (Rand() * 600.f) + FVector(0, 0, 30.f);
		P.Vel = Fl * (300.f + 500.f * Rand()) + FVector((Rand() - 0.5f) * 200.f, (Rand() - 0.5f) * 200.f, 150.f + 250.f * Rand());
		P.Drag = 1.4f; P.Buoyancy = 120.f;
		P.Life = 1.4f + Rand();
		P.Size0 = 120.f; P.Size1 = 500.f + 300.f * Rand();
		P.Colour0 = FLinearColor(0.9f, 0.92f, 0.96f); P.Colour1 = FLinearColor(0.85f, 0.87f, 0.9f);
		P.Intensity = 0.35f * K; P.FadeIn = 0.04f; P.Spin = Rand() - 0.5f;
		Spawn(P);
	}
	if (K > 0.4f)
		for (int32 k = 0; k < 3; ++k)
		{
			FDragonPuff P;
			P.Kind = EDragonPuff::Spray;
			P.Pos = At - Fl * (Rand() * 400.f);
			P.Vel = Fl * (600.f + 600.f * Rand()) + FVector((Rand() - 0.5f) * 400.f, (Rand() - 0.5f) * 400.f, 500.f + 600.f * Rand() * K);
			P.Drag = 0.8f; P.Gravity = 980.f;
			P.Life = 0.7f + 0.4f * Rand();
			P.Size0 = 40.f; P.Size1 = 160.f; P.Stretch = 0.004f;
			P.Colour0 = FLinearColor(0.95f, 0.97f, 1.f); P.Colour1 = FLinearColor(0.9f, 0.92f, 0.95f);
			P.Intensity = 0.7f * K; P.FadeIn = 0.02f;
			Spawn(P);
		}
}

void ADragonFX::PlasmaStreak(const FVector& Head, const FVector& Vel, float Age)
{
	// Redrawn every tick for two frames' life, so it moves with the bolt as one stretched sprite: a thin
	// white-hot core most of the streak's length, a wider copper fringe the whole length, a bloom at the head.
	const float Speed = Vel.Size();
	if (Speed < 1.f) return;
	const FVector Dir = Vel / Speed;
	// (round 2) 12-15 m, not a 45 m tracer: a short white-hot dart
	const float Len = FMath::Clamp(Speed * 0.025f, 300.f, 1400.f) * FMath::Clamp(Age / 0.05f, 0.15f, 1.f);
	// two frames' life whatever the frame rate (a puff is first placed on the FX tick after it spawns, so a
	// fixed 0.034 s could die unseen at 30 fps); the older copies left behind fill the streak's tail
	const float Life = FMath::Max(0.034f, 2.2f * (GetWorld() ? GetWorld()->GetDeltaSeconds() : 0.016f));
	FDragonPuff C;
	C.Kind = EDragonPuff::Glow;
	C.Pos = Head - Dir * (Len * 0.32f);
	C.Axis = Dir; C.LengthCm = Len * 0.64f;
	C.Life = Life; C.FadeIn = 0.f;
	C.Size0 = 75.f; C.Size1 = 55.f;
	C.Colour0 = PlasmaHot * 32.f; C.Colour1 = PlasmaBlue * 16.f;
	Spawn(C);
	FDragonPuff F = C;
	F.Pos = Head - Dir * (Len * 0.5f);
	F.LengthCm = Len;
	F.Size0 = 230.f; F.Size1 = 170.f;
	F.Colour0 = PlasmaViolet * 12.f; F.Colour1 = PlasmaViolet * 5.f;
	Spawn(F);
	// (round 2: the round head read as a generic tracer's ball) the head is only the core's hottest end,
	// drawn along the line of flight
	FDragonPuff B = C;
	B.Pos = Head - Dir * 60.f;
	B.LengthCm = 160.f;
	B.Size0 = 110.f; B.Size1 = 90.f;
	B.Colour0 = PlasmaHot * 26.f; B.Colour1 = PlasmaBlue * 12.f;
	Spawn(B);
}

void ADragonFX::PlasmaTrail(const FVector& From, const FVector& To, const FVector& Vel)
{
	// The wake: overlapping streaks laid along the path, so it reads as one glowing ribbon
	// that thins and fades behind the bolt, with a softer violet haze around it.
	const FVector D = To - From;
	const float Len = D.Size();
	if (Len < 1.f) return;
	const FVector Dir = D / Len;
	const int32 N = FMath::Clamp(FMath::CeilToInt(Len / 600.f), 1, 12);
	for (int32 i = 0; i < N; ++i)
	{
		const float A0 = (float)i / N, A1 = (i + 1.f) / N;
		FDragonPuff P;
		P.Kind = EDragonPuff::Glow;
		P.Pos = FMath::Lerp(From, To, (A0 + A1) * 0.5f);
		P.Axis = Dir; P.LengthCm = Len / N * 1.6f;
		P.Life = 0.045f + Rand() * 0.015f;        // a comet's tail (~30 m behind the streak, round 1): a quick blast, not a beam
		P.Size0 = 110.f; P.Size1 = 30.f; P.GrowPow = 0.8f;
		P.Colour0 = FMath::Lerp(PlasmaBlue, PlasmaViolet, 0.35f + 0.3f * Rand()) * 3.f; P.Colour1 = PlasmaViolet * 0.5f;
		P.FadeIn = 0.f;
		Spawn(P);
		FDragonPuff H = P;
		H.Size0 = 170.f; H.Size1 = 90.f; H.Life = 0.05f; H.LengthCm = Len / N * 1.8f;
		H.Colour0 = PlasmaViolet * 0.7f; H.Colour1 = PlasmaViolet * 0.1f;
		Spawn(H);
	}
	// The odd spark thrown off the bolt.
	if (Rand() < 0.5f)
	{
		FDragonPuff S;
		S.Kind = EDragonPuff::Glow;
		S.Pos = To; S.Vel = Vel * 0.1f + RandDir() * 1200.f; S.Drag = 2.f; S.Gravity = 300.f;
		S.Life = 0.3f + Rand() * 0.3f; S.Size0 = 26.f; S.Size1 = 10.f; S.Stretch = 0.03f;
		S.Colour0 = PlasmaHot * 6.f; S.Colour1 = PlasmaBlue * 2.f; S.FadeIn = 0.f;
		Spawn(S);
	}
}

void ADragonFX::PlasmaBlast(const FVector& At, const FVector& Normal, bool bWater, float RadiusCm)
{
	const FVector Up = Normal.IsNearlyZero() ? FVector::UpVector : Normal.GetSafeNormal();
	const float R = RadiusCm;

	// 1. The flash: blue-white, then the orange of what is burning.
	Flash(At + Up * 300.f, 2.5e6f, R * 9.f, 1.6f, FDragonLook::SparkLook().Light, FireOrange);

	// 2. The plasma ball: a white core bursting into a violet shell.
	for (int32 k = 0; k < 6; ++k)
	{
		FDragonPuff P;
		P.Kind = EDragonPuff::Glow;
		P.Pos = At + Up * (R * 0.15f) + RandDir() * R * 0.08f;
		P.Vel = RandDir() * R * 0.6f;
		P.Drag = 5.f;
		P.Life = 0.5f + 0.15f * Rand();
		P.Size0 = R * 0.45f; P.Size1 = R * (1.6f + 0.4f * Rand()); P.GrowPow = 0.35f;
		P.Colour0 = (k < 2 ? PlasmaHot * 5.f : FMath::Lerp(PlasmaBlue, PlasmaViolet, Rand()) * 4.f); P.Colour1 = PlasmaViolet * 1.2f;
		P.FadeIn = 0.f;
		Spawn(P);
	}
	// 3. Plasma tongues thrown outward.
	for (int32 k = 0; k < 14; ++k)
	{
		FDragonPuff P;
		P.Kind = EDragonPuff::Glow;
		const FVector D = (RandDir() + Up * 0.7f).GetSafeNormal();
		P.Pos = At + D * R * 0.1f;
		P.Vel = D * R * (2.5f + 2.f * Rand());
		P.Drag = 4.5f; P.Gravity = 200.f;
		P.Life = 0.35f + 0.3f * Rand();
		P.Size0 = R * 0.25f; P.Size1 = R * 0.6f; P.Stretch = 0.012f;
		P.Colour0 = FMath::Lerp(PlasmaBlue, PlasmaViolet, Rand()) * 3.5f; P.Colour1 = FireOrange * 1.8f;
		P.FadeIn = 0.f;
		Spawn(P);
	}

	if (bWater)
	{
		// Plasma into water: it flashes the water to steam. A white column bursts up and falls
		// back as rain, a ring of spray races out across the surface, a cloud of steam boils up
		// lit blue from inside for a moment, and the water churns where it went in.
		Flash(At + FVector(0, 0, 150.f), 1.2e6f, R * 7.f, 0.5f, FDragonLook::SparkLook().Light, FLinearColor(0.75f, 0.8f, 0.9f));
		for (int32 k = 0; k < 30; ++k)   // the column
		{
			FDragonPuff P;
			P.Kind = EDragonPuff::Spray;
			const float A = Rand() * 6.2832f, Sp = 0.05f + 0.22f * Rand();
			const FVector D = FVector(FMath::Cos(A) * Sp, FMath::Sin(A) * Sp, 1.f).GetSafeNormal();
			P.Pos = At + FVector(FMath::Cos(A), FMath::Sin(A), 0.f) * R * 0.15f * Rand();
			P.Vel = D * R * (2.0f + 2.2f * Rand());
			P.Drag = 0.5f; P.Gravity = 980.f;
			P.Life = 1.6f + 1.0f * Rand();
			P.Size0 = R * 0.25f; P.Size1 = R * (0.8f + 0.5f * Rand()); P.Stretch = 0.003f;
			P.Colour0 = FLinearColor(0.96f, 0.98f, 1.f); P.Colour1 = FLinearColor(0.9f, 0.92f, 0.95f);
			P.Intensity = 0.85f; P.FadeIn = 0.02f;
			Spawn(P);
		}
		for (int32 k = 0; k < 20; ++k)   // the ring racing out over the water
		{
			FDragonPuff P;
			P.Kind = EDragonPuff::Spray;
			const float A = (k + Rand() * 0.6f) * 6.2832f / 20.f;
			const FVector D(FMath::Cos(A), FMath::Sin(A), 0.f);
			P.Pos = At + D * R * 0.2f + FVector(0, 0, 40.f);
			P.Vel = D * R * (2.2f + 0.8f * Rand()) + FVector(0, 0, R * (0.3f + 0.3f * Rand()));
			P.Drag = 1.6f; P.Gravity = 600.f;
			P.Life = 0.9f + 0.4f * Rand();
			P.Size0 = R * 0.15f; P.Size1 = R * 0.6f; P.Stretch = 0.002f;
			P.Colour0 = FLinearColor(0.95f, 0.97f, 1.f); P.Colour1 = FLinearColor(0.9f, 0.92f, 0.95f);
			P.Intensity = 0.6f; P.FadeIn = 0.02f;
			Spawn(P);
		}
		for (int32 k = 0; k < 16; ++k)   // steam boiling up, lit by the plasma at first
		{
			FDragonPuff P;
			P.Kind = EDragonPuff::Smoke;
			P.Pos = At + FVector(RandDir().X, RandDir().Y, 0.3f) * R * 0.35f;
			P.Vel = FVector(0, 0, 450.f + 500.f * Rand()) + FVector(RandDir().X, RandDir().Y, 0.f) * 350.f;
			P.Drag = 0.9f; P.Buoyancy = 160.f;
			P.Life = 3.5f + 2.5f * Rand();
			P.Size0 = R * 0.5f; P.Size1 = R * (1.8f + 1.2f * Rand());
			P.Colour0 = FLinearColor(0.78f, 0.84f, 1.f); P.Colour1 = FLinearColor(0.86f, 0.88f, 0.92f);
			P.Intensity = 0.55f; P.FadeIn = 0.06f; P.Spin = Rand() - 0.5f;
			Spawn(P);
		}
		for (int32 k = 0; k < 5; ++k)   // the plasma itself, going out under the surface
		{
			FDragonPuff P;
			P.Kind = EDragonPuff::Glow;
			P.Pos = At + FVector(RandDir().X, RandDir().Y, 0.f) * R * 0.15f + FVector(0, 0, 20.f);
			P.Life = 0.35f + 0.2f * Rand();
			P.Size0 = R * 0.6f; P.Size1 = R * 1.1f; P.GrowPow = 0.4f;
			P.Colour0 = FMath::Lerp(PlasmaBlue, PlasmaViolet, Rand()) * 2.5f; P.Colour1 = PlasmaBlue * 0.1f;
			P.FadeIn = 0.f;
			Spawn(P);
		}
		return;
	}

	// 4. Fire where it struck, licking up for a second or two.
	for (int32 k = 0; k < 12; ++k)
	{
		FDragonPuff P;
		P.Kind = EDragonPuff::Glow;
		P.Pos = At + Up * R * 0.1f + FVector(RandDir().X, RandDir().Y, 0.f) * R * 0.45f;
		P.Vel = Up * (200.f + 400.f * Rand()) + RandDir() * 150.f;
		P.Drag = 1.5f; P.Buoyancy = 500.f;
		P.Life = 1.0f + 1.2f * Rand();
		P.Size0 = R * 0.4f; P.Size1 = R * (0.8f + 0.4f * Rand()); P.GrowPow = 0.6f;
		P.Colour0 = FireOrange * (5.f + 3.f * Rand()); P.Colour1 = FireDeep * 1.2f;
		P.FadeIn = 0.15f; P.Spin = Rand() - 0.5f;
		Spawn(P);
	}
	// 5. Smoke: a dark column that rises, spreads and blows away.
	for (int32 k = 0; k < 14; ++k)
	{
		FDragonPuff P;
		P.Kind = EDragonPuff::Smoke;
		P.Pos = At + Up * R * (0.2f + 0.3f * Rand()) + FVector(RandDir().X, RandDir().Y, 0.f) * R * 0.4f;
		P.Vel = Up * (350.f + 500.f * Rand()) + RandDir() * 250.f;
		P.Drag = 0.9f; P.Buoyancy = 160.f;
		P.Life = 4.f + 4.f * Rand();
		P.Size0 = R * 0.5f; P.Size1 = R * (1.8f + 1.2f * Rand());
		const float G = 0.10f + 0.12f * Rand();
		P.Colour0 = FLinearColor(G, G * 0.95f, G * 0.9f); P.Colour1 = FLinearColor(0.32f, 0.32f, 0.33f);
		P.Intensity = 0.75f; P.FadeIn = 0.12f; P.Spin = (Rand() - 0.5f) * 0.6f;
		Spawn(P);
	}
	// 6. Embers and clods flung out, glowing as they fall.
	for (int32 k = 0; k < 28; ++k)
	{
		FDragonPuff P;
		P.Kind = EDragonPuff::Glow;
		const FVector D = (RandDir() + Up * 1.1f).GetSafeNormal();
		P.Pos = At + Up * 50.f;
		P.Vel = D * (1500.f + 2500.f * Rand());
		P.Drag = 0.5f; P.Gravity = 980.f;
		P.Life = 0.8f + 1.4f * Rand();
		P.Size0 = 18.f + 12.f * Rand(); P.Size1 = 8.f; P.Stretch = 0.02f;
		P.Colour0 = FireOrange * 10.f; P.Colour1 = FireDeep * 3.f;
		P.FadeIn = 0.f;
		Spawn(P);
	}
	// 7. Dust kicked out along the ground.
	for (int32 k = 0; k < 10; ++k)
	{
		FDragonPuff P;
		P.Kind = EDragonPuff::Smoke;
		const FVector D = FVector::VectorPlaneProject(RandDir(), Up).GetSafeNormal();
		P.Pos = At + Up * 80.f;
		P.Vel = D * R * (2.f + 1.5f * Rand()) + Up * 100.f;
		P.Drag = 2.2f; P.Buoyancy = 40.f;
		P.Life = 2.f + 1.5f * Rand();
		P.Size0 = R * 0.3f; P.Size1 = R * (1.2f + 0.5f * Rand());
		P.Colour0 = FLinearColor(0.42f, 0.38f, 0.33f); P.Colour1 = FLinearColor(0.5f, 0.48f, 0.45f);
		P.Intensity = 0.5f; P.FadeIn = 0.05f;
		Spawn(P);
	}
	Scorch(At, Up, R * 0.75f);
}

void ADragonFX::LightningBolt(const FVector& Cloud, const FVector& To, float WidthCm)
{
	// The channel: midpoint displacement (9 levels, 512 segments: gentle wanders high up, sharp kinks at every scale down to
	// a few metres), with 2-4 branches off it (one low, so a near stroke shows its fork) that wander on their own and thin to nothing,
	// a twig off some of them. Drawn as camera-facing ribbons on M_FxGlow (u held at 0.5, v across: the sprite's radial falloff
	// becomes a soft band) - a white-hot core and a wide violet halo - flickering with BoltPulse (three return strokes).
	const APlayerController* PC = GetWorld() ? GetWorld()->GetFirstPlayerController() : nullptr;
	const FVector Cam = PC && PC->PlayerCameraManager ? PC->PlayerCameraManager->GetCameraLocation() : To + FVector(100000.f, 0.f, 20000.f);
	auto Jag = [this](const FVector& A, const FVector& B, int32 Levels, float Rough)
	{
		TArray<FVector> P = { A, B };
		float K = 0.08f;
		for (int32 L = 0; L < Levels; ++L)
		{
			TArray<FVector> Q;
			Q.Reserve(P.Num() * 2);
			for (int32 i = 0; i + 1 < P.Num(); ++i)
			{
				const FVector S = P[i + 1] - P[i];
				const FVector Perp = FVector::VectorPlaneProject(RandDir(), S.GetSafeNormal());
				Q.Add(P[i]);
				Q.Add((P[i] + P[i + 1]) * 0.5f + Perp * S.Size() * K * Rough);
			}
			Q.Add(P.Last());
			P = MoveTemp(Q);
			K = FMath::Min(0.3f, K + 0.04f);   // rougher at the small scales: a channel kinks every few metres
		}
		return P;
	};
	struct FStrand { TArray<FVector> P; float W0 = 1.f, W1 = 1.f; };
	const TArray<FVector> Main = Jag(Cloud, To, 9, 1.f);
	TArray<FStrand> Strands;
	Strands.Add({ Main, 1.f, 0.8f });
	const float Total = (To - Cloud).Size();
	const int32 NB = 2 + FMath::Min(2, (int32)(Rand() * 3.f));
	for (int32 b = 0; b < NB; ++b)
	{
		// one fork low (a near stroke's fork is in the frame), one in the lower half, the rest anywhere up the channel
		const float T = b == 0 ? 0.86f + 0.07f * Rand() : b == 1 ? 0.55f + 0.25f * Rand() : 0.12f + 0.5f * Rand();
		const int32 I = FMath::Clamp(FMath::RoundToInt(T * (Main.Num() - 1)), 2, Main.Num() - 3);
		const FVector Dir = (Main[I + 2] - Main[I - 2]).GetSafeNormal();
		const FVector Side = FVector::VectorPlaneProject(RandDir(), Dir).GetSafeNormal();
		const float Ang = FMath::DegreesToRadians(22.f + 30.f * Rand());
		const FVector BD = (Dir * FMath::Cos(Ang) + Side * FMath::Sin(Ang)).GetSafeNormal();
		float BL = Total * (0.1f + 0.2f * Rand());
		// a branch dies in the air: it never reaches lower than a few percent of the stroke over the ground
		if (BD.Z < -0.05f) BL = FMath::Min(BL, (Main[I].Z - To.Z - Total * 0.012f) / -BD.Z);
		if (BL < Total * 0.025f) continue;
		FStrand Br;
		Br.P = Jag(Main[I], Main[I] + BD * BL, 7, 1.15f);
		Br.W0 = 0.55f; Br.W1 = 0.06f;
		if (Rand() < 0.6f)
		{
			// a twig off the branch's middle
			const int32 J = Br.P.Num() / 2;
			const FVector TD = (BD + FVector::VectorPlaneProject(RandDir(), BD).GetSafeNormal() * 0.8f).GetSafeNormal();
			FStrand Tw;
			Tw.P = Jag(Br.P[J], Br.P[J] + TD * BL * (0.3f + 0.2f * Rand()), 5, 1.2f);
			Tw.W0 = 0.28f; Tw.W1 = 0.03f;
			Strands.Add(MoveTemp(Tw));
		}
		Strands.Add(MoveTemp(Br));
	}

	// a slot: an idle one, else the older stroke's
	int32 Slot = INDEX_NONE;
	for (int32 i = 0; i < BoltAge.Num(); ++i) if (BoltAge[i] < 0.f) { Slot = i; break; }
	if (Slot == INDEX_NONE && BoltAge.Num() < 2) Slot = BoltAge.Num();
	if (Slot == INDEX_NONE) Slot = BoltAge[0] >= BoltAge[1] ? 0 : 1;
	while (BoltAge.Num() <= Slot) BoltAge.Add(-1.f);
	if (!BoltMeshes.IsValidIndex(Slot) || !BoltMeshes[Slot])
	{
		if (!GlowMat) return;
		UProceduralMeshComponent* PM = NewObject<UProceduralMeshComponent>(this, NAME_None, RF_Transient);
		PM->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		PM->SetCastShadow(false);
		PM->bUseAsyncCooking = false;
		PM->bAffectDistanceFieldLighting = false;
		PM->SetAbsolute(true, true, true);
		PM->SetupAttachment(RootComponent);
		PM->RegisterComponent();
		while (BoltMeshes.Num() <= Slot) BoltMeshes.Add(nullptr);
		while (BoltMIDs.Num() < (Slot + 1) * 2) BoltMIDs.Add(nullptr);
		BoltMeshes[Slot] = PM;
		for (int32 m = 0; m < 2; ++m)
		{
			UMaterialInstanceDynamic* MID = UMaterialInstanceDynamic::Create(GlowMat, this);
			MID->SetVectorParameterValue(TEXT("Colour"), m == 0 ? FLinearColor(0.82f, 0.86f, 1.f) * 48.f : FLinearColor(0.45f, 0.52f, 1.f) * 5.f);
			MID->SetScalarParameterValue(TEXT("Seed"), 0.21f + m * 0.5f);
			MID->SetScalarParameterValue(TEXT("Age"), 0.f);
			BoltMIDs[Slot * 2 + m] = MID;
		}
	}
	UProceduralMeshComponent* PM = BoltMeshes[Slot];
	PM->SetWorldLocation(To);
	for (int32 m = 0; m < 2; ++m)
	{
		const float WScale = m == 0 ? 1.25f : 10.f;
		TArray<FVector> V; TArray<int32> Tri; TArray<FVector2D> UV;
		for (const FStrand& St : Strands)
		{
			const int32 N = St.P.Num();
			for (int32 i = 0; i < N; ++i)
			{
				const FVector D = (St.P[FMath::Min(i + 1, N - 1)] - St.P[FMath::Max(i - 1, 0)]).GetSafeNormal();
				FVector S = FVector::CrossProduct(D, (Cam - St.P[i]).GetSafeNormal());
				if (!S.Normalize()) S = FVector::RightVector;
				const float HalfW = 0.5f * WidthCm * WScale * FMath::Lerp(St.W0, St.W1, i / FMath::Max(1.f, N - 1.f));
				const int32 B = V.Num();
				V.Add(St.P[i] - S * HalfW - To); V.Add(St.P[i] + S * HalfW - To);
				UV.Add(FVector2D(0.5, 0.0)); UV.Add(FVector2D(0.5, 1.0));
				if (i > 0) Tri.Append({ B - 2, B - 1, B, B - 1, B + 1, B });
			}
		}
		PM->CreateMeshSection_LinearColor(m, V, Tri, TArray<FVector>(), UV, TArray<FLinearColor>(), TArray<FProcMeshTangent>(), false);
		if (UMaterialInstanceDynamic* MID = BoltMIDs[Slot * 2 + m])
		{
			MID->SetScalarParameterValue(TEXT("Fade"), 1.f);
			PM->SetMaterial(m, MID);
		}
	}
	PM->SetVisibility(true);
	BoltAge[Slot] = 0.f;
	// the cloud base lit from inside where the channel leaves it
	{
		FDragonPuff P;
		P.Kind = EDragonPuff::Glow;
		P.Pos = Cloud;
		P.Size0 = P.Size1 = FMath::Clamp(Total * 0.35f, 15000.f, 60000.f);
		P.Life = 0.3f; P.FadeIn = 0.f;
		P.Colour0 = FLinearColor(0.55f, 0.6f, 0.9f) * 1.2f; P.Colour1 = P.Colour0 * 0.3f;
		Spawn(P);
	}
	Flash(FMath::Lerp(Cloud, To, 0.4f), 4.0e7f, 600000.f, 0.36f, FLinearColor(0.75f, 0.8f, 1.f), FLinearColor(0.6f, 0.65f, 1.f), true);
}

#undef PlasmaHot
#undef PlasmaBlue
#undef PlasmaViolet
