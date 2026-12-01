#pragma once

#include "CoreMinimal.h"
#include "UI/Screens/SDragonScreen.h"
#include "UI/DragonUIFlow.h"

class SDragonStepper;
class SWidgetSwitcher;
class SVerticalBox;

/**
 * New Saga: four steps on one screen, a stepper along the top (SYS_UI §3.4):
 *
 *   NEW SAGA            ① The Hunt ─ ② Guidance ─ ③ Display ─ ④ Begin
 *   ════════◆════════
 *   ┌ options (Hall panel) ──┐   ┌ details (Hall panel) ─────────────────────┐
 *   │ ◆ GENTLE               │   │ WATCHFUL                                   │
 *   │   WATCHFUL (default)   │   │ The hunters see what a careful eye would   │
 *   │   RELENTLESS           │   │ see. ...                         (Prose)   │
 *   │   CUSTOM…              │   │ Sight ▮▮▮▮▮▯▯   Aim ▮▮▮▮▯▯▯                │
 *   └────────────────────────┘   │ Grip  ▮▮▮▮▯▯▯   Pursuit ▮▮▮▮▮▯▯            │
 *                                └────────────────────────────────────────────┘
 *                                  [A] Choose  [B] Back  [Y] Details
 *
 *  1 The Hunt: Gentle / Watchful / Relentless / Custom (four sliders 0.5-1.5 appear in the details
 *    pane). 2 Guidance: Marked / Told, each with a one-paragraph explanation. 3 Display: Contextual /
 *    Full / Minimal, with a LIVE preview: the details pane is transparent and a sample HUD (the
 *    -UiFake "objective" scene at that mode) plays over the flyover. 4 Begin: a summary of the
 *    three choices and BEGIN (a Primary button); when sagas 1-3 are all used, Begin first pushes
 *    Slots in NewSaga mode to choose one to overwrite (hold-to-confirm).
 * Step changes crossfade the panes with a 12 px slide in the direction of travel (Panel, 280 ms).
 * Back goes to the previous step, or pops on step 1. FScreenArgs::Step opens on a step (AutoShot).
 * Begin -> FDragonUIFlow::NewSaga(Choices).
 */
class DRAGONFLIGHT_API SDragonNewSaga : public SDragonScreen
{
public:
	SLATE_BEGIN_ARGS(SDragonNewSaga) {}
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	virtual EDragonScreen GetScreenId() const override { return EDragonScreen::NewSaga; }
	virtual EDragonScreenPause GetPausePolicy() const override { return EDragonScreenPause::NoPause; }
	virtual void OnDeactivated() override;
	/** Accept on a Custom slider confirms Custom (the base leaves Accept to the focused widget). P5 addition. */
	virtual FReply OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override;
	/**
	 * Step 3 is a live preview of the flight HUD: while true the subsystem must NOT cover the HUD
	 * layer for this screen (UDragonUISubsystem::TickCover). P5 addition.
	 */
	bool IsHudPreview() const { return Step == 3 && bPreviewing; }
	/** (Round 1, item 10) The flyover blurs behind the panes, except on step 3 (the live HUD preview). */
	virtual bool WantsBlur() const override { return Step != 3; }
	virtual TSharedPtr<SWidget> GetInitialFocus() const override;
	virtual bool HandleBack() override;
	virtual bool HandleMenuAction(EDragonAction Action) override;
	virtual void OnActivated(const FDragonScreenArgs& Args, bool bFirst) override;
	virtual void GetActionBar(TArray<FDragonActionBarItem>& Out) const override;
	virtual void GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;

	/** Called by Slots (NewSaga mode) when the player picked the saga to overwrite. */
	void OnSagaChosen(int32 Saga);

private:
	void GoToStep(int32 Step, int32 Dir);
	void BuildStep(int32 Step);
	void Begin();

	FDragonNewSagaChoices Choices;
	int32 Step = 1;
	TSharedPtr<SDragonStepper> Stepper;
	TSharedPtr<SVerticalBox> Options;
	TSharedPtr<SVerticalBox> Details;
	// (Round 2, item 1) Step 3 has its own layout: the options low on the left and the words in a
	// bottom band, the header and stepper faded out, so the top 230 px belong to the previewed HUD.
	TSharedPtr<SVerticalBox> Options3;
	TSharedPtr<SVerticalBox> Details3;
	FDragonTween HeaderT;     // 1 = header + stepper shown (steps 1, 2, 4), 0 = gone (step 3)
	TArray<TSharedPtr<SWidget>> OptionWidgets;
	FDragonTween SwapT;
	int32 SwapDir = 1;

	// Implementation (P5).
	int32 OptionCount(int32 InStep) const;
	int32 ChosenIndex(int32 InStep) const;
	FText OptionName(int32 InStep, int32 Index) const;
	FText OptionDesc(int32 InStep, int32 Index) const;
	void Choose(int32 Index);
	void SetPreview(int32 Index);
	void EnterPreview();
	void LeavePreview();
	void FocusInitial();
	float MeterValue(int32 Meter) const;
	TOptional<FSlateRenderTransform> GetPaneTransform() const;
	FLinearColor GetPaneTint() const;
	FLinearColor GetHeaderTint() const;
	int32 PreviewIndex = 0;
	bool bPreviewing = false;
	bool bSavedFakeOn = false;
	EUiFakeScene SavedScene = EUiFakeScene::None;
	EDragonHudMode SavedHudMode = EDragonHudMode::Contextual;
	TSharedPtr<SWidget> BeginButton;
};
