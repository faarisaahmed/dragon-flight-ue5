#pragma once

#include "CoreMinimal.h"
#include "DragonWorldShots.h"

class UWorld;

/**
 * The M4a AutoShots (ROADMAP M4 acceptance; Docs/Design/IMPL_M4.md §8). They ride the M3 world gallery's machinery
 * (FDragonWorldShotSpec; DragonWorldShots calls these), planned only when -AutoShotOnly names fish_ / lift_ / dry_.
 *
 *   fish_plunge   over Síldargrunn's shoal (wherever it has wandered to at the shot), 13:00 Fair: he drops from
 *                 ~40 m in a held sink, plunges, and swoops out; a side camera behind-right. Logs
 *                 "[Forage] catch=herring fed=+6". (Fed is set to 40 first, so the HUD-free frame still says it.)
 *   lift_ridge    60 m over the best windward slope on Varðey for the sky's wind (searched with DragonCore::Lift at
 *                 plan time), cruising along the contour at 35 m/s; the camera upwind of him, the slope behind.
 *                 Logs "[Lift] w=...".
 *   dry_sprawl    on the nearest beach to Kerlingin (Lundr's south shore in this bake) at 13:00 in the sun, wings
 *                 soaked (Wet 1): still for 1.5 s, he
 *                 spreads his wings to dry. Logs "[Needs] sprawl: wings out to dry" and the [Needs] lines with
 *                 sand > 0 and wet falling.
 *   dry_sprawl_hud  the same with the HUD on, hungry (Fed 28), Wind 40 and weary (85): the Wet and Fed glyphs, the
 *                 Wind arc, the Weariness bar and the C6 vignette.
 */
namespace DragonNeedsShots
{
	DRAGONFLIGHT_API bool IsRequested();
	/** Appends the needs shots to Out (the world gallery's list). */
	DRAGONFLIGHT_API void Plan(UWorld* World, TArray<FDragonWorldShotSpec>& Out);
	/** True when Spec is a needs shot (and it was staged). */
	DRAGONFLIGHT_API bool Stage(UWorld* World, const FDragonWorldShotSpec& Spec);
	/** Every frame after the director released the dragon, on his own clock (SinceS). */
	DRAGONFLIGHT_API bool Hold(UWorld* World, const FDragonWorldShotSpec& Spec, float SinceS);
	DRAGONFLIGHT_API void Finish(UWorld* World, const FDragonWorldShotSpec& Spec);
}
