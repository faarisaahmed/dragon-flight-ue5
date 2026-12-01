#pragma once

#include "CoreMinimal.h"
#include "Widgets/SCompoundWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Layout/Margin.h"
#include "Styling/SlateBrush.h"

/**
 * A Hall panel (SYS_UI §1.2; ADragonHUD::Panel made a container): smoked Glass, a faint light lift
 * along the top edge and one ornament per edge: a BronzeDim hairline on the top and bottom edges.
 * Hero surfaces (the modal, the Taken card) add 32 px ring-chain corners (bCorners), an opaque fill
 * (Fill) and a soft drop shadow (bShadow). Nested panels pass bFrame(false): glass only, no edge.
 * Optional title (H2) with a hairline rule under it, ink-drawn on construction. Content is padded by
 * Padding (default 32/28). Used by the modal, the Settings pane, Journey's columns, New Saga.
 */
class DRAGONFLIGHT_API SDragonPanel : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SDragonPanel) : _Padding(FMargin(32.f, 28.f)), _Alpha(1.f), _bCorners(false), _bFrame(true), _bShadow(false) {}
		SLATE_DEFAULT_SLOT(FArguments, Content)
		SLATE_ATTRIBUTE(FText, Title)
		SLATE_ARGUMENT(FMargin, Padding)
		SLATE_ATTRIBUTE(float, Alpha)
		/** Hero surfaces only (art-direction round 1, item 4): 32 px Corner.png at each corner. */
		SLATE_ARGUMENT(bool, bCorners)
		/** The top/bottom BronzeDim hairlines; false for a panel nested in another. */
		SLATE_ARGUMENT(bool, bFrame)
		/** A soft 24 px black drop shadow under the panel (the modal lifts off the hub). */
		SLATE_ARGUMENT(bool, bShadow)
		/** Replaces the Glass token as the fill (the modal is opaque so the hub never shows through). */
		SLATE_ARGUMENT(TOptional<FLinearColor>, Fill)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;

private:
	TAttribute<float> Alpha;
	bool bCorners = false;
	bool bFrame = true;
	bool bShadow = false;
	TOptional<FLinearColor> Fill;
	// (P3, private) the title, the padding as given (the title block is added to the slot's), the ink-draw clock.
	TAttribute<FText> Title;
	FMargin Pad;
	bool bTitle = false;
	double BornAt = 0.0;
};

/**
 * A Codex leaf (SYS_UI §1.2 Codex register): a Vellum page with a deckled edge (InkEdge mask when
 * present, else a soft VellumShade vignette), Ink text colours, a WoadInk heading. The hub's codex
 * tabs (Saga, Hoard, Folk, Wildlife, Lore) sit on it in M1C with their opening states.
 */
class DRAGONFLIGHT_API SDragonLeaf : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SDragonLeaf) : _Padding(FMargin(56.f, 48.f)) {}
		SLATE_DEFAULT_SLOT(FArguments, Content)
		SLATE_ARGUMENT(FMargin, Padding)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;

private:
	// (P3, private) the deckle mask (Content/UI/InkEdge.png), copied once when present.
	FSlateBrush EdgeBrush;
	bool bHaveEdge = false;
};
