#pragma once

#include "CoreMinimal.h"

class UObject;

/**
 * M5 (IMPL_M5 §3.3): the world features story data can name instead of copying coordinates, resolved by
 * the game for the story's conditions and actions (FDragonStoryWorld::ResolvePoint), the scenes' anchors
 * (ADragonSceneDirector) and the story cast (UDragonSettlementDirector).
 *
 *   "lair:<id>[.part]"   a sleeping place of DragonCore::Lair (lair_mavastakkr, lair_snaelda, lair_stedji,
 *                        shelter_kistan), "lair:home" (the claimed lair, flag lair.home; Mávastakkr before any)
 *                        or "lair:near" (the lair nearest him). Parts: none (the shelter's origin, facing its
 *                        open side), bed (the bracken bed's middle, facing the way he lies), mouth (the lip, 6 m
 *                        out along the open side), shelf (the Hoard shelf / Kistan's stone ledge), seep (the wet
 *                        rock just inside the mouth, beside it). From the built ADragonLair; before it is built,
 *                        from ADragonLair::ResolveSite (every part then the origin).
 *   "place:<id>"         a Places.json place (UDragonPlacesSubsystem), Z = its h (the top or the ground), its yaw.
 *
 * Positions in METRES on UE axes; Z the ground (or top) there. False when the reference is not one of these
 * or cannot be found.
 */
namespace DragonStoryRefs
{
	DRAGONFLIGHT_API bool IsWorldRef(const FString& Ref);
	DRAGONFLIGHT_API bool Resolve(const UObject* WorldContext, const FString& Ref, FVector& OutM, float* OutYawDeg = nullptr);
	/** The lair id "lair:home" and "lair:near" stand for now ("lair_mavastakkr" ...). */
	DRAGONFLIGHT_API FName ResolveLairId(const UObject* WorldContext, const FString& IdOrAlias);
	/** Ground (or sea, whichever is higher) height in metres at a point in metres. */
	DRAGONFLIGHT_API double GroundM(const UObject* WorldContext, double XM, double YM);
}
