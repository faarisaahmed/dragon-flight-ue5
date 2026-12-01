#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "DragonMarkers.generated.h"

UENUM(BlueprintType)
enum class EDragonMarkerKind : uint8
{
	Story,      // objectives (the story director)
	Hunt,       // M2+: camps, threats
	Place,      // discovered places, viewpoints
	Pin         // the player's own (M1C chart)
};

/** A world marker the UI reads (projected ring, chart icon, compass tick). Positions in METRES, UE axes. */
struct DRAGONFLIGHT_API FDragonMarker
{
	FName Id;
	EDragonMarkerKind Kind = EDragonMarkerKind::Story;
	FVector PosM = FVector::ZeroVector;
	/** > 0: an area (search circle) rather than a point. */
	float RadiusM = 0.f;
	FText Label;
	/** False: the marker is deliberately vague (a search circle offset from the true spot). */
	bool bPrecise = true;
	bool bVisible = true;
	FName Icon;
	/** Who set it ("story", "hunt"), for RemoveSource. */
	FName Source;
};

/**
 * Story, hunt and place markers (ROADMAP M1B). Systems write; the UI only reads. Not saved: the
 * story director re-creates its markers when a saved beat resumes (marker actions are replayed).
 * One per world. Serial changes on every edit so readers can cache.
 */
UCLASS()
class DRAGONFLIGHT_API UDragonMarkerSubsystem : public UWorldSubsystem
{
	GENERATED_BODY()

public:
	static UDragonMarkerSubsystem* Get(const UObject* WorldContext);

	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;

	/** Adds, or replaces the marker with the same Id. */
	void Set(const FDragonMarker& Marker);
	bool Remove(FName Id);
	void RemoveKind(EDragonMarkerKind Kind);
	void RemoveSource(FName Source);
	void Clear();

	const FDragonMarker* Find(FName Id) const;
	const TArray<FDragonMarker>& GetAll() const { return Markers; }
	/** Up to Max visible markers nearest FromM (optionally of one kind), nearest first. */
	void GetNearest(const FVector& FromM, int32 Max, TArray<const FDragonMarker*>& Out, const EDragonMarkerKind* OnlyKind = nullptr) const;
	uint32 GetSerial() const { return Serial; }

private:
	TArray<FDragonMarker> Markers;
	uint32 Serial = 0;
};
