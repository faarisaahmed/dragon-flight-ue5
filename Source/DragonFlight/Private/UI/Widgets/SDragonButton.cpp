#include "UI/Widgets/SDragonButton.h"
#include "DragonFlight.h"
#include "UI/DragonInput.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIStyle.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "Framework/Application/SlateApplication.h"
#include "Input/Events.h"
#include "Input/Reply.h"

namespace
{
	constexpr float PadPrimary = 28.f;   // label inset in framed buttons
	constexpr float PadChip = 14.f;
	constexpr float GhostIndent = 16.f;  // room for the focus diamond before a ghost label
	constexpr float GlyphGap = 8.f;
	constexpr float ChipH = 30.f;
	constexpr float FocusIndent = 20.f;  // room for the focus diamond before a framed label
	constexpr float ValueArrowZone = 36.f;  // Value style: SDragonChoice's arrow column, so the › sits under every ►
	constexpr float ValuePx = 19.f;         // Value style: the numeral beside the label
	constexpr float ValueGap = 12.f;

	bool IsMenuLike(EDragonButtonStyle S) { return S == EDragonButtonStyle::Primary || S == EDragonButtonStyle::Danger; }

	EDragonType LabelType(EDragonButtonStyle S)
	{
		// Primary and Danger speak the menu-item language (Marcellus 20, tracking 120, upper case),
		// like every list in the Hall: boxed Barlow buttons read as default Slate (round 1, item 8).
		// Chips are small caps tags ("RESET"); ghosts stay BodyStrong (inline links).
		if (S == EDragonButtonStyle::Chip) return EDragonType::Eyebrow;
		return IsMenuLike(S) ? EDragonType::MenuItem : EDragonType::BodyStrong;
	}

	float GlyphPx(EDragonButtonStyle S) { return S == EDragonButtonStyle::Chip ? 20.f : 24.f; }
}

void SDragonButton::Construct(const FArguments& InArgs)
{
	Text = InArgs._Text;
	DisabledReason = InArgs._DisabledReason;
	ValueText = InArgs._ValueText;
	Style = InArgs._Style;
	HoldSeconds = FMath::Max(0.f, InArgs._HoldSeconds);
	MinWidth = InArgs._MinWidth;
	Height = InArgs._Height;
	bHasGlyph = InArgs._bHasGlyph;
	Glyph = InArgs._Glyph;
	OnClicked = InArgs._OnClicked;
	OnFocused = InArgs._OnFocused;
	FocusT.Snap(0.f);
}

FVector2D SDragonButton::ComputeDesiredSize(float LayoutScaleMultiplier) const
{
	const FVector2D Label = DragonWidgets::Measure(Text.Get().ToString(), LabelType(Style));
	if (Style == EDragonButtonStyle::Value)
	{
		const FString V = ValueText.Get().ToString();
		// The numeral follows the text scale here (a setting's value is copy, not an instrument).
		const float VW = V.IsEmpty() ? 0.f : (float)DragonWidgets::MeasureFont(V, FDragonUIStyle::Font(EDragonType::Numeral, ValuePx)).X + ValueGap;
		return FVector2D(FMath::Max((float)Label.X + VW + ValueArrowZone - 8.f + 4.f, MinWidth), Height);
	}
	float Content = (float)Label.X;
	if (bHasGlyph) Content += (float)FDragonPainter::GlyphSize(FDragonActions::Get().PrimaryKey(Glyph, DragonWidgets::GlyphDevice()), GlyphPx(Style)).X + GlyphGap;
	float Pad = PadPrimary;
	if (Style == EDragonButtonStyle::Chip) Pad = PadChip;
	else if (Style == EDragonButtonStyle::Ghost) Pad = 4.f;
	float Wd = Content + Pad * 2.f + (Style == EDragonButtonStyle::Ghost ? GhostIndent : 0.f);
	Wd = FMath::Max(Wd, MinWidth);
	const float Ht = Style == EDragonButtonStyle::Chip ? FMath::Min(Height, ChipH) : Height;
	return FVector2D(Wd, Ht);
}

int32 SDragonButton::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	const float W = P.W(), H = P.H();
	const float F = FocusT.Value();
	const bool bDisabled = !IsEnabled() || !DisabledReason.Get().IsEmpty();
	const double Now = DragonUINow();
	const float Press = bPressed ? DragonEase::Out((float)((Now - PressStart) / FMath::Max(FDragonUIStyle::Motion(EDragonMotion::Small), 0.01f))) : 0.f;
	const float Hold01 = (bPressed && HoldSeconds > 0.f) ? FMath::Clamp((float)((Now - PressStart) / HoldSeconds), 0.f, 1.f) : 0.f;

	const bool bDanger = Style == EDragonButtonStyle::Danger;
	const FLinearColor Accent = FDragonUIStyle::Color(bDanger ? EDragonColor::Madder : EDragonColor::Bronze);
	const FLinearColor Ember = FDragonUIStyle::Color(EDragonColor::Ember);
	const FLinearColor Mist = FDragonUIStyle::Color(EDragonColor::Mist);
	const FLinearColor Frost = FDragonUIStyle::Color(EDragonColor::Frost);
	const FLinearColor TextC = bDisabled ? FDragonUIStyle::Color(EDragonColor::Faint) : FMath::Lerp(Mist, Frost, F);

	if (Style == EDragonButtonStyle::Value)
	{
		// Flush right like a choice: › in the arrow column, the value right-aligned before it, the
		// label before the value. No diamond of its own: the settings row shows the one Ember accent.
		const float CY = H * 0.5f;
		const FLinearColor ArrowC = bDisabled ? FDragonUIStyle::Color(EDragonColor::Faint, 0.6f) : FMath::Lerp(FDragonUIStyle::WithAlpha(Mist, 0.7f), FDragonUIStyle::Color(EDragonColor::Bronze), F);
		const float ChX = W - 9.f;
		P.Line(ChX - 4.f, CY - 6.f, ChX + 1.5f, CY + 0.5f, ArrowC, 1.8f);
		P.Line(ChX + 1.5f, CY - 0.5f, ChX - 4.f, CY + 6.f, ArrowC, 1.8f);
		float R = W - ValueArrowZone + 8.f;
		const FString V = ValueText.Get().ToString();
		if (!V.IsEmpty())
		{
			const FSlateFontInfo VF = FDragonUIStyle::Font(EDragonType::Numeral, ValuePx);
			const FVector2D VS = P.Measure(V, VF);
			P.TxtFont(V, R, CY - (float)VS.Y * 0.5f, VF, bDisabled ? TextC : Mist, 1.f, EDragonTextFx::None);
			R -= (float)VS.X + ValueGap;
		}
		const FString L = Text.Get().ToString();
		const FVector2D LS = P.Measure(L, EDragonType::BodyStrong);
		const FLinearColor LC = Press > 0.f ? FDragonUIStyle::WithAlpha(TextC, 1.f - 0.25f * Press) : TextC;
		P.Txt(L, R, CY - (float)LS.Y * 0.5f, EDragonType::BodyStrong, LC, 1.f, EDragonTextFx::None);
		return P.EndLayer();
	}

	// --- body ------------------------------------------------------------------------------------
	switch (Style)
	{
	case EDragonButtonStyle::Primary:
	case EDragonButtonStyle::Danger:
		// No body: the label, the focus diamond and the underline below are the whole button.
		break;
	case EDragonButtonStyle::Chip:
	{
		const FLinearColor Fill = FMath::Lerp(FLinearColor(1.f, 1.f, 1.f, 0.06f), FDragonUIStyle::WithAlpha(Accent, bDisabled ? 0.06f : 0.22f), F);
		P.Pill(0.f, 0.f, W, H, Fill, FLinearColor::Transparent);
		if (F > 0.f) P.Diamond(9.f, H * 0.5f, 3.f, FDragonUIStyle::WithAlpha(Ember, F), true);
		break;
	}
	default:
		if (F > 0.f) P.Diamond(6.f, H * 0.5f, 4.f, FDragonUIStyle::WithAlpha(Ember, F), true);
		break;
	}
	// Pressed: a boxed face sinks (darkens) over Small; a menu-like label dims a touch instead.
	if (Press > 0.f && !IsMenuLike(Style)) P.Rect(0.f, 0.f, W, H, FLinearColor(0.f, 0.f, 0.f, 0.18f * Press));

	// --- content ---------------------------------------------------------------------------------
	P.NextLayer();
	const EDragonType LT = LabelType(Style);
	const FString Label = Text.Get().ToString();
	const FVector2D LS = P.Measure(Label, LT);
	const float Gp = GlyphPx(Style);
	FKey GlyphKey;
	float GlyphW = 0.f;
	if (bHasGlyph)
	{
		GlyphKey = FDragonActions::Get().PrimaryKey(Glyph, DragonWidgets::GlyphDevice());
		GlyphW = (float)FDragonPainter::GlyphSize(GlyphKey, Gp).X;
	}
	const float ContentW = (float)LS.X + (bHasGlyph ? GlyphW + GlyphGap : 0.f);
	float X = (W - ContentW) * 0.5f;
	if (Style == EDragonButtonStyle::Ghost) X = 4.f + GhostIndent;
	const float LabelY = (H - (float)LS.Y) * 0.5f;
	const FLinearColor LabelC = IsMenuLike(Style) && Press > 0.f ? FDragonUIStyle::WithAlpha(TextC, 1.f - 0.25f * Press) : TextC;

	if (bHasGlyph)
	{
		P.GlyphKey(GlyphKey, X, (H - Gp) * 0.5f, Gp, TextC);
		X += GlyphW + GlyphGap;
	}
	const float LX = X;
	P.Txt(Label, LX, LabelY, LT, LabelC, 0.f, EDragonTextFx::None);

	if (IsMenuLike(Style))
	{
		// Focus: an Ember diamond before the label and a bronze underline that ink-draws out from the
		// left under the words (the menu-item focus language). Danger draws its line in Madder.
		const float UY = LabelY + (float)LS.Y + 3.f;
		const float Ink = FDragonUIStyle::IsReducedMotion() ? (F > 0.f ? 1.f : 0.f) : DragonEase::Out(F);
		if (F > 0.f && !bDisabled)
		{
			// 20 px before the words, as a menu item's (round 2, item 14: Begin's diamond hangs at x 134).
			P.Diamond(LX - FocusIndent, LabelY + (float)LS.Y * 0.5f, 4.f, FDragonUIStyle::WithAlpha(Ember, F), true);
			P.Line(LX, UY, LX + (float)LS.X * Ink, UY, FDragonUIStyle::WithAlpha(Accent, F), 1.f);
		}
		if (HoldSeconds > 0.f)
		{
			// Hold-to-confirm reads before it is pressed: a faint track under the label, filling in
			// Ember while held (the ring beside the label read as a radio button). Reduce Motion keeps
			// it: it is information, not decoration.
			const float HY = UY + 4.f;
			P.Line(LX, HY, LX + (float)LS.X, HY, FDragonUIStyle::Color(EDragonColor::Faint), 1.f);
			if (Hold01 > 0.f) P.Line(LX, HY, LX + (float)LS.X * Hold01, HY, Ember, 2.f);
		}
	}
	else if (HoldSeconds > 0.f)
	{
		const float HY = H - 3.f;
		P.Line(LX, HY, LX + (float)LS.X, HY, FDragonUIStyle::Color(EDragonColor::Faint), 1.f);
		if (Hold01 > 0.f) P.Line(LX, HY, LX + (float)LS.X * Hold01, HY, Ember, 2.f);
	}
	return P.EndLayer();
}

void SDragonButton::Activate()
{
	const bool bDisabled = !IsEnabled() || !DisabledReason.Get().IsEmpty();
	if (bDisabled)
	{
		DragonWidgets::Sound(EUiSfx::Deny);
		return;
	}
	DragonWidgets::Sound(EUiSfx::Accept);
	OnClicked.ExecuteIfBound();
}

void SDragonButton::BeginPress()
{
	bPressed = true;
	PressStart = DragonUINow();
	DragonWidgets::Animate(*this, FMath::Max(HoldSeconds, FDragonUIStyle::Motion(EDragonMotion::Small)));
}

void SDragonButton::EndPress(bool bCommit)
{
	if (!bPressed) return;
	bPressed = false;
	PressStart = -1.0;
	DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Small));
	if (bCommit)
	{
		DragonWidgets::Sound(EUiSfx::Accept);
		OnClicked.ExecuteIfBound();
	}
}

FReply SDragonButton::OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent)
{
	if (!DragonWidgets::IsAccept(InKeyEvent)) return FReply::Unhandled();
	if (InKeyEvent.IsRepeat()) return FReply::Handled();
	if (!IsEnabled() || !DisabledReason.Get().IsEmpty())
	{
		DragonWidgets::Sound(EUiSfx::Deny);
		return FReply::Handled();
	}
	// Like SButton: the press shows on key down, the click happens on key up (a hold completes in Tick).
	BeginPress();
	return FReply::Handled();
}

FReply SDragonButton::OnKeyUp(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent)
{
	if (!DragonWidgets::IsAccept(InKeyEvent)) return FReply::Unhandled();
	// Only a press that started here commits: an Accept held over from the previous screen does not.
	if (bPressed) EndPress(HoldSeconds <= 0.f);
	return FReply::Handled();
}

FReply SDragonButton::OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	if (MouseEvent.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();
	FReply Reply = FReply::Handled().SetUserFocus(SharedThis(this), EFocusCause::Mouse);
	if (!IsEnabled() || !DisabledReason.Get().IsEmpty())
	{
		DragonWidgets::Sound(EUiSfx::Deny);
		return Reply;
	}
	BeginPress();
	return Reply.CaptureMouse(SharedThis(this));
}

FReply SDragonButton::OnMouseButtonUp(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	if (MouseEvent.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();
	if (bPressed)
	{
		// Releasing outside cancels (the usual escape hatch); a hold released early cancels too.
		const bool bInside = MyGeometry.IsUnderLocation(MouseEvent.GetScreenSpacePosition());
		EndPress(HoldSeconds <= 0.f && bInside);
	}
	return FReply::Handled().ReleaseMouseCapture();
}

void SDragonButton::OnMouseEnter(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	SLeafWidget::OnMouseEnter(MyGeometry, MouseEvent);
	bHovered = true;
	DragonWidgets::HoverFocus(SharedThis(this));
}

void SDragonButton::OnMouseLeave(const FPointerEvent& MouseEvent)
{
	SLeafWidget::OnMouseLeave(MouseEvent);
	bHovered = false;
}

FReply SDragonButton::OnFocusReceived(const FGeometry& MyGeometry, const FFocusEvent& InFocusEvent)
{
	FocusT.Play(FDragonUIStyle::Motion(EDragonMotion::Micro), false);
	DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Micro));
	DragonWidgets::FocusSound(InFocusEvent);
	OnFocused.ExecuteIfBound();
	return FReply::Handled();
}

void SDragonButton::OnFocusLost(const FFocusEvent& InFocusEvent)
{
	FocusT.Reverse(FDragonUIStyle::Motion(EDragonMotion::Micro), false);
	DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Micro));
	// Focus leaving mid-press never clicks (and a half-held destructive action is abandoned).
	EndPress(false);
}

void SDragonButton::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	SLeafWidget::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);
	if (bPressed && HoldSeconds > 0.f && DragonUINow() - PressStart >= HoldSeconds) EndPress(true);
}
