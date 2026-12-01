#pragma once

#include "CoreMinimal.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "UI/DragonUITypes.h"

enum class EDragonAction : uint8;

/**
 * The bottom action bar of Hall screens (SYS_UI §4: "[A] Select  [B] Resume  [X] …"): glyph +
 * label pairs, right-aligned, Small type in Mist, glyphs for the current device (they update the
 * moment the device changes). A full-width hairline sits above it. Items can be clicked with the
 * mouse (fires OnAction). The left side may carry a note ("build 64aabd5").
 * Items come from the top screen's GetActionBar each tick (cheap: a short array).
 */
class DRAGONFLIGHT_API SDragonActionBar : public SLeafWidget
{
public:
	DECLARE_DELEGATE_OneParam(FOnAction, EDragonAction);

	SLATE_BEGIN_ARGS(SDragonActionBar) : _bRule(true) {}
		SLATE_ATTRIBUTE(TArray<FDragonActionBarItem>, Items)
		/** (Round 1) The closing hairline along the top; false over the live flyover (front end). */
		SLATE_ARGUMENT(bool, bRule)
		SLATE_ATTRIBUTE(FText, LeftNote)
		SLATE_EVENT(FOnAction, OnAction)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	virtual FVector2D ComputeDesiredSize(float LayoutScaleMultiplier) const override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;
	virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual FReply OnMouseMove(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual void OnMouseLeave(const FPointerEvent& MouseEvent) override;

private:
	bool bRule = true;
	TAttribute<TArray<FDragonActionBarItem>> Items;
	TAttribute<FText> LeftNote;
	FOnAction OnAction;
	int32 Hovered = -1;
	mutable TArray<FSlateRect> ItemRects;
};
