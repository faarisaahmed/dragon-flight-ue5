#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "DragonRegistry.generated.h"

class ADragonSky;
class ADragonSea;
class ADragonWake;
class ADragonFX;
class ADragonVillage;
class ADragonScatter;
class ADragonPawn;
class ADragonSceneDirector;

/**
 * Where the world's singletons are, without a TActorIterator per call (ROADMAP M1A). Filled once
 * at OnWorldBeginPlay by one scan, then kept current by the world's actor-spawned callback (the
 * game mode spawns the sky and villages AFTER BeginPlay) and by explicit Register() calls.
 *
 * Pointers are weak: the registry never keeps an actor alive, and a destroyed actor reads as
 * nullptr. Only game and PIE worlds get one (the editor builder's worlds do not).
 *
 * ADragonSky::Get, ADragonSea::Get, ADragonWake::Get and ADragonFX::Get ask the registry first
 * and fall back to their old iterator (integrator edit), so behaviour is unchanged.
 */
UCLASS()
class DRAGONFLIGHT_API UDragonRegistry : public UWorldSubsystem
{
	GENERATED_BODY()

public:
	static UDragonRegistry* Get(const UObject* WorldContext);

	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;

	ADragonSky* GetSky() const { return Sky.Get(); }
	ADragonSea* GetSea() const { return Sea.Get(); }
	ADragonWake* GetWake() const { return Wake.Get(); }
	ADragonFX* GetFX() const { return FX.Get(); }
	ADragonVillage* GetVillage() const { return Village.Get(); }
	ADragonSceneDirector* GetSceneDirector() const { return SceneDirector.Get(); }
	/** The player's dragon (player 0's pawn when it is an ADragonPawn). */
	ADragonPawn* GetPawn() const;
	/** Every scatter actor (there are several, one per kind), dead ones skipped. */
	TArray<ADragonScatter*> GetScatters() const;

	/** Records A if it is one of the kinds above (called for every spawned actor; cheap for others). */
	void Register(AActor* A);
	void Unregister(AActor* A);

private:
	void OnActorSpawned(AActor* A);
	void ScanWorld(UWorld& InWorld);

	TWeakObjectPtr<ADragonSky> Sky;
	TWeakObjectPtr<ADragonSea> Sea;
	TWeakObjectPtr<ADragonWake> Wake;
	TWeakObjectPtr<ADragonFX> FX;
	TWeakObjectPtr<ADragonVillage> Village;
	TWeakObjectPtr<ADragonSceneDirector> SceneDirector;
	TArray<TWeakObjectPtr<ADragonScatter>> Scatters;
	FDelegateHandle SpawnedHandle;
};
