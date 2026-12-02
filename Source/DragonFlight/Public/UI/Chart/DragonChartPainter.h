#pragma once

#include "CoreMinimal.h"
#include "Styling/SlateBrush.h"
#include "DragonAtlasSubsystem.h"

class FDragonPainter;
class UWorld;

/** The chart's toggleable layers (SYS_UI §8.4; Wildlife arrives with the codex in M10). */
enum class EDragonChartLayer : uint8
{
	Story,      // objective ring, story places, search areas (hidden in charcoal)
	Places,     // settlements, cairns, picture stones (discovered), viewpoints, lairs
	Hunters,    // camps (?, scouted, disrupted), heat hatching, last sighting
	Trail,      // the breadcrumb (a soft charcoal stroke in charcoal, dashed Madder on Ink, Frost on Eagle)
	Pins,       // the player's own
	Grid,       // 5 km grid A-I / 1-9 (off by default)
	Count
};

/** One label on the sheet (an island, a settlement, a named place). */
struct DRAGONFLIGHT_API FDragonChartLabel
{
	FName Id;
	FVector2D UV = FVector2D::ZeroVector;     // 0..1 over the sheet
	FString Text;                             // resolved: FDragonIds display (or ASCII) / "Unknown isle"
	FString Upper;                            // upper-cased for island names above 17 px
	uint8 Tier = 0;                           // 0 island (15-30 px by radius), 1 settlement (14 px, zoom >= 2), 2 minor (12 px, zoom >= 4)
	float Px = 15.f;
	bool bUnknown = false;                    // "Unknown isle" in InkFaded italic
	float Priority = 0.f;                     // greedy collision order: larger first
	// filled by the painter each frame (mutable scratch, no allocation)
	mutable FVector2D Local = FVector2D::ZeroVector;
	mutable FVector2D SizeLocal = FVector2D::ZeroVector;
	mutable bool bShown = false;
};

/** One icon on the sheet. */
struct DRAGONFLIGHT_API FDragonChartMark
{
	FName Id;
	EDragonChartLayer Layer = EDragonChartLayer::Places;
	FName Icon;                               // ChartIcons.json cell name ("chart.settlement", "chart.cairn", "pin.stone"...)
	FVector2D UV = FVector2D::ZeroVector;
	float RadiusUV = 0.f;                     // > 0: an area (dashed circle)
	FLinearColor Tint = FLinearColor::White;  // pins: their ink; otherwise resolved by sheet (Ink pigments / Frost on Eagle)
	bool bTracked = false;                    // Ember ring around it
	bool bObjective = false;                  // the story objective (breathing Ember ring)
	FString Label;                            // pins' labels; tooltips
	int32 PinId = 0;
};

/**
 * Everything the chart paints in one frame, gathered on the game thread (SDragonChart::Tick, the
 * minimap's builder) from UDragonAtlasSubsystem, UDragonMarkerSubsystem, UDragonPlacesSubsystem,
 * UDragonWorldSubsystem and the pawn. Paint only reads it (no UObject access in OnPaint).
 */
struct DRAGONFLIGHT_API FDragonChartFrame
{
	EDragonChartStyle Style = EDragonChartStyle::Ink;
	EDragonChartSheet Sheet = EDragonChartSheet::Charcoal;
	const FSlateBrush* SheetBrush = nullptr;     // Map_Ink / Map_4096 / (charcoal) Map_Charcoal_2048
	const FSlateBrush* BlankBrush = nullptr;     // Map_Blank_1024 (under the charcoal sheet, and the fog's own RGB)
	const FSlateBrush* FogBrush = nullptr;       // UDragonAtlasSubsystem::GetFogBrush
	const FSlateBrush* HeatBrush = nullptr;      // UDragonAtlasSubsystem::GetHeatBrush (Hunters layer)
	bool bLayer[(int32)EDragonChartLayer::Count] = { true, true, true, true, true, false };

	TArray<FDragonChartLabel> Labels;
	TArray<FDragonChartMark> Marks;
	TArray<FVector2D> TrailUV;                   // oldest first
	TArray<float> TrailAlpha;                    // Trail::AlphaForAge per point

	bool bHaveDragon = false;
	FVector2D DragonUV = FVector2D(0.5, 0.5);
	float DragonYawRad = 0.f;                    // UE yaw of his heading
	FVector2D HomeUV = FVector2D(0.5, 0.5);     // Varðvík's cairn (Austrvarða) once inked; hidden in charcoal
	double TerrainSizeM = 45000.0;
	/** 0..1 while the ink hand-over plays (ink spreads from Austrvarða along his charcoal), else < 0. */
	float InkReveal01 = -1.f;
	FVector2D InkRevealOriginUV = FVector2D(0.5, 0.5);

	/** M6a (Hunters): the isles where the Tíund are hot for him (Island Heat, hatched in madder, denser with the tier)
	 *  and where their Reach stands (the hood-stamp, STORY_BIBLE §6.6: "shown as hood-stamps on Mór's Chart"). */
	struct FHeatIsle { FVector2D UV = FVector2D::ZeroVector; float RadiusUV = 0.f; int32 Level = 0; int32 Reach = 0; };
	TArray<FHeatIsle> HeatIsles;

	/** Layer counts for the legend ("Cairns 3/12"). */
	int32 Count[(int32)EDragonChartLayer::Count] = {};
	int32 Total[(int32)EDragonChartLayer::Count] = {};

	bool LayerOn(EDragonChartLayer L) const { return bLayer[(int32)L]; }
};

/**
 * The chart painter shared by the hub's chart (sheet mode) and the HUD minimap (disc mode), so the
 * two never disagree (SYS_UI §8.7: "the same painter in disc mode"). Stateless; every call paints
 * in the painter's LOCAL units. Sheet coordinates: UV (0,0) is the north-west corner, +U east, +V
 * south (= the atlas grids, the map bakes).
 *
 * Draw order (both modes): blank vellum -> sheet -> fog veil -> heat hatching (Hunters, not in
 * charcoal) -> trail -> places/marks (not in charcoal, except pins) -> labels (not in charcoal) ->
 * the dragon. In charcoal mode the sheet is Map_Charcoal_2048 and the fog veil is Explored-only,
 * so the chart is "bare hide filled in only by his own flight" (STORY_BIBLE §5.4).
 * The ink reveal: the ink sheet is drawn over the charcoal one inside a circle growing from
 * InkRevealOriginUV (radius = InkReveal01 * 1.5 sheet widths, a 6 % feathered edge as a few
 * concentric alpha rings), then labels fade in behind it.
 */
struct DRAGONFLIGHT_API FDragonChartPainter
{
	/** The view of a sheet: the square on screen, which UV is at its centre, and the zoom (1-8). */
	struct FView
	{
		FSlateRect SheetLocal;                  // where the sheet's square sits on the widget
		FVector2D CentreUV = FVector2D(0.5, 0.5);
		float Zoom = 1.f;
		/** (M3 round 1) Local space the labels must keep clear of (the live rose); empty = none. */
		FSlateRect Reserved = FSlateRect(0.f, 0.f, 0.f, 0.f);
		FVector2D UVToLocal(const FVector2D& UV) const;
		FVector2D LocalToUV(const FVector2D& Local) const;
		/** The UV rectangle visible inside SheetLocal. */
		void VisibleUV(FVector2D& OutUV0, FVector2D& OutUV1) const;
	};

	/**
	 * The full chart: sheet, overlays, marks, labels (greedy collision pass: tier then priority),
	 * the dragon's Ink arrowhead with a Bronze edge, pulse ring and heading needle (kept from M1C),
	 * the hover/pad cursor is the widget's. Labels shown only for Discovered ids (Unknown isle for
	 * Sighted), settlements at zoom >= 2, minor places at zoom >= 4 (SYS_UI §8.5).
	 */
	static void PaintSheet(FDragonPainter& P, const FDragonChartFrame& F, const FView& V, double Now, bool bReduceMotion);

	/**
	 * The minimap disc: heading-up (HeadingRad = the dragon's UE yaw; north rotates), centre at
	 * CentreLocal, RadiusLocal px, RangeM metres from centre to rim. A 64-segment fan
	 * (FDragonPainter::TexturedMesh) samples the sheet, then the fog, at the rotated UVs; marks
	 * within range as icons; the off-disc objective pinned to the rim with its distance; rotating
	 * N/E/S/W letters on the rim (N in Bronze); a Night ring with a hairline. Charcoal mode shows
	 * the charcoal sheet and pins only.
	 */
	static void PaintDisc(FDragonPainter& P, const FDragonChartFrame& F, const FVector2D& CentreLocal, float RadiusLocal,
		const FVector2D& CentreM, float RangeM, float HeadingRad, double Now);

	/** World metres <-> sheet UV (TerrainSizeM square centred on the origin). */
	static FVector2D MToUV(const FVector2D& PosM, double TerrainSizeM);
	static FVector2D UVToM(const FVector2D& UV, double TerrainSizeM);

	/**
	 * Gathers a frame (game thread). bForMinimap: only what lies within RangeM of CentreM is
	 * copied (marks, labels skipped, a trail tail of 120 points). Strings are resolved here
	 * (FDragonIds::Display or Ascii, FDragonStrings for generic labels).
	 */
	static void Gather(UWorld* World, EDragonChartStyle Style, const bool LayerOn[(int32)EDragonChartLayer::Count],
		FDragonChartFrame& Out, bool bForMinimap = false, const FVector2D& CentreM = FVector2D::ZeroVector, float RangeM = 0.f);

	/** The minimap's range law (SYS_UI §8.7): ease toward 900 + min(1500, 9 * speed + 2 * AGL) m in flight, 480 m on foot. */
	static float MinimapRangeTargetM(float SpeedMS, float AglM, bool bGrounded);
};
