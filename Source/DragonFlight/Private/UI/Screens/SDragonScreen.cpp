#include "UI/Screens/SDragonScreen.h"
#include "DragonFlight.h"
#include "UI/DragonInput.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUISubsystem.h"
#include "UI/DragonUITune.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "Core/DragonBindingsCore.h"
#include "Framework/Application/SlateApplication.h"
#include "Rendering/SlateRenderTransform.h"

// The base of every stacked screen: the 420 ms presence (fade + 0.98 -> 1 scale), menu actions from
// the bindings, and right click = Back. Subclasses only build content and react to actions.

void SDragonScreen::OnActivated(const FDragonScreenArgs& Args, bool bFirst)
{
	ScreenArgs = Args;
	// Re-activation (the same screen pushed again with new args) keeps the entrance clock: the
	// staggered rises must not replay for a tab change.
	if (bFirst) ActivatedAt = DragonUINow();
}

void SDragonScreen::OnDeactivated()
{
}

bool SDragonScreen::IsAnimating() const
{
	return Presence.IsRunning();
}

void SDragonScreen::PlayEnter()
{
	bExiting = false;
	Presence.Snap(0.f);
	Presence.Play(FDragonUIStyle::Motion(EDragonMotion::Screen), true);
	ApplyPresence();
}

void SDragonScreen::PlayExit()
{
	if (bExiting) return;
	bExiting = true;
	// From wherever the entrance got to, so a quick push-pop never jumps.
	Presence.Reverse(FDragonUIStyle::Motion(EDragonMotion::Screen), true);
	ApplyPresence();
}

bool SDragonScreen::IsExitDone() const
{
	return bExiting && !Presence.IsRunning();
}

UDragonUISubsystem* SDragonScreen::GetUI() const
{
	return UDragonUISubsystem::Get(nullptr);
}

void SDragonScreen::SetScreenContent(const TSharedRef<SWidget>& Content)
{
	ChildSlot
	[
		Content
	];
	// Scale about the centre: the panel settles into place rather than growing from a corner.
	SetRenderTransformPivot(FVector2D(0.5, 0.5));
	AppliedPresence = -1.f;
	ApplyPresence();
}

void SDragonScreen::ApplyPresence()
{
	const float P = FMath::Clamp(Presence.Value(), 0.f, 1.f);
	const bool bReduced = FDragonUIStyle::IsReducedMotion();
	if (P == AppliedPresence && bReduced == bAppliedReduced) return;
	AppliedPresence = P;
	bAppliedReduced = bReduced;

	SetRenderOpacity(P);
	// SYS_UI §1.5: scale never above 1, 0.98 -> 1 on the way in (and back on the way out); Reduce
	// Motion keeps only the crossfade.
	static FDragonTuned EnterScale(TEXT("Screen.EnterScale"), 0.98f);
	const float From = FMath::Clamp(EnterScale.Get(), 0.9f, 1.f);
	const float S = bReduced ? 1.f : FMath::Lerp(From, 1.f, P);
	if (S >= 0.9999f) SetRenderTransform(TOptional<FSlateRenderTransform>());
	else SetRenderTransform(TOptional<FSlateRenderTransform>(FSlateRenderTransform(S)));
}

void SDragonScreen::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	SCompoundWidget::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);
	ApplyPresence();
}

FReply SDragonScreen::OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent)
{
	if (bExiting) return FReply::Handled();
	// Accept belongs to the focused widget and Back to the root (HandleBack, then Pop): both honour
	// the Circle-confirm swap, so they are tested first and left alone here.
	if (DragonWidgets::IsAccept(InKeyEvent) || DragonWidgets::IsBack(InKeyEvent)) return SCompoundWidget::OnKeyDown(MyGeometry, InKeyEvent);

	EDragonAction Action;
	if (FDragonActions::Get().FindAction(InKeyEvent.GetKey(), DragonCore::Bindings::CtxMenu, Action))
	{
		if (Action != EDragonAction::MenuBack && Action != EDragonAction::MenuAccept && HandleMenuAction(Action)) return FReply::Handled();
	}
	// Unhandled: Slate's navigation (FDragonNavConfig) moves focus for the direction keys.
	return SCompoundWidget::OnKeyDown(MyGeometry, InKeyEvent);
}

FReply SDragonScreen::OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	if (bExiting) return FReply::Handled();
	if (MouseEvent.GetEffectingButton() == EKeys::RightMouseButton)
	{
		UDragonUISubsystem* UI = GetUI();
		if (UI && UI->GetTopWidget().Get() == this && !UI->IsModalOpen() && !UI->IsVeiled())
		{
			DragonWidgets::Sound(EUiSfx::Back);
			if (!HandleBack()) UI->Pop();
		}
		return FReply::Handled();
	}
	// A click on bare background is swallowed (it must never reach the game viewport, which would
	// capture and hide the pointer: the Retina pin) and keeps focus where it was, so a pad player's
	// place is not lost to a stray click.
	FReply Reply = FReply::Handled();
	if (FSlateApplication::IsInitialized())
	{
		if (TSharedPtr<SWidget> Focused = FSlateApplication::Get().GetUserFocusedWidget(MouseEvent.GetUserIndex()))
		{
			Reply.SetUserFocus(Focused.ToSharedRef(), EFocusCause::SetDirectly);
		}
	}
	return Reply;
}
