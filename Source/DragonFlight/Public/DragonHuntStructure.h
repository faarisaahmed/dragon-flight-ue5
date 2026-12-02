#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "DragonHuntTypes.h"
#include "DragonBlastReactor.h"
#include "DragonHuntStructure.generated.h"

class UStaticMesh;
class UStaticMeshComponent;
class UDragonHuntSubsystem;

/**
 * A hunt structure (SYS_Hunters §8.3, §8.4; STORY_BIBLE §6.7 net-camps). Spawned by
 * UDragonHuntSubsystem::SpawnStaticSites from Hunt.json; registers itself as a blast reactor.
 * Meshes: /Game/World/Hunt/<Def.Mesh>/<Def.Mesh> (Tools/HuntKit, imported by the builder's
 * ImportHuntKit); a primitive stand-in when missing, so the camp reads before the kit is imported.
 *
 * Collision: BlockAll on the mesh (the dragon lands on and walks round it; the spark hits it), so the
 * spark's ordinary trace finds structures and ADragonPlasma::Explode -> UDragonHuntSubsystem::Blast
 * dispatches OnDragonForce by distance.
 *
 * SAFETY (IMPL_M2 §7 S3): CanCollapse() is false while anyone occupies it or stands within 3 m of its
 * footprint. In M2 nothing collapses at all (towers are H2); the cage cart's tip is the one heavy motion,
 * and it is gated the same way (ADragonCageCart::CanTip).
 */
UCLASS(Abstract, NotPlaceable)
class DRAGONFLIGHT_API ADragonHuntStructure : public AActor, public IDragonBlastReactor
{
	GENERATED_BODY()

public:
	ADragonHuntStructure();
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;
	virtual void Tick(float DeltaSeconds) override;

	/** From the subsystem right after spawning. PosM.Z is already on the ground. */
	virtual void InitFromDef(const FHuntStructureDef& InDef, int32 InCamp);
	const FHuntStructureDef& GetDef() const { return Def; }
	int32 GetCamp() const { return Camp; }
	EHuntStructureKind GetKind() const { return Def.Kind; }

	// IDragonBlastReactor
	virtual void OnDragonForce(const FDragonForceEvent& Event) override;
	virtual FVector GetReactorPosM() const override { return Def.PosM; }
	virtual float GetReactorRadiusM() const override { return Def.RadiusM; }
	virtual bool IsOccupied() const override { return Occupants.Num() > 0; }

	bool CanCollapse() const;
	bool IsBurning() const { return BurnLeft > 0.f; }
	/** People standing at or using it (a hauler on the cart, the horn-man at his post). */
	TArray<int32> Occupants;

	UPROPERTY(VisibleAnywhere, Category = "Hunt") TObjectPtr<UStaticMeshComponent> Mesh;

protected:
	/** Sets Mesh from the kit (or the stand-in primitive with StandInScale). */
	void LoadMesh(FName KitName, UStaticMesh* StandIn, const FVector& StandInScale);
	/** Flames and smoke on the hunt FX channel while burning; ends -> OnBurnt. */
	void StartBurning(float Seconds);
	virtual void OnBurnt() {}
	UDragonHuntSubsystem* GetHunt() const;

	FHuntStructureDef Def;
	int32 Camp = INDEX_NONE;
	float BurnLeft = 0.f;
	float FlameT = 0.f;
};

/** Generic static prop (the lean-to, crates). Reacts to nothing but a spark's scorch. */
UCLASS(NotPlaceable)
class DRAGONFLIGHT_API ADragonHuntProp : public ADragonHuntStructure
{
	GENERATED_BODY()
public:
	virtual void InitFromDef(const FHuntStructureDef& InDef, int32 InCamp) override;
private:
	/** (FIX_WorldRealism) the hearth: sooty kit stones and a ring of scanned field stones round it. */
	void DressHearth();
};

/**
 * The net rack: tarred nets drying on poles. The throw-netters re-arm here (Take). A spark on it: burns
 * 20 s (no person is ever within 3 m when it does: the mercy fuse air-bursts first) and the stock is 0
 * until the next saga day (camp state saved: Hunt blob "rackBurntDay"). Downwash scatters a laid net
 * pile (unusable 60 s). STORY_BIBLE §6.7: "Burn the nets".
 */
UCLASS(NotPlaceable)
class DRAGONFLIGHT_API ADragonNetRack : public ADragonHuntStructure
{
	GENERATED_BODY()
public:
	virtual void InitFromDef(const FHuntStructureDef& InDef, int32 InCamp) override;
	virtual void OnDragonForce(const FDragonForceEvent& Event) override;
	/** One throw-net from the stock; false when empty, burnt or scattered. */
	bool Take();
	/**
	 * A net gleaned from the rack's scattered pile (downwash): one man who goes looking still finds one,
	 * so a lag whose rack was blown about can re-arm once its Bind stage has stalled. False when burnt or empty.
	 */
	bool TakeScattered();
	int32 GetStock() const { return Stock; }
	void Restock(int32 N) { Stock = N; ScatteredLeft = 0.f; }

protected:
	virtual void OnBurnt() override;

private:
	int32 Stock = 6;
	float ScatteredLeft = 0.f;
};

/**
 * The brazier (fire-basket on an iron tripod): a 60 m gameplay light (UDragonLightSubsystem). Lit at dusk
 * by the crew; downwash snuffs it after 1.2 s; a tail sweep tips it (out, coals spill); a spark within 6 m
 * LIGHTS it (fire is his weapon and his betrayer). A tipped brazier is set up and relit by the next crew
 * member who passes (Relight) after 20 s.
 */
UCLASS(NotPlaceable)
class DRAGONFLIGHT_API ADragonBrazier : public ADragonHuntStructure
{
	GENERATED_BODY()
public:
	virtual void InitFromDef(const FHuntStructureDef& InDef, int32 InCamp) override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;
	virtual void OnDragonForce(const FDragonForceEvent& Event) override;
	virtual void Tick(float DeltaSeconds) override;
	int32 GetLightId() const { return LightId; }
	bool IsLit() const;
	bool IsTipped() const { return bTipped; }
	void Relight();

private:
	int32 LightId = INDEX_NONE;
	bool bTipped = false;
	float TippedT = 0.f;
};

/** The horn post: a carved stake with the camp's big cow-horn. The horn-man's Post spot; burns if sparked. */
UCLASS(NotPlaceable)
class DRAGONFLIGHT_API ADragonHornPost : public ADragonHuntStructure
{
	GENERATED_BODY()
public:
	virtual void InitFromDef(const FHuntStructureDef& InDef, int32 InCamp) override;
	virtual void OnDragonForce(const FDragonForceEvent& Event) override;
};

/** The cart's moments (captivity, C12). */
enum class ECartPhase : uint8
{
	Parked,     // at the camp (empty)
	Hauling,    // on the drag-road at Road.SpeedMS, haulers on the rope, the chant drum
	AtFord,     // in the ford's reach: the rock window (the haulers slow to 0.6 m/s on the stones)
	Rocking,    // he is throwing his weight: the cage sways, wheels lift
	Tipping,    // 1.2 s: it goes over (only when CanTip), into the water, AWAY from the haulers
	Tipped,     // on its side in the ford, door sprung
	Stopped     // road end (the shore): waits for the night (the night slip-out route)
};

/**
 * The cage on a two-wheeled drag-cart (ROADMAP C12: "hauled by hood-men along a drag-road: tip it at a
 * ford, or slip out at night"). Bars of oak with iron bands, a hide roof, a pinned door. The dragon rides
 * IN it during captivity (ADragonPawn::SetCaptive -> GetCaptiveTransformM each frame).
 *
 * Road: follows FHuntRoadDef by distance S at Road.SpeedMS while 4 haulers (Duty Haul) walk ahead on the
 * rope and 2 escorts (Duty Escort) beside it; their positions are slots relative to the cart
 * (GetHaulSlotM), so the subsystem's movement just walks them there.
 *
 * Rocking: Rock(+1/-1) is a weight throw (UDragonCaptivity feeds it on the chant's beat); RockAmp builds
 * by 0.25 per throw on the beat (+-0.15 s), decays 0.4/s. At the ford, RockAmp >= 1 four times in a row
 * -> Tipping, IF CanTip(): the haulers have dropped the rope and stepped clear (they feel it going: 1.5 s
 * of "Hold it!" first) and no person is within 3 m of the tip footprint (Safety::CartTipClear). If a
 * person is in the way the cart rocks back and the haulers steady it (try again).
 *
 * Reactor: a spark at the empty cart scorches; at the lock while he is NOT hooded (night route) -> the
 * pin breaks on the second hit (noise 2,500 m).
 */
UCLASS(NotPlaceable)
class DRAGONFLIGHT_API ADragonCageCart : public ADragonHuntStructure
{
	GENERATED_BODY()

public:
	ADragonCageCart();
	virtual void InitFromDef(const FHuntStructureDef& InDef, int32 InCamp) override;
	virtual void Tick(float DeltaSeconds) override;
	virtual void OnDragonForce(const FDragonForceEvent& Event) override;

	/** Puts the cart on Road at distance S (m along it), facing along it, Parked. */
	void PlaceOnRoad(const FHuntRoadDef* InRoad, float S);
	void StartHauling();
	void Stop();
	/** A weight throw: Dir -1 left, +1 right. bOnBeat: within the chant's window. */
	void Rock(int32 Dir, bool bOnBeat);
	bool CanTip() const;
	ECartPhase GetPhase() const { return Phase; }
	float GetRoadS() const { return S; }
	float GetRockAmp() const { return RockAmp; }
	int32 GetRockStreak() const { return RockStreak; }
	bool IsAtFord() const;
	bool IsDoorOpen() const { return bDoorOpen; }
	void OpenDoor() { bDoorOpen = true; }
	int32 GetLockHits() const { return LockHits; }

	/** Where the captive's feet go and which way he faces (m, UE yaw rad), cage sway included. */
	FTransform GetCaptiveTransformM() const;
	/** Hauler/escort slot k (0-3 haulers on the rope ahead, 4-5 escorts beside), m on the ground. */
	FVector GetHaulSlotM(int32 K) const;
	/** The tip footprint (centre, half extents, yaw) the safety test uses. */
	void GetTipBox(FVector& OutCentreM, FVector2D& OutHalfM, float& OutYawRad) const;

	UPROPERTY(VisibleAnywhere, Category = "Hunt") TObjectPtr<USceneComponent> CageRoot;
	UPROPERTY(VisibleAnywhere, Category = "Hunt") TObjectPtr<UStaticMeshComponent> Cage;
	UPROPERTY(VisibleAnywhere, Category = "Hunt") TObjectPtr<UStaticMeshComponent> Door;
	UPROPERTY(VisibleAnywhere, Category = "Hunt") TArray<TObjectPtr<UStaticMeshComponent>> Wheels;

private:
	const FHuntRoadDef* Road = nullptr;
	ECartPhase Phase = ECartPhase::Parked;
	float S = 0.f;
	float Speed = 0.f;
	float RockAmp = 0.f;
	float RockPhase = 0.f;
	int32 RockStreak = 0;
	int32 LastRockDir = 0;
	float TipT = 0.f;
	float TipYawSide = 1.f;     // which side it goes over (+1 right / -1 left), chosen away from the haulers
	bool bDoorOpen = false;
	int32 LockHits = 0;
	float WarnT = 0.f;          // the haulers' "Hold it!" before they let go
};
