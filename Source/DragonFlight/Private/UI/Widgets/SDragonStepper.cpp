#include "UI/Widgets/SDragonStepper.h"
#include "DragonFlight.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIStyle.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "Input/Events.h"
#include "Input/Reply.h"

namespace
{
	constexpr float StepperH = 40.f;
	constexpr float RingR = 13.f;
	constexpr float LabelGap = 10.f;
	constexpr float ConnPad = 16.f;     // air between a label and the hairline that follows it
	constexpr float ConnMin = 40.f;
	constexpr float ConnMax = 140.f;

	struct FStepLayout
	{
		TArray<float, TInlineAllocator<6>> X;       // left edge of each ring
		TArray<float, TInlineAllocator<6>> LabelW;
		float Conn = ConnMin;
	};

	void LayoutSteps(const TArray<FText>& Steps, float W, FStepLayout& L)
	{
		const int32 N = Steps.Num();
		L.X.SetNum(N);
		L.LabelW.SetNum(N);
		float Segs = 0.f;
		for (int32 i = 0; i < N; ++i)
		{
			// Labels are Small (15 px): later steps are Faint, which needs 15 px or more (SYS_UI §1.3).
			L.LabelW[i] = (float)DragonWidgets::Measure(Steps[i].ToString(), EDragonType::Small).X;
			Segs += RingR * 2.f + LabelGap + L.LabelW[i];
		}
		const int32 Joints = FMath::Max(1, N - 1);
		L.Conn = N > 1 ? FMath::Clamp((W - Segs - Joints * ConnPad * 2.f) / Joints, ConnMin, ConnMax) : 0.f;
		const float Total = Segs + (N > 1 ? Joints * (ConnPad * 2.f + L.Conn) : 0.f);
		float X = FMath::Max(0.f, (W - Total) * 0.5f);
		for (int32 i = 0; i < N; ++i)
		{
			L.X[i] = X;
			X += RingR * 2.f + LabelGap + L.LabelW[i] + ConnPad * 2.f + L.Conn;
		}
	}
}

void SDragonStepper::Construct(const FArguments& InArgs)
{
	Steps = InArgs._Steps;
	Current = InArgs._Current;
	OnStepClicked = InArgs._OnStepClicked;
	LastCurrent = Current.Get();
	DrawT.Snap(1.f);
}

FVector2D SDragonStepper::ComputeDesiredSize(float LayoutScaleMultiplier) const
{
	float Wd = 0.f;
	for (const FText& S : Steps) Wd += RingR * 2.f + LabelGap + (float)DragonWidgets::Measure(S.ToString(), EDragonType::Small).X;
	if (Steps.Num() > 1) Wd += (Steps.Num() - 1) * (ConnPad * 2.f + ConnMin);
	return FVector2D(Wd, StepperH);
}

void SDragonStepper::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	SLeafWidget::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);
	const int32 Cur = Current.Get();
	if (Cur == LastCurrent) return;
	// Forward: the hairline into the new step ink-draws. Backward: it is simply undrawn.
	if (Cur > LastCurrent)
	{
		DrawT.Snap(0.f);
		DrawT.Play(FDragonUIStyle::Motion(EDragonMotion::InkDraw));
		DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::InkDraw));
	}
	else
	{
		DrawT.Snap(1.f);
		Invalidate(EInvalidateWidgetReason::Paint);
	}
	LastCurrent = Cur;
}

int32 SDragonStepper::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	const int32 N = Steps.Num();
	if (N == 0) return LayerId;
	FStepLayout L;
	LayoutSteps(Steps, P.W(), L);
	const int32 Cur = FMath::Clamp(Current.Get(), 0, N - 1);
	const float CY = StepperH * 0.5f;
	const FLinearColor Frost = FDragonUIStyle::Color(EDragonColor::Frost);
	const FLinearColor Mist = FDragonUIStyle::Color(EDragonColor::Mist);
	const FLinearColor Faint = FDragonUIStyle::Color(EDragonColor::Faint);
	const FLinearColor Bronze = FDragonUIStyle::Color(EDragonColor::Bronze);
	const FLinearColor Dim = FDragonUIStyle::Color(EDragonColor::BronzeDim, 0.6f);

	StepRects.SetNum(N);
	for (int32 i = 0; i < N; ++i)
	{
		const float RX = L.X[i] + RingR;
		const bool bDone = i < Cur, bNow = i == Cur;
		StepRects[i] = FSlateRect(L.X[i] - 4.f, 0.f, L.X[i] + RingR * 2.f + LabelGap + L.LabelW[i] + 4.f, StepperH);

		// Ring: Bronze for the current and done steps, Faint ahead.
		P.Ring(RX, CY, RingR, bDone || bNow ? Bronze : Faint, bNow ? 1.6f : 1.2f);
		if (bDone)
		{
			P.Diamond(RX, CY, 4.5f, Bronze, true);
		}
		else
		{
			const FString Num = FString::FromInt(i + 1);
			const FVector2D NS = P.Measure(Num, EDragonType::Eyebrow);
			P.Txt(Num, RX + 0.5f, CY - (float)NS.Y * 0.5f, EDragonType::Eyebrow, bNow ? Frost : FDragonUIStyle::WithAlpha(Mist, 0.8f), 0.5f, EDragonTextFx::None);
		}
		const FString Label = Steps[i].ToString();
		const FVector2D LS = P.Measure(Label, EDragonType::Small);
		P.Txt(Label, L.X[i] + RingR * 2.f + LabelGap, CY - (float)LS.Y * 0.5f, EDragonType::Small, bNow ? Frost : (bDone ? Mist : Faint), 0.f, EDragonTextFx::None);

		if (i + 1 < N)
		{
			// The joint to the next step: a dim hairline, inked Bronze once this step is done.
			const float A0 = L.X[i] + RingR * 2.f + LabelGap + L.LabelW[i] + ConnPad;
			const float A1 = L.X[i + 1] - ConnPad;
			P.Line(A0, CY, A1, CY, Dim);
			// Reduce Motion: the newest joint fades in whole instead of drawing.
			float Ink = 0.f, InkA = 1.f;
			if (i < Cur - 1) Ink = 1.f;
			else if (i == Cur - 1)
			{
				const bool bReduced = FDragonUIStyle::IsReducedMotion();
				Ink = bReduced ? 1.f : DrawT.Value();
				InkA = bReduced ? DrawT.Value() : 1.f;
			}
			if (Ink > 0.f) P.Line(A0, CY, A0 + (A1 - A0) * Ink, CY, FDragonUIStyle::WithAlpha(Bronze, InkA));
		}
	}
	return P.EndLayer();
}

FReply SDragonStepper::OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	if (MouseEvent.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();
	const FVector2D L = MyGeometry.AbsoluteToLocal(MouseEvent.GetScreenSpacePosition());
	const int32 Cur = Current.Get();
	for (int32 i = 0; i < StepRects.Num(); ++i)
	{
		if (!StepRects[i].ContainsPoint(FVector2f((float)L.X, (float)L.Y))) continue;
		// Only finished steps can be revisited; the rest refuse quietly.
		if (i < Cur) OnStepClicked.ExecuteIfBound(i);
		else if (i > Cur) DragonWidgets::Sound(EUiSfx::Deny);
		return FReply::Handled();
	}
	return FReply::Unhandled();
}
