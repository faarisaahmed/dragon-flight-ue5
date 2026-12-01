#pragma once

#include "CoreMinimal.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "Core/DragonPlacesCore.h"
#include "DragonPlacesSubsystem.generated.h"

/**
 * The settlements, plots and places of the M3 bake (DragonPlacesCore.h has the file formats), for
 * the game: the atlas (discovery, chart icons), the HUD (what settlement he is over), the hearths
 * (which plots are houses), story conditions (M5: "near place X") and the M4 perch/lair systems.
 *
 * A GameInstance subsystem: loads once in Initialize, after UDragonWorldSubsystem (it reads the
 * same DataDir: Content/WorldData, else Data/World), from Settlements.json, Places.json and the
 * World.json text. A world baked before M3 (no Settlements.json / Places.json) loads its plots
 * untagged and no places: every query returns nothing, and nothing else changes.
 *
 * All positions in UE METRES (DragonPlacesCore.h's conversion); game thread for Reload, any thread
 * for the const queries afterwards (the index is immutable once loaded).
 *
 * Debug (non-Shipping): DF.Places.Reload, DF.Places.Near [metres] (logs what is near the pawn).
 */
UCLASS()
class DRAGONFLIGHT_API UDragonPlacesSubsystem : public UGameInstanceSubsystem
{
	GENERATED_BODY()

public:
	static UDragonPlacesSubsystem* Get(const UObject* WorldContext);

	virtual void Initialize(FSubsystemCollectionBase& Collection) override;

	/** Re-reads the three files (DF.Places.Reload). False when World.json is missing or malformed. */
	bool Reload();
	bool IsLoaded() const { return bLoaded; }
	/** True when the bake had Settlements.json and Places.json (an M3 world). */
	bool HasM3Data() const { return bM3; }

	const DragonCore::Places::Index& GetIndex() const { return Index; }

	// --- convenience wrappers (UE types) ----------------------------------------------------------
	/** The settlement whose radius holds PosM (metres), else None. */
	FName SettlementAt(const FVector& PosM, double MaxExtraM = 0.0) const;
	/** Places of the kinds in KindMask within RadiusM of PosM, nearest first. */
	void QueryPlaces(const FVector& PosM, double RadiusM, uint32 KindMask, TArray<const DragonCore::Places::Place*>& Out) const;
	const DragonCore::Places::Place* FindPlace(FName Id) const;
	const DragonCore::Places::Settlement* FindSettlement(FName Id) const;
	/** Plots of a settlement (the hearths read roles from these). */
	void GetPlots(FName SettlementId, TArray<const DragonCore::Places::Plot*>& Out) const;

	/** The place's position in UE centimetres (for actors and cameras). */
	static FVector ToCm(const DragonCore::Vec3& PosM) { return FVector(PosM.X, PosM.Y, PosM.Z) * 100.0; }

private:
	DragonCore::Places::Index Index;
	bool bLoaded = false;
	bool bM3 = false;
};
