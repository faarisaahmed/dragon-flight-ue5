#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "GameFramework/Actor.h"
#include "Core/DragonGroundCore.h"
#include "Core/DragonRescueCore.h"
#include "DragonGrabComponent.generated.h"

class ADragonPawn;
class UStaticMeshComponent;

/**
 * The creel prototype (ROADMAP M4 "grab and carry (a creel prototype with passenger comfort)"; STORY_BIBLE §3.4
 * "People ride only in a creel or net-basket held in his claws, like an osprey with a fish. Never on his back.";
 * §3.5 passenger comfort; IMPL_M4 §11.5). A willow creel (Data/LairKit/creel.glb: its origin is the grip loop) with an
 * islander sitting in it (the M2 rigid body's torso and head: head and shoulders over the rim).
 */
UCLASS()
class DRAGONFLIGHT_API ADragonCreel : public AActor
{
	GENERATED_BODY()

public:
	ADragonCreel();
	virtual void BeginPlay() override;

	/** Sets the creel standing on the ground at GroundM (metres), facing YawDeg. */
	void PlaceOnGround(const FVector& GroundM, float YawDeg);
	/** Hangs it from his claws: GripM (metres), his heading, and the swing (deg, pitch forward/back and roll). */
	void Hang(const FVector& GripM, float YawDeg, float SwingPitch, float SwingRoll);
	float GetMassKg() const { return bRescue ? DragonCore::Rescue::KolbeinnKg : DragonCore::Carry::CreelKg + (bPassenger ? DragonCore::Carry::PassengerKg : 0.0); }
	/**
	 * M8a (IMPL_M8 §4): a person in his forefeet with no creel - Kolbeinn plucked from the surf in his mail (138 kg: the
	 * short-lift band of DragonCore::Carry::LimitsFor, climb x0.35 and a Wind drain). The basket is hidden; the man hangs
	 * under the grip, held under the arms.
	 */
	void SetRescue(bool bOn);
	bool IsRescue() const { return bRescue; }
	bool HasPassenger() const { return bPassenger; }
	void SetPassenger(bool bOn);
	/** (FIX_WorldRealism) logs the basket's and the passenger's parts (where, how big, shown or not). */
	void LogPassenger() const;
	/** The grip loop (metres): what his claws close on. */
	FVector GetGripM() const { return GetActorLocation() / 100.0; }

	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> Basket;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> Torso;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> Head;

private:
	bool bPassenger = true;
	bool bRescue = false;
};

/**
 * Grab and carry (IMPL_M4 §11.5). On ADragonPawn, ticked by it after it moved.
 *   On his feet within 6 m of a creel's grip, "Hold R to take the creel": 0.6 s and it is in his claws (SetCarrying).
 *   Flying with it: the load's limits (UDragonNeedsComponent::SetCarryLoad: no burst or turbo, climb x0.7 for the
 *   creel and a passenger, 76 kg) and the passenger's comfort (DragonCore::Carry::Comfort from his bank, roll rate,
 *   turn, climb, sink and felt g; a hard landing costs 25). The creel swings under him (a damped lean toward his
 *   acceleration, eased: stable at any frame rate).
 *   Landing with it, he sets it down where he stands; the passenger's comfort is logged.
 * Logs: "[Carry] grab ...", "[Carry] comfort <c> (<cause>) roll ... climb ..." every 2 s in shots/telemetry,
 * "[Carry] the passenger panics ..." once, "[Carry] set down ... comfort <c> (worst <w>)".
 */
UCLASS(ClassGroup = (Dragon), meta = (BlueprintSpawnableComponent))
class DRAGONFLIGHT_API UDragonGrabComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UDragonGrabComponent();
	virtual void BeginPlay() override;

	/** Every pawn frame, after it moved (Interact held this frame). */
	void TickGrab(float Dt, bool bInteractHeld);

	bool IsCarrying() const { return Held.IsValid(); }
	ADragonCreel* GetHeld() const { return Held.Get(); }
	const DragonCore::Carry::Comfort& GetComfort() const { return Comfort; }
	/** Shots and console: into his claws at once (he may be flying). */
	bool PickUp(ADragonCreel* Creel);
	/** Set it down where he is (on the ground under the grip). */
	void SetDown(const TCHAR* Why);

private:
	ADragonPawn* GetPawn() const;
	ADragonCreel* NearestCreel(float MaxM) const;
	FVector GripM() const;

	TWeakObjectPtr<ADragonCreel> Held;
	DragonCore::Carry::Comfort Comfort;
	float HoldT = 0.f;
	float LogT = 0.f;
	float PrevRollDeg = 0.f, PrevHeading = 0.f, PrevVz = 0.f;
	FVector PrevVel = FVector::ZeroVector;
	float SwingPitch = 0.f, SwingRoll = 0.f, FeltG = 1.f;
	bool bWasGrounded = false, bPanicLogged = false, bHaveLast = false;
	bool bTelemetry = false;
};
