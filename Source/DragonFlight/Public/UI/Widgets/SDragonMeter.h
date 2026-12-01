#pragma once

#include "CoreMinimal.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUIMotion.h"

/**
 * A small meter for panels (not the HUD, which paints its own):
 *  - Segments mode: "Sight ▮▮▮▮▮▯▯" (New Saga's difficulty preview): Segments cells of 10x4 px,
 *    filled ones in Color, empty ones Faint hairline boxes; the label to the left in Small.
 *  - Bar mode: a 4 px bar with a ghost (Journey's vigour): Value in Color, Ghost in Madder @ 0.5.
 * Values ease over 280 ms when they change.
 */
class DRAGONFLIGHT_API SDragonMeter : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SDragonMeter) : _Segments(0), _Width(220.f), _LabelW(0.f), _Color(EDragonColor::Frost) {}
		SLATE_ATTRIBUTE(FText, Label)
		SLATE_ATTRIBUTE(float, Value)        // 0..1
		SLATE_ATTRIBUTE(float, Ghost)        // bar mode; < 0 = none
		/** > 0: segments mode with this many cells. */
		SLATE_ARGUMENT(int32, Segments)
		SLATE_ARGUMENT(float, Width)
		/** (Round 2) > 0: a fixed label column, so meters in a grid start their bars on one line. */
		SLATE_ARGUMENT(float, LabelW)
		SLATE_ARGUMENT(EDragonColor, Color)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	virtual FVector2D ComputeDesiredSize(float LayoutScaleMultiplier) const override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;
	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;

private:
	TAttribute<FText> Label;
	TAttribute<float> Value, Ghost;
	int32 Segments = 0;
	float Width = 220.f;
	float LabelW = 0.f;
	EDragonColor Color = EDragonColor::Frost;
	float Shown = -1.f;
};
