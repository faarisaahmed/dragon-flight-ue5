#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "DragonHuntTypes.h"
#include "DragonHuntProjectiles.generated.h"

class UProceduralMeshComponent;
class UMaterialInterface;
class UDragonHuntSubsystem;

/** One node of a net's verlet grid. */
struct DRAGONFLIGHT_API FHuntNetNode
{
	FVector P = FVector::ZeroVector;       // m
	FVector Prev = FVector::ZeroVector;
	bool bPinned = false;                  // draped: held to the wing frame
	FVector2D PinUV = FVector2D::ZeroVector;   // draped: where on the wing frame (u along the span, v across)
};

enum class EHuntNetState : uint8
{
	Free,       // pool slot unused
	Flight,     // folded bundle, ballistic (hand net: 0.3 s; throw-net: 0.15 s)
	Bloom,      // opening to full spread over 0.35 s while still flying: this is when it can catch him
	Drape,      // on him: nodes pinned to a wing (HandNet) or over his back (ThrowNet)
	Falling,    // missed, shed or split: drops to the ground under verlet with ground collision
	Ground,     // lying in a heap 20 s, then fades
	Burning     // sparked: 1.5 s of flame puffs, then gone (no scorch: STORY_BIBLE "split")
};

/** One net in the pool. */
struct DRAGONFLIGHT_API FHuntNet
{
	static constexpr int32 N = 12;         // 12 x 12 nodes (laid out as a round net: the corners pulled in to a disc;
	                                       // 8 x 8 read as a rigid racquet, playtest round 2)
	int32 Id = INDEX_NONE;
	EHuntGear Gear = EHuntGear::HandNet;
	EHuntNetState State = EHuntNetState::Free;
	FVector CentreM = FVector::ZeroVector; // the bundle / the net's centre
	FVector VelM = FVector::ZeroVector;
	FVector UpM = FVector::UpVector;       // the open net's normal (faces along the throw)
	float Age = 0.f;
	float Bloom01 = 0.f;
	float SpreadM = 6.f;                   // HandNet 6 m, ThrowNet 9 m
	float StateT = 0.f;
	bool bAtDragon = true;
	float Tti = 99.f;                      // predicted at launch, counted down
	int32 Thrower = INDEX_NONE;
	ERestraintAttach Attach = ERestraintAttach::WingL;
	int32 RestraintId = 0;                 // UDragonRestraintComponent id while draped
	float ClosestM = 1e9f;                 // thrown at him: the nearest its centre came to the catch volume (m outside it)
	FHuntNetNode Nodes[N * N];
	int32 MeshSlot = INDEX_NONE;
};

/**
 * Nets in flight and on him (ROADMAP C26: verlet in flight, then held to the wing; SYS_Hunters §9.2).
 * A plain struct owned by UDragonHuntSubsystem; a pool of 16 nets, no actor per net. Drawn by one
 * ADragonHuntNetPool actor (16 UProceduralMeshComponents; a diamond mesh of cords, each knot-to-knot cord
 * in two segments with a 4 % catenary sag, double-sided tarred hemp; updated only for nets within 400 m
 * of the camera).
 *
 * Flight: ballistic (g 9.81), drag 0.15/s. The net stays a bundle until it is 0.45 s from him (Tti, or its
 * distance over the closing speed), then opens over 0.25 s with a readable cloth-snap (DragonHuntSfx::NetSnap):
 * the snap IS the drama beat (playtest round 1). A net not thrown at him opens 0.3 s (hand) / 0.15 s
 * (throw) after release. Open, it is a round mesh whose sinker rim (3x the mass) LEADS and whose centre
 * trails: a bell opening toward him (round 2; the rim trailing read as a dish).
 * Verlet: 3 constraint passes per frame, rest length SpreadM / (N - 1), rim nodes 3x heavier, air drag
 * per node (the light mesh drags, the sinkers fall), gravity on, ground collision at HeightAt + 0.05.
 *
 * Hits are GEOMETRIC against FHuntDragonGeometry (C25): the net's centre swept from last to this frame in
 * <= 7 m steps, against the trunk capsule chest -> hip (BodyR 1.4 + 0.4 r) and the wing capsules (WingR + 0.4 r), r =
 * SpreadM / 2 * Bloom01. Only Bloom nets catch (a folded bundle bounces off: Falling). HandNet -> the wing
 * whose capsule is nearest the contact (body contact -> the nearer wing); ThrowNet -> Body. A hit is
 * delivered as an FHuntHit; the subsystem passes it to the restraint component and, if accepted, calls
 * Drape(net, attach, restraint id).
 *
 * Draped nets are drawn pinned to the wing frame (ADragonPawn::GetWingFrameM: root -> tip along the span,
 * 0.15-0.85 of it; across it on the chord, forward = his heading in the wing's plane): the leading row is
 * pinned along the leading edge, wrapped under it; the net runs over the top to the trailing edge and the
 * rest hangs off it, streaming aft with his airspeed, every node within 0.8 m of the wing's surface. A
 * throw-net lies over his back: the disc mapped to an ellipse 3.3 x 2.5 m round him, each node on the
 * highest of his body (an ellipsoid round the chest), his folded wings and the ground, the rim pegged to
 * the turf at 8 points round him (no long cords out to the ground). Release(restraint id) lets it fall (shed:
 * Falling) or burn (Burning).
 *
 * The spark can split a net in flight (STORY_BIBLE §6.4 counterplay): SparkSegment tests the bolt's
 * sub-step against every Flight/Bloom net (2 m) and sets it Burning; the bolt flies on.
 */
class DRAGONFLIGHT_API FDragonHuntProjectiles
{
public:
	static constexpr int32 PoolSize = 16;
	static constexpr float HandNetSpeed = 26.f;     // m/s release speed (55 m in ~2.2 s with the arc)
	static constexpr float ThrowNetSpeed = 12.f;    // a short flat cast
	static constexpr float Gravity = 9.81f;

	FDragonHuntProjectiles() { Nets.SetNum(PoolSize); }

	void Init(UWorld* World);
	void Shutdown();
	void Reset();

	/** Throws one: from the thrower's hand, with the velocity from Director::LeadThrow. Returns the id or INDEX_NONE (pool full). */
	int32 Launch(EHuntGear Gear, const FVector& FromM, const FVector& VelM, float Tti, int32 Thrower, bool bAtDragon = true);
	/** Advances every net; appends the hits this frame. Geometry may be invalid (no dragon): no hits. */
	void Tick(float Dt, const FHuntDragonGeometry& Dragon, const DragonCore::Hunt::Perception::TerrainQuery& Terrain, TArray<FHuntHit>& OutHits);
	/** After the restraint component accepted a hit. */
	void Drape(int32 NetId, ERestraintAttach Attach, int32 RestraintId);
	/** A restraint came off: its net falls (bBurn: burns). */
	void Release(int32 RestraintId, bool bBurn);
	/** A spark sub-step A -> B (m): splits any flying net within 2 m. True if one was split. */
	bool SparkSegment(const FVector& AM, const FVector& BM);
	/** Every Ground/Burning net within RadiusM of a spark burst burns (a net pile on the ground). */
	void BurnNear(const FVector& AtM, float RadiusM);

	int32 CountInFlightAtDragon() const;
	/** Nets thrown at him that caught / that missed (passed, fell short, bounced as a bundle), since Reset. */
	int32 GetHitCount() const { return HitCount; }
	int32 GetMissCount() const { return MissCount; }
	int32 CountLive() const;
	void GetThreats(TArray<FHuntThreat>& Out) const;
	const FHuntNet* Find(int32 Id) const;
	const FHuntNet* GetPool() const { return Nets.GetData(); }

	void SetFrozen(bool bFreeze) { bFrozen = bFreeze; }
	/** Draws the pool (called by the subsystem after Tick, game thread). */
	void UpdateVisuals(const FVector& CamM, const FHuntDragonGeometry& Dragon);
	/** AutoShot staging: put a net at a given state (hunt_net_bloom, hunt_net_drape). */
	int32 StageNet(EHuntGear Gear, EHuntNetState State, const FVector& CentreM, const FVector& VelM, float Bloom01, ERestraintAttach Attach);

private:
	void StepVerlet(FHuntNet& Net, float Dt, const FHuntDragonGeometry& Dragon, const DragonCore::Hunt::Perception::TerrainQuery& Terrain);
	void OpenGrid(FHuntNet& Net);
	bool TestHit(const FHuntNet& Net, const FVector& From, const FVector& To, const FHuntDragonGeometry& Dragon, ERestraintAttach& OutAttach, FVector& OutAt) const;

	// On the heap (~150 KB at 12 x 12 nodes): inline, it pushed UDragonHuntSubsystem's later UPROPERTYs past
	// UHT's 64 KB offset limit.
	TArray<FHuntNet> Nets;
	int32 NextId = 1;
	int32 HitCount = 0;
	int32 MissCount = 0;
	bool bFrozen = false;
	/** The net's distance outside the catch volume at P (negative inside), for the miss telemetry. */
	static float Clearance(const FHuntNet& Net, const FVector& P, const FHuntDragonGeometry& Dragon);
	void NoteMiss(FHuntNet& Net, const TCHAR* Why);
	TWeakObjectPtr<class ADragonHuntNetPool> PoolActor;
	TWeakObjectPtr<UWorld> WorldRef;
};

/** Draws FDragonHuntProjectiles: one procedural grid mesh per pool slot. Spawned by Init, transient. */
UCLASS(Transient, NotPlaceable)
class DRAGONFLIGHT_API ADragonHuntNetPool : public AActor
{
	GENERATED_BODY()

public:
	ADragonHuntNetPool();
	/** Rebuilds slot Slot's vertices from the net's nodes (a diamond mesh of sagging cords, both faces); hides it when Net is null. */
	void Draw(int32 Slot, const FHuntNet* Net);

	UPROPERTY(Transient) TArray<TObjectPtr<UProceduralMeshComponent>> Meshes;
	UPROPERTY(Transient) TObjectPtr<UMaterialInterface> NetMaterial;
};
