#pragma once

#include "CoreMinimal.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "UI/DragonUIMotion.h"

/**
 * An on/off switch (the canvas Toggle): a 44 px hairline track and a diamond that slides across in
 * 120 ms (Micro), Bronze and filled when on, Mist and hollow when off; "On"/"Off" in Small beside
 * it so the state never depends on colour or position alone. Accept, click, or Left/Right toggle.
 */
class DRAGONFLIGHT_API SDragonToggle : public SLeafWidget
{
public:
	DECLARE_DELEGATE_OneParam(FOnToggled, bool);

	SLATE_BEGIN_ARGS(SDragonToggle) {}
		SLATE_ATTRIBUTE(bool, IsOn)
		SLATE_EVENT(FOnToggled, OnToggled)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);
	void Toggle();

	virtual FVector2D ComputeDesiredSize(float LayoutScaleMultiplier) const override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;
	virtual bool SupportsKeyboardFocus() const override { return true; }
	virtual FReply OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override;
	virtual FNavigationReply OnNavigation(const FGeometry& MyGeometry, const FNavigationEvent& InNavigationEvent) override;
	virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual void OnMouseEnter(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual FReply OnFocusReceived(const FGeometry& MyGeometry, const FFocusEvent& InFocusEvent) override;
	virtual void OnFocusLost(const FFocusEvent& InFocusEvent) override;

private:
	TAttribute<bool> IsOn;
	FOnToggled OnToggled;
	FDragonTween SlideT;
	FDragonTween FocusT;
};
