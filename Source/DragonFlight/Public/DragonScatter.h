#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "DragonScatter.generated.h"

class UInstancedStaticMeshComponent;
class UStaticMesh;

UENUM(BlueprintType)
enum class EDragonScatterKind : uint8
{
	Tree,      // conifers, by forest mask
	Sapling,   // young trees at wood edges and in open turf
	DeadWood,  // stumps and fallen trunks in the woods
	Rock,      // boulders on scree, slopes and shores
	Cliff,     // big rock faces on steep ground
	Ground,    // grass, ferns, shrubs, flowers near the camera
	Stone,     // small stones in the turf near the camera
	Shrub,     // juniper, heather and fern clumps, seen from the air
	Iceberg,   // drift ice off the arctic islands (rock and cliff shapes in M_Ice); added at runtime
	Crag,      // (FIX_WorldRealism) scanned rock set into the sheer faces and stacks, standing proud of the heightfield
	           // so a cliff's silhouette breaks into buttresses; added at runtime, visual only (no collision)
	Bracken    // (M6a) dense ferns along Lundr's cut lanes and in its bracken patches (AddLane/AddBracken); runtime only
};

/** One scatter layer: which meshes, how dense, how far, where. */
USTRUCT(BlueprintType)
struct FDragonScatterLayer
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite) FName Name;
	UPROPERTY(EditAnywhere, BlueprintReadWrite) EDragonScatterKind Kind = EDragonScatterKind::Tree;
	UPROPERTY(EditAnywhere, BlueprintReadWrite) TArray<TSoftObjectPtr<UStaticMesh>> Meshes;
	/** Candidates per hectare before the mask/slope rules thin them out. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite) float PerHectare = 120.f;
	/** Tile edge in metres; smaller for dense close layers. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite) float TileM = 256.f;
	/** Draw/stream radius in metres at Max quality (scaled down on lower presets). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite) float RadiusM = 6000.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite) FVector2D ScaleRange = FVector2D(0.8f, 1.3f);
	/** Sink into the ground (metres) so bases never float on slopes. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite) float SinkM = 0.3f;
	/** Tilt toward the slope normal, 0 = upright (trees), 1 = flush (rocks). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite) float AlignToSlope = 0.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite) bool bCastShadow = true;
	UPROPERTY(EditAnywhere, BlueprintReadWrite) bool bCollide = false;
	UPROPERTY(EditAnywhere, BlueprintReadWrite) int32 Seed = 1;
};

/**
 * Streams vegetation and rocks around the camera, the way the web game's
 * forest.js / grassfield.js did: the world is cut into tiles, each tile is
 * filled deterministically (same seed, same trees, every visit) from the baked
 * masks (Data/World/Masks_*.png: forest, vegetation, ice, water, slope, pad),
 * and tiles beyond the radius are dropped. Generation is time-sliced so it
 * never hitches, and all of it is hierarchical instanced meshes (Nanite where
 * the meshes allow).
 */
UCLASS()
class DRAGONFLIGHT_API ADragonScatter : public AActor
{
	GENERATED_BODY()

public:
	ADragonScatter();

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scatter") TArray<FDragonScatterLayer> ScatterLayers;

	/** Milliseconds per frame the generator may spend. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scatter") float BudgetMs = 3.f;

	/** Multiplies every radius; set from the graphics preset (foliage quality). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scatter") float DistanceScale = 1.f;

	/** Fills ScatterLayers with sensible defaults from meshes found under /Game/World/Models/<group>/. Editor builder calls this. */
	void SetupDefaultLayers(const TMap<FName, TArray<TSoftObjectPtr<UStaticMesh>>>& MeshesByGroup);

	/** Tiles still waiting to be generated. */
	bool IsBusy() const;

	/** Forest cover 0..1 at a world point (cm); loads the masks if needed. */
	float ForestAt(double X, double Y);

	/** A clearing (m): no trees inside InnerM, the mask's own cover back by OuterM (M2 hunt camps). Call before tiles build; cleared with ClearClearings. */
	static void AddClearing(const FVector2D& CentreM, float InnerM, float OuterM, bool bFelledRing = false);
	static void ClearClearings();
	/** M6a: a lane cut through the wood (no trees or saplings within HalfW m of the polyline; bracken thick along its
	 *  edges) and a bracken patch (ferns dense within RadiusM). Lundr's forced wood (Data/Sites/lundr.json). Cleared
	 *  with ClearClearings. */
	static void AddLane(const TArray<FVector2D>& PtsM, float HalfW);
	static void AddBracken(const FVector2D& CentreM, float RadiusM);
	static float LaneFactor(double XM, double YM);     // 0 in a lane's cut .. 1 outside
	static float BrackenFactor(double XM, double YM);  // 0..1: how thick the ferns grow here
	/** M6a: a forced wood (Lundr): the forest mask's trees stand within RadiusM even on moorland, at Density (0..1). */
	static void AddForcedWood(const FVector2D& CentreM, float RadiusM, float Density, const FVector2D& KeepOpenM = FVector2D::ZeroVector, float KeepOpenR = 0.f);
	static float ForcedWoodFactor(double XM, double YM);
	/** (FIX_Terrain F10) Undergrowth gate: a felled ring's trodden core only (45-65% of Inner); other clearings exactly as ClearingFactor. */
	static float UndergrowthFactor(double XM, double YM);
	/** 0 inside a felled ring's trodden core, 1 elsewhere (settlement clearings don't count). */
	static float CampCoreFactor(double XM, double YM);
	/** 1 in a felled ring (out of the trodden core, inside where the wood stands again), 0 everywhere else. */
	static float FelledRingFactor(double XM, double YM);
	/** (M3 round 2) No boulders within RadiusM of a building (metres): pale boulders sat among the houses. Before tiles build. */
	static void AddRockClear(const FVector2D& CentreM, float RadiusM);
	static bool InRockClear(double XM, double YM);
	/** 0 inside a clearing .. 1 outside every one (1 when there are none). Metres. */
	static float ClearingFactor(double XM, double YM);

private:
	struct FTileKey
	{
		int32 Layer, X, Y;
		bool operator==(const FTileKey& O) const { return Layer == O.Layer && X == O.X && Y == O.Y; }
		friend uint32 GetTypeHash(const FTileKey& K) { return HashCombine(HashCombine(::GetTypeHash(K.Layer), ::GetTypeHash(K.X)), ::GetTypeHash(K.Y)); }
	};
	struct FTile
	{
		// One HISM per mesh variant in the layer.
		TArray<TObjectPtr<UInstancedStaticMeshComponent>> Components;
		int32 Band = 0;   // distance band it was built for: 0 full density, b keeps 1 in 2^b (thinned far forest)
	};
	/** Trees and saplings reach far, thinning with distance; other layers stop at their radius. */
	static bool IsBanded(const FDragonScatterLayer& L);
	/** Full-density radius and the furthest reach for a layer, metres, at this view height. */
	void Reach(const FDragonScatterLayer& L, float AltBoost, float& OutNear, float& OutFar) const;
	int32 BandFor(const FDragonScatterLayer& L, double DistM, float Near) const;
	bool TileMaybeLand(const FDragonScatterLayer& L, int32 TX, int32 TY) const;
	float CurAltBoost = 1.f;

	bool LoadMasks();
	FVector4f SampleMask(double XM, double YM) const;      // R forest, G veg, B ice, A water
	FVector SampleMask2(double XM, double YM) const;      // slope, firn, pad
	FVector SampleMask3(double XM, double YM) const;      // woodland, volcanic, moorland (biomes.py)
	float GroundM(double XM, double YM) const;
	FVector GroundNormal(double XM, double YM) const;
	bool Accept(const FDragonScatterLayer& L, double XM, double YM, float H, float Rand, float& OutScaleMul) const;
	void BuildTile(int32 LayerIndex, int32 TX, int32 TY, int32 Band = 0);
	void DropTile(const FTileKey& Key);
	FVector ViewPointM() const;
	float QualityScale() const;

	/** (FIX_WorldRealism) Where a Crag piece may go on a sheer face at (XM, YM): its transform, or false when the
	 *  face does not hold it (not sheer enough, ends sideways, a spur, or the piece would hang over air). */
	bool PlaceCrag(const FDragonScatterLayer& L, UStaticMesh* Mesh, double XM, double YM, float H, float S01, float Yaw01, FTransform& Out) const;
	/** Lairs and shelters (the kit's own rock owns them) and the story's set pieces: no crags within these (x, y, r) m. */
	TArray<FVector3f> CragClears;
	/** (FIX_WorldRealism) A ring of scanned rock round each sea stack's foot (World.json cliffs.stacks). */
	void BuildStackSkins();
	/** FIX_Pass2: Mór's knoll and Hagey's landing dressed with outcrops, stones and turf (visual only). */
	void BuildDressings();

	TMap<FTileKey, FTile> Tiles;
	TArray<FTileKey> Queue;
	UPROPERTY(Transient) TArray<TObjectPtr<UStaticMesh>> LoadedMeshes; // keeps soft refs resident (UPROPERTY so GC sees them)
	TArray<TArray<UStaticMesh*>> LayerMeshes;
	/** Per layer, per mesh: a wave-worn coast piece (else inland). Empty when the layer doesn't mix them. */
	TArray<TArray<bool>> ShoreMesh;
	const class UDragonWorldSubsystem* WorldSub = nullptr;

	TArray<uint8> Mask;   // RGBA
	TArray<uint8> Mask2;  // RGB
	TArray<uint8> Mask3;  // RGB biomes
	int32 MaskRes = 0;
	double WorldSizeM = 45000.0;
	FVector LastPlanM = FVector(1e12);
	float PlanTimer = 0.f;
	// (FIX_Pass2) the landscape grass's end-cull pulled in under a high camera (TickHighGrass)
	void TickHighGrass(float DeltaSeconds);
	float HighGrassT = 0.f, HighGrassSweepT = 0.f;
	int32 HighGrassBand = 0;
	TMap<TWeakObjectPtr<class UHierarchicalInstancedStaticMeshComponent>, FIntPoint> HighGrassOrig;
	float StatTimer = 5.f;

	UPROPERTY(Transient) TArray<TObjectPtr<UInstancedStaticMeshComponent>> Pool;
	UPROPERTY(Transient) TObjectPtr<class UMaterialInterface> IceMaterial;
private:
	/** (M3 round 1) The darkened rock materials, one per scan material, shared by every tile's components. */
	TMap<class UMaterialInterface*, TWeakObjectPtr<class UMaterialInstanceDynamic>> RockMids;
	TMap<class UMaterialInterface*, TWeakObjectPtr<class UMaterialInstanceDynamic>> CragMids;
};
