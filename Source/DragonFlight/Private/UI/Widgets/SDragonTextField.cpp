#include "UI/Widgets/SDragonTextField.h"
#include "DragonFlight.h"
#include "UI/DragonInput.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIStyle.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "Brushes/SlateColorBrush.h"
#include "Framework/Application/SlateApplication.h"
#include "Input/Events.h"
#include "Input/Reply.h"
#include "Widgets/Layout/SBox.h"

namespace
{
	constexpr float FieldH = 40.f;
	constexpr float HintGlyphPx = 20.f;
}

void SDragonTextField::Construct(const FArguments& InArgs)
{
	Presets = InArgs._Presets;
	MaxLength = FMath::Max(1, InArgs._MaxLength);
	OnCommitted = InArgs._OnCommitted;

	// Body type on a hairline: no box. Selection is a bronze wash, the caret the one Ember mark.
	EditStyle = FEditableTextStyle();
	EditStyle
		.SetFont(FDragonUIStyle::Font(EDragonType::Body))
		.SetColorAndOpacity(FSlateColor(FDragonUIStyle::Color(EDragonColor::Frost)))
		.SetBackgroundImageSelected(FSlateColorBrush(FDragonUIStyle::Color(EDragonColor::Bronze, 0.35f)))
		.SetBackgroundImageComposing(FSlateColorBrush(FDragonUIStyle::Color(EDragonColor::Bronze, 0.2f)));
	EditStyle.CaretImage = FSlateColorBrush(FDragonUIStyle::Color(EDragonColor::Ember));

	ChildSlot
	[
		SNew(SBox)
		.WidthOverride(InArgs._Width)
		.HeightOverride(FieldH)
		.VAlign(VAlign_Center)
		.Padding(FMargin(4.f, 0.f, 4.f, 6.f))
		[
			SAssignNew(Edit, SEditableText)
			.Style(&EditStyle)
			.Text(InArgs._Text)
			.HintText(InArgs._Hint)
			// The hint is the field's colour at this opacity: about Faint.
			.HintTextOpacity(0.45f)
			.SelectAllTextWhenFocused(true)
			.RevertTextOnEscape(true)
			.ClearKeyboardFocusOnCommit(false)
			.OnTextChanged_Lambda([this](const FText& NewText)
			{
				const FString S = NewText.ToString();
				if (S.Len() <= MaxLength) return;
				// Too long: keep what fits and say no, rather than silently eating keystrokes.
				Edit->SetText(FText::FromString(S.Left(MaxLength)));
				DragonWidgets::Sound(EUiSfx::Deny);
			})
			.OnTextCommitted_Lambda([this](const FText& NewText, ETextCommit::Type How)
			{
				if (How == ETextCommit::OnEnter || How == ETextCommit::OnUserMovedFocus)
				{
					if (How == ETextCommit::OnEnter) DragonWidgets::Sound(EUiSfx::Accept);
					OnCommitted.ExecuteIfBound(NewText);
				}
				// Enter and Esc (reverted) both hand focus back to the field, so navigation carries on.
				if (How == ETextCommit::OnEnter || How == ETextCommit::OnCleared) LeaveEditing();
			})
		]
	];
}

FText SDragonTextField::GetText() const
{
	return Edit.IsValid() ? Edit->GetText() : FText::GetEmpty();
}

void SDragonTextField::CyclePreset()
{
	if (Presets.Num() == 0 || !Edit.IsValid())
	{
		DragonWidgets::Sound(EUiSfx::Deny);
		return;
	}
	PresetIndex = (PresetIndex + 1) % Presets.Num();
	const FString S = Presets[PresetIndex].ToString().Left(MaxLength);
	Edit->SetText(FText::FromString(S));
	DragonWidgets::Sound(EUiSfx::Step);
	OnCommitted.ExecuteIfBound(Edit->GetText());
}

void SDragonTextField::LeaveEditing()
{
	if (!FSlateApplication::IsInitialized()) return;
	FSlateApplication& App = FSlateApplication::Get();
	App.SetUserFocus(App.GetUserIndexForKeyboard(), SharedThis(this), EFocusCause::SetDirectly);
}

FReply SDragonTextField::OnFocusReceived(const FGeometry& MyGeometry, const FFocusEvent& InFocusEvent)
{
	// The wrapper holds focus between edits (navigation passes over it); Accept or a click edits.
	DragonWidgets::FocusSound(InFocusEvent);
	return FReply::Handled();
}

FReply SDragonTextField::OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent)
{
	if (InKeyEvent.IsRepeat()) return FReply::Unhandled();
	const FKey K = InKeyEvent.GetKey();
	if (FDragonActions::Get().Matches(K, EDragonAction::MenuSecondary))
	{
		CyclePreset();
		return FReply::Handled();
	}
	if (DragonWidgets::IsAccept(InKeyEvent))
	{
		// A pad cannot type: Accept takes the next preset. A keyboard starts editing.
		if (K.IsGamepadKey())
		{
			CyclePreset();
			return FReply::Handled();
		}
		if (Edit.IsValid())
		{
			DragonWidgets::Sound(EUiSfx::Accept);
			return FReply::Handled().SetUserFocus(Edit.ToSharedRef(), EFocusCause::SetDirectly);
		}
	}
	return FReply::Unhandled();
}

int32 SDragonTextField::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	const int32 Content = SCompoundWidget::OnPaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle, bParentEnabled);
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, Content + 1, InWidgetStyle);
	const float W = P.W(), H = P.H();
	const bool bEditing = Edit.IsValid() && Edit->HasKeyboardFocus();
	const bool bFocused = bEditing || HasKeyboardFocus();

	// The hairline: BronzeDim at rest, Bronze while editing; a focused field gets the Ember diamond.
	const FLinearColor Line = bEditing ? FDragonUIStyle::Color(EDragonColor::Bronze)
		: (bFocused ? FDragonUIStyle::Color(EDragonColor::Bronze, 0.8f) : FDragonUIStyle::Color(EDragonColor::BronzeDim));
	P.Line(0.f, H - 1.f, W, H - 1.f, Line, bEditing ? 1.5f : 1.f);
	if (bFocused) P.Diamond(0.f, H - 1.f, 3.5f, FDragonUIStyle::Color(EDragonColor::Ember), true);

	// On a pad, say how to fill it: "[X] Preset" at the right end of the line.
	if (bFocused && !bEditing && Presets.Num() > 0 && DragonWidgets::GlyphDevice() == EUiInputDevice::Gamepad)
	{
		const FString Hint = DragonWidgets::Str(TEXT("ui.w.preset")).ToString();
		const FVector2D HS = P.Measure(Hint, EDragonType::Small);
		const float HX = W - (float)HS.X;
		const FLinearColor C = FDragonUIStyle::Color(EDragonColor::Mist);
		P.Txt(Hint, HX, (H - 6.f - (float)HS.Y) * 0.5f, EDragonType::Small, C, 0.f, EDragonTextFx::None);
		P.Glyph(EDragonAction::MenuSecondary, HX - 6.f, (H - 6.f - HintGlyphPx) * 0.5f, HintGlyphPx, C, 1.f);
	}
	return FMath::Max(Content, P.EndLayer());
}
