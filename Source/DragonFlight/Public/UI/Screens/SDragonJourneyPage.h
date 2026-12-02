#pragma once

#include "CoreMinimal.h"
#include "UI/Screens/SDragonHub.h"

class SDragonMenuItem;
class SVerticalBox;
class SWidgetSwitcher;
class SDragonSkyTimePage;
class SDragonDragonPage;

/**
 * Journey, the pause page (SYS_UI §4.1):
 *
 *   ┌───────────────────────────────┬──────────────────────────────────────────────┐
 *   │ ◆ RESUME                      │  CHAPTER III · STRAIGHT LINES   (Eyebrow)     │
 *   │   SAVE                        │  Follow the smoke to the shore  (H2)          │
 *   │   LOAD                        │  The cookfires along the bay.   (Prose ital.) │
 *   │   RESTART FROM CHECKPOINT     │  ─────────────                                │
 *   │   REST (at a lair only)       │  CONDITION                                    │
 *   │   SKY & TIME *                │  Vigour ▮▮▮▮▮▮▮▮▯▯  Bind ▯▯▯▯▯▯▯▯▯▯           │
 *   │   DRAGON                      │  ─────────────                                │
 *   │   QUIT TO TITLE               │  THIS SAGA   Day 6 · 7 h 12 m · charted 38 %   │
 *   │   QUIT TO DESKTOP             │  Folk 11 · Wildlife 14/31 · Lore 9/40          │
 *   └───────────────────────────────┴──────────────────────────────────────────────┘
 *   * Open Skies only (ROADMAP C34: the old Weather & Time page lives here now).
 *
 * Items are SDragonMenuItem (left column 520 px); the right column is FDragonUIData::Journey.
 * In Open Skies the right column shows the free-flight summary instead (the place, the hour, the
 * weather, "Open Skies: no saga is being kept"). Save / Rest / Restart are absent in Open Skies.
 * Save refused with its reason as the meta line (UDragonSaveSubsystem::IsSaveBlocked) plays Deny;
 * otherwise pushes Slots in Save mode. Load pushes Slots. Restart -> FDragonUIFlow::RestartFromCheckpoint
 * (a modal first). Rest: M3 (absent unless at a lair). Sky & Time and Dragon open sub-pages inside
 * this page (Back returns to the list). Both quits ask with a modal showing how long ago the last
 * save was (FDragonUIFlow::LastSavedLine).
 */
class DRAGONFLIGHT_API SDragonJourneyPage : public SDragonHubPage
{
public:
	SLATE_BEGIN_ARGS(SDragonJourneyPage) {}
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	virtual EDragonHubTab GetTab() const override { return EDragonHubTab::Journey; }
	virtual void OnShown(FName Page) override;
	virtual TSharedPtr<SWidget> GetInitialFocus() const override;
	virtual bool HandleBack() override;
	virtual void GetActionBar(TArray<FDragonActionBarItem>& Out) const override;
	virtual void GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const override;

	void OpenSubPage(FName Page);
	void CloseSubPage();
	/** "skytime", "dragon", or None while the list shows. */
	FName GetSubPage() const { return SubPage; }

private:
	void Rebuild();
	void RebuildSummary();
	/** Which items the list holds (Saga, Sky & Time, Rest): the list is rebuilt only when this changes, so focus survives a return from Slots. */
	int32 ItemSignature() const;
	void AskQuit(bool bDesktop);
	void AskRestart();
	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;

	FUiJourneyView View;
	FText LastSaved;
	int32 ItemSig = -1;
	FDragonTween SubT;          // sub-page swap: crossfade + 12 px slide
	int32 SubDir = 1;
	bool bSubLive = false;
	TSharedPtr<SWidgetSwitcher> Switcher;        // 0 the list + summary, 1 Sky & Time, 2 Dragon
	TSharedPtr<SVerticalBox> List;
	TSharedPtr<SVerticalBox> Summary;
	TArray<TSharedPtr<SDragonMenuItem>> Items;
	TSharedPtr<SDragonSkyTimePage> SkyTime;
	TSharedPtr<SDragonDragonPage> DragonPage;
	FName SubPage;
	TWeakPtr<SWidget> ListFocusBeforeSub;
};

/**
 * Sky & Time (Open Skies only; ROADMAP C34): the old Weather & Time page (ADragonHUD::DrawWeather)
 * at parity, pad-first: Sky (SDragonChoice: Clear, Overcast, Rain, Storm, Fog), "Weather changes by
 * itself" (toggle), time of day (a 24 h band painted like today's: night shaded, the golden hours
 * warm, the sun's mark; SDragonSlider over it, 15-minute steps; "06:40" in Numeral 26), quick times
 * (Dawn, Morning, Noon, Evening, Sunset, Night: SDragonChoice), "Time passes" (toggle, remembering
 * the day length). In Saga mode it is not reachable; a beat that holds the weather shows
 * "Held by the story" (ui.story.weather_held) and disables Sky.
 */
class DRAGONFLIGHT_API SDragonSkyTimePage : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SDragonSkyTimePage) {}
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);
	TSharedPtr<SWidget> GetInitialFocus() const;
	void GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const;

private:
	TArray<TSharedPtr<SWidget>> Rows;
	float SavedDayLength = 48.f;
	FText Description;          // the focused row's description, shown at the foot of the panel
};

/**
 * Dragon (SYS_UI §4.1): the tail-fin picker moved from Settings (ADragonHUD::DrawSettings' "Tail
 * fin" rows): eight generic names (Black, Red, Brown, Blue, Purple, Flames, Strike, Bare frame) as
 * an SDragonChoice with a small swatch per option, applied live (UDragonWebRigComponent::SetFinStyle
 * + SaveFinStyle; the -NewLook fins via FDragonLook). Only when the pawn's WebRig is the Fulo rig (IsFulo); otherwise a one-line note.
 * The model credit moved to Credits.
 */
class DRAGONFLIGHT_API SDragonDragonPage : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SDragonDragonPage) {}
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);
	TSharedPtr<SWidget> GetInitialFocus() const;
	void GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const;

private:
	TSharedPtr<SWidget> FinChoice;
};
