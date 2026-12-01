#pragma once

#include "CoreMinimal.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUIMotion.h"

/**
 * The knotted rule (Rule.png), with the "ink draw" (SYS_UI §1.5): it draws outward from its knot
 * over 360 ms, the knot leading by 60 ms. Width is the rule's full width (height = width / 16).
 * Plain mode (bHairline) is a 1 px BronzeDim line with a 3 px diamond at the left or centre, for
 * smaller headers. Draws on construction when bDrawOnConstruct, or on Play().
 */
class DRAGONFLIGHT_API SDragonRule : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SDragonRule)
		: _Width(520.f), _Color(EDragonColor::Bronze), _bDrawOnConstruct(true), _Delay(0.f), _bHairline(false), _bCentredKnot(true), _bRope(false)
	{}
		SLATE_ARGUMENT(float, Width)
		SLATE_ARGUMENT(EDragonColor, Color)
		SLATE_ARGUMENT(bool, bDrawOnConstruct)
		SLATE_ARGUMENT(float, Delay)
		SLATE_ARGUMENT(bool, bHairline)
		SLATE_ARGUMENT(bool, bCentredKnot)
		/** (Round 1) A length of rope (RopeEdge.png's straight top run) instead of the knot rule: the Taken card. */
		SLATE_ARGUMENT(bool, bRope)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);
	void Play(float Delay = 0.f);
	void SetDrawn(float Draw01);
	/** (Round 1) A new width (a header whose words change, e.g. Load / Save). */
	void SetWidth(float InWidth) { Width = InWidth; Invalidate(EInvalidateWidgetReason::Layout); }

	virtual FVector2D ComputeDesiredSize(float LayoutScaleMultiplier) const override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;

private:
	bool bRope = false;
	float Width = 520.f;
	EDragonColor Color = EDragonColor::Bronze;
	bool bHairline = false;
	bool bCentredKnot = true;
	FDragonTween DrawT;
	double StartAt = 0.0;
};
