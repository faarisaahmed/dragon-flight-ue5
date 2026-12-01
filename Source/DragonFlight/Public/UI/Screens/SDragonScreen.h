#pragma once

#include "CoreMinimal.h"
#include "Widgets/SCompoundWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "UI/DragonUITypes.h"
#include "UI/DragonUIMotion.h"

class UDragonUISubsystem;
enum class EDragonAction : uint8;

/**
 * Base of every stacked screen (title, menus, hub, slots...). The subsystem drives its life:
 *
 *   created (FDragonScreenFactory::Make) -> OnActivated(Args, bFirst = true) -> [covered by a push:
 *   OnCovered; uncovered: OnUncovered + focus restored] -> popped/replaced: OnDeactivated, exit
 *   animation, removed.
 *
 * Transitions (SYS_UI §1.5 "Screen", 420 ms): the base animates Presence 0->1 on activation and
 * 1->0 on exit: colour-and-opacity follows it and the content scales 0.98 -> 1 (Reduce Motion: a
 * 120 ms crossfade, no scale). Subclasses add their own staggered rises on top in their Tick.
 *
 * Keys: the base's OnKeyDown maps a key to a menu action through FDragonActions (menu context) and
 * calls HandleMenuAction; MenuBack is handled by the root (HandleBack first, then Pop). RMB anywhere
 * on the screen is Back. Focus navigation itself is Slate's (FDragonNavConfig).
 *
 * Focus: GetInitialFocus() is focused when the screen opens; when it is uncovered the widget that
 * had focus is restored if it still exists. Mouse hover moves focus (widgets in the kit call
 * FSlateApplication::SetUserFocus on enter while the device is keyboard+mouse), so pad and mouse
 * always agree on what is focused.
 */
class DRAGONFLIGHT_API SDragonScreen : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SDragonScreen) {}
	SLATE_END_ARGS()

	virtual ~SDragonScreen() override = default;

	// --- identity and policy --------------------------------------------------------------------
	virtual EDragonScreen GetScreenId() const = 0;
	virtual EDragonRegister GetRegister() const { return EDragonRegister::Hall; }
	virtual EDragonScreenPause GetPausePolicy() const { return EDragonScreenPause::Pause; }
	/** Show the system/software pointer while this screen is on top (false for Boot/Title stage A). */
	virtual bool WantsPointer() const { return true; }
	/** Blur the world behind (Hall/Codex screens over the game; the title's flyover stays sharp). */
	virtual bool WantsBlur() const { return GetRegister() != EDragonRegister::Sky; }

	// --- life -----------------------------------------------------------------------------------
	virtual void OnActivated(const FDragonScreenArgs& Args, bool bFirst);
	virtual void OnDeactivated();
	virtual void OnCovered() {}
	virtual void OnUncovered() {}

	/** The widget focused when the screen opens (or when the remembered one is gone). Never null for a screen with WantsPointer(). */
	virtual TSharedPtr<SWidget> GetInitialFocus() const = 0;
	/** Back (Esc, B, RMB, Backspace). True = handled inside (a sub-page closed); false = the subsystem pops this screen. */
	virtual bool HandleBack() { return false; }
	/** Tabs, secondary/tertiary actions, sub-tabs. True = handled. */
	virtual bool HandleMenuAction(EDragonAction Action) { return false; }
	/** The action bar for the current state (bottom of Hall screens; SDragonActionBar draws it). */
	virtual void GetActionBar(TArray<FDragonActionBarItem>& Out) const {}
	/** -UiNavTest: focusable widgets this screen must be able to reach by navigation (subset is fine). */
	virtual void GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const {}
	/** Still animating its own content (IsSettled for the shutter). */
	virtual bool IsAnimating() const;

	// --- transitions (the subsystem calls these) -------------------------------------------------
	void PlayEnter();
	void PlayExit();
	bool IsExitDone() const;
	float GetPresence() const { return Presence.Value(); }

	const FDragonScreenArgs& GetArgs() const { return ScreenArgs; }
	UDragonUISubsystem* GetUI() const;

	virtual FReply OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override;
	virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;
	virtual bool SupportsKeyboardFocus() const override { return true; }

protected:
	/** Subclasses call this at the end of Construct with their content. */
	void SetScreenContent(const TSharedRef<SWidget>& Content);
	/** Real time the screen was activated (for staggered rises). */
	double ActivatedAt = 0.0;
	FDragonScreenArgs ScreenArgs;
	FDragonTween Presence;
	bool bExiting = false;

private:
	/** Applies Presence to opacity and scale when it changed (no invalidation while settled). */
	void ApplyPresence();
	float AppliedPresence = -1.f;
	bool bAppliedReduced = false;
};

/** Makes the widget for a screen (implemented in Private/UI/DragonUIScreenFactory.cpp, which includes every screen header). */
struct DRAGONFLIGHT_API FDragonScreenFactory
{
	static TSharedPtr<SDragonScreen> Make(EDragonScreen Screen, const FDragonScreenArgs& Args);
	static TSharedPtr<SWidget> MakeModal(const FDragonModalSpec& Spec);
	static TSharedPtr<SWidget> MakeVeil(const FDragonVeilJob& Job);
};
