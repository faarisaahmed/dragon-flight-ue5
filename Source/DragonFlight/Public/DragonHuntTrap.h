#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "DragonHuntTrap.generated.h"

class UProceduralMeshComponent;
class UMaterialInterface;

/**
 * The set gear's nets drawn (IMPL_M6 §15): drop-nets hung square over the boil-sites, net-curtains across the gaps, and the
 * harpoon's walrus-hide line to its drogue. One actor, a pool of procedural meshes (the hunt's nets' look: tarred hemp
 * cords as thin ribbons, both faces, sagging between knots). A wet net side-lit by a low sun glints (GlintAt): drawn paler.
 * The records and the rules are the hunt subsystem's (DragonCore::Hunt::Trap, Tests/Core/test_traps.cpp).
 */
UCLASS(Transient, NotPlaceable)
class DRAGONFLIGHT_API ADragonHuntNetSheets : public AActor
{
	GENERATED_BODY()

public:
	ADragonHuntNetSheets();
	static constexpr int32 NumSlots = 12;

	/** Slot Slot as a net sheet over the quad A-B-C-D (metres; A-B its head rope), cords every CellM, sagging Sag of its
	 *  depth in the middle; Glint 0..1 paler. bShow false hides it. */
	void DrawSheet(int32 Slot, const FVector& A, const FVector& B, const FVector& C, const FVector& D, float CellM, float Sag, float Glint, bool bShow);
	/** Slot 0 by default: a line from A to B (the harpoon's), a sagging cord. */
	void DrawLine(int32 Slot, const FVector& A, const FVector& B, bool bShow);

	UPROPERTY(Transient) TArray<TObjectPtr<UProceduralMeshComponent>> Meshes;
	UPROPERTY(Transient) TObjectPtr<UMaterialInterface> NetMaterial;

private:
	FVector4 LastKey[NumSlots];   // a still sheet is not rebuilt every frame
};
