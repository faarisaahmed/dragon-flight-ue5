#pragma once

#include "CoreMinimal.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "UI/DragonUIMotion.h"

/**
 * A slider (the canvas Slider, made pad-first; SYS_UI §4.2): a 2 px hairline track, the filled part
 * Bronze, a diamond handle (Frost when focused or dragged), the value text right-aligned in
 * Numeral style (fixed digit cells: no jitter). Left/Right step Step (5 % of the range by default;
 * 1 % while the fine modifier is held), mouse drag and click-to-jump. Step sound per step.
 * Format turns the value into text ("1.25x", "90°", "55 %").
 */
class DRAGONFLIGHT_API SDragonSlider : public SLeafWidget
{
public:
	DECLARE_DELEGATE_OneParam(FOnValue, float);
	DECLARE_DELEGATE_RetVal_OneParam(FText, FFormat, float);

	SLATE_BEGIN_ARGS(SDragonSlider)
		: _Min(0.f), _Max(1.f), _Step(0.05f), _FineStep(0.01f), _Width(300.f)
	{}
		SLATE_ATTRIBUTE(float, Value)
		SLATE_ARGUMENT(float, Min)
		SLATE_ARGUMENT(float, Max)
		/** Fraction of the range per step. */
		SLATE_ARGUMENT(float, Step)
		SLATE_ARGUMENT(float, FineStep)
		SLATE_ARGUMENT(float, Width)
		SLATE_EVENT(FFormat, Format)
		SLATE_EVENT(FOnValue, OnChanged)
		/** Called once when a drag ends (save then, not on every move). */
		SLATE_EVENT(FOnValue, OnCommitted)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	virtual FVector2D ComputeDesiredSize(float LayoutScaleMultiplier) const override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;
	virtual bool SupportsKeyboardFocus() const override { return true; }
	virtual FNavigationReply OnNavigation(const FGeometry& MyGeometry, const FNavigationEvent& InNavigationEvent) override;
	virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual FReply OnMouseButtonUp(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual FReply OnMouseMove(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual void OnMouseEnter(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual FReply OnFocusReceived(const FGeometry& MyGeometry, const FFocusEvent& InFocusEvent) override;
	virtual void OnFocusLost(const FFocusEvent& InFocusEvent) override;

private:
	void SetFromLocalX(const FGeometry& G, float LocalX);
	void Nudge(int32 Dir);

	TAttribute<float> Value;
	float Min = 0.f, Max = 1.f, Step = 0.05f, FineStep = 0.01f, Width = 300.f;
	FFormat Format;
	FOnValue OnChanged, OnCommitted;
	bool bDragging = false;
	FDragonTween FocusT;
};
