#pragma once

#include "CoreMinimal.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUIMotion.h"

/**
 * The triquetra, animated (SYS_UI §1.5):
 *  - Still: just the knot.
 *  - Spin: one turn per 6 s (the saving knot; "Tuning for this machine…"). Never faster.
 *  - Turn: Turn() rotates 60° over 280 ms (focus); the 120° symmetry hides the end.
 *  - Weave: the boot veil's stroke-reveal loop (KnotDraw.png's 8 frames over 2.4 s, crossfaded),
 *    falling back to a slow alpha breathe when KnotDraw.png is missing.
 * MoviePlayer-safe when constructed with bLoadingThreadSafe: it copies its brushes at construction
 * and its Tick touches no UObject.
 */
class DRAGONFLIGHT_API SDragonKnot : public SLeafWidget
{
public:
	enum class EMode : uint8 { Still, Spin, Weave };

	SLATE_BEGIN_ARGS(SDragonKnot) : _Px(64.f), _Mode(EMode::Still), _Color(EDragonColor::Bronze), _bLoadingThreadSafe(false) {}
		SLATE_ARGUMENT(float, Px)
		SLATE_ARGUMENT(EMode, Mode)
		SLATE_ARGUMENT(EDragonColor, Color)
		SLATE_ARGUMENT(bool, bLoadingThreadSafe)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);
	void Turn();
	void SetMode(EMode InMode) { Mode = InMode; }

	virtual FVector2D ComputeDesiredSize(float LayoutScaleMultiplier) const override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;

private:
	float Px = 64.f;
	EMode Mode = EMode::Still;
	FLinearColor Tint;
	FSlateBrush KnotBrush;          // copies: safe on the loading thread
	FSlateBrush WeaveBrush;
	bool bHaveWeave = false;
	double BornAt = 0.0;
	FDragonTween TurnT;
	float TurnBase = 0.f;
	// (P3, private) Reduce Motion read once at construction: the loading thread must not read settings.
	bool bStatic = false;
	bool bHaveKnot = false;
};
