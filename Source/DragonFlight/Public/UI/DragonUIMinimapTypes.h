#pragma once

#include "CoreMinimal.h"
#include "UI/Chart/DragonChartPainter.h"

// Kept apart from DragonHudMinimap.h so DragonUITypes.h can include it (FUiHudFrame::Minimap)
// without the HUD module headers (which include DragonUITypes.h themselves).

/**
 * The minimap's frame data (SYS_UI §8.7; IMPL_M3 §4.5). A member of FUiHudFrame (integrator edit
 * U2: `#include "UI/DragonUIMinimapTypes.h"` beside the hunt types include, and
 * `FUiMinimapView Minimap;` after `Hunt`), filled by FDragonHudModelBuilder::Build through
 * BuildMinimapView (below) once per frame when the setting is on.
 */
struct DRAGONFLIGHT_API FUiMinimapView
{
	bool bOn = false;                   // FDragonUISettings::bMinimap (Off by default), and the HUD not Off
	FVector2D CentreM = FVector2D::ZeroVector;
	float HeadingRad = 0.f;             // the dragon's UE yaw (heading-up)
	float RangeM = 900.f;               // eased (half-life 0.6 s) toward FDragonChartPainter::MinimapRangeTargetM
	/** Marks, trail tail and sheets within range (FDragonChartPainter::Gather with bForMinimap). */
	FDragonChartFrame Chart;
	/** Hood-men within range: a dot and a facing tick coloured by state (Ember alert, Bronze suspicious, Ink calm). */
	struct FHunter { FVector2D PosM = FVector2D::ZeroVector; float YawRad = 0.f; uint8 State = 0; };
	TArray<FHunter> Hunters;
	/** The story objective / tracked waypoint, for the rim pin when off the disc. */
	bool bHasObjective = false;
	FVector2D ObjectiveM = FVector2D::ZeroVector;
	float ObjectiveDistanceM = 0.f;
};

