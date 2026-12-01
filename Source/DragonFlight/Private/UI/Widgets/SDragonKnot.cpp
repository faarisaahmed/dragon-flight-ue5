#include "UI/Widgets/SDragonKnot.h"
#include "DragonFlight.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIAssets.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Styling/SlateBrush.h"

namespace
{
	constexpr float SpinPeriod = 6.f;     // never faster than a turn per 6 s (SYS_UI §1.5)
	constexpr float WeavePeriod = 2.4f;   // the boot veil's stroke-reveal loop
	constexpr int32 WeaveFrames = 8;      // KnotDraw.png: 8 frames side by side

	bool HasResource(const FSlateBrush& B)
	{
		return B.GetDrawType() != ESlateBrushDrawType::NoDrawType && (B.GetResourceObject() != nullptr || !B.GetResourceName().IsNone());
	}
}

void SDragonKnot::Construct(const FArguments& InArgs)
{
	Px = InArgs._Px;
	Mode = InArgs._Mode;
	Tint = FDragonUIStyle::Color(InArgs._Color);
	BornAt = DragonUINow();
	TurnT.Snap(0.f);
	bStatic = FDragonUIStyle::IsReducedMotion();

	// Copies, taken here on the game thread: OnPaint then touches no UObject and no subsystem, so
	// the MoviePlayer's loading thread can paint this widget.
	const UObject* Ctx = (GEngine && GEngine->GameViewport) ? static_cast<const UObject*>(GEngine->GameViewport) : nullptr;
	if (UDragonUIAssets* A = UDragonUIAssets::Get(Ctx))
	{
		A->EnsureLoaded();
		if (const FSlateBrush* B = A->Brush(EDragonTex::Knot)) KnotBrush = *B;
		if (const FSlateBrush* B = A->Brush(EDragonTex::KnotDraw)) WeaveBrush = *B;
	}
	bHaveKnot = HasResource(KnotBrush);
	bHaveWeave = HasResource(WeaveBrush);
	// Resolve the render resources now, so the copies carry their handles onto the loading thread.
	if (bHaveKnot) KnotBrush.GetRenderingResource();
	if (bHaveWeave) WeaveBrush.GetRenderingResource();
	if (!bHaveKnot && InArgs._bLoadingThreadSafe) UE_LOG(LogDragon, Warning, TEXT("[UI] knot: Knot.png missing, drawing the fallback diamond"));

	// Spinning and weaving knots repaint for as long as they live (they stop with the widget).
	if (Mode != EMode::Still && !bStatic) DragonWidgets::Animate(*this, 24.f * 3600.f);
}

void SDragonKnot::Turn()
{
	// Reduce Motion: focus is shown by colour elsewhere; the knot stays put.
	if (bStatic || FDragonUIStyle::IsReducedMotion()) return;
	TurnBase += 60.f * TurnT.Value();
	TurnT.Snap(0.f);
	TurnT.Play(FDragonUIStyle::Motion(EDragonMotion::Panel));
	DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Panel));
}

FVector2D SDragonKnot::ComputeDesiredSize(float LayoutScaleMultiplier) const
{
	return FVector2D(Px, Px);
}

int32 SDragonKnot::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	const float S = FMath::Min(Px, FMath::Min(P.W(), P.H()));
	const float X = (P.W() - S) * 0.5f, Y = (P.H() - S) * 0.5f;
	const float T = (float)(DragonUINow() - BornAt);

	if (!bHaveKnot && !(Mode == EMode::Weave && bHaveWeave))
	{
		// No art at all: a hollow diamond still says "working".
		P.Diamond(X + S * 0.5f, Y + S * 0.5f, S * 0.28f, Tint, false, 1.2f);
		return P.EndLayer();
	}

	switch (Mode)
	{
	case EMode::Spin:
	{
		const float Angle = bStatic ? 0.f : FMath::Fmod(T / SpinPeriod, 1.f) * 360.f;
		P.ImgBrush(&KnotBrush, X, Y, S, S, Tint, FVector2D(0.0, 0.0), FVector2D(1.0, 1.0), Angle);
		break;
	}
	case EMode::Weave:
	{
		if (!bHaveWeave)
		{
			// Fallback: a slow breathe of the finished knot (static under Reduce Motion).
			const float A = bStatic ? 1.f : 0.55f + 0.45f * DragonEase::Breathe(DragonUINow(), WeavePeriod);
			P.ImgBrush(&KnotBrush, X, Y, S, S, FDragonUIStyle::WithAlpha(Tint, A), FVector2D(0.0, 0.0), FVector2D(1.0, 1.0));
			break;
		}
		// 0-75 %: the strokes draw (frames crossfaded), 75-90 %: hold the finished knot, 90-100 %:
		// it dims before the next loop draws over it, so the restart never pops.
		const float Ph = bStatic ? 0.8f : FMath::Fmod(T, WeavePeriod) / WeavePeriod;
		float Frame = 0.f;
		float A = 1.f;
		if (Ph < 0.75f) Frame = Ph / 0.75f * (WeaveFrames - 1);
		else Frame = (float)(WeaveFrames - 1);
		if (Ph > 0.9f) A = FMath::Lerp(1.f, 0.25f, DragonEase::InQuad((Ph - 0.9f) / 0.1f));
		const int32 F0 = FMath::Clamp(FMath::FloorToInt(Frame), 0, WeaveFrames - 1);
		const int32 F1 = FMath::Min(F0 + 1, WeaveFrames - 1);
		const float Mix = Frame - F0;
		auto DrawFrame = [&](int32 F, float FA)
		{
			if (FA <= 0.f) return;
			const double U0 = F / (double)WeaveFrames, U1 = (F + 1) / (double)WeaveFrames;
			P.ImgBrush(&WeaveBrush, X, Y, S, S, FDragonUIStyle::WithAlpha(Tint, A * FA), FVector2D(U0, 0.0), FVector2D(U1, 1.0));
		};
		// Each frame contains the strokes of the one before: the older frame stays solid and only
		// the new strokes fade in on top (a plain A/B crossfade would dip in the middle).
		// The finished knot waits faintly under the strokes, so a half-drawn frame reads as the knot
		// being drawn, not as a broken loop (round 1, item 20).
		if (F0 < WeaveFrames - 1) DrawFrame(WeaveFrames - 1, 0.16f);
		DrawFrame(F0, 1.f);
		if (F1 != F0) DrawFrame(F1, Mix);
		break;
	}
	default:
	{
		const float Angle = TurnBase + 60.f * TurnT.Value();
		P.ImgBrush(&KnotBrush, X, Y, S, S, Tint, FVector2D(0.0, 0.0), FVector2D(1.0, 1.0), Angle);
		break;
	}
	}
	return P.EndLayer();
}
