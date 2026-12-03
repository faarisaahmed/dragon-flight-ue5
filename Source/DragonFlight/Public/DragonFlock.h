#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Core/DragonFlockCore.h"
#include <vector>
#include "DragonFlock.generated.h"

class UInstancedStaticMeshComponent;
class UStaticMesh;
class ADragonPawn;

/**
 * The visible wildlife of M4b (ROADMAP M4 "boids plus HISM for gannets, kittiwakes and herring"; IMPL_M4 §11.1): one
 * actor, spawned in ADragonGameMode::StartPlay (-NoFlocks: none), that draws DragonCore::Flock's agents with instanced
 * meshes (the .glb in Data/Wildlife, imported by the builder's -AnimalKitOnly to /Game/World/Wildlife/<n>/<n>).
 *
 *   Rafts and schools   one gannet raft and one herring school on every shoal of UDragonForageSubsystem (the same
 *                       field the fishing plunge catches from, so the signal and the catch always agree). The raft
 *                       follows the shoal as it wanders; every plunge throws spray (ADragonFX) and a ring (ADragonWake).
 *   Colonies            kittiwakes on the best sea cliffs of the islands Species.json names (FindSeaCliffs on the
 *                       heightmap: deterministic for a bake). His loud or close pass starts the startle wave.
 *   Cost                groups further than simRadiusM (2.6 km) from the camera do not tick; beyond showRadiusM (3.2 km)
 *                       they are not drawn. A bird is 3 instances (body and two wings turned at the shoulder), a fish 1.
 *                       Instances are plain ISM (moving every frame: no HISM tree to rebuild), no collision, no shadow.
 *   The skittish rule   DragonCore::Approach with his stimulus (ADragonPawn::MakeStimulus): gannets scatter from a loud
 *                       approach, colonies startle; a slow glide lets him close.
 *
 * Logs: "[Flock] built ..." once; "[Flock] colony <id> startled: <n> birds, wave from (x, y) at <m/s>" and
 * "[Flock] raft <shoal> scattered ..." when they happen; with -DragonTelemetry a line every 5 s per active group.
 */
UCLASS()
class DRAGONFLIGHT_API ADragonFlocks : public AActor
{
	GENERATED_BODY()

public:
	ADragonFlocks();
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

	static ADragonFlocks* Get(const UObject* WorldContext);
	static bool IsDisabled();

	struct FColonyGroup
	{
		FName Id;
		FName Isle;
		DragonCore::Flock::Colony Sim;
		bool bActive = false, bShown = false, bWasStartled = false;
	};
	struct FRaftGroup
	{
		FName Shoal;
		int32 ShoalIndex = -1;
		DragonCore::Flock::Raft Sim;
		DragonCore::Flock::School Fish;
		bool bActive = false, bShown = false, bWasScattered = false;
	};

	int32 NumColonies() const { return Colonies.Num(); }
	const FColonyGroup& GetColony(int32 I) const { return Colonies[I]; }
	int32 NumRafts() const { return Rafts.Num(); }
	const FRaftGroup& GetRaft(int32 I) const { return Rafts[I]; }
	/** The colony nearest PosM (metres), -1 none. */
	int32 NearestColony(const FVector& PosM, double* OutDistM = nullptr) const;
	/** Shots and console: start a colony's wave from its nest nearest FromM. */
	void StartleColony(int32 I, const FVector& FromM);
	/** Shots: every group ticks and shows wherever the camera is (the shot frames a place before he gets there). */
	void SetForceActive(bool bOn) { bForceActive = bOn; }
	bool IsBuilt() const { return bBuilt; }
	/** Shots: a plunge happened at PosM (the school splits). */
	void NotifyPlunge(const FVector& PosM);
	/** Instances drawn last frame: gannets, kittiwakes (birds, not parts) and herring. */
	void GetDrawn(int32& OutGannets, int32& OutKittiwakes, int32& OutHerring) const { OutGannets = XfGB.Num(); OutKittiwakes = XfKB.Num(); OutHerring = XfH.Num(); }
	/** Debug: the instanced components as the renderer has them (count, bounds, visibility, mesh). */
	FString DescribeInstances() const;
	/** Game-thread ms the last Tick took (the bench's flocks line). */
	float GetLastTickMs() const { return LastTickMs; }

private:
	bool TryBuild();
	void LoadMeshes();
	UInstancedStaticMeshComponent* MakeIsm(const TCHAR* Name, UStaticMesh* Mesh);
	void Push(UInstancedStaticMeshComponent* C, TArray<FTransform>& Xf);
	void Splash(const FVector& AtM, float Size);

	std::vector<DragonCore::Flock::Species> Species;
	const DragonCore::Flock::Species* Gannet = nullptr;
	const DragonCore::Flock::Species* Kittiwake = nullptr;
	const DragonCore::Flock::Species* Herring = nullptr;
	TArray<FColonyGroup> Colonies;
	TArray<FRaftGroup> Rafts;
	FVector GannetShoulderM = FVector(0.06, 0.08, 0.035);
	FVector KittiShoulderM = FVector(0.03, 0.045, 0.03);
	double SimRadiusM = 2600.0, ShowRadiusM = 3200.0;
	/** M8a: the colonies' LOD (wings drawn under ColonyWingsM; every second bird past ColonyHalfM). */
	double ColonyWingsM = 900.0, ColonyHalfM = 1800.0;
	bool bBuilt = false, bForceActive = false, bTelemetry = false;
	float RetryS = 0.f, TelemetryS = 0.f, LastTickMs = 0.f;

	UPROPERTY(Transient) TObjectPtr<UInstancedStaticMeshComponent> GannetBody;
	UPROPERTY(Transient) TObjectPtr<UInstancedStaticMeshComponent> GannetWingL;
	UPROPERTY(Transient) TObjectPtr<UInstancedStaticMeshComponent> GannetWingR;
	UPROPERTY(Transient) TObjectPtr<UInstancedStaticMeshComponent> KittiBody;
	UPROPERTY(Transient) TObjectPtr<UInstancedStaticMeshComponent> KittiWingL;
	UPROPERTY(Transient) TObjectPtr<UInstancedStaticMeshComponent> KittiWingR;
	UPROPERTY(Transient) TObjectPtr<UInstancedStaticMeshComponent> HerringBody;
	TArray<FTransform> XfGB, XfGL, XfGR, XfKB, XfKL, XfKR, XfH;
};
