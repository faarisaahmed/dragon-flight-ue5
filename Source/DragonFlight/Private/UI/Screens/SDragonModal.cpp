#include "UI/Screens/SDragonModal.h"
#include "UI/Widgets/SDragonButton.h"
#include "UI/Widgets/SDragonPanel.h"
#include "UI/Widgets/SDragonText.h"
#include "UI/Widgets/SDragonToggle.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "UI/DragonUISubsystem.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUIMotion.h"
#include "DragonIds.h"
#include "DragonFlight.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SSpacer.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Rendering/SlateRenderTransform.h"
#include "Rendering/DrawElements.h"
#include "Input/Events.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"

namespace
{
	UDragonUISubsystem* ModalUI()
	{
		UWorld* World = GEngine && GEngine->GameViewport ? GEngine->GameViewport->GetWorld() : nullptr;
		return UDragonUISubsystem::Get(World);
	}

	/** SYS_UI §11.1: destructive choices are held, not tapped. */
	constexpr float GHoldSeconds = 0.8f;
	/** The modal's exit (shorter than its entrance: a decision should feel immediate). */
	constexpr float GExitSeconds = 0.2f;
}

void SDragonModal::Construct(const FArguments& InArgs)
{
	Spec = InArgs._Spec;
	bChecked = Spec.bCheckDefault;
	EnterT.Snap(0.f);
	EnterT.Play(FDragonUIStyle::Motion(EDragonMotion::Screen));
	DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Screen));

	// Buttons, right-aligned; destructive ones are Danger and must be held.
	bool bAnyHold = false;
	TSharedRef<SHorizontalBox> ButtonRow = SNew(SHorizontalBox)
		+ SHorizontalBox::Slot()
		.FillWidth(1.f)
		[
			SNew(SSpacer)
		];
	for (int32 i = 0; i < Spec.Options.Num(); ++i)
	{
		const FDragonModalOption& Option = Spec.Options[i];
		bAnyHold |= Option.bHoldToConfirm;
		TSharedPtr<SDragonButton> Button;
		ButtonRow->AddSlot()
		.AutoWidth()
		.Padding(i == 0 ? 0.f : FDragonUIStyle::Space(EDragonSpace::S), 0.f, 0.f, 0.f)
		[
			SAssignNew(Button, SDragonButton)
			.Text(Option.Label)
			.Style(Option.bHoldToConfirm ? EDragonButtonStyle::Danger : EDragonButtonStyle::Primary)
			.HoldSeconds(Option.bHoldToConfirm ? GHoldSeconds : 0.f)
			.MinWidth(168.f)
			.Height(48.f)
			.OnClicked(FSimpleDelegate::CreateSPLambda(this, [this, i]() { Choose(i); }))
		];
		Buttons.Add(Button);
	}

	// Rebind conflicts put glyph markup in the body ("<input action=\"KnifeLeft\"/>"); plain bodies
	// stay plain so a stray '<' in a sentence can never be parsed as a tag.
	const bool bRich = Spec.Body.ToString().Contains(TEXT("<input"));
	const float S = FDragonUIStyle::Space(EDragonSpace::S);

	TSharedRef<SVerticalBox> Inner = SNew(SVerticalBox)
		+ SVerticalBox::Slot()
		.AutoHeight()
		[
			SNew(SDragonText)
			.Text(Spec.Body)
			.Type(EDragonType::Body)
			.Color(EDragonColor::Frost)
			.AutoWrap(true)
			.bRich(bRich)
			.bRise(true)
			.RiseDelay(0.08f)
		];

	if (!Spec.CheckLabel.IsEmpty())
	{
		Inner->AddSlot()
		.AutoHeight()
		.Padding(0.f, S * 1.75f, 0.f, 0.f)
		[
			SNew(SHorizontalBox)
			+ SHorizontalBox::Slot()
			.FillWidth(1.f)
			.VAlign(VAlign_Center)
			[
				SNew(SDragonText)
				.Text(Spec.CheckLabel)
				.Type(EDragonType::Body)
				.Color(EDragonColor::Mist)
			]
			+ SHorizontalBox::Slot()
			.AutoWidth()
			.VAlign(VAlign_Center)
			[
				SAssignNew(CheckBox, SDragonToggle)
				.IsOn_Lambda([this]() { return bChecked; })
				.OnToggled_Lambda([this](bool bOn) { bChecked = bOn; })
			]
		];
	}

	Inner->AddSlot()
	.AutoHeight()
	.Padding(0.f, S * 2.5f, 0.f, 0.f)
	[
		ButtonRow
	];

	if (bAnyHold)
	{
		// Say why a tap does nothing before the player has to discover it.
		Inner->AddSlot()
		.AutoHeight()
		.HAlign(HAlign_Right)
		.Padding(0.f, S * 0.75f, 0.f, 0.f)
		[
			SNew(SDragonText)
			.Text(FDragonStrings::Get(TEXT("ui.modal.hold_hint")))
			.Type(EDragonType::Small)
			.Color(EDragonColor::Faint)
		];
	}

	ChildSlot
	.HAlign(HAlign_Center)
	.VAlign(VAlign_Center)
	[
		SNew(SBox)
		.WidthOverride(640.f)
		.RenderTransformPivot(FVector2D(0.5f, 0.5f))
		.RenderTransform_Lambda([this]() -> TOptional<FSlateRenderTransform>
		{
			// Screen motion: 0.98 -> 1 on the way in (and back toward it on the way out).
			if (FDragonUIStyle::IsReducedMotion()) return TOptional<FSlateRenderTransform>();
			return FSlateRenderTransform(FMath::Lerp(0.98f, 1.f, EnterT.Value()));
		})
		[
			SNew(SBorder)
			.BorderImage(FDragonUIStyle::None())
			.Padding(0.f)
			.ColorAndOpacity_Lambda([this]() { return FLinearColor(1.f, 1.f, 1.f, EnterT.Value()); })
			[
				// A hero surface: opaque (the hub under it never reads through; round 1, item 9), lifted
				// by a soft shadow, the one place besides Taken and the title that wears the corners.
				SNew(SDragonPanel)
				.Title(Spec.Title)
				.Padding(FMargin(40.f, 32.f))
				.Fill(TOptional<FLinearColor>(FDragonUIStyle::Token(TEXT("0C1117"))))
				.bShadow(true)
				.bCorners(true)
				[
					Inner
				]
			]
		]
	];

	UE_LOG(LogDragon, Log, TEXT("[UI] modal %s: %d options%s"), *Spec.Id.ToString(), Spec.Options.Num(), HasCancel() ? TEXT("") : TEXT(" (no cancel)"));
}

bool SDragonModal::HasCancel() const
{
	for (const FDragonModalOption& Option : Spec.Options)
		if (!Option.bHoldToConfirm) return true;
	return false;
}

int32 SDragonModal::DefaultIndex() const
{
	for (int32 i = 0; i < Spec.Options.Num(); ++i)
		if (Spec.Options[i].bDefault) return i;
	// No default named: the first safe option, so Enter never confirms something destructive.
	for (int32 i = 0; i < Spec.Options.Num(); ++i)
		if (!Spec.Options[i].bHoldToConfirm) return i;
	return Spec.Options.Num() ? 0 : -1;
}

TSharedPtr<SWidget> SDragonModal::GetInitialFocus() const
{
	const int32 Index = DefaultIndex();
	if (Buttons.IsValidIndex(Index) && Buttons[Index].IsValid()) return Buttons[Index];
	if (CheckBox.IsValid()) return CheckBox;
	// A modal with no options still has to hold focus (Back closes it).
	return ConstCastSharedRef<SWidget>(AsShared());
}

void SDragonModal::GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const
{
	if (CheckBox.IsValid()) Out.Add(CheckBox.ToSharedRef());
	for (const TSharedPtr<SDragonButton>& Button : Buttons)
		if (Button.IsValid()) Out.Add(Button.ToSharedRef());
}

void SDragonModal::Choose(int32 Index)
{
	if (bClosing) return;
	if (Index < 0 && !HasCancel()) return;
	bClosing = true;
	if (Index < 0) DragonWidgets::Sound(EUiSfx::Back);
	UE_LOG(LogDragon, Log, TEXT("[UI] modal %s: choice %d%s"), *Spec.Id.ToString(), Index, bChecked ? TEXT(" (checked)") : TEXT(""));

	// Play the exit, then report: OnChoice may open a veil or another modal, which should follow the
	// fade rather than cut across it.
	EnterT.Reverse(GExitSeconds);
	DragonWidgets::Animate(*this, GExitSeconds);
	const bool bWasChecked = bChecked;
	const float Delay = FDragonUIStyle::IsReducedMotion() ? 0.12f : GExitSeconds;
	RegisterActiveTimer(Delay, FWidgetActiveTimerDelegate::CreateSPLambda(this, [Index, bWasChecked](double, float)
	{
		if (UDragonUISubsystem* UI = ModalUI()) UI->CloseModal(Index, bWasChecked);
		return EActiveTimerReturnType::Stop;
	}));
}

FReply SDragonModal::OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent)
{
	if (DragonWidgets::IsBack(InKeyEvent))
	{
		// Back is a cancel only when there is one; a question with only destructive answers waits.
		if (!InKeyEvent.IsRepeat()) Choose(-1);
		return FReply::Handled();
	}
	return SCompoundWidget::OnKeyDown(MyGeometry, InKeyEvent);
}

FReply SDragonModal::OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	// RMB is Back, as on every screen; any other click outside the panel is swallowed so it cannot
	// reach the screen underneath (the modal is the only thing that may be answered now).
	if (MouseEvent.GetEffectingButton() == EKeys::RightMouseButton) Choose(-1);
	return FReply::Handled();
}

int32 SDragonModal::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	// The dim behind the panel, riding the entrance and exit. Deep enough (0.78) that the hub's own
	// glass panel and its text do not read through the modal's glass: one surface at a time.
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	P.PushAlpha(EnterT.Value());   // the painter already carries the widget style's alpha
	P.Rect(0.f, 0.f, P.W(), P.H(), FDragonUIStyle::Color(EDragonColor::Night, 0.78f));
	P.PopAlpha();
	return SCompoundWidget::OnPaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, P.EndLayer() + 1, InWidgetStyle, bParentEnabled);
}
