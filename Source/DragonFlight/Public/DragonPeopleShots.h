#pragma once

#include "CoreMinimal.h"
#include "DragonHuntVerify.h"

class UWorld;

/**
 * The people_* AutoShots (IMPL_People2 §8): the skeletal people judged like an animator would, on the
 * mini. They ride the hunt gallery's machinery (FDragonHuntShotSpec; DragonHuntShots calls these:
 * IMPL_People2 §6 edit S), with -AutoShotOnly=people_... (edit P in DragonPhotoDirector).
 *
 *   people_walk_group_a..d   five Tiund abreast at 1.15 / 1.3 / 1.42 / 1.45 / 1.6 m/s, side view, 0.1 s apart
 *                            (a filmstrip: the planted feet must not move between frames)
 *   people_walk_feet         the same at the last frame from 7 m overhead (stride, foot angles, spacing)
 *   people_jog_run           3.0 m/s jog and 4.5 m/s run, side view (flight phase, lean, arm drive)
 *   people_turn_a/b          a standing man turned 100 deg by the record: the turn clip half way and done
 *   people_acts              the wind-up, a cast, the horn, a pointing watch (the props in hand, the aim)
 *   people_knockdown_getup   five men at five moments of the knock-down (sits, back goes down, breathing,
 *                            propped, getting up), side view; _high the same from 5 m up
 *   people_camp_life         the routine at 11:00 run live for 8 s, 22 m off; _close 8 m off the fire
 *   people_cast              the nine bodies in a row (the islanders too: standalone actors), idling
 *   people_cast_dusk         the same at 20:30
 */
namespace DragonPeopleShots
{
	DRAGONFLIGHT_API void Plan(UWorld* World, TArray<FDragonHuntShotSpec>& Out);
	/** True when StageId is a people shot (and it was staged). */
	DRAGONFLIGHT_API bool Stage(UWorld* World, const FDragonHuntShotSpec& Spec);
	/** True when StageId is a people shot. */
	DRAGONFLIGHT_API bool Hold(UWorld* World, const FDragonHuntShotSpec& Spec, float SinceS);
	/** Destroys the standalone cast actors. */
	DRAGONFLIGHT_API void Finish(UWorld* World);
	/** -AutoShotOnly=people_... */
	DRAGONFLIGHT_API bool IsRequested();
}
