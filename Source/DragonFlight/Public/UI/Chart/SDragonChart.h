#pragma once

#include "CoreMinimal.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Fonts/SlateFontInfo.h"
#include "UI/DragonUIMotion.h"

class ADragonPawn;

/**
 * The chart as a leaf widget (SYS_UI §8; M1C ports ADragonHUD::DrawMap at parity, the Ink style,
 * fog, heat, pins and legend arrive with the atlas in a later milestone):
 *
 *  - The square sheet (Map_4096.jpg, the relief "Eagle" chart) sized min(0.84 H, 0.62 W), inside a
 *    BronzeDim frame 8 px out, a white @ 0.10 hairline, ring-chain corners (64 px).
 *  - Zoom 1x-8x about the cursor with the wheel (x1.25 per notch), MenuSubPrev/Next (Z/C, LT/RT)
 *    about the centre; drag to pan with the mouse, the right stick or WASD/D-pad pans on the pad
 *    (900 local px/s at zoom 1, scaled by 1/zoom); opening centres it at zoom 1 (as today).
 *  - Island names sized by the island (15-30 px, upper case above 17), an 8-way dark halo, hover
 *    or pad-cursor proximity: Bronze, and the top-right "<name> / Highest point 812 m · 4.3 km from
 *    you". Names are FDragonIds display names (FDragonIds::FromWorldIsland), never World.json's.
 *  - The home knot, the dragon's arrowhead with the 2 s pulse ring, the rose (Ring + Knot + N), the
 *    scale bar (0.5/1/2/5 km), the title "Chart of the Isles" (ui.chart.title) above.
 *  - Story markers (UDragonMarkerSubsystem): the objective ring in Ember (area circles drawn as
 *    rings) - new, and cheap.
 *  - Pad: a soft cursor (a small ring) in the sheet's centre that the left stick moves; island
 *    magnetism within 26 px.
 *
 * Painted with FDragonPainter; reads the pawn and world subsystem on the game thread in Tick and
 * keeps copies for OnPaint.
 */
class DRAGONFLIGHT_API SDragonChart : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SDragonChart) {}
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);
	/** Opening resets to zoom 1, centred (ADragonHUD's bMapWasOpen rule). */
	void ResetView();
	/** Notches > 0 zoom in (x1.25 each). AboutLocal < 0 (either axis) = the sheet's centre. Eased over ~0.2 s (instant under Reduce Motion). */
	void Zoom(float Notches, const FVector2D& AboutLocal);
	/** Moves the view by DeltaLocal local px of the sheet (content moves the other way). */
	void Pan(const FVector2D& DeltaLocal);
	/** Centres the view on the dragon at InZoom (the pad's "find him"; SYS_UI §8.5 [R3] Me). */
	void CentreOnDragon(float InZoom = 2.f);

	virtual FVector2D ComputeDesiredSize(float LayoutScaleMultiplier) const override { return FVector2D(1600.0, 900.0); }
	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;
	virtual bool SupportsKeyboardFocus() const override { return true; }
	virtual FReply OnMouseWheel(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual FReply OnMouseButtonUp(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual FReply OnMouseMove(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual FReply OnAnalogValueChanged(const FGeometry& MyGeometry, const FAnalogInputEvent& InAnalogInputEvent) override;
	virtual FNavigationReply OnNavigation(const FGeometry& MyGeometry, const FNavigationEvent& InNavigationEvent) override;

private:
	virtual void OnMouseLeave(const FPointerEvent& MouseEvent) override;

	struct FIslandLabel
	{
		FVector2D UV;           // 0..1 over the sheet
		float RadiusUV = 0.f;
		FString Name;
		float PeakM = 0.f;
		float DistanceKm = 0.f;
		// cached so painting allocates nothing
		FString Upper;          // the name upper-cased (Latin-1 / Latin Extended aware: VARÐEY)
		int32 Source = -1;      // index into UDragonWorldSubsystem::GetIslands()
		FVector2D Local = FVector2D::ZeroVector;   // this frame's position on the widget
		float Px = 15.f;        // this frame's label size
		bool bShown = false;    // inside the sheet this frame
		FSlateFontInfo Font;
		float FontPx = -1.f;
	};
	struct FMarkerDot
	{
		FVector2D UV;
		float RadiusUV = 0.f;
		bool bObjective = false;
		uint8 Kind = 0;         // EDragonMarkerKind
	};

	FSlateRect SheetRect(const FGeometry& G) const;
	FVector2D LocalToUV(const FGeometry& G, const FVector2D& Local) const;
	FVector2D UVToLocal(const FGeometry& G, const FVector2D& UV) const;
	void ClampView();
	// the same three against the size cached in Tick (Zoom/Pan arrive without a geometry)
	FSlateRect SheetRectFor(const FVector2D& Size) const;
	FVector2D LocalToUVAt(const FSlateRect& Sheet, const FVector2D& Local) const;
	FVector2D UVToLocalAt(const FSlateRect& Sheet, const FVector2D& UV) const;
	void GatherWorld();
	void UpdateHover(const FSlateRect& Sheet, double Now);

	FVector2D Centre = FVector2D(0.5, 0.5);
	float ZoomLevel = 1.f;
	bool bDragging = false;
	FVector2D LastMouse = FVector2D::ZeroVector;
	FVector2D Cursor = FVector2D::ZeroVector;   // local; the hover point (mouse or pad cursor)
	bool bPadCursor = false;
	FVector2D StickPan = FVector2D::ZeroVector;
	FVector2D StickCursor = FVector2D::ZeroVector;

	// copies made in Tick (game thread)
	TArray<FIslandLabel> Islands;
	TArray<FMarkerDot> Markers;
	FVector2D DragonUV = FVector2D(0.5, 0.5);
	float DragonYawRad = 0.f;
	FVector2D HomeUV = FVector2D(0.5, 0.5);
	double TerrainSizeCm = 4500000.0;
	double OpenedAt = 0.0;

	// view and input state
	FVector2D CachedSize = FVector2D(1600.0, 900.0);
	float ZoomTarget = 1.f;
	FVector2D ZoomAnchor = FVector2D(-1.0, -1.0);  // local; < 0 = the sheet's centre
	FVector2D NavPan = FVector2D::ZeroVector;       // keyboard/D-pad pan still to glide through (local px)
	float TriggerL = 0.f;
	float TriggerR = 0.f;
	double StickHeldSince = -1.0;
	bool bMouseInside = false;
	bool bCursorToCentre = true;     // ResetView ran before a layout: centre the pad cursor on the next Tick
	bool bHaveDragon = false;
	bool bHaveHome = false;
	// hover
	int32 Hovered = -1;
	int32 HoverKmTenths = -1;
	FString HoverName;
	FString HoverLine;
	// world copies' change detection
	int32 IslandSourceCount = -1;
	uint32 MarkerSerial = MAX_uint32;
	TWeakObjectPtr<UObject> MarkerSource;
	// strings (resolved once)
	FString TitleStr;
	FString NorthStr;
	FString ScaleStr[4];    // 500 m, 1 km, 2 km, 5 km
	FText HoverFmt;
};
