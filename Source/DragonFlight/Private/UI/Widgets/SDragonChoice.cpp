#include "UI/Widgets/SDragonChoice.h"
#include "DragonFlight.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIStyle.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "Input/Events.h"
#include "Input/NavigationReply.h"
#include "Input/Reply.h"

namespace
{
	constexpr float TotalH = 44.f;
	constexpr float ArrowZone = 36.f;   // click target of each arrow
	constexpr float SlidePx = 12.f;     // SYS_UI §1.5 Panel: crossfade + 12 px slide
	constexpr int32 MaxDots = 12;       // beyond this the dots become a position bar
}

void SDragonChoice::Construct(const FArguments& InArgs)
{
	Options = InArgs._Options;
	Selected = InArgs._Selected;
	Width = InArgs._Width;
	OnChanged = InArgs._OnChanged;
	SwapT.Snap(1.f);
	FocusT.Snap(0.f);
}

void SDragonChoice::SetOptions(const TArray<FText>& InOptions)
{
	Options = InOptions;
	Previous = -1;
	SwapT.Snap(1.f);
	Invalidate(EInvalidateWidgetReason::Layout);
}

bool SDragonChoice::Step(int32 Dir)
{
	const int32 N = Options.Num();
	if (N == 0 || Dir == 0) return false;
	const int32 Cur = FMath::Clamp(Selected.Get(), 0, N - 1);
	const int32 Next = Cur + (Dir > 0 ? 1 : -1);
	// No wrapping: the end is a wall, and the dimmed arrow already says so.
	if (Next < 0 || Next >= N) return false;
	Previous = Cur;
	Direction = Dir > 0 ? 1 : -1;
	SwapT.Snap(0.f);
	SwapT.Play(FDragonUIStyle::Motion(EDragonMotion::Panel));
	DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Panel));
	// An unbound value is ours to keep; a bound one is the owner's (it updates in OnChanged).
	if (!Selected.IsBound()) Selected.Set(Next);
	DragonWidgets::Sound(EUiSfx::Step);
	OnChanged.ExecuteIfBound(Next);
	return true;
}

FVector2D SDragonChoice::ComputeDesiredSize(float LayoutScaleMultiplier) const
{
	return FVector2D(Width, TotalH);
}

int32 SDragonChoice::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	const float W = P.W();
	const int32 N = Options.Num();
	if (N == 0) return LayerId;
	const int32 Sel = FMath::Clamp(Selected.Get(), 0, N - 1);
	const float F = FocusT.Value();
	const bool bReduced = FDragonUIStyle::IsReducedMotion();
	const FLinearColor Mist = FDragonUIStyle::Color(EDragonColor::Mist);
	const FLinearColor Frost = FDragonUIStyle::Color(EDragonColor::Frost);
	const FLinearColor Bronze = FDragonUIStyle::Color(EDragonColor::Bronze);
	const FLinearColor Faint = FDragonUIStyle::Color(EDragonColor::Faint);
	// The value centres on the whole widget: the 52 px settings row centres the 44 px widget, so a
	// centre at 15 (the old value-row half) sat the value 7 px above its label (round 2, item 6).
	const float CY = TotalH * 0.5f;

	// "◄ value ►" set flush RIGHT, so every value in a settings column ends on one edge (choices,
	// sliders and switches; round 1, item 15): ► at the right edge, the value right-aligned before it,
	// ◄ just before the value's first letter (it follows the value's width as it changes).
	const float S = SwapT.Value();
	const float ValueR = W - ArrowZone + 8.f;
	auto ValueW = [&](int32 Index) { return Options.IsValidIndex(Index) ? (float)P.Measure(Options[Index].ToString(), EDragonType::BodyStrong).X : 0.f; };
	const float CurW = ValueW(Sel);
	const float ShownW = (S < 1.f && Previous >= 0) ? FMath::Lerp(ValueW(Previous), CurW, DragonEase::Out(S)) : CurW;
	const float LeftX = FMath::Max(0.f, ValueR - ShownW - 22.f);

	// ◄ ►: solid little chevrons; Bronze when focused, dimmed at the end of the range.
	auto ArrowC = [&](bool bCan) { return bCan ? FMath::Lerp(FDragonUIStyle::WithAlpha(Mist, 0.7f), Bronze, F) : FDragonUIStyle::WithAlpha(Faint, 0.6f); };
	{
		const FVector2D L[3] = { FVector2D(LeftX + 6.0, CY), FVector2D(LeftX + 13.0, CY - 6.0), FVector2D(LeftX + 13.0, CY + 6.0) };
		P.Tris(MakeArrayView(L, 3), ArrowC(Sel > 0));
		const FVector2D R[3] = { FVector2D(W - 6.0, CY), FVector2D(W - 13.0, CY - 6.0), FVector2D(W - 13.0, CY + 6.0) };
		P.Tris(MakeArrayView(R, 3), ArrowC(Sel < N - 1));
	}

	// The value: the new one slides in from the side of travel while the old one leaves the other way.
	const FLinearColor TextC = FMath::Lerp(Mist, Frost, F);
	P.PushClip(FSlateRect(LeftX + 16.f, CY - 17.f, W - ArrowZone + 12.f, CY + 17.f));
	const float Slide = bReduced ? 0.f : SlidePx;
	auto DrawValue = [&](int32 Index, float A, float DX)
	{
		if (A <= 0.f || !Options.IsValidIndex(Index)) return;
		const FString V = Options[Index].ToString();
		const FVector2D VS = P.Measure(V, EDragonType::BodyStrong);
		P.Txt(V, ValueR + DX, CY - (float)VS.Y * 0.5f, EDragonType::BodyStrong, FDragonUIStyle::WithAlpha(TextC, A), 1.f, EDragonTextFx::None);
	};
	if (S < 1.f && Previous >= 0) DrawValue(Previous, 1.f - S, -Direction * Slide * S);
	DrawValue(Sel, S, Direction * Slide * (1.f - S));
	P.PopClip();

	// Position: one dot per option under the value, only on the focused row (pager dots under every
	// choice were noise: round 1, item 15). A bar when there are many.
	if (F > 0.01f)
	{
		P.PushAlpha(F);
		const float DotY = CY + 14.f;
		const float DotCX = ValueR - CurW * 0.5f;
		if (N <= MaxDots)
		{
			constexpr float Gap = 10.f;
			const float X0 = FMath::Min(DotCX - (N - 1) * Gap * 0.5f, W - ArrowZone - (N - 1) * Gap);
			for (int32 i = 0; i < N; ++i)
			{
				const bool bCur = i == Sel;
				P.Diamond(X0 + i * Gap, DotY, bCur ? 2.6f : 1.8f, bCur ? Bronze : FDragonUIStyle::WithAlpha(Faint, 0.8f), true);
			}
		}
		else
		{
			const float BW = FMath::Min(W - ArrowZone * 2.f, 140.f);
			const float X0 = ValueR - BW;
			P.Line(X0, DotY, X0 + BW, DotY, FDragonUIStyle::Color(EDragonColor::Hairline));
			const float Seg = BW / N;
			P.Line(X0 + Seg * Sel, DotY, X0 + Seg * (Sel + 1), DotY, Bronze, 2.f);
		}
		P.PopAlpha();
	}
	return P.EndLayer();
}

FNavigationReply SDragonChoice::OnNavigation(const FGeometry& MyGeometry, const FNavigationEvent& InNavigationEvent)
{
	const EUINavigation Nav = InNavigationEvent.GetNavigationType();
	if (Nav == EUINavigation::Left || Nav == EUINavigation::Right)
	{
		// Left/Right belong to the value; focus leaves only up and down.
		Step(Nav == EUINavigation::Left ? -1 : 1);
		return FNavigationReply::Stop();
	}
	return SLeafWidget::OnNavigation(MyGeometry, InNavigationEvent);
}

FReply SDragonChoice::OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	if (MouseEvent.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();
	const float LX = (float)MyGeometry.AbsoluteToLocal(MouseEvent.GetScreenSpacePosition()).X;
	// The left half steps back (the ◄ rides before a right-aligned value), the right half forward.
	const int32 Dir = LX < MyGeometry.GetLocalSize().X * 0.5f ? -1 : 1;
	if (!Step(Dir)) DragonWidgets::Sound(EUiSfx::Deny);
	return FReply::Handled().SetUserFocus(SharedThis(this), EFocusCause::Mouse);
}

void SDragonChoice::OnMouseEnter(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	SLeafWidget::OnMouseEnter(MyGeometry, MouseEvent);
	DragonWidgets::HoverFocus(SharedThis(this));
}

FReply SDragonChoice::OnFocusReceived(const FGeometry& MyGeometry, const FFocusEvent& InFocusEvent)
{
	FocusT.Play(FDragonUIStyle::Motion(EDragonMotion::Micro), false);
	DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Micro));
	DragonWidgets::FocusSound(InFocusEvent);
	return FReply::Handled();
}

void SDragonChoice::OnFocusLost(const FFocusEvent& InFocusEvent)
{
	FocusT.Reverse(FDragonUIStyle::Motion(EDragonMotion::Micro), false);
	DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Micro));
}
