#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "DragonVents.generated.h"

/**
 * Steam from the volcanic isles (World.json "biomes"): fumaroles on the young lava,
 * each breathing a plume that rises and blows away with the wind. Only the vents within a
 * few kilometres of the camera puff, through ADragonFX. Made by the game mode at start.
 */
UCLASS()
class DRAGONFLIGHT_API ADragonVents : public AActor
{
	GENERATED_BODY()

public:
	ADragonVents();
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

	static ADragonVents* Get(const UObject* WorldContext);
	/** M4: the fumaroles for vent lift and drying (UDragonNeedsComponent): position (cm, on the ground) and strength 0.4..1. */
	int32 NumVents() const { return Vents.Num(); }
	FVector GetVentCm(int32 I) const { return Vents.IsValidIndex(I) ? Vents[I].At : FVector::ZeroVector; }
	float GetVentStrength(int32 I) const { return Vents.IsValidIndex(I) ? Vents[I].Strength : 0.f; }
	/** BeginPlay has placed them (0 vents is a valid answer: no volcanic isle in this bake). */
	bool IsReady() const { return bReady; }

private:
	bool bReady = false;
	struct FVent { FVector At; float Strength; float Timer; };
	TArray<FVent> Vents;
	uint32 Seed = 777;
	float Rand() { Seed = Seed * 1664525u + 1013904223u; return ((Seed >> 8) & 0xFFFF) / 65535.f; }
};
