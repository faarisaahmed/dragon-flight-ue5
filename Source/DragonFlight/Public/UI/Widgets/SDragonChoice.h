#pragma once

#include "CoreMinimal.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "UI/DragonUIMotion.h"

/**
 * "◄ value ►" (SYS_UI §4.2: pad-first, replaces the canvas Segmented). Left/Right (nav, D-pad,
 * A/D) step the value (wrapping is off: the arrow at the end dims); clicking an arrow steps; the
 * value text crossfades with a 12 px slide in the direction of travel (Panel, 280 ms). Step sound.
 * Below the value, a row of small dots shows position and count (one per option, the current
 * Bronze), so the range reads without opening anything.
 */
class DRAGONFLIGHT_API SDragonChoice : public SLeafWidget
{
public:
	DECLARE_DELEGATE_OneParam(FOnChoice, int32);

	SLATE_BEGIN_ARGS(SDragonChoice) : _Width(300.f) {}
		SLATE_ARGUMENT(TArray<FText>, Options)
		SLATE_ATTRIBUTE(int32, Selected)
		SLATE_ARGUMENT(float, Width)
		SLATE_EVENT(FOnChoice, OnChanged)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);
	void SetOptions(const TArray<FText>& InOptions);
	/** Steps by Dir (-1/+1); returns false at an end. */
	bool Step(int32 Dir);

	virtual FVector2D ComputeDesiredSize(float LayoutScaleMultiplier) const override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;
	virtual bool SupportsKeyboardFocus() const override { return true; }
	virtual FNavigationReply OnNavigation(const FGeometry& MyGeometry, const FNavigationEvent& InNavigationEvent) override;
	virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual void OnMouseEnter(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual FReply OnFocusReceived(const FGeometry& MyGeometry, const FFocusEvent& InFocusEvent) override;
	virtual void OnFocusLost(const FFocusEvent& InFocusEvent) override;

private:
	TArray<FText> Options;
	TAttribute<int32> Selected;
	float Width = 300.f;
	FOnChoice OnChanged;
	FDragonTween SwapT;
	int32 Previous = -1;
	int32 Direction = 1;
	FDragonTween FocusT;
};
