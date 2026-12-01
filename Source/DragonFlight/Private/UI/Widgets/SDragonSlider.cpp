#include "UI/Widgets/SDragonSlider.h"
#include "DragonFlight.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIStyle.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "Input/Events.h"
#include "Input/NavigationReply.h"
#include "Input/Reply.h"

namespace
{
	constexpr float SliderH = 32.f;
	constexpr float NumW = 72.f;       // the value column (fixed: the track never shifts as digits change)
	constexpr float NumGap = 16.f;
	constexpr float HandleR = 7.f;
	constexpr float NumPx = 19.f;      // Numeral at its small end (19-30)
	// The number ends where a choice's value text ends (SDragonChoice: 28 px in from its ► arrow), so
	// every value in a settings column shares one right edge (round 1, item 15).
	constexpr float ValueInset = 28.f;

	struct FTrack
	{
		float X0 = 0.f;
		float X1 = 0.f;
		float Width() const { return FMath::Max(1.f, X1 - X0); }
	};

	FTrack TrackFor(float W)
	{
		FTrack T;
		T.X0 = HandleR + 1.f;
		T.X1 = FMath::Max(T.X0 + 1.f, W - ValueInset - NumW - NumGap - HandleR);
		return T;
	}
}

void SDragonSlider::Construct(const FArguments& InArgs)
{
	Value = InArgs._Value;
	Min = InArgs._Min;
	Max = FMath::Max(InArgs._Max, InArgs._Min + UE_KINDA_SMALL_NUMBER);
	Step = FMath::Max(InArgs._Step, 0.001f);
	FineStep = FMath::Max(InArgs._FineStep, 0.0005f);
	Width = InArgs._Width;
	Format = InArgs._Format;
	OnChanged = InArgs._OnChanged;
	OnCommitted = InArgs._OnCommitted;
	FocusT.Snap(0.f);
}

FVector2D SDragonSlider::ComputeDesiredSize(float LayoutScaleMultiplier) const
{
	return FVector2D(Width, SliderH);
}

int32 SDragonSlider::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	const float W = P.W();
	const float CY = SliderH * 0.5f;
	const FTrack T = TrackFor(W);
	const float V = FMath::Clamp(Value.Get(), Min, Max);
	const float V01 = (V - Min) / (Max - Min);
	const float F = bDragging ? 1.f : FocusT.Value();
	const FLinearColor Bronze = FDragonUIStyle::Color(EDragonColor::Bronze);
	const FLinearColor Frost = FDragonUIStyle::Color(EDragonColor::Frost);
	const FLinearColor Mist = FDragonUIStyle::Color(EDragonColor::Mist);

	// The canvas slider's look: a 2 px hairline track, the filled part Bronze, a diamond handle.
	P.Line(T.X0, CY, T.X1, CY, FLinearColor(1.f, 1.f, 1.f, 0.16f), 2.f);
	const float HX = T.X0 + T.Width() * V01;
	if (HX > T.X0) P.Line(T.X0, CY, HX, CY, Bronze, 2.f);
	P.Diamond(HX, CY, HandleR, FMath::Lerp(Bronze, Frost, F), true);

	const FText Shown = Format.IsBound() ? Format.Execute(V) : FText::FromString(FString::Printf(TEXT("%d %%"), FMath::RoundToInt(V01 * 100.f)));
	const FString S = Shown.ToString();
	// Fixed digit cells: dragging never makes the number shimmy (SYS_UI §1.4).
	P.Digits(S, W - ValueInset, CY - NumPx * 0.62f, EDragonType::Numeral, FMath::Lerp(Mist, Frost, F), 1.f, NumPx);
	return P.EndLayer();
}

void SDragonSlider::SetFromLocalX(const FGeometry& G, float LocalX)
{
	const FTrack T = TrackFor((float)G.GetLocalSize().X);
	const float V01 = FMath::Clamp((LocalX - T.X0) / T.Width(), 0.f, 1.f);
	const float Old = FMath::Clamp(Value.Get(), Min, Max);
	const float NewV = Min + V01 * (Max - Min);
	if (FMath::IsNearlyEqual(Old, NewV)) return;
	// A tick each time the drag crosses a 5 % notch: felt, never a buzz.
	const int32 OldNotch = FMath::FloorToInt((Old - Min) / (Max - Min) * 20.f);
	const int32 NewNotch = FMath::FloorToInt(V01 * 20.f);
	if (!Value.IsBound()) Value.Set(NewV);
	if (OldNotch != NewNotch) DragonWidgets::Sound(EUiSfx::Step);
	OnChanged.ExecuteIfBound(NewV);
}

void SDragonSlider::Nudge(int32 Dir)
{
	const float Range = Max - Min;
	const float StepV = (DragonWidgets::IsFineModifierDown() ? FineStep : Step) * Range;
	const float Old = FMath::Clamp(Value.Get(), Min, Max);
	// Snap to the step grid so repeated presses land on round values (55 %, not 54.999 %).
	float NewV = FMath::Clamp(Old + Dir * StepV, Min, Max);
	NewV = FMath::Clamp(Min + FMath::RoundToFloat((NewV - Min) / StepV) * StepV, Min, Max);
	if (FMath::IsNearlyEqual(NewV, Old, Range * 1e-4f)) return;
	if (!Value.IsBound()) Value.Set(NewV);
	DragonWidgets::Sound(EUiSfx::Step);
	OnChanged.ExecuteIfBound(NewV);
	// A key step is a finished change: persist it at once.
	OnCommitted.ExecuteIfBound(NewV);
	DragonWidgets::Animate(*this, 0.05f);
}

FNavigationReply SDragonSlider::OnNavigation(const FGeometry& MyGeometry, const FNavigationEvent& InNavigationEvent)
{
	const EUINavigation Nav = InNavigationEvent.GetNavigationType();
	if (Nav == EUINavigation::Left || Nav == EUINavigation::Right)
	{
		Nudge(Nav == EUINavigation::Left ? -1 : 1);
		return FNavigationReply::Stop();
	}
	return SLeafWidget::OnNavigation(MyGeometry, InNavigationEvent);
}

FReply SDragonSlider::OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	if (MouseEvent.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();
	bDragging = true;
	// Click-to-jump: the handle comes to the pointer, then follows it.
	SetFromLocalX(MyGeometry, (float)MyGeometry.AbsoluteToLocal(MouseEvent.GetScreenSpacePosition()).X);
	return FReply::Handled().CaptureMouse(SharedThis(this)).SetUserFocus(SharedThis(this), EFocusCause::Mouse);
}

FReply SDragonSlider::OnMouseButtonUp(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	if (MouseEvent.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();
	// A drag that focus already ended (and committed) still holds the capture: give it back.
	if (!bDragging) return HasMouseCapture() ? FReply::Handled().ReleaseMouseCapture() : FReply::Unhandled();
	bDragging = false;
	// Save once, when the drag ends, not on every move.
	OnCommitted.ExecuteIfBound(FMath::Clamp(Value.Get(), Min, Max));
	DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Micro));
	return FReply::Handled().ReleaseMouseCapture();
}

FReply SDragonSlider::OnMouseMove(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	if (!bDragging || !HasMouseCapture()) return FReply::Unhandled();
	SetFromLocalX(MyGeometry, (float)MyGeometry.AbsoluteToLocal(MouseEvent.GetScreenSpacePosition()).X);
	Invalidate(EInvalidateWidgetReason::Paint);
	return FReply::Handled();
}

void SDragonSlider::OnMouseEnter(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	SLeafWidget::OnMouseEnter(MyGeometry, MouseEvent);
	DragonWidgets::HoverFocus(SharedThis(this));
}

FReply SDragonSlider::OnFocusReceived(const FGeometry& MyGeometry, const FFocusEvent& InFocusEvent)
{
	FocusT.Play(FDragonUIStyle::Motion(EDragonMotion::Micro), false);
	DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Micro));
	DragonWidgets::FocusSound(InFocusEvent);
	return FReply::Handled();
}

void SDragonSlider::OnFocusLost(const FFocusEvent& InFocusEvent)
{
	FocusT.Reverse(FDragonUIStyle::Motion(EDragonMotion::Micro), false);
	DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Micro));
	if (bDragging)
	{
		// Focus pulled away mid-drag (a modal): treat it as the release so the value is saved.
		bDragging = false;
		OnCommitted.ExecuteIfBound(FMath::Clamp(Value.Get(), Min, Max));
	}
	// The button may still be down (Up pressed mid-drag): the next click must reach its own target.
	DragonWidgets::DropMouseCapture(*this);
}
