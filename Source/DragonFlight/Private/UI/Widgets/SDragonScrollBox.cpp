#include "UI/Widgets/SDragonScrollBox.h"
#include "DragonFlight.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIStyle.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "Brushes/SlateColorBrush.h"
#include "Brushes/SlateNoResource.h"
#include "Input/Events.h"
#include "Input/Reply.h"
#include "Layout/ArrangedChildren.h"
#include "Layout/WidgetPath.h"

namespace
{
	constexpr float BarThick = 2.f;
	constexpr float FadePx = 24.f;          // soft edges where content is clipped
	constexpr float IntoViewPad = 52.f;     // one row of context above/below the focused row
	constexpr float StickDead = 0.25f;
	constexpr float StickSpeed = 900.f;     // local units per second at full tilt
	constexpr float BarGutter = 14.f;       // what the visible bar takes from the content's width (measured in the gallery)
}

void SDragonScrollBox::Construct(const FArguments& InArgs)
{
	bGlassFades = InArgs._bGlassFades;
	SnapRowH = FMath::Max(0.f, InArgs._SnapRowH);
	bReserveBarGutter = InArgs._bReserveBarGutter;
	// A 2 px bronze thread for a bar: no track, no arrows, no shadows (the fades below replace them).
	const FSlateNoResource None;
	BarStyle = FScrollBarStyle();
	BarStyle
		.SetVerticalBackgroundImage(None)
		.SetHorizontalBackgroundImage(None)
		.SetVerticalTopSlotImage(None)
		.SetVerticalBottomSlotImage(None)
		.SetHorizontalTopSlotImage(None)
		.SetHorizontalBottomSlotImage(None)
		.SetNormalThumbImage(FSlateColorBrush(FDragonUIStyle::Color(EDragonColor::BronzeDim)))
		.SetHoveredThumbImage(FSlateColorBrush(FDragonUIStyle::Color(EDragonColor::Bronze, 0.75f)))
		.SetDraggedThumbImage(FSlateColorBrush(FDragonUIStyle::Color(EDragonColor::Bronze)))
		.SetThickness(BarThick);
	BoxStyle = FScrollBoxStyle();
	BoxStyle
		.SetTopShadowBrush(None)
		.SetBottomShadowBrush(None)
		.SetLeftShadowBrush(None)
		.SetRightShadowBrush(None)
		.SetBarThickness(BarThick);

	ChildSlot
	.Padding(TAttribute<FMargin>::CreateLambda([this]()
	{
		// The bar's footprint (2 px thread + its 10 px pad, and the 2 px the scroll panel keeps) as
		// right padding while it is hidden: values ended 14 px further right on a page that did not
		// scroll (round 2, item 15).
		const bool bBar = Box.IsValid() && Box->GetScrollOffsetOfEnd() > 0.f;
		return FMargin(0.f, 0.f, bReserveBarGutter && !bBar ? BarGutter : 0.f, 0.f);
	}))
	[
		SAssignNew(Box, SScrollBox)
		.Style(&BoxStyle)
		.ScrollBarStyle(&BarStyle)
		.ScrollBarThickness(FVector2f(BarThick, BarThick))
		.ScrollBarPadding(FMargin(10.f, 0.f, 0.f, 0.f))
		.AnimateWheelScrolling(true)
		.NavigationDestination(EDescendantScrollDestination::IntoView)
		.NavigationScrollPadding(IntoViewPad)
		// Focus-follow is ours (OnFocusChanging): it must ignore hover-focus, or rows would scroll under the pointer.
		.ScrollWhenFocusChanges(EScrollWhenFocusChanges::NoScroll)
	];
}

SScrollBox::FScopedWidgetSlotArguments SDragonScrollBox::AddSlot()
{
	return Box->AddSlot();
}

void SDragonScrollBox::ClearChildren()
{
	Box->ClearChildren();
}

void SDragonScrollBox::ScrollIntoView(const TSharedRef<SWidget>& Child)
{
	Box->ScrollDescendantIntoView(Child, true, EDescendantScrollDestination::IntoView, IntoViewPad);
}

void SDragonScrollBox::ScrollToStart()
{
	Box->ScrollToStart();
}

void SDragonScrollBox::OnFocusChanging(const FWeakWidgetPath& PreviousFocusPath, const FWidgetPath& NewWidgetPath, const FFocusEvent& InFocusEvent)
{
	SCompoundWidget::OnFocusChanging(PreviousFocusPath, NewWidgetPath, InFocusEvent);
	if (!Box.IsValid() || !NewWidgetPath.IsValid() || !NewWidgetPath.ContainsWidget(Box.Get())) return;
	// Pointer focus follows the pointer; scrolling then would move the row away from under it.
	if (InFocusEvent.GetCause() == EFocusCause::Mouse) return;
	const TSharedRef<SWidget> Focused = NewWidgetPath.GetLastWidget();
	if (Focused == Box.ToSharedRef()) return;
	Box->ScrollDescendantIntoView(Focused, true, EDescendantScrollDestination::IntoView, IntoViewPad);
}

FReply SDragonScrollBox::OnAnalogValueChanged(const FGeometry& MyGeometry, const FAnalogInputEvent& InAnalogInputEvent)
{
	if (InAnalogInputEvent.GetKey() != EKeys::Gamepad_RightY) return SCompoundWidget::OnAnalogValueChanged(MyGeometry, InAnalogInputEvent);
	const float V = InAnalogInputEvent.GetAnalogValue();
	StickY = FMath::Abs(V) > StickDead ? V : 0.f;
	return FReply::Handled();
}

void SDragonScrollBox::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	SCompoundWidget::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);
	if (!Box.IsValid() || StickY == 0.f) return;
	const float End = Box->GetScrollOffsetOfEnd();
	if (End <= 0.f) return;
	// Stick up (positive) scrolls toward the start; the response is squared for fine control near rest.
	const float Speed = FMath::Sign(StickY) * FMath::Square((FMath::Abs(StickY) - StickDead) / (1.f - StickDead)) * StickSpeed;
	Box->SetScrollOffset(FMath::Clamp(Box->GetScrollOffset() - Speed * InDeltaTime, 0.f, End));
}

int32 SDragonScrollBox::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	const int32 Content = SCompoundWidget::OnPaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle, bParentEnabled);
	if (!Box.IsValid() || !bGlassFades) return Content;
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, Content + 1, InWidgetStyle);
	const float W = P.W() - (BarThick + 12.f);   // the fades stop short of the bar
	const float Off = Box->GetScrollOffset();
	const float Rest = Box->GetScrollOffsetOfEnd() - Off;
	// Content melts into the panel glass at a clipped edge instead of being cut by it.
	const FLinearColor Glass = FDragonUIStyle::Color(EDragonColor::Glass);
	const FLinearColor Clear = FDragonUIStyle::WithAlpha(Glass, 0.f);
	const float TopA = FMath::Clamp(Off / FadePx, 0.f, 1.f);
	const float BotA = FMath::Clamp(Rest / FadePx, 0.f, 1.f);
	if (TopA > 0.f) P.RectV(0.f, 0.f, W, FadePx, FDragonUIStyle::WithAlpha(Glass, TopA), Clear);
	if (BotA > 0.f) P.RectV(0.f, P.H() - FadePx, W, FadePx, Clear, FDragonUIStyle::WithAlpha(Glass, BotA));
	return FMath::Max(Content, P.EndLayer());
}

void SDragonScrollBox::OnArrangeChildren(const FGeometry& AllottedGeometry, FArrangedChildren& ArrangedChildren) const
{
	if (SnapRowH <= 0.f)
	{
		SCompoundWidget::OnArrangeChildren(AllottedGeometry, ArrangedChildren);
		return;
	}
	// A whole number of rows: the area below the last whole row stays empty rather than showing a
	// fragment of the next one at rest (round 2, item 11).
	const FVector2f Sz = AllottedGeometry.GetLocalSize();
	const float H = Sz.Y >= SnapRowH ? FMath::FloorToFloat(Sz.Y / SnapRowH) * SnapRowH : Sz.Y;
	const TSharedRef<SWidget> Child = ChildSlot.GetWidget();
	const EVisibility Vis = Child->GetVisibility();
	if (ArrangedChildren.Accepts(Vis))
	{
		const FMargin Pad = ChildSlot.GetPadding();
		ArrangedChildren.AddWidget(Vis, AllottedGeometry.MakeChild(Child, FVector2f(FMath::Max(0.f, Sz.X - Pad.Left - Pad.Right), H), FSlateLayoutTransform(FVector2f(Pad.Left, 0.f))));
	}
}

// --- SDragonEdgeFade --------------------------------------------------------------------------------

void SDragonEdgeFade::Construct(const FArguments& InArgs)
{
	ChildSlot
	[
		InArgs._Content.Widget
	];
}

float SDragonEdgeFade::EdgeAlpha(const FGeometry& G, const FSlateRect& Cull, float FadeOver)
{
	const float H = (float)G.GetLocalSize().Y;
	if (H <= 0.f) return 1.f;
	const FVector2D LT = G.AbsoluteToLocal(FVector2D(Cull.Left, Cull.Top));
	const FVector2D RB = G.AbsoluteToLocal(FVector2D(Cull.Right, Cull.Bottom));
	const float Hidden = FMath::Max(0.f, (float)LT.Y) + FMath::Max(0.f, H - (float)RB.Y);
	if (Hidden <= 0.f) return 1.f;
	// Gone once only FadeOver still shows, judged on a row's worth (52 px) of it: a tall block (the
	// controls reference card) only fades when its last row's worth is all that is left, and short
	// widgets (a hairline header) fade over half their height.
	const float Visible = H - Hidden;
	const float Unit = FMath::Min(H, 52.f);
	const float Span = FMath::Max(Unit - FadeOver, Unit * 0.5f);
	return FMath::Clamp((Visible - (Unit - Span)) / Span, 0.f, 1.f);
}

int32 SDragonEdgeFade::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	const float A = EdgeAlpha(AllottedGeometry, MyCullingRect);
	if (A <= 0.003f) return LayerId;
	if (A >= 1.f) return SCompoundWidget::OnPaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle, bParentEnabled);
	FWidgetStyle Faded = InWidgetStyle;
	Faded.BlendColorAndOpacityTint(FLinearColor(1.f, 1.f, 1.f, A));
	return SCompoundWidget::OnPaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, Faded, bParentEnabled);
}
