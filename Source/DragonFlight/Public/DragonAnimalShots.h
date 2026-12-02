#pragma once

#include "CoreMinimal.h"
#include "DragonWorldShots.h"

class UWorld;

/**
 * The M4b AutoShots (ROADMAP M4 acceptance; Docs/Design/IMPL_M4.md §11.7). They ride the M3 world gallery's machinery
 * like DragonNeedsShots (DragonWorldShots calls these), planned only when -AutoShotOnly names one of them.
 *
 *   fish_gannet_raft       07:30 Fair: gliding silently over Síldargrunn 55 m up, the gannet raft wheeling and plunging
 *                          on the herring-boil beyond him (STORY_BIBLE Ch I "Follow the birds", "The herring").
 *   lair_mavastakkr_cleft  Mávastakkr's cleft from its mouth: he rests on the bracken bed at 21:00 and sleeps to dawn
 *                          (the rest-to-time, the rest-save), wings out; three keepsakes on the Hoard shelf.
 *   perch_roof_listen      Fjallskáli's ridge (Ch II beat 5): from a slow approach the perch assist flies him onto the
 *                          roof; perched, he overhears the hall (a Listen line in the subtitles; the HUD on).
 *   carry_creel            over the sea off Varðvík with the creel prototype and its passenger in his claws, a gentle
 *                          bank; the passenger's comfort in the log.
 *   colony_startle         the kittiwake colony on Mávastakkr's sea cliff from offshore as he races along the face:
 *                          the startle wave lifting the birds ledge by ledge from the end nearest him.
 */
namespace DragonAnimalShots
{
	DRAGONFLIGHT_API bool IsRequested();
	DRAGONFLIGHT_API void Plan(UWorld* World, TArray<FDragonWorldShotSpec>& Out);
	/** Two checks of the ground verbs (not acceptance shots): verbs_shake_drag (soaked on the beach: the sprawl, a shake,
	 *  the lift-off's wing-drag marks) and verbs_climb (walking into a 40-50 degree rise: the scramble). */
	DRAGONFLIGHT_API void PlanVerbs(UWorld* World, TArray<FDragonWorldShotSpec>& Out);
	DRAGONFLIGHT_API bool Stage(UWorld* World, const FDragonWorldShotSpec& Spec);
	DRAGONFLIGHT_API bool Hold(UWorld* World, const FDragonWorldShotSpec& Spec, float SinceS);
	DRAGONFLIGHT_API void Finish(UWorld* World, const FDragonWorldShotSpec& Spec);
}
