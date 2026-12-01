#pragma once

#include "CoreMinimal.h"
#include "UI/Screens/SDragonScreen.h"

class SDragonTabBar;
class SDragonActionBar;
class SOverlay;

/**
 * A hub tab's page. Pages live as long as the hub; the hub shows one at a time.
 * Same contract as a screen, one level down: initial focus, Back, menu actions, action bar.
 */
class DRAGONFLIGHT_API SDragonHubPage : public SCompoundWidget
{
public:
	virtual ~SDragonHubPage() override = default;
	virtual EDragonHubTab GetTab() const = 0;
	virtual EDragonRegister GetRegister() const { return EDragonRegister::Hall; }
	/** The tab became visible (Page = a sub-page to open: "skytime", "dragon", "controls"). */
	virtual void OnShown(FName Page) {}
	virtual void OnHidden() {}
	virtual TSharedPtr<SWidget> GetInitialFocus() const = 0;
	/** True = handled inside (a sub-page closed). */
	virtual bool HandleBack() { return false; }
	/** Sub-tabs (MenuSubPrev/Next), secondary/tertiary. */
	virtual bool HandleMenuAction(EDragonAction Action) { return false; }
	virtual void GetActionBar(TArray<FDragonActionBarItem>& Out) const {}
	virtual void GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const {}
	virtual bool IsAnimating() const { return false; }
};

/**
 * The pause hub (SYS_UI §4, Hall register; ROADMAP C31 tab order):
 *
 *   [LB]  JOURNEY  CHART  SAGA  HOARD  FOLK  WILDLIFE  LORE  SETTINGS  [RB]     Day 6 · 18:20
 *   ─────────────────◆──────────────────────────────────────────────────────────────────────
 *                      content area 1680 x 820 (inside the safe area)
 *   ─────────────────────────────────────────────────────────────────────────────────────────
 *   [A] Select  [B] Resume  [X] …  [Y] …                                   (action bar, per page)
 *
 * The world is paused, blurred and dimmed by the root's scrim. Tabs switch with MenuTabPrev/Next
 * (Q/E, LB/RB) or a click; the content crossfades with a 12 px slide in the direction of travel
 * (Panel, 280 ms); the knot slides under the active tab. Saga-only tabs (Saga, Hoard, Folk,
 * Wildlife, Lore) are hidden in Open Skies. Opening the Chart tab plays MapOpen; other tab changes
 * play Tab. Back on a page without a sub-page resumes the game (pops the hub). The Chart action
 * (Tab/M) on the Chart tab also resumes.
 *
 * Pages (one widget each, created on first show): Journey (SDragonJourneyPage, with the Sky & Time
 * and Dragon sub-pages), Chart (SDragonChartPage), the five codex pages (SDragonCodexPage), and
 * Settings (SDragonSettingsPage).
 */
class DRAGONFLIGHT_API SDragonHub : public SDragonScreen
{
public:
	SLATE_BEGIN_ARGS(SDragonHub) {}
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	virtual EDragonScreen GetScreenId() const override { return EDragonScreen::Hub; }
	virtual EDragonRegister GetRegister() const override;
	virtual TSharedPtr<SWidget> GetInitialFocus() const override;
	virtual bool HandleBack() override;
	virtual bool HandleMenuAction(EDragonAction Action) override;
	virtual void OnActivated(const FDragonScreenArgs& Args, bool bFirst) override;
	virtual void OnUncovered() override;
	virtual void GetActionBar(TArray<FDragonActionBarItem>& Out) const override;
	virtual void GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const override;
	virtual bool IsAnimating() const override;

	void ShowTab(EDragonHubTab Tab, FName Page = NAME_None);
	EDragonHubTab GetActiveTab() const { return Active; }
	TSharedPtr<SDragonHubPage> GetPage(EDragonHubTab Tab) const;
	bool IsTabVisible(EDragonHubTab Tab) const;

private:
	TSharedPtr<SDragonHubPage> EnsurePage(EDragonHubTab Tab);
	FText HeaderText() const;
	/** Drives the page crossfade (opacity, 12 px slide, visibility) from SwapT. */
	void ApplySwap();
	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;

	EDragonHubTab Active = EDragonHubTab::Journey;
	EDragonHubTab Previous = EDragonHubTab::Journey;
	TSharedPtr<SDragonTabBar> Tabs;
	TSharedPtr<SDragonActionBar> ActionBar;
	TSharedPtr<SOverlay> PageHost;
	TMap<EDragonHubTab, TSharedPtr<SDragonHubPage>> Pages;
	TMap<EDragonHubTab, TSharedPtr<SWidget>> Hosts;     // each page's wrapper in PageHost (what fades and slides)
	TArray<bool> TabVisible;                            // decided at construction: the mode cannot change under the hub
	FText HeaderCache;                                  // "Day 6 · 18:20", rebuilt when the minute changes
	int32 HeaderKey = -1;
	double HeaderAt = -1.0;
	FDragonTween SwapT;
	int32 SwapDir = 1;
	bool bSwapLive = false;
	bool bEverShown = false;
};
