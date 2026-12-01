#pragma once

#include "CoreMinimal.h"
#include "UI/Screens/SDragonHub.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonInput.h"

class SDragonScrollBox;
class SDragonSettingRow;
class SDragonRebindPanel;
class SDragonBrightness;
class SDragonKeyBindRow;
class SVerticalBox;
class SWidgetSwitcher;

/**
 * Settings (SYS_UI §4.2): the hub tab, and the same page inside SDragonSettingsScreen from the main
 * menu. Left: the categories (Gameplay, HUD, Display, Audio, Controls, Accessibility, Data &
 * privacy) as a small vertical list (H3, the focused one with the Ember diamond; switch also with
 * MenuSubPrev/Next). Right: a Hall panel with the category's rows (SDragonSettingRow, 52 px, value
 * column at 60 %), scrolling (SDragonScrollBox), and the focused row's description at the bottom
 * of the pane (Small, Faint, rising in). Every control writes through FDragonUISettings::Edit (saved
 * and applied at once; sliders commit when released). A changed row shows Reset (MenuTertiary);
 * "Reset category" is a held action-bar item (0.8 s).
 *
 * Rows per category: IMPL_M1C §6.1 (every row of SYS_UI §4.2's table). The Controls category hosts
 * the device tabs (Keyboard & mouse / Gamepad), sensitivity, invert, dead zones, hold/toggle rows,
 * prompt style, confirm button, climb-on-R2, and the rebinding table (SDragonRebindPanel), plus the
 * generated controls reference (the old F1 page, now built from FDragonActions so it can never
 * drift). Display hosts "Brightness…" (a sub-page, SDragonBrightness).
 *
 * Sub-pages: "controls" opens on Controls (F1 / the ControlsRef action), "brightness" opens the
 * calibration. -UiNavTest visits every category.
 */
class DRAGONFLIGHT_API SDragonSettingsPage : public SDragonHubPage
{
public:
	SLATE_BEGIN_ARGS(SDragonSettingsPage) : _bStandalone(false) {}
		/** Inside SDragonSettingsScreen (front end): Back pops the screen; no Data rows that need a saga. */
		SLATE_ARGUMENT(bool, bStandalone)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	virtual EDragonHubTab GetTab() const override { return EDragonHubTab::Settings; }
	virtual void OnShown(FName Page) override;
	virtual void OnHidden() override;
	virtual TSharedPtr<SWidget> GetInitialFocus() const override;
	virtual bool HandleBack() override;
	virtual bool HandleMenuAction(EDragonAction Action) override;
	virtual void GetActionBar(TArray<FDragonActionBarItem>& Out) const override;
	virtual void GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const override;

	void ShowCategory(EDragonSettingsCategory Category, bool bFocusRows);
	EDragonSettingsCategory GetCategory() const { return Category; }

private:
	void BuildCategory(EDragonSettingsCategory Cat);
	// one builder per category (DragonSettingsRows.cpp)
	void BuildGameplay();
	void BuildHud();
	void BuildDisplay();
	void BuildAudio();
	void BuildControls();
	void BuildAccess();
	void BuildData();
	void AddRow(const TSharedRef<SDragonSettingRow>& Row);
	void OnRowFocused(TWeakPtr<SDragonSettingRow> Row);

	bool bStandalone = false;
	EDragonSettingsCategory Category = EDragonSettingsCategory::Gameplay;
	TArray<TSharedPtr<SWidget>> CategoryItems;
	TSharedPtr<SDragonScrollBox> RowsBox;
	TArray<TSharedPtr<SDragonSettingRow>> Rows;
	TSharedPtr<SWidgetSwitcher> Switcher;        // 0 rows, 1 brightness
	TSharedPtr<SDragonBrightness> Brightness;
	TSharedPtr<SDragonRebindPanel> Rebind;
	FText Description;
	double DescriptionAt = 0.0;
	bool bFocusInRows = false;

	// --- (P7, private) ----------------------------------------------------------------------------
	// Row building (DragonSettingsRows.cpp): every row of a category goes through these, so the
	// stagger, the description, the Reset chip and the first focus target are handled in one place.
	/** A 52 px row: label ui.set.<Id>, description ui.set.<Id>.desc (glyph markup allowed: "[HudCycle]"). */
	TSharedRef<SDragonSettingRow> AddControlRow(const TCHAR* Id, const TSharedRef<SWidget>& Control, const TAttribute<bool>& IsChanged,
		const FSimpleDelegate& OnReset, const TAttribute<EVisibility>& Visibility = TAttribute<EVisibility>());
	/** An Eyebrow section header (ui.set.sec.<Id>) with a hairline running out to the right. */
	void AddSection(const TCHAR* Id, const TAttribute<EVisibility>& Visibility = TAttribute<EVisibility>());
	/** Anything else in the rows pane (the device tabs, the rebinding table, info lines). */
	void AddExtra(const TSharedRef<SWidget>& Widget, const FMargin& Padding = FMargin(0.f), const TAttribute<EVisibility>& Visibility = TAttribute<EVisibility>());
	/** The held "Reset <category>" button that closes every category. */
	void AddResetCategoryButton();

	// Page behaviour (SDragonSettingsPage.cpp)
	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;
	virtual FReply OnPreviewKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override;
	virtual FReply OnKeyUp(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override;
	void SetDescription(const FText& Text);
	void FocusCategoryList();
	void FocusRows();
	bool IsFocusInRows() const;
	bool IsFocusInRebind() const;
	TSharedPtr<SWidget> FirstRowControl() const;
	void OpenBrightness();
	void CloseBrightness(bool bRestoreFocus);
	void SetControlsDevice(EUiInputDevice InDevice);
	void ResetCategory(EDragonSettingsCategory Cat);
	void AskResetCategory();
	void StartHold(const FKey& Key);
	void FinishHold();
	bool IsCapturing() const;
	static FText CategoryName(EDragonSettingsCategory Cat);
	static FText CategoryDescription(EDragonSettingsCategory Cat);

	TSharedPtr<SWidget> RowsHost;                    // what slides and fades on a category change
	TSharedPtr<SVerticalBox> CategoryList;
	TSharedPtr<class SDragonText> DescText;
	TArray<TAttribute<bool>> RowChanged;             // parallel to Rows: MenuTertiary only resets a changed row
	TArray<TAttribute<EVisibility>> RowVisible;      // parallel to Rows: the first VISIBLE row takes focus
	TWeakPtr<SWidget> BrightnessButton;              // focus goes back here when the calibration closes
	TWeakPtr<SWidget> PendingFocus;                  // applied next tick (after a modal let go of focus)
	EUiInputDevice ControlsDevice = EUiInputDevice::KeyboardMouse;
	FDragonTween SwapT;                              // category change: crossfade + 12 px slide (Panel)
	int32 SwapDir = 1;
	int32 EnterIndex = 0;                            // the stagger counter while a category is built
	// (Round 1, item 15) The newest section header while a category is built: an eyebrow whose
	// first row says the same words ("THE HUNT" over "The Hunt") is collapsed.
	TSharedPtr<SWidget> SectionHead;
	FString SectionText;
	bool bSectionHasRows = true;
	bool bBuilt = false;
	bool bBrightnessOpen = false;
	bool bWantRowsFocus = false;                     // GetInitialFocus: the rows rather than the list
	bool bWantReference = false;                     // GetInitialFocus: the controls reference (F1)
	FText HoldLabel;                                 // what the held MenuTertiary will reset
	FKey HoldKey;                                    // MenuTertiary held: reset the category (or every binding) at 0.8 s
	double HoldStart = -1.0;
	bool bHoldOnBindings = false;
	bool bHoldDown = false;
	friend class SDragonSettingsScreen;
};

/** The Settings page as a front-end screen (EDragonScreen::Settings): the page in a Hall frame, the title "SETTINGS" with the rule, NoPause, no blur (the flyover behind stays). */
class DRAGONFLIGHT_API SDragonSettingsScreen : public SDragonScreen
{
public:
	SLATE_BEGIN_ARGS(SDragonSettingsScreen) {}
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	virtual EDragonScreen GetScreenId() const override { return EDragonScreen::Settings; }
	virtual EDragonScreenPause GetPausePolicy() const override { return EDragonScreenPause::Inherit; }
	/** (Round 1, item 10) Blurred like the hub: sharp scenery through the glass fought the rows. */
	virtual bool WantsBlur() const override { return true; }
	virtual TSharedPtr<SWidget> GetInitialFocus() const override;
	virtual bool HandleBack() override;
	virtual bool HandleMenuAction(EDragonAction Action) override;
	virtual void OnActivated(const FDragonScreenArgs& Args, bool bFirst) override;
	virtual void GetActionBar(TArray<FDragonActionBarItem>& Out) const override;
	virtual void GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const override;
	/** The page's category (F1 closes the screen it opened on Controls). */
	EDragonSettingsCategory GetCategory() const { return Page.IsValid() ? Page->GetCategory() : EDragonSettingsCategory::Count; }

private:
	TSharedPtr<SDragonSettingsPage> Page;
};

/**
 * The rebinding table (SYS_UI §12.2) inside Settings ▸ Controls: device tabs (Keyboard & mouse /
 * Gamepad; small SDragonTabBar, MenuSubPrev/Next), groups (Flight, Camera, Verbs, Global, Menus)
 * with Eyebrow headers, one SDragonKeyBindRow per rebindable action (dev actions hidden in
 * Shipping). Capture: "Press a key… (Esc to cancel, Backspace to clear)" overlay with a 5 s ring;
 * a conflict asks with a modal "[Q] is used by Knife edge left. Swap?" (Swap / Cancel); protected
 * actions (Pause, Chart, MenuAccept, MenuBack) can never be left unbound. "Reset all bindings" is a
 * held action-bar item (0.8 s). Saves through FDragonActions::Save after every change.
 * Below the table: the generated controls reference (two columns, "In the air" / "Everything
 * else", keycaps from the live bindings: the old DrawControls, never hand-kept again).
 */
class DRAGONFLIGHT_API SDragonRebindPanel : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SDragonRebindPanel) {}
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);
	TSharedPtr<SWidget> GetInitialFocus() const;
	void GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const;
	bool HandleMenuAction(EDragonAction Action);
	bool IsCapturing() const;
	void SetDevice(EUiInputDevice Device);

private:
	void Rebuild();
	void StartCapture(EDragonAction Action, EDragonBindSlot Slot);
	void OnCaptured(EDragonAction Action, EDragonBindSlot Slot, EDragonCaptureResult Result, FKey Key);

	EUiInputDevice Device = EUiInputDevice::KeyboardMouse;
	TSharedPtr<SVerticalBox> Table;
	TArray<TSharedPtr<SWidget>> RowWidgets;
	TSharedPtr<SWidget> CaptureOverlay;
	double CaptureStartedAt = 0.0;

	// --- (P7, private) ----------------------------------------------------------------------------
	// The page hosts CaptureOverlay over its whole pane (a capture must be seen wherever the table
	// has scrolled to), routes its descriptions and drives "reset all" from the held MenuTertiary.
	friend class SDragonSettingsPage;
	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;
	/** Up/Down walk the table row by row (keeping the column), then Reset all, then the reference. The
	 *  pane's scroll box would otherwise treat the whole panel as one item and jump over it. */
	virtual FNavigationReply OnNavigation(const FGeometry& MyGeometry, const FNavigationEvent& InNavigationEvent) override;
	void RebuildReference();
	void ResetAll();
	/** A short result line ("Knife edge left: Q") in the pane's description area, always in view. */
	void SetStatus(const FText& Text);
	void OnBindingsChanged();
	void OnSettingsChanged(EDragonSettingsGroup Groups);
	void Describe(const FText& Text);
	TSharedPtr<SDragonKeyBindRow> RowFor(EDragonAction Action) const;

	TArray<TSharedPtr<SDragonKeyBindRow>> BindRows;
	TSharedPtr<SVerticalBox> ReferenceAir;
	TSharedPtr<SVerticalBox> ReferenceElse;
	TSharedPtr<SWidget> Reference;                   // the focusable reference card (F1 lands here)
	TSharedPtr<SWidget> ResetAllButton;
	TWeakPtr<SWidget> PendingFocus;                  // the cell, refocused after the capture or its modal
	EDragonAction CaptureAction = EDragonAction::Count;
	EDragonBindSlot CaptureSlot = EDragonBindSlot::Kbm0;
	bool bRefClimbOnR2 = true;                       // the reference was built for this pad layout
	/** Set by the page: the description line at the bottom of the pane. */
	TFunction<void(const FText&)> OnDescribe;
};

/**
 * Brightness calibration (SYS_UI §4.2; first launch is offered from the main menu once): three knots
 * at 1 %, 5 % and 12 % luminance on Night; "Adjust until the faintest knot is just visible"; a slider
 * for the exposure bias (-1..+1 EV, applied live through FDragonSettingsApply). Done / Reset.
 */
class DRAGONFLIGHT_API SDragonBrightness : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SDragonBrightness) {}
		SLATE_EVENT(FSimpleDelegate, OnDone)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);
	TSharedPtr<SWidget> GetInitialFocus() const;

	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;

private:
	TSharedPtr<SWidget> Slider;
	FSimpleDelegate OnDone;

	// --- (P7, private) ----------------------------------------------------------------------------
	/** The bias shown and previewed while the slider is dragged (saved once, on release). */
	float CurrentEV() const;
	void Preview(float EV);
	void Commit(float EV);
	TOptional<float> LiveEV;
};
