#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "Core/DragonForageCore.h"
#include "DragonForageSubsystem.generated.h"

/**
 * The herring (ROADMAP M4 "fishing dive"; C7 fish only; IMPL_M4 §4): the shoal field the fishing plunge reads.
 * M4a: a handful of deterministic shoals (DragonCore::Forage::SeedCoastal: Síldargrunn plus one off each of
 * DefaultPick's isles), wandering slowly round their spots, invisible. M4b's flocks (gannet rafts diving on them,
 * the herring HISM boiling at the surface) read the same field through GetShoalPosM / NumShoals, so the signal
 * and the catch can never disagree.
 *
 * Built lazily on first use (World.json's islands and the heightmap must be loaded). Game time
 * (UWorld::GetTimeSeconds) drives the wander; stocks recover as they are read.
 * -DragonTelemetry logs the shoals once: "[Forage] shoal <id> at (x, y) m".
 */
UCLASS()
class DRAGONFLIGHT_API UDragonForageSubsystem : public UWorldSubsystem
{
	GENERATED_BODY()

public:
	static UDragonForageSubsystem* Get(const UObject* WorldContext);
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;

	/** The shoal under PosM (metres; the sea surface there), -1 none. SlackM widens every shoal (a near miss). */
	int32 ShoalAt(const FVector& PosM, float SlackM = 0.f);
	bool IsShoalAt(const FVector& PosM) { return ShoalAt(PosM) >= 0; }
	/** One fish from that shoal: 1, or 0 when it is fished out. */
	int32 TakeCatch(int32 Shoal);

	int32 NumShoals();
	/** Where shoal I is now (metres, Z = 0) and its id ("shoal_sildargrunn"). */
	FVector GetShoalPosM(int32 I);
	FName GetShoalId(int32 I);
	float GetShoalRadiusM(int32 I);

private:
	void EnsureBuilt();
	double Now() const;
	DragonCore::Forage::ShoalField Field;
	bool bBuilt = false;
	double LastStockS = 0.0;
};
