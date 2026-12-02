#include "DragonGrabComponent.h"
#include "DragonFlight.h"
#include "DragonFlightModel.h"
#include "DragonHoard.h"
#include "DragonNeedsComponent.h"
#include "DragonPawn.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

// Grab and carry: the creel prototype (DragonGrabComponent.h; Docs/Design/IMPL_M4.md §11.5).

namespace
{
	constexpr double M = 100.0;
	constexpr float GrabReachM = 6.f, GrabHoldS = 0.6f;

	UStaticMeshComponent* Grab_Part(AActor* Owner, USceneComponent* Parent, const TCHAR* Name)
	{
		UStaticMeshComponent* C = Owner->CreateDefaultSubobject<UStaticMeshComponent>(Name);
		C->SetupAttachment(Parent);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetGenerateOverlapEvents(false);
		C->SetMobility(EComponentMobility::Movable);
		return C;
	}
}

// --- the creel --------------------------------------------------------------------------------------------------

ADragonCreel::ADragonCreel()
{
	PrimaryActorTick.bCanEverTick = false;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Grip"));
	RootComponent->SetMobility(EComponentMobility::Movable);
	Basket = Grab_Part(this, RootComponent, TEXT("Basket"));
	Torso = Grab_Part(this, RootComponent, TEXT("Torso"));
	Head = Grab_Part(this, RootComponent, TEXT("Head"));
	// Sitting up in the creel on a thwart: chest 0.95 m under the grip, the head 0.4 m above it, so the head and
	// shoulders show over the rim (0.8 m under the grip), as a passenger looks out. Facing his way (+X).
	Torso->SetRelativeLocation(FVector(0.0, 0.0, -0.95 * M));
	Torso->SetRelativeRotation(FRotator(-6.0, 0.0, 0.0));
	Head->SetRelativeLocation(FVector(0.03 * M, 0.0, -0.55 * M));
}

void ADragonCreel::BeginPlay()
{
	Super::BeginPlay();
	if (UStaticMesh* B = DragonHoard::LoadKitMesh(TEXT("/Game/World/Lair"), TEXT("creel"))) Basket->SetStaticMesh(B);
	else UE_LOG(LogDragon, Warning, TEXT("[Carry] no /Game/World/Lair/creel (Tools/mini.sh animal-assets, then builder X -AnimalKitOnly)"));
	Torso->SetStaticMesh(DragonHoard::LoadKitMesh(TEXT("/Game/World/Hunt"), TEXT("p_torso")));
	Head->SetStaticMesh(DragonHoard::LoadKitMesh(TEXT("/Game/World/Hunt"), TEXT("p_head")));
	SetPassenger(bPassenger);
	UE_LOG(LogDragon, Display, TEXT("[Carry] creel meshes: basket %s, passenger torso %s head %s"), Basket->GetStaticMesh() ? TEXT("ok") : TEXT("missing"),
		Torso->GetStaticMesh() ? TEXT("ok") : TEXT("missing"), Head->GetStaticMesh() ? TEXT("ok") : TEXT("missing"));
}

void ADragonCreel::SetPassenger(bool bOn)
{
	bPassenger = bOn;
	if (Torso) Torso->SetVisibility(bOn);
	if (Head) Head->SetVisibility(bOn);
}

void ADragonCreel::PlaceOnGround(const FVector& GroundM, float YawDeg)
{
	// Standing: the base (1.9 m under the grip) on the ground, handles up.
	SetActorLocationAndRotation((GroundM + FVector(0.0, 0.0, 1.90)) * M, FRotator(0.f, YawDeg, 0.f));
}

void ADragonCreel::Hang(const FVector& GripM, float YawDeg, float SwingPitch, float SwingRoll)
{
	SetActorLocationAndRotation(GripM * M, FRotator(SwingPitch, YawDeg, SwingRoll));
}

// --- the grab ---------------------------------------------------------------------------------------------------

UDragonGrabComponent::UDragonGrabComponent()
{
	PrimaryComponentTick.bCanEverTick = false;   // the pawn ticks it after it moved
}

void UDragonGrabComponent::BeginPlay()
{
	Super::BeginPlay();
	bTelemetry = FParse::Param(FCommandLine::Get(), TEXT("DragonTelemetry"));
	Comfort.Reset();
}

ADragonPawn* UDragonGrabComponent::GetPawn() const { return Cast<ADragonPawn>(GetOwner()); }

FVector UDragonGrabComponent::GripM() const
{
	// His forefeet: ahead of the root and up under the chest in flight; on the ground, at his chest's height in front.
	const ADragonPawn* P = GetPawn();
	if (!P) return FVector::ZeroVector;
	const float H = P->IsGrounded() ? P->GetWalkYaw() : P->GetFlight().Heading;
	const FVector Fw = FDragonFlightModel::Forward(H);
	return P->GetPosM() + Fw * 1.4 + FVector(0.0, 0.0, P->IsGrounded() ? 1.6 : 0.35);
}

ADragonCreel* UDragonGrabComponent::NearestCreel(float MaxM) const
{
	const ADragonPawn* P = GetPawn();
	UWorld* W = GetWorld();
	if (!P || !W) return nullptr;
	ADragonCreel* Best = nullptr;
	double BestD = MaxM;
	for (TActorIterator<ADragonCreel> It(W); It; ++It)
	{
		const double D = FVector::Dist(It->GetGripM(), P->GetPosM() + FVector(0, 0, 1.0));
		if (D < BestD) { BestD = D; Best = *It; }
	}
	return Best;
}

bool UDragonGrabComponent::PickUp(ADragonCreel* Creel)
{
	ADragonPawn* P = GetPawn();
	if (!P || !Creel || Held.IsValid()) return false;
	const DragonCore::Carry::Limits L = DragonCore::Carry::LimitsFor(Creel->GetMassKg());
	if (!L.bCanLift) { UE_LOG(LogDragon, Display, TEXT("[Carry] too heavy to lift (%.0f kg)"), Creel->GetMassKg()); return false; }
	Held = Creel;
	Comfort.Reset();
	bPanicLogged = false;
	bHaveLast = false;
	SwingPitch = SwingRoll = 0.f;
	P->SetCarrying(true);
	if (UDragonNeedsComponent* N = P->GetNeeds()) N->SetCarryLoad(Creel->GetMassKg());
	UE_LOG(LogDragon, Display, TEXT("[Carry] grab %s (%s%.0f kg): %s, climb x%.2f, wind -%.0f/s"), *Creel->GetName(),
		Creel->HasPassenger() ? TEXT("a passenger in it, ") : TEXT(""), Creel->GetMassKg(), L.bNoBurst ? TEXT("no burst") : TEXT("burst"), L.ClimbScale, L.WindPerS);
	return true;
}

void UDragonGrabComponent::SetDown(const TCHAR* Why)
{
	ADragonPawn* P = GetPawn();
	ADragonCreel* C = Held.Get();
	Held.Reset();
	if (P)
	{
		P->SetCarrying(false);
		if (UDragonNeedsComponent* N = P->GetNeeds()) N->SetCarryLoad(0.f);
	}
	if (!C || !P) return;
	const FVector G = GripM();
	C->PlaceOnGround(FVector(G.X, G.Y, P->SolidAtM((float)G.X, (float)G.Y)), FDragonFlightModel::HeadingToYaw(P->GetWalkYaw()));
	UE_LOG(LogDragon, Display, TEXT("[Carry] set down (%s) at (%.0f, %.0f): the passenger's comfort %.0f (worst %.0f)%s"), Why, G.X, G.Y,
		Comfort.Get(), Comfort.GetWorst(), Comfort.IsPanicking() ? TEXT(", panicking: they will not ride again today") : TEXT(""));
	Comfort.Reset();
}

void UDragonGrabComponent::TickGrab(float Dt, bool bInteractHeld)
{
	ADragonPawn* P = GetPawn();
	if (!P || Dt <= 0.f) return;
	const bool bGrounded = P->IsGrounded() && !P->IsApproaching();
	if (!Held.IsValid())
	{
		bWasGrounded = bGrounded;
		if (!bGrounded || P->IsSwimming() || P->IsCaptive()) { HoldT = 0.f; return; }
		ADragonCreel* C = NearestCreel(GrabReachM);
		if (!C) { HoldT = 0.f; return; }
		HoldT = bInteractHeld ? HoldT + Dt : 0.f;
		if (HoldT >= GrabHoldS) { HoldT = 0.f; PickUp(C); }
		return;
	}
	ADragonCreel* C = Held.Get();
	// Landed with it: set it down where he stands.
	if (bGrounded && !bWasGrounded)
	{
		const bool bHard = P->GetSinceLandS() < 0.5f && P->GetVelocityM().Z < -4.f;
		if (bHard)
		{
			DragonCore::Carry::ComfortFrame F;
			F.bHardLanding = true;
			Comfort.Tick(F);
		}
		SetDown(bHard ? TEXT("a hard landing") : TEXT("landed"));
		bWasGrounded = true;
		return;
	}
	bWasGrounded = bGrounded;
	// The comfort, from how he flies.
	const FDragonFlightModel& Fl = P->GetFlight();
	const float RollDeg = -FMath::RadiansToDegrees(Fl.CurrentRoll);
	const float Heading = Fl.Heading;
	const FVector Vel = P->GetVelocityM();
	if (!bHaveLast) { PrevRollDeg = RollDeg; PrevHeading = Heading; PrevVel = Vel; bHaveLast = true; }
	DragonCore::Carry::ComfortFrame F;
	F.Dt = Dt;
	F.RollDeg = RollDeg;
	F.RollRateDps = (RollDeg - PrevRollDeg) / Dt;
	F.TurnRateDps = FMath::RadiansToDegrees(FDragonFlightModel::AngleDelta(PrevHeading, Heading)) / Dt;
	F.ClimbMS = Vel.Z;
	// Felt g: the vertical acceleration (eased: a 3 fps frame must not read as a jolt) plus gravity.
	const float Az = (float)((Vel.Z - PrevVel.Z) / Dt);
	FeltG += (1.f + Az / 9.81f - FeltG) * FDragonFlightModel::Damp(4.f, Dt);
	F.VertAccelG = FeltG;
	F.bBurst = Fl.bBursting;
	if (!bGrounded) Comfort.Tick(F);
	if (Comfort.IsPanicking() && !bPanicLogged)
	{
		bPanicLogged = true;
		UE_LOG(LogDragon, Display, TEXT("[Carry] the passenger panics (comfort 0, %s)"), ANSI_TO_TCHAR(Comfort.LastCause()));
	}
	// The swing: the creel leans against his acceleration, eased (a pendulum's look without its integrator).
	const FVector Acc = (Vel - PrevVel) / Dt;
	const FVector Fw = FDragonFlightModel::Forward(Heading), Ri = -FDragonFlightModel::Left(Heading);
	const float WantPitch = FMath::Clamp((float)FMath::RadiansToDegrees(FMath::Atan2(FVector::DotProduct(Acc, Fw), 9.81f)), -25.f, 25.f);
	const float WantRoll = FMath::Clamp((float)FMath::RadiansToDegrees(FMath::Atan2(FVector::DotProduct(Acc, Ri), 9.81f)), -25.f, 25.f) + RollDeg * 0.35f;
	SwingPitch += (WantPitch - SwingPitch) * FDragonFlightModel::Damp(2.5f, Dt);
	SwingRoll += (WantRoll - SwingRoll) * FDragonFlightModel::Damp(2.5f, Dt);
	C->Hang(GripM(), FDragonFlightModel::HeadingToYaw(Heading), SwingPitch, SwingRoll);
	PrevRollDeg = RollDeg;
	PrevHeading = Heading;
	PrevVel = Vel;
	LogT -= Dt;
	if (LogT <= 0.f && (bTelemetry || P->GetScriptTime() > 0.f))
	{
		LogT = 2.f;
		const FString Cause(ANSI_TO_TCHAR(Comfort.LastCause()));
		UE_LOG(LogDragon, Display, TEXT("[Carry] comfort %.0f (%s) roll %.0f turn %.0f deg/s climb %.1f m/s g %.2f speed %.0f m/s"), Comfort.Get(),
			Cause.IsEmpty() ? TEXT("steady") : *Cause, RollDeg, F.TurnRateDps, F.ClimbMS, FeltG, Fl.ActiveSpeed);
	}
}
