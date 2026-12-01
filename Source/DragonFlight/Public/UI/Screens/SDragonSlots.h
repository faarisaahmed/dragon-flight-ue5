#pragma once

#include "CoreMinimal.h"
#include "UI/Screens/SDragonScreen.h"
#include "Widgets/Views/SListView.h"

class SDragonTabBar;
class SDragonTextField;
class ITableRow;
class STableViewBase;

/**
 * Load (and Save, and New Saga's overwrite pick) (SYS_UI §3.5):
 *
 *   LOAD                         SAGA I  ·  SAGA II  ·  SAGA III   (LB/RB)
 *   ════════◆════════
 *   ┌──────────────┐  Latest · Ch. III Straight Lines · Varðey · Day 6
 *   │  [thumb]     │  ─────────────────────────────────────────────
 *   └──────────────┘  ◆ Latest            Varðey             2 h ago
 *                       Rest · Mávastakkr                     Yesterday
 *   Chapter III         Auto                                   2 h ago
 *   Day 6 · 7 h 12 m    Manual · "before the camp"             Sat 14:02
 *   Watchful · 38 %
 *   [A] Load   [X] Delete   [Y] Rename (manual)   [B] Back
 *
 * Saga tabs (SDragonTabBar, small) switch sagas; the list is an SListView (virtualised, rows 44 px)
 * of FUiSaveRow from FDragonUIData::ListSlots; the thumbnail (480x270 JPEG from the header, through
 * UDragonUIAssets::ThumbnailBrush) crossfades on focus change over 200 ms. An empty saga shows
 * "No journeys yet in this saga." in Prose italic. Delete: a modal with hold-to-confirm 0.8 s.
 * Rename (manual rows): an SDragonTextField in a modal (pad: presets). Save mode lists the 5 manual
 * slots ("Empty" rows included) and writes through FDragonUIFlow::SaveManual (overwrite asks).
 * NewSaga mode lists the three sagas' summaries and returns the pick to SDragonNewSaga.
 * Load -> FDragonUIFlow::LoadSlot.
 */
class DRAGONFLIGHT_API SDragonSlots : public SDragonScreen
{
public:
	SLATE_BEGIN_ARGS(SDragonSlots) {}
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	virtual EDragonScreen GetScreenId() const override { return EDragonScreen::Slots; }
	virtual EDragonScreenPause GetPausePolicy() const override;
	virtual bool WantsBlur() const override;
	virtual TSharedPtr<SWidget> GetInitialFocus() const override;
	/** Closes the rename panel first (P5 addition). */
	virtual bool HandleBack() override;
	virtual bool HandleMenuAction(EDragonAction Action) override;
	/** Enter in the rename field keeps the name (the field's own commit also fires on focus moves). P5 addition. */
	virtual FReply OnPreviewKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override;
	/** Thumbnail crossfade, refresh after a save lands (P5 addition). */
	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;
	virtual void OnActivated(const FDragonScreenArgs& Args, bool bFirst) override;
	virtual void GetActionBar(TArray<FDragonActionBarItem>& Out) const override;
	virtual void GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;

	/** AutoShot ui_slots ("row 2 focused"): selects row Index (0-based) as if navigated to. P5 addition. */
	void SelectIndex(int32 Index);

private:
	void SetSaga(int32 Saga);
	void Refresh();
	TSharedRef<ITableRow> MakeRow(TSharedPtr<FUiSaveRow> Row, const TSharedRef<STableViewBase>& Owner);
	void OnRowFocused(TSharedPtr<FUiSaveRow> Row);
	void Activate(TSharedPtr<FUiSaveRow> Row);
	void AskDelete(TSharedPtr<FUiSaveRow> Row);
	void AskRename(TSharedPtr<FUiSaveRow> Row);

	int32 Saga = 1;
	EDragonSlotsMode Mode = EDragonSlotsMode::Load;
	TArray<TSharedPtr<FUiSaveRow>> Rows;
	TSharedPtr<SListView<TSharedPtr<FUiSaveRow>>> List;
	TSharedPtr<SDragonTabBar> SagaTabs;
	TSharedPtr<class SDragonRule> HeaderRule;   // (round 1) sized to the header's words, which change with the mode
	TSharedPtr<FUiSaveRow> Focused;
	FUiSagaSummary Summary;
	FDragonTween ThumbT;
	FString PrevThumbKey;

	// Implementation (P5).
	void SelectRow(TSharedPtr<FUiSaveRow> Row, bool bFromUser);
	void DoSave(TSharedPtr<FUiSaveRow> Row, const FString& Label);
	/** Save mode on a filled slot (A, or Y and a name): Keep / Overwrite first, then DoSave with Label. */
	void AskOverwrite(TSharedPtr<FUiSaveRow> Row, const FString& Label);
	/** -NoSave, a replayed dump, -UiFake: rename and delete would write this machine's slots. */
	bool RefuseReadOnly();
	void ChooseSaga(int32 InSaga);
	void CommitRename(const FText& Text);
	void CloseRename();
	FText HeaderTitle() const;
	static FString ThumbKey(const FUiSaveRow& Row);
	TSharedPtr<FUiSaveRow> PrevRow;
	TSharedPtr<FUiSaveRow> Renaming;
	TSharedPtr<SDragonTextField> RenameField;
	TSharedPtr<SWidget> RenamePanel;
	FDragonTween RenameT;
	bool bRenaming = false;
	bool bWasSaving = false;
};
