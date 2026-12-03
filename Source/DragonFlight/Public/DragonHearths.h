#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "DragonHearths.generated.h"

/**
 * Settlements look lived in (ROADMAP M3 "house state"; SYS_OpenWorld §10.1; IMPL_M3 §6.3): hearth
 * smoke from roofs, door lamps at dusk, and the beacon fires (Austrvarða above all), without
 * touching the village's instanced meshes (the plots come from UDragonPlacesSubsystem).
 *
 *  - Smoke: plots with role house | hall | hut within 1.5 km of the camera, 05:30-23:00 (and all
 *    night in Act III's cold, SeasonShift > 0.3): one ADragonFX smoke puff per 2 s per chimney at
 *    the roof's ridge (plot h + the kind's ridge height from the table in DragonHearths.cpp), drifting
 *    with ADragonSky::GetWind. At most 48 chimneys (nearest first), re-chosen every 2 s.
 *  - Lamps: when the sun is below 4° (ADragonSky), houses and halls within 1.2 km get a warm door
 *    glow sprite (ADragonFX glow, 1.2 m, flicker) at the door side (local +X after the kit offset,
 *    1.4 m up); the nearest 6 register DoorTorch gameplay lights (UDragonLightSubsystem) so the
 *    hunt's perception and the point-light pool see them. Barred doors (Fear) are M5.
 *  - Beacons: Places.json cairns flagged "lit", plus Austrvarða (landmark place_austrvarda) while
 *    the world flag `austrvarda_lit` is set (STORY_BIBLE §4.2: cold for a hundred years until Ch I's
 *    hook): a Beacon gameplay light (400 m) and a fire (ADragonFX fire + embers + smoke, hunt FX
 *    channel) at the place's fire height (Places.json "fireH": 41.5 m for austrvarda_a, from
 *    Data/Village/kit_norse_sockets.json). Every place with fireH >= 0 is a beacon; it starts lit when
 *    flagged "lit", and story actions light or douse it (SetBeaconLit). Mór's small cairn on Varðfell
 *    (cairn_vardfell) is flagged "lit" (her spring fire); Austrvarða follows the flag above.
 *
 * Spawned by ADragonGameMode::StartPlay beside the village (integrator edit G1). -NoHearths turns it
 * off (the A/B for the Bench). Ticks at 4 Hz on game time; budget <= 0.15 ms.
 */
UCLASS(NotPlaceable)
class DRAGONFLIGHT_API ADragonHearths : public AActor
{
	GENERATED_BODY()

public:
	ADragonHearths();
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;
	virtual void Tick(float DeltaSeconds) override;

	static ADragonHearths* Get(const UObject* WorldContext);

	/** Lights or puts out a beacon by its Places.json id (story actions: "cairn_vardvik", "place_austrvarda"). */
	void SetBeaconLit(FName PlaceId, bool bLit);
	/** M6b (IMPL_M6 §13): a beacon that is not a Places.json cairn (the Tíund's relay posts on Hestr, Steðji, Ketill's rim...),
	 *  its fire at FireM (metres); cold until SetBeaconLit. Kept across the plots' gathering. */
	void AddBeacon(FName Id, const FVector& FireM);
	bool IsBeaconLit(FName PlaceId) const;
	/** AutoShot: everything settled now (smoke already risen, lamps on per the hour) so a shot is not empty. */
	void Prewarm();
	/**
	 * M4 (drying wings, IMPL_M4 §5.3): the warmth of the nearest LIT beacon at a point (cm), 1 at its foot falling
	 * to 0 at RadiusCm horizontally (and nothing more than 40 m above or below the fire). 0 when none is lit near.
	 */
	float WarmthAt(const FVector& PosCm, float RadiusCm = 2500.f) const;
	/**
	 * M5 (IMPL_M5 §5.1): a frightened household bars its door; the lamp beside it goes dark until unbarred. NearM is
	 * the door (metres): the house plot nearest it within 15 m. UDragonSettlementDirector calls it.
	 */
	void SetBarred(const FVector& NearM, bool bBarred);
	int32 NumBarred() const { return BarredCm.Num(); }

private:
	struct FChimney { FVector TopCm = FVector::ZeroVector; float NextPuffS = 0.f; };
	struct FLamp { FVector AtCm = FVector::ZeroVector; int32 LightId = INDEX_NONE; float Phase = 0.f; };
	struct FBeacon { FName PlaceId; FVector FireCm = FVector::ZeroVector; bool bLit = false; int32 LightId = INDEX_NONE; float NextPuffS = 0.f; };

	void GatherPlots();
	void UpdateChimneys(const FVector& CamCm, float Dt);
	void UpdateLamps(const FVector& CamCm, float SunElevationDeg);
	void UpdateBeacons(float Dt);

	struct FHearthPlot { FVector BaseCm = FVector::ZeroVector; float YawDeg = 0.f; float RidgeM = 4.f; bool bLamp = true; float DoorM = 3.f; /* P4: door face along the kit's +X, m */ };
	TArray<FHearthPlot> Plots;
	TArray<FChimney> Chimneys;
	TArray<FLamp> Lamps;
	TArray<FBeacon> Beacons;
	TArray<FBeacon> ExtraBeacons;   // M6b: AddBeacon's (re-added after GatherPlots resets the list)
	float Clock = 0.f;
	float ReselectClock = 0.f;
	TArray<FVector> BarredCm;   // M5: barred doors (their plots' lamps stay dark)
	bool bGathered = false;
};
