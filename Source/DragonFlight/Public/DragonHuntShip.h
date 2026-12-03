#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "DragonHuntTypes.h"
#include "DragonHuntShip.generated.h"

class UStaticMeshComponent;
class ADragonPerson;

/**
 * One of the Tíund's boats (ROADMAP M6 "Hunt ships v1"; SYS_Hunters §5.3; IMPL_M6 §14): the net-knarr (knarr_a: drop-net
 * spars rigged, the net-pen in the hold, the striped sail set), the supply knarr (knarr_b), the harpoon færing (sexaering_a,
 * six oars rowed in code) and the word-boat (the village's faering_a). Kinematic: the hunt subsystem steers the record
 * (DragonCore::Hunt::Ship::Boat) and this body rides ADragonSea::SurfaceM at the hull's waterline, pitched and rolled to the
 * swell under its bow, stern and beam, heeled into its turns. It never sinks, with or without anyone aboard (STORY_BIBLE
 * §2.1). Its crew are skeletal people (the IMPL_People2 bodies) seated at the oars or standing at their work.
 */
UCLASS(NotPlaceable)
class DRAGONFLIGHT_API ADragonHuntShip : public AActor
{
	GENERATED_BODY()

public:
	ADragonHuntShip();
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;

	/** Kind: 0 net-knarr, 1 harpoon færing, 2 supply knarr, 3 word-boat (DragonCore::Hunt::Ship::Kind). */
	void Setup(uint8 Kind, FName Id, int32 Crew);
	/** Pose on the sea at PosM (Z ignored: the sea's), facing YawRad; OarPhase 0..1; TurnRate heels it; bStrike: the harpooner throws. */
	void ApplyPose(const FVector& PosM, float YawRad, float SpeedMS, float OarPhase, float TurnRate, bool bStrike, float Dt, const FVector& DragonM, double Clock);
	/** The bow (the harpoon's rest) in metres, world. */
	FVector GetBowM() const;
	float GetLengthM() const { return LengthM; }

	UPROPERTY(VisibleAnywhere, Category = "Ship") TObjectPtr<USceneComponent> Root;
	UPROPERTY(VisibleAnywhere, Category = "Ship") TObjectPtr<UStaticMeshComponent> Hull;
	UPROPERTY(Transient) TArray<TObjectPtr<UStaticMeshComponent>> Oars;
	UPROPERTY(Transient) TArray<TObjectPtr<ADragonPerson>> CrewActors;

private:
	uint8 Kind = 0;
	FName ShipId;
	float LengthM = 16.5f, BeamM = 4.6f, DraftM = 0.9f;
	struct FSeat { FVector LocalM; float YawDeg = 0.f; EHuntAct Act = EHuntAct::Sit; bool bSit = true; };
	TArray<FSeat> Seats;
	TArray<FHuntPerson> CrewRecs;
	TArray<FVector> TholesLocal;
	float RollSm = 0.f, PitchSm = 0.f, HeelSm = 0.f;
};
