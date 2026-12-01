#include "UI/Widgets/SDragonSettingRow.h"
#include "DragonFlight.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIStyle.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "UI/Widgets/SDragonButton.h"
#include "Framework/Application/SlateApplication.h"
#include "Input/Events.h"
#include "Input/Reply.h"
#include "Rendering/SlateRenderTransform.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/SNullWidget.h"

namespace
{
	constexpr float RowH = 52.f;        // EDragonSpace::RowH
	constexpr float LabelX = 28.f;      // the focus diamond sits in the gutter before it
	constexpr float DiamondX = 10.f;
	constexpr float ChipCol = 96.f;     // the Reset chip's column, kept even when hidden (no reflow)
	constexpr float ValueRightPad = 24.f;
}

void SDragonSettingRow::Construct(const FArguments& InArgs)
{
	Label = InArgs._Label;
	Description = InArgs._Description;
	IsChanged = InArgs._IsChanged;
	ValueColumn = FMath::Clamp(InArgs._ValueColumn, 0.2f, 0.85f);
	OnReset = InArgs._OnReset;
	OnFocused = InArgs._OnFocused;
	Control = InArgs._Control.Widget;
	FocusT.Snap(0.f);
	EnterT.Snap(1.f);

	ChildSlot
	[
		SNew(SBox)
		.HeightOverride(RowH)
		[
			SNew(SHorizontalBox)
			// The label is painted (OnPaint); this slot only reserves the label column.
			+ SHorizontalBox::Slot()
			.FillWidth(ValueColumn)
			[
				SNullWidget::NullWidget
			]
			// The value column runs from ValueColumn to the right edge - 24, every control flush right
			// against that edge (choices, sliders and switches all end on one line: round 1, item 15).
			// The Reset chip opens the column, kept even when hidden (no reflow).
			+ SHorizontalBox::Slot()
			.AutoWidth()
			.VAlign(VAlign_Center)
			[
				SNew(SBox)
				.WidthOverride(ChipCol)
				.HAlign(HAlign_Left)
				[
					SNew(SDragonButton)
					.Style(EDragonButtonStyle::Chip)
					.Text(DragonWidgets::Str(TEXT("ui.w.reset")))
					.Visibility_Lambda([this]() { return IsChanged.Get(false) ? EVisibility::Visible : EVisibility::Hidden; })
					.OnClicked_Lambda([this]() { TryReset(); })
				]
			]
			+ SHorizontalBox::Slot()
			.FillWidth(1.f - ValueColumn)
			.VAlign(VAlign_Center)
			.HAlign(HAlign_Right)
			.Padding(0.f, 0.f, ValueRightPad, 0.f)
			[
				Control.IsValid() ? Control.ToSharedRef() : SNullWidget::NullWidget
			]
		]
	];
}

void SDragonSettingRow::PlayEnter(int32 Index)
{
	EnterDelay = DragonStaggerDelay(Index);
	EnterT.From = 0.f;
	EnterT.To = 1.f;
	EnterT.Duration = FDragonUIStyle::Motion(EDragonMotion::Small);
	EnterT.bForward = true;
	EnterT.bMotion = true;
	EnterT.StartTime = DragonUINow() + EnterDelay;
	// Hidden until its turn (the render opacity is driven from Tick while entering).
	SetRenderOpacity(0.f);
	DragonWidgets::Animate(*this, EnterDelay + EnterT.Duration);
}

bool SDragonSettingRow::TryReset()
{
	if (!IsChanged.Get(false))
	{
		DragonWidgets::Sound(EUiSfx::Deny);
		return false;
	}
	DragonWidgets::Sound(EUiSfx::Accept);
	OnReset.ExecuteIfBound();
	return true;
}

void SDragonSettingRow::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	SCompoundWidget::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);

	// The row lights up when it or anything in it (the control, the chip) has focus.
	const bool bFocus = HasFocusedDescendants() || HasKeyboardFocus();
	if (bFocus != bHadFocus)
	{
		bHadFocus = bFocus;
		if (bFocus)
		{
			FocusT.Play(FDragonUIStyle::Motion(EDragonMotion::Micro), false);
			OnFocused.ExecuteIfBound();
		}
		else
		{
			FocusT.Reverse(FDragonUIStyle::Motion(EDragonMotion::Micro), false);
		}
		DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Micro));
	}

	if (EnterT.StartTime >= 0.0)
	{
		// Stagger + rise, applied to the whole row (label and control) through the render transform.
		const float E = EnterT.Value();
		SetRenderOpacity(E);
		const float Rise = FDragonUIStyle::IsReducedMotion() ? 0.f : 6.f * (1.f - E);
		SetRenderTransform(TOptional<FSlateRenderTransform>(FSlateRenderTransform(FVector2f(0.f, Rise))));
		if (!EnterT.IsRunning() && DragonUINow() >= EnterT.StartTime)
		{
			EnterT.Snap(1.f);
			SetRenderOpacity(1.f);
			SetRenderTransform(TOptional<FSlateRenderTransform>());
		}
	}
}

int32 SDragonSettingRow::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	const float W = P.W(), H = P.H();
	const float F = FocusT.Value();

	// Focused: a faint warm band across the row (structure, not an accent) and the Ember diamond.
	if (F > 0.f)
	{
		P.RectH(0.f, 0.f, W * 0.7f, H, FDragonUIStyle::Color(EDragonColor::Bronze, 0.07f * F), FDragonUIStyle::Color(EDragonColor::Bronze, 0.f));
		P.Diamond(DiamondX, H * 0.5f, 4.5f, FDragonUIStyle::Color(EDragonColor::Ember, F), true);
	}
	// Rows are separated by a hairline, not boxes.
	P.Line(LabelX, H - 0.5f, W, H - 0.5f, FDragonUIStyle::Color(EDragonColor::Hairline, 0.6f));

	const FString L = Label.Get().ToString();
	const FVector2D LS = P.Measure(L, EDragonType::Body);
	const FLinearColor TextC = FMath::Lerp(FDragonUIStyle::Color(EDragonColor::Mist), FDragonUIStyle::Color(EDragonColor::Frost), F);
	// Long labels stop short of the value column instead of running under the control.
	P.PushClip(FSlateRect(0.f, 0.f, (W - ChipCol) * ValueColumn - 12.f, H));
	P.Txt(L, LabelX, (H - (float)LS.Y) * 0.5f, EDragonType::Body, TextC, 0.f, EDragonTextFx::None);
	P.PopClip();

	const int32 Painted = P.EndLayer();
	return FMath::Max(Painted, SCompoundWidget::OnPaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, Painted + 1, InWidgetStyle, bParentEnabled));
}

void SDragonSettingRow::OnMouseEnter(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	SCompoundWidget::OnMouseEnter(MyGeometry, MouseEvent);
	// Hovering the label is hovering the row: its control takes focus (rule 1).
	if (Control.IsValid()) DragonWidgets::HoverFocus(Control.ToSharedRef());
}

FReply SDragonSettingRow::OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	if (MouseEvent.GetEffectingButton() != EKeys::LeftMouseButton || !Control.IsValid() || !Control->SupportsKeyboardFocus()) return FReply::Unhandled();
	return FReply::Handled().SetUserFocus(Control.ToSharedRef(), EFocusCause::Mouse);
}
