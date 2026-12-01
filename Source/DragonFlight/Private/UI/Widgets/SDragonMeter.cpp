#include "UI/Widgets/SDragonMeter.h"
#include "DragonFlight.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIStyle.h"
#include "UI/Widgets/DragonWidgetCommon.h"

namespace
{
	constexpr float MeterH = 22.f;
	constexpr float LabelGap = 12.f;
	constexpr float CellW = 10.f;
	constexpr float CellH = 4.f;
	constexpr float CellGap = 3.f;
	constexpr float BarH = 4.f;
	// Exponential approach: about 95 % of a change in Panel (280 ms).
	constexpr float EaseTau = 0.093f;
}

void SDragonMeter::Construct(const FArguments& InArgs)
{
	Label = InArgs._Label;
	Value = InArgs._Value;
	Ghost = InArgs._Ghost;
	Segments = FMath::Max(0, InArgs._Segments);
	Width = InArgs._Width;
	LabelW = FMath::Max(0.f, InArgs._LabelW);
	Color = InArgs._Color;
	Shown = -1.f;
}

FVector2D SDragonMeter::ComputeDesiredSize(float LayoutScaleMultiplier) const
{
	const float LW = (float)DragonWidgets::Measure(Label.Get().ToString(), EDragonType::Small).X;
	const float Body = Segments > 0 ? Segments * (CellW + CellGap) - CellGap : Width;
	const float Col = LW > 0.f ? FMath::Max(LW + LabelGap, LabelW) : 0.f;
	return FVector2D(Col + Body, MeterH);
}

void SDragonMeter::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	SLeafWidget::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);
	const float Target = FMath::Clamp(Value.Get(0.f), 0.f, 1.f);
	if (Shown < 0.f || FDragonUIStyle::IsReducedMotion())
	{
		if (Shown != Target) Invalidate(EInvalidateWidgetReason::Paint);
		Shown = Target;
		return;
	}
	if (FMath::IsNearlyEqual(Shown, Target, 0.0005f))
	{
		Shown = Target;
		return;
	}
	Shown += (Target - Shown) * (1.f - FMath::Exp(-InDeltaTime / EaseTau));
	Invalidate(EInvalidateWidgetReason::Paint);
}

int32 SDragonMeter::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	const float CY = MeterH * 0.5f;
	const float V = FMath::Clamp(Shown < 0.f ? Value.Get(0.f) : Shown, 0.f, 1.f);
	const FLinearColor C = FDragonUIStyle::Color(Color);
	const FLinearColor Faint = FDragonUIStyle::Color(EDragonColor::Faint);

	float X = 0.f;
	const FString L = Label.Get().ToString();
	if (!L.IsEmpty())
	{
		const FVector2D LS = P.Measure(L, EDragonType::Small);
		P.Txt(L, 0.f, CY - (float)LS.Y * 0.5f, EDragonType::Small, FDragonUIStyle::Color(EDragonColor::Mist), 0.f, EDragonTextFx::None);
		// A fixed column when asked (a grid of meters), never narrower than the label itself.
		X = FMath::Max((float)LS.X + LabelGap, LabelW);
	}

	if (Segments > 0)
	{
		// "▮▮▮▮▮▯▯": filled cells in the colour, the cell in progress partly filled, the rest hairline boxes.
		const float Filled = V * Segments;
		const float Y = CY - CellH * 0.5f;
		for (int32 i = 0; i < Segments; ++i)
		{
			const float CX = X + i * (CellW + CellGap);
			const float Fill = FMath::Clamp(Filled - i, 0.f, 1.f);
			if (Fill < 1.f)
			{
				P.Line(CX, Y + 0.5f, CX + CellW, Y + 0.5f, Faint);
				P.Line(CX, Y + CellH - 0.5f, CX + CellW, Y + CellH - 0.5f, Faint);
				P.Line(CX + 0.5f, Y, CX + 0.5f, Y + CellH, Faint);
				P.Line(CX + CellW - 0.5f, Y, CX + CellW - 0.5f, Y + CellH, Faint);
			}
			if (Fill > 0.f) P.Rect(CX, Y, CellW * Fill, CellH, C);
		}
		return P.EndLayer();
	}

	// Bar: a dark track, the ghost (what was just lost) in Madder, the value on top.
	const float Y = CY - BarH * 0.5f;
	const float BW = FMath::Max(0.f, FMath::Min(Width, P.W() - X));
	P.Rect(X, Y, BW, BarH, FLinearColor(1.f, 1.f, 1.f, 0.08f));
	const float G = Ghost.Get(-1.f);
	if (G > V) P.Rect(X + BW * V, Y, BW * (FMath::Min(G, 1.f) - V), BarH, FDragonUIStyle::Color(EDragonColor::Madder, 0.5f));
	if (V > 0.f) P.Rect(X, Y, BW * V, BarH, C);
	return P.EndLayer();
}
