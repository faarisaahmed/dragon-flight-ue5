#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "DragonSense.generated.h"

class AActor;
class UPostProcessComponent;
class UProceduralMeshComponent;
class UMaterialInstanceDynamic;

/**
 * Sense mode (ROADMAP M6; SYS_Hunters §11; IMPL_M6 §4): hold Sense (Y) on the ground or low and slow, and his nose
 * and ears take over the picture:
 *   - the world goes grey and cool (a post-process blend over 0.25 s), the edges dark;
 *   - his own line as a pale ochre ribbon, brightest where it is freshest and broken where water or flight broke it
 *     (DragonCore::Hunt::Scent::Ribbon on the hunt's trail) - what the hounds have to follow;
 *   - the scent of people (woad) and hounds (madder) as faint ribbons of where they have been, for those upwind of
 *     him within 500 m (700 m for hounds) or within 60 m whichever way the wind blows (SYS_Hunters §3.5: the model
 *     is symmetric, so he learns to come in from downwind);
 *   - vision fans on the ground: where each hood-man within 120 m is looking (his perception's +-49 degrees, 30 m),
 *     pale, amber when he is suspicious, red when he has him.
 * It costs nothing but speed: above 40 m/s it fades out. The ribbons are procedural strips on M_FxGlow (additive:
 * u held at 0.5, v across the strip, so the sprite's radial falloff becomes a soft band), a crossed pair so they
 * read from the air and from the ground.
 * Shots and the console force it on: UDragonSenseSubsystem::SetForced, Hunt.Sense 0|1, -HuntSense.
 */
UCLASS()
class DRAGONFLIGHT_API UDragonSenseSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	static UDragonSenseSubsystem* Get(const UObject* WorldContext);
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void Deinitialize() override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;

	bool IsActive() const { return Blend > 0.01f; }
	float GetBlend() const { return Blend; }
	void SetForced(bool bOn) { bForced = bOn; }
	/** Counts drawn last refresh (shots and telemetry): ribbon points of his line, of people, of hounds; fans. */
	int32 GetLinePoints() const { return NLine; }
	int32 GetPeopleRibbons() const { return NPeople; }
	int32 GetHoundRibbons() const { return NHounds; }
	int32 GetFans() const { return NFans; }

private:
	void Ensure();
	void Rebuild(const FVector& DragonM);
	void SampleTrails(float Dt, const FVector& DragonM);

	bool bForced = false;
	bool bWanted = false;
	float Blend = 0.f;
	float RefreshT = 0.f, SampleT = 0.f;
	int32 NLine = 0, NPeople = 0, NHounds = 0, NFans = 0;
	UPROPERTY(Transient) TObjectPtr<AActor> Holder;
	UPROPERTY(Transient) TObjectPtr<UPostProcessComponent> Post;
	UPROPERTY(Transient) TObjectPtr<UProceduralMeshComponent> Ribbons;
	UPROPERTY(Transient) TArray<TObjectPtr<UMaterialInstanceDynamic>> Mats;
	/** Where people and hounds have been: a short history each (2 Hz, 24 samples = 12 s), by id. */
	struct FTrailHist { TArray<FVector> Pts; bool bHound = false; double LastSeen = 0.0; };
	TMap<FName, FTrailHist> Hist;
	double Clock = 0.0;
};
