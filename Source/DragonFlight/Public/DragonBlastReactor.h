#pragma once

#include "CoreMinimal.h"
#include "UObject/Interface.h"
#include "DragonHuntTypes.h"
#include "DragonBlastReactor.generated.h"

/** What the dragon did to the world around him (SYS_Hunters §8; ROADMAP C9, C32). */
enum class EDragonForce : uint8
{
	Spark,          // a spark landed (ground burst): full effect on gear and structures
	AirBurst,       // the mercy fuse fired short of a person: concussive flash, no flame, no scorch
	Downwash,       // hovering low (AGL < 18 m): continuous, Strength 0..1 per frame (Dt given)
	TailSweep,      // a 6 m arc behind him on the ground
	Huff,           // fear radius 60 m
	LowPass,        // burst at AGL < 12 m along his line
	Count
};

/** One application of a force. Positions in metres. */
struct DRAGONFLIGHT_API FDragonForceEvent
{
	EDragonForce Kind = EDragonForce::Spark;
	FVector AtM = FVector::ZeroVector;
	float RadiusM = 0.f;
	/** TailSweep: the arc's centre direction (unit, horizontal); LowPass: his velocity direction. */
	FVector DirM = FVector::ZeroVector;
	float Strength = 1.f;
	/** Downwash: seconds this frame covers (snuffing and blowing away accumulate). */
	float Dt = 0.f;
	/** He is wet (Wet > 0.5): downwash douses rather than fans. */
	bool bWet = false;
};

UINTERFACE(MinimalAPI, meta = (CannotImplementInterfaceInBlueprint))
class UDragonBlastReactor : public UInterface
{
	GENERATED_BODY()
};

/**
 * Anything in the hunt that the dragon's spark, wings, tail or huff can act on (SYS_Hunters §8.3): every
 * ADragonHuntStructure (net rack, brazier, horn post, lean-to, cage cart) implements it. People are NOT
 * reactors: UDragonHuntSubsystem::Blast / DragonVerb handle them directly through the safety rules
 * (DragonHuntSafety.h), because a person's response is a mind and a safe shove, not a fire state.
 *
 * Registration: a reactor calls UDragonHuntSubsystem::RegisterReactor(this) in BeginPlay and
 * UnregisterReactor in EndPlay. Dispatch is by distance (GetReactorPosM / GetReactorRadiusM), no
 * physics overlap and no new collision channel (C25).
 *
 * The safety contract (IMPL_M2 §7, S3): a reactor never collapses, tips or drops anything heavy while
 * IsOccupied() or while a person stands within 3 m of its footprint (DragonCore::Hunt::Safety).
 */
class DRAGONFLIGHT_API IDragonBlastReactor
{
	GENERATED_BODY()

public:
	virtual void OnDragonForce(const FDragonForceEvent& Event) = 0;
	virtual FVector GetReactorPosM() const = 0;
	/** The footprint's radius: a force reaches this reactor when |At - Pos| < Event.RadiusM + this. */
	virtual float GetReactorRadiusM() const = 0;
	virtual bool IsOccupied() const { return false; }
};
