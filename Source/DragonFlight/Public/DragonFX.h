#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "DragonFX.generated.h"

class UStaticMeshComponent;
class UMaterialInstanceDynamic;
class UMaterialInterface;
class UStaticMesh;
class UPointLightComponent;
class UDecalComponent;
class UProceduralMeshComponent;

/** How a sprite is drawn: glowing (additive light, fire, plasma) or smoke/spray (soft, lit by the sky). */
UENUM()
enum class EDragonPuff : uint8
{
	Glow,
	Smoke,
	Spray
};

/** One camera-facing sprite: where it goes, how it grows and fades. */
struct FDragonPuff
{
	EDragonPuff Kind = EDragonPuff::Glow;
	FVector Pos = FVector::ZeroVector;     // cm
	FVector Vel = FVector::ZeroVector;     // cm/s
	float Drag = 0.f;                       // 1/s
	float Gravity = 0.f;                    // cm/s^2, + down
	float Buoyancy = 0.f;                   // cm/s^2, + up
	float Life = 1.f, Age = 0.f;
	float Size0 = 100.f, Size1 = 100.f;     // diameter, cm
	float GrowPow = 0.5f;                   // size follows age^GrowPow
	FLinearColor Colour0 = FLinearColor::White, Colour1 = FLinearColor::White;   // over life
	float Intensity = 1.f;                  // glow brightness / smoke opacity
	float FadeIn = 0.05f;                   // share of life spent appearing
	float Stretch = 0.f;                    // streaks: length along velocity per (cm/s), 0 = round
	float Spin = 0.f;
	FVector Axis = FVector::ZeroVector;     // fixed streak direction (lightning), with LengthCm
	float LengthCm = 0.f;
	/** 0 = the dragon's (plasma, spray, dust), 1 = the hunt's (fires, braziers): separate budgets. */
	uint8 Channel = 0;
};

/**
 * Effects without authored assets: plasma bolts' trails, blasts, fire, smoke, embers,
 * spray, scorch marks and flash lights, all from a handful of materials the builder
 * makes (M_FxGlow, M_FxSmoke, M_PlasmaCore, M_Scorch). Sprites are pooled plane meshes
 * turned to face the camera every frame; there are never more than a few hundred.
 *
 * One per world, made on first use: ADragonFX::Get(this).
 */
UCLASS()
class DRAGONFLIGHT_API ADragonFX : public AActor
{
	GENERATED_BODY()

public:
	ADragonFX();
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

	static ADragonFX* Get(const UObject* WorldContext);

	void Spawn(const FDragonPuff& P);

	/** A light that flashes and dies away, colour moving from C0 to C1 (bBoltPulse: it flickers with a lightning stroke's BoltPulse instead). */
	void Flash(const FVector& At, float Candelas, float RadiusCm, float Life, const FLinearColor& C0, const FLinearColor& C1, bool bBoltPulse = false);

	/** A lightning stroke's flicker at AgeS: three return strokes down the same channel over ~0.3 s (1, 0.85, 0.6, each dying in
	 *  ~0.05 s), the channel's afterglow between them never below Floor (0 for the sky's flash). 0 after 0.36 s. */
	static float BoltPulse(float AgeS, float Floor = 0.f);

	/** A burn mark on the ground, fading over a minute. */
	void Scorch(const FVector& At, const FVector& Normal, float RadiusCm);

	/** The plasma blast: flash, fireball, plasma burst, fire, smoke, embers; spray and steam on water. */
	void PlasmaBlast(const FVector& At, const FVector& Normal, bool bWater, float RadiusCm);

	/** Glowing trail behind a bolt between two points (called each frame by the bolt). */
	/** A bolt passing low over water: steam and spray torn up along the surface under it (K: 1 at the surface, 0 at 9 m up). */
	void PlasmaSkim(const FVector& SurfaceCm, const FVector& Vel, float K);
	/** The bolt's streak this frame (M3 round 1): a white-hot core and a copper fringe, velocity-aligned, speed x 0.05 s long (grows over the first 0.05 s). */
	void PlasmaStreak(const FVector& Head, const FVector& Vel, float Age);
	void PlasmaTrail(const FVector& From, const FVector& To, const FVector& Vel);

	/** A lightning stroke from the cloud base down to the ground or sea at To: a jagged channel (midpoint displacement, 512
	 *  segments) with 2-4 branches that thin out, drawn as camera-facing ribbons (core and halo) flickering with BoltPulse. */
	void LightningBolt(const FVector& Cloud, const FVector& To, float WidthCm);

	/** Muzzle flash at the dragon's mouth. */
	void PlasmaMuzzle(const FVector& At, const FVector& Dir);

	UMaterialInterface* GetCoreMaterial() const { return CoreMat; }

	/** Max live sprites (oldest smoke goes first). */
	UPROPERTY(EditAnywhere, Category = "FX") int32 MaxPuffs = 700;
	/** The hunt channel's own budget (fires, braziers, burning nets), so plasma and spray stay crisp. */
	UPROPERTY(EditAnywhere, Category = "FX") int32 MaxHuntPuffs = 300;

private:
	struct FLive
	{
		FDragonPuff P;
		int32 Slot = -1;
	};
	struct FFlash
	{
		TObjectPtr<UPointLightComponent> Light;
		float Age = 0.f, Life = 1.f, Peak = 0.f;
		FLinearColor C0, C1;
		bool bPulse = false;
	};
	struct FMark
	{
		TObjectPtr<UDecalComponent> Decal;
		TObjectPtr<UMaterialInstanceDynamic> MID;
		float Age = 0.f;
	};

	int32 Acquire(EDragonPuff Kind);
	void Release(int32 Slot);

	TArray<FLive> Live;
	int32 HuntLive = 0;   // live puffs on channel 1 (the hunt's)
	UPROPERTY(Transient) TArray<TObjectPtr<UStaticMeshComponent>> Slots;
	UPROPERTY(Transient) TArray<TObjectPtr<UMaterialInstanceDynamic>> SlotMIDs;
	TArray<uint8> SlotKind;
	TArray<int32> Free;
	TArray<FFlash> Flashes;
	TArray<FMark> Marks;

	UPROPERTY(Transient) TObjectPtr<UStaticMesh> Plane;
	UPROPERTY(Transient) TObjectPtr<UMaterialInterface> GlowMat;
	UPROPERTY(Transient) TObjectPtr<UMaterialInterface> SmokeMat;
	UPROPERTY(Transient) TObjectPtr<UMaterialInterface> CoreMat;
	UPROPERTY(Transient) TObjectPtr<UMaterialInterface> ScorchMat;
	UPROPERTY(Transient) TArray<TObjectPtr<UPointLightComponent>> LightPool;
	UPROPERTY(Transient) TArray<TObjectPtr<UDecalComponent>> DecalKeep;
	/** Lightning: two bolt slots (a new stroke takes the older), each a ribbon mesh with a core and a halo section. */
	UPROPERTY(Transient) TArray<TObjectPtr<UProceduralMeshComponent>> BoltMeshes;
	UPROPERTY(Transient) TArray<TObjectPtr<UMaterialInstanceDynamic>> BoltMIDs;   // 2 per slot: core, halo
	TArray<float> BoltAge;   // per slot, -1 idle

	uint32 Seed = 12345;
	float Rand() { Seed = Seed * 1664525u + 1013904223u; return ((Seed >> 8) & 0xFFFF) / 65535.f; }
	FVector RandDir() { const float Z = Rand() * 2.f - 1.f, A = Rand() * 2.f * PI, R = FMath::Sqrt(1.f - Z * Z); return FVector(R * FMath::Cos(A), R * FMath::Sin(A), Z); }
};
