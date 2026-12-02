#pragma once

#include "CoreMinimal.h"

class UWorld;

/**
 * The M3 world gallery (ROADMAP M3 acceptance; IMPL_M3 §7.1), planned by ADragonPhotoDirector only
 * when -AutoShotOnly names a prefix starting vardvik / world_ / ketill / dragon_ (or -WorldShots), and since M4
 * the needs shots fish_ / lift_ / dry_ (DragonNeedsShots.h, which ride this machinery),
 * so the ordinary gallery and 40-44 never change (integrator edit P1, beside the hunt gallery).
 *
 *   vardvik_harbour_dusk     from the sea off the harbour mouth, 21:40, Austrvarða cold, lamps lit
 *   vardvik_austrvarda_lit   the east headland at 23:30 with `austrvarda_lit` set: the fire-basket burning
 *   vardvik_hall             Fjallskáli's cluster (hall, byre, smithy round the walled yard), 15:00
 *   world_skarfasker         the fowlers' crofts, from 350 m at bearing 200, 14:00
 *   world_hagey              the sheep farms and the bay, from 420 m at bearing 160, 11:00
 *   ketill_pit               the Tíund works in the caldera from the south rim, 16:30
 *   dragon_close_eyes        a portrait of his head (amber, round pupils, tide-mark throat), 10:00
 *   dragon_spark             a side view as he fires: the white-gold bolt with its copper fringe, 17:00
 *
 * Positions are resolved at Plan time from UDragonPlacesSubsystem (settlement centres and landmark
 * places), so a re-run settlements.py moves the cameras with the houses. Frames still differ run to
 * run (judge with Tools/imgdiff.py against the band). Implemented in Private/DragonWorldShots.cpp (P4).
 */
struct DRAGONFLIGHT_API FDragonWorldShotSpec
{
	FString Name;
	float Hours = 14.f;
	uint8 Weather = 1;                  // EDragonWeather (Fair)
	// fixed camera (metres, UE axes) or, with bDragonClose / bChase, the photo director's dragon views
	FVector CamM = FVector::ZeroVector;
	FRotator CamRot = FRotator::ZeroRotator;
	float CamFov = 50.f;
	bool bChase = false;                // the dragon posed at PoseM (hover at PoseSpeed, or grounded)
	bool bDragonClose = false;          // ADragonPhotoDirector's portrait (CloseOffset / CloseAim, cm in the dragon's frame)
	FVector CloseOffset = FVector::ZeroVector;
	FVector CloseAim = FVector::ZeroVector;
	float CloseFov = 24.f;
	bool bSide = false;                 // camera beside the dragon (SideOffset / SideAim)
	FVector SideOffset = FVector::ZeroVector;
	FVector SideAim = FVector::ZeroVector;
	float SideFov = 40.f;
	FVector PoseM = FVector::ZeroVector;
	float PoseYawDeg = 0.f;
	bool bPoseGround = false;
	float PoseSpeed = 0.f;
	bool bFire = false;                 // the dragon fires at TargetM, bursting FireLead s before the shutter (< 0: mid-flight)
	FVector TargetM = FVector::ZeroVector;
	float FireLead = -0.12f;
	/** World flags set for the shot and cleared after (austrvarda_lit). */
	TArray<FName> Flags;
	/** Hide the dragon (the place shots: nothing in front of the houses). */
	bool bHideDragon = true;
	/** M4: the HUD shows (the director's bPanel: captured with the Slate UI). */
	bool bPanel = false;
	float SettleS = 8.f;
};

namespace DragonWorldShots
{
	/** True when the command line asks for any of these shots. */
	DRAGONFLIGHT_API bool IsRequested();
	DRAGONFLIGHT_API void Plan(UWorld* World, TArray<FDragonWorldShotSpec>& Out);
	/** When the shot is framed: flags, hearths prewarm (ADragonHearths::Prewarm), dragon hidden or posed. */
	DRAGONFLIGHT_API void Stage(UWorld* World, const FDragonWorldShotSpec& Spec);
	/** After the shutter: flags cleared, the dragon shown. */
	DRAGONFLIGHT_API void Finish(UWorld* World, const FDragonWorldShotSpec& Spec);
	/** M4: every frame after the director released the dragon, on his own clock (the needs shots script him). */
	DRAGONFLIGHT_API void Hold(UWorld* World, const FDragonWorldShotSpec& Spec, float SinceS);
}
