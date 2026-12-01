#include "UI/Widgets/SDragonPanel.h"
#include "DragonFlight.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIAssets.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUIStyle.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"

namespace
{
	constexpr float TitleToRule = 42.f;   // H2 28 px at 1.15, plus air
	constexpr float RuleToContent = 22.f;
	constexpr float KnotLead = 0.06f;
}

// --- SDragonPanel ---------------------------------------------------------------------------------

void SDragonPanel::Construct(const FArguments& InArgs)
{
	Alpha = InArgs._Alpha;
	bCorners = InArgs._bCorners;
	bFrame = InArgs._bFrame;
	bShadow = InArgs._bShadow;
	Fill = InArgs._Fill;
	Title = InArgs._Title;
	Pad = InArgs._Padding;
	BornAt = DragonUINow();
	bTitle = Title.IsSet() && (Title.IsBound() || !Title.Get().IsEmpty());

	FMargin SlotPad = Pad;
	if (bTitle) SlotPad.Top += TitleToRule + RuleToContent;
	ChildSlot
	.Padding(SlotPad)
	[
		InArgs._Content.Widget
	];
	// The title rule ink-draws once, when the panel appears.
	if (bTitle) DragonWidgets::Animate(*this, KnotLead + FDragonUIStyle::Motion(EDragonMotion::InkDraw));
}

int32 SDragonPanel::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	const float W = P.W(), H = P.H();
	const float A = FMath::Clamp(Alpha.Get(1.f), 0.f, 1.f);

	if (bShadow)
	{
		// The hero lifts off what is under it: a soft black shadow, a little lower than the panel.
		P.SoftRect(0.f, 6.f, W, H, 24.f, FLinearColor(0.f, 0.f, 0.f, 0.5f * A));
	}
	if (Fill.IsSet())
	{
		// An opaque hero fill: the tone, its own 4 % top lift, then the same edge/corner furniture.
		FLinearColor F = Fill.GetValue();
		F.A *= A;
		P.Rect(0.f, 0.f, W, H, F);
		P.RectV(0.f, 0.f, W, FMath::Min(H * 0.35f, 64.f), FLinearColor(1.f, 1.f, 1.f, 0.04f * A), FLinearColor(1.f, 1.f, 1.f, 0.f));
	}
	if (bFrame)
	{
		// Glass + top/bottom hairlines (+ corners on a hero). Over an opaque fill the glass is skipped
		// and only the edges and corners are drawn.
		if (!Fill.IsSet()) P.Panel(0.f, 0.f, W, H, A, bCorners);
		else
		{
			const FLinearColor Edge = FDragonUIStyle::Color(EDragonColor::Bronze, 0.35f * A);
			P.Line(0.f, 0.5f, W, 0.5f, Edge);
			P.Line(0.f, H - 0.5f, W, H - 0.5f, Edge);
			if (bCorners) P.Corners(0.f, 0.f, W, H, 32.f, FDragonUIStyle::Color(EDragonColor::Bronze, 0.85f * A));
		}
	}
	else if (!Fill.IsSet())
	{
		// Nested: glass and its lift only (one frame per surface).
		P.Rect(0.f, 0.f, W, H, FDragonUIStyle::Color(EDragonColor::Glass, A));
		P.RectV(0.f, 0.f, W, FMath::Min(H * 0.3f, 48.f), FLinearColor(1.f, 1.f, 1.f, 0.03f * A), FLinearColor(1.f, 1.f, 1.f, 0.f));
	}

	if (bTitle)
	{
		P.NextLayer();
		const FString T = Title.Get().ToString();
		P.Txt(T, Pad.Left, Pad.Top, EDragonType::H2, FDragonUIStyle::Color(EDragonColor::Frost, A), 0.f, EDragonTextFx::Shadow);
		// A hairline under the title growing out of its diamond (knot leads 60 ms; Reduce Motion fades).
		const float Since = (float)(DragonUINow() - BornAt);
		const bool bReduced = FDragonUIStyle::IsReducedMotion();
		const float KnotA = bReduced ? FMath::Clamp(Since / 0.12f, 0.f, 1.f) : DragonEase::Out(Since / 0.12f);
		const float Draw = bReduced ? 1.f : DragonEase::Out((Since - KnotLead) / FMath::Max(FDragonUIStyle::Motion(EDragonMotion::InkDraw), 0.01f));
		const float RY = Pad.Top + TitleToRule;
		const float X0 = Pad.Left + 3.f;
		const float X1 = W - Pad.Right;
		if (Draw > 0.f) P.Line(X0 + 5.f, RY, X0 + 5.f + (X1 - X0 - 5.f) * Draw, RY, FDragonUIStyle::Color(EDragonColor::BronzeDim, A * KnotA));
		P.Diamond(X0, RY, 3.f, FDragonUIStyle::Color(EDragonColor::Bronze, A * KnotA), true);
	}
	const int32 Painted = P.EndLayer();
	return FMath::Max(Painted, SCompoundWidget::OnPaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, Painted + 1, InWidgetStyle, bParentEnabled));
}

// --- SDragonLeaf ----------------------------------------------------------------------------------

void SDragonLeaf::Construct(const FArguments& InArgs)
{
	// The deckle mask is optional art: copy it once (a pointer into the asset map could move).
	const UObject* Ctx = (GEngine && GEngine->GameViewport) ? static_cast<const UObject*>(GEngine->GameViewport) : nullptr;
	if (UDragonUIAssets* A = UDragonUIAssets::Get(Ctx))
	{
		if (const FSlateBrush* B = A->LooseBrush(TEXT("InkEdge.png")))
		{
			EdgeBrush = *B;
			bHaveEdge = EdgeBrush.GetResourceObject() != nullptr;
		}
	}
	ChildSlot
	.Padding(InArgs._Padding)
	[
		InArgs._Content.Widget
	];
}

int32 SDragonLeaf::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	const float W = P.W(), H = P.H();

	// A soft 32 px shadow lifts the page off the glass (round 1, item 19).
	P.SoftRect(0.f, 10.f, W, H, 32.f, FLinearColor(0.f, 0.f, 0.f, 0.45f));

	// The page at 0.94 brightness: full Vellum glared against the Hall's dark (round 2, item 12).
	FLinearColor Vellum = FDragonUIStyle::Color(EDragonColor::Vellum);
	Vellum.R *= 0.94f; Vellum.G *= 0.94f; Vellum.B *= 0.94f;
	const FLinearColor Shade = FDragonUIStyle::Color(EDragonColor::VellumShade);
	if (bHaveEdge)
	{
		P.Rect(0.f, 0.f, W, H, Vellum);
		// The deckle: a mask painted over the page edge in the shade colour.
		P.ImgBrush(&EdgeBrush, 0.f, 0.f, W, H, Shade);
	}
	else
	{
		// No mask: a procedural deckle. The page is a star-shaped polygon whose edge wanders a few
		// pixels (fixed noise, so it never shimmers), over a shade rim that wanders differently; a
		// pure rectangle with an inner vignette read as a lit panel, not vellum.
		auto Outline = [W, H](float Inset, float Amp, uint32 Seed, TArray<FVector2D>& Out)
		{
			Out.Reset();
			Out.Add(FVector2D(W * 0.5f, H * 0.5f));   // the fan centre
			// Smooth value noise (hash at every 4th point, eased between), so the edge wanders like a
			// torn skin rather than zig-zagging like a perforation.
			const float Step = 6.f;
			auto Hash = [Seed](int32 i) { const uint32 h = (uint32)i * 2654435761u ^ Seed; return ((h >> 8) & 0xFFFF) / 65535.f * 2.f - 1.f; };
			auto J = [Hash](int32 i)
			{
				const int32 C = i >> 2;
				const float T = (i & 3) / 4.f;
				const float E = T * T * (3.f - 2.f * T);
				return FMath::Lerp(Hash(C), Hash(C + 1), E) * 0.8f + Hash(i * 7 + 3) * 0.2f;
			};
			int32 k = 0;
			auto Edge = [&](FVector2D A, FVector2D B, FVector2D N)
			{
				const int32 Segs = FMath::Max(1, FMath::RoundToInt((float)(B - A).Size() / Step));
				for (int32 s = 0; s < Segs; ++s)
				{
					const float T = s / (float)Segs;
					Out.Add(FMath::Lerp(A, B, (double)T) + N * (double)(Inset + Amp * (0.5f + 0.5f * J(k++))));
				}
			};
			const double DW = W, DH = H;
			Edge(FVector2D(0.0, 0.0), FVector2D(DW, 0.0), FVector2D(0.0, 1.0));
			Edge(FVector2D(DW, 0.0), FVector2D(DW, DH), FVector2D(-1.0, 0.0));
			Edge(FVector2D(DW, DH), FVector2D(0.0, DH), FVector2D(0.0, -1.0));
			Edge(FVector2D(0.0, DH), FVector2D(0.0, 0.0), FVector2D(1.0, 0.0));
			const FVector2D First = Out[1];   // (a copy: adding an element of the array to itself asserts)
			Out.Add(First);                   // close the fan
		};
		// Round 2 (item 12): a 4 px deckle over a 2 px VellumShade rim (the 3 px edge read as a 1 px
		// jag), an inner VellumShade vignette 36 px deep at 0.5, and a faint grain, so the page reads
		// as a skin and not a flat slab.
		TArray<FVector2D> Pts;
		Outline(0.f, 4.f, 0x9E37u, Pts);
		P.Poly(Pts, FDragonUIStyle::WithAlpha(Shade, 0.95f));
		Outline(2.f, 4.f, 0x51EDu, Pts);
		P.Poly(Pts, Vellum);
		// The page darkens toward its edges like handled vellum, a little more at the gutter (left).
		const FLinearColor Clear = FDragonUIStyle::WithAlpha(Shade, 0.f);
		const FLinearColor Edge = FDragonUIStyle::WithAlpha(Shade, 0.5f);
		const float E = FMath::Min(36.f, FMath::Min(W, H) * 0.12f);
		P.RectV(4.f, 4.f, W - 8.f, E, Edge, Clear);
		P.RectV(4.f, H - 4.f - E, W - 8.f, E, Clear, Edge);
		P.RectH(4.f, 4.f, E * 1.3f, H - 8.f, Edge, Clear);
		P.RectH(W - 4.f - E, 4.f, E, H - 8.f, Clear, Edge);
		// Grain (~3 %): fixed fibres along the skin and a few soft blotches; seeded, so it never shimmers.
		const FLinearColor Fibre = FDragonUIStyle::Color(EDragonColor::InkFaded, 0.03f);
		auto Hash01 = [](uint32 i) { i = i * 2654435761u ^ 0x5BD1E995u; i ^= i >> 15; i *= 2246822519u; i ^= i >> 13; return (i & 0xFFFF) / 65535.f; };
		for (uint32 f = 0; f < 90; ++f)
		{
			const float FY = 8.f + Hash01(f * 3u) * (H - 16.f);
			const float FL = 40.f + Hash01(f * 3u + 1u) * 220.f;
			const float FX = 8.f + Hash01(f * 3u + 2u) * FMath::Max(1.f, W - 16.f - FL);
			P.Rect(FX, FY, FL, 1.f, FDragonUIStyle::WithAlpha(Fibre, 0.5f + Hash01(f * 7u + 5u)));
		}
		for (uint32 b = 0; b < 9; ++b)
		{
			const float BX = W * (0.1f + 0.8f * Hash01(b * 11u + 101u)), BY = H * (0.1f + 0.8f * Hash01(b * 11u + 103u));
			const float R = 60.f + 120.f * Hash01(b * 11u + 107u);
			P.SoftEllipse(BX, BY, R * 1.4f, R, FDragonUIStyle::Color(EDragonColor::VellumShade, 0.18f));
		}
	}
	const int32 Painted = P.EndLayer();
	return FMath::Max(Painted, SCompoundWidget::OnPaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, Painted + 1, InWidgetStyle, bParentEnabled));
}
