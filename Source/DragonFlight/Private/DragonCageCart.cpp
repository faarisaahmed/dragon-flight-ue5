#include "DragonHuntStructure.h"
#include "DragonFlight.h"
#include "DragonHuntSubsystem.h"
#include "DragonHuntSfx.h"
#include "DragonSfx.h"
#include "DragonFX.h"
#include "DragonWake.h"
#include "Core/DragonHuntSafety.h"
#include "Core/DragonCoreTypes.h"
#include "Components/StaticMeshComponent.h"
#include "Components/SceneComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Engine/CollisionProfile.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include <vector>

// ADragonCageCart is declared in DragonHuntStructure.h (one header for the camp's structures); this
// file holds it alone because the cart is the one structure that moves, rocks and tips (C12).
//
// The cart's frame (metres; origin at the cart's ground centre, +X forward along the drag-road, +Y
// right, Z up). The kit (Tools/HuntKit/hunt_parts.py CART_SOCKETS, repeated in kit_stats.json "cart")
// and the stand-ins both follow it: body and cage at the origin, wheels at their hubs, the door at its
// bottom hinge:
//
//        shafts / rope end (x 2.45) ->  +X
//    door (rear, x -2.3, 1.5 m wide, hinge y -0.75) [ cage 4.2 x 2.6 x 2.8 on the deck at z 0.95 ]
//    wheels: hubs at x -0.2, y +-1.45, r 0.65; the captive's feet at (-0.2, 0, 0.95)
//
// Components: Root = the road frame (placement on the ground, no rocking), so the actor transform
// is always the upright cart; Mesh (body), CageRoot (cage + door) and the wheels are children of
// Root whose relative transforms carry the rock and the tip, re-composed each tick.
//
// SAFETY (IMPL_M2 §7 S3): the tip is the only heavy motion in M2. It happens only when CanTip():
// the haulers have let go (Occupants empty) and Safety::CartTipClear says no person is within 3 m of
// the box it falls onto, checked at the tip's start and again when it lands (SafetyFailed if not).

namespace
{
	constexpr float BedZ = 0.95f;           // CART deck_z
	constexpr float WheelR = 0.65f;
	constexpr float WheelY = 1.45f;
	constexpr float AxleX = -0.2f;
	constexpr float DoorX = -2.3f;          // bed_x0: the door's plane
	constexpr float DoorHingeY = -0.75f;    // socket door_hinge (x, y, z)
	constexpr float DoorHingeZ = BedZ + 0.04f;
	constexpr float DoorW = 1.5f, DoorH = 2.4f;
	constexpr float LockY = DoorHingeY + DoorW - 0.1f;    // the hasp and pin on the latch stile
	constexpr float LockZ = DoorHingeZ + DoorH * 0.5f;
	const FVector FeetLocalM(-0.2f, 0.f, BedZ);            // socket captive_feet

	// The ground the cart can land on when tipped: its own footprint plus the cage's height toward
	// the tip side (the cage is 2.8 m on a 0.95 m bed: it reaches 3.75 m out from the low wheel).
	constexpr float TipBoxCentreX = 0.07f, TipBoxHalfX = 2.4f;   // the bed x -2.3 .. the rope end 2.45 (socket tip_box_half)
	constexpr float TipReachY = WheelY + BedZ + 2.8f;

	constexpr float FordSpeedMS = 0.6f;     // on the stones of the ford
	constexpr float WarnS = 1.5f;           // "Hold it!": they feel it going and let go
	constexpr float WarnGraceS = 2.5f;      // ... and this long again to be clear before it is steadied
	constexpr float TipS = 1.2f;
	constexpr float StreakTimeoutS = 1.5f;  // a weight throw later than this breaks the streak (beat 0.9 s)
	constexpr float RockDecay = 0.4f;
	constexpr float RockMaxDeg = 7.f;
	constexpr float SwayPeriodS = 1.8f;     // two chant beats: left, right
	constexpr float DoorOpenDeg = 105.f;

	const FName StandInTag(TEXT("HuntStandIn"));

	UStaticMesh* LoadCartKit(const TCHAR* Name)
	{
		// Same lookup as the other structures (DragonHuntStructure.cpp), for the cart's extra parts.
		static TMap<FName, TWeakObjectPtr<UStaticMesh>> Found;
		static TSet<FName> Missing;
		const FName Key(Name);
		if (const TWeakObjectPtr<UStaticMesh>* W = Found.Find(Key)) if (UStaticMesh* M = W->Get()) return M;
		if (Missing.Contains(Key)) return nullptr;
		const FString Paths[] = {
			FString::Printf(TEXT("/Game/World/Hunt/%s/%s.%s"), Name, Name, Name),
			FString::Printf(TEXT("/Game/World/Hunt/%s/StaticMeshes/%s.%s"), Name, Name, Name),
			FString::Printf(TEXT("/Game/World/Hunt/%s/%s/StaticMeshes/%s.%s"), Name, Name, Name, Name),
			FString::Printf(TEXT("/Game/World/Hunt/%s/%s/%s.%s"), Name, Name, Name, Name) };
		for (const FString& P : Paths)
			if (UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, *P, nullptr, LOAD_NoWarn | LOAD_Quiet))
			{
				Found.Add(Key, M);
				return M;
			}
		Missing.Add(Key);
		return nullptr;
	}

	/** Kit mesh, or a tinted basic shape tagged as a stand-in (its local size lives in StandInLocal). */
	void SetPart(UStaticMeshComponent* C, const TCHAR* KitName, const TCHAR* Shape, const FLinearColor& Tint, UObject* Outer)
	{
		if (!C) return;
		if (UStaticMesh* Kit = LoadCartKit(KitName)) { C->SetStaticMesh(Kit); C->ComponentTags.Remove(StandInTag); return; }
		C->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Engine/BasicShapes/%s.%s"), Shape, Shape)));
		C->ComponentTags.AddUnique(StandInTag);
		if (UMaterialInterface* Base = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial")))
			if (UMaterialInstanceDynamic* MID = UMaterialInstanceDynamic::Create(Base, Outer))
			{
				MID->SetVectorParameterValue(TEXT("Color"), Tint);
				C->SetMaterial(0, MID);
			}
	}

	bool IsStandIn(const UStaticMeshComponent* C) { return C && C->ComponentHasTag(StandInTag); }

	/** Stand-in shapes in the cart frame (basic shapes are 1 m and centred). Kit parts: identity. */
	FTransform BodyStandIn() { return FTransform(FQuat::Identity, FVector(7.0, 0.0, (BedZ - 0.15) * 100.0), FVector(4.75, 2.6, 0.3)); }
	FTransform CageStandIn() { return FTransform(FQuat::Identity, FVector(-0.2 * 100.0, 0.0, (BedZ + 2.8) * 100.0), FVector(4.2, 2.6, 0.12)); }
	/** The door stand-in in the DOOR's frame (origin at its bottom hinge, the door along +Y, like the kit). */
	FTransform DoorStandIn() { return FTransform(FQuat::Identity, FVector(0.0, DoorW * 50.0, DoorH * 50.0), FVector(0.08, DoorW, DoorH)); }

	/** A roll of RollDeg (UE roll: + puts the +Y side down) about a line along X through PivotCm. */
	FTransform RollAbout(float RollDeg, const FVector& PivotCm)
	{
		const FQuat Q = FRotator(0.0, 0.0, RollDeg).Quaternion();
		return FTransform(Q, PivotCm - Q.RotateVector(PivotCm));
	}

	/** People near the cart as Core vectors, for CartTipClear. Game thread only; reused (no allocation). */
	std::vector<DragonCore::Vec3>& PeopleScratch() { static std::vector<DragonCore::Vec3> V; return V; }
}

// The pose: every visible part's relative transform from (rock, tip, wheel spin, door), in one place.
// (A private helper would belong in the header; it is a file-static taking the cart so the public
// header stays exactly as the architect wrote it.)
namespace
{
	struct FCartPose
	{
		float RollDeg = 0.f;        // the whole cart about the low wheel's contact line
		float CageSwayDeg = 0.f;    // the cage on its lashings, a little behind
		float SpinRad = 0.f;        // wheel roll
	};

	void ApplyCartPose(ADragonCageCart* C, const FCartPose& P, float DoorDeg)
	{
		const FTransform Rock = FMath::IsNearlyZero(P.RollDeg) ? FTransform::Identity
			: RollAbout(P.RollDeg, FVector(0.0, (P.RollDeg > 0.f ? 1.0 : -1.0) * WheelY * 100.0, 0.0));
		if (C->Mesh) C->Mesh->SetRelativeTransform(IsStandIn(C->Mesh) ? BodyStandIn() * Rock : Rock);
		if (C->CageRoot)
		{
			const FTransform Sway = RollAbout(P.CageSwayDeg, FVector(FeetLocalM.X * 100.0, 0.0, BedZ * 100.0));
			C->CageRoot->SetRelativeTransform(Sway * Rock);
		}
		if (C->Cage) C->Cage->SetRelativeTransform(IsStandIn(C->Cage) ? CageStandIn() : FTransform::Identity);
		if (C->Door)
		{
			// The door's origin is its bottom hinge: turn it there, then put it on the hinge socket.
			// + yaw swings the latch edge (+Y) round toward -X: outward, away from the cage.
			const FTransform HingeT(FRotator(0.0, DoorDeg, 0.0), FVector(DoorX * 100.0, DoorHingeY * 100.0, DoorHingeZ * 100.0));
			C->Door->SetRelativeTransform(IsStandIn(C->Door) ? DoorStandIn() * HingeT : HingeT);
		}
		for (int32 i = 0; i < C->Wheels.Num(); ++i)
		{
			UStaticMeshComponent* W = C->Wheels[i];
			if (!W) continue;
			const float Side = i == 0 ? -1.f : 1.f;
			const FVector Hub(AxleX * 100.0, Side * WheelY * 100.0, WheelR * 100.0);
			FTransform Local;
			if (IsStandIn(W))
			{
				// A cylinder's axis is Z: roll it onto Y, then spin it about Y.
				const FQuat Q = FQuat(FVector::YAxisVector, P.SpinRad) * FRotator(0.0, 0.0, 90.0).Quaternion();
				Local = FTransform(Q, Hub, FVector(WheelR * 2.0, WheelR * 2.0, 0.15));
			}
			else
			{
				// The kit wheel (hub origin, axle along Y). The right one is the same mesh turned round,
				// so it spins the other way about its own axle to roll forward with the left.
				const FQuat Spin(FVector::YAxisVector, Side < 0.f ? P.SpinRad : -P.SpinRad);
				const FQuat Flip = Side < 0.f ? FQuat::Identity : FRotator(0.0, 180.0, 0.0).Quaternion();
				Local = FTransform(Flip * Spin, Hub);
			}
			W->SetRelativeTransform(Local * Rock);
		}
	}
}

ADragonCageCart::ADragonCageCart()
{
	// The cart moves on the road and rocks: it ticks (cheaply: nothing while parked off the road).
	PrimaryActorTick.bStartWithTickEnabled = true;

	CageRoot = CreateDefaultSubobject<USceneComponent>(TEXT("CageRoot"));
	CageRoot->SetupAttachment(RootComponent);
	CageRoot->SetMobility(EComponentMobility::Movable);

	Cage = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Cage"));
	Cage->SetupAttachment(CageRoot);
	Cage->SetMobility(EComponentMobility::Movable);
	Cage->SetCollisionProfileName(UCollisionProfile::BlockAll_ProfileName);
	Cage->SetGenerateOverlapEvents(false);
	Cage->SetCanEverAffectNavigation(false);

	Door = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Door"));
	Door->SetupAttachment(CageRoot);
	Door->SetMobility(EComponentMobility::Movable);
	Door->SetCollisionProfileName(UCollisionProfile::BlockAll_ProfileName);
	Door->SetGenerateOverlapEvents(false);
	Door->SetCanEverAffectNavigation(false);

	for (int32 i = 0; i < 2; ++i)
	{
		UStaticMeshComponent* W = CreateDefaultSubobject<UStaticMeshComponent>(i == 0 ? TEXT("WheelL") : TEXT("WheelR"));
		W->SetupAttachment(RootComponent);
		W->SetMobility(EComponentMobility::Movable);
		// The body's collision already stops him; spinning colliders would only cost.
		W->SetCollisionProfileName(UCollisionProfile::NoCollision_ProfileName);
		W->SetGenerateOverlapEvents(false);
		W->SetCanEverAffectNavigation(false);
		Wheels.Add(W);
	}
}

void ADragonCageCart::InitFromDef(const FHuntStructureDef& InDef, int32 InCamp)
{
	Super::InitFromDef(InDef, InCamp);
	// The body goes through the base loader (it tints the stand-in); its size is re-applied each pose.
	LoadMesh(FName(TEXT("cage_cart_body")), LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube")), FVector(4.4, 2.3, 0.3));
	if (Mesh)
	{
		if (Mesh->GetStaticMesh() && Mesh->GetStaticMesh()->GetPathName().StartsWith(TEXT("/Engine/"))) Mesh->ComponentTags.AddUnique(StandInTag);
		else Mesh->ComponentTags.Remove(StandInTag);
	}
	SetPart(Cage, TEXT("cage_cart_cage"), TEXT("Cube"), FLinearColor(0.12f, 0.09f, 0.06f), this);
	SetPart(Door, TEXT("cage_cart_door"), TEXT("Cube"), FLinearColor(0.16f, 0.12f, 0.08f), this);
	for (const TObjectPtr<UStaticMeshComponent>& W : Wheels) SetPart(W, TEXT("cage_cart_wheel"), TEXT("Cylinder"), FLinearColor(0.18f, 0.13f, 0.08f), this);

	Road = nullptr;
	Phase = ECartPhase::Parked;
	S = 0.f; Speed = 0.f;
	RockAmp = 0.f; RockPhase = 0.f; RockStreak = 0; LastRockDir = 0;
	TipT = 99.f; TipYawSide = 1.f; WarnT = 0.f;
	bDoorOpen = false; LockHits = 0;
	Occupants.Reset();
	ApplyCartPose(this, FCartPose(), 0.f);
}

void ADragonCageCart::PlaceOnRoad(const FHuntRoadDef* InRoad, float InS)
{
	Road = InRoad;
	S = Road ? FMath::Clamp(InS, 0.f, Road->LengthM) : 0.f;
	Phase = ECartPhase::Parked;
	Speed = 0.f;
	RockAmp = 0.f; RockPhase = 0.f; RockStreak = 0; LastRockDir = 0;
	TipT = 99.f; WarnT = 0.f;
	bDoorOpen = false; LockHits = 0;
	Occupants.Reset();
	if (Door) Door->SetRelativeRotation(FRotator::ZeroRotator);
	Tick(0.f);
	// The captive's pawn reads GetCaptiveTransformM in its own tick: make the cart tick first, so he
	// rides where the cart is THIS frame (no one-frame lag between cage and dragon).
	if (const UWorld* World = GetWorld())
		if (const APlayerController* PC = World->GetFirstPlayerController())
			if (APawn* P = PC->GetPawn()) P->AddTickPrerequisiteActor(this);
	UE_LOG(LogDragon, Log, TEXT("[Hunt] cart on %s at %.0f m (ford at %.0f m)"), Road ? *Road->Id.ToString() : TEXT("none"), S, Road ? Road->FordDistance() : 0.f);
}

void ADragonCageCart::StartHauling()
{
	if (!Road) { UE_LOG(LogDragon, Warning, TEXT("[Hunt] cart: StartHauling with no road")); return; }
	if (Phase == ECartPhase::Tipping || Phase == ECartPhase::Tipped) return;
	Phase = IsAtFord() ? ECartPhase::AtFord : ECartPhase::Hauling;
	UE_LOG(LogDragon, Log, TEXT("[Hunt] cart hauling at %.1f m/s"), Road->SpeedMS);
}

void ADragonCageCart::Stop()
{
	if (Phase == ECartPhase::Tipping || Phase == ECartPhase::Tipped) return;
	Phase = ECartPhase::Stopped;
	Speed = 0.f;
	WarnT = 0.f;
	UE_LOG(LogDragon, Log, TEXT("[Hunt] cart stopped at %.0f m"), S);
}

bool ADragonCageCart::IsAtFord() const
{
	return Road && Road->CumM.IsValidIndex(Road->FordIndex) && FMath::Abs(S - Road->FordDistance()) <= Road->FordRadiusM;
}

void ADragonCageCart::Rock(int32 Dir, bool bOnBeat)
{
	if (Phase == ECartPhase::Tipping || Phase == ECartPhase::Tipped) return;
	Dir = Dir < 0 ? -1 : 1;
	// TipT doubles as the throw clock before the tip (seconds since the last weight throw): a throw
	// after StreakTimeoutS is a new streak, so "four in a row" means four consecutive beats.
	const bool bFresh = TipT > StreakTimeoutS;
	if (bOnBeat)
	{
		RockStreak = (bFresh ? 0 : RockStreak) + 1;
		// The streak carries the amplitude: four on the beat in a row is >= 1 whatever the decay did.
		RockAmp = FMath::Min(1.25f, FMath::Max(RockAmp + 0.25f, 0.25f * RockStreak));
	}
	else
	{
		// Off the beat he fights his own sway.
		RockStreak = 0;
		RockAmp *= 0.5f;
	}
	// Away from the ford the haulers lean on the shafts and steady it: it sways, it never goes.
	if (!IsAtFord()) RockAmp = FMath::Min(RockAmp, 0.9f);
	// Pull the sway's phase toward this throw's side; weighted by how little it is swaying already,
	// so a big swing is never snapped (the throws on the beat keep it in phase by themselves).
	const float Want = Dir > 0 ? 0.f : PI;
	const float Err = FMath::FindDeltaAngleRadians(RockPhase, Want);
	RockPhase += Err * FMath::Clamp(1.f - 0.8f * RockAmp, 0.15f, 1.f);
	LastRockDir = Dir;
	TipT = 0.f;
	DragonHuntSfx::CartCreak(this, GetActorLocation() + FVector(0.0, 0.0, 150.0), RockAmp);

	if (IsAtFord() && RockStreak >= 4 && RockAmp >= 1.f && WarnT <= 0.f)
	{
		// It is going: the haulers feel it, shout and let go. Over AWAY from where people are.
		float Left = 0.f, Right = 0.f;
		if (const UDragonHuntSubsystem* Hunt = GetHunt())
		{
			const FTransform Base = GetActorTransform();
			for (const FHuntPerson& P : Hunt->GetPeople())
			{
				if (P.bInside) continue;
				const FVector L = Base.InverseTransformPosition(P.PosM * DragonUnits::M) / DragonUnits::M;
				if (FMath::Abs(L.X) > 12.0 || FMath::Abs(L.Y) > 12.0) continue;
				if (L.Y > 0.3) Right += 1.f; else if (L.Y < -0.3) Left += 1.f;
			}
		}
		TipYawSide = Right < Left ? 1.f : Left < Right ? -1.f : (float)LastRockDir;
		WarnT = KINDA_SMALL_NUMBER;
		Occupants.Reset();
		UE_LOG(LogDragon, Log, TEXT("[Hunt] cart: \"Hold it!\" - the haulers let go (tip side %s, people L%.0f R%.0f)"), TipYawSide > 0.f ? TEXT("right") : TEXT("left"), Left, Right);
	}
}

void ADragonCageCart::GetTipBox(FVector& OutCentreM, FVector2D& OutHalfM, float& OutYawRad) const
{
	// From the low wheel's line out to where the roof lands, plus the bed's own footprint (it rises).
	const float Lo = -WheelY, Hi = TipReachY;
	const float CentreY = TipYawSide * 0.5f * (Lo + Hi);
	const FTransform Base = GetActorTransform();
	OutCentreM = Base.TransformPosition(FVector(TipBoxCentreX * 100.0, CentreY * 100.0, 0.0)) / DragonUnits::M;
	OutHalfM = FVector2D(TipBoxHalfX, 0.5f * (Hi - Lo));
	OutYawRad = FMath::DegreesToRadians((float)Base.Rotator().Yaw);
}

bool ADragonCageCart::CanTip() const
{
	if (!Road || !IsAtFord()) return false;
	if (Phase == ECartPhase::Tipping || Phase == ECartPhase::Tipped || Phase == ECartPhase::Parked) return false;
	// S3: the haulers have dropped the rope ...
	if (Occupants.Num() > 0) return false;
	// ... and nobody stands within 3 m of where it falls.
	const UDragonHuntSubsystem* Hunt = GetHunt();
	if (!Hunt) return true;
	FVector C; FVector2D Half; float Yaw;
	GetTipBox(C, Half, Yaw);
	std::vector<DragonCore::Vec3>& Ppl = PeopleScratch();
	Ppl.clear();
	const float Near2 = FMath::Square(Half.Size() + 6.f);
	for (const FHuntPerson& P : Hunt->GetPeople())
		if (!P.bInside && FVector::DistSquaredXY(P.PosM, C) < Near2) Ppl.emplace_back(P.PosM.X, P.PosM.Y, P.PosM.Z);
	return DragonCore::Hunt::Safety::CartTipClear(DragonCore::Vec3(C.X, C.Y, C.Z), Half.X, Half.Y, Yaw, Ppl, 3.0);
}

FTransform ADragonCageCart::GetCaptiveTransformM() const
{
	if (Phase == ECartPhase::Tipped)
	{
		// He is out of the sprung door, in the water behind the cart, facing away from it.
		const FTransform Base = GetActorTransform();
		FVector At = Base.TransformPosition(FVector((DoorX - 1.7f) * 100.0, TipYawSide * 1.6 * 100.0, 0.0)) / DragonUnits::M;
		if (const UDragonHuntSubsystem* Hunt = GetHunt()) At.Z = Hunt->GetTerrain().HeightAt(At.X, At.Y);
		const FRotator R(0.0, Base.Rotator().Yaw + 180.0, 0.0);
		return FTransform(R, At);
	}
	if (!CageRoot) return FTransform(GetActorRotation(), GetActorLocation() / DragonUnits::M);
	const FTransform T = CageRoot->GetComponentTransform();
	const FVector At = T.TransformPosition(FeetLocalM * DragonUnits::M) / DragonUnits::M;
	FRotator R = T.Rotator();
	// Going over he slides with it; the pawn is never laid past 35 degrees (its rig is not built for it).
	R.Roll = FMath::Clamp(R.Roll, -35.0, 35.0);
	R.Pitch = FMath::Clamp(R.Pitch, -35.0, 35.0);
	return FTransform(R, At);
}

FVector ADragonCageCart::GetHaulSlotM(int32 K) const
{
	// The drag-rope is long enough that the haulers walk OUTSIDE the tip box grown by 3 m (its front
	// edge is x 5.5): they never have to be told to get clear, only to let go. The escorts walk beside
	// it on the road and ahead of it in the ford (the only place it can go over); once it is going, the
	// haulers draw off to the side away from the fall and nobody crosses in front of it (IMPL_M2 S3).
	K = FMath::Clamp(K, 0, 5);
	const bool bClear = WarnT > 0.f || Phase == ECartPhase::Tipping || Phase == ECartPhase::Tipped;
	const float Away = -TipYawSide;
	FVector L;
	if (K < 4)
	{
		const float X = K < 2 ? 6.0f : 7.2f;
		const float Y = (K % 2 == 0) ? -0.7f : 0.7f;
		L = bClear ? FVector(X + 1.0f, Away * (1.5f + 1.2f * (K % 2)), 0.f) : FVector(X, Y, 0.f);
	}
	else
	{
		const float Side = K == 4 ? -1.f : 1.f;
		// In the ford they go ahead with the haulers, clear of whichever side it might go over.
		if (!bClear) L = IsAtFord() ? FVector(6.2f, Side * 3.0f, 0.f) : FVector(-0.6f, Side * 2.9f, 0.f);
		else L = FVector(6.8f, Side * (Side == TipYawSide ? 2.2f : 3.6f), 0.f);   // already ahead: they stay forward
	}
	FVector At = GetActorTransform().TransformPosition(L * DragonUnits::M) / DragonUnits::M;
	if (const UDragonHuntSubsystem* Hunt = GetHunt()) At.Z = Hunt->GetTerrain().HeightAt(At.X, At.Y);
	return At;
}

void ADragonCageCart::OnDragonForce(const FDragonForceEvent& Event)
{
	if (Event.Kind != EDragonForce::Spark) return;
	// The lock (night route): the door's latch post. Two sparks on it and the pin gives.
	if (Phase != ECartPhase::Parked && !bDoorOpen && CageRoot)
	{
		const FVector LockM = CageRoot->GetComponentTransform().TransformPosition(FVector(DoorX * 100.0, LockY * 100.0, LockZ * 100.0)) / DragonUnits::M;
		if (FVector::Dist(Event.AtM, LockM) <= 1.6f)
		{
			++LockHits;
			UE_LOG(LogDragon, Log, TEXT("[Hunt] cart lock hit %d"), LockHits);
			if (LockHits >= 2)
			{
				bDoorOpen = true;
				DragonHuntSfx::CartCreak(this, LockM * DragonUnits::M, 1.f);
				UE_LOG(LogDragon, Log, TEXT("[Hunt] cart: the door pin breaks"));
			}
			return;
		}
	}
	// An empty cart in the camp chars like any other structure.
	if (Phase == ECartPhase::Parked && Occupants.Num() == 0) Super::OnDragonForce(Event);
}

void ADragonCageCart::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	UDragonHuntSubsystem* Hunt = GetHunt();
	const bool bFrozen = Hunt && Hunt->IsFrozen();
	const float Dt = bFrozen ? 0.f : FMath::Clamp(DeltaSeconds, 0.f, 0.1f);
	if (Phase == ECartPhase::Parked && !Road && RockAmp <= 0.f && !bDoorOpen && Dt > 0.f) return;   // in the camp, empty

	// --- the haulers on the rope (they are the cart's occupants until they let go) ---
	const bool bHauled = Phase == ECartPhase::Hauling || Phase == ECartPhase::AtFord || Phase == ECartPhase::Rocking;
	if (Hunt && bHauled && WarnT <= 0.f)
	{
		Occupants.Reset();
		const TArray<FHuntPerson>& People = Hunt->GetPeople();
		for (int32 i = 0; i < People.Num(); ++i)
			if (People[i].Camp == Camp && People[i].Duty == EHuntDuty::Haul && !People[i].IsDown()) Occupants.Add(i);
	}

	// --- moving along the road ---
	const float S0 = S;
	if (Road && bHauled && Dt > 0.f)
	{
		const float Want = WarnT > 0.f ? 0.f : IsAtFord() ? FordSpeedMS : Road->SpeedMS;
		Speed = FMath::FInterpConstantTo(Speed, Want, Dt, 0.8f);
		S = FMath::Min(S + Speed * Dt, Road->LengthM);
		if (S >= Road->LengthM - 0.01f) Stop();
		else if (WarnT <= 0.f) Phase = IsAtFord() ? (RockAmp > 0.3f ? ECartPhase::Rocking : ECartPhase::AtFord) : ECartPhase::Hauling;
	}

	// --- the rock: decay, the streak's timeout, the sway's own swing ---
	if (Phase != ECartPhase::Tipping && Phase != ECartPhase::Tipped)
	{
		TipT += Dt;
		if (WarnT <= 0.f)
		{
			RockAmp = FMath::Max(0.f, RockAmp - RockDecay * Dt);
			if (TipT > StreakTimeoutS) RockStreak = 0;
		}
		RockPhase = FMath::Fmod(RockPhase + Dt * 2.f * PI / SwayPeriodS, 2.f * PI);
	}

	// --- the warning, the tip ---
	if (WarnT > 0.f && Phase != ECartPhase::Tipping && Phase != ECartPhase::Tipped)
	{
		WarnT += Dt;
		RockAmp = FMath::Max(RockAmp, 1.f);      // it teeters on one wheel while they get clear
		if (WarnT >= WarnS && CanTip())
		{
			Phase = ECartPhase::Tipping;
			TipT = 0.f;
			DragonHuntSfx::CartCreak(this, GetActorLocation() + FVector(0.0, 0.0, 150.0), 1.2f);
			UE_LOG(LogDragon, Log, TEXT("[Hunt] cart tipping %s"), TipYawSide > 0.f ? TEXT("right") : TEXT("left"));
		}
		else if (WarnT >= WarnS + WarnGraceS)
		{
			// Someone is in the way (S3): it rocks back and the haulers steady it. Try again.
			WarnT = 0.f;
			RockStreak = 0;
			RockAmp = 0.3f;
			UE_LOG(LogDragon, Log, TEXT("[Hunt] cart: rocks back - someone in the way, the haulers steady it"));
		}
	}
	if (Phase == ECartPhase::Tipping)
	{
		TipT += Dt;
		if (TipT >= TipS)
		{
			TipT = TipS;
			Phase = ECartPhase::Tipped;
			bDoorOpen = true;
			Speed = 0.f;
			WarnT = 0.f;
			// S3 asserted again where it matters: as it lands.
			FVector C; FVector2D Half; float Yaw;
			GetTipBox(C, Half, Yaw);
			if (Hunt)
			{
				std::vector<DragonCore::Vec3>& Ppl = PeopleScratch();
				Ppl.clear();
				for (const FHuntPerson& P : Hunt->GetPeople()) if (!P.bInside) Ppl.emplace_back(P.PosM.X, P.PosM.Y, P.PosM.Z);
				if (!DragonCore::Hunt::Safety::CartTipClear(DragonCore::Vec3(C.X, C.Y, C.Z), Half.X, Half.Y, Yaw, Ppl, 3.0))
					Hunt->SafetyFailed(TEXT("S3 cart tip"), FString::Printf(TEXT("a person within 3 m of the landing box at %s"), *C.ToString()));
			}
			// Into the water: the crash, the splash, a wave across the ford.
			const FVector Land = GetActorTransform().TransformPosition(FVector(TipBoxCentreX * 100.0, TipYawSide * 3.0 * 100.0, 0.0));
			const float WaterZ = (float)Land.Z + (Road ? Road->FordDepthM : 0.9f) * 100.f * 0.5f;
			const FVector Splash(Land.X, Land.Y, WaterZ);
			DragonSfx::Splash(this, Splash, 1.f);
			DragonHuntSfx::CartCreak(this, Splash, 1.2f);
			if (ADragonWake* Wake = ADragonWake::Get(this)) Wake->Disturb(Splash, 520.f, -0.8f, 1.f);
			if (ADragonFX* FX = ADragonFX::Get(this))
				for (int32 k = 0; k < 28; ++k)
				{
					FDragonPuff P;
					P.Channel = 1;
					P.Kind = EDragonPuff::Spray;
					const float A = k * 2.39996f;
					const float Rr = 80.f + 220.f * ((k * 37) % 11) / 10.f;
					P.Pos = Splash + FVector(FMath::Cos(A) * Rr, FMath::Sin(A) * Rr * 0.6f, 20.f);
					P.Vel = FVector(FMath::Cos(A) * 250.f, FMath::Sin(A) * 250.f, 400.f + 35.f * (k % 9));
					P.Drag = 0.8f; P.Gravity = 980.f;
					P.Life = 1.2f + 0.05f * (k % 8);
					P.Size0 = 60.f; P.Size1 = 200.f; P.Stretch = 0.002f;
					P.Colour0 = FLinearColor(0.95f, 0.97f, 1.f); P.Colour1 = FLinearColor(0.88f, 0.9f, 0.92f);
					P.Intensity = 0.7f; P.FadeIn = 0.02f;
					FX->Spawn(P);
				}
			UE_LOG(LogDragon, Log, TEXT("[Hunt] cart tipped into the ford; door sprung"));
		}
	}

	// --- in the water: wading wakes; on the road: the wheels' creak every few metres ---
	if (Road && Dt > 0.f && Speed > 0.1f)
	{
		if (IsAtFord())
			if (ADragonWake* Wake = ADragonWake::Get(this))
				for (int32 i = 0; i < 2; ++i)
				{
					const FVector Hub = GetActorTransform().TransformPosition(FVector(AxleX * 100.0, (i ? 1.0 : -1.0) * WheelY * 100.0, Road->FordDepthM * 50.0));
					Wake->Disturb(Hub, 70.f, -0.12f, 0.35f);
				}
		if (FMath::FloorToInt(S / 3.4f) != FMath::FloorToInt(S0 / 3.4f))
			DragonHuntSfx::CartCreak(this, GetActorLocation() + FVector(0.0, 0.0, 80.0), 0.22f);
	}

	// --- placement on the road (the upright frame) ---
	if (Road && Phase != ECartPhase::Tipping && Phase != ECartPhase::Tipped)
	{
		FVector Dir = FVector::ForwardVector;
		FVector P = Road->AtDistance(S, &Dir);
		Dir.Z = 0.0;
		Dir = Dir.GetSafeNormal(UE_SMALL_NUMBER, FVector::ForwardVector);
		const FVector Right(-Dir.Y, Dir.X, 0.0);
		double Pitch = 0.0, Roll = 0.0;
		if (Hunt)
		{
			const FHuntTerrain& T = Hunt->GetTerrain();
			const FVector F = P + Dir * 2.0, B = P - Dir * 2.0, L = P - Right * WheelY, R = P + Right * WheelY;
			const double HF = T.HeightAt(F.X, F.Y), HB = T.HeightAt(B.X, B.Y), HL = T.HeightAt(L.X, L.Y), HR = T.HeightAt(R.X, R.Y);
			P.Z = 0.5 * (HL + HR);
			Pitch = FMath::RadiansToDegrees(FMath::Atan2(HF - HB, 4.0));
			// UE roll + puts the +Y (right) side down: the right wheel higher means a negative roll.
			Roll = -FMath::RadiansToDegrees(FMath::Atan2(HR - HL, 2.0 * WheelY));
		}
		SetActorLocationAndRotation(P * DragonUnits::M, FRotator(FMath::Clamp(Pitch, -20.0, 20.0), FMath::RadiansToDegrees(FMath::Atan2(Dir.Y, Dir.X)), FMath::Clamp(Roll, -15.0, 15.0)));
		Def.PosM = P;     // the reactor is where the cart is
	}

	// --- the pose ---
	FCartPose Pose;
	Pose.SpinRad = S / WheelR;
	if (Phase == ECartPhase::Tipping || Phase == ECartPhase::Tipped)
	{
		const float U = FMath::Clamp(TipT / TipS, 0.f, 1.f);
		Pose.RollDeg = TipYawSide * 90.f * U * U;   // gathering speed as it goes, like a fall
	}
	else
	{
		Pose.RollDeg = RockAmp * RockMaxDeg * FMath::Sin(RockPhase);
		if (WarnT > 0.f) Pose.RollDeg += TipYawSide * (4.f + 5.f * FMath::Min(WarnT / WarnS, 1.f));
		Pose.CageSwayDeg = RockAmp * 2.5f * FMath::Sin(RockPhase - 0.6f);
	}
	// The door's state is its own swing (the hinge yaw is the only rotation in its relative transform).
	float DoorDeg = Door ? (float)Door->GetRelativeRotation().Yaw : 0.f;
	DoorDeg = FMath::FInterpConstantTo(DoorDeg, bDoorOpen ? DoorOpenDeg : 0.f, Dt, 160.f);
	ApplyCartPose(this, Pose, DoorDeg);
}
