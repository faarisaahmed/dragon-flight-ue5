#pragma once

#include "CoreMinimal.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Fonts/SlateFontInfo.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUITypes.h"
#include "UI/Chart/DragonChartPainter.h"

enum class EDragonAction : uint8;

/**
 * Mór's Chart as a leaf widget (ROADMAP M3, C30; SYS_UI §8; STORY_BIBLE §5.4; IMPL_M3 §4). M3
 * rewrites the M1C parity chart (whose public calls below are kept) around FDragonChartPainter and
 * UDragonAtlasSubsystem. Implemented in Private/UI/Chart/ChartView.cpp (view, zoom, pan, input),
 * ChartPanel.cpp (the side panel and legend) and DragonChartPainter.cpp (the paint), P7.
 *
 * Layout (SYS_UI §8.5): the square sheet, side = min(H x 0.80, W - 520 - margins), left; the side
 * panel 380 px (460 on 21:9) right: the hovered thing's card (name, gloss, highest point, distance
 * and bearing, "Hunters seen here 2 days ago", the [Y] Track / [X] Pin hints) above the LEGEND
 * (one row per EDragonChartLayer: glyph, name, count, show/hide; the first row is the style:
 * "Mór's chart" / "From high above"). The readout under the sheet: "Over Varðey · heading 042 ·
 * alt 420 m · 4.1 km to objective". The title above the sheet: "Mór's Chart" (ui.chart.title_ink)
 * or, in charcoal, no title at all (bare hide); "From high above" (ui.chart.title_eagle) on Eagle.
 *
 * Opening (OnShown -> ResetView): centred on the dragon at zoom 2 (SYS_UI §8.5; M1C opened at 1);
 * plays the ink reveal when UDragonAtlasSubsystem::ConsumeInkReveal() (about 6 s, skippable with
 * any key; instant under Reduce Motion). Zoom 1-8 (x1.25 per notch, triggers 1.8x/s), drag or right
 * stick to pan, the left stick moves a soft cursor (380 d² px/s, 1100 after 0.6 s), magnetism 28 px
 * (50 % speed, snaps on release).
 *
 * Actions (HandleAction, from SDragonChartPage::HandleMenuAction):
 *   MenuSecondary (X)  pin on empty vellum (opens the radial picker: 8 shapes x 4 inks, then the
 *                      label: KB/M a 24-char text field, pad 8 presets), or remove the pin under the cursor
 *   MenuTertiary (Y)   track the pin / place / story marker under the cursor (again: untrack)
 *   MenuSubPrev/Next   zoom out / in about the centre (also LT/RT analog)
 *   MenuAccept (A)     inspect (the card pins open) / a legend row's toggle when the legend has focus
 *   MenuLeft/Right...  pad cursor nudge (the stick is analog)
 * Raw keys (OnKeyDown): Gamepad_LeftThumbstick or G toggles Ink/Eagle; Gamepad_RightThumbstick or H
 * centres on him at zoom 2; L focuses the legend. In charcoal mode pins and the trail work; there
 * are no labels, symbols or objective markers to inspect or track (the story objective stays on the
 * HUD compass).
 */
class DRAGONFLIGHT_API SDragonChart : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SDragonChart) : _bAllowInput(true) {}
		/** False for a non-interactive copy (shots, the Journey thumbnail). */
		SLATE_ARGUMENT(bool, bAllowInput)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	// --- M1C calls (kept) ----------------------------------------------------------------------
	/** Opening: centred on the dragon at zoom 2 (or the sheet's centre at 1 when there is no dragon). */
	void ResetView();
	/** Notches > 0 zoom in (x1.25 each). AboutLocal < 0 (either axis) = the sheet's centre. Eased over ~0.2 s (instant under Reduce Motion). */
	void Zoom(float Notches, const FVector2D& AboutLocal);
	/** Moves the view by DeltaLocal local px of the sheet (content moves the other way). */
	void Pan(const FVector2D& DeltaLocal);
	/** Centres the view on the dragon at InZoom (the pad's "find him"; SYS_UI §8.5 [R3] Me). */
	void CentreOnDragon(float InZoom = 2.f);

	// --- M3 ---------------------------------------------------------------------------------------
	EDragonChartStyle GetStyle() const { return Style; }
	/** Ink <-> Eagle (persisted in FDragonUISettings::ChartStyle by the integrator edit; Ink by default, Q13). */
	void SetStyle(EDragonChartStyle InStyle);
	void ToggleStyle();
	void SetLayer(EDragonChartLayer Layer, bool bOn);
	bool IsLayerOn(EDragonChartLayer Layer) const { return Frame.bLayer[(int32)Layer]; }
	/** The page routes its menu actions here first; true when consumed. */
	bool HandleAction(EDragonAction Action);
	/** The chart's part of the action bar (glyphs per device; Track/Pin only where they apply). */
	void GetActionBar(TArray<FDragonActionBarItem>& Out) const;
	/** Shots: a fixed view (CentreUV, zoom), no easing, no cursor. */
	void SetShotView(const FVector2D& CentreUV, float InZoom);
	/** Shots: show the pin picker / legend focus states. */
	void SetShotPickerOpen(bool bOpen);
	/**
	 * (P7) True while a pin's label is being typed on the keyboard: SDragonUIRoot's IsTextEditing
	 * treats the chart as a text field then, so M, T, F1, F6 and Backspace are letters, not shortcuts.
	 */
	bool IsTypingLabel() const { return Picker.bOpen && Picker.Stage == 2 && Picker.Preset < 0; }

	virtual FVector2D ComputeDesiredSize(float LayoutScaleMultiplier) const override { return FVector2D(1600.0, 900.0); }
	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;
	virtual bool SupportsKeyboardFocus() const override { return bAllowInput; }
	virtual FReply OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override;
	virtual FReply OnKeyChar(const FGeometry& MyGeometry, const FCharacterEvent& InCharacterEvent) override;
	virtual FReply OnMouseWheel(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual FReply OnMouseButtonUp(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual FReply OnMouseMove(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual FReply OnAnalogValueChanged(const FGeometry& MyGeometry, const FAnalogInputEvent& InAnalogInputEvent) override;
	virtual FNavigationReply OnNavigation(const FGeometry& MyGeometry, const FNavigationEvent& InNavigationEvent) override;

private:
	virtual void OnMouseLeave(const FPointerEvent& MouseEvent) override;
	/** (P7) The 0.4 s hold that removes a pin ends when its key comes up. */
	virtual FReply OnKeyUp(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override;

	/** The radial pin picker and label entry (SYS_UI §8.6). */
	struct FPicker
	{
		bool bOpen = false;
		FVector2D AtUV = FVector2D::ZeroVector;
		int32 Shape = 0;            // DragonCore::Atlas::PinShape
		int32 Ink = 0;              // DragonCore::Atlas::PinInk
		int32 Stage = 0;            // 0 shape, 1 ink, 2 label
		FString Label;
		int32 Preset = 0;           // pad presets ui.chart.pin_preset.0..7; -1 = typing (keyboard)
	};
	/** What the cursor is over (for the card and the actions). */
	struct FHover
	{
		enum class EKind : uint8 { None, Island, Place, Pin, Marker } Kind = EKind::None;
		FName Id;
		int32 PinId = 0;
		FVector2D UV = FVector2D::ZeroVector;
		FString Title, Gloss, Line1, Line2, Line3;   // the side card's lines, resolved once on change
		bool bTracked = false;                       // (P7) the card's [Y] reads "Stop tracking"
	};

	FSlateRect SheetRectFor(const FVector2D& Size) const;
	FSlateRect PanelRectFor(const FVector2D& Size) const;
	FDragonChartPainter::FView ViewFor(const FVector2D& Size) const;
	void ClampView();
	void UpdateHover(const FDragonChartPainter::FView& V, double Now);
	void BuildCard();
	void UpdateInspect();
	void PaintPanel(class FDragonPainter& P, const FSlateRect& Panel, double Now) const;
	void PaintPicker(class FDragonPainter& P, const FDragonChartPainter::FView& V) const;
	void CommitPicker();
	void PlaceOrRemovePin();
	void TrackHovered();
	// (P7 private helpers)
	/** Re-gathers the frame when the atlas, the markers, the style or the layers changed (bForce: now); the dragon's pose every call. */
	void GatherNow(bool bForce);
	/** Legend row 0 = the style, 1-6 = EDragonChartLayer. */
	void ToggleLegendRow(int32 Row);
	FSlateRect LegendRowRect(const FVector2D& Size, int32 Row) const;
	/** Picker slot under a local point (stage 0: 0-7, stage 1: 0-3), -1 when none. */
	int32 PickerSlotAt(const FVector2D& Local) const;
	void UpdateReadout();
	void ResolveStrings();

	bool bAllowInput = true;
	EDragonChartStyle Style = EDragonChartStyle::Ink;
	FDragonChartFrame Frame;
	uint32 FrameSerial = MAX_uint32;
	double OpenedAt = 0.0;
	double RevealStartedAt = -1.0;
	void MaybeStartInkReveal();

	// view
	FVector2D Centre = FVector2D(0.5, 0.5);
	float ZoomLevel = 2.f;
	float ZoomTarget = 2.f;
	FVector2D ZoomAnchor = FVector2D(-1.0, -1.0);
	FVector2D CachedSize = FVector2D(1600.0, 900.0);
	bool bShotView = false;

	// input
	bool bDragging = false;
	FVector2D LastMouse = FVector2D::ZeroVector;
	FVector2D Cursor = FVector2D::ZeroVector;    // local; the hover point (mouse or pad cursor)
	bool bPadCursor = false;
	bool bCursorToCentre = true;
	bool bMouseInside = false;
	FVector2D StickPan = FVector2D::ZeroVector;
	FVector2D StickCursor = FVector2D::ZeroVector;
	FVector2D NavPan = FVector2D::ZeroVector;
	float TriggerL = 0.f;
	float TriggerR = 0.f;
	double StickHeldSince = -1.0;
	bool bLegendFocus = false;
	int32 LegendRow = 0;

	FPicker Picker;
	FHover Hover;
	/** (M3 round 1) The panel's inspector when nothing is hovered: the isle he is over, or the nearest known one. */
	FHover Inspect;
	uint32 InspectKey = 0;
	FName LastHoverId;
	int32 LastHoverPin = 0;

	// strings (resolved once)
	FString TitleInk, TitleEagle, NorthStr, UnknownIsle;
	FString ScaleStr[4];    // 500 m, 1 km, 2 km, 5 km
	FString LayerNames[(int32)EDragonChartLayer::Count];
	FString StyleNames[2];

	// (P7 private state)
	int32 HoldPinId = 0;                         // [X] held on a pin: removed after 0.4 s
	double HoldStartedAt = -1.0;
	uint32 CardKey = 0;                          // the side card is rebuilt when this changes
	uint32 ReadoutKey = 0;
	FString ReadoutStr;                          // "Over Varðey · heading 042 · alt 420 m · 4.1 km to the objective"
	FString CountStr[(int32)EDragonChartLayer::Count];
	struct FChartStrings
	{
		FString Shapes[8], Inks[4], Presets[8], PickerTitle[3];
		FString TypeHint, PadHint, CharcoalNote, Legend, StyleHint, Me, InkReveal, Unfinished;
		FString MorNote[3];   // (M3 round 2) Mór's note card in charcoal's empty panel
		FString Track, Untrack, Pin, Unpin, Inspect, Choose, SetPin, Cancel, Toggle;
	} Str;
};
