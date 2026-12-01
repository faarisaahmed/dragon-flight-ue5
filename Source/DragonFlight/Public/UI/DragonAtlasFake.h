#pragma once

#include "CoreMinimal.h"
#include "DragonAtlasSubsystem.h"

class UWorld;

/** The chart shot scenes (ROADMAP M3 acceptance; IMPL_M3 §7.2). */
enum class EDragonAtlasScene : uint8
{
	None,
	InkZ1,          // ui_chart_ink_z1: Ink, zoom 1, a played saga's fog (fake track Varðvík -> Lundr -> Hagey -> Ketill), pins, heat at Lundr, a tracked pin
	InkZ4,          // ui_chart_ink_z4: the same at zoom 4 over Varðvík (settlement labels, cairn, Austrvarða, the track)
	EagleZ1,        // ui_chart_eagle_z1: the same state on the Eagle sheet
	EagleZ4,        // ui_chart_eagle_z4
	Charcoal,       // ui_chart_charcoal: before chart_inked: Kistan -> Hvítserkr -> Síldargrunn flight in charcoal only
	Minimap         // ui_minimap: the HUD (Calm fake) with the minimap on, over Varðvík's harbour mouth at 120 m
};

/**
 * Deterministic atlas states for the -UiFake chart shots, so a shot never depends on how far the
 * test machine has flown. The fake track is a fixed list of waypoints (metres) flown in 40 m
 * steps through DragonCore::Atlas::StampView at 300 m AGL, visibility 1; the trail is the last 600
 * steps; pins: "nest?" (stone, Woad) on Mávastakkr, "camp" (cross, Madder) near Lundr's clearing,
 * "fish" (wave, Ink) on Síldargrunn; heat: SignFound x3 and a held camp at camp_lundr; discovered:
 * every island the track passes over, sighted: those within 14 km. Charcoal: bInked false, the
 * prologue flight, no pins but one ("?"), no heat.
 *
 * FDragonUIShots (integrator edit H) calls Apply after building the screen stack (Hub at Chart, or
 * the HUD for Minimap) and Restore in Finish. Implemented in Private/UI/Chart/DragonAtlasFake.cpp (P7).
 */
struct DRAGONFLIGHT_API FDragonAtlasFake
{
	/** "ui_chart_ink_z1" -> InkZ1 ... (the shot base names); None when the name is not an atlas shot. */
	static EDragonAtlasScene SceneForShot(const FString& Base);
	/** The atlas state for a scene (pure; also used by DragonFlight.UI.Chart automation). */
	static void Build(EDragonAtlasScene Scene, DragonCore::Atlas::AtlasStateData& Out);
	/** Saves the live atlas, installs the scene's, sets the chart's style/zoom/centre and (Minimap) the setting. */
	static void Apply(UWorld* World, EDragonAtlasScene Scene);
	static void Restore(UWorld* World);
	/** The chart view a scene wants (style, centre UV, zoom). */
	static void ViewFor(EDragonAtlasScene Scene, EDragonChartStyle& OutStyle, FVector2D& OutCentreUV, float& OutZoom);
};
