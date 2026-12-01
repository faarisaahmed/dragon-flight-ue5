#pragma once

#include "CoreMinimal.h"
#include "Widgets/SCompoundWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Widgets/Layout/SScrollBox.h"

/**
 * A vertical scroll area in the house style: SScrollBox with a 2 px BronzeDim bar (Bronze while
 * dragged), soft 24 px fades at the clipped edges instead of hard cuts, and focus-follow: when a
 * descendant receives focus by navigation it is scrolled into view (ScrollDescendantIntoView,
 * IntoView padding 52 px, animated). Wheel scrolls; pad right stick scrolls when the content is
 * taller than the box. Add children with AddSlot()/ClearChildren().
 */
class DRAGONFLIGHT_API SDragonScrollBox : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SDragonScrollBox) : _bGlassFades(true), _SnapRowH(0.f), _bReserveBarGutter(false) {}
		/** (Round 2) The Glass fades over the clipped edges; off where every child is an SDragonEdgeFade (settings rows). */
		SLATE_ARGUMENT(bool, bGlassFades)
		/** (Round 2) > 0: the viewport's height snaps down to a whole multiple of this (settings: RowH 52), so no half row shows at rest. */
		SLATE_ARGUMENT(float, SnapRowH)
		/** (Round 2) Keep the bar's width free even when nothing scrolls, so a column's right edge never moves between pages. */
		SLATE_ARGUMENT(bool, bReserveBarGutter)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);
	SScrollBox::FScopedWidgetSlotArguments AddSlot();
	void ClearChildren();
	void ScrollIntoView(const TSharedRef<SWidget>& Child);
	void ScrollToStart();
	TSharedPtr<SScrollBox> GetScrollBox() const { return Box; }

	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;
	virtual void OnFocusChanging(const FWeakWidgetPath& PreviousFocusPath, const FWidgetPath& NewWidgetPath, const FFocusEvent& InFocusEvent) override;

	virtual void OnArrangeChildren(const FGeometry& AllottedGeometry, FArrangedChildren& ArrangedChildren) const override;

private:
	TSharedPtr<SScrollBox> Box;
	bool bGlassFades = true;
	float SnapRowH = 0.f;
	bool bReserveBarGutter = false;
	FScrollBarStyle BarStyle;
	FScrollBoxStyle BoxStyle;
	// (P3, private) pad right stick scrolling: the stick's value, applied each frame.
	float StickY = 0.f;
	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;
	virtual FReply OnAnalogValueChanged(const FGeometry& MyGeometry, const FAnalogInputEvent& InAnalogInputEvent) override;
};

/**
 * (Round 2, item 11) One alpha for everything inside it, from how far it is cut by the clip edge of
 * the scroll area it sits in: 1 while whole, 0 once only FadePx of it still shows. A settings row's
 * painted label and its child value control used to fade separately (the Glass overlay covered one
 * and not the other), so "◄ Off ►" floated at the edge without its label.
 */
class DRAGONFLIGHT_API SDragonEdgeFade : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SDragonEdgeFade) {}
		SLATE_DEFAULT_SLOT(FArguments, Content)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;
	/** The alpha for a widget of this geometry under this culling rect (absolute). */
	static float EdgeAlpha(const FGeometry& G, const FSlateRect& Cull, float FadeOver = 24.f);
};
