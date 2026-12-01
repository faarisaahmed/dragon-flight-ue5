#pragma once

#include "CoreMinimal.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "UI/DragonUIMotion.h"

/**
 * New Saga's step indicator (SYS_UI §3.4): "① The Hunt ─ ② Guidance ─ ③ Display ─ ④ Begin".
 * Numerals in small rings (Eyebrow type), the current step Frost with a Bronze ring and its label
 * in Frost, done steps Bronze with a filled diamond instead of the number, later steps Faint; the
 * connecting hairlines ink-draw as steps complete (360 ms). Not focusable; click on a done step
 * calls OnStepClicked.
 */
class DRAGONFLIGHT_API SDragonStepper : public SLeafWidget
{
public:
	DECLARE_DELEGATE_OneParam(FOnStep, int32);

	SLATE_BEGIN_ARGS(SDragonStepper) {}
		SLATE_ARGUMENT(TArray<FText>, Steps)
		SLATE_ATTRIBUTE(int32, Current)       // 0-based
		SLATE_EVENT(FOnStep, OnStepClicked)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	virtual FVector2D ComputeDesiredSize(float LayoutScaleMultiplier) const override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;
	virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;

private:
	TArray<FText> Steps;
	TAttribute<int32> Current;
	FOnStep OnStepClicked;
	int32 LastCurrent = -1;
	FDragonTween DrawT;
	mutable TArray<FSlateRect> StepRects;
};
