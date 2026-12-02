#include "DragonPlasma.h"
#include "DragonFlight.h"
#include "DragonWake.h"
#include "DragonFX.h"
#include "DragonSfx.h"
#include "DragonLook.h"
#include "DragonWorldSubsystem.h"
#include "DragonHuntSubsystem.h"
#include "Engine/GameInstance.h"
#include "Components/StaticMeshComponent.h"
#include "Components/PointLightComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Materials/MaterialInterface.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Engine/OverlapResult.h"
#include "UObject/ConstructorHelpers.h"

namespace { constexpr float M = 100.f; }

ADragonPlasma::ADragonPlasma()
{
	PrimaryActorTick.bCanEverTick = true;
	InitialLifeSpan = 8.f;

	Core = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Core"));
	RootComponent = Core;
	Core->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Core->SetCastShadow(false);
	Core->SetRelativeScale3D(FVector(1.7f, 1.5f, 1.5f)); // core ~0.8 m across the flight, a little longer along it
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Sphere(TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	if (Sphere.Succeeded()) Core->SetStaticMesh(Sphere.Object);

	Sheath = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Sheath"));
	Sheath->SetupAttachment(Core);
	Sheath->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Sheath->SetCastShadow(false);
	if (Sphere.Succeeded()) Sheath->SetStaticMesh(Sphere.Object);

	Glow = CreateDefaultSubobject<UPointLightComponent>(TEXT("Glow"));
	Glow->SetupAttachment(Core);
	Glow->SetIntensityUnits(ELightUnits::Candelas);
	Glow->SetIntensity(60000.f);
	Glow->SetAttenuationRadius(7000.f);
	Glow->SetCastShadows(false);
	Glow->SetLightColor(Colour);
}

void ADragonPlasma::BeginPlay()
{
	Super::BeginPlay();
	ADragonFX* FX = ADragonFX::Get(this);
	UMaterialInterface* Mat = FX ? FX->GetCoreMaterial() : nullptr;
	if (!Mat) Mat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/World/Materials/M_PlasmaCore.M_PlasmaCore"));
	if (Mat)
	{
		CoreMID = UMaterialInstanceDynamic::Create(Mat, this);
		CoreMID->SetScalarParameterValue(TEXT("Intensity"), 10.f);
		CoreMID->SetScalarParameterValue(TEXT("Hot"), 1.f);
		CoreMID->SetVectorParameterValue(TEXT("Colour"), FDragonLook::SparkLook().Core);
		Core->SetMaterial(0, CoreMID);
		SheathMID = UMaterialInstanceDynamic::Create(Mat, this);
		SheathMID->SetScalarParameterValue(TEXT("Intensity"), 3.5f);
		SheathMID->SetScalarParameterValue(TEXT("Hot"), 0.f);
		SheathMID->SetVectorParameterValue(TEXT("Colour"), FDragonLook::SparkLook().Fringe);
		Sheath->SetMaterial(0, SheathMID);
	}
	// M3: white-gold (STORY_BIBLE §3.3), or the fan's blue under -OldLook.
	Colour = FDragonLook::SparkLook().Light;
	Glow->SetLightColor(Colour);
}

void ADragonPlasma::Launch(const FVector& VelocityCmPerS)
{
	Velocity = VelocityCmPerS;
	SetActorRotation(Velocity.Rotation());
	UE_LOG(LogDragon, Log, TEXT("[Spark] launched at (%.0f, %.0f, %.0f) m, %.0f m/s"), GetActorLocation().X / M, GetActorLocation().Y / M, GetActorLocation().Z / M, Velocity.Size() / M);
	if (ADragonFX* FX = ADragonFX::Get(this)) FX->PlasmaMuzzle(GetActorLocation(), Velocity.GetSafeNormal());
	DragonSfx::PlasmaShot(this, GetActorLocation());
}

void ADragonPlasma::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	Age += DeltaSeconds;
	if (bExploded)
	{
		FlashT += DeltaSeconds;
		Core->SetVisibility(false, true);
		Glow->SetVisibility(false);
		if (FlashT > 0.2f) Destroy();
		return;
	}

	// The sheath stretches along the flight and the whole bolt flickers like an arc.
	const float Flick = 0.82f + 0.18f * FMath::Sin(Age * 61.f) * FMath::Sin(Age * 23.f + 0.7f);
	// (relative to the core's scale) a 4.5 m sheath trailing back from it
	Sheath->SetRelativeScale3D(FVector(1.75f, 1.35f, 1.35f) * (0.95f + 0.1f * Flick));
	Sheath->SetRelativeLocation(FVector(-45.f, 0.f, 0.f));
	Glow->SetIntensity(60000.f * Flick);
	if (CoreMID) CoreMID->SetScalarParameterValue(TEXT("Fade"), Flick);

	const FVector Step = Velocity * DeltaSeconds;
	const float Len = Step.Size();
	const int32 N = FMath::Max(1, FMath::CeilToInt(Len / (6.f * M)));
	FVector At = GetActorLocation();
	const FVector Start = At;
	FCollisionQueryParams Q(SCENE_QUERY_STAT(Plasma), false, this);
	if (AActor* O = GetOwner()) Q.AddIgnoredActor(O);
	UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this);
	for (int32 i = 0; i < N; ++i)
	{
		const FVector Next = At + Step / N;
		// The mercy fuse (ROADMAP C9; IMPL_M2 S1): a bolt that would pass within 3.5 m of a person
		// bursts in the air short of him, at least 3 m clear of everyone. It also splits nets in flight.
		FVector BurstCm;
		bool bFizzle = false;
		if (Hunt && Hunt->SparkStep(At, Next, BurstCm, &bFizzle))
		{
			if (ADragonFX* FX = ADragonFX::Get(this)) FX->PlasmaTrail(Start, BurstCm, Velocity);
			bMercy = true;
			if (bFizzle) Fizzle(BurstCm);
			else Explode(BurstCm, FVector::UpVector, false);
			return;
		}
		FHitResult Hit;
		if (GetWorld()->LineTraceSingleByChannel(Hit, At, Next, ECC_Visibility, Q))
		{
			if (ADragonFX* FX = ADragonFX::Get(this)) FX->PlasmaTrail(Start, Hit.ImpactPoint, Velocity);
			Explode(Hit.ImpactPoint, Hit.ImpactNormal, false);
			return;
		}
		// The sea surface (z = 0), or a lake's, counts even where there is no collision.
		const float WaterZ = WaterAt(Next);
		if (Next.Z <= WaterZ && At.Z > WaterZ)
		{
			const float T = (At.Z - WaterZ) / (At.Z - Next.Z);
			const FVector W = FMath::Lerp(At, Next, T);
			if (ADragonFX* FX = ADragonFX::Get(this)) FX->PlasmaTrail(Start, W, Velocity);
			Explode(W, FVector::UpVector, true);
			return;
		}
		At = Next;
	}
	SetActorLocation(At);
	if (ADragonFX* FX = ADragonFX::Get(this))
	{
		// (critique round 1: the bolt was never seen in flight; a 1.5 m core is a dot at 600 m/s) the
		// velocity-aligned streak, white-hot core and copper fringe, ~30 m behind the head. Visual only.
		FX->PlasmaStreak(At, Velocity, Age);
		FX->PlasmaTrail(Start, At, Velocity);
		// Low over water the heat tears a furrow of steam and spray along the surface under it.
		const float WaterZ = WaterAt(At);
		const float Height = At.Z - WaterZ;
		if (Height < 9.f * M && Height > 0.f)
		{
			SkimT -= DeltaSeconds;
			const float K = 1.f - Height / (9.f * M);
			if (SkimT <= 0.f)
			{
				SkimT = 0.02f;
				FX->PlasmaSkim(FVector(At.X, At.Y, WaterZ), Velocity, K);
				if (ADragonWake* Wk = ADragonWake::Get(this)) Wk->Disturb(FVector(At.X, At.Y, WaterZ), 220.f, -0.25f * K, 6.f * K);
			}
		}
	}
	Travelled += Len;
	if (Travelled > RangeM * M) Explode(At, FVector::UpVector, false);
}

float ADragonPlasma::WaterAt(const FVector& Cm) const
{
	if (const UWorld* W = GetWorld())
		if (const UGameInstance* GI = W->GetGameInstance())
			if (const UDragonWorldSubsystem* WS = GI->GetSubsystem<UDragonWorldSubsystem>())
			{
				const double L = WS->LakeLevelAt(Cm.X, Cm.Y);
				if (L > 0.0) return (float)L;
			}
	return 0.f;
}

void ADragonPlasma::Fizzle(const FVector& AtCm)
{
	// S1 with nowhere clear to burst (a man within 3 m of where the bolt is): it gutters out in a puff,
	// no blast, no knock-down, no fire. Heard (a hiss) but not felt.
	bExploded = true;
	SetActorLocation(AtCm);
	SetLifeSpan(1.f);
	if (ADragonFX* FX = ADragonFX::Get(this)) FX->PlasmaBlast(AtCm, FVector::UpVector, true, BlastRadiusM * M * 0.08f);
	DragonSfx::PlasmaBlast(this, AtCm, true);
}

void ADragonPlasma::Explode(const FVector& AtCm, const FVector& Normal, bool bWater)
{
	UE_LOG(LogDragon, Log, TEXT("[Spark] burst after %.2f s, %.0f m (%s)"), Age, Travelled / M, bWater ? TEXT("water") : TEXT("ground/air"));
	bExploded = true;
	SetActorLocation(AtCm);
	SetLifeSpan(1.f);
	// Spent in the air at the end of its range: a smaller burst with no fire, smoke or scorch.
	const bool bAir = bMercy || Travelled > RangeM * M;
	if (ADragonFX* FX = ADragonFX::Get(this))
	{
		if (bAir) FX->PlasmaBlast(AtCm, FVector::UpVector, true, BlastRadiusM * M * 0.35f);
		else FX->PlasmaBlast(AtCm, Normal, bWater, BlastRadiusM * M * 0.65f);
	}
	DragonSfx::PlasmaBlast(this, AtCm, bWater || bAir);
	if (bWater)
		if (ADragonWake* Wk = ADragonWake::Get(this)) Wk->Disturb(AtCm, BlastRadiusM * M * 0.45f, -2.2f, 12.f);   // a crater in the water, rings running out from it, a boiling patch of foam
	// Anything physics-simulating in the blast gets pushed (crates, debris, later: targets).
	TArray<FOverlapResult> Overlaps;
	FCollisionShape Shape = FCollisionShape::MakeSphere(BlastRadiusM * M);
	if (GetWorld()->OverlapMultiByObjectType(Overlaps, AtCm, FQuat::Identity, FCollisionObjectQueryParams(ECC_PhysicsBody), Shape))
	{
		for (const FOverlapResult& O : Overlaps)
		{
			if (UPrimitiveComponent* P = O.GetComponent())
			{
				if (P->IsSimulatingPhysics()) P->AddRadialImpulse(AtCm, BlastRadiusM * M, 2.0e5f, RIF_Linear, true);
			}
		}
	}
	// The hunt: noise 2,500 m, knock-downs and staggers by the safety rules, structures, lights (M2).
	if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(this))
	{
		const float Near = Hunt->NearestPersonM(AtCm / M);
		if (Near < 3.f) Hunt->SafetyFailed(TEXT("S1 spark burst"), FString::Printf(TEXT("%.2f m from a person at %s"), Near, *(AtCm / M).ToString()));
		Hunt->Blast(AtCm, BlastRadiusM, bAir, bWater);
	}
}
