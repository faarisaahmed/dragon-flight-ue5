#include "UI/Widgets/SDragonRule.h"
#include "DragonFlight.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIAssets.h"
#include "UI/Widgets/DragonWidgetCommon.h"

namespace
{
	constexpr float KnotLead = 0.06f;    // the knot appears 60 ms before the lines start to draw
	constexpr float KnotFrac = 0.07f;    // the knot's share of Rule.png's width
	constexpr float HairlineH = 8.f;
	// RopeEdge.png's rope runs along its top edge between v 31 and 61 (of 1024); the strip is cut from
	// u 0.1-0.9 (clear of the rounded corners) so the twist reads at about 13 px tall.
	constexpr float RopeV0 = 28.f / 1024.f, RopeV1 = 64.f / 1024.f, RopeU0 = 0.1f, RopeU1 = 0.9f;
	constexpr float RopeH = 12.f;   // round 2, item 17 (was 16)
}

void SDragonRule::Construct(const FArguments& InArgs)
{
	Width = InArgs._Width;
	Color = InArgs._Color;
	bHairline = InArgs._bHairline;
	bCentredKnot = InArgs._bCentredKnot;
	bRope = InArgs._bRope;
	if (InArgs._bDrawOnConstruct) Play(InArgs._Delay);
	else SetDrawn(0.f);
}

void SDragonRule::Play(float Delay)
{
	StartAt = DragonUINow() + FMath::Max(0.f, Delay);
	DrawT.Snap(0.f);
	DragonWidgets::Animate(*this, Delay + KnotLead + FDragonUIStyle::Motion(EDragonMotion::InkDraw));
}

void SDragonRule::SetDrawn(float Draw01)
{
	StartAt = -1.0;
	DrawT.Snap(FMath::Clamp(Draw01, 0.f, 1.f));
	Invalidate(EInvalidateWidgetReason::Paint);
}

FVector2D SDragonRule::ComputeDesiredSize(float LayoutScaleMultiplier) const
{
	if (bRope) return FVector2D(Width, RopeH);
	return FVector2D(Width, bHairline ? HairlineH : FMath::Max(Width / 16.f, 4.f));
}

int32 SDragonRule::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	const float W = FMath::Min(Width, P.W());
	// A left-knot rule hangs from the left edge (under its heading or text column); only a centred
	// knot centres. Centring both left the Journey dividers floating mid-column (round 1, item 7).
	const float X0 = bCentredKnot ? (P.W() - W) * 0.5f : 0.f;

	// Where the draw is: the knot leads, the lines follow over InkDraw (Reduce Motion: a crossfade).
	float Draw = DrawT.To;
	float A = Draw > 0.f ? 1.f : 0.f;
	if (StartAt >= 0.0)
	{
		const float T = (float)(DragonUINow() - StartAt);
		if (T <= 0.f) return LayerId;
		if (FDragonUIStyle::IsReducedMotion())
		{
			Draw = 1.f;
			A = FMath::Clamp(T / 0.12f, 0.f, 1.f);
		}
		else
		{
			A = DragonEase::Out(T / 0.12f);
			Draw = DragonEase::Out((T - KnotLead) / FMath::Max(FDragonUIStyle::Motion(EDragonMotion::InkDraw), 0.01f));
		}
	}
	if (A <= 0.f) return LayerId;
	const FLinearColor C = FDragonUIStyle::Color(Color, A);

	if (bRope)
	{
		// Drawn out from the centre like the knot rule, as ONE strip whose ends taper into the dark by
		// vertex alpha over the last sixth: 48 abutting slices with their own alpha showed a seam every
		// 32 px, a barber pole at full Rope contrast (round 2, item 17). Rope @ 0.8, 12 px.
		const float Half = W * 0.5f * Draw;
		const float CX = X0 + W * 0.5f;
		const float H = RopeH;
		const float Y = (P.H() - H) * 0.5f;
		const float L = CX - Half, R = CX + Half;
		const float U0 = FMath::Lerp(RopeU0, RopeU1, (L - X0) / FMath::Max(W, 1.f));
		const float U1 = FMath::Lerp(RopeU0, RopeU1, (R - X0) / FMath::Max(W, 1.f));
		// The fades belong to the full rope's ends: while it draws out, its ends are still opaque.
		const float Fade = W / 6.f;
		const float FadeIn = FMath::Max(0.f, Fade - (L - X0));
		P.ImgFadeH(EDragonTex::RopeEdge, L, Y, R - L, H, FDragonUIStyle::WithAlpha(C, 0.8f), FVector2D(U0, RopeV0), FVector2D(U1, RopeV1), FadeIn, FadeIn);
		return P.EndLayer();
	}

	if (bHairline)
	{
		// A 1 px bronze line growing out of a 3 px diamond, at 0.6 so it reads on smoked glass (the
		// BronzeDim token at 0.45 all but vanished next to the H1s).
		const float CY = P.H() * 0.5f;
		const FLinearColor Line = FDragonUIStyle::Color(EDragonColor::Bronze, 0.6f * A);
		if (bCentredKnot)
		{
			const float CX = X0 + W * 0.5f;
			const float Half = W * 0.5f * Draw;
			if (Half > 4.f)
			{
				P.Line(CX - Half, CY, CX - 4.f, CY, Line);
				P.Line(CX + 4.f, CY, CX + Half, CY, Line);
			}
			P.Diamond(CX, CY, 3.f, C, true);
		}
		else
		{
			const float KX = X0 + 3.f;
			if (Draw > 0.f) P.Line(KX + 4.f, CY, KX + 4.f + (W - 7.f) * Draw, CY, Line);
			P.Diamond(KX, CY, 3.f, C, true);
		}
		return P.EndLayer();
	}

	const float H = W / 16.f;
	const float Y = (P.H() - H) * 0.5f;
	if (bCentredKnot)
	{
		P.RuleInk(X0 + W * 0.5f, Y, W, Draw, C);
	}
	else
	{
		// Knot at the left: Rule.png from just before its knot to its right end, drawn left to right.
		constexpr float U0 = 0.5f - KnotFrac * 0.5f;
		constexpr float Span = 1.f - U0;
		const float Shown = FMath::Max(KnotFrac / Span, FMath::Clamp(Draw, 0.f, 1.f));
		P.Img(EDragonTex::Rule, X0, Y, W * Shown, H, C, FVector2D(U0, 0.0), FVector2D(U0 + Span * Shown, 1.0));
	}
	return P.EndLayer();
}
