#pragma once

#include "CoreMinimal.h"
#include "UI/Screens/SDragonHub.h"

class SDragonChart;

/**
 * The hub's Chart tab: SDragonChart filling the content area, focused when shown (so the stick and
 * keys drive it), the hover line top right, and the action bar "[LT/RT] Zoom  [RS] Pan  [B] Resume"
 * (glyphs per device). Opening plays MapOpen and resets the view (today's behaviour). Codex
 * register (the vellum frame is drawn by the chart itself). Mór's Chart (Ink) by default, Eagle as a toggle (M3).
 */
class DRAGONFLIGHT_API SDragonChartPage : public SDragonHubPage
{
public:
	SLATE_BEGIN_ARGS(SDragonChartPage) {}
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	virtual EDragonHubTab GetTab() const override { return EDragonHubTab::Chart; }
	virtual EDragonRegister GetRegister() const override { return EDragonRegister::Codex; }
	virtual void OnShown(FName Page) override;
	virtual TSharedPtr<SWidget> GetInitialFocus() const override;
	virtual bool HandleMenuAction(EDragonAction Action) override;
	virtual void GetActionBar(TArray<FDragonActionBarItem>& Out) const override;
	virtual void GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const override;
	virtual bool HandleBack() override;

private:
	TSharedPtr<SDragonChart> Chart;
};

/**
 * The codex tabs in M1C (Saga, Hoard, Folk, Wildlife, Lore): each is a finished, designed opening
 * page on an SDragonLeaf, not a "coming soon" box: the tab's category icon (Icons.json codex.*)
 * large and Ink-faded, the tab's name in H1 WoadInk, a two-line Prose italic epigraph written for
 * the tab ("The saga is told by those who saw it." / "What he keeps, he keeps for a reason."...:
 * ui.codex.<tab>.epigraph), and the count line ("No entries yet" / "3 entries" once the systems
 * write them). Entries arrive with SYS_UI P5. Saga mode only (the hub hides these tabs in Open Skies).
 */
class DRAGONFLIGHT_API SDragonCodexPage : public SDragonHubPage
{
public:
	SLATE_BEGIN_ARGS(SDragonCodexPage) : _Tab(EDragonHubTab::Saga) {}
		SLATE_ARGUMENT(EDragonHubTab, Tab)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	virtual EDragonHubTab GetTab() const override { return Tab; }
	virtual EDragonRegister GetRegister() const override { return EDragonRegister::Codex; }
	virtual void OnShown(FName Page) override;
	virtual TSharedPtr<SWidget> GetInitialFocus() const override;
	virtual void GetActionBar(TArray<FDragonActionBarItem>& Out) const override;

private:
	EDragonHubTab Tab = EDragonHubTab::Saga;
	TSharedPtr<SWidget> Focusable;      // the leaf itself (a page must take focus for Back to work)
	/** M5: the Saga leaf's ink sketches (DragonSketch), their brushes kept alive while the page shows. */
	TArray<TSharedPtr<struct FSlateBrush>> SketchBrushes;
};
