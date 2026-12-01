#include "UI/Widgets/SDragonToggle.h"
#include "DragonFlight.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIStyle.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "Input/Events.h"
#include "Input/NavigationReply.h"
#include "Input/Reply.h"

namespace
{
	// Drawn as a two-value choice, "◄ On ►" (SYS_UI §4.2), flush right in the value column like every
	// other value: a line + diamond switch read as a mini slider (round 1, item 15).
	constexpr float ToggleW = 300.f;
	constexpr float ToggleH = 44.f;
	constexpr float ArrowZone = 36.f;
	constexpr float SlidePx = 12.f;
}

void SDragonToggle::Construct(const FArguments& InArgs)
{
	IsOn = InArgs._IsOn;
	OnToggled = InArgs._OnToggled;
	SlideT.Snap(IsOn.Get() ? 1.f : 0.f);
	FocusT.Snap(0.f);
}

void SDragonToggle::Toggle()
{
	const bool bNew = !IsOn.Get();
	if (!IsOn.IsBound()) IsOn.Set(bNew);
	// The word swaps in Panel time like a choice's value (Reduce Motion: a crossfade).
	if (bNew) SlideT.Play(FDragonUIStyle::Motion(EDragonMotion::Panel));
	else SlideT.Reverse(FDragonUIStyle::Motion(EDragonMotion::Panel));
	DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Panel));
	DragonWidgets::Sound(EUiSfx::Step);
	OnToggled.ExecuteIfBound(bNew);
}

FVector2D SDragonToggle::ComputeDesiredSize(float LayoutScaleMultiplier) const
{
	return FVector2D(ToggleW, ToggleH);
}

int32 SDragonToggle::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	const float W = P.W();
	const bool bOn = IsOn.Get();
	const float F = FocusT.Value();
	// Centred on the widget like SDragonChoice (round 2, item 6: the value sat 7 px above its label).
	const float CY = ToggleH * 0.5f;
	// A bound value changed by someone else (Reset): show the state, not a stale tween.
	const float S = ((SlideT.To > 0.5f) == bOn) ? SlideT.Value() : (bOn ? 1.f : 0.f);
	const bool bReduced = FDragonUIStyle::IsReducedMotion();
	const FLinearColor Bronze = FDragonUIStyle::Color(EDragonColor::Bronze);
	const FLinearColor Mist = FDragonUIStyle::Color(EDragonColor::Mist);
	const FLinearColor Frost = FDragonUIStyle::Color(EDragonColor::Frost);
	const FLinearColor Faint = FDragonUIStyle::Color(EDragonColor::Faint);

	const FString OnW = DragonWidgets::Str(TEXT("ui.w.on")).ToString();
	const FString OffW = DragonWidgets::Str(TEXT("ui.w.off")).ToString();
	const float OnX = (float)P.Measure(OnW, EDragonType::BodyStrong).X, OffX = (float)P.Measure(OffW, EDragonType::BodyStrong).X;
	const float ValueR = W - ArrowZone + 8.f;
	const float LeftX = FMath::Max(0.f, ValueR - FMath::Lerp(OffX, OnX, DragonEase::Out(S)) - 22.f);

	// Right turns it on, Left off: the arrow that would do nothing is dimmed, like a choice's end.
	auto ArrowC = [&](bool bCan) { return bCan ? FMath::Lerp(FDragonUIStyle::WithAlpha(Mist, 0.7f), Bronze, F) : FDragonUIStyle::WithAlpha(Faint, 0.6f); };
	const FVector2D L[3] = { FVector2D(LeftX + 6.0, CY), FVector2D(LeftX + 13.0, CY - 6.0), FVector2D(LeftX + 13.0, CY + 6.0) };
	P.Tris(MakeArrayView(L, 3), ArrowC(bOn));
	const FVector2D R[3] = { FVector2D(W - 6.0, CY), FVector2D(W - 13.0, CY - 6.0), FVector2D(W - 13.0, CY + 6.0) };
	P.Tris(MakeArrayView(R, 3), ArrowC(!bOn));

	// The words slide past each other: On arrives from the right, Off from the left. "On" is set in
	// Frost when focused and Bronze-warm otherwise, "Off" in Mist, so the state never rests on one cue.
	const float Slide = bReduced ? 0.f : SlidePx;
	const FLinearColor OnC = FMath::Lerp(FMath::Lerp(Mist, Bronze, 0.35f), Frost, F);
	const FLinearColor OffC = FMath::Lerp(Mist, Frost, F * 0.6f);
	P.PushClip(FSlateRect(LeftX + 16.f, CY - 17.f, W - ArrowZone + 12.f, CY + 17.f));
	if (S > 0.003f)
	{
		const FVector2D WS = P.Measure(OnW, EDragonType::BodyStrong);
		P.Txt(OnW, ValueR + Slide * (1.f - S), CY - (float)WS.Y * 0.5f, EDragonType::BodyStrong, FDragonUIStyle::WithAlpha(OnC, S), 1.f, EDragonTextFx::None);
	}
	if (S < 0.997f)
	{
		const FVector2D WS = P.Measure(OffW, EDragonType::BodyStrong);
		P.Txt(OffW, ValueR - Slide * S, CY - (float)WS.Y * 0.5f, EDragonType::BodyStrong, FDragonUIStyle::WithAlpha(OffC, 1.f - S), 1.f, EDragonTextFx::None);
	}
	P.PopClip();
	return P.EndLayer();
}

FReply SDragonToggle::OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent)
{
	if (!DragonWidgets::IsAccept(InKeyEvent)) return FReply::Unhandled();
	if (!InKeyEvent.IsRepeat()) Toggle();
	return FReply::Handled();
}

FNavigationReply SDragonToggle::OnNavigation(const FGeometry& MyGeometry, const FNavigationEvent& InNavigationEvent)
{
	const EUINavigation Nav = InNavigationEvent.GetNavigationType();
	if (Nav == EUINavigation::Left || Nav == EUINavigation::Right)
	{
		// Directional, like the switch it draws: Right turns it on, Left off (a held key never flickers).
		const bool bWant = Nav == EUINavigation::Right;
		if (IsOn.Get() != bWant) Toggle();
		return FNavigationReply::Stop();
	}
	return SLeafWidget::OnNavigation(MyGeometry, InNavigationEvent);
}

FReply SDragonToggle::OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	if (MouseEvent.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();
	Toggle();
	return FReply::Handled().SetUserFocus(SharedThis(this), EFocusCause::Mouse);
}

void SDragonToggle::OnMouseEnter(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	SLeafWidget::OnMouseEnter(MyGeometry, MouseEvent);
	DragonWidgets::HoverFocus(SharedThis(this));
}

FReply SDragonToggle::OnFocusReceived(const FGeometry& MyGeometry, const FFocusEvent& InFocusEvent)
{
	FocusT.Play(FDragonUIStyle::Motion(EDragonMotion::Micro), false);
	DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Micro));
	DragonWidgets::FocusSound(InFocusEvent);
	return FReply::Handled();
}

void SDragonToggle::OnFocusLost(const FFocusEvent& InFocusEvent)
{
	FocusT.Reverse(FDragonUIStyle::Motion(EDragonMotion::Micro), false);
	DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Micro));
}
