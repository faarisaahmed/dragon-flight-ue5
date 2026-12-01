#include "UI/Widgets/SDragonMenuItem.h"
#include "DragonFlight.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIStyle.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "Input/Events.h"
#include "Input/Reply.h"
#include "Widgets/Layout/SBox.h"

namespace
{
	constexpr float RowH = 52.f;        // EDragonSpace::RowH
	constexpr float TextX = 30.f;       // the label never moves; the diamond appears in the gutter
	constexpr float DiamondX = 10.f;
	constexpr float MetaLineH = 21.f;   // Small 15 px at 1.3 line height, rounded up
	constexpr float MetaTop = 46.f;
	constexpr float MetaPadBottom = 8.f;
	constexpr float SummaryLabelW = 112.f;   // the label column of a summary row (Label set)
}

void SDragonMenuItem::Construct(const FArguments& InArgs)
{
	Text = InArgs._Text;
	Meta1 = InArgs._Meta1;
	Meta2 = InArgs._Meta2;
	DisabledReason = InArgs._DisabledReason;
	Label = InArgs._Label;
	OnClicked = InArgs._OnClicked;
	OnFocused = InArgs._OnFocused;
	FocusT.Snap(0.f);
	MetaT.Snap(0.f);
	EnterT.Snap(1.f);

	// The row paints itself; the box only reports its size, so the list re-flows smoothly while the
	// meta lines open (height eased by MetaT) and the width covers the longest line.
	ChildSlot
	[
		SNew(SBox)
		.HeightOverride_Lambda([this]()
		{
			const bool bDisabled = !IsEnabled() || !DisabledReason.Get().IsEmpty();
			const int32 Lines = bDisabled ? 1 : (!Meta1.Get().IsEmpty() ? 1 : 0) + (!Meta2.Get().IsEmpty() ? 1 : 0);
			const float MetaH = Lines > 0 ? Lines * MetaLineH + MetaPadBottom : 0.f;
			return FOptionalSize(RowH + MetaH * MetaT.Value());
		})
		.MinDesiredWidth_Lambda([this]()
		{
			const bool bSummary = !Label.Get().IsEmpty();
			float Wd = bSummary
				? SummaryLabelW + (float)DragonWidgets::Measure(Text.Get().ToString(), EDragonType::BodyStrong).X
				: (float)DragonWidgets::Measure(Text.Get().ToString(), EDragonType::MenuItem).X;
			Wd = FMath::Max(Wd, (float)DragonWidgets::Measure(Meta1.Get().ToString(), EDragonType::Small).X);
			Wd = FMath::Max(Wd, (float)DragonWidgets::Measure(Meta2.Get().ToString(), EDragonType::Small).X);
			return FOptionalSize(TextX + Wd + 12.f);
		})
	];
}

void SDragonMenuItem::PlayEnter(int32 Index)
{
	// The 40 ms stagger: start in the future, so Value() holds 0 until this row's turn.
	EnterDelay = DragonStaggerDelay(Index);
	EnterT.From = 0.f;
	EnterT.To = 1.f;
	EnterT.Duration = FDragonUIStyle::Motion(EDragonMotion::Small);
	EnterT.bForward = true;
	EnterT.bMotion = true;
	EnterT.StartTime = DragonUINow() + EnterDelay;
	DragonWidgets::Animate(*this, EnterDelay + EnterT.Duration);
}

void SDragonMenuItem::Activate()
{
	if (!IsEnabled() || !DisabledReason.Get().IsEmpty())
	{
		// Refused, and the reason is already showing as the meta line.
		DragonWidgets::Sound(EUiSfx::Deny);
		return;
	}
	DragonWidgets::Sound(EUiSfx::Accept);
	OnClicked.ExecuteIfBound();
}

FReply SDragonMenuItem::OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent)
{
	if (!DragonWidgets::IsAccept(InKeyEvent)) return FReply::Unhandled();
	if (!InKeyEvent.IsRepeat()) Activate();
	return FReply::Handled();
}

FReply SDragonMenuItem::OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	if (MouseEvent.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();
	Activate();
	return FReply::Handled().SetUserFocus(SharedThis(this), EFocusCause::Mouse);
}

void SDragonMenuItem::OnMouseEnter(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	SCompoundWidget::OnMouseEnter(MyGeometry, MouseEvent);
	DragonWidgets::HoverFocus(SharedThis(this));
}

FReply SDragonMenuItem::OnFocusReceived(const FGeometry& MyGeometry, const FFocusEvent& InFocusEvent)
{
	FocusT.Play(FDragonUIStyle::Motion(EDragonMotion::Micro), false);
	MetaT.Play(FDragonUIStyle::Motion(EDragonMotion::Small));
	DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::InkDraw));
	DragonWidgets::FocusSound(InFocusEvent);
	OnFocused.ExecuteIfBound();
	return FReply::Handled();
}

void SDragonMenuItem::OnFocusLost(const FFocusEvent& InFocusEvent)
{
	FocusT.Reverse(FDragonUIStyle::Motion(EDragonMotion::Micro), false);
	MetaT.Reverse(FDragonUIStyle::Motion(EDragonMotion::Small));
	DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Small));
}

int32 SDragonMenuItem::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	const bool bReduced = FDragonUIStyle::IsReducedMotion();
	const float Enter = EnterT.Value();
	if (Enter <= 0.f) return LayerId;
	P.PushAlpha(Enter);
	// Rise: +6 px to rest; Reduce Motion keeps only the fade.
	P.PushOffset(FVector2D(0.0, bReduced ? 0.0 : 6.0 * (1.0 - Enter)));

	const bool bDisabled = !IsEnabled() || !DisabledReason.Get().IsEmpty();
	const float F = FocusT.Value();
	const FLinearColor Mist = FDragonUIStyle::Color(EDragonColor::Mist);
	const FLinearColor Frost = FDragonUIStyle::Color(EDragonColor::Frost);
	const FLinearColor TextC = bDisabled ? FDragonUIStyle::Color(EDragonColor::Faint) : FMath::Lerp(Mist, Frost, F);

	const FString Name = Text.Get().ToString();
	const FString Lead = Label.Get().ToString();
	const bool bSummary = !Lead.IsEmpty();
	const EDragonType ValueType = bSummary ? EDragonType::BodyStrong : EDragonType::MenuItem;
	const FVector2D LS = P.Measure(Name, ValueType);
	const float TextY = (RowH - (float)LS.Y) * 0.5f;
	const float ValueX = bSummary ? TextX + SummaryLabelW : TextX;

	// The one ember accent: the diamond in the gutter. It grows in with focus (fades only under Reduce Motion).
	if (F > 0.f)
	{
		const float R = bReduced ? 5.f : 2.5f + 2.5f * F;
		P.Diamond(DiamondX, RowH * 0.5f, R, FDragonUIStyle::Color(EDragonColor::Ember, F), true);
	}
	if (bSummary)
	{
		// Label and value share a baseline (the Small label sits lower by the size difference).
		const FVector2D LeadS = P.Measure(Lead, EDragonType::Small);
		P.Txt(Lead, TextX, TextY + (float)(LS.Y - LeadS.Y) * 0.72f, EDragonType::Small, Mist, 0.f, EDragonTextFx::None);
		P.Txt(Name, ValueX, TextY, ValueType, bDisabled ? TextC : FMath::Lerp(FDragonUIStyle::WithAlpha(Frost, 0.88f), Frost, F), 0.f, EDragonTextFx::Shadow);
	}
	else
	{
		P.Txt(Name, TextX, TextY, ValueType, TextC, 0.f, EDragonTextFx::Shadow);
	}

	// The underline ink-draws to the text width over InkDraw while focused, and retracts with the tint.
	if (F > 0.f && !bDisabled)
	{
		float U = F;
		if (FocusT.To > 0.5f && FocusT.StartTime >= 0.0)
		{
			const float Ink = FMath::Max(FDragonUIStyle::Motion(EDragonMotion::InkDraw), 0.01f);
			U = bReduced ? 1.f : DragonEase::Out((float)((DragonUINow() - FocusT.StartTime) / Ink));
		}
		const float LY = TextY + (float)LS.Y + 1.f;
		P.Line(ValueX, LY, ValueX + (float)LS.X * U, LY, FDragonUIStyle::Color(EDragonColor::Bronze, F));
	}

	// Meta lines rise in under the label while focused.
	const float M = MetaT.Value();
	if (M > 0.01f)
	{
		P.PushAlpha(M);
		P.PushOffset(FVector2D(0.0, bReduced ? 0.0 : 6.0 * (1.0 - M)));
		if (bDisabled)
		{
			P.Txt(DisabledReason.Get().ToString(), TextX, MetaTop, EDragonType::Small, Mist, 0.f, EDragonTextFx::None);
		}
		else
		{
			float Y = MetaTop;
			const FString L1 = Meta1.Get().ToString();
			const FString L2 = Meta2.Get().ToString();
			if (!L1.IsEmpty()) { P.Txt(L1, ValueX, Y, EDragonType::Small, Mist, 0.f, EDragonTextFx::None); Y += MetaLineH; }
			if (!L2.IsEmpty()) P.Txt(L2, ValueX, Y, EDragonType::Small, Mist, 0.f, EDragonTextFx::None);
		}
		P.PopOffset();
		P.PopAlpha();
	}
	P.PopOffset();
	P.PopAlpha();
	return FMath::Max(P.EndLayer(), SCompoundWidget::OnPaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, P.EndLayer(), InWidgetStyle, bParentEnabled));
}
