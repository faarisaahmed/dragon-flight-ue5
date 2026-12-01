#pragma once

#include "CoreMinimal.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "UI/DragonUIMotion.h"

/**
 * The hub's tab row (SYS_UI §4):
 *
 *   [LB]  JOURNEY   CHART   SAGA   HOARD   FOLK   WILDLIFE   LORE   SETTINGS  [RB]      Day 6 · 18:20
 *   ─────────────────◆────────────────────────────────────────────────────────────────────────
 *
 * H3 20 px, gap 44, centred; active Frost with the bronze knot under it on a full-width hairline
 * (the knot slides to the new tab in 280 ms and turns 60°), inactive Mist, hover Frost. A 6 px Woad
 * diamond after a tab name marks new content until that tab is opened. The LB/RB (Q/E) glyphs at
 * the ends follow the device. Not focusable (tabs change with MenuTabPrev/Next, handled by the hub);
 * mouse clicks select. Also used for sub-tabs (Settings device tabs, Slots saga tabs) with
 * bSmall = true (Eyebrow type, Z/C glyphs).
 */
class DRAGONFLIGHT_API SDragonTabBar : public SLeafWidget
{
public:
	DECLARE_DELEGATE_OneParam(FOnTab, int32);

	SLATE_BEGIN_ARGS(SDragonTabBar) : _bSmall(false), _bShowGlyphs(true) {}
		SLATE_ARGUMENT(TArray<FText>, Tabs)
		SLATE_ATTRIBUTE(int32, Active)
		/** Per tab: false hides it (Saga-only tabs in Open Skies). Empty = all visible. */
		SLATE_ATTRIBUTE(TArray<bool>, Visible)
		/** Per tab: the new-content dot. */
		SLATE_ATTRIBUTE(TArray<bool>, NewDot)
		/** Right-aligned header text ("Day 6 · 18:20"). */
		SLATE_ATTRIBUTE(FText, Trailing)
		SLATE_ARGUMENT(bool, bSmall)
		SLATE_ARGUMENT(bool, bShowGlyphs)
		SLATE_EVENT(FOnTab, OnTabClicked)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);
	/** The next visible tab from Active in Dir (wraps); -1 when none. */
	int32 NextVisible(int32 Dir) const;

	virtual FVector2D ComputeDesiredSize(float LayoutScaleMultiplier) const override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;
	virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual FReply OnMouseMove(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual void OnMouseLeave(const FPointerEvent& MouseEvent) override;
	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;

private:
	void Layout(const FGeometry& G, TArray<FSlateRect>& OutRects) const;

	TArray<FText> Tabs;
	TAttribute<int32> Active;
	TAttribute<TArray<bool>> Visible, NewDot;
	TAttribute<FText> Trailing;
	bool bSmall = false;
	bool bShowGlyphs = true;
	FOnTab OnTabClicked;
	int32 Hovered = -1;
	int32 LastActive = -1;
	float KnotFromX = 0.f;
	FDragonTween KnotT;
	mutable TArray<FSlateRect> CachedRects;
	// (P3, private) knot turns so far (60° each): the angle accumulates instead of snapping back.
	int32 TurnCount = 0;
	float KnotFromW = 0.f;
};
